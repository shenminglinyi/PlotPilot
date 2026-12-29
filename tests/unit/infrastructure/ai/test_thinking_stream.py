import asyncio

import pytest

from application.ai.thinking_status import observe_thinking, report_thinking, track_thinking
from infrastructure.ai.config.settings import Settings
from infrastructure.ai.providers.anthropic_provider import AnthropicProvider
from infrastructure.ai.providers.gemini_provider import GeminiProvider
from infrastructure.ai.providers.thinking import request_options
from interfaces.api.thinking_stream import with_thinking, thinking_frame


@pytest.mark.parametrize("model,api,off,on", [
    ("ark-code-latest", "openai_chat", {"thinking": {"type": "disabled"}}, {"thinking": {"type": "enabled"}}),
    ("ark-code-latest", "openai_responses", {"reasoning": {"effort": "minimal"}}, {"reasoning": {"effort": "medium"}}),
    ("deepseek-v4-flash", "openai_responses", {"reasoning": {"effort": "none"}}, {"reasoning": {"effort": "high"}}),
    ("gpt-5.1", "openai_chat", {"reasoning_effort": "none"}, {"reasoning_effort": "medium"}),
    ("qwen3-32b", "openai_chat", {"enable_thinking": False}, {"enable_thinking": True}),
    ("claude-opus-4-6", "anthropic", {"thinking": {"type": "disabled"}}, {"thinking": {"type": "adaptive"}}),
    ("gemini-2.5-flash", "gemini", {"thinkingConfig": {"thinkingBudget": 0, "includeThoughts": False}},
     {"thinkingConfig": {"thinkingBudget": -1, "includeThoughts": True}}),
    ("other", "openai_chat", {}, {}),
])
def test_model_options(model, api, off, on):
    settings = Settings(base_url="https://ark.cn-beijing.volces.com/api/plan/v3")
    assert request_options(settings, model, api, 4096) == off
    settings.thinking_mode = "auto"
    assert request_options(settings, model, api, 4096) == {}
    settings.thinking_mode = "on"
    assert request_options(settings, model, api, 4096) == on
    settings.extra_body = {"thinking": {"type": "disabled"}}
    assert request_options(settings, model, api, 4096) == {}


def test_native_events_are_signals_only():
    states = []
    with observe_thinking(states.append):
        claude = object.__new__(AnthropicProvider)
        assert not claude._parse_sse_event('data: {"type":"content_block_delta","delta":{"type":"thinking_delta","thinking":"private"}}')
        gemini = object.__new__(GeminiProvider)
        parts = [{"thought": True, "text": "private"}, {"text": "正文"}]
        assert gemini._extract_text({"candidates": [{"content": {"parts": parts}}]}) == "正文"
    assert states == [True, True]


@pytest.mark.asyncio
async def test_signal_while_waiting_and_cancel():
    closed = asyncio.Event()
    proceed = asyncio.Event()

    @track_thinking
    async def generate():
        try:
            report_thinking()
            report_thinking()
            await proceed.wait()
            yield "正文"
        finally:
            closed.set()

    stream = with_thinking(generate())
    assert await asyncio.wait_for(anext(stream), 1) == thinking_frame(True)
    await stream.aclose()
    assert closed.is_set()
    stream = with_thinking(generate())
    assert await anext(stream) == thinking_frame(True)
    proceed.set()
    assert [item async for item in stream] == [thinking_frame(False), "正文"]


@pytest.mark.asyncio
@pytest.mark.parametrize("size", [1, 2, 4, 50])
async def test_inline_delimiters_never_enter_text(size):
    @track_thinking
    async def generate():
        text = "<think>private</think>山[thinking]private[/thinking]水<"
        for pos in range(0, len(text), size):
            yield text[pos:pos + size]

    states = []
    with observe_thinking(states.append):
        assert "".join([part async for part in generate()]) == "山水<"
    assert states == [True, False, True, False]


def test_deepseek_flash_uses_profile_preference_only_for_native_chat():
    settings = Settings(base_url="https://api.deepseek.com/v1")
    assert request_options(settings, "deepseek-flash", "openai_chat", 4096) == {
        "thinking": {"type": "disabled"}
    }
    settings.thinking_mode = "on"
    assert request_options(settings, "deepseek-flash", "openai_chat", 4096) == {
        "thinking": {"type": "enabled"}
    }
    assert request_options(settings, "deepseek-flash", "openai_responses", 4096) == {}
    settings.extra_body = {"thinking": {"type": "disabled"}}
    assert request_options(settings, "deepseek-flash", "openai_chat", 4096) == {}
    settings = Settings(base_url="https://proxy.example.com/v1")
    assert request_options(settings, "deepseek-flash", "openai_chat", 4096) == {}
