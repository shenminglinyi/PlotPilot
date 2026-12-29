"""Private foreshadowing snapshots. A branch owns its registry, never the source novel."""

from __future__ import annotations

import re
from collections.abc import Iterable

from domain.novel.entities.foreshadowing_registry import ForeshadowingRegistry
from domain.novel.value_objects.foreshadowing import (
    Foreshadowing,
    ForeshadowingStatus,
    ImportanceLevel,
)
from domain.novel.value_objects.novel_id import NovelId

from .session import Record

CAPACITY = 4


class UnclosedThreads(ValueError):
    """A finale needs fresh prose, not just repaired JSON."""


def _words(text: str) -> str:
    return re.sub(r"[\W_]+", "", text).casefold()


def _open(state: Record) -> list[Record]:
    if "threads" in state:
        return state["threads"]
    # Pre-registry saves had a single private event and no visible anchor.
    if old := state.get("pending"):
        return [dict(id="F0", planted=max(0, old["due"] - 2), anchor="", key="", quote="", **old)]
    return []


def _registry(rows: list[Record]) -> ForeshadowingRegistry:
    # Turn zero is chapter one for the writing engine's one-based value objects.
    registry = ForeshadowingRegistry("play", NovelId("play"))
    for row in rows:
        registry.register(_hint(row))
    return registry


def _hint(row: Record) -> Foreshadowing:
    return Foreshadowing(
        id=row["id"],
        planted_in_chapter=row["planted"] + 1,
        description=row["event"],
        importance=ImportanceLevel.MEDIUM,
        status=ForeshadowingStatus.PLANTED,
        suggested_resolve_chapter=row["due"] + 1,
    )


def guidance(state: Record, action: str, final: bool, remaining: int | None = None) -> Record:
    rows = _open(state)
    memory: Record = {}
    if rows:
        turn = state["step"] + 1
        ready = _registry(rows).get_ready_to_resolve(turn + 1)
        touched = [
            row["id"]
            for row in rows
            if any(word and word in action for word in (row["anchor"], row.get("key")))
        ]
        # Keep chronology stable even when the player calls back a newer detail.
        memory["伏笔（从旧到新）"] = [
            {
                "id": r["id"],
                "anchor": r["anchor"],
                "key": r.get("key", ""),
                "初见": r["quote"],
                **({"已发生": r["fact"], "最初知情人": r["witnesses"]} if r.get("fact") else {}),
                "可能后果": r["event"],
                "还需几步": max(0, r["due"] - turn),
            }
            for r in rows
        ]
        if not final and ready:
            overdue = next((r for r in rows if r["id"] == ready[0].id and r["due"] < turn), None)
            if overdue and (not touched or overdue["id"] in touched):
                memory["已超过预定回合"] = {
                    "id": overdue["id"],
                    "原词": overdue["anchor"],
                    "动作": overdue.get("key", ""),
                    "逾期回合": turn - overdue["due"],
                }
        if final:
            memory["本段兑现"] = [r["id"] for r in rows]
        elif touched:
            memory["本段优先回应玩家触及的伏笔"] = touched
        elif ready:
            memory["本段兑现"] = [ready[0].id]
        elif remaining is not None and remaining <= len(rows):
            memory["本段兑现"] = [rows[0]["id"]]
    if closed := state.get("closed"):
        memory["已经兑现，勿重埋"] = [r["anchor"] or r["event"] for r in closed]
        memory["本线已兑现的正文证据"] = [r["evidence"] for r in closed if r.get("evidence")]
    # Leave at least one beat for each thread before the curtain falls.
    budget = CAPACITY if remaining is None else min(CAPACITY, max(0, remaining - 1))
    memory["本回可新增伏笔上限"] = 0 if final else max(0, min(2, budget - len(rows)))
    return memory


