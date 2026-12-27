"""Exercise the legacy review route against the same repositories as the app."""
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from infrastructure.persistence.database.connection import DatabaseConnection
from interfaces.api import dependencies
from interfaces.api.v1.audit import chapter_review_routes as routes


def test_review_missing_and_existing_chapter(tmp_path, monkeypatch):
    monkeypatch.setenv("PLOTPILOT_ALLOW_DIRECT_SQLITE_WRITES", "1")
    db = DatabaseConnection(str(tmp_path / "review.db"))
    monkeypatch.setattr(dependencies, "get_database", lambda: db)
    monkeypatch.setattr(dependencies, "get_vector_store", lambda: None)
    llm = SimpleNamespace(generate=AsyncMock())
    monkeypatch.setattr(dependencies, "get_llm_service", lambda: llm)
    app = FastAPI()
    app.include_router(routes.router)
    try:
        db.execute("INSERT INTO novels (id, title, slug) VALUES ('test', '旧城', 'test')")
        db.execute("INSERT INTO chapters (id, novel_id, number, title, content) "
                   "VALUES ('ch2', 'test', 2, '雨夜', '禾生赶到渡口。')")
        db.get_connection().commit()
        with TestClient(app) as client:
            assert client.post("/chapter-reviews/test/chapters/1").status_code == 404
            result = client.post("/chapter-reviews/test/chapters/2")
            assert result.status_code == 200, result.text
            assert result.json()["chapter_number"] == 2
            assert result.json()["issues"] == []
            llm.generate.assert_not_called()
    finally:
        db.close_all()


async def test_review_uses_current_domain_fields_and_only_this_books_past_hints(monkeypatch):
    from application.audit.services.chapter_review_service import ChapterReviewService
    from domain.novel.entities.chapter import Chapter
    from domain.novel.entities.timeline_registry import TimelineRegistry
    from domain.novel.value_objects.novel_id import NovelId
    from domain.novel.value_objects.storyline_status import StorylineStatus
    from domain.novel.value_objects.timeline_event import TimelineEvent

    book = NovelId("test")
    chapter = Chapter("c2", book, 2, "雨夜", "禾生赶到渡口。")
    timeline = TimelineRegistry("time", book, [
        TimelineEvent("e1", 1, "启程", "午后", "relative"),
        TimelineEvent("e2", 2, "抵达", "晚上", "relative"),
    ])
    cast = SimpleNamespace(characters=[SimpleNamespace(
        name="禾生", aliases=[], role="主角", note="", traits="谨慎"
    )])
    lines = [SimpleNamespace(name="渡口", status=StorylineStatus.ACTIVE,
                             storyline_type=SimpleNamespace(value="main"), progress_summary="")]
    hints = SimpleNamespace(get_unresolved=lambda: [
        SimpleNamespace(planted_in_chapter=n, suggested_resolve_chapter=4, description=f"hint-{n}")
        for n in (1, 3)
    ])

    def repo(value):
        def lookup(key):
            assert key == book
            return value
        return SimpleNamespace(get_by_novel_id=lookup)

    llm = SimpleNamespace(generate=AsyncMock(return_value=SimpleNamespace(
        content='{"inconsistencies":[{"description":"称谓矛盾"}],"suggestions":["检查称谓"]}'
    )))
    service = ChapterReviewService(
        SimpleNamespace(get_by_novel_and_number=lambda key, num: chapter),
        repo(cast), repo(timeline), repo(lines), repo(hints), None, llm, model="offline",
    )
    prompts = {}
    monkeypatch.setattr(service, "_render_review_prompt", lambda key, data: prompts.setdefault(key, data))
    result = await service.review_chapter("test", 2)
    assert set(prompts) == {"character", "timeline", "storyline", "foreshadowing", "improvement"}
    assert "hint-1" in prompts["foreshadowing"]["foreshadowings"]
    assert "hint-3" not in prompts["foreshadowing"]["foreshadowings"]
    assert "抵达" in prompts["timeline"]["current_events"]
    assert result.issues[0].location == "Chapter 2"
    assert "检查称谓" in result.improvement_suggestions
