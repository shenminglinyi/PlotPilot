# -*- coding: utf-8 -*-
"""Tauri 侧车进程入口：由 PyInstaller 打成 plotpilot-backend.exe。

参数：监听端口（与 Rust 传入一致）。
"""
from __future__ import annotations

import asyncio
import os
import sys


def _ensure_project_root_on_path() -> None:
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if base not in sys.path:
        sys.path.insert(0, base)


def _ensure_stdio_for_uvicorn_logging() -> None:
    """PyInstaller --noconsole（Windows GUI 子系统）下 stdout/stderr 可能为 None。
    uvicorn 默认日志 formatter 会执行 sys.stdout.isatty()，否则会触发 AttributeError。
    """
    if sys.stdout is None:
        sys.stdout = open(
            os.devnull, "w",
            encoding="utf-8",
            errors="replace",
        )
    if sys.stderr is None:
        sys.stderr = open(
            os.devnull, "w",
            encoding="utf-8",
            errors="replace",
        )


async def _check_ark_decoding() -> None:
    """触发冻结包中 SDK 的 JSON 和 SSE 解码，全程走内存传输。"""
    import json
    import httpx
    from domain.ai.services.llm_service import GenerationConfig
    from domain.ai.value_objects.prompt import Prompt
    from infrastructure.ai.config.settings import Settings
    from infrastructure.ai.providers.openai_provider import OpenAIProvider

    model = "doubao-seed-2-1-pro-260628"
    for api, path in (("", "/api/v3/chat/completions"), ("openai_responses", "/api/v3/responses")):
        def respond(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content)
            if request.url.path != path or body["model"] != model:
                raise RuntimeError(f"Ark routing failed: {request.url.path}")
            if body.get("stream"):
                event = ({"type": "response.output_text.delta", "delta": "ok"} if api
                         else {"choices": [{"delta": {"content": "ok"}}]})
                return httpx.Response(200, headers={"Content-Type": "text/event-stream"},
                                      text=f"data: {json.dumps(event)}\n\ndata: [DONE]\n\n")
            if api:
                return httpx.Response(200, json={"output": [
                    {"type": "message", "content": [{"type": "output_text", "text": "ok"}]}
                ]})
            return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

        provider = OpenAIProvider(Settings(
            api_key="offline-check", default_model=model, api_id=api,
            base_url="https://ark.cn-beijing.volces.com/api/v3",
        ))
        try:
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as transport:
                provider.async_client = provider.async_client.with_options(http_client=transport)
                prompt, config = Prompt(system="test", user="test"), GenerationConfig()
                reply = await provider.generate(prompt, config)
                chunks = [chunk async for chunk in provider.stream_generate(prompt, config)]
                if reply.content != "ok" or "".join(chunks) != "ok":
                    raise RuntimeError(f"Ark decoding failed: {path}")
        finally:
            await provider.aclose()


async def _check_providers() -> None:
    """离线构造真实的 SDK 客户端，及早发现打包缺件或 HTTP 依赖不兼容。"""
    from infrastructure.ai.config.settings import Settings
    from infrastructure.ai.providers.anthropic_provider import AnthropicProvider
    from infrastructure.ai.providers.gemini_provider import GeminiProvider
    from infrastructure.ai.providers.openai_provider import OpenAIProvider

    for provider in (AnthropicProvider, OpenAIProvider, GeminiProvider):
        client = provider(Settings(api_key="offline-check", default_model="offline-check"))
        await client.aclose()
        print(f"[freeze] {provider.__name__} OK")
    await _check_ark_decoding()
    print("[freeze] Ark JSON/SSE OK")


def main() -> None:
    _ensure_project_root_on_path()
    _ensure_stdio_for_uvicorn_logging()

    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    os.environ.setdefault("HF_DATASETS_OFFLINE", "1")

    if sys.argv[1:2] == ["--check-providers"]:
        if len(sys.argv) > 2:
            from interfaces.api.settings import APP_RELEASE_VERSION

            if APP_RELEASE_VERSION != sys.argv[2]:
                raise SystemExit(f"Backend version mismatch: {APP_RELEASE_VERSION} != {sys.argv[2]}")
        asyncio.run(_check_providers())
        return

    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8005

    # 必须显式导入：PyInstaller 不会从 "interfaces.main:app" 字符串里追踪业务包
    import interfaces.main  # noqa: F401

    import uvicorn

    uvicorn.run(
        "interfaces.main:app",
        host="127.0.0.1",
        port=port,
        log_level="info",
    )


if __name__ == "__main__":
    import multiprocessing

    multiprocessing.freeze_support()
    main()
