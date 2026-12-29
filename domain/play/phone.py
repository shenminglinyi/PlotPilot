"""Branch-local phone events. Private conversation and playable consequences stay separate."""

from __future__ import annotations

import re

from .runtime import Record, attitude

KINDS = ("约定", "求助", "线索", "拒绝", "警告")
BONDS = {"靠近": 10, "疏远": -10}


def _key(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.casefold())


def _lead_key(lead: Record) -> str | tuple[str, str]:
    # A later chat can replace an intention, but cannot undo an actual transfer.
    return ("gift", lead["id"]) if lead["kind"] == "赠礼" else lead["name"]


class Phone:
    def __init__(self, carried: Record):
        self.messages = list(carried.get("messages", []))
        self.pending = {_lead_key(lead): dict(lead) for lead in carried.get("leads", [])}
        self.seen = {
            (m["name"], _key(m[key])) for m in self.messages for key in ("text", "reply") if m.get(key)
        }
        self.last_incoming = {m["name"]: m for m in self.messages if m.get("incoming")}
        self.last_contact = {m["name"]: m for m in self.messages}

    def _append(self, message: Record, effect: Record) -> None:
        name = message["name"]
        kind, impact = effect.get("kind"), effect.get("impact", "")
        gift = message.get("gift", {})
        if gift.get("status") in ("received", "accepted"):
            direction = "送给玩家" if message.get("incoming") else "收下玩家送的"
            kind = "赠礼"
            impact = f"{name}{direction}「{gift['name']}」。{impact}"
        if kind in (*KINDS, "赠礼") and impact:
            lead = {"id": f"P{len(self.messages) + 1}", "name": name, "kind": kind, "impact": impact}
            if kind == "赠礼":
                lead.update(item=gift["name"], received=bool(message.get("incoming")))
            key = _lead_key(lead)
            self.pending.pop(key, None)
            self.pending[key] = lead
            message["lead"] = lead
        self.messages.append(message)
        self.last_contact[name] = message
        self.seen.add((name, _key(message["reply"])))

    def receive(self, incoming: Record, act: int, turn: int, *, gift: str = "", trust: int = 50) -> int:
        name = incoming["name"]
        message = {
            "name": name,
            "act": act,
            "turn": turn,
            "incoming": True,
            "id": incoming["id"],
            "text": "",
            "reply": incoming["text"],
        }
        change = min(5, 100 - trust) if gift else 0
        if gift:
            message["gift"] = {"name": gift, "status": "received"}
        if change:
            message.update(change=change, reason=incoming["text"])
        self.last_incoming[name] = message
        self._append(message, incoming)
        return change

    def exchange(self, pair: Record, act: int, turn: int, trust: int, rated: set[str]) -> int:
        name = pair["name"]
        question, answer = _key(pair["text"]), _key(pair["reply"])
        effect = pair.get("effect", {})
        gift = pair.get("gift")
        if not gift and (
            not question or not answer or (name, question) in self.seen or (name, answer) in self.seen
        ):
            effect = {}
        self.seen.add((name, question))
        # Physical gifts settle separately from the single ordinary chat change.
        if gift and gift["status"] == "accepted":
            delta = 10 if effect.get("bond") == "靠近" else 5
        elif gift:
            delta = -10 if effect.get("bond") == "疏远" else 0
        else:
            delta = BONDS.get(effect.get("bond"), 0) if name not in rated else 0
        change = max(0, min(100, trust + delta)) - trust
        message = {"act": act, "turn": turn, **{k: pair[k] for k in ("name", "text", "reply")}}
        if gift:
            message["gift"] = gift
        if change:
            if not gift:
                rated.add(name)
            message.update(change=change, reason=effect["quote"])
        self._append(message, effect)
        return change

    def resolve(self, receipts: Record, text: str) -> list[Record]:
        settled = []
        for name, lead in list(self.pending.items()):
            quote = receipts.get(lead["id"], "")
            if len(quote) >= 4 and quote in text and lead.get("item", "") in text:
                del self.pending[name]
                settled.append(lead)
        return settled

    def context(self, action: str) -> list[Record]:
        leads = list(self.pending.values())
        leads.sort(
            key=lambda lead: (
                bool(lead.get("item") and lead["item"] in action),
                lead["name"] in action or lead["impact"] in action,
            )
        )
        return leads[-5:]

    def candidates(
        self, people: Record, cast: Record, minds: Record, tasks: Record, act: int, turn: int
    ) -> list[Record]:
        """Rank personal stakes before ambient check-ins. Never schedule a polling job."""
        if self._quiet_period(act, turn):
            return []
        owners = {}
        for task in tasks.values():
            owner = task["owner"]
            if owner and task["state"] == "active":
                previous = owners.get(owner)
                if not previous or (task["due"] and (not previous["due"] or task["due"] < previous["due"])):
                    owners[owner] = task
        decisions = {lead["name"]: lead["impact"] for lead in self.pending.values()}
        ranked = []
        for name, person in people.items():
            last = self.last_incoming.get(name)
            if last and last["act"] == act and turn - last["turn"] < 3:
                continue
            recent = self.last_contact.get(name)
            if recent and recent["act"] == act and turn - recent["turn"] < 2:
                continue
            mind = minds.get(name)
            plan = mind.get("plan") if isinstance(mind, dict) else ""
            motive = plan or cast[name].get("drive")
            task = owners.get(name, {})
            if not motive and not task and name not in decisions:
                continue
            urgent = task.get("due") and task["due"] <= turn + 1
            score = (8 if urgent else 0) + (4 if name in decisions else 0) + (3 if task else 0)
            score += int(person["trust"] >= 60) + int(last is None)
            ranked.append(
                (
                    score,
                    {
                        "name": name,
                        "动机": motive,
                        "态度": attitude(person["trust"]),
                        "牵挂": task.get("title", ""),
                        "临近期限": bool(urgent),
                        "上次联系的决定": decisions.get(name, ""),
                    },
                )
            )
        ranked.sort(key=lambda row: -row[0])
        return [row for _, row in ranked[:4]]

    def can_receive(self, name: str, text: str, act: int, turn: int) -> bool:
        if not _key(text) or (name, _key(text)) in self.seen:
            return False
        return not self._quiet_period(act, turn)

    def _quiet_period(self, act: int, turn: int) -> bool:
        return any(m["act"] == act and turn - m["turn"] < 2 for m in self.last_incoming.values())
