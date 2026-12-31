"""Anthropic LLM 提供商实现"""
import inspect
import json
import logging
from application.ai.thinking_status import report_thinking, track_thinking
from .thinking import request_options
from typing import Any, AsyncIterator

import httpx
from anthropic import Anthropic, AsyncAnthropic, DefaultHttpxClient, DefaultAsyncHttpxClient

from infrastructure.ai.url_utils import uses_minimax_bearer
from domain.ai.services.llm_service import GenerationConfig, GenerationResult
from domain.ai.value_objects.prompt import Prompt
from domain.ai.value_objects.token_usage import TokenUsage
from infrastructure.ai.config.settings import Settings
from infrastructure.ai.http_timeout import build_httpx_timeout
from infrastructure.ai.network import DEFAULT_ENDPOINTS
from .base import BaseProvider
from .model_resolution import require_resolved_model_id

logger = logging.getLogger(__name__)


def _sdk_options(method, payload: dict[str, Any]) -> dict[str, Any]:
    """SDK 1.x 从方法签名移除了 temperature，兼容网关仍从 JSON 读取它。"""
    params = inspect.signature(method).parameters
    if "temperature" not in payload or "temperature" in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        return payload
    options = payload.copy()
    options["extra_body"] = {"temperature": options.pop("temperature"), **options.get("extra_body", {})}
    return options


def _json_response_instruction(response_format: dict[str, Any]) -> str:
    """Build prompt-side JSON constraints for Anthropic Messages API."""
    fmt_type = response_format.get("type")
    if fmt_type == "json_schema":
        schema_payload = response_format.get("json_schema") or {}
        schema = schema_payload.get("schema") or {}
        schema_name = schema_payload.get("name") or "response"
        try:
            schema_text = json.dumps(schema, ensure_ascii=False, separators=(",", ":"))
        except Exception:
            schema_text = str(schema)
        return (
            "\n\n请只输出一个有效 JSON 对象，不要包含 Markdown 或额外文字。"
            f"\nJSON 对象需符合 `{schema_name}` schema：{schema_text}"
        )
    if fmt_type == "json_object":
        return "\n\n请只输出一个有效 JSON 对象，不要包含 Markdown 或额外文字。"
    return ""


def _extract_text_from_content_block(block: Any) -> str:
    """尽量从兼容端点返回的 content block 中提取文本。"""
    if block is None:
        return ""

    if isinstance(block, str):
        return block

    text = getattr(block, "text", None)
    if isinstance(text, str) and text.strip():
        return text

    if isinstance(block, dict):
        for key in ("text", "content", "value"):
            value = block.get(key)
            if isinstance(value, str) and value.strip():
                return value
        if block.get("type") == "json" and block.get("json") is not None:
            try:
                return json.dumps(block["json"], ensure_ascii=False)
            except Exception:
                return str(block["json"])

    block_type = getattr(block, "type", None)
    if block_type in {"json", "input_json", "output_json"}:
        json_payload = getattr(block, "json", None)
        if json_payload is not None:
            try:
                return json.dumps(json_payload, ensure_ascii=False)
            except Exception:
                return str(json_payload)

    return ""


