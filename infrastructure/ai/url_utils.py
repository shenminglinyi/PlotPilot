from __future__ import annotations

from typing import Literal, Optional
from urllib.parse import urlsplit


def _strip_known_suffix(url: str, suffixes: tuple[str, ...]) -> str:
    normalized = (url or '').strip().rstrip('/')
    lower = normalized.lower()
    for suffix in suffixes:
        if lower.endswith(suffix):
            return normalized[: -len(suffix)].rstrip('/')
    return normalized


OpenAIAPI = Literal['', 'openai_chat', 'openai_responses']


def normalize_openai_base_url(url: Optional[str]) -> Optional[str]:
    """模型列表和推理共用同一个版本根路径，保留方舟等网关的非标准路径。"""
    if not url or not url.strip():
        return None
    raw = url.strip()
    if '://' not in raw:
        raw = f'https://{raw}'
    root = _strip_known_suffix(raw, ('/chat/completions', '/responses', '/completions', '/models', '/embeddings'))
    parsed = urlsplit(root)
    if not parsed.path and parsed.hostname in {"api.openai.com", "api.deepseek.com"}:
        root += '/v1'
    return root


def is_local_openai_endpoint(url: Optional[str]) -> bool:
    """Only loopback servers can opt out of a credential."""
    try:
        address = urlsplit(url or "")
        return (
            address.scheme in {"http", "https"}
            and address.hostname in {"127.0.0.1", "localhost", "::1"}
            and address.username is None and address.port != 0
        )
    except ValueError:
        return False


def openai_api_for(
    base_url: Optional[str],
    model: str,
    *,
    api_id: OpenAIAPI = '',
    use_legacy_chat_completions: bool = False,
) -> OpenAIAPI:
    """显式接口优先。自动模式只在已知支持 Responses 的官方通道使用它。"""
    if api_id:
        return api_id
    if use_legacy_chat_completions:
        return 'openai_chat'
    url = urlsplit(base_url or 'https://api.openai.com/v1')
    path = url.path.rstrip('/').lower()
    if path.endswith('/chat/completions'):
        return 'openai_chat'
    if path.endswith('/responses'):
        return 'openai_responses'
    if url.hostname == 'api.openai.com':
        return 'openai_responses'
    if url.hostname == 'api.deepseek.com' and model.strip().lower().startswith(
        ('deepseek-v4-flash', 'deepseek-v4-pro')
    ):
        return 'openai_responses'
    return 'openai_chat'


def normalize_anthropic_base_url(url: Optional[str]) -> Optional[str]:
    if not url or not str(url).strip():
        return None
    return _strip_known_suffix(
        str(url),
        (
            '/v1/messages',
            '/v1/models',
            '/v1',
            '/messages',
        ),
    )


def normalize_gemini_base_url(url: Optional[str]) -> Optional[str]:
    if not url or not str(url).strip():
        return None
    return _strip_known_suffix(
        str(url),
        (
            '/models',
            '/v1beta/models',
            '/v1/models',
        ),
    )


def uses_minimax_bearer(base_url: Optional[str]) -> bool:
    return urlsplit(base_url or "").hostname in {"api.minimaxi.com", "api.minimax.cn"}
