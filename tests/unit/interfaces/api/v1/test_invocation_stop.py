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
