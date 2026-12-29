"""Fold committed scenes into one branch. No model, storage or mutation of old saves."""

from __future__ import annotations

import re
from copy import deepcopy

from .inventory import Inventory
from .phone import Phone
from .player import Player
from .portraits import saved_portraits
from .runtime import Record, attitude

WAIT = "我不再干预，等眼前的事有个结果。"
ACTIVE = "active"


def _task(key: str, title: str, **info) -> Record:
    return (
        dict(
            id=key,
            title=title,
            state=ACTIVE,
            owner="",
            condition="",
            stakes="",
            kind="story",
            due=0,
            evidence="",
            updated=0,
        )
        | info
    )


def _speech(text: str, name: str) -> str:
    """Only attribute direct speech with an explicit speaker (older scenes)."""
    for line in reversed(text.splitlines()):
        if line.startswith(name):
            if quote := re.search(r"^[^“「。！？]{1,52}[：:][“「]([^”」]{3,100})[”」]", line):
                return quote[1]
        # A quote interrupted by an explicit attribution, then continued.
        if quote := re.match(
            r"^[“「][^”」]+[”」]" + re.escape(name) + r"[^“「]{1,32}[“「]([^”」]{3,100})[”」]", line
        ):
            return quote[1]
    return ""


class Journey:
    """Private cards and public records are separate even for newly met people."""

    def __init__(self, source: Record, path: list[Record]):
        prior = source.get("prior") or {}
        self.act = source.get("act", 1)
        self.cast = {c["name"]: dict(c) for c in prior.get("cast", [])}
        carried = prior.get("journey", {})
        self.people = deepcopy(carried.get("people", {}))
        self.portraits = saved_portraits(carried.get("portraits"))
        self.player_selected = bool(source.get("player", {}).get("portrait"))
        if self.player_selected:
            self.portraits.pop("我", None)
            self.portraits.update(saved_portraits({"我": source["player"]["portrait"]}))
        self.earned = deepcopy(carried.get("earned", {}))
        self.tasks = {"main": _task("main", source.get("goal", ""))}
        self.here: list[str] = []
        self.signals: set[tuple[str, str]] = set()
        self.exchanges: set[tuple[str, str]] = set()
        self.spoken: set[str] = set()
        self.found: set[str] = set()
        self.paid = 0
        self.allies = 0
        self.arrivals = 0
        self.completed = 0
        self.news: list[str] = []
        self.turn = 0
        self.ended = False
        self.minds: Record = {}
        self.player = Player(carried)
        self.inventory = Inventory(carried)
        self.phone = Phone(carried)
        self.messages = self.phone.messages
        for index, node in enumerate(path):
            cursor = path[index + 1].get("inbox_cursor", 0) if index + 1 < len(path) else None
            self._step(node, node.get("inbox", [])[:cursor])

    def _step(self, node: Record, inbox: list[Record]) -> None:
        self.turn = node["turn"]
        self.ended = bool(node.get("ending"))
        self.news = []
        self.here = list(dict.fromkeys(p["name"] for p in node.get("people", [])))
        backstage = node.get("backstage", {})
        self.minds = backstage.get("minds", {})
        self.paid = max(self.paid, sum(t.get("result") == "paid" for t in backstage.get("closed", [])))
        discoveries = [c["title"] for c in node.get("clues", []) if c["title"] not in self.found]
        self.found.update(discoveries)
        effects = node.get("effects", {})
        dialogue = {line["name"]: line["text"] for line in node.get("lines", [])}
        # Timed challenges and the final turn use the director even for dialogue.
        for name in effects.get("addressed", []):
            if name in self.here and name in node["text"]:
                dialogue[name] = node["text"]
        self.spoken.update(dialogue)
        acted = bool(node.get("action")) and not (
            node.get("operation") == "finish" and node["action"] == WAIT
        )
        self._encounters(node, effects, acted)
        # A character keeps the model's first confirmed face on this branch.
        for name, key in saved_portraits(effects.get("portraits")).items():
            if (name == "我" and not self.player_selected) or name in self.people:
                self.portraits.setdefault(name, key)
        self.news.extend(self.player.apply(effects.get("attributes", []), self.act, self.turn))
        self.news.extend(self.inventory.apply(effects.get("items", []), self.act, node, self.people))
        self._incoming(node, effects)
        self._objectives(node, effects.get("tasks", []), acted, discoveries, dialogue)
        self._phone_events(node, inbox)
        for key, title, _, count, target in self._badges():
            if count >= target and key not in self.earned:
                self.earned[key] = {"turn": self.turn, "act": self.act}
                self.news.append("解锁 · " + title)

    def _incoming(self, node: Record, effects: Record) -> None:
        for lead in self.phone.resolve(effects.get("phone_payoffs", {}), node["text"]):
            if lead.get("item"):
                direction = "赠来的" if lead["received"] else "收下的"
                self.news.append(f"已跟进 · {lead['name']}{direction}{lead['item']}")
            else:
                self.news.append(f"已跟进 · {lead['name']}的{lead['kind']}")
        if incoming := effects.get("incoming"):
            sender = incoming["name"]
            if sender in self.people:
                person = self.people[sender]
                received = ""
                if (gift := incoming.get("gift")) and self.inventory.receive(gift, sender, self.act, node):
                    received = gift["name"]
                    self.news.append(f"{sender}赠送 · {received}")
                change = self.phone.receive(
                    incoming, self.act, self.turn, gift=received, trust=person["trust"]
                )
                if change:
                    self._bond(person, change, incoming["text"], phone=True)

    def _phone_events(self, node: Record, inbox: list[Record]) -> None:
        rated: set[str] = set()
        for pair in inbox:
            name = pair["name"]
            person = self.people[name]
            if (gift := pair.get("gift")) and gift["status"] == "accepted":
                self.inventory.give(gift["name"], name, pair["effect"]["quote"], self.act, node)
                self.news.append(f"赠予{name} · {gift['name']}")
            change = self.phone.exchange(pair, self.act, self.turn, person["trust"], rated)
            if change:
                self._bond(person, change, pair["effect"]["quote"], phone=True)
            self.spoken.add(name)
            if self.ended:
                continue
            for q in self.tasks.values():
                if q["owner"] != name or q["state"] != ACTIVE:
                    continue
                if q["kind"] == "talk":
                    self._resolve(q, "done", f"已与{name}私聊")
                if q["kind"] == "trust" and person["trust"] >= 60:
                    self._resolve(q, "done", f"{name}已经信任你")

    def _bond(self, person: Record, change: int, reason: str, *, phone: bool = False) -> None:
        old = person["trust"]
        person["trust"] += change
        person["history"].append(
            {
                "act": self.act,
                "turn": self.turn,
                "change": change,
                "reason": reason,
                "phone": phone,
            }
        )
        self.news.append(f"{person['name']} 信任 {change:+}")
        if old < 60 <= person["trust"]:
            self.allies += 1

    def align_board(self, board: Record) -> Record:
        """A phone exchange changes trust without settling challenge meters or advancing time."""
        if not board or not board.get("meters"):
            return board
        contacts = []
        for contact in board["contacts"]:
            score = self.people[contact["name"]]["trust"]
            if score != contact["trust"]:
                contact = {
                    **contact,
                    "trust": score,
                    "attitude": attitude(score),
                    "change": contact["change"] + score - contact["trust"],
                }
            contacts.append(contact)
        return {**board, "contacts": contacts}

    def _encounters(self, node: Record, effects: Record, acted: bool) -> None:
        for card in node.get("spec", {}).get("cast", []):
            self.cast.setdefault(card["name"], dict(card))
        contacts = {c["name"]: c for c in (node.get("board") or {}).get("contacts", [])}
        status = {p["name"]: p["status"] for p in node.get("people", [])}
        lines = {l["name"]: l["text"] for l in node.get("lines", [])}
        for name in dict.fromkeys([*contacts, *self.here, *lines]):
            contact = contacts.get(name, {})
            detail = effects.get("actors", {}).get(name, {})
            if name not in self.cast:
                mind = self.minds.get(name)
                plan = mind.get("plan") if isinstance(mind, dict) else ""
                self.cast[name] = {
                    "name": name,
                    "relation": detail.get("identity") or "途中相识",
                    "drive": detail.get("drive") or plan or "",
                    **{
                        key: detail[key]
                        for key in ("boundary", "voice", "temperament", "subtext", "example", "ties")
                        if detail.get(key)
                    },
                }
            if name not in self.people:
                self.people[name] = {
                    "name": name,
                    "relation": contact.get("relation") or self.cast[name]["relation"],
                    "status": "",
                    "intent": "",
                    "trust": contact.get("trust", 50),
                    "first": None,
                    "last": None,
                    "location": "",
                    "history": [],
                }
            person = self.people[name]
            if name in status:
                if person["first"] is None:
                    person["first"] = {"act": self.act, "turn": self.turn}
                    if self.turn:
                        self.arrivals += 1
                        self.news.append("结识 · " + name)
                person.update(
                    last={"act": self.act, "turn": self.turn},
                    status=status[name],
                    location=node.get("location", ""),
                )
            signal = detail.get("intent", "")
            if signal and signal not in node["text"]:
                signal = ""
            if signal:
                person["intent"] = signal
            elif (
                "effects" not in node
                and name in status
                and not lines
                and (quote := _speech(node["text"], name))
            ):
                person["intent"] = quote
            old = person["trust"]
            score = contact.get("trust", old)
            proof = signal or lines.get(name, "")
            # The challenge board owns its scores. For open stories, require a
            # visible receipt and never award the same conversation twice.
            exchange = (name, node.get("action", ""))
            repeated = name in lines and exchange in self.exchanges
            if name in lines:
                self.exchanges.add(exchange)
                if proof and not repeated:
                    person["intent"] = proof[:140]
            if (
                "trust" not in contact
                and acted
                and proof
                and not repeated
                and (name, proof) not in self.signals
            ):
                delta = effects.get("trust", {}).get(name, 0)
                score = min(100, max(0, old + min(15, max(-15, delta))))
            if proof:
                self.signals.add((name, proof))
            if score != old:
                self._bond(person, score - old, proof[:140] or node.get("action", "")[:100])

    def _resolve(self, task: Record, state: str, proof: str) -> None:
        if task["state"] != ACTIVE or not proof or proof == task["evidence"]:
            return
        task.update(state=state, updated=self.turn, evidence=proof)
        if state == "done" and task["id"] != "main":
            self.completed += 1
        label = {"done": "达成", "failed": "未达成", ACTIVE: "进展"}[state]
        self.news.append(label + " · " + task["title"])

    def _objectives(
        self, node: Record, events: list[Record], acted: bool, discoveries: list[str], dialogue: Record
    ) -> None:
        board = node.get("board") or {}
        main = self.tasks["main"]
        if result := board.get("result"):
            self._resolve(main, "done" if result == "win" else "failed", node.get("reason") or node["ending"])
        touched = set()
        for event in events:
            key = event["id"]
            task = self.tasks.get(key)
            if not task or key in touched or task["state"] != ACTIVE:
                continue
            if key == "main" and not self.turn:
                main.update(condition=event.get("condition", ""), stakes=event.get("stakes", ""))
                continue
            if key == "main" and board.get("meters"):
                continue
            receipt = event.get("quote", "")
            outcome = event["op"]
            if (
                acted
                and outcome != "offer"
                and task["kind"] == "story"
                and len(receipt) >= 4
                and receipt in node["text"]
            ):
                self._resolve(task, outcome, receipt)
                touched.add(key)
        for task in self.tasks.values():
            if task["state"] != ACTIVE:
                continue
            if task["kind"] == "talk" and task["owner"] in dialogue:
                self._resolve(task, "done", dialogue[task["owner"]][:120])
            if task["kind"] == "clue" and acted and discoveries:
                self._resolve(task, "done", discoveries[0])
            if task["kind"] == "trust" and self.people[task["owner"]]["trust"] >= 60:
                self._resolve(task, "done", task["owner"] + "已经信任你")
            if task["due"] and self.turn >= task["due"]:
                self._resolve(task, "failed", "期限已过")
        if self.ended:
            return
        for event in events:
            if event["op"] != "offer" or event["id"] == "main":
                continue
            owner = event.get("owner", "")
            title = event.get("title")
            kind = event.get("kind", "story")
            if (
                not title
                or (owner and owner not in self.here)
                or (kind in ("talk", "trust") and not owner)
                or (kind == "trust" and self.people[owner]["trust"] >= 60)
                or (kind == "story" and not event.get("condition"))
                or any(q["title"] == title for q in self.tasks.values())
                or not event.get("quote")
                or event["quote"] not in node["text"]
            ):
                continue
            condition = {
                "talk": f"与{owner}直接交谈一次",
                "clue": "获得一条新线索",
                "trust": f"让{owner}的信任达到 60",
            }.get(kind, event.get("condition", ""))
            self._offer(title, owner, condition, event.get("stakes", ""), event.get("within", 0), kind)
        # A minimal scene can still offer a playable conversation.
        if (
            "effects" in node
            and not board.get("meters")
            and len(self.tasks) == 1
            and self.here
            and not dialogue
        ):
            name = self.here[-1]
            self._offer("听听" + name + "的打算", name, f"与{name}直接交谈一次", "", 0, "talk")

    def _offer(
        self, title: str, owner: str, condition: str, stakes: str, within: int, kind: str = "story"
    ) -> None:
        if sum(q["state"] == ACTIVE for q in self.tasks.values() if q["id"] != "main") >= 3:
            return
        key = f"q{len(self.tasks)}"
        self.tasks[key] = _task(
            key,
            title,
            condition=condition,
            owner=owner,
            stakes=stakes,
            kind=kind,
            due=self.turn + within if within else 0,
            updated=self.turn,
        )
        if self.turn:
            self.news.append("新任务 · " + title)

    def _badges(self):
        return (
            ("meet", "萍水相逢", "开场后结识一位新人物", self.arrivals, 1),
            ("clue", "见微知著", "收录第一条线索", len(self.found), 1),
            ("voices", "兼听则明", "直接与两位不同人物交谈", len(self.spoken), 2),
            ("trust", "以心换心", "让一位人物从观望或更低变为信任", self.allies, 1),
            ("task", "言出必行", "完成一项支线任务", self.completed, 1),
            ("echo", "草蛇灰线", "见证一处伏笔兑现", self.paid, 1),
            ("goal", "如愿以偿", "真正达成本幕目标", int(self.tasks["main"]["state"] == "done"), 1),
            ("end", "落幕", "走完一幕故事", int(self.ended), 1),
        )

    def public(self) -> Record:
        people = []
        for p in self.people.values():
            change = sum(h["change"] for h in p["history"] if h["act"] == self.act and h["turn"] == self.turn)
            people.append(
                {
                    **p,
                    "present": p["name"] in self.here,
                    "attitude": attitude(p["trust"]),
                    "change": change,
                }
            )
        return {
            "people": sorted(people, key=lambda p: not p["present"]),
            "tasks": list(self.tasks.values()),
            "news": self.news,
            "portraits": self.portraits,
            "attributes": self.player.public(),
            "inventory": self.inventory.public(),
            "messages": self.messages,
            "leads": list(self.phone.pending.values()),
            "badges": [
                {
                    "id": key,
                    "title": title,
                    "condition": rule,
                    "target": target,
                    "earned": self.earned.get(key),
                    "progress": target if key in self.earned else min(count, target),
                }
                for key, title, rule, count, target in self._badges()
            ],
        }

    def carry(self) -> Record:
        """Only compact durable state crosses acts. Each act gets its own objectives."""
        return {
            "people": self.people,
            "earned": self.earned,
            "portraits": self.portraits,
            "attributes": self.player.public(),
            "inventory": self.inventory.public(),
            "messages": self.messages,
            "leads": list(self.phone.pending.values()),
        }

    def card(self, name: str) -> Record:
        score = self.people[name]["trust"]
        return {**self.cast[name], "trust": score, "态度": attitude(score)}

    def cards(self, action: str) -> list[Record]:
        # Include the current scene and explicitly requested returnees first.
        names = dict.fromkeys([*self.here, *(n for n in self.cast if n in action), *self.cast])
        return [self.card(n) for n in list(names)[:10] if n in self.people]

    def direction(self) -> Record:
        active = [
            {
                "id": q["id"],
                "判定": q["kind"],
                "目标": q["title"],
                "条件": q["condition"],
                "当事人": q["owner"],
                "后果": q["stakes"],
                "进展": q["evidence"],
                "剩余行动": q["due"] - self.turn if q["due"] else "不限",
            }
            for q in self.tasks.values()
            if q["state"] == ACTIVE
        ]
        settled = [
            {"目标": q["title"], "结果": q["state"], "依据": q["evidence"], "利害": q["stakes"]}
            for q in self.tasks.values()
            if q["state"] != ACTIVE
        ]
        result = {"未决任务": active, "最近已结算任务": settled[-3:], "上回变化": self.news}
        due = next((q["当事人"] for q in active if q["剩余行动"] == 1 and q["当事人"] in self.here), "")
        if self.here:
            name = due or self.here[self.turn % len(self.here)]
            mind = self.minds.get(name)
            plan = mind.get("plan") if isinstance(mind, dict) else ""
            result["本回主动者"] = {
                "姓名": name,
                "要做的事": plan or self.cast[name].get("drive", ""),
                "态度": attitude(self.people[name]["trust"]),
            }
        return result
