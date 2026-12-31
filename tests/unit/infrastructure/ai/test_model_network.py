import asyncio
from urllib import request

import httpx
import pytest
from pydantic import ValidationError

from application.ai.llm_control_service import LLMControlService
from domain.ai.services.llm_service import GenerationConfig
from domain.ai.value_objects.prompt import Prompt
from infrastructure.ai.network import ModelNetwork
from infrastructure.ai.openai_embedding_service import OpenAIEmbeddingService
from infrastructure.ai.provider_factory import LLMProviderFactory
from interfaces.api.v1.workbench.llm_control import ModelListRequest, list_models


def test_system_proxy_and_bypass(monkeypatch):
    monkeypatch.setattr(request, "getproxies", lambda: {"https": "http://proxy:8080", "all": "socks5://proxy:1080"})
    monkeypatch.setattr(request, "proxy_bypass", lambda host: host == "skip.test")
    policy = ModelNetwork()
    assert policy.proxy_for("https://remote.test/v1") == "http://proxy:8080"
    assert policy.proxy_for("http://remote.test/v1") == "socks5://proxy:1080"
    assert policy.proxy_for("https://skip.test") is None
    assert ModelNetwork(mode="direct").proxy_for("https://remote.test") is None
    for url in ("http://localhost:1234", "http://127.0.0.2", "http://[::1]", "http://[::ffff:127.0.0.1]"):
        assert policy.proxy_for(url) is None
        assert ModelNetwork(mode="custom", url="http://proxy:8080").proxy_for(url) is None


@pytest.mark.parametrize("url", ["", "proxy:80", "ftp://proxy:80", "https://proxy:70000", "http://user:pass@proxy:80"])
def test_invalid_custom_proxy(url):
    with pytest.raises(ValidationError):
        ModelNetwork(mode="custom", url=url)


@pytest.mark.parametrize("scheme", ["http", "https", "socks5"])
async def test_proxy_client_construction(scheme):
    policy = ModelNetwork(mode="custom", url=scheme + "://127.0.0.1:1080")
    options = policy.client_options("https://remote.test")
    assert options["proxy"] == policy.url and options["verify"].check_hostname
    async with httpx.AsyncClient(**options):
        pass


@pytest.mark.parametrize("mode", ["system", "custom"])
async def test_models_probe_generation_and_embeddings_use_the_same_proxy(mode, monkeypatch):
    paths = []

    async def proxy(reader, writer):
        headers = await reader.readuntil(b"\r\n\r\n")
        for line in headers.splitlines():
            if line.lower().startswith(b"content-length:"):
                await reader.readexactly(int(line.split(b":")[1]))
        path = headers.split()[1].decode()
        paths.append(path)
        mime = "application/json"
        if path.endswith("/models"):
            body = '{"data":[{"id":"mock"}]}'
        elif path.endswith("/embeddings"):
            body = '{"data":[{"object":"embedding","index":0,"embedding":[0.2,0.5]}]}'
        else:
            mime = "text/event-stream"
            body = 'data: {"choices":[{"index":0,"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n'
        writer.write(f"HTTP/1.1 200 OK\r\nContent-Type: {mime}\r\nConnection: close\r\n\r\n{body}".encode())
        await writer.drain()
        writer.close()

    async with await asyncio.start_server(proxy, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        proxy_url = f"http://127.0.0.1:{port}"
        monkeypatch.setenv("HTTP_PROXY", proxy_url)
        monkeypatch.setenv("NO_PROXY", "localhost")
        policy = ModelNetwork() if mode == "system" else ModelNetwork(mode="custom", url=proxy_url)
        root = "http://remote.invalid/v1"
        profile = ModelListRequest(network=policy, base_url=root, api_key="fake", model="mock")
        assert (await list_models(profile)).items[0].id == "mock"
        service = LLMControlService()
        factory = LLMProviderFactory(service)
        result = await service.test_profile_model(profile, factory.create_from_profile)
        assert result.ok, result.error
        assert result.network_route == ("系统代理" if mode == "system" else "自定义代理")
        provider = factory.create_from_profile(profile)
        embedding = OpenAIEmbeddingService("fake", root, "mock", network=policy)
        try:
            assert [s async for s in provider.stream_generate(Prompt("sys", "test"), GenerationConfig())] == ["ok"]
            assert await embedding._vectors("test") == [[0.2, 0.5]]
        finally:
            await provider.aclose()
            await embedding._http_client.aclose()
        assert paths == [root + path for path in ("/models", "/chat/completions", "/chat/completions", "/embeddings")]


async def test_https_proxy_failure_does_not_retry_direct(monkeypatch):
    from httpcore._backends.auto import AutoBackend

    destinations = []

    async def reject(self, host, port, *args, **kwargs):
        destinations.append((host, port))
        raise RuntimeError("test connection blocked")

    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9876")
    monkeypatch.setenv("NO_PROXY", "localhost")
    monkeypatch.setattr(AutoBackend, "connect_tcp", reject)
    url = "https://example.invalid/v1"
    for mode in ("system", "direct"):
        async with httpx.AsyncClient(**ModelNetwork(mode=mode).client_options(url)) as client:
            with pytest.raises(RuntimeError, match="test connection blocked"):
                await client.get(url)
    assert destinations == [("127.0.0.1", 9876), ("example.invalid", 443)]
