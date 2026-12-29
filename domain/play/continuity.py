"""Branch-local, private story state. Only a committed action advances the clock."""

from __future__ import annotations

from .foreshadowing import guidance, transition
from .session import Record


def _merge(previous: Record, updates: Record, capacity: int) -> Record:
    # Refresh updated entries, including explicit loss, debt, betrayal, etc.
    kept = {k: v for k, v in previous.items() if k not in updates}
    return dict(list((kept | updates).items())[-capacity:])


def _update_minds(previous: Record, changes: Record) -> Record:
    """Merge on this branch only. Old saves stored a single note per name."""
    updated = {}
    for name, patch in changes.items():
        if not patch:
            continue
        old = previous.get(name, {})
        state = dict(old) if isinstance(old, dict) else {"knowledge": old}
        patch = dict(patch)
        if note := patch.pop("memory", None):
            state["memories"] = list(dict.fromkeys([*state.get("memories", []), note]))[-4:]
        updated[name] = state | patch
    return _merge(previous, updated, 12)


def advance(
    old: Record,
    *,
    canon: str,
    minds: Record,
    ledger: Record,
    ended: bool,
    text: str,
    seeds: list[Record],
    payoffs: list[Record],
    action: str = "",
) -> Record:
    step = old.get("step", -1) + 1
    return {
        "step": step,
        "canon": old.get("canon") or canon,
        "minds": _update_minds(old.get("minds", {}), minds),
        "ledger": _merge(old.get("ledger", {}), ledger, 24),
        **transition(old, text, seeds, payoffs, ended, action),
    }


def context(
    previous: Record, path: list[Record], final: bool, action: str = "", remaining: int | None = None
) -> Record:
    """Build a bounded view from this branch only. Keep the opening even on long runs."""
    state = previous.get("backstage", {})
    short = path[:-3]
    older = short[:1] + short[1:][-10:]
    memory = {
        "不可改写的来由及最初知情人": state.get("canon", ""),
        "各人私下的打算与所知": state.get("minds", {}),
        "物件、承诺与已付代价": state.get("ledger", {}),
        "上次时地": [previous.get("time", ""), previous.get("location", "")],
        "近况": previous.get("people", []),
        "已有证据及知情人": previous.get("clues", [])[:12][::-1],
        "旧事": [n.get("trace") or n["text"][:120] for n in older],
        "此前经过": [
            {
                "尝试": n["action"],
                "实际结果": n.get("lines") or n["text"],
                **({"别处": n["dispatch"]} if n.get("dispatch") else {}),
            }
            for n in path[-3:]
        ],
    }
    return {k: v for k, v in memory.items() if v} | guidance(state, action, final, remaining)


def pacing(turn: int, limit: int, final: bool, *, story: bool = False) -> str:
    if final:
        return "终幕。兑现这次行动、尚未清偿的约定和后果，写完这一幕。"
    if not turn:
        return "开场。沿用指定身份和目标，未指定就从故事里选定。不可结局。"
    remaining = f"最多还可行动{limit - turn}次。" if limit else ""
    if story:
        return f"第{turn}回。{remaining}跟随玩家当前的意愿，按动作所需推进时间，留出接话的空间。"
    return f"第{turn}回。{remaining}本回结算并进入下一周期。只有达到胜负线才结局。"
