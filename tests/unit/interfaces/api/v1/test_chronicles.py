from types import SimpleNamespace

import pytest

from interfaces.api.v1.engine.chronicles import get_chronicles


@pytest.mark.asyncio
async def test_chronicles_joins_legacy_notes_and_latest_snapshot_pointer(monkeypatch):
    query = SimpleNamespace(
        get_novel_status=lambda _: {},
        get_bible=lambda _: {"timeline_notes": [
            {"time": "第 2 章", "title": "重逢"},
            {"id": "a", "time_point": "第1章", "event": "出发"},
        ]},
        get_snapshots=lambda _: [
            {"id": "s1", "kind": "MANUAL", "chapter_pointers": ["b", "a", "missing"]},
        ],
        get_chapters=lambda _: [{"id": "a", "number": 1}, {"id": "b", "number": 2}],
    )
    monkeypatch.setattr("application.engine.services.query_service.get_query_service", lambda: query)

    result = await get_chronicles("book")

    assert result.max_chapter_in_book == 2
    first, second = result.rows
    assert first.story_events[0].title == "出发"
    assert second.story_events[0].note_id == "tn-0"
    assert second.story_events[0].title == "重逢"
    assert second.snapshots[0].kind == "MANUAL"
    assert second.snapshots[0].anchor_chapter == 2
