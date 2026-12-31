"""Routing policy for model HTTP clients. Keep TLS trust separate from proxy discovery."""
from ipaddress import ip_address
from typing import Literal
from urllib import request
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, model_validator

from infrastructure.ai.http_timeout import gateway_ssl_context

DEFAULT_ENDPOINTS = {
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com",
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
}


def _loopback(host: str) -> bool:
    if host.rstrip(".") == "localhost":
        return True
    try:
        ip = ip_address(host)
    except ValueError:
        return False
    return ip.is_loopback or bool(getattr(ip, "ipv4_mapped", None) and ip.ipv4_mapped.is_loopback)


class ModelNetwork(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)
    mode: Literal["system", "direct", "custom"] = "system"
    url: str = ""

    @model_validator(mode="after")
    def validate_proxy(self):
        if self.mode != "custom" and not self.url:
            return self
        try:
            parsed = urlsplit(self.url)
            if (parsed.scheme in ("http", "https", "socks5") and parsed.hostname and parsed.port
                    and parsed.username is None and parsed.path in ("", "/")
                    and not parsed.query and not parsed.fragment and not any(c.isspace() for c in self.url)):
                return self
        except ValueError:
            pass
        raise ValueError("代理地址需包含协议、主机和端口，例如 http://127.0.0.1:7890，请勿填写账号密码")

    def proxy_for(self, endpoint: str) -> str | None:
        target = urlsplit(endpoint)
        host = target.hostname or ""
        if self.mode == "direct" or _loopback(host):
            return None
        if self.mode == "custom":
            return self.url
        proxies = request.getproxies()
        proxy = proxies.get(target.scheme) or proxies.get("all")
        if not proxy or request.proxy_bypass(host):
            return None
        if target.port and request.proxy_bypass(f"{host}:{target.port}"):
            return None
        return proxy if "://" in proxy else "http://" + proxy

    def describe(self, endpoint: str) -> str:
        if _loopback(urlsplit(endpoint).hostname or ""):
            return "本机直连"
        if self.mode == "direct":
            return "强制直连"
        if self.mode == "custom":
            return "自定义代理"
        return "系统代理" if self.proxy_for(endpoint) else "跟随系统 · 直连"

    def client_options(self, endpoint: str) -> dict:
        options = {"trust_env": False, "verify": gateway_ssl_context()}
        proxy = self.proxy_for(endpoint)
        if proxy:
            options["proxy"] = proxy
        return options
