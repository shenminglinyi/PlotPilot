"""Outbound contract for each action available in the desktop community UI."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, ValidationError


def cloud_origin(value: str) -> str:
    """Return a canonical, absolute origin. Plain HTTP is for local development only."""
    if not value or any(c.isspace() or c in "\\%?#@" for c in value):
        raise ValueError("Invalid community origin")
    url = urlsplit(value)
    host = (url.hostname or "").encode("idna").decode("ascii")
    loopback = host in ("localhost", "127.0.0.1", "::1")
    if not host or url.path not in ("", "/") or not (
        url.scheme == "https" or (url.scheme == "http" and loopback)
    ):
        raise ValueError("Invalid community origin")
    default = 443 if url.scheme == "https" else 80
    authority = f"[{host}]" if ":" in host else host
    return f"{url.scheme}://{authority}" + (f":{url.port}" if url.port not in (None, default) else "")


_ID = r"[A-Za-z0-9_-][A-Za-z0-9._:-]{0,190}"
_KEY = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")]


class _Fields(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class _Page(_Fields):
    limit: int = Field(default=20, ge=1, le=100)


class _Ranking(_Fields):
    limit: int = Field(default=20, ge=1, le=20)


class _Catalogue(_Fields):
    q: str = Field(default="", max_length=256)
    genre: str = Field(default="", max_length=96)
    zone: str = Field(default="", max_length=96)
    cursor: str = Field(default="", max_length=1024)
    limit: int = Field(default=24, ge=1, le=60)


class _Community(_Catalogue):
    limit: int = Field(default=30, ge=1, le=100)
    sort: Literal["hot", "recent", "discussed"] = "hot"


class _Save(_Fields):
    asset_id: str = Field(pattern=f"^{_ID}$")


class _Comment(_Fields):
    body: str = Field(min_length=1, max_length=2000, pattern=r"\S")
    idempotency_key: _KEY


class _View(_Fields):
    event_type: Literal["view"]
    idempotency_key: _KEY


@dataclass(frozen=True)
class Operation:
    method: str
    route: str
    schema: type[_Fields]
    login: bool = False


_OPERATIONS = (
    Operation("GET", "genres", _Fields),
    Operation("GET", "assets", _Catalogue),
    Operation("GET", f"assets/{_ID}", _Fields),
    Operation("GET", "hot-novels", _Ranking),
    Operation("GET", "community/assets", _Community),
    Operation("GET", f"community/assets/{_ID}", _Fields),
    Operation("GET", f"community/assets/{_ID}/comments", _Page, True),
    Operation("POST", "repository/assets", _Save, True),
    Operation("POST", f"community/assets/{_ID}/comments", _Comment, True),
    Operation("POST", f"community/assets/{_ID}/events", _View, True),
)


def validate_operation(method: str, path: str, body: dict | None, params: dict | None) -> Operation:
    prefix = "/api/v1/prompt-square/"
    if not path.startswith(prefix):
        raise ValueError("不支持该社区操作")
    for op in _OPERATIONS:
        if op.method != method or not re.fullmatch(op.route, path[len(prefix):]):
            continue
        fields, extra = (params, body) if method == "GET" else (body, params)
        if extra:
            raise ValueError("请检查社区请求字段")
        try:
            op.schema.model_validate(fields or {})
        except ValidationError:
            raise ValueError("社区参数无效，请检查输入后重试") from None
        return op
    raise ValueError("不支持该社区操作")
