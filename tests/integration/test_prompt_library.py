"""The UI must observe the edit immediately, including with production queue settings."""
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import application.engine.services.persistence_queue as queues
import infrastructure.ai.prompt_manager as managers
from infrastructure.persistence.database.connection import DatabaseConnection
from interfaces.api.v1.workbench import llm_control

ROOT = "/llm-control/prompts"


@pytest.fixture()
def db(tmp_path):
    connection = DatabaseConnection(str(tmp_path / "tools.db"))
    try:
        yield connection
    finally:
        connection.close_all()


@pytest.fixture()
def client(db, monkeypatch):
    monkeypatch.setenv("PLOTPILOT_ALLOW_DIRECT_SQLITE_WRITES", "0")
    writer = queues.PersistenceQueue()
    writer.initialize()
    monkeypatch.setattr(queues, "_persistence_queue", writer)
    monkeypatch.setattr(managers, "_manager_instance", managers.PromptManager(db))
    queues.register_persistence_handlers()
    writer.start_consumer()
    llm_control._invalidate_plaza_cache()
    app = FastAPI()
    app.include_router(llm_control.router)
    try:
        with TestClient(app) as http:
            yield http
    finally:
        writer.stop_consumer()
        llm_control._invalidate_plaza_cache()


def create(client, key="test-library"):
    response = client.post(ROOT + "/nodes", json={
        "node_key": key, "name": "试读", "user_template": "{chapter_text}", "system": "规则",
        "variables": [{"name": "chapter_text", "required": True}], "tags": ["人物"],
        "output_format": "json",
    })
    assert response.status_code == 200, response.text
    return response.json()["node"]


def test_version_ownership_and_read_after_write(client):
    before = client.get(ROOT + "/plaza-init").json()["stats"]["total_nodes"]
    node = create(client)
    assert node["variable_names"] == ["chapter_text"]
    assert node["output_format"] == "json" and node["tags"] == ["人物"]
    assert client.get(ROOT + "/plaza-init").json()["stats"]["total_nodes"] == before + 1
    path = ROOT + "/" + node["node_key"]
    v1 = client.get(path + "/versions").json()[0]["id"]
    create(client, "other")
    assert client.post(ROOT + "/other/rollback/" + v1).status_code == 400
    assert client.get(ROOT + "/other").json()["version_count"] == 1
    assert client.put(path, json={"system": "修改"}).json()["node"]["version_count"] == 2
    assert client.get(path).json()["system"] == "修改"
    assert client.post(path + "/rollback/" + v1).json()["node"]["version_count"] == 3
    assert client.get(path).json()["system"] == "规则"
    assert client.delete(ROOT + "/nodes/" + node["id"]).status_code == 200
    assert client.get(path).status_code == 404


def test_bulk_restore_and_validation(client):
    create(client)
    path = ROOT + "/test-library"
    file = client.get(ROOT + "/export").json()
    response = client.post(ROOT + "/import", json={**file, "on_conflict": "skip"}).json()
    assert response["summary"]["skipped"] == len(file["prompts"]) and not response["errors"]
    assert response["changed_keys"] == []
    items = [
        {"id": "test-library", "system": "", "user_template": "新正文", "contract_module": "ignored"},
        {"id": "invalid", "user_template": "内容", "variables": ["wrong"]},
        {"id": "new", "user_template": "{content}"},
        {"id": "new", "user_template": "冲突"},
        {"id": "export", "user_template": "保留标识"},
    ]
    result = client.post(ROOT + "/import", json={"prompts": items, "on_conflict": "update"}).json()
    assert result["summary"] == {"created": 1, "updated": 1, "skipped": 3, "total": 5}
    assert result["changed_keys"] == ["test-library", "new"]
    assert len(result["errors"]) == 3
    updated = client.get(path).json()
    assert updated["name"] == "试读" and updated["system"] == "" and updated["user_template"] == "新正文"
    assert updated["version_count"] == 2 and not updated["contract_module"]
    assert client.get(ROOT + "/new").json()["user_template"] == "{content}"
    assert client.get(ROOT + "/plaza-init").status_code == 200


def test_conflicts_and_protected_builtins(client):
    create(client)
    assert client.post(ROOT + "/nodes", json={"node_key": "test-library"}).status_code == 409
    builtin = client.get(ROOT + "/chapter-generation-basic").json()
    assert client.delete(ROOT + "/nodes/" + builtin["id"]).status_code == 403
    item = {"id": builtin["node_key"], "name": "外部名称", "variables": [], "system": "新规则"}
    client.post(ROOT + "/import", json={"prompts": [item], "on_conflict": "update"}).raise_for_status()
    updated = client.get(ROOT + "/chapter-generation-basic").json()
    assert updated["system"] == "新规则" and updated["user_template"] == builtin["user_template"]
    assert updated["name"] == builtin["name"] and updated["variables"] == builtin["variables"]


