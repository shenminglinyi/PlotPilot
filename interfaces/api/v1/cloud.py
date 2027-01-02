"""Cloud connector routes: 广场+社交代理（内核唯一上云通道）.

连接器仅供本机回环客户端使用。允许的查询、收藏、浏览和评论字段由
application.cloud.operations 定义，不包含作品、章节和引擎数据上传。
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from application.cloud.connection_service import (
    CloudConnectionError,
    CloudConnectionService,
    CloudResponse,
    CloudSessionError,
)
from interfaces.api.dependencies import get_cloud_connection_service

logger = logging.getLogger(__name__)

@asynccontextmanager
async def _cloud_lifespan(app: FastAPI):
    # 在并发请求进入前创建唯一的会话仓库。HTTP 连接池仍按需初始化。
    service = get_cloud_connection_service()
    try:
        yield
    finally:
        service.close()
        get_cloud_connection_service.cache_clear()


# 连接器使用同步 HTTPX。普通 def 路由由 FastAPI 在线程池运行，避免阻塞其他 API。
router = APIRouter(prefix="/cloud", tags=["cloud"], lifespan=_cloud_lifespan)


def _assert_loopback_client(request: Request) -> None:
    """连接器路由只接受本机回环客户端（推演修正 8：局域网代打洞）。"""
    client = request.client
    host = (client.host if client else "") or ""
    if host not in ("127.0.0.1", "::1", "::ffff:127.0.0.1", "localhost"):
        logger.warning("[CloudRoutes] non-loopback client rejected: %s", host)
        raise HTTPException(status_code=403, detail="cloud connector is loopback-only")


class CloudLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=191)
    password: SecretStr


class CloudProxyResponse(BaseModel):
    status_code: int
    body: dict[str, Any] = Field(default_factory=dict)


# ── 会话面 ──


@router.get("/session")
def cloud_session_status(
    _guard: None = Depends(_assert_loopback_client),
    service: CloudConnectionService = Depends(get_cloud_connection_service),
):
    try:
        return {"data": service.status()}
    except CloudConnectionError as exc:
        raise HTTPException(502, str(exc)) from None


@router.post("/session")
def cloud_session_login(
    body: CloudLoginRequest,
    _guard: None = Depends(_assert_loopback_client),
    service: CloudConnectionService = Depends(get_cloud_connection_service),
):
    if not 1 <= len(body.password.get_secret_value()) <= 512:
        raise HTTPException(422, "请检查密码长度。")
    try:
        data = service.login(body.username, body.password.get_secret_value())
    except CloudConnectionError as exc:
        raise HTTPException(502, str(exc)) from None
    except CloudSessionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return {"data": data}


@router.delete("/session")
def cloud_session_logout(
    _guard: None = Depends(_assert_loopback_client),
    service: CloudConnectionService = Depends(get_cloud_connection_service),
):
    try:
        return {"data": service.logout()}
    except CloudConnectionError as exc:
        raise HTTPException(502, str(exc)) from None


# ── 代理面：/cloud/proxy → 白名单内的 pw 广场+社交接口 ──


class CloudProxyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    method: Literal["GET", "POST"]
    path: str = Field(min_length=1, max_length=400)
    session_revision: str | None = Field(default=None, max_length=64)
    body: dict[str, Any] = Field(default_factory=dict)
    params: dict[str, Any] = Field(default_factory=dict)


@router.post("/proxy")
def cloud_proxy(
    payload: CloudProxyRequest,
    _guard: None = Depends(_assert_loopback_client),
    service: CloudConnectionService = Depends(get_cloud_connection_service),
):
    """受控代理：路径白名单（广场+社交）+ Bearer + 401 单次自动刷新。"""
    try:
        response: CloudResponse = service.request(
            payload.method,
            payload.path,
            json_body=payload.body or None,
            params=payload.params or None,
            # Older read-only clients omit the revision. Modern clients also bind
            # guest pages (empty string), and writes always require a login.
            session_revision=payload.session_revision if payload.method == "GET" else payload.session_revision or "",
        )
    except CloudSessionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except CloudConnectionError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if response.status_code >= 500:
        raise HTTPException(
            status_code=502, detail=f"cloud upstream {response.status_code}"
        )
    return CloudProxyResponse(status_code=response.status_code, body=response.body)
