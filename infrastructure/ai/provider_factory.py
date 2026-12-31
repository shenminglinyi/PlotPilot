from __future__ import annotations

import hashlib
import logging
import time
import threading
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import AsyncIterator, Optional

from application.ai.llm_control_service import LLMControlService, LLMProfile
from application.ai.trace_context import (
    content_hash,
    ensure_trace,
    preview_text,
    prompt_preview,
    prompt_to_hash_payload,
)
from domain.ai.errors import LLMNotConfiguredError
from domain.ai.services.llm_service import GenerationConfig, GenerationResult, LLMService
from domain.ai.value_objects.prompt import Prompt
from infrastructure.ai.config.settings import Settings
from infrastructure.ai.network import DEFAULT_ENDPOINTS
from infrastructure.ai.providers.anthropic_provider import AnthropicProvider
from infrastructure.ai.providers.gemini_provider import GeminiProvider
from infrastructure.ai.providers.openai_provider import OpenAIProvider
from infrastructure.ai.trace_recorder import get_trace_recorder


_DEFAULT_CONFIG = GenerationConfig()
logger = logging.getLogger(__name__)


class LLMProviderFactory:
    def __init__(self, control_service: Optional[LLMControlService] = None):
        self.control_service = control_service or LLMControlService()

    def create_from_profile(self, profile: Optional[LLMProfile]) -> LLMService:
        # 不再退回 MockProvider：未配置时直接报错，让失败冒到调用方，
        # 避免「生成完成」的假象（mock 只保留给测试/离线评估脚本显式使用）
        if profile is None:
            raise LLMNotConfiguredError(
                "未找到任何 LLM 配置：请在前台「LLM 控制」中添加并激活一个模型档案"
            )

        resolved = self.control_service.resolve_profile(profile)
        if not resolved.api_key.strip() or not resolved.model.strip():
            raise LLMNotConfiguredError(
                f"当前激活配置「{resolved.name}」缺少 API Key 或模型名，无法创建 Provider；"
                "请在前台「LLM 控制」中补全后重试"
            )

        settings = self._profile_to_settings(resolved)
        if resolved.protocol == "anthropic":
            return AnthropicProvider(settings)
        if resolved.protocol == "gemini":
            return GeminiProvider(settings)
        return OpenAIProvider(settings)

    def create_active_provider(self) -> LLMService:
        return self.create_from_profile(self.control_service.resolve_active_profile())

    def create_from_profile_id(self, profile_id: str) -> LLMService:
        """根据档案 ID 创建 Provider；未找到时直接报错（不再退回 mock）。"""
        try:
            config = self.control_service.get_config()
            profile = next((p for p in config.profiles if p.id == profile_id), None)
        except Exception:
            profile = None
        if profile is None:
            raise LLMNotConfiguredError(f"未找到 LLM 档案 {profile_id}，无法创建独立 Provider")
        return self.create_from_profile(profile)

    def _profile_to_settings(self, profile: LLMProfile) -> Settings:
        return Settings(
            default_model=profile.model,
            default_temperature=profile.temperature,
            default_max_tokens=profile.max_tokens,
            api_key=profile.api_key,
            base_url=profile.base_url or None,
            network=profile.network,
            api_id=profile.api_id,
            thinking_mode=profile.thinking_mode,
            timeout_seconds=profile.timeout_seconds,
            extra_headers=profile.extra_headers,
            extra_query=profile.extra_query,
            extra_body=profile.extra_body,
            provider_name=profile.name,
            protocol=profile.protocol,
            use_legacy_chat_completions=profile.use_legacy_chat_completions,
        )


@dataclass
class _ProviderEntry:
    key: bytes
    provider: LLMService
    users: int = 0


