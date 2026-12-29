"""Translate the profile preference only for model families with known switches."""
import re
from urllib.parse import urlsplit

from infrastructure.ai.config.settings import Settings


def request_options(settings: Settings, model: str, api: str, limit: int) -> dict:
    extra = settings.extra_body
    mode = settings.thinking_mode
    if mode == "auto" or any(k in extra for k in ("thinking", "reasoning_effort", "enable_thinking")):
        return {}
    enabled = mode != "off"
    name = model.lower()
    host = urlsplit(settings.base_url or "").hostname or ""
    toggle = {"type": "enabled" if enabled else "disabled"}
    if api == "gemini":
        if "thinkingConfig" in (extra.get("generationConfig") or {}):
            return {}
        if name.startswith("gemini-2.5-flash"):
            return {"thinkingConfig": {"thinkingBudget": -1 if enabled else 0, "includeThoughts": enabled}}
        if name.startswith("gemini-3") and "flash" in name:
            return {"thinkingConfig": {"thinkingLevel": "high" if enabled else "minimal", "includeThoughts": enabled}}
        if enabled and name.startswith(("gemini-2.5-pro", "gemini-3")):
            return {"thinkingConfig": {"includeThoughts": True}}
        return {}
    if api == "anthropic":
        if name.startswith("claude-") and ("-4" in name or "3-7" in name):
            if not enabled:
                return {"thinking": toggle}
            if re.search(r"-4[-.][6-9]", name):
                return {"thinking": {"type": "adaptive"}}
            if limit > 1024:
                return {"thinking": {**toggle, "budget_tokens": min(4096, limit - 1)}}
        if name.startswith(("glm-4.5", "glm-4.6", "glm-4.7", "deepseek-v4")):
            return {"thinking": toggle}
        return {}
    responses = api == "openai_responses"
    reasoning = extra.get("reasoning") or {}
    if not isinstance(reasoning, dict) or "effort" in reasoning:
        return {}
    ark = host.endswith(".volces.com") and host.startswith("ark.")
    if ark and (name == "ark-code-latest" or name.startswith("doubao-seed-")):
        if responses:
            return {"reasoning": {**reasoning, "effort": "medium" if enabled else "minimal"}}
        return {"thinking": toggle}
    if responses and name.startswith("deepseek-v4"):
        return {"reasoning": {**reasoning, "effort": "high" if enabled else "none"}}
    if re.match(r"gpt-5\.[1-9]", name) and "-pro" not in name and "codex" not in name:
        effort = "medium" if enabled else "none"
        return {"reasoning": {**reasoning, "effort": effort}} if responses else {"reasoning_effort": effort}
    if not responses:
        if host == "api.deepseek.com" and name == "deepseek-flash":
            return {"thinking": toggle}
        if name.startswith(("deepseek-v4", "deepseek-v3.1", "glm-4.5", "glm-4.6", "glm-4.7")):
            return {"thinking": toggle}
        if name.startswith("qwen3") and "thinking" not in name and "instruct" not in name:
            return {"enable_thinking": enabled}
    return {}
