"""Stream character turns, then commit the complete exchange as a single branch node."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from dataclasses import replace

from domain.ai.services.llm_service import GenerationConfig, LLMService
from domain.play.continuity import advance
from domain.play.dialogue import actor_view, exchange, phone_memory, speech, thread
from domain.play.phone import BONDS, KINDS
from domain.play.session import Record
from infrastructure.ai.prompt_keys import PLAY_DIALOGUE
from infrastructure.ai.prompt_utils import render_required_prompt


def phone_effect(verdict: str, reply: str, gift: str = "") -> Record:
    """Ignore incomplete annotations. Only observable responses can affect the run."""
    if not verdict.endswith("⟧"):
        return {}
    try:
        data = json.loads(verdict[:-1])
    except (ValueError, RecursionError):
        return {}
    if not isinstance(data, dict):
        return {}
    quote = data.get("quote")
    if not isinstance(quote, str) or not 4 <= len(quote) <= 120 or quote not in reply:
        return {}
    result = {}
    if gift and data.get("gift") in ("accepted", "declined") and gift in quote:
        result.update(gift=data["gift"], quote=quote)
    bond = data.get("bond")
    if isinstance(bond, str) and bond in BONDS:
        result.update(bond=bond, quote=quote)
    impact = data.get("impact")
    if isinstance(impact, str) and 4 <= len(impact.strip()) <= 100:
        if data.get("kind") in KINDS:
            result.update(kind=data["kind"], impact=impact.strip(), quote=quote)
        elif result.get("gift") == "accepted":
            result["impact"] = impact.strip()
    return result


async def _speak(
    model: LLMService,
    preview: Callable[[Record], None] | None,
    name: str,
    view: Record,
    line: str,
    history: tuple[tuple[str, str], ...],
    lines: list[Record],
    *,
    channel: str = "scene",
) -> tuple[str, str, int]:
    rendered = render_required_prompt(
        PLAY_DIALOGUE, {"actor": json.dumps(view, ensure_ascii=False), "line": line, "channel": channel}
    )
    prompt = replace(rendered, history=history)
    config = GenerationConfig(max_tokens=400, temperature=0.82)
    tokens = 0
    if preview:
        text = ""
        async for part in model.stream_generate(prompt, config):
            text += part
            if len(text) > 900 or text.lstrip().startswith(("{", "```")):
                raise ValueError("unexpected dialogue format")
            # The first delimiter is a single character so a split verdict
            # can never flash in a streaming preview.
            public = text.partition("⟦")[0].rstrip()
            preview(
                {
                    "text": "\n\n".join([*(l["text"] for l in lines), public]),
                    "lines": [*lines, {"name": name, "text": public}],
                }
            )
    else:
        result = await model.generate(prompt, config)
        tokens += result.token_usage.total_tokens
        text = result.content
    text, _, verdict = text.partition("⟦")
    text = text.strip()
    if not text or len(text) > 900 or text.startswith(("{", "```")):
        raise ValueError("invalid character turn")
    return text, verdict.strip(), tokens


async def phone_reply(
    model: LLMService,
    preview: Callable[[Record], None] | None,
    card: Record,
    path: list[Record],
    role: str | Record,
    text: str,
    messages: list[Record],
    gift: str = "",
) -> tuple[str, Record, int]:
    """Private text message, including to absent contacts. No scene settlement."""
    name = card["name"]
    world = next((n["spec"].get("world", {}) for n in path if n.get("spec")), {})
    view = actor_view({"cast": [card], "world": world}, path, name, text, role)
    view.update(phone_memory(messages, name))
    if gift:
        view["待确认的赠礼"] = gift
    view["通讯方式"] = "手机一对一私聊。只写你发给玩家的消息，不推进场景或代替玩家行动。"
    public, _ = exchange(path, name, "")
    view["最近当面交谈"] = public[-3:]
    async with asyncio.timeout(60):
        response, verdict, tokens = await _speak(
            model, preview, name, view, text, thread(messages, name), [], channel="phone"
        )
    return response, phone_effect(verdict, response, gift), tokens


async def reply(
    model: LLMService,
    preview: Callable[[Record], None] | None,
    spec: Record,
    path: list[Record],
    action: str,
    role: str | Record,
    names: list[str],
    messages: list[Record] | None = None,
) -> tuple[Record, int]:
    previous = path[-1]
    lines: list[Record] = []
    trust = {}
    tokens = 0
    async with asyncio.timeout(60):
        for name in names:
            view = actor_view(spec, path, name, action, role)
            view["这一轮发言者"] = names
            line = speech(action)
            if lines:
                line += "\n同场刚刚说过的话：" + lines[0]["name"] + "：" + lines[0]["text"]
            history, line = exchange(path, name, line)
            if messages and (private := thread(messages, name)):
                view["你与玩家之前的手机私聊"] = private
            if messages:
                view.update(phone_memory(messages, name))
            text, verdict, spent = await _speak(model, preview, name, view, line, history, lines)
            tokens += spent
            if verdict in ("靠近⟧", "疏远⟧"):
                trust[name] = BONDS[verdict[:-1]]
            lines.append({"name": name, "text": text})

    text = "\n\n".join(l["text"] for l in lines)
    trace = "；".join(f"{l['name']}：{l['text'][:90]}" for l in lines)
    backstage = advance(
        previous.get("backstage", {}),
        canon="",
        minds={},
        ledger={},
        ended=False,
        text=text,
        seeds=[],
        payoffs=[],
        action=action,
    )
    return {
        **{
            key: previous[key] for key in ("time", "location", "vista", "weather", "people", "clues", "board")
        },
        "text": text,
        "lines": lines,
        "audience": names,
        "effects": {"trust": trust},
        "trace": trace,
        "backstage": backstage,
        "dispatch": "",
        "choices": [],
        "prompt": "",
        "ending": "",
        "reason": "",
    }, tokens
