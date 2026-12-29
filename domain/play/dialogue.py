"""Select speakers and build a bounded, actor-specific view of one branch."""

from __future__ import annotations

import re

from .session import Record

MAX_SPEAKERS = 2
HISTORY = 8
_ADDRESS = re.compile(r"^对([^：\n]{1,33})说[:：](.+)$", re.DOTALL)
_SOLO = re.compile(
    r"(?:^|[，。；])我(?:想|要|决定)?(?:独自一人|独自|一个人)(?:去|到|走|前往|离开|回|出发|出门|搬|飞|来)"
)
_CHANGE = re.compile(
    r"^(?:我(?:要|决定|想|把|让|将|拿|走|去|离开|转身|宣布)|随后|次日|隔天|翌日|第二天|【)|[秒分时天周月年]后[，。 ]"
)


def solo_departure(action: str) -> bool:
    return bool(_SOLO.search(action))


def speakers(cast: list[Record], scene: Record, action: str) -> list[str]:
    """Explicit addresses take precedence. Physical moves go to the scene director."""
    names = [c["name"] for c in cast]
    if match := _ADDRESS.match(action):
        targets = list(dict.fromkeys(match[1].split("、")))
        return targets if len(targets) <= MAX_SPEAKERS and all(t in names for t in targets) else []
    if _CHANGE.search(action) or solo_departure(action) or len(action) > 80:
        return []
    here = {p["name"] for p in scene["people"]}
    present = [n for n in names if n in here]
    called = [n for n in present if action.startswith(n) or f"、{n}" in action]
    if called:
        return sorted(called, key=action.index)[:MAX_SPEAKERS]
    if action.endswith(("?", "？", "吗", "呢", "吧")) or "你" in action or action.startswith(("“", "「")):
        recent = scene.get("lines", [])
        if recent:
            return [recent[-1]["name"]]
        return present[:1]
    return []


def speech(action: str) -> str:
    match = _ADDRESS.match(action)
    return match[2] if match else action


def _heard(node: Record, name: str) -> bool:
    if "audience" in node:
        return name in node["audience"]
    return any(p["name"] == name for p in node["people"])


def actor_view(spec: Record, path: list[Record], name: str, action: str, role: str) -> Record:
    """Never send other cards, private plans, unrevealed lore or future payoffs."""
    card = next(c for c in spec["cast"] if c["name"] == name)
    latest = path[-1]
    witnessed = [node for node in path if _heard(node, name)]
    state = latest.get("backstage", {})
    memory = state.get("minds", {}).get(name, {})
    # Only original witnesses get the hidden past. Later witnesses see the
    # actual outcome via the scene they attended, never the planned event.
    facts = [
        row["fact"]
        for row in (*state.get("closed", []), *state.get("threads", []))
        if row.get("fact") and name in row.get("witnesses", [])
    ]
    place = witnessed[-1] if witnessed else {}
    focus = action + place.get("location", "")
    return {
        "你的角色": card,
        "玩家身份": role,
        "你的记忆": memory,
        **({"你亲知的旧事": facts} if facts else {}),
        "当前时地": [latest["time"], place.get("location", "")],
        "相关常识": {k: v for k, v in spec.get("world", {}).items() if k in focus},
        "最近现场": next((n["text"] for n in reversed(witnessed) if not n.get("lines")), ""),
        "较早亲历": [
            n["text"][:100] for n in [node for node in witnessed if node.get("lines")][:-HISTORY][-3:]
        ],
    }


def exchange(path: list[Record], name: str, line: str) -> tuple[tuple[tuple[str, str], ...], str]:
    """Carry replies that followed this speaker into their next turn."""
    pairs = []
    trailing = []
    heard = [n for n in path if n.get("lines") and _heard(n, name)]
    for node in heard[-HISTORY:]:
        question = [*trailing, speech(node["action"])]
        trailing = []
        for item in node["lines"]:
            if item["name"] == name:
                pairs.append(("\n".join(question), item["text"]))
                question = trailing
            else:
                question.append(f"{item['name']}：{item['text']}")
    return tuple(pairs), "\n".join([*trailing, line])
