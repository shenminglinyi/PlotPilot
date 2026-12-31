"""在 HTTP 边界验证实际 SDK 请求，覆盖 Python 3.14 的 Responses 类型解码问题。"""
import json

import httpx
import pytest

from application.ai.thinking_status import observe_thinking
from application.ai.llm_control_service import LLMControlService, LLMProfile
from domain.ai.services.llm_service import GenerationConfig
from domain.ai.value_objects.prompt import Prompt
from infrastructure.ai.provider_factory import DynamicLLMService, LLMProviderFactory


@pytest.fixture
def requests(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "*")
    records = []

    async def respond(request: httpx.Request):
        body = json.loads(request.content)
        records.append((request, body))
        responses = request.url.path.endswith("/responses")
        if body["model"] == "invalid":
            return httpx.Response(400, json={"error": {"message": "bad model"}})
        if body.get("stream"):
            events = [
                {"type": "response.reasoning_text.delta", "delta": "hidden"},
                {"type": "response.output_text.delta", "delta": "正文"},
            ] if responses else [
                {"choices": [{"delta": {"reasoning_content": "hidden"}}]},
                {"choices": [{"delta": {"content": "正文"}}]},
            ]
            if body["model"] == "empty":
                events.pop()
            text = "".join("data: " + json.dumps(event) + "\n\n" for event in events)
            return httpx.Response(200, headers={"Content-Type": "text/event-stream"}, text=text + "data: [DONE]\n\n")
        if responses:
            return httpx.Response(200, json={
                "output": [{"type": "message", "content": [{"type": "output_text", "text": "正文"}]}],
                "usage": {"input_tokens": 5, "output_tokens": 2},
            })
        return httpx.Response(200, json={
            "choices": [{"message": {"content": "正文"}}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 2},
        })

    class GatewayClient(httpx.AsyncClient):
        def __init__(self, **kwargs):
            super().__init__(transport=httpx.MockTransport(respond), **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", GatewayClient)
    return records


@pytest.mark.parametrize(("base", "model", "api", "path"), [
    ("https://ark.cn-beijing.volces.com/api/plan/v3", "ark-code-latest", "", "/api/plan/v3/chat/completions"),
    ("https://ark.cn-beijing.volces.com/api/coding/v3/", "ark-code-latest", "", "/api/coding/v3/chat/completions"),
    ("https://ark.cn-beijing.volces.com/api/v3/chat/completions", "ep-1", "", "/api/v3/chat/completions"),
    ("https://ark.cn-beijing.volces.com/api/plan/v3", "ark-code-latest", "openai_responses", "/api/plan/v3/responses"),
    ("https://gateway.example/v1", "deepseek-v4-flash", "", "/v1/chat/completions"),
    ("https://gateway.example/v1/responses/", "custom", "", "/v1/responses"),
    ("https://api.openai.com/v1", "gpt-5", "", "/v1/responses"),
    ("https://api.openai.com/v1", "gpt-5", "openai_chat", "/v1/chat/completions"),
    ("https://api.deepseek.com/v1", "deepseek-v4-flash", "", "/responses"),
    ("https://api.deepseek.com/v1", "deepseek-flash", "", "/v1/chat/completions"),
    ("https://api.deepseek.com/v1", "deepseek-flash", "openai_responses", "/responses"),
    ("https://ark.cn-beijing.volces.com/api/v3", "doubao-seed-2-1-pro-260628", "", "/api/v3/chat/completions"),
    ("https://api.deepseek.com/v1", "deepseek-chat", "", "/v1/chat/completions"),
])
async def test_probe_stream_and_generate_use_same_api(requests, base, model, api, path):
    profile = LLMProfile(
        id="a", name="主力模型", preset_key="deepseek", base_url=base, api_id=api,
        api_key=" demo ", model=model, max_tokens=4096, extra_body={"top_p": 0.8},
        extra_headers={"X-Provider": "sample"}, extra_query={"region": "test"},
    )
    service = LLMControlService()
    factory = LLMProviderFactory(service)
    probe = await service.test_profile_model(profile, factory.create_from_profile)
    assert probe.ok, probe.error
    assert probe.preview == "正文"
    assert probe.api_id == ("openai_responses" if path.endswith("/responses") else "openai_chat")

    provider = factory.create_from_profile(profile)
    prompt = Prompt(system="系统", user="用户")
    fmt = {"type": "json_schema", "json_schema": {"name": "story", "schema": {"type": "object"}}}
    config = DynamicLLMService._merge_config(GenerationConfig(response_format=fmt), provider)
    try:
        result = await provider.generate(prompt, config)
        assert result.content == "正文"
        assert result.token_usage.input_tokens == 5
        states = []
        with observe_thinking(states.append):
            assert [s async for s in provider.stream_generate(prompt, config)] == ["正文"]
        assert states == [True, False]
    finally:
        await provider.aclose()

    assert len(requests) == 3
    for index, (request, body) in enumerate(requests):
        if model == "ark-code-latest" and path.endswith("/chat/completions") and "volces.com" in base:
            assert body["thinking"] == {"type": "disabled"}
        assert request.url.path == path
        assert request.url.params["region"] == "test"
        assert request.headers["Authorization"] == "Bearer demo"
        assert request.headers["X-Provider"] == "sample"
        assert body["model"] == model
        assert body["top_p"] == 0.8
        assert body.get("stream", False) == (index != 1)
        expected_tokens = 2048 if index == 0 else 4096
        if path.endswith("/responses"):
            assert body["max_output_tokens"] == expected_tokens
            if index:
                assert body["text"]["format"]["name"] == "story"
                assert body["instructions"] == "系统"
        else:
            assert body["max_tokens"] == expected_tokens
            if index:
                assert body["response_format"] == fmt
                assert body["messages"][0] == {"role": "system", "content": "系统"}


@pytest.mark.parametrize("model", ["invalid", "empty"])
async def test_no_hidden_protocol_change_or_false_success(requests, model):
    service = LLMControlService()
    factory = LLMProviderFactory(service)
    profile = LLMProfile(id="a", name="主力模型", api_key="fake", model=model, preset_key="openai-official")
    error = await service.test_profile_model(profile, factory.create_from_profile)
    assert not error.ok
    assert error.error
    ok = await service.test_profile_model(profile.model_copy(update={"model": "gpt-5"}), factory.create_from_profile)
    assert ok.ok
    assert [request.url.path for request, _ in requests] == ["/v1/responses", "/v1/responses"]
