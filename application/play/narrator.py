"""LLM boundary. Frozen premise and current-branch continuity only."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from typing import Annotated, Literal

from pydantic import Field, StrictInt, ValidationError
from pydantic_core import from_json

from application.ai.llm_json_extract import strip_json_fences
from application.play.dialogue import reply
from application.play.game_data import (
    Delta,
    Event,
    GameSpec,
    Mind,
    Name,
    StoryData,
    StorySpec,
)
from domain.ai.services.llm_service import GenerationConfig, LLMService
from domain.ai.value_objects.prompt import Prompt
from domain.play.continuity import advance, context, pacing
from domain.play.dialogue import solo_departure, speakers
from domain.play.foreshadowing import CAPACITY, UnclosedThreads
from domain.play.runtime import game_context, initial, opportunities, settle
from domain.play.session import Record
from infrastructure.ai.prompt_keys import PLAY_CLOSEUP, PLAY_INTENT, PLAY_NARRATION
from infrastructure.ai.prompt_utils import (
    PromptTemplateUnavailable,
    render_required_prompt,
)

logger = logging.getLogger(__name__)
_FIRST_CHUNK_SECONDS = 22


def complete(text: object) -> bool:
    return (
        isinstance(text, str)
        and 12 <= len(text.strip()) <= 1100
        and text.rstrip().endswith(("。", "！", "？", "…", "”", "」", "』", "!", "?", "."))
    )


class NarrationFailed(Exception):
    pass


class Person(StoryData):
    name: str = Field(min_length=1, max_length=32)
    status: str = Field(min_length=1, max_length=140)


class Clue(StoryData):
    title: str = Field(min_length=1, max_length=36)
    detail: str = Field(min_length=1, max_length=200)
    who: str = Field(min_length=1, max_length=70)


Entries = dict[
    Annotated[str, Field(min_length=1, max_length=32)], Annotated[str, Field(min_length=1, max_length=180)]
]


class Seed(StoryData):
    fact: str = Field(default="", max_length=120)
    witnesses: list[Name] = Field(default_factory=list, max_length=6)
    anchor: str = Field(min_length=2, max_length=16)
    key: str = Field(min_length=2, max_length=12)
    event: str = Field(min_length=4, max_length=150)
    after: StrictInt = Field(ge=1, le=8)


class Payoff(StoryData):
    id: str = Field(min_length=1, max_length=16)
    quote: str = Field(min_length=1, max_length=200)
    kind: Literal["paid", "changed"] = "paid"
    result: str = Field(default="", max_length=120)


class FinaleEdit(StoryData):
    """Each payoff paragraph doubles as its own evidence. Settlement stays frozen."""

    intro: str = Field(default="", max_length=300)
    payoffs: list[Payoff] = Field(min_length=1, max_length=CAPACITY)
    coda: str = Field(default="", max_length=300)
    ending: str = Field(default="", max_length=40)
    reason: str = Field(default="", max_length=160)

    def apply(self, original: Record) -> Record:
        # One reveal can settle two threads. When a shorter quote is entirely
        # contained in another one, print the complete paragraph just once.
        # The editor writes the prop and its consequence as consecutive lines.
        quotes = [p.quote if p.result in p.quote else p.quote + p.result for p in self.payoffs]
        receipts = [
            {**p.model_dump(), "quote": max((q for q in quotes if line in q), key=len)}
            for p, line in zip(self.payoffs, quotes, strict=True)
        ]
        paragraphs = [self.intro, *(p["quote"] for p in receipts), self.coda]
        return {
            **original,
            "text": "\n\n".join(dict.fromkeys(filter(None, paragraphs))),
            "payoffs": receipts,
            "ending": original.get("ending") or self.ending,
            "reason": original.get("reason") or self.reason,
        }


class Beat(StoryData):
    title: str = Field(default="", max_length=80)
    time: str = Field(default="", max_length=50)
    vista: Literal["ink", "orbit", "city", "tide"] = "ink"
    weather: Literal["still", "rain", "snow", "fireflies"] = "still"
    canon: str = Field(default="", max_length=300)
    minds: dict[Name, Mind] = Field(default_factory=dict, max_length=8)
    ledger: Entries = Field(default_factory=dict, max_length=12)
    trace: str = Field(default="", max_length=240)
    seeds: list[Seed] = Field(default_factory=list, max_length=2)
    payoffs: list[Payoff] = Field(default_factory=list, max_length=CAPACITY)
    role: str = Field(min_length=1, max_length=36)
    goal: str = Field(min_length=1, max_length=110)
    text: str = Field(min_length=12, max_length=1100)
    location: str = Field(min_length=1, max_length=50)
    people: list[Person] = Field(default_factory=list, max_length=6)
    clue: Clue | None = None
    spec: StorySpec | GameSpec | None = None
    events: list[Event] = Field(default_factory=list, max_length=3)
    dispatch: str = Field(default="", max_length=160)
    delta: dict[Name, Delta] = Field(default_factory=dict, max_length=3)
    trust: dict[Name, Delta] = Field(default_factory=dict, max_length=5)
    ending: str = Field(default="", max_length=40)
    reason: str = Field(default="", max_length=160)


# A close-up stays on the prop the player actually used. No clue or later
# event (including the separate callback from the keeper) enters this shot.
_CLOSEUPS = {
    "ask": "指节离开后，掌心的触感",
    "read": "手指捏着的半张纸，纸边的质感",
    "send": "远去的马达留在窗框上的震颤",
    "private": "听筒贴着耳朵的温度",
    "public": "手被松开后，指缝的凉意",
    "inspect": "听筒里翻纸声的余韵",
    "warn": "拇指刚松开的发话键",
    "listen": "耳机罩里渐渐散去的回响",
    "sign": "笔尖压在值班簿上留下的凹痕",
}


class Narrator:
    def __init__(self, model: LLMService):
        self.model = model
        self.preview: Callable[[Record], None] | None = None

    async def _stream(
        self, prompt: Prompt, config: GenerationConfig, *, show: bool, first_attempt: bool
    ) -> str | None:
        # Only show the public prose. Neither a raw JSON fragment nor the
        # backstage notes may cross the transport, even on a truncated response.
        raw = ""
        sent = 0
        # A completely silent first request shares the one retry with schema repair.
        # Once any content arrives only the overall deadline applies.
        try:
            async with asyncio.timeout(_FIRST_CHUNK_SECONDS if first_attempt else None) as first_chunk:
                async for part in self.model.stream_generate(prompt, config):
                    if not raw and part:
                        first_chunk.reschedule(None)
                    raw += part
                    if not show or len(raw) > 3500:
                        continue
                    try:
                        partial = from_json(raw, allow_partial="trailing-strings")
                    except (TypeError, ValueError):
                        continue
                    if not isinstance(partial, dict):
                        continue
                    text = partial.get("text")
                    if not isinstance(text, str) or len(text) <= sent or len(text) > 1100:
                        continue
                    if self.preview:
                        frame = {"text": text}
                        if partial.get("vista") in ("ink", "orbit", "city", "tide"):
                            frame["vista"] = partial["vista"]
                        self.preview(frame)
                    sent = len(text)
        except TimeoutError:
            if first_chunk.expired():
                logger.warning("Play stream silent before first chunk, retrying once")
                return None
            raise
        return raw

    async def _ask(
        self,
        node_key: str,
        material: dict,
        length: int,
        temperature: float,
        validate: Callable[[dict], None] | None = None,
    ) -> tuple[dict, int]:
        # A preview is transient. Only a validated, complete beat may advance play.
        def render(payload: Record, *, edit: bool = False) -> Prompt:
            variables = {"story_context": json.dumps(payload, ensure_ascii=False)}
            if node_key == PLAY_NARRATION:
                variables["mode"] = "finale_edit" if edit else material["演绎模式"]
            try:
                return render_required_prompt(node_key, variables)
            except PromptTemplateUnavailable as exc:
                raise NarrationFailed("入戏提示词不可用，请检查提示词广场。") from exc

        prompt = render(material)
        spent = 0
        deadline = asyncio.get_running_loop().time() + (70 if validate else 18)
        fixed_text = ""
        finale: dict | None = None
        for attempt in range(2):
            config = GenerationConfig(
                max_tokens=length,
                temperature=temperature if not attempt else 0.25,
                response_format={"type": "json_object"},
            )
            try:
                remaining = deadline - asyncio.get_running_loop().time()
                if self.preview and validate:
                    if attempt and not fixed_text:
                        self.preview({"text": ""})
                    raw = await asyncio.wait_for(
                        self._stream(
                            prompt, config, show=not fixed_text and finale is None, first_attempt=attempt == 0
                        ),
                        timeout=remaining,
                    )
                    if raw is None:
                        continue
                else:
                    result = await asyncio.wait_for(self.model.generate(prompt, config), timeout=remaining)
                    spent += result.token_usage.total_tokens
                    raw = result.content
            except Exception as exc:
                raise NarrationFailed("模型暂时没有回应。进度未变，请重试或检查 AI 控制台。") from exc
            value = None
            try:
                value = json.loads(strip_json_fences(raw))
                if not isinstance(value, dict):
                    raise TypeError("invalid response")
                if validate:
                    if finale is not None:
                        value = FinaleEdit.model_validate(value).apply(finale)
                    elif fixed_text:
                        value["text"] = fixed_text
                    validate(value)
                    if self.preview and finale is not None:
                        self.preview({"text": value["text"]})
                return value, spent
            except (ValueError, TypeError) as error:
                if not validate:
                    continue
                if isinstance(error, UnclosedThreads):
                    problem = "unresolved foreshadowing"
                    if attempt:
                        raise NarrationFailed("结尾还有伏笔没交代清楚，已保留原进度。请再试一次。") from error
                elif isinstance(error, ValidationError):
                    problem = ", ".join(
                        f"{'.'.join(map(str, e['loc'][:5]))} {e['type']}"
                        for e in error.errors(include_input=False)[:3]
                        if e["loc"]
                    )
                else:
                    problem = str(error).splitlines()[0][:100]
                logger.warning("Play beat rejected (attempt %d): %s", attempt + 1, problem)
                if not attempt:
                    # A missing payoff can require new prose. Only freeze a valid scene
                    # when repairing its metadata.
                    repair = {**material, "重试": f"上次格式有误（{problem}），请按契约重新输出完整对象。"}
                    if isinstance(error, UnclosedThreads):
                        finale = value
                        repair = {
                            "重试": str(error),
                            **{
                                key: material[key]
                                for key in (
                                    "上次时地",
                                    "近况",
                                    "此前经过",
                                    "物件、承诺与已付代价",
                                    "角色底色与当前态度",
                                    "本线已兑现的正文证据",
                                )
                                if key in material
                            },
                            "终幕校订": {k: finale.get(k) for k in ("text", "ending", "reason", "dispatch")},
                            "玩家本次尝试": material["玩家本次尝试"],
                            "已定结局": material.get("确定结局", ""),
                            "伏笔（从旧到新）": [
                                {
                                    k: row[k]
                                    for k in ("id", "anchor", "key", "可能后果", "已发生", "最初知情人")
                                    if k in row
                                }
                                for row in material["伏笔（从旧到新）"]
                            ],
                        }
                    elif (
                        self.preview
                        and isinstance(value, dict)
                        and complete(value.get("text"))
                        and problem != "repeated scene"
                    ):
                        fixed_text = value["text"]
                        repair["已播出的正文，按此补齐数据，省略 text"] = fixed_text
                    prompt = render(repair, edit=finale is not None)
                continue
        raise NarrationFailed("这一幕内容不完整，已保留原进度。请再试一次。")

    async def identify(self, text: str, choices: list[Record]) -> tuple[str, int]:
        data, tokens = await self._ask(
            PLAY_INTENT,
            {"行动": {c["id"]: c["title"] for c in choices}, "玩家": text},
            700,
            0.05,
        )
        return str(data.get("id", "")), tokens

    async def closeup(self, choice: str, text: str) -> tuple[str, int]:
        """No hidden outcomes or other branches in the authored adventure's prose call."""
        value, tokens = await self._ask(
            PLAY_CLOSEUP,
            {"正文": text, "特写": _CLOSEUPS[choice]},
            680,
            0.72,
        )
        line = value.get("line")
        if not isinstance(line, str) or not 8 <= len(line.strip()) <= 56:
            return "", tokens
        if not line.strip().endswith(("。", "！", "？")) or any(
            x in line
            for x in (
                "孩子",
                "母亲",
                "老周",
                "林遥",
                "灯号",
                "西堤",
                "三短",
                "浮标",
                "“",
                "”",
                "船",
                "电台",
                "女孩",
                "她",
                "小孩",
                "女儿",
                "说",
                "值班室",
                "公频",
                "核准",
                "允许",
                "身份",
                "保密",
            )
        ):
            return "", tokens
        return line.strip(), tokens

    async def direct(
        self,
        source: Record,
        path: list[Record],
        action: str,
        final: bool,
        limit: int,
        *,
        chapter_hints: list[str] | None = None,
    ) -> tuple[Record, int]:
        prior = source.get("prior", {})
        previous = path[-1] if path else prior

        old = previous.get("backstage", {})
        # A definition is stored once, on the first node of the act. Older
        # pre-game saves acquire one on their next move, local to that fork.
        frozen = next((n["spec"] for n in path if n.get("spec")), None)
        selected = next((c for c in previous.get("choices", []) if c["title"] == action), None)
        phase = frozen.get("mode", "challenge") if frozen else "opening"
        solo = phase == "story" and not final and solo_departure(action)
        if phase == "story" and not final and not selected and not solo:
            names = speakers(frozen["cast"], previous, action)
            if names:
                try:
                    return await reply(self.model, self.preview, frozen, path, action, source["role"], names)
                except Exception as exc:
                    raise NarrationFailed("这次对话未完成，已保留原进度。请重试。") from exc
        game = game_context(frozen, previous, action, selected) if frozen else {}
        final = final or bool(game.get("确定结局"))
        board, spec, choices, backstage = {}, {}, [], {}
        remaining = limit - len(path) if limit else None
        memory = context(previous, path, final, action, remaining)

        def validate(data: dict) -> None:
            nonlocal spec, board, choices, backstage
            if frozen:
                data.pop("spec", None)
            if selected:
                data.pop("delta", None)
            if final:
                data.pop("events", None)
            # The player chooses these once. A model that omits, translates
            # or reassigns them on a later round cannot change that choice.
            for key, alias in (("role", "扮演者"), ("goal", "目标")):
                data[key] = source[key] or data.get(key) or data.get(alias)
            data.setdefault("vista", previous.get("vista", "ink"))
            # Some providers close the minds object one level too late.
            minds = data.get("minds")
            if isinstance(minds, dict):
                for key in ("ledger", "trace", "seeds", "payoffs", "events", "ending", "reason"):
                    if key in minds and key not in data:
                        data[key] = minds.pop(key)
            beat = Beat.model_validate(data)
            if not beat.time:
                raise ValueError("missing continuity")
            if path and beat.text == previous["text"]:
                raise ValueError("repeated scene")
            if not complete(beat.text):
                raise ValueError("incomplete text")
            if frozen:
                spec = frozen
                if previous["board"]["meters"] and not final and not selected and not beat.delta:
                    raise ValueError("本次自由行动未结算，请在顶层填写本回 delta，属性名须与局势一致")
                board = settle(
                    previous["board"],
                    selected["delta"] if selected else beat.delta,
                    beat.trust,
                    bonus=bool(selected and selected["bonus"]),
                )
            else:
                if not beat.spec:
                    raise ValueError("missing game definition")
                spec = beat.spec.model_dump()
                board = initial(spec)
            if board["result"]:
                # A free action may end the game without the forecast of a fixed choice.
                material["确定结局"] = spec[board["result"]]
            if not final and not board["result"] and (board["meters"] or beat.events):
                choices = opportunities(spec, board, [event.model_dump() for event in beat.events])

            backstage = advance(
                old,
                canon=beat.canon or beat.text[:220],
                minds={name: patch.changes() for name, patch in beat.minds.items()},
                ledger=beat.ledger,
                text=beat.text,
                action=action,
                seeds=[seed.model_dump() for seed in beat.seeds[: memory["本回可新增伏笔上限"]]],
                payoffs=[receipt.model_dump() for receipt in beat.payoffs],
                ended=final or bool(board["result"]),
            )
            if (
                not frozen
                and not prior
                and not source.get("sample")
                and not source.get("novel_id")
                and spec["mode"] == "story"
            ):
                cast = spec["cast"]
                missing = []
                if len(cast) > 1 and any(not card["ties"] for card in cast):
                    missing.append("每人补 ties，键是另一位 cast 原名，值是具体旧事")
                if any(not card["subtext"] for card in cast):
                    missing.append("每人补 subtext")
                if memory["本回可新增伏笔上限"] and not any(row.get("fact") for row in backstage["threads"]):
                    missing.append("补 seeds，anchor 照抄正文原词，key 另选动作，填 fact 和 witnesses")
                if missing:
                    raise ValueError("；".join(missing))
            if final and (not beat.ending or not beat.reason):
                raise ValueError("incomplete ending")

        if solo:
            game = {"本回场景": "独自转场。新地点只有玩家和当地陌生人，旧人不知道去向，不出现也不联络。"}
            memory = {
                "上次时地": memory["上次时地"],
                "本回可新增伏笔上限": memory["本回可新增伏笔上限"],
            }
        material = {
            "演绎模式": phase,
            "role": source["role"] or "若玩家开场说“我”，只扮演那个“我”，否则选一个在场角色",
            "goal": "按这次行动展开新生活" if solo else source["goal"] or "按情境选定",
        }
        if not solo and prior:
            # An old opening and out-of-date character positions compete with
            # the ending. The new act starts only from its parent's outcome.
            material["前一幕已结束"] = prior["summary"]
            if not path:
                if prior.get("testimony"):
                    material["已经说完的证词（绝不改写）"] = prior["testimony"]
                material["本幕开场要求"] = (
                    prior.get("opening") or "在结局之后另开新场景，展现选择留下的后果。"
                )
        elif not solo:
            if not source.get("sample") and not source.get("novel_id"):
                material["玩家亲述的开场（我就是玩家）"] = source["text"]
            else:
                material["截取的原文"] = source["text"]
                if chapter_hints:
                    material["原作本段已埋的细节，优先接续"] = chapter_hints
        if not frozen:
            material["创建规则"] = (
                "根据玩家的意图定一次人物和玩法，默认 story。玩家给定的职业身份原词写入对应人物的 relation，不能换成场景里的临时身份。玩家写明的感情对象和方向原样写进当事人 subtext，并给出此人在这段关系里愿意承担的具体代价。"
            )
            if not prior and not source.get("sample") and not source.get("novel_id"):
                material["开局必填"] = (
                    "story 每人填 subtext，多人每人至少一条 ties（键为别人的名字）。seeds 至少一条，须含 fact、witnesses、anchor、key、event、after。anchor 从 text 原样截取。"
                )
            if prior.get("cast"):
                material["前幕人物底色"] = prior["cast"]
            if prior.get("board"):
                material["前幕落定的局势"] = prior["board"]
        else:
            material.update(game)
        # Keep the frozen text and role first for providers with prefix caching.
        # Only the bounded branch tail and current move change each turn.
        material.update(
            {
                "节奏": pacing(len(path), limit, final, story=phase == "story"),
                "上个画面": previous.get("vista", ""),
                **memory,
                "玩家本次尝试": action or ("沿本线收束，不添加玩家行动" if final else "进入场景"),
            }
        )
        if final:
            material["结尾格式"] = "全篇写在 text。ending 只填2到10字的结局标题，reason 是一句话的原因。"
        data, tokens = await self._ask(PLAY_NARRATION, material, 3600 if not frozen else 2600, 0.8, validate)
        beat = Beat.model_validate(data)
        clues = list(previous.get("clues", []))
        if beat.clue:
            known = next((i for i, c in enumerate(clues) if c["title"] == beat.clue.title), None)
            if known is None:
                clues.insert(0, beat.clue.model_dump())
            else:
                clues[known] = beat.clue.model_dump()
        ending = beat.ending if final else ""
        reason = beat.reason if final else ""
        if board["result"]:
            ending = spec[board["result"]]
            meter = board["meters"][0 if board["result"] == "win" else 1]
            reason = beat.reason or f"{meter['name']} {meter['value']}，{meter['rule']}。"
        if not path and not prior and not source["book"]:
            source["book"] = beat.title.strip("《》") or beat.location
        source["role"] = source["role"] or beat.role
        source["goal"] = source["goal"] or beat.goal
        return {
            "location": beat.location,
            "time": beat.time,
            "vista": beat.vista,
            "weather": beat.weather,
            "trace": beat.trace or beat.text[:150],
            "backstage": backstage,
            "text": beat.text.strip(),
            "dispatch": beat.dispatch,
            "board": board,
            **({} if frozen else {"spec": spec}),
            "people": [p.model_dump() for p in beat.people],
            "clues": clues,
            "prompt": "",
            "ending": ending,
            "reason": reason,
            "choices": [] if ending else choices,
        }, tokens
