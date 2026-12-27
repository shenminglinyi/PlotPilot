from types import SimpleNamespace
from unittest.mock import Mock

from application.engine.services.query_service import QueryService
from application.engine.services.shared_state_repository import SharedStateRepository
from application.engine.services.state_bootstrap import StateBootstrap
from infrastructure.persistence.database.sqlite_knowledge_repository import SqliteKnowledgeRepository


def test_knowledge_failure_preserves_loaded_panels_and_retries(monkeypatch):
    shared = SharedStateRepository({"novel:test": {"novel_id": "test"}})
    query = QueryService(shared)
    for key, value in dict(chapters=[], storylines=[{"name": "thread"}], plot_arc=None,
                           bible=None, snapshots=[], chronicles=[], foreshadows=[{"id": "hint"}],
                           triples=[{"source_type": "manual"}]).items():
        monkeypatch.setattr(StateBootstrap, "_load_" + key, Mock(return_value=value))
    fetch = Mock(side_effect=[ValueError("missing"), None])
    monkeypatch.setattr(StateBootstrap, "_load_knowledge", fetch)
    first = query._fallback_workbench_from_db("test")
    assert first.storylines[0]["name"] == "thread"
    assert first.foreshadow_ledger[0]["id"] == "hint"
    assert first.knowledge_graph["by_source"] == {"manual": 1}
    assert "重试" in first.chronicles["note"]
    query.get_workbench_context("test")
    query.get_workbench_context("test")
    assert fetch.call_count == 2


def test_bootstrap_loads_knowledge_into_shared_state(monkeypatch):
    shared = SharedStateRepository({})
    monkeypatch.setattr("infrastructure.persistence.database.connection.get_database", lambda: None)
    knowledge = SimpleNamespace(version=1, premise_lock="premise", facts=[],
                                chapters=[SimpleNamespace(chapter_id=1, summary="summary")])
    monkeypatch.setattr(SqliteKnowledgeRepository, "get_by_novel_id", lambda self, key: knowledge)
    data = StateBootstrap(shared)._load_knowledge("test")
    assert data["chapters"][0]["summary"] == "summary"
    assert shared.get_knowledge("test") == data
