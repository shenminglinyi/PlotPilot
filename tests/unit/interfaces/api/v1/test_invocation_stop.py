import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from interfaces.api.v1.engine import ai_invocation_routes as routes


@pytest.mark.asyncio
async def test_stop_only_matching_attempt_and_persist_partial_text(monkeypatch):
    started = asyncio.Event()
    closed = asyncio.Event()

    async def generate(*args):
        try:
            yield "未完的段落"
            started.set()
            await asyncio.Event().wait()
        finally:
            closed.set()

    attempt = SimpleNamespace()
    session = SimpleNamespace(prompt_snapshot=SimpleNamespace(prompt="test"))
    repos = {"session": Mock(), "attempt": Mock()}
    repos["session"].get.return_value = session
    repos["attempt"].get.return_value = attempt
    monkeypatch.setattr(routes, "_repositories", lambda: repos)
    monkeypatch.setattr(routes, "get_llm_service", lambda: SimpleNamespace(stream_generate=generate))
    monkeypatch.setattr(routes, "_publish_autopilot_session_state", Mock())
    routes._start_generation(
        "session",
        "run",
        routes._run_streaming_invocation_attempt(session_id="session", attempt_id="run", config=None),
    )
    await asyncio.wait_for(started.wait(), timeout=2)
    with pytest.raises(HTTPException) as exc:
        await routes.stop_generation("session", "old")
    assert exc.value.status_code == 409
    assert not closed.is_set()
    assert await routes.stop_generation("session", "run") == {"stopped": True}
    assert closed.is_set()
    assert session.status == routes.InvocationSessionStatus.CANCELLED
    assert attempt.content == "未完的段落"
    repos["attempt"].save.assert_called_with(attempt)
    repos["session"].save.assert_called_once_with(session)
    assert ("session", "run") not in routes._running_attempts


@pytest.mark.asyncio
async def test_feed_connects_before_model_and_forwards_open_style():
    feed = routes._AttemptFeed()
    events = feed.events()
    assert await anext(events) == ": connected\n\n"
    feed.append('{"style":"山')
    assert "山" in await asyncio.wait_for(anext(events), 1)
    feed.append("中")
    assert "中" in await asyncio.wait_for(anext(events), 1)
    feed.finish()
    assert '"done":true' in await anext(events)


@pytest.mark.asyncio
async def test_attempt_stream_replays_prefix_then_emits_before_persistence():
    started = asyncio.Event()
    proceed = asyncio.Event()
    key = ("live", "one")

    async def produce():
        feed = routes._attempt_feeds[key]
        feed.append("沈")
        started.set()
        await proceed.wait()
        feed.append("砚")
        feed.append("。")

    routes._start_generation(*key, produce())
    await asyncio.wait_for(started.wait(), timeout=2)
    response = await routes.stream_attempt(*key)
    first = response.body_iterator
    assert "沈" in await asyncio.wait_for(anext(first), 1)
    second = (await routes.stream_attempt(*key)).body_iterator
    assert "沈" in await anext(second)
    await first.aclose()
    assert not routes._running_attempts[key].done()
    assert (await routes.stream_attempt("other", "one")).status_code == 204
    proceed.set()
    assert "砚。" in await asyncio.wait_for(anext(second), 1)
    assert '"done":true' in await anext(second)
    assert (await routes.stream_attempt(*key)).status_code == 204


@pytest.mark.asyncio
async def test_thinking_on_reconnect_is_not_attempt_text():
    from application.ai.thinking_status import report_thinking, track_thinking
    from interfaces.api.thinking_stream import thinking_frame

    key = ("thinking", "attempt")
    started = asyncio.Event()
    proceed = asyncio.Event()

    @track_thinking
    async def generate():
        report_thinking()
        started.set()
        await proceed.wait()
        yield "正文"

    async def produce():
        async for chunk in generate():
            routes._attempt_feeds[key].append(chunk)

    routes._start_generation(*key, produce())
    await asyncio.wait_for(started.wait(), 1)
    feed = routes._attempt_feeds[key]
    assert not feed.parts
    for index in range(2):
        stream = (await routes.stream_attempt(*key)).body_iterator
        assert await anext(stream) == ": connected\n\n"
        assert await asyncio.wait_for(anext(stream), 1) == thinking_frame(True)
        if not index:
            await stream.aclose()
    proceed.set()
    assert await asyncio.wait_for(anext(stream), 1) == thinking_frame(False)
    assert "正文" in await anext(stream)
    assert '"done":true' in await anext(stream)
    assert feed.parts == ["正文"]
