from application.ai.embedding_config_service import EmbeddingConfigService


def test_embedding_config_default_row_uses_embedding_environment(monkeypatch):
    monkeypatch.setenv("EMBEDDING_MODEL", "env-embedding-model")
    monkeypatch.setenv("LOCAL_EMBEDDING_MODEL_PATH", "/legacy/local/model")
    monkeypatch.setenv("EMBEDDING_MODEL_PATH", "/current/local/model")

    defaults = EmbeddingConfigService._default_row_values()

    assert defaults["model"] == "env-embedding-model"
    assert defaults["model_path"] == "/legacy/local/model"
    assert defaults["mode"] == "openai"


def test_settings_write_matches_read_with_persisted_timestamps(monkeypatch):
    import sqlite3
    from contextlib import closing
    from unittest.mock import Mock

    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from application.ai import embedding_config_service
    from interfaces.api.v1.core.settings import embedding_router

    app = FastAPI()
    app.include_router(embedding_router)
    with closing(sqlite3.connect(":memory:", check_same_thread=False)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("""CREATE TABLE embedding_config (
            id TEXT PRIMARY KEY, mode TEXT, api_key TEXT, base_url TEXT, model TEXT,
            use_gpu INT, model_path TEXT, created_at TEXT, updated_at TEXT
        )""")
        db = Mock()
        db.get_connection.return_value = conn
        db.execute = conn.execute
        monkeypatch.setattr(embedding_config_service, "_service_instance", EmbeddingConfigService(db))
        with TestClient(app) as client:
            path = "/settings/embedding/"
            for model in ("first", "updated"):
                response = client.put(path, json={"mode": "openai", "model": model})
                assert response.status_code == 200
                value = response.json()
                assert value == client.get(path).json()
                assert value["model"] == model
                assert value["created_at"] and value["updated_at"]
                assert "id" not in value
