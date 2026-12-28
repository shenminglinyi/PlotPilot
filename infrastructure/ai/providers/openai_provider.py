"""OpenAI LLM 提供商实现"""
import logging
from application.ai.thinking_status import report_thinking, track_thinking
from .thinking import request_options
import openai
import httpx
from typing import Any, AsyncIterator

from openai import AsyncOpenAI

from domain.ai.services.llm_service import GenerationConfig, GenerationResult
from domain.ai.value_objects.prompt import Prompt
from domain.ai.value_objects.token_usage import TokenUsage
from infrastructure.ai.url_utils import openai_api_for
from infrastructure.ai.config.settings import Settings
from infrastructure.ai.http_timeout import build_httpx_timeout, gateway_ssl_context
from .base import BaseProvider
from .model_resolution import require_resolved_model_id

logger = logging.getLogger(__name__)


class OpenAIProvider(BaseProvider):
    """按实际网关、模型与显式接口选择请求格式。网络重试由 SDK 统一负责。"""

    def __init__(self, settings: Settings):
        super().__init__(settings)

        if not settings.api_key:
            raise ValueError("API key is required for OpenAIProvider")

        self._use_legacy = settings.use_legacy_chat_completions
        self._json_only_models: set[str] = set()

        client_kwargs = {
            "api_key": settings.api_key,
            "timeout": settings.timeout_seconds,
            "default_headers": settings.extra_headers or None,
            "default_query": settings.extra_query or None,
        }
        if settings.base_url:
            client_kwargs["base_url"] = settings.base_url

        self._http_client = httpx.AsyncClient(
            timeout=build_httpx_timeout(settings.http_timeout_settings),
            trust_env=False,
            verify=gateway_ssl_context(),
        )
        client_kwargs["http_client"] = self._http_client
        self.async_client = AsyncOpenAI(**client_kwargs)

    def _uses_responses(self, config: GenerationConfig) -> bool:
        return openai_api_for(
            self.settings.base_url, config.model or self.settings.default_model,
            api_id=self.settings.api_id, use_legacy_chat_completions=self._use_legacy,
        ) == "openai_responses"

    async def _create_responses(self, prompt: Prompt, config: GenerationConfig, *, stream: bool = False):
        client = self.async_client
        # DeepSeek Responses 位于站点根路径，Chat 仍保留配置的 /v1。
        if client.base_url.host == "api.deepseek.com" and client.base_url.path.rstrip("/") == "/v1":
            client = client.with_options(base_url=str(client.base_url).rstrip("/").removesuffix("/v1"))
        # OpenAI 1.x 的 Responses 类型解码会向 typing.Union 写入 __discriminator__，
        # 在 Python 3.14 抛 AttributeError。沿用 SDK 的鉴权、重试与 SSE 分帧，直接解码 JSON。
        body = self._build_responses_body(prompt, config, stream=stream)
        return await client.post(
            "/responses", body=body, cast_to=object,
            stream=stream, stream_cls=openai.AsyncStream[object] if stream else None,
        )

    async def _create_chat(self, kwargs: dict[str, Any]):
        create = self.async_client.chat.completions.create
        try:
            return await create(**kwargs)
        except openai.BadRequestError as exc:
            # 只有网关明确不支持 schema 时才尝试 JSON 对象，参数错误不应污染整个网关。
            detail = str(exc).lower()
            if not (
                kwargs.get("response_format", {}).get("type") == "json_schema"
                and ("json_schema" in detail or "response_format" in detail)
                and any(term in detail for term in ("unsupported", "not support", "不支持", "not available"))
            ):
                raise
            kwargs["response_format"] = {"type": "json_object"}
            response = await create(**kwargs)
            self._json_only_models.add(kwargs["model"])
            return response

    async def generate(self, prompt: Prompt, config: GenerationConfig) -> GenerationResult:
        try:
            if self._uses_responses(config):
                return await self._generate_via_responses(prompt, config)

            kwargs = self._build_chat_request_kwargs(self._build_messages(prompt), config)
            response = await self._create_chat(kwargs)
            content = self._extract_text_from_response(response)
            if not content:
                # 部分兼容网关只有流式响应会返回正文，最多再聚合一次。
                content, usage = await self._generate_via_stream(kwargs)
            else:
                usage = TokenUsage(
                    input_tokens=self._usage_tokens(response.usage, "prompt_tokens", "input_tokens"),
                    output_tokens=self._usage_tokens(response.usage, "completion_tokens", "output_tokens"),
                )
            return GenerationResult(content=content, token_usage=usage)
        except (RuntimeError, ValueError):
            raise
        except Exception as exc:
            raise RuntimeError(f"Failed to generate text: {exc}") from exc

    @track_thinking
    async def stream_generate(self, prompt: Prompt, config: GenerationConfig) -> AsyncIterator[str]:
        try:
            if self._uses_responses(config):
                stream = await self._create_responses(prompt, config, stream=True)
                extract = self._extract_text_from_responses_chunk
            else:
                kwargs = self._build_chat_request_kwargs(self._build_messages(prompt), config, stream=True)
                stream = await self._create_chat(kwargs)
                extract = self._extract_text_from_stream_chunk
            has_text = False
            async for chunk in stream:
                content = extract(chunk)
                if content:
                    has_text = has_text or bool(content.strip())
                    yield content
            if not has_text:
                raise RuntimeError("API returned empty content")
        except (RuntimeError, ValueError):
            raise
        except Exception as exc:
            raise RuntimeError(f"Failed to stream text: {exc}") from exc

    @staticmethod
    def _build_messages(prompt: Prompt) -> list[dict[str, str]]:
        return [
            {"role": "system", "content": prompt.system},
            {"role": "user", "content": prompt.user}
        ]

    def _build_chat_request_kwargs(
        self,
        messages: list[dict[str, str]],
        config: GenerationConfig,
        *,
        stream: bool = False,
    ) -> dict[str, Any]:
        model_id = require_resolved_model_id(
            config.model,
            self.settings.default_model,
            provider_label="OpenAI 兼容",
        )
        kwargs: dict[str, Any] = {
            "model": model_id,
            "messages": messages,
            "temperature": config.temperature,
            "max_tokens": config.max_tokens,
            "extra_headers": self.settings.extra_headers or None,
            "extra_query": self.settings.extra_query or None,
            "extra_body": {k: v for k, v in self.settings.extra_body.items() if k != "stream"} or None,
            "timeout": self.settings.timeout_seconds,
        }

        options = request_options(self.settings, model_id, "openai_chat", config.max_tokens)
        if options:
            kwargs["extra_body"] = {**(kwargs["extra_body"] or {}), **options}
        if options.get("reasoning_effort") == "medium":
            kwargs.pop("temperature", None)
        if config.response_format:
            fmt = config.response_format
            if fmt.get("type") == "json_schema" and model_id in self._json_only_models:
                fmt = {"type": "json_object"}
            kwargs["response_format"] = fmt

        if stream:
            kwargs["stream"] = True
        return kwargs

    def _build_responses_body(
        self,
        prompt: Prompt,
        config: GenerationConfig,
        *,
        stream: bool = False,
    ) -> dict[str, Any]:
        model_id = require_resolved_model_id(
            config.model,
            self.settings.default_model,
            provider_label="OpenAI 兼容",
        )
        kwargs: dict[str, Any] = {
            "model": model_id,
            "instructions": prompt.system,
            "input": [{"role": "user", "content": prompt.user}],
            "temperature": config.temperature,
            "max_output_tokens": config.max_tokens,
        }
        if config.response_format:
            fmt = config.response_format
            if fmt.get("type") == "json_schema":
                fmt = {"type": "json_schema", **fmt["json_schema"]}
            kwargs["text"] = {"format": fmt}
        # 切换到 Responses 时不透传上一个 Chat 档案的专用字段。
        chat_fields = {"thinking", "reasoning_effort", "response_format", "max_tokens", "stream"}
        kwargs.update({key: value for key, value in self.settings.extra_body.items() if key not in chat_fields})

        options = request_options(self.settings, model_id, "openai_responses", config.max_tokens)
        kwargs.update(options)
        if options.get("reasoning", {}).get("effort") == "medium":
            kwargs.pop("temperature", None)
        if stream:
            kwargs["stream"] = True
        return kwargs

    async def _generate_via_responses(self, prompt: Prompt, config: GenerationConfig) -> GenerationResult:
        """Responses API 非流式生成"""
        response = await self._create_responses(prompt, config)

        content = self._extract_text_from_responses_response(response)
        if not content:
            status = self._response_field(response, "status", "unknown")
            incomplete = self._response_field(response, "incomplete_details", None)
            reason = self._response_field(incomplete, "reason", "") if incomplete else ""
            details = f"status={status}"
            if reason:
                details += f", incomplete_reason={reason}"
            raise RuntimeError(f"Responses API returned empty content ({details})")

        usage = self._response_field(response, "usage", None)
        input_tokens = self._usage_tokens(usage, "input_tokens", "prompt_tokens")
        output_tokens = self._usage_tokens(usage, "output_tokens", "completion_tokens")

        return GenerationResult(
            content=content,
            token_usage=TokenUsage(input_tokens=input_tokens, output_tokens=output_tokens)
        )

    @staticmethod
    def _response_field(value: Any, name: str, default: Any = None) -> Any:
        if isinstance(value, dict):
            return value.get(name, default)
        return getattr(value, name, default)

    @classmethod
    def _extract_text_from_responses_response(cls, response: Any) -> str:
        """Extract user-visible text from official SDK and compatible gateways.

        The Responses API uses ``output_text`` content parts.  Some compatible
        gateways still emit the older ``text`` spelling, so both are accepted.
        The SDK's aggregate ``response.output_text`` is preferred when present.
        """
        aggregate = cls._response_field(response, "output_text", "")
        if isinstance(aggregate, str) and aggregate.strip():
            return aggregate.strip()

        content_parts: list[str] = []
        for item in cls._response_field(response, "output", None) or []:
            if cls._response_field(item, "type", "") != "message":
                continue
            for part in cls._response_field(item, "content", None) or []:
                if cls._response_field(part, "type", "") not in {"output_text", "text"}:
                    continue
                piece = cls._response_field(part, "text", "")
                if isinstance(piece, str) and piece.strip():
                    content_parts.append(piece.strip())
        return "\n".join(content_parts).strip()

    @classmethod
    def _usage_tokens(cls, usage: Any, primary_name: str, legacy_name: str) -> int:
        if usage is None:
            return 0
        value = cls._response_field(usage, primary_name, None)
        if value is None:
            value = cls._response_field(usage, legacy_name, 0)
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    @classmethod
    def _extract_text_from_responses_chunk(cls, chunk: Any) -> str:
        event_type = cls._response_field(chunk, "type", "")
        if (event_type or "").startswith("response.reasoning") or (
            event_type == "response.output_item.added"
            and cls._response_field(cls._response_field(chunk, "item"), "type") == "reasoning"
        ):
            report_thinking()
            return ""
        if event_type in {"error", "response.failed"}:
            response = cls._response_field(chunk, "response", chunk)
            error = cls._response_field(response, "error", response)
            raise RuntimeError(cls._response_field(error, "message", "模型流式请求失败"))
        delta = cls._response_field(chunk, "delta", "")
        if event_type in {"response.output_text.delta", "response.text.delta"}:
            return delta if isinstance(delta, str) else ""
        if event_type in {"response.content_part.added", "response.content_part.delta"}:
            part = cls._response_field(chunk, "part")
            if cls._response_field(part, "type") in {"output_text", "text"}:
                return cls._response_field(part, "text", "")
            if not part and isinstance(delta, str):
                return delta
        if event_type == "message.delta":
            content = cls._response_field(delta, "content")
            return content if isinstance(content, str) else ""
        return ""

    @staticmethod
    def _normalize_chat_completion_content(content: Any) -> str:
        """兼容 message.content 为 str 或多段 content part 列表。

        🔥 自适应兼容多种网关的响应格式：
        1. 标准 OpenAI: content 是 str
        2. OpenAI 新协议: content 是 list[{type, text}]
        3. DeepSeek-R1: content 是 str，但 message.reasoning_content 单独存在
        4. 部分网关: content 是 list，包含 thinking/reasoning 类型 part
        5. 极端情况: content 是 None（空回复）
        """
        if content is None:
            return ""
        if isinstance(content, str):
            return content.strip()

        if isinstance(content, list):
            parts: list[str] = []
            for item in content:
                if isinstance(item, dict):
                    item_type = (item.get("type") or "").lower()
                    # 🔥 跳过推理/思考/拒绝类型的 content part
                    # DeepSeek-R1: reasoning_content 在 message 级别，不在 content part 中
                    # 但部分网关会把 thinking 放在 content part 里
                    if item_type in ("reasoning", "thinking", "refusal", "thought"):
                        continue
                    text_val = item.get("text")
                    if isinstance(text_val, str) and text_val.strip():
                        parts.append(text_val)
                else:
                    if getattr(item, "type", "") in ("thinking", "reasoning", "thought", "refusal"):
                        continue
                    text_attr = getattr(item, "text", None)
                    if isinstance(text_attr, str) and text_attr.strip():
                        parts.append(text_attr)
            return "\n".join(parts).strip()

        return str(content).strip()

    @staticmethod
    def _extract_text_from_response(response: Any) -> str:
        if not getattr(response, "choices", None):
            return ""

        message = getattr(response.choices[0], "message", None)
        content = getattr(message, "content", None)
        result = OpenAIProvider._normalize_chat_completion_content(content)

        # 🔥 DeepSeek-R1 等模型：正文在 message.content，思考在 message.reasoning_content
        # reasoning_content 不需要返回给调用方（已经由 llm_output_sanitize 处理）
        # 但如果 content 为空且 reasoning_content 不为空，说明模型只输出了思考没有正文
        if not result.strip():
            reasoning = getattr(message, "reasoning_content", None)
            if reasoning and isinstance(reasoning, str) and reasoning.strip():
                logger.debug("message.content 为空但有 reasoning_content，模型可能只输出了推理")

        return result

    @staticmethod
    def _extract_text_from_stream_chunk(chunk: Any) -> str:
        if not getattr(chunk, "choices", None):
            return ""

        delta = getattr(chunk.choices[0], "delta", None)
        if getattr(delta, "reasoning_content", None) or getattr(delta, "reasoning", None):
            report_thinking()
        content = getattr(delta, "content", None)
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            if any(OpenAIProvider._response_field(part, "type") in ("thinking", "reasoning", "thought") for part in content):
                report_thinking()
            return OpenAIProvider._normalize_chat_completion_content(content)
        return ""

    async def _generate_via_stream(self, request_kwargs: dict[str, Any]) -> tuple[str, TokenUsage]:
        stream = await self.async_client.chat.completions.create(
            **{**request_kwargs, "stream": True}
        )

        parts: list[str] = []
        input_tokens = 0
        output_tokens = 0

        async for chunk in stream:
            content = self._extract_text_from_stream_chunk(chunk)
            if content:
                parts.append(content)

            usage = getattr(chunk, "usage", None)
            if usage is not None:
                input_tokens = getattr(usage, "prompt_tokens", 0) or 0
                output_tokens = getattr(usage, "completion_tokens", 0) or 0

        content = "".join(parts).strip()
        if not content:
            raise RuntimeError("API returned empty content")

        return content, TokenUsage(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
