"""Unique story props on one timeline. Only visible scene receipts change possession."""

from __future__ import annotations

from copy import deepcopy

from .runtime import Record

LABELS = {"gain": "获得", "use": "使用", "give": "交给", "consume": "用尽", "lose": "失去"}
KINDS = ("工具", "凭证", "消耗品", "纪念品", "其他")


def item_events(raw: object, text: str) -> list[Record]:
    """Bad optional annotations should never invalidate an otherwise playable scene."""
    if not isinstance(raw, list):
        return []
    events = []
    for row in raw[:8]:
        if not isinstance(row, dict):
            continue
        op, name, quote, person = (row.get(k, "") for k in ("op", "name", "quote", "person"))
        if not all(isinstance(v, str) for v in (op, name, quote, person)):
            continue
        name, quote, person = name.strip(), quote.strip(), person.strip()
        if op not in LABELS or not 1 <= len(name) <= 36 or not 4 <= len(quote) <= 160:
            continue
        if name not in quote or quote not in text or len(quote) <= len(name):
            continue
        event = {"op": op, "name": name, "quote": quote}
        if row.get("kind") in KINDS:
            event["kind"] = row["kind"]
        if person and len(person) <= 32 and person in quote:
            event["person"] = person
        if op != "give" or "person" in event:
            events.append(event)
    return events


class Inventory:
    """A prop is identified by its stable story name. Reacquisition preserves its history."""

    def __init__(self, carried: Record):
        self.items = {item["name"]: deepcopy(item) for item in reversed(carried.get("inventory", []))}

    def held(self, name: str) -> bool:
        return bool(self.items.get(name, {}).get("held"))

    def receive(self, gift: Record, sender: str, act: int, node: Record) -> bool:
        name = gift["name"]
        if existing := self.items.get(name):
            last = existing["history"][-1]
            # A character can only return a prop that was transferred to them.
            if last["op"] != "give" or last["person"] != sender:
                return False
        self._record(gift | {"op": "gain", "person": sender}, act, node, phone=True)
        return True

    def give(self, name: str, person: str, quote: str, act: int, node: Record) -> None:
        self._record({"op": "give", "name": name, "person": person, "quote": quote}, act, node, phone=True)

    def _record(self, event: Record, act: int, node: Record, *, phone: bool = False) -> None:
        name, op = event["name"], event["op"]
        item = self.items.pop(name, None) or {"name": name, "kind": event.get("kind", "其他"), "history": []}
        item["held"] = op in ("gain", "use")
        item["history"].append(
            {
                "op": op,
                "quote": event["quote"],
                "person": event.get("person", ""),
                "location": "手机" if phone else node.get("location", ""),
                "act": act,
                "turn": node["turn"],
            }
        )
        self.items[name] = item

    def apply(self, events: list[Record], act: int, node: Record, people: Record) -> list[str]:
        notices = []
        changed = set()
        for event in events:
            op, name = event["op"], event["name"]
            requires_ownership = op != "gain"
            if name in changed or self.held(name) != requires_ownership:
                continue
            person = event.get("person", "")
            if person not in people:
                person = ""
            if op == "give" and not person:
                continue
            self._record(event | {"person": person}, act, node)
            changed.add(name)
            label = LABELS[op] + (person if op == "give" else "")
            notices.append(f"{label} · {name}")
        return notices

    def public(self) -> list[Record]:
        return list(reversed(self.items.values()))

    def context(self, action: str, solo: bool) -> list[Record]:
        """Keep named items even on long runs. Do not reintroduce old contacts on departure."""
        rows = self.public()
        rows.sort(key=lambda item: (item["name"] not in action, not item["held"]))
        result = []
        for item in rows:
            if solo and not item["held"]:
                continue
            last = item["history"][-1]
            state = "持有" if item["held"] else LABELS[last["op"]]
            if last["op"] == "give":
                state += last["person"]
            result.append({"name": item["name"], "kind": item["kind"], "状态": state})
            if len(result) == 12:
                break
        return result
