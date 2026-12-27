import json

import pytest

from application.checkpoint.services.unified_checkpoint_service import UnifiedCheckpointService
from domain.novel.value_objects.novel_id import NovelId
from infrastructure.persistence.database.connection import DatabaseConnection
from infrastructure.persistence.database.sqlite_chapter_repository import SqliteChapterRepository
from interfaces.api.v1.engine.worldline_routes import WorldlineGraphDTO


@pytest.fixture
def db(tmp_path):
    database = DatabaseConnection(str(tmp_path / "worldline.db"))
    try:
        database.execute("INSERT INTO novels(id, title, slug) VALUES ('book', 'Book', 'book')")
        yield database
    finally:
        database.close_all()


def test_graph_preserves_edges_and_branch_specific_snapshots(db):
    db.execute_many(
        """INSERT INTO novel_branches (id, novel_id, name, head_id, is_default)
           VALUES (?, 'book', ?, ?, ?)""",
        [("b0", "main", "end", 1), ("b1", "支线", "alt", 0)],
    )
    db.execute_many(
        """INSERT INTO novel_checkpoints
           (id, novel_id, name, branch_name, trigger_type, parent_id, anchor_chapter, story_state)
           VALUES (?, 'book', '存档', ?, 'CHAPTER', ?, ?, ?)""",
        [
            ("start", "main", None, None, '{"chapter": 1}'),
            ("alt", "支线", "start", 1, '{}'),
            ("end", "main", "start", 2, '{"chapter": 1, "merge_from_checkpoint_id": "alt"}'),
        ],
    )
    db.execute_many(
        """INSERT INTO chapter_evolution_snapshots
           (snapshot_id, novel_id, branch_id, chapter_number, updated_at, status, ending_state_json)
           VALUES (?, 'book', ?, 1, ?, ?, ?)""",
        [
            (key, branch, day, status, json.dumps({"scene": {"location": key}}))
            for key, branch, day, status in [
                ("old", "main", "2026-01-01", "active"),
                ("new", "main", "2026-01-02", "active"),
                ("stale", "main", "2026-01-03", "stale"),
                ("other", "b1", "2026-01-04", "active"),
            ]
        ],
    )
    service = UnifiedCheckpointService(db, SqliteChapterRepository(db))
    graph = WorldlineGraphDTO(**service.get_checkpoint_graph("book")).model_dump()
    nodes = {node["id"]: node for node in graph["nodes"]}
    assert graph["head_id"] == "end"
    assert {"from": "alt", "to": "end", "kind": "merge"} in graph["edges"]
    assert {"from": "start", "to": "alt"} in graph["edges"]
    assert nodes["start"]["world_slice"]["location"] == "new"
    assert nodes["alt"]["world_slice"]["location"] == "other"
    assert nodes["end"]["world_slice"] == {}
    assert nodes["end"]["rollback_slice"]["to_chapter"] == 2


def test_checkpoint_list_and_chapter_pointers_skip_large_payloads(db):
    db.execute_many(
        """INSERT INTO chapters (id, novel_id, number, status)
           VALUES (?, 'book', ?, ?)""",
        [("ch3", 3, "completed"), ("ch2", 2, "draft"), ("ch1", 1, "completed")],
    )
    db.execute(
        """INSERT INTO novel_checkpoints (id, novel_id, name, trigger_type)
           VALUES ('cp', 'book', '存档', 'MANUAL')"""
    )
    queries = []
    db.get_connection().set_trace_callback(queries.append)
    repo = SqliteChapterRepository(db)
    assert repo.completed_chapter_ids(NovelId("book")) == ["ch1", "ch3"]
    service = UnifiedCheckpointService(db, repo)
    assert [cp["id"] for cp in service.list_checkpoints("book")] == ["cp"]
    sql = " ".join(queries).lower()
    assert "select id from chapters" in sql
    assert "chapter_evolution_snapshots" not in sql


def test_new_chapter_checkpoint_persists_anchor_in_list_and_graph(db):
    service = UnifiedCheckpointService(db, SqliteChapterRepository(db))
    cp = service.create_checkpoint("book", "CHAPTER", "第八章", story_state={"chapter": 8})
    assert service.list_checkpoints("book")[0]["anchor_chapter"] == 8
    graph = service.get_checkpoint_graph("book")
    assert graph["head_id"] == cp
    assert graph["nodes"][0]["anchor_chapter"] == 8
