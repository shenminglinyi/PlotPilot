"""验证模型列表实际访问的地址与推理使用的网关根路径一致。"""

import httpx
import pytest

from interfaces.api.v1.workbench.llm_control import ModelListRequest, list_models


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("base_url", "expected"),
    [
        ("", "https://api.openai.com/v1/models"),
        ("api.openai.com/", "https://api.openai.com/v1/models"),
        ("https://api.deepseek.com", "https://api.deepseek.com/v1/models"),
        # 自定义网关可以直接在根路径提供服务，不能擅自添加 /v1。
        ("https://gateway.example/", "https://gateway.example/models"),
        ("https://gateway.example/v1", "https://gateway.example/v1/models"),
        ("https://gateway.example/v1/responses", "https://gateway.example/v1/models"),
        ("https://gateway.example/v1/models/", "https://gateway.example/v1/models"),
        ("https://ark.cn-beijing.volces.com/api/v3", "https://ark.cn-beijing.volces.com/api/v3/models"),
        (
            "https://ark.cn-beijing.volces.com/api/plan/v3/chat/completions",
            "https://ark.cn-beijing.volces.com/api/plan/v3/models",
        ),
        (
            "https://ark.cn-beijing.volces.com/api/coding/v3/",
            "https://ark.cn-beijing.volces.com/api/coding/v3/models",
        ),
    ],
)
async def test_openai_model_list_url(monkeypatch, base_url, expected):
    async def get(self, url, **kwargs):
        assert url == expected
        return httpx.Response(200, request=httpx.Request("GET", url), json={"data": [{"id": "demo"}]})

    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    result = await list_models(ModelListRequest(protocol="openai", base_url=base_url, api_key="test"))
    assert [item.id for item in result.items] == ["demo"]


@pytest.mark.asyncio
@pytest.mark.parametrize("host,bearer", [
    ("api.minimaxi.com", True), ("api.minimax.cn", True), ("api.minimax.cn.example.org", False),
])
async def test_anthropic_model_auth(monkeypatch, host, bearer):
    async def get(self, url, headers):
        assert ("Authorization" in headers) is bearer
        assert ("x-api-key" in headers) is not bearer
        return httpx.Response(200, request=httpx.Request("GET", url), json={"data": []})

    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    await list_models(ModelListRequest(protocol="anthropic", base_url=f"https://{host}/anthropic", api_key="test"))
