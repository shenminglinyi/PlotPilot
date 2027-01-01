import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from application.ai_invocation.prompt_assembler import CPMSPromptAssembler
from application.ai_invocation.variable_hub import VariableResolver
from application.blueprint.services.setup_plot_outline_invocation import setup_plot_outline_spec
from application.core.services.novel_service import NovelService
from application.world.services.bible_setup_invocation import bible_setup_characters_spec, bible_setup_world_spec
from infrastructure.persistence.database import connection
from infrastructure.persistence.database.sqlite_ai_invocation_repository import SqliteVariableHubRepository
from infrastructure.persistence.database.sqlite_novel_repository import SqliteNovelRepository
from interfaces.api.v1.core import novels

ALL = dict(work="海水倒流", resource="末班车只有一名女乘客", stage="第二夜回到原站", style="使用短句")
BOOK = dict(novel_id="opening-book", title="长夜", premise="一场梦", author="作者", length_tier="standard")


@pytest.fixture
def setup(tmp_path, monkeypatch):
    db = connection.DatabaseConnection(str(tmp_path / "open.db"))
    monkeypatch.setattr(connection, "get_database", lambda: db)
    from infrastructure.ai import prompt_manager, prompt_registry

    monkeypatch.setattr(prompt_manager, "_manager_instance", prompt_manager.PromptManager(db))
    monkeypatch.setattr(prompt_registry, "_registry_instance", prompt_registry.PromptRegistry())
    repo = SqliteNovelRepository(db)
    service = NovelService(repo, None)
    model = AsyncMock(return_value=SimpleNamespace(content=json.dumps(ALL)))
    monkeypatch.setattr(novels, "get_llm_service", lambda: SimpleNamespace(generate=model))
    app = FastAPI()
    app.include_router(novels.router)
    app.dependency_overrides[novels.get_novel_service] = lambda: service
    with TestClient(app) as client:
        yield client, model, db
    db.close_all()


def test_one_sentence_persists_and_feeds_setup_only(setup):
    client, model, db = setup
    created = client.post("/novels/", json=dict(BOOK, opening={}))
    assert created.status_code == 201, created.text
    assert created.json()["premise"] == BOOK["premise"]
    assert model.await_count == 1
    assert set(json.loads(model.await_args.args[0].user)["待补字段"]) == set(ALL)
    assert client.get("/novels/opening-book/opening").json() == ALL
    assert SqliteNovelRepository(db).get_opening("other") is None
    repo = SqliteVariableHubRepository(db)
    assert repo.get_value("novel.writing_style", "novel_id:opening-book").value == ALL["style"]
    for spec in (bible_setup_world_spec(), bible_setup_characters_spec(), setup_plot_outline_spec()):
        plan = VariableResolver(repo).resolve(spec=spec, explicit_variables={}, context={"novel_id": "opening-book"})
        prompt = CPMSPromptAssembler().compile(spec=spec, variable_plan=plan).prompt
        assert ALL["work"] in prompt.user and ALL["resource"] in prompt.user
        if spec.operation == "setup.plot_outline":
            assert ALL["stage"] in prompt.user
    db.execute("DELETE FROM novels WHERE id = ?", ("opening-book",))
    assert SqliteNovelRepository(db).get_opening("opening-book") is None


def test_import_is_authoritative_and_partial_import_generates_only_gaps(setup):
    client, model, _ = setup
    partial = dict(work="新作", style="冷峻")
    response = client.post("/novels/", json=dict(BOOK, opening=partial))
    assert response.status_code == 201
    prompt = json.loads(model.await_args.args[0].user)
    assert set(prompt["待补字段"]) == {"resource", "stage"}
    assert client.get("/novels/opening-book/opening").json() == {**ALL, **partial}
    assert client.post("/novels/", json=dict(BOOK, novel_id="full", premise="", opening=ALL)).status_code == 201
    assert client.get("/novels/full/opening").json() == ALL
    assert client.post("/novels/", json=dict(BOOK, novel_id="legacy")).status_code == 201
    assert client.get("/novels/legacy/opening").json() is None
    assert client.post("/novels/", json=dict(BOOK, novel_id="preset", writing_style="自选",
                                              opening={k: v for k, v in ALL.items() if k != "style"})).status_code == 201
    assert client.get("/novels/preset/opening").json()["style"] == "自选"
    assert model.await_count == 1


def test_invalid_generation_does_not_create_a_partial_novel(setup):
    client, model, db = setup
    model.return_value = SimpleNamespace(content='{"work":"only one field"}')
    assert client.post("/novels/", json=dict(BOOK, opening={})).status_code == 422
    assert not db.fetch_one("SELECT * FROM novels WHERE id = ?", ("opening-book",))
    assert client.post("/novels/", json=dict(BOOK, opening={}, premise="")).status_code == 422
    assert model.await_count == 1


def test_create_is_atomic_and_ready_without_a_background_worker(setup, monkeypatch):
    client, _, db = setup
    monkeypatch.setenv("PLOTPILOT_ALLOW_DIRECT_SQLITE_WRITES", "0")
    db.get_connection().execute("""
        CREATE TRIGGER reject_opening BEFORE INSERT ON novel_opening_materials
        WHEN NEW.novel_id = 'bad'
        BEGIN SELECT RAISE(ABORT, 'simulated storage error'); END
    """)
    import sqlite3
    with pytest.raises(sqlite3.IntegrityError):
        client.post("/novels/", json=dict(BOOK, novel_id="bad", opening=ALL))
    assert db.fetch_one("SELECT * FROM novels WHERE id='bad'") is None
    assert client.post("/novels/", json=dict(BOOK, opening=ALL)).status_code == 201
    assert client.get("/novels/opening-book/opening").json() == ALL
