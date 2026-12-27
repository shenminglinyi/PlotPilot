"""Actual SDK transports against an ephemeral loopback server, without a provider account."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from application.ai import embedding_config_service
from domain.ai.services.llm_service import GenerationConfig
from domain.ai.value_objects.prompt import Prompt
from infrastructure.ai.config.settings import Settings
from infrastructure.ai.providers.anthropic_provider import AnthropicProvider
from infrastructure.persistence.database.connection import DatabaseConnection
from interfaces.api.v1.core.settings import embedding_router


@pytest.fixture
def gateway():
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, self.headers.get("Authorization"), body))
            stream = body.get("stream", False)
            if self.path == "/v1/embeddings":
                count = len(body["input"]) if isinstance(body["input"], list) else 1
                response = {"data": [{"index": i, "embedding": [0.1, 0.2]} for i in reversed(range(count))]}
            elif self.path == "/v1/messages":
                response = dict(id="msg_1", role="assistant", type="message", model=body["model"],
                                usage=dict(input_tokens=4, output_tokens=1),
                                content=[dict(type="text", text="正文")])
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream" if stream else "application/json")
            self.end_headers()
            if stream:
                events = [
                    dict(type="message_start", message={**response, "content": []}),
                    dict(type="content_block_start", index=0, content_block=dict(type="text", text="")),
                    dict(type="content_block_delta", index=0, delta=dict(type="text_delta", text="正文")),
                    dict(type="content_block_stop", index=0),
                    dict(type="message_stop"),
                ]
                for event in events:
                    self.wfile.write(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())
            else:
                self.wfile.write(json.dumps(response).encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1", requests
        finally:
            server.shutdown()
            thread.join()


def test_embedding_save_read_and_probe(gateway, tmp_path, monkeypatch):
    base, seen = gateway
    monkeypatch.setenv("PLOTPILOT_ALLOW_DIRECT_SQLITE_WRITES", "1")
    db = DatabaseConnection(str(tmp_path / "embedding.db"))
    monkeypatch.setattr(embedding_config_service, "_service_instance",
                        embedding_config_service.EmbeddingConfigService(db))
    app = FastAPI()
    app.include_router(embedding_router)
    try:
        with TestClient(app) as client:
            for url, key in ((base + "/embeddings", ""), ("https://api.siliconflow.cn/v1", "dummy")):
                data = dict(mode="openai", model="test-model", base_url=url, api_key=key)
                saved = client.put("/settings/embedding", json=data)
                assert saved.status_code == 200, saved.text
                assert saved.json() == client.get("/settings/embedding").json()
                assert saved.json()["model"] == data["model"]
                assert saved.json()["base_url"] == url
                assert "id" not in saved.json()
                # 只向本机发起探测，验证保存的远程配置不会被试连覆盖。
                probe = client.post("/settings/embedding/test", json={**data, "base_url": base})
                assert probe.json() == {"dimension": 2}
                assert client.get("/settings/embedding").json() == saved.json()
        assert len(seen) == 4
        assert [entry[1] for entry in seen] == ["Bearer lm-studio"] * 2 + ["Bearer dummy"] * 2
        assert all(path == "/v1/embeddings" and body["encoding_format"] == "float"
                   for path, _, body in seen)
    finally:
        db.close_all()


async def test_anthropic_sdk_messages_and_fallback_stream(gateway):
    base, seen = gateway
    provider = AnthropicProvider(Settings(api_key="dummy", default_model="demo", base_url=base,
                                          extra_body={"top_p": 0.8}))
    prompt, config = Prompt(system="系统", user="测试"), GenerationConfig(temperature=0.3)
    try:
        assert (await provider.generate(prompt, config)).content == "正文"
        assert "".join([s async for s in provider._stream_via_sdk(prompt, config)]) == "正文"
        assert "".join([s async for s in provider.stream_generate(prompt, config)]) == "正文"
    finally:
        await provider.aclose()
    assert provider._http_client_sync.is_closed and provider._http_client_async.is_closed
    assert len(seen) == 3
    for path, _, body in seen:
        assert path == "/v1/messages"
        assert body["temperature"] == 0.3 and body["top_p"] == 0.8