def _evidence(row: Record, receipt: Record, text: str, action: str) -> bool:
    # A receipt must cite new, visible prose, never the private plan or the dispatch.
    words = _words(receipt["quote"])
    if len(words) < 6 or words not in _words(text) or words in _words(row["quote"]):
        return False
    anchor = _words(row["anchor"])
    event = _words(row["event"])
    if not anchor:
        # Only legacy events lack an anchor.
        return _shares_phrase(event, words, 2)
    if anchor not in words and (len(anchor) <= 4 or not _shares_phrase(anchor, words, 3)):
        return False

    # A result can be acted out rather than named. It must be a distinct,
    # visible consequence after the callback, never a private interpretation.
    original = _words(row["quote"])
    result = _words(receipt.get("result", ""))
    if len(result) >= 6 and result not in original and result in words.partition(anchor)[2]:
        # A fresh description of the same prop isn't evidence of a consequence.
        # Require a new link to the premise, or the intervention that changed it.
        if not row.get("fact") and result in _words(text.split(row["anchor"], 1)[-1].partition("。")[2]):
            # Legacy seeds can express their consequence in a separate sentence.
            return True
        sources = [event, _words(row.get("fact", ""))]
        if receipt["kind"] == "changed":
            sources.append(_words(action))
        if any(
            result[i : i + 2] not in original and any(result[i : i + 2] in s for s in sources)
            for i in range(len(result) - 1)
        ):
            return True

    # Shorter quotations must carry evidence from the plan or player move.
    key = _words(row.get("key", ""))
    if key and key in words:
        return True
    # Chinese verb-object phrases can be split by modifiers (翻方 → 翻看药方).
    if len(key) == 2 and re.search(re.escape(key[0]) + r".{1,2}" + re.escape(key[1]), words):
        return True
    # “备用电池提前耗尽” can show the power failure without naming it.
    outcome = words.replace(anchor, " ")
    if any(event[i : i + 4] in outcome and event[i : i + 4] not in original for i in range(len(event) - 3)):
        return True
    return receipt["kind"] == "changed" and any(
        _shares_phrase(part, outcome, 2) for part in _words(action).split(anchor)
    )


def _shares_phrase(source: str, excerpt: str, length: int) -> bool:
    return any(source[i : i + length] in excerpt for i in range(len(source) - length + 1))


def _excerpt(text: str, anchor: str) -> str:
    pos = text.index(anchor)
    return text[max(0, pos - 22) : pos + len(anchor) + 22].strip()


def transition(
    state: Record,
    text: str,
    seeds: Iterable[Record],
    payoffs: Iterable[Record],
    ended: bool,
    action: str = "",
) -> Record:
    turn = state.get("step", -1) + 1
    rows = _open(state)
    registry = _registry(rows)
    closed = list(state.get("closed", []))
    for receipt in payoffs:
        hint = registry.get_by_id(receipt["id"])
        if not hint or hint.status != ForeshadowingStatus.PLANTED:
            continue
        row = next(r for r in rows if r["id"] == hint.id)
        if not _evidence(row, receipt, text, action):
            continue
        registry.mark_resolved(hint.id, turn + 1)
        closed.append({**row, "result": receipt["kind"], "evidence": receipt["quote"], "resolved": turn})

    active = {hint.id for hint in registry.get_unresolved()}
    remaining = [r for r in rows if r["id"] in active]
    if ended and remaining:
        missing = "、".join(
            f"{r['id']}「{r['anchor'] or r['event'][:12]} {r.get('key', '')}」" for r in remaining
        )
        raise UnclosedThreads(f"终幕漏收{missing}。用每组的原词写出有结果的句子，旧档请复现事件中的关键词。")
    known = {_words(r[k]) for r in rows + closed for k in ("anchor", "event")}
    for i, seed in enumerate(seeds):
        if ended or len(remaining) >= CAPACITY or i >= 2:
            break
        anchor, event, key = seed["anchor"], seed["event"], seed["key"]
        if len(_words(key)) < 2 or _words(key) in _words(anchor) or _words(anchor) in _words(key):
            continue
        if len(_words(anchor)) < 2 or anchor not in text or {_words(anchor), _words(event)} & known:
            continue
        row = {
            "id": f"F{turn * 2 + i + 1}",
            "planted": turn,
            "due": turn + seed["after"],
            "anchor": anchor,
            "key": key,
            "quote": _excerpt(text, anchor),
            "event": event,
        }
        if seed.get("fact"):
            row.update(fact=seed["fact"], witnesses=list(dict.fromkeys(seed.get("witnesses", []))))
        if registry.plant_extracted(_hint(row)):
            remaining.append(row)
            known.update((_words(anchor), _words(event)))
    return {"threads": remaining, "closed": closed[-6:]}
