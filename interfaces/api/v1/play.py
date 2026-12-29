"""Local story sessions, deliberately separate from chapter mutation endpoints."""

from __future__ import annotations

import asyncio
import json
from hashlib import sha256
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from application.ai.llm_control_service import LLMControlService
from application.play.narrator import NarrationFailed, Narrator
from application.play.service import Conflict, PlayService
from domain.ai.services.llm_service import LLMService
from domain.play.dialogue import dossier
from domain.play.player import set_profile
from domain.play.portraits import CATALOG
from domain.play.progression import Journey
from domain.play.session import (
    InvalidAction,
    ancestry,
    harbor_source,
    present,
    storyline,
)
from infrastructure.persistence.database.connection import get_database
from infrastructure.persistence.database.play_repository import PlayRepository
from interfaces.api.dependencies import get_llm_control_service, get_llm_service
from interfaces.api.thinking_stream import GenerationResponse

router = APIRouter(prefix="/play", tags=["入戏"])


TurnLimit = Literal[0, 3, 4, 5, 6, 7, 8]


class PlayerProfile(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    role: str = Field(min_length=1, max_length=36)
    name: str = Field("", max_length=24)
    gender: str = Field("", max_length=16)
    age: str = Field("", max_length=16)
    traits: str = Field("", max_length=160)
    background: str = Field("", max_length=400)
    portrait: str = Field("", max_length=48)

    @field_validator("portrait")
    @classmethod
    def check_portrait(cls, value: str) -> str:
        if value in ("", "initial") or value in CATALOG:
            return value
        prefix, _, key = value.partition("-")
        if prefix == "local" and len(key) == 32 and all(c in "0123456789abcdef" for c in key):
            return value
        raise ValueError("请选择模型匹配、图库头像、文字头像或本地图片")


class Start(BaseModel):
    player: PlayerProfile | None = None
    kind: Literal["sample", "chapter", "custom"] = "sample"
    mode: Literal["offline", "guided", "open"] = "guided"
    novel_id: str = Field("", max_length=160)
    number: int = Field(0, ge=0)
    offset: int = Field(0, ge=0)
    revision: str = Field("", max_length=64)
    title: str = Field("", max_length=80)
    text: str = Field("", max_length=4000)
    role: str = Field("", max_length=36)
    goal: str = Field("", max_length=110)
    limit: TurnLimit = 0
    strict: bool = False


class Proposal(BaseModel):
    version: int = Field(ge=1)
    text: str = Field(min_length=1, max_length=500)


class Command(BaseModel):
    version: int = Field(ge=1)
    operation: Literal["act", "finish", "resume", "clip", "unclip", "message", "player"]
    player: PlayerProfile | None = None
    recipient: str = Field("", max_length=32)
    gift: str = Field("", max_length=36)
    choice: str = Field("", max_length=32)
    text: str = Field("", max_length=500)
    node_id: str = Field("", max_length=40)
    request_id: str = Field("", max_length=80)


def repo() -> PlayRepository:
    return PlayRepository(get_database())


PlayStore = Annotated[PlayRepository, Depends(repo)]


def service(store: PlayStore, model: Annotated[LLMService, Depends(get_llm_service)]) -> PlayService:
    return PlayService(store, Narrator(model))


Gameplay = Annotated[PlayService, Depends(service)]


def chapter_source(store: PlayRepository, novel_id: str, number: int) -> dict:
    row = store.chapter(novel_id, number)
    if not row or not row["content"]:
        raise HTTPException(404, "本章还没有可读的正文")
    row["revision"] = sha256(row["content"].encode()).hexdigest()
    return row


def source_for(start: Start, store: PlayRepository) -> dict:
    source = _opening(start, store)
    if start.player and start.mode == "open":
        set_profile(source, start.player.model_dump())
    return source


def _opening(start: Start, store: PlayRepository) -> dict:
    if start.kind == "sample":
        source = harbor_source(start.strict)
        if start.mode == "open":
            source.update(
                role=start.role.strip() or source["role"], goal=start.goal.strip() or "调查这封信的来历"
            )
        return source
    source = {"goal": start.goal.strip(), "role": start.role.strip(), "sample": False, "strict": False}
    if start.kind == "chapter":
        row = chapter_source(store, start.novel_id, start.number)
        content = row.pop("content")
        if start.revision != row["revision"] or not 0 < start.offset <= len(content):
            raise HTTPException(409, "原文已变化，请重新选择入戏位置")
        source.update(**row, offset=start.offset, text=content[: start.offset][-4000:])
        source["chapter"] = f"第 {start.number} 章"
    else:
        source.update(book=start.title.strip(), chapter="独立剧本", text=start.text.strip())
    if not source["text"].strip():
        raise HTTPException(422, "请先选一段正文或输入故事开场")
    return source


async def handle(operation):
    try:
        return await operation
    except Conflict as exc:
        raise HTTPException(409, "这份存档已有新进度，请重新读取。") from exc
    except LookupError as exc:
        raise HTTPException(404, "找不到这份存档") from exc
    except InvalidAction as exc:
        raise HTTPException(422, str(exc)) from exc
    except NarrationFailed as exc:
        raise HTTPException(503, str(exc)) from exc
    except TimeoutError as exc:
        raise HTTPException(503, "存档还未确认，请重新读取。") from exc


async def respond(play: PlayService, stream: bool, operation):
    if not stream:
        return await handle(operation())

    async def frames():
        queue = asyncio.Queue()
        play.narrator.preview = lambda data: queue.put_nowait(("preview", data))

        async def execute():
            try:
                result = await handle(operation())
                queue.put_nowait(("saved", result))
            except HTTPException as exc:
                queue.put_nowait(("failure", {"status": exc.status_code, "detail": exc.detail}))
            finally:
                queue.put_nowait(None)

        task = asyncio.create_task(execute())
        try:
            while frame := await queue.get():
                event, data = frame
                yield f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
            await task
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    return GenerationResponse(
        frames(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.get("/library")
def library(store: PlayStore, control: Annotated[LLMControlService, Depends(get_llm_control_service)]):
    books = {}
    for row in store.books():
        book = books.setdefault(
            row["id"],
            {
                "id": row["id"],
                "title": row["title"],
                "slug": row["slug"],
                "chapters": [],
            },
        )
        if row["number"] is not None:
            book["chapters"].append({"number": row["number"], "title": row["chapter"] or ""})
    profile = control.resolve_active_profile()
    model = profile.model if profile and profile.api_key.strip() else ""
    return {"books": list(books.values()), "runs": store.recent(), "model": model}


@router.get("/source")
def source(novel_id: str, number: int, store: PlayStore):
    return chapter_source(store, novel_id, number)


@router.post("/runs")
async def start_run(payload: Start, play: Gameplay, stream: bool = False):
    source = source_for(payload, play.store)
    return await respond(play, stream, lambda: play.create(source, payload.mode, payload.limit))


@router.get("/runs/{uid}")
def resume(uid: str, store: PlayStore):
    run = store.load(uid)
    if not run:
        raise HTTPException(404, "找不到这份存档")
    return present(run)


@router.get("/runs/{uid}/character")
def character(uid: str, name: str, version: int, store: PlayStore):
    """Spoiler-rich information is available only through an explicit profile request."""
    run = store.load(uid)
    if not run or run["mode"] != "open":
        raise HTTPException(404, "这份存档没有角色档案")
    if run["version"] != version:
        raise HTTPException(409, "存档已变化，请刷新后查看")
    path = ancestry(run)
    journey = Journey(run["source"], path)
    if name not in journey.people:
        raise HTTPException(404, "当前路线没有这个角色")
    prior = run["source"].get("prior")
    return dossier(journey.card(name), [prior, *path] if prior else path)


@router.get("/runs/{uid}/storyline")
def story_map(uid: str, store: PlayStore):
    acts = store.related(uid)
    if not acts:
        raise HTTPException(404, "找不到这份存档")
    return [storyline(run) for run in acts]


@router.post("/runs/{uid}/proposal")
async def proposal(uid: str, payload: Proposal, play: Gameplay):
    return await handle(play.propose(uid, payload.version, payload.text))


@router.post("/runs/{uid}")
async def update(uid: str, command: Command, play: Gameplay, stream: bool = False):
    return await respond(play, stream, lambda: play.update(uid, **command.model_dump()))


class Sequel(BaseModel):
    version: int = Field(ge=1)
    goal: str = Field("", max_length=110)
    limit: TurnLimit = 0


@router.post("/runs/{uid}/sequel")
async def sequel(uid: str, payload: Sequel, play: Gameplay, stream: bool = False):
    return await respond(play, stream, lambda: play.sequel(uid, payload.version, payload.goal, payload.limit))
