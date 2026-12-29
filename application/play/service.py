"""Interactive fiction application layer. All book access for play is read-only."""

from __future__ import annotations

import asyncio
from typing import Protocol
from uuid import uuid4
from weakref import WeakValueDictionary

from application.play.dialogue import phone_reply
from application.play.narrator import NarrationFailed, Narrator
from domain.play.player import identity, set_profile, speaker_identity
from domain.play.progression import WAIT, Journey
from domain.play.session import (
    InvalidAction,
    Record,
    ancestry,
    append,
    harbor_hearing,
    harbor_scene,
    options,
    present,
    recorded,
    switch_or_clip,
)


class Store(Protocol):
    def chapter_hints(self, novel_id: str, number: int, excerpt: str) -> list[str]: ...
    def load(self, run_id: str) -> Record | None: ...
    async def save(self, run: Record) -> bool: ...


class Conflict(Exception):
    pass


_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()


class PlayService:
    def __init__(self, store: Store, narrator: Narrator):
        self.store = store
        self.narrator = narrator

    def load(self, uid: str) -> Record:
        run = self.store.load(uid)
        if not run:
            raise LookupError("找不到这份存档")
        return run

    async def _save(self, run: Record) -> Record:
        run["version"] += 1
        if not await self.store.save(run):
            raise Conflict()
        return present(run)

    async def create(self, source: Record, mode: str, limit: int) -> Record:
        if mode != "open" and not source["sample"]:
            raise InvalidAction("自选故事需要使用自由演绎")
        run = {
            "id": uuid4().hex,
            "version": 0,
            "source": source,
            "head": "",
            "nodes": {},
            "clips": [],
            "mode": mode,
            "limit": limit if mode == "open" else 3,
            "tokens": 0,
        }
        if mode == "open":
            hints = None
            if source.get("novel_id") and not source.get("prior"):
                hints = self.store.chapter_hints(source["novel_id"], source["number"], source["text"])
            scene, spent = await self.narrator.direct(source, [], "", False, limit, chapter_hints=hints)
            if testimony := source.get("prior", {}).get("testimony"):
                scene["text"] = testimony + "\n\n" + scene["text"]
                scene["location"] = "港务处问询室"
            scene["generated"] = True
            run["tokens"] += spent
        else:
            scene = harbor_scene([], source["strict"])
        append(run, scene)
        return await self._save(run)

    async def sequel(self, uid: str, version: int, goal: str, limit: int) -> Record:
        run = self.load(uid)
        if run["version"] != version:
            raise Conflict()
        path = ancestry(run)
        last = path[-1]
        if not last["ending"]:
            raise InvalidAction("请先完成这一幕")
        prior = {
            "summary": "\n".join(f"{n['action']}\n{n['text']}\n{n['dispatch']}" for n in path)[-5500:]
            + "\n"
            + last["reason"],
            "backstage": last.get("backstage", {}),
            "board": last.get("board"),
            "vista": last.get("vista", "tide" if run["source"]["sample"] else "ink"),
            "time": last["time"],
            "location": last["location"],
            "people": last["people"],
            "clues": last["clues"],
            "id": uid,
            "ending": last["ending"],
            "node": last["id"],
        }
        if run["mode"] == "open":
            journey = Journey(run["source"], path)
            prior.update(
                cast=list(journey.cast.values()),
                journey=journey.carry(),
                board=journey.align_board(prior.get("board") or {}),
            )
        else:
            public = "air" in last["facts"]
            prior["testimony"] = harbor_hearing(path)
            prior["opening"] = (
                "紧接给定的问询室证词写下一段。不要重述证词。昨夜信件确已送到值班室，不得重演投信。"
                "不能让任何人看见回忆之外的昨晚现场。"
                + (
                    "公频已经播出孩子的位置，她已离开。"
                    if public
                    else "孩子的位置未公开，老周和问询员不知道信源，不能提到孩子。"
                )
                + "接着围绕新目标提出一个需要玩家决定的问题。"
            )
        source = {
            **run["source"],
            "prior": prior,
            "story_id": run["source"].get("story_id") or (run["source"].get("prior") or {}).get("id") or uid,
            "strict": False,
            "goal": goal.strip(),
            "act": run["source"].get("act", 1) + 1,
        }
        if run["mode"] != "open":
            source["chapter"] = "第二章 · 问询室"
        return await self.create(source, "open", limit)

    @staticmethod
    def available(run: Record) -> list[Record]:
        scene = run["nodes"][run["head"]]
        if run["mode"] == "open":
            return scene["choices"]
        path = [s["key"] for s in ancestry(run)[1:]]
        return [o for o in options(path, scene["facts"], run["source"]["strict"]) if not o["locked"]]

    async def propose(self, uid: str, version: int, text: str) -> Record:
        run = self.load(uid)
        if run["version"] != version:
            raise Conflict()
        choices = self.available(run)
        if run["mode"] != "guided" or not choices or not text.strip():
            raise InvalidAction("当前没有可匹配的行动")
        key, tokens = await self.narrator.identify(text, choices)
        choice = next((c for c in choices if c["id"] == key), None)
        return {"choice": choice, "tokens": tokens}

    async def _message(
        self, run: Record, recipient: str, text: str, request_id: str, gift: str
    ) -> Record:
        path = ancestry(run)
        journey = Journey(run["source"], path)
        if run["mode"] != "open" or recipient not in journey.people:
            raise InvalidAction("当前路线没有这个联系人")
        if gift:
            if not journey.inventory.held(gift):
                raise InvalidAction("这件道具已不在背包中。")
            if any(m["name"] == recipient and m.get("gift") for m in path[-1].get("inbox", [])):
                raise InvalidAction("这个场景已向对方送过礼，请推进剧情后再送。")
            text = f"我想把「{gift}」送给你。" + text
        if not request_id or not text or len(text) > 500:
            raise InvalidAction("请输入 1 到 500 字的消息")
        try:
            reply, effect, spent = await phone_reply(
                self.narrator.model,
                self.narrator.preview,
                journey.card(recipient),
                path,
                speaker_identity(run["source"]),
                text,
                journey.messages,
                gift,
            )
        except Exception as exc:
            raise NarrationFailed("未收到完整回复，消息未保存。请重试。") from exc
        pair = {"name": recipient, "text": text, "reply": reply, "request_id": request_id, "effect": effect}
        if gift:
            if "gift" not in effect:
                raise NarrationFailed("对方没有明确确认收礼，物品仍在背包中，请重试。")
            pair["gift"] = {"name": gift, "status": effect.pop("gift")}
        path[-1].setdefault("inbox", []).append(pair)
        run["tokens"] += spent
        return await self._save(run)

    async def update(
        self,
        uid: str,
        version: int,
        operation: str,
        node_id: str = "",
        choice: str = "",
        text: str = "",
        request_id: str = "",
        recipient: str = "",
        gift: str = "",
        player: Record | None = None,
    ) -> Record:
        async with _locks.setdefault(uid, asyncio.Lock()):
            run = self.load(uid)
            if (
                operation == "message"
                and request_id
                and any(
                    pair["request_id"] == request_id
                    for n in run["nodes"].values()
                    for pair in n.get("inbox", [])
                )
            ):
                return present(run)
            if (
                operation in ("act", "finish")
                and request_id
                and (
                    run.get("last_replay") == request_id
                    or any(n.get("request_id") == request_id for n in run["nodes"].values())
                )
            ):
                return present(run)
            if run["version"] != version:
                raise Conflict()
            if operation == "player":
                if run["mode"] != "open" or not player or not player.get("role", "").strip():
                    raise InvalidAction("请在自由演绎中设定主角身份。")
                source = run["source"]
                before = identity(source)
                set_profile(source, player)
                if identity(source) != before:
                    # Old children remain visitable, but a new move needs the edited persona.
                    run["persona_revision"] = run.get("persona_revision", 0) + 1
                return await self._save(run)
            if operation == "message":
                return await self._message(run, recipient, text.strip(), request_id, gift.strip())
            if operation not in ("act", "finish"):
                switch_or_clip(run, operation, node_id)
                return await self._save(run)

            path = ancestry(run)
            if path[-1]["ending"] or not request_id:
                raise InvalidAction("这一局已结束或缺少行动编号")
            selected = next((o for o in self.available(run) if o["id"] == choice), None)
            if operation == "finish":
                if run["mode"] != "open" or choice:
                    raise InvalidAction("此处不能收束故事")
                action = text.strip() or WAIT
            elif selected and not text:
                action = selected["title"]
            elif run["mode"] == "open" and not choice and text.strip():
                action = text.strip()
            else:
                raise InvalidAction("当前无法执行这个行动")
            if cached := recorded(run, operation, action, choice):
                switch_or_clip(run, "resume", cached)
                run["last_replay"] = request_id
                return await self._save(run)
            if len(run["nodes"]) >= 200:
                raise InvalidAction("本幕已存满 200 个场景，仍可回到已走过的路线")
            if run["mode"] == "open":
                scene, spent = await self.narrator.direct(
                    run["source"],
                    path,
                    text.strip() if operation == "finish" else action,
                    operation == "finish" or len(path) == run["limit"],
                    run["limit"],
                )
                scene["generated"] = True
                run["tokens"] += spent
            else:
                scene = harbor_scene([s["key"] for s in path[1:]] + [choice], run["source"]["strict"])
                if run["mode"] == "guided" and not scene["ending"]:
                    try:
                        line, spent = await self.narrator.closeup(choice, scene["text"])
                        run["tokens"] += spent
                        if line:
                            scene["text"] += "\n\n" + line
                            scene["generated"] = True
                        else:
                            scene["fallback"] = True
                    except NarrationFailed:
                        scene["fallback"] = True
            append(run, scene, action, choice, request_id, operation)
            return await self._save(run)