def test_concurrent_versions_are_serialized(client):
    create(client)
    path = ROOT + "/test-library"
    with ThreadPoolExecutor(max_workers=4) as pool:
        edits = list(pool.map(lambda i: client.put(path, json={"system": str(i)}), range(5)))
    assert all(result.status_code == 200 for result in edits)
    assert [v["version_number"] for v in client.get(path + "/versions").json()] == list(range(6, 0, -1))


def test_fork_and_active_field_index(client):
    node = create(client)
    path = ROOT + "/" + node["node_key"]
    version = client.get(path + "/versions").json()[0]
    result = client.post(ROOT + "/import", json={
        "prompts": [{"id": node["node_key"], "name": "他人作品", "user_template": "{outline}"}],
        "on_conflict": "copy",
    }).json()
    assert result["summary"]["created"] == 1 and result["summary"]["updated"] == 0
    copy = client.get(ROOT + "/" + result["changed_keys"][0]).json()
    assert not copy["is_builtin"] and copy["name"] == "他人作品 · 副本"
    assert client.get(path).json()["version_count"] == 1
    updated = client.put(path, json={"user_template": "{scene}"}).json()["node"]
    assert updated["variable_names"] == ["scene"]
    restored = client.post(path + "/rollback/" + version["id"]).json()["node"]
    assert restored["variable_names"] == ["chapter_text"]


def test_stale_editor_cannot_overwrite_restore_or_delete(client):
    start = create(client)
    path = ROOT + "/" + start["node_key"]
    original_id = start["active_version_id"]
    guard = {"expected_version_id": original_id}
    latest = client.put(path, json={**guard, "system": "新窗口保存的规则"}).json()["node"]
    assert original_id != latest["active_version_id"]
    assert client.put(path, json={**guard, "system": "旧草稿"}).status_code == 409
    assert client.post(path + "/rollback/" + original_id, params=guard).status_code == 409
    assert client.delete(ROOT + "/nodes/" + start["id"], params=guard).status_code == 409
    active = client.get(path).json()
    assert active["system"] == "新窗口保存的规则" and active["version_count"] == 2
    guard["expected_version_id"] = latest["active_version_id"]
    restored = client.post(path + "/rollback/" + original_id, params=guard).json()["node"]
    assert restored["version_count"] == 3
    assert client.delete(ROOT + "/nodes/" + start["id"], params={
        "expected_version_id": restored["active_version_id"],
    }).status_code == 200


def test_version_check_is_atomic_with_parallel_writers(client):
    first = create(client)
    path = ROOT + "/" + first["node_key"]
    def save(index):
        return client.put(path, json={
            "expected_version_id": first["active_version_id"], "system": str(index),
        })
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(save, range(4)))
    assert sorted(r.status_code for r in responses) == [200, 409, 409, 409]
    assert client.get(path).json()["version_count"] == 2


def test_import_rechecks_preview_even_if_a_new_key_appears(client):
    old = create(client)
    path = ROOT + "/" + old["node_key"]
    client.put(path, json={"system": "刚刚保存"}).raise_for_status()
    create(client, "newly-taken")
    unchanged = create(client, "unchanged")
    result = client.post(ROOT + "/import", json={
        "prompts": [{"id": key, "system": "备份正文"} for key in
                    (old["node_key"], "newly-taken", "unchanged", "fresh")],
        "expected_versions": {
            old["node_key"]: old["active_version_id"],
            "unchanged": unchanged["active_version_id"],
        },
        "on_conflict": "update",
    }).json()
    assert result["changed_keys"] == ["unchanged", "fresh"]
    assert result["summary"] == {"created": 1, "updated": 1, "skipped": 2, "total": 4}
    assert len(result["errors"]) == 2
    assert client.get(path).json()["system"] == "刚刚保存"
    assert client.get(ROOT + "/newly-taken").json()["system"] == "规则"


def test_template_content_survives_restart_and_fresh_cache(client, db, monkeypatch):
    path = ROOT + "/chapter-generation-basic"
    builtin = client.get(path).json()
    client.put(path, json={"user_template": "新稿 {outline}"}).raise_for_status()
    monkeypatch.setattr(managers, "_manager_instance", managers.PromptManager(db))
    llm_control._invalidate_plaza_cache()
    current = client.get(path).json()
    assert current["user_template"] == "新稿 {outline}"
    assert current["version_count"] == builtin["version_count"] + 1
