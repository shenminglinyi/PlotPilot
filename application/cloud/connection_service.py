"""Desktop community connection. Tokens and cookies never enter browser responses."""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from http.cookiejar import DefaultCookiePolicy
from threading import Lock
from typing import Any

import httpx

from application.cloud.operations import cloud_origin, validate_operation
from infrastructure.cloud.session_store import CloudSession, CloudSessionStore
from interfaces.api.settings import CloudSettings

CLIENT_HEADER = "x-plotpilot-client"
REFRESH_COOKIE_NAME = "pp_refresh"


class CloudSessionError(RuntimeError):
    """User action is needed to resume this session."""


class CloudConnectionError(RuntimeError):
    """Transport or temporary upstream error. Preserve the active session."""


@dataclass(frozen=True)
class CloudResponse:
    status_code: int
    body: dict[str, Any]

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 300


class CloudConnectionService:
    def __init__(
        self,
        settings: CloudSettings,
        store: CloudSessionStore,
        *,
        client_factory=None,
        clock=time.time,
    ) -> None:
        self._settings = settings
        self._store = store
        try:
            self._origin = cloud_origin(settings.base_url)
        except ValueError:
            # A misconfigured optional community service must not prevent local writing.
            self._origin = ""
        self._store.bind(self._origin)
        self._client_factory = client_factory or self._default_client
        self._clock = clock
        self._client: httpx.Client | None = None
        self._client_lock = Lock()
        self._session_lock = Lock()
        self._login_generation = uuid.uuid4().hex
        self._login_attempt = 0

    def _require_origin(self) -> None:
        if not self._origin:
            raise CloudConnectionError("社区地址无效，请使用 HTTPS 服务地址。")

    def _get_client(self) -> httpx.Client:
        self._require_origin()
        with self._client_lock:
            if self._client is None:
                client = self._client_factory()
                # Pool connections, never the server's cookie jar.
                client.cookies.jar.set_policy(DefaultCookiePolicy(allowed_domains=()))
                self._client = client
            return self._client

    def close(self) -> None:
        with self._client_lock:
            if self._client is not None:
                self._client.close()
                self._client = None

    def _headers(self) -> dict[str, str]:
        return {
            CLIENT_HEADER: self._settings.client_name,
            "x-plotpilot-device-id": self._store.device_id(),
        }

    def login(self, username: str, password: str) -> dict[str, Any]:
        client = self._get_client()
        with self._session_lock:
            self._login_attempt += 1
            attempt = self._login_attempt
            headers = self._headers()
        try:
            response = client.post(
                "/api/v1/auth/login",
                json={"username": username, "password": password, "client_scope": "community"},
                headers=headers,
            )
        except httpx.HTTPError:
            raise CloudConnectionError("社区暂时无法连接，请稍后重试。") from None
        if response.status_code in (401, 403):
            raise CloudSessionError("登录未成功，请检查账号、密码和设备状态。")
        if response.status_code != 200:
            raise CloudConnectionError("社区登录服务暂不可用，请稍后重试。")
        session = self._parse_session(response, CloudSession("", "", username=username))
        with self._session_lock:
            if attempt != self._login_attempt:
                raise CloudSessionError("登录状态已变更，请重新确认当前账号。")
            self._store.save(session)
            self._login_generation = uuid.uuid4().hex
            return self._summary(session)

    def logout(self) -> dict[str, Any]:
        self._require_origin()
        with self._session_lock:
            self._login_attempt += 1
            self._login_generation = uuid.uuid4().hex
            session = self._store.load()
            self._store.clear()
            summary = self._summary(None)
        if session and session.refresh_cookie:
            try:
                response = self._post_with_refresh_cookie("/api/v1/auth/logout", session)
                unavailable = response.status_code not in (200, 204, 401)
            except httpx.HTTPError:
                unavailable = True
            if unavailable:
                summary["notice"] = "本机已退出，云端暂时无法确认注销。"
        return summary

    def _summary(self, session: CloudSession | None) -> dict:
        result = {"logged_in": bool(session), "origin": self._origin}
        if self._store.notice:
            result["notice"] = self._store.notice
        if session:
            result.update(
                username=session.username, display_name=session.display_name, user_id=session.user_id,
                session_revision=self._login_generation,
                expires_at=session.expires_at,
                persistence="system" if self._store.persistent else "memory",
            )
        return result

    def status(self) -> dict:
        self._require_origin()
        with self._session_lock:
            return self._summary(self._store.load())

    def request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        session_revision: str | None = None,
    ) -> CloudResponse:
        operation = validate_operation(method, path, json_body, params)
        self._require_origin()
        with self._session_lock:
            session = self._store.load()
            generation = self._login_generation
            if session_revision is not None and (session or session_revision or method != "GET"):
                self._assert_same_login(session_revision)
            if not session and operation.login:
                raise CloudSessionError("请先登录社区。")
            # On restart only the refresh credential survives. Never send a
            # placeholder bearer or silently downgrade authenticated writes.
            restored = bool(session and not session.access_token)
            if restored:
                session = self._refresh(session)

        first = self._send(session, method, path, json_body, params)
        with self._session_lock:
            self._assert_same_login(generation)
            if first.status_code != 401 or session is None:
                return _to_cloud_response(first)
            current = self._store.load()
            if not current or (restored and current is session):
                self._expire()
            # Serialize rotation. One 401 batch shares its successor, including writes.
            refreshed = self._refresh(session) if current is session else current
        second = self._send(refreshed, method, path, json_body, params)
        with self._session_lock:
            self._assert_same_login(generation)
            if second.status_code == 401:
                if self._store.load() is refreshed:
                    self._expire()
                raise CloudSessionError("登录状态已变更，请刷新。")
        return _to_cloud_response(second)

    def _assert_same_login(self, generation: str) -> None:
        if generation != self._login_generation:
            raise CloudSessionError("登录状态已变更，请刷新。")

    def _expire(self) -> None:
        self._store.clear()
        self._login_generation = uuid.uuid4().hex
        raise CloudSessionError("社区登录已过期，请重新登录。")

    def _post_with_refresh_cookie(self, path: str, session: CloudSession) -> httpx.Response:
        client = self._get_client()
        request = client.build_request(
            "POST", path, json={}, cookies={REFRESH_COOKIE_NAME: session.refresh_cookie},
            headers=self._headers(),
        )
        return client.send(request)

    def _parse_session(self, response: httpx.Response, previous: CloudSession) -> CloudSession:
        payload = _safe_json(response)
        pair = payload.get("data") if isinstance(payload.get("data"), dict) else payload
        token = pair.get("access_token")
        try:
            ttl = int(pair.get("expires_in") or 0)
        except (ValueError, TypeError, OverflowError):
            ttl = -1
        if not isinstance(token, str) or not token or not token.isprintable() or not token.isascii() or ttl < 0:
            raise CloudConnectionError("社区登录响应异常，请稍后重试。")
        return CloudSession(
            access_token=token,
            refresh_cookie=_extract_refresh_cookie(response) or previous.refresh_cookie,
            expires_at=self._clock() + ttl,
            username=previous.username,
            display_name=str(pair.get("display_name") or previous.display_name),
            user_id=str(pair.get("user_id") or previous.user_id),
        )

    def _refresh(self, session: CloudSession) -> CloudSession:
        if not session.refresh_cookie:
            self._expire()
        try:
            response = self._post_with_refresh_cookie("/api/v1/auth/refresh", session)
        except httpx.HTTPError:
            raise CloudConnectionError("社区暂时无法连接，请稍后重试。") from None
        if response.status_code in (401, 403):
            self._expire()
        if response.status_code != 200:
            raise CloudConnectionError("社区登录服务暂不可用，请稍后重试。")
        rotated = self._parse_session(response, session)
        self._store.save(rotated)
        return rotated

    def _send(
        self,
        session: CloudSession | None,
        method: str,
        path: str,
        json_body: dict[str, Any] | None,
        params: dict[str, Any] | None,
    ) -> httpx.Response:
        headers = {CLIENT_HEADER: self._settings.client_name}
        if session:
            headers.update(self._headers())
            headers["Authorization"] = f"Bearer {session.access_token}"
        try:
            return self._get_client().request(method, path, json=json_body, params=params, headers=headers)
        except httpx.HTTPError:
            raise CloudConnectionError("社区暂时无法连接，请稍后重试。") from None

    def _default_client(self) -> httpx.Client:
        return httpx.Client(
            base_url=self._origin, verify=httpx.create_ssl_context(),
            timeout=self._settings.request_timeout_seconds, follow_redirects=False,
        )


def _extract_refresh_cookie(response: httpx.Response) -> str:
    for cookie in response.cookies.jar:
        if cookie.name == REFRESH_COOKIE_NAME and cookie.value:
            return cookie.value
    return ""


def _to_cloud_response(response: httpx.Response) -> CloudResponse:
    return CloudResponse(status_code=response.status_code, body=_safe_json(response))


def _safe_json(response: httpx.Response) -> dict[str, Any]:
    try:
        payload = response.json()
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}
