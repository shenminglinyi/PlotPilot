from unittest.mock import AsyncMock, Mock

from interfaces.api.v1.engine import autopilot_routes as routes


async def test_disconnected_sse_stops_before_polling_database(monkeypatch):
    monkeypatch.setattr(routes, "get_novel_repository", Mock())
    monkeypatch.setattr(routes, "get_chapter_repository", Mock())
    tick = Mock()
    monkeypatch.setattr(routes, "_autopilot_events_tick_sync", tick)
    request = Mock(is_disconnected=AsyncMock(return_value=True))
    response = await routes.autopilot_events("book", request)
    assert [event async for event in response.body_iterator] == []
    request.is_disconnected.assert_awaited_once()
    tick.assert_not_called()