class AnthropicProvider(BaseProvider):
    """Anthropic LLM 提供商实现

    使用 Anthropic API 实现 LLM 服务。

    双端点策略：
    - generate() (规划/分析): 使用官方 SDK，走官方 API (HTTPS)
    - stream_generate() (正文生成): 使用自定义 httpx，走代理服务器
    """

    def __init__(self, settings: Settings):
        """初始化 Anthropic 提供商

        Args:
            settings: AI 配置设置

        Raises:
            ValueError: 如果 API key 未设置
        """
        super().__init__(settings)

        if not settings.api_key:
            raise ValueError("API key is required for AnthropicProvider")

        # 归一化 base_url：去掉尾部 /v1（SDK 内部会自动拼 /v1/messages）
        base = settings.base_url.rstrip("/") if settings.base_url else None
        if base and base.endswith("/v1"):
            base = base[:-3]

        official_client_kw = {
            ("auth_token" if uses_minimax_bearer(base) else "api_key"): settings.api_key,
            "timeout": settings.timeout_seconds,
            "max_retries": 2,
            "default_headers": {
                "User-Agent": "claude-cli/2.1.87 (external, cli)",
                **(settings.extra_headers or {}),
            },
            "default_query": settings.extra_query or None,
        }
        if base:
            official_client_kw["base_url"] = base

        # SDK 0.x 和 1.x 使用不同 HTTP 库。让 SDK 构造对应的连接池和超时对象。
        limits = settings.http_timeout_settings
        timeout = (limits.connect_timeout, limits.read_timeout, limits.write_timeout, limits.pool_timeout)
        client_options = dict(timeout=timeout, **settings.network.client_options(settings.base_url or DEFAULT_ENDPOINTS["anthropic"]))
        self._http_client_sync = DefaultHttpxClient(**client_options)
        self._http_client_async = DefaultAsyncHttpxClient(**client_options)
        self.client = Anthropic(**official_client_kw, http_client=self._http_client_sync)
        self.async_client = AsyncAnthropic(**official_client_kw, http_client=self._http_client_async)
        # The SDK reads both credentials from the environment independently.
        for client in (self.client, self.async_client):
            if uses_minimax_bearer(base):
                client.api_key = None
            else:
                client.auth_token = None

        # 流式端点专用 httpx client（长生命周期，跨请求复用连接池）
        self._stream_http_client = httpx.AsyncClient(
            timeout=build_httpx_timeout(self.settings.http_timeout_settings),
            **settings.network.client_options(settings.base_url or DEFAULT_ENDPOINTS["anthropic"]),
        )

        # 兼容旧字段：若其他模块引用，保留归一化后的值
        self.proxy_base_url = base
    async def generate(
        self,
        prompt: Prompt,
        config: GenerationConfig
    ) -> GenerationResult:
        """生成文本

        Args:
            prompt: 提示词
            config: 生成配置

        Returns:
            生成结果

        Raises:
            RuntimeError: 当 API 调用失败或返回空内容时
        """
        try:
            _, create_kwargs = self._build_message_request(prompt, config)
            # 使用 async_client 避免阻塞 asyncio 事件循环
            create = self.async_client.messages.create
            response = await create(**_sdk_options(create, create_kwargs))

            # 防御性检查：验证 content 列表非空
            if not response.content:
                raise RuntimeError("API returned empty content")

            parts = []
            for block in response.content:
                text = _extract_text_from_content_block(block)
                if text:
                    parts.append(text)

            content = "\n".join(part.strip() for part in parts if part and part.strip()).strip()
            if not content:
                raise RuntimeError("API returned no text content")

            # 创建 token 使用统计
            token_usage = TokenUsage(
                input_tokens=response.usage.input_tokens,
                output_tokens=response.usage.output_tokens
            )

            return GenerationResult(content=content, token_usage=token_usage)

        except RuntimeError:
            raise
        except Exception as e:
            raise RuntimeError(f"Failed to generate text: {str(e)}") from e

    def _build_message_request(
        self,
        prompt: Prompt,
        config: GenerationConfig,
        *,
        stream: bool = False,
    ) -> tuple[str, dict[str, Any]]:
        """构建 Messages API 请求体，供 generate / stream 共用。"""
        model_id = require_resolved_model_id(
            config.model,
            self.settings.default_model,
            provider_label="Anthropic / Claude",
        )
        payload: dict[str, Any] = {
            "model": model_id,
            "max_tokens": config.max_tokens,
            "temperature": config.temperature,
            "system": prompt.system,
            "messages": prompt.to_messages()[1:],
        }
        if config.response_format:
            payload["system"] += _json_response_instruction(config.response_format)
        options = request_options(self.settings, model_id, "anthropic", config.max_tokens)
        payload.update(options)
        if options.get("thinking", {}).get("type") in ("enabled", "adaptive"):
            payload.pop("temperature", None)
        if stream:
            payload["stream"] = True
            payload.update(self.settings.extra_body or {})
        elif self.settings.extra_body:
            payload["extra_body"] = self.settings.extra_body
        return model_id, payload

    @staticmethod
    def _format_stream_error(exc: BaseException) -> str:
        message = str(exc).strip()
        if message:
            return f"{type(exc).__name__}: {message}"
        return f"{type(exc).__name__}: {exc!r}"

    async def _stream_via_httpx(
        self,
        prompt: Prompt,
        config: GenerationConfig,
    ) -> AsyncIterator[str]:
        """通过 httpx 直接解析 SSE，兼容部分网关的非标准流式响应。"""
        base_url = self.proxy_base_url or "https://api.anthropic.com"
        url = f"{base_url}/v1/messages"
        logger.debug("[Stream] Using httpx endpoint: %s", url)

        headers = {
            **({"Authorization": f"Bearer {self.settings.api_key}"} if uses_minimax_bearer(base_url)
               else {"x-api-key": self.settings.api_key}),
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
            "User-Agent": "claude-cli/2.1.87 (external, cli)",
            **(self.settings.extra_headers or {}),
        }
        _, payload = self._build_message_request(prompt, config, stream=True)

        logger.debug("[Stream] Calling %s", url)
        async with self._stream_http_client.stream(
            "POST",
            url,
            headers=headers,
            params=self.settings.extra_query or None,
            json=payload,
        ) as response:
            if response.status_code != 200:
                error_body = await response.aread()
                raise RuntimeError(
                    f"API error {response.status_code}: {error_body.decode(errors='replace')}"
                )

            buffer = ""
            async for chunk in response.aiter_text():
                buffer += chunk.replace("\r\n", "\n")
                while "\n\n" in buffer:
                    event_text, buffer = buffer.split("\n\n", 1)
                    text_content = self._parse_sse_event(event_text)
                    if text_content:
                        yield text_content

    async def _stream_via_sdk(
        self,
        prompt: Prompt,
        config: GenerationConfig,
    ) -> AsyncIterator[str]:
        """通过官方 SDK 流式读取，网关断开 raw SSE 时作为回退。"""
        model_id, payload = self._build_message_request(prompt, config, stream=False)
        logger.info("[Stream] Falling back to SDK stream for model=%s", model_id)
        open_stream = self.async_client.messages.stream
        async with open_stream(**_sdk_options(open_stream, payload)) as stream:
            if not hasattr(stream, "__aiter__"):
                async for text in stream.text_stream:
                    if text:
                        yield text
                return
            async for event in stream:
                delta = getattr(event, "delta", None)
                if getattr(delta, "type", "") == "thinking_delta":
                    report_thinking()
                elif getattr(delta, "type", "") == "text_delta" and delta.text:
                    yield delta.text

    @track_thinking
    async def stream_generate(
        self,
        prompt: Prompt,
        config: GenerationConfig
    ) -> AsyncIterator[str]:
        """流式生成内容。

        优先 httpx 解析 SSE（兼容部分代理）；若连接被网关提前断开或零输出，
        自动回退到 Anthropic SDK 的 stream API。
        """
        httpx_error: Exception | None = None
        yielded_any = False

        try:
            async for chunk in self._stream_via_httpx(prompt, config):
                yielded_any = True
                yield chunk
        except Exception as e:
            if yielded_any:
                raise RuntimeError(f"流式响应在输出途中断开: {self._format_stream_error(e)}") from e
            httpx_error = e
            logger.warning(
                "[Stream] httpx SSE failed (%s), will try SDK fallback",
                self._format_stream_error(e),
            )

        if yielded_any:
            return

        sdk_yielded = False
        try:
            async for chunk in self._stream_via_sdk(prompt, config):
                sdk_yielded = True
                yield chunk
        except Exception as sdk_error:
            sdk_detail = self._format_stream_error(sdk_error)
            if httpx_error is not None:
                httpx_detail = self._format_stream_error(httpx_error)
                logger.error(
                    "[Stream] Failed: httpx=%s; sdk=%s",
                    httpx_detail,
                    sdk_detail,
                )
                raise RuntimeError(
                    f"Failed to stream text: httpx={httpx_detail}; sdk={sdk_detail}"
                ) from sdk_error
            logger.error("[Stream] Failed: %s", sdk_detail)
            raise RuntimeError(f"Failed to stream text: {sdk_detail}") from sdk_error

        if not sdk_yielded:
            model_id = config.model or self.settings.default_model
            detail = (
                f"httpx={self._format_stream_error(httpx_error)}"
                if httpx_error
                else "httpx returned no events"
            )
            raise RuntimeError(
                f"Both streaming paths produced zero output for model={model_id}: {detail}"
            )

    def _parse_sse_event(self, event_text: str) -> str:
        """解析单个 SSE 事件，返回文本内容（如果有）。

        兼容多种 SSE 格式：
        - Anthropic 原生: {"type":"content_block_delta","delta":{"type":"text_delta","text":"..."}}
        - OpenAI 兼容:  {"choices":[{"delta":{"content":"..."}}]}
        - 通用 delta:    {"delta":{"text":"..."}} 或 {"text":"..."}
        """
        lines = event_text.strip().split("\n")
        data = None

        for line in lines:
            if line.startswith("data:"):
                data = line[5:].strip()

        if not data:
            return ""

        try:
            parsed = json.loads(data)
        except json.JSONDecodeError:
            return ""

        # Anthropic 原生
        delta = parsed.get("delta")
        if (isinstance(delta, dict) and delta.get("type") == "thinking_delta") or (
            parsed.get("content_block") or {}
        ).get("type") in ("thinking", "redacted_thinking"):
            report_thinking()
            return ""
        if parsed.get("type") == "content_block_delta":
            delta = parsed.get("delta", {})
            if delta.get("type") == "text_delta":
                return delta.get("text", "")

        # Anthropic content_block_start (某些模型把 text 放在这里)
        if parsed.get("type") == "content_block_start":
            block = parsed.get("content_block", {})
            if block.get("type") == "text" and block.get("text"):
                return block["text"]

        # OpenAI / DeepSeek 兼容格式
        choices = parsed.get("choices", [])
        if choices:
            delta = choices[0].get("delta", {})
            if delta.get("reasoning_content") or delta.get("reasoning"):
                report_thinking()
            content = delta.get("content", "")
            if content:
                return content
            # 某些变体
            text = delta.get("text", "")
            if text:
                return text

        # 通用 fallback: 一层 delta.text 或 delta.content
        delta = parsed.get("delta", {})
        if isinstance(delta, dict):
            text = delta.get("text") or delta.get("content")
            if text:
                return text

        # 最通用: 顶层 text/content 字段
        text = parsed.get("text") or parsed.get("content")
        if isinstance(text, str) and text.strip():
            return text

        return ""
