"""Community sessions for a single desktop profile, serialized by CloudConnectionService.

The local file stores only a non-secret reference. The system login's vault owns
the refresh credential. A fresh process must rotate it before obtaining access.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from infrastructure.cloud.credentials import CredentialVault, system_vault

logger = logging.getLogger(__name__)
DEFAULT_ORIGIN = "https://vibmood.com"
_SCHEMA = "plotpilot-community-v2"


@dataclass(frozen=True)
class CloudSession:
    access_token: str = field(repr=False)
    refresh_cookie: str = field(repr=False)
    expires_at: float = 0.0
    username: str = ""
    display_name: str = ""
    user_id: str = ""


def _replace(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, prefix=".community-", delete=False,
    ) as temp:
        temp.write(value)
    try:
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def _read_object(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _legacy(data: dict) -> bool:
    return "access_token" in data and "refresh_cookie" in data


@dataclass
class CloudSessionStore:
    path: Path
    vault: CredentialVault | None = None
    origin: str = field(default=DEFAULT_ORIGIN, init=False)
    notice: str = field(default="", init=False)
    _cache: CloudSession | None = field(default=None, init=False)
    _loaded: bool = field(default=False, init=False)
    _record: str = field(default="", init=False)
    _device: str = field(default="", init=False)
    _ephemeral: bool = field(default=False, init=False)

    def bind(self, origin: str) -> None:
        if self._loaded or self._device:
            raise RuntimeError("Cannot rebind an active session store")
        self.origin = origin

    @property
    def persistent(self) -> bool:
        return bool(self._record and self._cache)

    def device_id(self) -> str:
        if self._device:
            return self._device
        # Keep the previous installation ID only on its original service.
        suffix = "" if self.origin == DEFAULT_ORIGIN else "-" + uuid.uuid5(uuid.NAMESPACE_URL, self.origin).hex
        path = self.path.with_suffix(".device" + suffix)
        candidate = uuid.uuid4().hex
        try:
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                # Publish only a complete file, including on concurrent first launch.
                with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
                    temp.write(candidate.encode("ascii"))
                try:
                    os.link(temp.name, path)
                except FileExistsError:
                    pass
                finally:
                    Path(temp.name).unlink(missing_ok=True)
            try:
                self._device = uuid.UUID(path.read_text(encoding="ascii").strip()).hex
            except ValueError:
                _replace(path, candidate)
                self._device = candidate
        except OSError:
            self._memory_only()
            self._device = candidate
        return self._device

    def _memory_only(self) -> None:
        self._ephemeral = True
        self.notice = "无法使用系统凭据库或本机配置目录，本次登录仅在当前进程中有效。"

    def _vault(self) -> CredentialVault:
        if self.vault is None:
            self.vault = system_vault()
        return self.vault

    def _forget(self, record: str) -> None:
        if not record:
            return
        try:
            self._vault().delete_password(record, "community")
        except Exception:
            # Don't expose backend exceptions, which may include sensitive arguments.
            logger.warning("Community credential deletion unavailable")
            self.notice = "无法清除系统凭据库中的旧记录，请在系统凭据管理器中检查 PlotPilot。"

    def _load_pointer(self) -> dict:
        # Neither old filename proves the issuing origin or the account scope.
        # Do not convert an unrestricted legacy login into a community session.
        paths = [self.path]
        if self.path.name == "cloud-session-vibmood.json":
            paths.append(self.path.with_name("cloud-session.json"))
        pointer = {}
        for path in paths:
            if path.is_symlink():
                if path == self.path:
                    raise OSError("Session metadata must be a regular file")
                continue
            data = _read_object(path)
            if _legacy(data):
                path.unlink()
                self.notice = "旧版登录已清除。请重新登录社区，作品和本地设置不受影响。"
            elif path == self.path:
                pointer = data
        return pointer

    def load(self) -> CloudSession | None:
        if self._loaded:
            return self._cache
        self._loaded = True
        try:
            pointer = self._load_pointer()
            if not pointer:
                return None
            if pointer.get("schema") != _SCHEMA:
                self._memory_only()
                return None
            record = "PlotPilot.community." + uuid.UUID(str(pointer["record"])).hex
            self._record = record
            if pointer.get("origin") != self.origin:
                self.clear()
                self.notice = "社区服务地址已更改，请重新登录。"
                return None
            device = self.device_id()
            if self._ephemeral:
                return None
            raw = self._vault().get_password(record, "community")
            data = json.loads(raw or "{}")
            if (not isinstance(data, dict) or data.get("origin") != self.origin
                    or data.get("device") != device or data.get("scope") != "community"
                    or not isinstance(data.get("refresh_cookie"), str) or not data["refresh_cookie"]):
                self.clear()
                self.notice = "本机登录已失效，请重新登录社区。"
                return None
            self._cache = CloudSession(
                access_token="", refresh_cookie=data["refresh_cookie"],
                username=str(data["username"]), display_name=str(data["display_name"]),
                user_id=str(data["user_id"]),
            )
        except Exception:
            self._memory_only()
        return self._cache

    def save(self, session: CloudSession) -> None:
        self.load()
        previous = self._record
        self._cache = session
        device = self.device_id()
        if not session.refresh_cookie or self._ephemeral:
            self._detach()
            self._memory_only()
            return
        key = uuid.uuid4().hex
        record = "PlotPilot.community." + key
        payload = {
            "origin": self.origin, "device": device, "scope": "community",
            "refresh_cookie": session.refresh_cookie, "username": session.username,
            "display_name": session.display_name, "user_id": session.user_id,
        }
        try:
            self._vault().set_password(record, "community", json.dumps(payload, ensure_ascii=False))
            _replace(self.path, json.dumps({"schema": _SCHEMA, "origin": self.origin, "record": key}))
        except Exception:
            self._forget(record)
            # A failed account switch must not resurrect an old user at next start.
            self._detach()
            self._memory_only()
            return
        # The newly persisted reference is visible before the old item is retired.
        self._record = record
        self.notice = ""
        self._forget(previous)

    def clear(self) -> None:
        self._cache = None
        self._loaded = True
        self._detach()

    def _detach(self) -> None:
        if self._record:
            try:
                self.path.unlink(missing_ok=True)
            except OSError:
                self._memory_only()
            self._forget(self._record)
            self._record = ""
