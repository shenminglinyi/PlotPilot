"""云连接器服务测试：服务端 cookie 会话、旋转原子性、白名单、401 单刷。

用 httpx.MockTransport 模拟 vibmood.com（不联网）：
- 登录下发 access_token + pp_refresh cookie
- 业务 401 → 自动用 cookie 刷新 → 重发成功
- 刷新响应旋转 cookie → 系统凭据库保存新凭证
- 路径白名单：非广场/社交路径拒绝
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier, Event

import httpx
import pytest

from application.cloud.connection_service import (
    CloudConnectionError,
    CloudConnectionService,
    CloudSessionError,
)
from infrastructure.cloud.session_store import CloudSession, CloudSessionStore
from interfaces.api.settings import BackendSettings, CloudSettings

BASE = "https://plotpilot.test"
COMMENTS = "/api/v1/prompt-square/community/assets/c1/comments"
WRITE = {"body": "评论", "idempotency_key": "test-request-01"}


class FakeVault:
    def __init__(self):
        self.records = {}
        self.locked = False

    def get_password(self, service, username):
        if self.locked:
            raise OSError("unavailable")
        return self.records.get((service, username))

    def set_password(self, service, username, password):
        if self.locked:
            raise OSError("unavailable")
        self.records[service, username] = password

    def delete_password(self, service, username):
        if self.locked:
            raise OSError("unavailable")
        self.records.pop((service, username), None)


@pytest.fixture(autouse=True)
def vault(monkeypatch):
    vault = FakeVault()
    monkeypatch.setattr("infrastructure.cloud.session_store.system_vault", lambda: vault)
    return vault



class FakeCloud:
    """极简 pw 桩：登录/刷新/带 Bearer 的社交读接口。"""

    def __init__(self) -> None:
        self.refresh_counter = 0
        self.refresh_cookie = "cookie-v1"
        self.access_counter = 0
        self.requests: list[dict] = []

    @property
    def refresh_calls(self) -> int:
        return self.refresh_counter

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(
            {
                "method": request.method,
                "path": request.url.path,
                "params": dict(request.url.params),
                "auth": request.headers.get("authorization", ""),
                "device": request.headers.get("x-plotpilot-device-id", ""),
                "body": json.loads(request.content) if request.content else None,
                "client": request.headers.get("x-plotpilot-client", ""),
                "cookie": request.headers.get("cookie", ""),
            }
        )
        path = request.url.path
        if path == "/api/v1/auth/login":
            self.access_counter += 1
            return httpx.Response(
                200,
                json={"access_token": f"access-{self.access_counter}", "expires_in": 1800},
                headers={
                    "set-cookie": (
                        f"pp_refresh={self.refresh_cookie}; Path=/api/v1/auth; "
                        "HttpOnly; Secure; SameSite=Strict"
                    )
                },
            )
        if path == "/api/v1/auth/refresh":
            self.refresh_counter += 1
            self.access_counter += 1
            self.refresh_cookie = f"cookie-v{self.refresh_counter + 1}"
            return httpx.Response(
                200,
                json={"access_token": f"access-{self.access_counter}", "expires_in": 1800},
                headers={
                    "set-cookie": (
                        f"pp_refresh={self.refresh_cookie}; Path=/api/v1/auth; "
                        "HttpOnly; Secure; SameSite=Strict"
                    )
                },
            )
        if path == "/api/v1/auth/logout":
            return httpx.Response(200, json={"ok": True})
        if path == COMMENTS:
            auth = request.headers.get("authorization", "")
            if auth == "Bearer stale-token":
                return httpx.Response(401, json={"detail": "token expired"})
            return httpx.Response(200, json={"data": {"unread_count": 3}})
        return httpx.Response(404, json={"detail": "not found"})


@pytest.fixture()
def fake_cloud() -> FakeCloud:
    return FakeCloud()


@pytest.fixture()
def session_file(tmp_path: Path) -> Path:
    return tmp_path / "session.json"


@pytest.fixture()
def service(
    fake_cloud: FakeCloud, session_file: Path
) -> tuple[CloudConnectionService, FakeCloud]:
    settings = CloudSettings(base_url=BASE, session_path=str(session_file))
    store = CloudSessionStore(path=session_file)

    def client_factory():
        # 动态分发：测试可替换 fake_cloud.handler 改写单次行为
        return httpx.Client(
            transport=httpx.MockTransport(lambda request: fake_cloud.handler(request)),
            base_url=BASE,
        )

    return CloudConnectionService(settings, store, client_factory=client_factory), fake_cloud


def test_login_stores_credentials_server_side_only(
    service: tuple[CloudConnectionService, FakeCloud], session_file: Path
):
    connector, cloud = service

    data = connector.login("alice", "pw123")

    # 对外身份概要不含 token/cookie（浏览器零凭证契约）
    assert data == {
        "logged_in": True,
        "expires_at": data["expires_at"],
        "session_revision": data["session_revision"],
        "origin": BASE, "persistence": "system",
        "username": "alice",
        "display_name": "",
        "user_id": "",
    }
    # 请求头带 client 标识（存在性校验非白名单）
    assert cloud.requests[0]["client"] == "plotpilot-kernel"
    assert cloud.requests[0]["body"]["client_scope"] == "community"
    assert len(cloud.requests[0]["device"]) == 32
    payload = json.loads(session_file.read_text())
    assert set(payload) == {"schema", "origin", "record"}
    raw = next(iter(connector._store.vault.records.values()))
    assert json.loads(raw)["refresh_cookie"] == "cookie-v1"
    assert "access-1" not in raw
    assert "access-1" not in repr(connector._store.load())


def test_proxy_requires_login_for_writes(
    service: tuple[CloudConnectionService, FakeCloud],
):
    """非 GET 无会话直接报错（写操作必须登录）。"""
    connector, _ = service
    with pytest.raises(CloudSessionError):
        connector.request("POST", COMMENTS, json_body=WRITE)


def test_proxy_anonymous_get_catalog(
    service: tuple[CloudConnectionService, FakeCloud],
):
    """公开目录 GET 匿名可读（桌面端拉下来自渲染广场的入口）。"""
    connector, cloud = service

    # 未登录直接 GET 公开目录：裸发不带 Authorization
    response = connector.request(
        "GET", "/api/v1/prompt-square/genres"
    )

    assert response.status_code == 404  # 桶未注册该路径但已放行转发
    sent = cloud.requests[0]
    assert sent["method"] == "GET"
    assert sent["path"] == "/api/v1/prompt-square/genres"
    assert sent["auth"] == ""
    assert sent["client"] == "plotpilot-kernel"


def test_proxy_anonymous_get_hot_novels_passes_401_through(
    service: tuple[CloudConnectionService, FakeCloud],
):
    """匿名 GET 受保护路径（hot-novels）：401 原样透传，不拖拽会话/不报错。"""
    connector, _ = service

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/prompt-square/hot-novels":
            return httpx.Response(401, json={"detail": "authentication required"})
        raise AssertionError(f"unexpected path: {request.url.path}")

    service[1].handler = handler

    response = connector.request("GET", "/api/v1/prompt-square/hot-novels")

    assert response.status_code == 401
    assert response.body["detail"] == "authentication required"
    # 匿名路径不产生本地会话副作用
    assert connector.status() == {"logged_in": False, "origin": BASE}


def test_proxy_get_uses_bearer_when_logged_in(
    service: tuple[CloudConnectionService, FakeCloud],
):
    """登录后 GET 目录走 Bearer（个性化/受保护面可访问）。"""
    connector, cloud = service
    connector.login("alice", "pw123")

    connector.request("GET", "/api/v1/prompt-square/hot-novels")

    sent = [r for r in cloud.requests if r["path"] == "/api/v1/prompt-square/hot-novels"][0]
    assert sent["auth"].startswith("Bearer access-")


def test_proxy_success_after_auto_refresh(
    service: tuple[CloudConnectionService, FakeCloud], session_file: Path
):
    connector, cloud = service
    connector.login("alice", "pw123")
    # 人工把凭证改成失效态，触发 401 → refresh → 重发
    connector._store.save(
        CloudSession(
            access_token="stale-token",
            refresh_cookie="cookie-v1",
            expires_at=0.0,
            username="alice",
        )
    )

    response = connector.request("GET", COMMENTS)

    assert response.ok
    assert response.body["data"]["unread_count"] == 3
    # 刷新恰一次（旋转后重发成功，不循环重试）
    assert cloud.refresh_calls == 1
    assert connector._store.load().access_token == "access-2"
    assert len(connector._store.vault.records) == 1
    assert json.loads(next(iter(connector._store.vault.records.values())))["refresh_cookie"] == "cookie-v2"
    assert cloud.requests[-2]["body"] == {}
    assert len(set(req["device"] for req in cloud.requests)) == 1


def test_proxy_path_whitelist(service: tuple[CloudConnectionService, FakeCloud]):
    connector, _ = service
    connector.login("alice", "pw123")

    # 非广场/社交路径：拒绝（数据边界契约——小说/引擎路径永不上云）
    with pytest.raises(ValueError):
        connector.request("GET", "/api/v1/novels/n1")
    with pytest.raises(ValueError):
        connector.request("GET", "/api/v1/engine/generation")
    with pytest.raises(ValueError):
        connector.request("GET", "../etc/passwd")
    with pytest.raises(ValueError):
        connector.request("GET", "http://evil.example.com/api/v1/social/feed")

    # 广场与社交路径放行（桩未注册该路径但已放行转发）
    response = connector.request("GET", "/api/v1/prompt-square/community/assets")
    assert response.status_code == 404


def test_double_401_clears_session_and_reports_expired(
    service: tuple[CloudConnectionService, FakeCloud], session_file: Path
):
    connector, cloud = service
    connector.login("alice", "pw123")
    # 刷新端点返回 401（cookie 链已死）：refresh 拒绝 → 显式失效
    original = cloud.handler

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/auth/refresh":
            return httpx.Response(401, json={"detail": "revoked"})
        return original(request)

    cloud.handler = handler
    connector._store.save(
        CloudSession(
            access_token="stale-token",
            refresh_cookie="cookie-v1",
            expires_at=0.0,
            username="alice",
        )
    )

    with pytest.raises(CloudSessionError):
        connector.request("GET", COMMENTS)
    # 会话清理（本地凭证不残留）
    assert connector.status() == {"logged_in": False, "origin": BASE}


def test_logout_clears_local_session(
    service: tuple[CloudConnectionService, FakeCloud], session_file: Path
):
    connector, _ = service
    connector.login("alice", "pw123")
    assert session_file.exists()

    result = connector.logout()

    assert result == {"logged_in": False, "origin": BASE}
    assert not session_file.exists()
    assert connector.status() == {"logged_in": False, "origin": BASE}


def test_pool_reuses_connections_without_replaying_cookies(session_file: Path):
    clients = []
    requests = []

    def handler(request: httpx.Request):
        requests.append(request)
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(
                200, json={"access_token": "first"},
                headers={"set-cookie": "pp_refresh=secret; Path=/; Secure"},
            )
        return httpx.Response(200, json={}, headers={"set-cookie": "other=private; Path=/"})

    def factory():
        client = httpx.Client(base_url=BASE, transport=httpx.MockTransport(handler))
        clients.append(client)
        return client

    connector = CloudConnectionService(CloudSettings(base_url=BASE), CloudSessionStore(session_file), client_factory=factory)
    assert connector.status() == {"logged_in": False, "origin": BASE}
    assert not clients
    connector.login("alice", "pw")
    connector.request("GET", "/api/v1/prompt-square/assets")
    connector.logout()
    connector.request("GET", "/api/v1/prompt-square/genres")
    connector.close()

    assert len(clients) == 1 and clients[0].is_closed
    assert [r.headers.get("cookie") for r in requests] == [None, None, "pp_refresh=secret", None]
    assert "authorization" not in requests[-1].headers


def test_parallel_401s_rotate_the_same_cookie_once(service):
    connector, cloud = service
    connector._store.save(CloudSession("stale-token", "cookie-v1", username="alice"))
    both_sent = Barrier(2, timeout=5)
    original = cloud.handler

    def handler(request: httpx.Request):
        if request.headers.get("authorization") == "Bearer stale-token":
            both_sent.wait()
        return original(request)

    cloud.handler = handler
    with ThreadPoolExecutor(max_workers=2) as pool:
        calls = [pool.submit(connector.request, "GET", COMMENTS) for _ in range(2)]
        assert all(call.result().ok for call in calls)
    assert cloud.refresh_calls == 1
    assert [r["cookie"] for r in cloud.requests if r["path"].endswith("/refresh")] == ["pp_refresh=cookie-v1"]


def test_delayed_401_cannot_replay_write_as_another_user(service):
    connector, cloud = service
    connector.login("alice", "pw")
    sent, release = Event(), Event()
    original = cloud.handler
    attempts = []

    def handler(request: httpx.Request):
        if request.url.path == COMMENTS:
            attempts.append(request.headers.get("authorization"))
            sent.set()
            assert release.wait(5)
            return httpx.Response(401)
        return original(request)

    cloud.handler = handler
    with ThreadPoolExecutor(max_workers=1) as pool:
        call = pool.submit(connector.request, "POST", COMMENTS, json_body=WRITE)
        assert sent.wait(5)
        connector.login("bob", "pw")
        release.set()
        with pytest.raises(CloudSessionError):
            call.result()
    assert cloud.refresh_calls == 0
    assert connector.status()["username"] == "bob"
    assert attempts == ["Bearer access-1"]


def test_cloud_origin_and_session_migration(monkeypatch, tmp_path):
    monkeypatch.delenv("PLOTPILOT_CLOUD_BASE_URL", raising=False)
    monkeypatch.delenv("PLOTPILOT_CLOUD_SESSION_PATH", raising=False)
    cloud = BackendSettings.from_env(tmp_path).cloud
    assert cloud.base_url == CloudSettings().base_url == "https://vibmood.com"
    assert Path(cloud.session_path).name != "cloud-session.json"

    monkeypatch.setenv("PLOTPILOT_CLOUD_BASE_URL", BASE + "/")
    monkeypatch.setenv("PLOTPILOT_CLOUD_SESSION_PATH", "custom.json")
    configured = BackendSettings.from_env(tmp_path).cloud
    assert configured.base_url == BASE
    assert configured.session_path == "custom.json"


def _connect(path, cloud, origin=BASE):
    return CloudConnectionService(
        CloudSettings(base_url=origin, session_path=str(path)),
        CloudSessionStore(path),
        client_factory=lambda: httpx.Client(
            base_url=origin, transport=httpx.MockTransport(lambda r: cloud.handler(r)),
        ),
    )


def test_restart_uses_vault_rotates_before_first_access_and_keeps_device(session_file, fake_cloud, vault):
    original = _connect(session_file, fake_cloud)
    original.login("alice", "pw")
    original.close()
    restored = _connect(session_file, fake_cloud)
    assert restored.status()["username"] == "alice"
    assert not restored._store.load().access_token
    assert restored.request("GET", COMMENTS).ok
    assert fake_cloud.refresh_calls == 1
    assert fake_cloud.requests[1]["cookie"] == "pp_refresh=cookie-v1"
    assert fake_cloud.requests[1]["body"] == {}
    assert fake_cloud.requests[2]["auth"] == "Bearer access-2"
    restored.logout()
    assert fake_cloud.requests[-1]["cookie"] == "pp_refresh=cookie-v2"
    assert fake_cloud.requests[-1]["body"] == {}
    assert len({r["device"] for r in fake_cloud.requests}) == 1
    assert not vault.records and not session_file.exists()
    restored.login("bob", "pw")
    assert fake_cloud.requests[-1]["device"] == fake_cloud.requests[0]["device"]


def test_change_origin_requires_login_and_never_reuses_previous_device(session_file, fake_cloud, vault):
    original = _connect(session_file, fake_cloud)
    original.login("alice", "pw")
    fresh = _connect(session_file, fake_cloud, "https://other.test")
    assert not fresh.status()["logged_in"] and not vault.records
    assert len(fake_cloud.requests) == 1
    fresh.request("GET", "/api/v1/prompt-square/assets")
    assert fake_cloud.requests[-1]["auth"] == fake_cloud.requests[-1]["device"] == ""
    fresh.login("bob", "pw")
    assert fake_cloud.requests[-1]["device"] != fake_cloud.requests[0]["device"]
    assert not _connect(session_file, fake_cloud).status()["logged_in"]


def test_legacy_plaintext_requires_fresh_community_login(tmp_path, fake_cloud, vault):
    current = tmp_path / "cloud-session-vibmood.json"
    earlier = tmp_path / "cloud-session.json"
    for path in (current, earlier):
        path.write_text(json.dumps({"access_token": "legacy", "refresh_cookie": "unbound"}))
    connector = _connect(current, fake_cloud)
    status = connector.status()
    assert not status["logged_in"] and "重新登录" in status["notice"]
    assert not current.exists() and not earlier.exists()
    assert not vault.records and not fake_cloud.requests
    assert connector.login("alice", "pw")["persistence"] == "system"
    assert len(vault.records) == 1


def test_vault_unavailable_never_writes_credentials_and_does_not_restore_old_user(
    session_file, fake_cloud, vault,
):
    connector = _connect(session_file, fake_cloud)
    connector.login("alice", "pw")
    vault.locked = True
    result = connector.login("bob", "pw")
    assert result["persistence"] == "memory" and result["notice"]
    assert connector.request("GET", COMMENTS).ok
    assert not session_file.exists()
    for path in session_file.parent.iterdir():
        assert "access-" not in path.read_text() and "cookie-v" not in path.read_text()
    vault.locked = False
    assert not _connect(session_file, fake_cloud).status()["logged_in"]


def test_vault_unavailable_at_startup_can_log_out_without_resurrecting_old_session(
    session_file, fake_cloud, vault,
):
    _connect(session_file, fake_cloud).login("alice", "pw")
    vault.locked = True
    connector = _connect(session_file, fake_cloud)
    assert not connector.status()["logged_in"]
    connector.logout()
    vault.locked = False
    assert not _connect(session_file, fake_cloud).status()["logged_in"]


def test_bad_device_file_resets_installation_and_requires_login(session_file, fake_cloud, vault):
    first = _connect(session_file, fake_cloud, "https://vibmood.com")
    first.login("alice", "pw")
    session_file.with_suffix(".device").write_text("incomplete")
    restored = _connect(session_file, fake_cloud, "https://vibmood.com")
    assert not restored.status()["logged_in"]
    assert len(fake_cloud.requests) == 1 and not vault.records
    restored.login("alice", "pw")
    assert fake_cloud.requests[-1]["device"] != fake_cloud.requests[0]["device"]


@pytest.mark.parametrize("failure", [429, 503, "disconnect", "malformed"])
def test_refresh_transient_failure_preserves_vault_for_retry(session_file, fake_cloud, vault, failure):
    initial = _connect(session_file, fake_cloud)
    initial.login("alice", "pw")
    connector = _connect(session_file, fake_cloud)
    original = fake_cloud.handler

    def fail(request):
        assert request.url.path == "/api/v1/auth/refresh"
        if failure == "disconnect":
            raise httpx.ConnectTimeout("sensitive diagnostic")
        if failure == "malformed":
            return httpx.Response(200, json={})
        return httpx.Response(failure)

    fake_cloud.handler = fail
    with pytest.raises(CloudConnectionError) as error:
        connector.request("GET", COMMENTS)
    assert "sensitive" not in str(error.value)
    assert connector.status()["logged_in"] and vault.records
    fake_cloud.handler = original
    assert connector.request("GET", COMMENTS).ok


def test_expired_successor_does_not_loop_or_leave_credentials(service, vault):
    connector, cloud = service
    connector.login("alice", "pw")
    original = cloud.handler
    cloud.handler = lambda request: httpx.Response(401) if request.url.path == COMMENTS else original(request)
    with pytest.raises(CloudSessionError):
        connector.request("GET", COMMENTS)
    assert cloud.refresh_calls == 1
    assert not connector.status()["logged_in"] and not vault.records


@pytest.mark.parametrize("next_action", ["logout", "switch"])
def test_inflight_login_cannot_override_a_new_intent(service, next_action):
    connector, cloud = service
    original = cloud.handler
    sent, release = Event(), Event()

    def delayed(request):
        if json.loads(request.content).get("username") == "alice":
            sent.set()
            assert release.wait(5)
        return original(request)

    cloud.handler = delayed
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(connector.login, "alice", "pw")
        assert sent.wait(5)
        if next_action == "logout":
            connector.logout()
        else:
            connector.login("bob", "pw")
        release.set()
        with pytest.raises(CloudSessionError):
            pending.result()
    assert connector.status().get("username") == ("bob" if next_action == "switch" else None)


def test_old_page_cannot_read_new_accounts_resources_after_switch(service):
    connector, cloud = service
    path = COMMENTS
    connector.request("GET", "/api/v1/prompt-square/genres", session_revision="")
    assert not cloud.requests[-1]["auth"]
    revision = connector.login("alice", "pw")["session_revision"]
    assert connector.request("GET", path, session_revision=revision).ok
    next_revision = connector.login("bob", "pw")["session_revision"]
    count = len(cloud.requests)
    for stale in ("", revision):
        with pytest.raises(CloudSessionError):
            connector.request("GET", path, session_revision=stale)
    assert len(cloud.requests) == count
    assert connector.request("GET", path, session_revision=next_revision).ok
    assert connector.request("GET", path).ok


def test_old_page_cannot_submit_comment_after_sign_in_switch(service):
    connector, cloud = service
    revision = connector.login("alice", "pw")["session_revision"]
    connector.login("bob", "pw")
    with pytest.raises(CloudSessionError):
        connector.request("POST", COMMENTS, json_body=WRITE, session_revision=revision)
    assert len(cloud.requests) == 2


@pytest.mark.parametrize(("method", "path", "fields"), [
    ("GET", "/api/v1/prompt-square/assets", {"q": "小说", "limit": 24}),
    ("GET", "/api/v1/prompt-square/assets", {"slot": "resource", "genre": "modern-urban"}),
    ("GET", "/api/v1/prompt-square/assets/hook.scifi-countdown-crisis", {}),
    ("GET", "/api/v1/prompt-square/hot-novels", {"limit": 20}),
    ("GET", "/api/v1/prompt-square/community/assets", {"sort": "recent", "cursor": "a=b"}),
    ("GET", "/api/v1/prompt-square/community/assets/pub-1", {}),
    ("GET", COMMENTS, {"limit": 20}),
    ("POST", COMMENTS, WRITE),
    ("POST", COMMENTS.replace("comments", "events"), {"event_type": "view", "idempotency_key": "read-1"}),
    ("POST", "/api/v1/prompt-square/repository/assets", {"asset_id": "pub-1"}),
])
def test_ui_operations_preserve_only_declared_fields(method, path, fields, service):
    connector, cloud = service
    connector.login("alice", "pw")
    connector.request(method, path, **({"params": fields} if method == "GET" else {"json_body": fields}))
    assert cloud.requests[-1]["path"] == path
    if method == "POST":
        assert cloud.requests[-1]["body"] == fields
    else:
        assert cloud.requests[-1]["params"] == {key: str(value) for key, value in fields.items()}


@pytest.mark.parametrize(("method", "path", "fields"), [
    ("POST", "/api/v1/shares/from-chapters", {"chapters": []}),
    ("POST", "/api/v1/prompt-square/repository/drafts", {"documents": []}),
    ("POST", "/api/v1/prompt-square/repository/assets", {"asset_id": "c1", "manuscript": "private"}),
    ("POST", COMMENTS, dict(WRITE, chapters=[])),
    ("POST", COMMENTS, dict(WRITE, body=" ")),
    ("POST", COMMENTS, dict(WRITE, body="a" * 2001)),
    ("POST", COMMENTS.replace("comments", "events"), {"event_type": "apply", "idempotency_key": "request"}),
    ("GET", COMMENTS, {"body": "private"}),
    ("GET", "/api/v1/prompt-square/assets", {"limit": 100}),
    ("GET", "/api/v1/prompt-square/assets", {"slot": "writing_style"}),
    ("GET", "/api/v1/prompt-square/community/assets", {"slot": "work"}),
    ("GET", "/api/v1/prompt-square/assets", {"q": ["private"]}),
    ("POST", "/api/v1/prompt-square/genres", {}),
])
def test_unavailable_operations_and_extra_fields_never_leave_process(method, path, fields, service):
    connector, cloud = service
    with pytest.raises(ValueError):
        connector.request(method, path, **({"params": fields} if method == "GET" else {"json_body": fields}))
    assert not cloud.requests


@pytest.mark.parametrize("origin", ["http://cloud.test", "https://cloud.test/subpath", "https://user@cloud.test"])
def test_invalid_cloud_configuration_cannot_receive_credentials(origin, session_file, fake_cloud):
    connector = _connect(session_file, fake_cloud, origin)
    with pytest.raises(CloudConnectionError):
        connector.login("alice", "pw")
    assert not fake_cloud.requests
    assert not session_file.exists()


def test_memory_only_after_metadata_write_failure(session_file, fake_cloud, vault, monkeypatch):
    connector = _connect(session_file, fake_cloud)
    connector.login("alice", "pw")

    def fail_pointer(*args):
        raise OSError("unwritable")

    monkeypatch.setattr("infrastructure.cloud.session_store._replace", fail_pointer)
    assert connector.login("bob", "pw")["persistence"] == "memory"
    assert connector.status()["username"] == "bob"
    assert not session_file.exists() and not vault.records
    assert not _connect(session_file, fake_cloud).status()["logged_in"]


def test_share_only_selected_text_and_require_authenticated_session():
    from application.cloud.operations import validate_operation

    path = "/api/v1/prompt-square/community/submissions"
    common = dict(title="北山", summary="雨中", idempotency_key="request-1")
    seed = dict(common, kind="book_seed", work="作品", resource="资源", stage="阶段")
    style = dict(common, kind="writing_style", style="简洁")
    for payload in (style, seed):
        assert validate_operation("POST", path, payload, None).login
    for payload in (dict(seed, style="不应外传"), dict(style, work="不应外传"),
                    dict(style, chapter="私密正文"), dict(seed, stage=" "), dict(style, user_id="other")):
        with pytest.raises(ValueError):
            validate_operation("POST", path, payload, None)
