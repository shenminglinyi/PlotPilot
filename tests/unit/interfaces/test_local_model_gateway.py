import httpx
import pytest
from fastapi import HTTPException

from application.ai.llm_control_service import LLMControlService, LLMProfile
from infrastructure.ai.url_utils import is_local_openai_endpoint
from interfaces.api.v1.core.settings import EmbeddingConfigUpdate, test_embedding_connection as probe


@pytest.mark.parametrize("host", ["localhost.example.org", "127.0.0.1@evil.example", "user@localhost", "localhost:bad"])
def test_lookalikes_require_credentials(host):
    assert not is_local_openai_endpoint("http://" + host + "/v1")


def test_local_token_is_runtime_only():
    draft = LLMProfile(id="a", name="local", preset_key="lm-studio", model="test")
    result = LLMControlService().resolve_profile(draft)
    assert result.api_key == "lm-studio"
    assert draft.api_key == ""


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [200, 401])
async def test_embedding_check(monkeypatch, status):
    seen = []

    async def send(self, request, **kwargs):
        assert str(request.url) == "http://localhost:1234/v1/embeddings"
        assert request.headers["authorization"] == "Bearer lm-studio"
        seen.append(request)
        return httpx.Response(status, request=request, json={
            "data": [{"index": i, "embedding": [1.0, 2.0]} for i in range(len(seen))],
            "error": "secret",
        })

    monkeypatch.setenv("OPENAI_API_KEY", "cloud-key")
    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    body = EmbeddingConfigUpdate(base_url="http://localhost:1234/v1/embeddings", model="demo")
    if status == 200:
        assert await probe(body) == {"dimension": 2}
        assert len(seen) == 2
    else:
        with pytest.raises(HTTPException) as e:
            await probe(body)
        assert "密钥无效" in e.value.detail
        assert "secret" not in e.value.detail