class DynamicLLMService(LLMService):
    """每个任务角色复用连接池。档案变化时，已有请求持有旧连接直到结束。"""

    def __init__(self, factory: Optional[LLMProviderFactory] = None):
        self.factory = factory or LLMProviderFactory()
        # API 和后台工作线程各自持有事件循环，异步 HTTP 连接不能跨线程借用。
        self._local = threading.local()

    @property
    def _providers(self) -> dict[str, _ProviderEntry]:
        if not hasattr(self._local, "providers"):
            self._local.providers = {}
        return self._local.providers

    async def close_worker_clients(self) -> None:
        """工作线程退出前，在其原事件循环上清理本线程的连接池。"""
        await self.aclose()

    @asynccontextmanager
    async def _acquire_provider(self, config: GenerationConfig) -> AsyncIterator[LLMService]:
        role = (config.model_role or "main").strip()
        if role not in ("cheap", "knowledge"):
            role = "main"
        control = self.factory.control_service
        profile = control.resolve_active_profile() if role == "main" else control.resolve_role_profile(role)
        # 对完整档案做指纹，避免密钥前缀相同或高级参数变化时错误复用。
        key = b""
        if profile:
            endpoint = profile.base_url or DEFAULT_ENDPOINTS[profile.protocol]
            route = profile.network.proxy_for(endpoint)
            key = hashlib.sha256(repr((profile.model_dump_json(), profile.network.mode, route)).encode()).digest()
        old = self._providers.get(role)
        if old is None or old.key != key:
            entry = _ProviderEntry(key, self.factory.create_from_profile(profile))
            self._providers[role] = entry
        else:
            entry = old
        entry.users += 1
        try:
            if old is not None and old is not entry and not old.users:
                await self._close_provider(old.provider)
            yield entry.provider
        finally:
            entry.users -= 1
            if not entry.users and self._providers.get(role) is not entry:
                await self._close_provider(entry.provider)

    async def _close_provider(self, provider: LLMService) -> None:
        try:
            if hasattr(provider, "aclose"):
                await provider.aclose()
            else:
                self._close_sync_clients(provider)
                await self._close_async_clients(provider)
        except Exception as exc:
            logger.debug("关闭旧 Provider 失败: %s", exc)

    @staticmethod
    def _close_sync_clients(provider: LLMService) -> None:
        for attr in ("_http_client_sync",):
            client = getattr(provider, attr, None)
            if client is not None and hasattr(client, "is_closed") and not client.is_closed:
                client.close()

    @staticmethod
    async def _close_async_clients(provider: LLMService) -> None:
        for attr in ("_http_client_async", "_http_client", "_stream_http_client"):
            client = getattr(provider, attr, None)
            if client is not None and hasattr(client, "aclose"):
                await client.aclose()

    @staticmethod
    def _merge_config(config: GenerationConfig, provider: LLMService) -> GenerationConfig:
        settings = getattr(provider, "settings", None)
        if settings is None:
            return config

        model = config.model
        if not model or model == _DEFAULT_CONFIG.model:
            model = settings.default_model

        max_tokens = config.max_tokens
        if max_tokens == _DEFAULT_CONFIG.max_tokens:
            max_tokens = settings.default_max_tokens
        else:
            max_tokens = min(max_tokens, settings.default_max_tokens)

        temperature = config.temperature
        if temperature == _DEFAULT_CONFIG.temperature:
            temperature = settings.default_temperature

        return GenerationConfig(
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            response_format=config.response_format,
            model_role=config.model_role,
        )

    @staticmethod
    def _request_metadata(
        provider: LLMService,
        effective_config: GenerationConfig,
        *,
        stream: bool = False,
    ) -> tuple[str, str, str, dict]:
        settings = getattr(provider, "settings", None)
        provider_label = provider.__class__.__name__
        generation_profile = getattr(settings, "provider_name", None) or provider_label
        model = effective_config.model or getattr(settings, "default_model", "")
        metadata = {
            "provider": provider_label,
            "protocol": getattr(settings, "protocol", None),
            "base_url": getattr(settings, "base_url", None),
            "temperature": effective_config.temperature,
            "max_tokens": effective_config.max_tokens,
            "response_format": effective_config.response_format,
        }
        if stream:
            metadata["stream"] = True
        return provider_label, generation_profile, model, metadata

    async def generate(self, prompt: Prompt, config: GenerationConfig) -> GenerationResult:
        async with self._acquire_provider(config) as provider:
            return await self._generate(provider, prompt, self._merge_config(config, provider))

    async def _generate(
        self, provider: LLMService, prompt: Prompt, effective_config: GenerationConfig,
    ) -> GenerationResult:
        trace = ensure_trace(operation="llm_generate", metadata={"entry": "DynamicLLMService.generate"})
        request_span_id = trace.new_span_id("llm-request")
        recorder = get_trace_recorder()
        _, generation_profile, model, request_metadata = self._request_metadata(provider, effective_config)

        recorder.record_span(
            phase="llm_request",
            trace_context=trace,
            span_id=request_span_id,
            stage=trace.stage,
            stage_label=trace.stage_label,
            node_type="llm",
            model=model,
            generation_profile=generation_profile,
            prompt_hash=content_hash(prompt_to_hash_payload(prompt)),
            prompt_preview=prompt_preview(prompt),
            prompt_full=prompt_to_hash_payload(prompt),
            metadata=request_metadata,
        )
        started = time.perf_counter()
        try:
            result = await provider.generate(prompt, effective_config)
        except Exception as exc:
            recorder.record_span(
                phase="error",
                trace_context=trace,
                parent_span_id=request_span_id,
                stage=trace.stage,
                stage_label=trace.stage_label,
                node_type="llm",
                model=model,
                generation_profile=generation_profile,
                latency_ms=int((time.perf_counter() - started) * 1000),
                error=str(exc),
                metadata={**request_metadata, "stage": "provider.generate"},
            )
            raise

        usage = getattr(result, "token_usage", None)
        content = getattr(result, "content", "") or ""
        recorder.record_span(
            phase="llm_response",
            trace_context=trace,
            parent_span_id=request_span_id,
            stage=trace.stage,
            stage_label=trace.stage_label,
            node_type="llm",
            model=model,
            generation_profile=generation_profile,
            response_hash=content_hash(content),
            response_preview=preview_text(content),
            response_full=content,
            token_input=getattr(usage, "input_tokens", None),
            token_output=getattr(usage, "output_tokens", None),
            latency_ms=int((time.perf_counter() - started) * 1000),
            metadata={**request_metadata, "content_length": len(content)},
        )
        return result

    async def stream_generate(self, prompt: Prompt, config: GenerationConfig) -> AsyncIterator[str]:
        async with self._acquire_provider(config) as provider:
            async for chunk in self._stream_generate(provider, prompt, self._merge_config(config, provider)):
                yield chunk

    async def _stream_generate(
        self, provider: LLMService, prompt: Prompt, effective_config: GenerationConfig,
    ) -> AsyncIterator[str]:
        trace = ensure_trace(
            operation="llm_stream_generate",
            metadata={"entry": "DynamicLLMService.stream_generate"},
        )
        request_span_id = trace.new_span_id("llm-stream-request")
        recorder = get_trace_recorder()
        _, generation_profile, model, request_metadata = self._request_metadata(
            provider,
            effective_config,
            stream=True,
        )

        recorder.record_span(
            phase="llm_request",
            trace_context=trace,
            span_id=request_span_id,
            stage=trace.stage,
            stage_label=trace.stage_label,
            node_type="llm",
            model=model,
            generation_profile=generation_profile,
            prompt_hash=content_hash(prompt_to_hash_payload(prompt)),
            prompt_preview=prompt_preview(prompt),
            prompt_full=prompt_to_hash_payload(prompt),
            metadata=request_metadata,
        )
        started = time.perf_counter()
        response_parts: list[str] = []
        preview_parts: list[str] = []
        preview_chars = 0
        total_chars = 0
        first_text_ms = None
        chunk_count = 0
        largest_chunk = 0
        try:
            async for chunk in provider.stream_generate(prompt, effective_config):
                if chunk:
                    if first_text_ms is None:
                        first_text_ms = int((time.perf_counter() - started) * 1000)
                        logger.info("LLM stream first text model=%s elapsed_ms=%d chars=%d",
                                    model, first_text_ms, len(chunk))
                    chunk_count += 1
                    largest_chunk = max(largest_chunk, len(chunk))
                    response_parts.append(chunk)
                    total_chars += len(chunk)
                    if preview_chars < 320:
                        preview_parts.append(chunk)
                        preview_chars += len(chunk)
                yield chunk
        except Exception as exc:
            recorder.record_span(
                phase="error",
                trace_context=trace,
                parent_span_id=request_span_id,
                stage=trace.stage,
                stage_label=trace.stage_label,
                node_type="llm",
                model=model,
                generation_profile=generation_profile,
                latency_ms=int((time.perf_counter() - started) * 1000),
                error=str(exc),
                metadata={**request_metadata, "stage": "provider.stream_generate"},
            )
            raise
        else:
            content_for_hash = "".join(response_parts)
            recorder.record_span(
                phase="llm_response",
                trace_context=trace,
                parent_span_id=request_span_id,
                stage=trace.stage,
                stage_label=trace.stage_label,
                node_type="llm",
                model=model,
                generation_profile=generation_profile,
                response_hash=content_hash(content_for_hash),
                response_preview=preview_text("".join(preview_parts)),
                response_full=content_for_hash,
                latency_ms=int((time.perf_counter() - started) * 1000),
                metadata={
                    **request_metadata, "content_length": total_chars,
                    "first_text_ms": first_text_ms, "chunk_count": chunk_count,
                    "largest_chunk_chars": largest_chunk,
                },
            )

    async def aclose(self) -> None:
        """异步关闭缓存 Provider。"""
        entries = list(self._providers.values())
        self._providers.clear()
        for entry in entries:
            if not entry.users:
                await self._close_provider(entry.provider)
