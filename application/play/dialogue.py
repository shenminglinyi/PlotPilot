"""Stream character turns, then commit the complete exchange as a single branch node."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from dataclasses import replace

from domain.ai.services.llm_service import GenerationConfig, LLMService
from domain.play.continuity import advance
from domain.play.dialogue import actor_view, exchange, speech
from domain.play.session import Record
from infrastructure.ai.prompt_keys import PLAY_DIALOGUE
from infrastructure.ai.prompt_utils import render_required_prompt


async def reply(
    model: LLMService,
    preview: Callable[[Record], None] | None,
    spec: Record,
    path: list[Record],
    action: str,
    role: str,
    names: list[str],
) -> tuple[Record, int]:
    previous = path[-1]
    lines: list[Record] = []
    tokens = 0
    config = GenerationConfig(max_tokens=400, temperature=0.82)
    async with asyncio.timeout(60):
        for name in names:
            view = actor_view(spec, path, name, action, role)
            view["这一轮发言者"] = names
            line = speech(action)
            if lines:
                line += "\n同场刚刚说过的话：" + lines[0]["name"] + "：" + lines[0]["text"]
            history, line = exchange(path, name, line)
            rendered = render_required_prompt(
                PLAY_DIALOGUE, {"actor": json.dumps(view, ensure_ascii=False), "line": line}
            )
            prompt = replace(rendered, history=history)
            if preview:
                text = ""
                async for part in model.stream_generate(prompt, config):
                    text += part
                    if len(text) > 900 or text.lstrip().startswith(("{", "```")):
                        raise ValueError("unexpected dialogue format")
                    preview(
                        {
                            "text": "\n\n".join([*(l["text"] for l in lines), text]),
                            "lines": [*lines, {"name": name, "text": text}],
                        }
                    )
            else:
                result = await model.generate(prompt, config)
                tokens += result.token_usage.total_tokens
                text = result.content
            text = text.strip()
            if not text or len(text) > 900 or text.startswith(("{", "```")):
                raise ValueError("invalid character turn")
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
        "trace": trace,
        "backstage": backstage,
        "dispatch": "",
        "choices": [],
        "prompt": "",
        "ending": "",
        "reason": "",
    }, tokens
