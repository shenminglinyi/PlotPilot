"""Shared HTTP transport settings for AI providers."""

from __future__ import annotations

import ssl
from dataclasses import dataclass
from functools import cache

import httpx


@cache
def gateway_ssl_context() -> ssl.SSLContext:
    """复用 HTTPX 默认的证书校验配置，避免每次创建模型客户端重复加载根证书。"""
    return httpx.create_ssl_context(trust_env=False)


@dataclass(frozen=True)
class HttpTimeoutSettings:
    timeout_seconds: float = 300.0
    connect_timeout: float = 30.0
    read_timeout: float = 120.0
    write_timeout: float = 60.0
    pool_timeout: float = 30.0


DEFAULT_HTTP_TIMEOUT_SETTINGS = HttpTimeoutSettings()
DEFAULT_EMBEDDING_HTTP_TIMEOUT_SETTINGS = HttpTimeoutSettings(timeout_seconds=120.0)


def build_httpx_timeout(settings: HttpTimeoutSettings) -> httpx.Timeout:
    """Convert semantic timeout settings to httpx's layered timeout object."""
    return httpx.Timeout(
        timeout=settings.timeout_seconds,
        connect=settings.connect_timeout,
        read=settings.read_timeout,
        write=settings.write_timeout,
        pool=settings.pool_timeout,
    )
