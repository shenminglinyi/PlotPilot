"""Core gameplay and persistence contracts, no network or user database."""

import asyncio
import json
from copy import deepcopy
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from application.play.narrator import NarrationFailed, Narrator
from application.play.service import Conflict, PlayService
from domain.play.session import (
    InvalidAction,
    harbor_scene,
    harbor_source,
    present,
)
from infrastructure.ai.prompt_manager import PromptManager
from infrastructure.ai.prompt_registry import PromptRegistry
from infrastructure.persistence.database.connection import DatabaseConnection
from infrastructure.persistence.database.play_repository import PlayRepository
from interfaces.api.v1.play import Start, chapter_source, source_for


class ScriptedModel:
    def __init__(self, *replies):
        self.calls = []
        self.replies = iter(replies)

    async def generate(self, prompt, config):
        self.calls.append(prompt.user)
        assert config.response_format == {"type": "json_object"}
        await asyncio.sleep(0)
        return SimpleNamespace(content=next(self.replies), token_usage=SimpleNamespace(total_tokens=7))


def beat(**changes):
    values = {
        "role": "守灯人",
        "goal": "找出包裹的主人",
        "location": "桥上",
        "time": "暮色初合",
        "trace": "水面上出现一只木箱。",
        "canon": "有人在上游放出了木箱。",
        "text": "你看清了水面上漂过来的一只木箱。",
        "spec": {
            "cycle": "潮次",
            "experience": "远航",
            "background": "你是守灯人。",
            "meters": [
                {"name": "进度", "start": 10, "at": 55},
                {"name": "船体", "start": 40, "at": 10},
                {"name": "声望", "start": 30, "at": 45},
            ],
            "cast": [
                {
                    "name": "船主",
                    "drive": "PRIVATE",
                    "trust": 55,
                    "voice": "直率",
                    "relation": "旧友",
                    "temperament": "怕欠人情",
                    "boundary": "不弃船",
                }
            ],
            "lore": {"木箱": "暗格", "地窖": "旧船板"},
            "bonus": {"name": "船工来访", "hook": "船工带来了工具。", "title": "请他修船"},
            "win": "归还",
            "loss": "搁浅",
        },
        "dispatch": "渡口最后一条船已经开走。",
        "delta": {"船体": -5},
        "events": [
            {
                "name": "桥上",
                "hook": "见到木箱",
                "actions": [
                    {"title": "离开", "delta": {"进度": 15, "船体": -5}},
                    {"title": "开箱", "delta": {"进度": 15, "声望": 5}},
                ],
            },
            {
                "name": "港外",
                "hook": "传来一声叫喊",
                "actions": [
                    {"title": "救人", "delta": {"声望": 20}},
                    {"title": "叫人", "delta": {"船体": -15}},
                ],
            },
            {
                "name": "山脚",
                "hook": "发现一条小路",
                "actions": [
                    {"title": "上山", "delta": {"声望": 5}},
                    {"title": "下山", "delta": {"船体": 5}},
                ],
            },
        ],
    }
    return json.dumps({**values, **changes}, ensure_ascii=False)


@pytest.fixture(scope="module")
def prompt_registry(tmp_path_factory):
    db = DatabaseConnection(str(tmp_path_factory.mktemp("prompts") / "test.db"))
    return PromptRegistry(prompt_manager=PromptManager(db))


@pytest.fixture(autouse=True)
def local_prompts(prompt_registry, monkeypatch):
    monkeypatch.setattr("infrastructure.ai.prompt_registry.get_prompt_registry", lambda: prompt_registry)


@pytest.fixture
def store(tmp_path):
    db = DatabaseConnection(str(tmp_path / "play.db"))
    return PlayRepository(db)


async def move(service, run, choice):
    return await service.update(
        run["id"], run["version"], "act", choice=choice, request_id=str(run["version"])
    )


@pytest.mark.parametrize("strict,total", [(False, 26), (True, 24)])
def test_all_lawful_routes_end_in_three_moves(strict, total):
    def visit(path):
        scene = harbor_scene(path, strict)
        if scene["ending"]:
            assert len(path) == 3 and not scene["choices"]
            return [scene["ending"]]
        choices = scene["choices"]
        assert choices
        return [e for c in choices if not c["locked"] for e in visit([*path, c["id"]])]

    endings = visit([])
    assert len(endings) == total
    assert len(set(endings)) == 6


def test_clock_and_trust_rules():
    assert "三短" not in str(harbor_scene(["read", "warn"], False))
    assert harbor_scene(["read", "warn", "close"], False)["ending"] == "一夜长明"
    assert harbor_scene(["read", "inspect", "close"], False)["ending"] == "两道尾浪"
    assert harbor_scene(["read", "ask", "west"], False)["ending"] == "有人在岸上等"
    with pytest.raises(InvalidAction):
        harbor_scene(["read", "ask", "west"], True)
    with pytest.raises(InvalidAction):
        harbor_scene(["read", "ask", "sign"], False)
    assert harbor_scene(["ask", "public", "west"], True)["ending"] == "空椅子"
    assert harbor_scene(["ask", "sign", "west"], True)["ending"] == "签名那一栏"


async def test_delayed_radio_rewind_and_drafts_are_independent(store):
    model = ScriptedModel()
    service = PlayService(store, Narrator(model))
    root = await service.create(harbor_source(False), "offline", 6)
    boat = await move(service, root, "send")
    assert not boat["scene"]["dispatch"]
    radio = await move(service, boat, "read")
    assert radio["scene"]["dispatch"]
    ending = await move(service, radio, "close")
    assert not ending["scene"]["dispatch"]
    clip = await service.update(root["id"], ending["version"], "clip", node_id=radio["scene"]["id"])
    rewind = await service.update(root["id"], clip["version"], "resume", node_id=root["scene"]["id"])
    other = await move(service, rewind, "read")
    assert not other["scene"]["dispatch"] and len(other["clips"]) == 1
    replay = await service.update(root["id"], other["version"], "resume", node_id=radio["scene"]["id"])
    assert replay["scene"] == radio["scene"]
    assert present(service.load(root["id"])) == replay
    assert len(replay["history"]) == 5 and not model.calls
    assert store.recent()[0]["turn"] == 2


async def test_closeup_follows_the_prop_and_does_not_preview_the_callback(store):
    model = ScriptedModel('{"line":"窗框里只剩下隐隐的震颤。"}', '{"line":"纸边毛糙，轻轻刮着你的指腹。"}')
    service = PlayService(store, Narrator(model))
    start = await service.create(harbor_source(False), "guided", 3)
    boat = await move(service, start, "send")
    letter = await move(service, boat, "read")
    assert "马达" in json.loads(model.calls[0])["特写"]
    focus = json.loads(model.calls[1])
    assert "纸边" in focus["特写"] and "老周" not in model.calls[1]
    assert letter["scene"]["dispatch"] and "指腹" in letter["scene"]["text"]


async def test_only_one_writer_can_advance(store):
    model = ScriptedModel('{"line":"雾像软布一样贴在灯罩上。"}')
    service = PlayService(store, Narrator(model))
    start = await service.create(harbor_source(False), "guided", 3)
    stale = store.load(start["id"])
    a, b = await asyncio.gather(move(service, start, "ask"), move(service, start, "ask"))
    assert a == b and len(model.calls) == 1 and a["scene"]["generated"]
    with pytest.raises(Conflict):
        await service.update(start["id"], start["version"], "act", choice="read", request_id="other")
    stale["version"] += 1
    assert not await store.save(stale)
    assert present(store.load(start["id"])) == a


async def test_intent_preview_prose_guard_and_invalid_ids(store):
    model = ScriptedModel('{"line":"公频里突然传出了孩子的名字。"}', '{"id":"sign"}', '{"id":"west"}')
    service = PlayService(store, Narrator(model))
    start = await service.create(harbor_source(False), "guided", 3)
    play = await move(service, start, "ask")
    assert play["scene"]["fallback"] and "公频里突然" not in play["scene"]["text"]
    plan = await service.propose(play["id"], play["version"], "我担保，不要提孩子")
    assert plan["choice"]["id"] == "sign"
    assert (await service.propose(play["id"], play["version"], "点西灯"))["choice"] is None
    assert present(store.load(play["id"])) == play
    assert "签名那一栏" not in str(model.calls)


async def test_chapter_cutoff_and_stale_anchor(store):
    body = "雪" * 4001 + "🔑门开了。"

    def row():
        return {
            "novel_id": "mine",
            "number": 1,
            "book": "雪夜",
            "chapter": "隐名",
            "content": body + "后文是银扣子的秘密。",
        }

    fake = SimpleNamespace(chapter=lambda *_: row())
    chapter = chapter_source(fake, "mine", 1)
    start = Start(
        kind="chapter", mode="open", novel_id="mine", number=1, offset=len(body), revision=chapter["revision"]
    )
    source = source_for(start, fake)
    assert len(source["text"]) == 4000 and source["text"].endswith("🔑门开了。")
    model = ScriptedModel(beat())
    run = await PlayService(store, Narrator(model)).create(source, "open", 3)
    assert "银扣子" not in str(run) + str(model.calls)
    start.revision = "old"
    with pytest.raises(HTTPException) as conflict:
        source_for(start, fake)
    assert conflict.value.status_code == 409


async def test_bad_output_retries_once_no_partial_commit(store):
    model = ScriptedModel(
        '{"text":"未完成', beat(), beat(text="未写完的场景有很多话但是没有句号"), beat(events=[])
    )
    service = PlayService(store, Narrator(model))
    start = await service.create(harbor_source(False), "open", 3)
    assert start["tokens"] == 14
    with pytest.raises(NarrationFailed):
        await move(service, start, "0")
    assert len(model.calls) == 4 and present(store.load(start["id"])) == start


@pytest.mark.parametrize("channel,expected", [("public", "孩子在她的值班室"), ("private", "单线告诉我的")])
async def test_sequel_uses_exact_channel_and_not_other_branch(store, channel, expected):
    model = ScriptedModel(beat())
    service = PlayService(store, Narrator(model))
    run = await service.create(harbor_source(False), "offline", 3)
    first = await move(service, run, "ask")
    for action in ["public" if channel == "private" else "private", "west"]:
        first = await move(service, first, action)
    replay = await service.update(first["id"], first["version"], "resume", node_id=first["path"][1])
    for action in [channel, "west"]:
        replay = await move(service, replay, action)
    original = deepcopy(replay)
    act = await service.sequel(replay["id"], replay["version"], "寻找寄信人", 3)
    assert expected in act["scene"]["text"]
    assert act["source"]["prior"]["node"] == replay["scene"]["id"]
    assert "截取的原文" not in model.calls[0]
    assert first["scene"]["text"] not in model.calls[0]
    assert present(store.load(first["id"])) == original


async def test_open_action_limit_and_finish(store):
    model = ScriptedModel(
        beat(),
        beat(text="守桥的老人听见你的哨声，探出头来。"),
        beat(text="那只木箱刚好漂到了你的脚边。"),
        beat(ending="木箱", reason="选择了开箱", events=[]),
    )
    service = PlayService(store, Narrator(model))
    run = await service.create(harbor_source(False), "open", 3)
    second = await service.update(run["id"], 1, "act", text="吹哨", request_id="whistle")
    assert "吹哨" in model.calls[1]
    third = await move(service, second, "0")
    final = await move(service, third, "1")
    assert final["scene"]["ending"] == "木箱" and not final["scene"]["choices"]
    with pytest.raises(InvalidAction):
        await move(service, final, "0")


def test_http_offline_without_credentials_conflict_and_restore(store):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from interfaces.api.dependencies import get_llm_control_service, get_llm_service
    from interfaces.api.v1.play import repo, router

    app = FastAPI()
    app.include_router(router)
    model = ScriptedModel()
    app.dependency_overrides[repo] = lambda: store
    app.dependency_overrides[get_llm_service] = lambda: model
    app.dependency_overrides[get_llm_control_service] = lambda: SimpleNamespace(
        resolve_active_profile=lambda: None
    )
    with TestClient(app) as client:
        assert client.get("/play/library").json()["model"] == ""
        run = client.post("/play/runs", json={"mode": "offline"}).json()
        url = "/play/runs/" + run["id"]
        cmd = {"operation": "act", "version": 1, "choice": "ask", "request_id": "once"}
        next_scene = client.post(url, json=cmd).json()
        assert next_scene["scene"]["turn"] == 1 and not model.calls
        assert client.post(url, json=cmd).json() == next_scene
        assert client.post(url, json={**cmd, "request_id": "another"}).status_code == 409
        assert client.get(url).json() == next_scene
        assert client.get("/play/library").json()["runs"][0]["turn"] == 1
        assert client.post(url + "/sequel", json={"version": 2}).status_code == 422


async def test_model_cannot_drop_or_replace_an_established_role_and_goal(store):
    reply = json.loads(beat())
    reply["扮演者"] = reply.pop("role")
    reply["目标"] = reply.pop("goal")
    model = ScriptedModel(
        json.dumps(reply), beat(role="不相关的人", goal="无关目标", text="木箱翻了个身，露出一把锈锁。")
    )
    service = PlayService(store, Narrator(model))
    run = await service.create(dict(harbor_source(False), role="", goal=""), "open", 3)
    after = await move(service, run, "0")
    assert after["source"]["role"] == "守灯人"
    assert after["source"]["goal"] == "找出包裹的主人"
    assert len(model.calls) == 2


async def test_watch_controls_for_prior_saves(store):
    service = PlayService(store, Narrator(ScriptedModel()))
    start = await service.create(harbor_source(True), "offline", 3)
    asked = await move(service, start, "ask")
    snapshot = store.load(asked["id"])
    head = snapshot["nodes"][snapshot["head"]]
    head["choices"] = [c for c in head["choices"] if c["id"] != "sign"]
    view = present(snapshot)["scene"]
    assert "sign" in {c["id"] for c in view["choices"]}
    assert "outcome" not in view and "facts" not in view
    assert view["text"] == head["text"] and len(head["choices"]) == 3
    signed = await move(service, asked, "sign")
    end = await move(service, signed, "west")
    assert end["scene"]["outcome"] == "witness"
    assert store.recent()[0]["mode"] == "offline"


async def test_recorded_moves_reuse_exact_snapshot_after_restart_even_when_full(store):
    model = ScriptedModel(beat(), beat(text="你推开门走进雾里，背后传来脚步声。"))
    service = PlayService(store, Narrator(model))
    start = await service.create(harbor_source(False), "open", 0)
    one = await move(service, start, "0")
    root = start["scene"]["id"]
    replay = await service.update(start["id"], 2, "resume", node_id=root)
    assert replay["replays"] == ["0"]
    # A new service without a model can still replay the recorded move.
    offline = ScriptedModel()
    service = PlayService(store, Narrator(offline))
    args = (start["id"], replay["version"], "act")
    same = await service.update(*args, text=" 离开 ", request_id="same")
    assert same["scene"] == one["scene"]
    assert await service.update(*args, text=" 离开 ", request_id="same") == same
    assert len(same["history"]) == 2 and same["tokens"] == one["tokens"]
    await service.update(start["id"], same["version"], "resume", node_id=root)
    data = store.load(start["id"])
    for i in range(198):
        data["nodes"][str(i)] = {**data["nodes"][root], "id": str(i), "parent": root, "action": str(i)}
    data["version"] += 1
    assert await store.save(data)
    full = present(data)
    assert (await move(service, full, "0"))["scene"]["id"] == one["scene"]["id"]
    assert not offline.calls


async def test_foreshadowing_knowledge_and_actions_do_not_leak_across_forks(store):
    model = ScriptedModel(
        beat(
            text="河水浸湿了木箱，船在吃水。",
            canon="缆绳是甲割断的",
            seeds=[{"anchor": "河水", "key": "台阶", "event": "河水涨起来", "after": 2}],
        ),
        beat(
            text="你把秘密告诉了老王，他没吱声。",
            minds={"老王": {"knowledge": "知道船票在哪"}},
            ledger={"船票": "藏在屋里"},
        ),
        beat(text="河水漫上了台阶，老王返回岸边。", payoffs=[{"id": "F1", "quote": "河水漫上了台阶"}]),
        beat(text="你推开了东屋的门，屋里没有人。"),
        beat(
            text="河水越过台阶冲倒篱笆，一把伞顺水漂来。",
            payoffs=[{"id": "F1", "quote": "河水越过台阶冲倒篱笆"}],
        ),
        beat(text="你循着伞找到了船主，交还了木箱。", ending="归还", reason="物归原主", events=[]),
    )
    service = PlayService(store, Narrator(model))
    start = await service.create(harbor_source(False), "open", 0)
    a = await move(service, start, "0")
    b = await move(service, a, "1")
    memory = json.loads(model.calls[2])
    assert memory["本段兑现"] == ["F1"]
    assert memory["伏笔（从旧到新）"][0]["可能后果"] == "河水涨起来"
    assert "船票" in str(memory) and "甲割断" in str(memory)
    rewind = await service.update(start["id"], b["version"], "resume", node_id=start["scene"]["id"])
    alt = await move(service, rewind, "1")
    second = await move(service, alt, "1")
    assert second["scene"]["id"] != b["scene"]["id"]
    nodes = store.load(start["id"])["nodes"]
    assert nodes[b["scene"]["id"]]["backstage"]["closed"][0]["evidence"] == "河水漫上了台阶"
    assert nodes[second["scene"]["id"]]["backstage"]["closed"][0]["evidence"] == "河水越过台阶冲倒篱笆"
    assert "船票" not in str(model.calls[3:]) and "老王" not in str(model.calls[3:])
    end = await move(service, second, "1")
    assert end["scene"]["ending"] == "归还" and not end["scene"]["choices"]
    assert "甲割断" not in str(end)


async def test_conclude_and_continue_from_the_exact_ending(store):
    model = ScriptedModel(
        beat(),
        beat(text="你沿河往前走了一段，天黑了下来。"),
        beat(text="你沿河走回村里，错过了最后一趟船。", ending="末班船", reason="没等在岸边", events=[]),
        beat(text="一大早，你又来到了渡口，船还没有来。"),
    )
    service = PlayService(store, Narrator(model))
    start = await service.create(harbor_source(False), "open", 0)
    first = await move(service, start, "0")
    back = await service.update(start["id"], first["version"], "resume", node_id=start["scene"]["id"])
    end = await service.update(start["id"], back["version"], "finish", text="离开", request_id="end")
    assert len(end["history"]) == 3
    sequel = await service.sequel(start["id"], end["version"], "找船", 0)
    assert "有人在上游放出了木箱" in model.calls[-1]
    assert "backstage" not in str(sequel) and "summary" not in str(sequel)
    await service.update(start["id"], end["version"], "resume", node_id=first["scene"]["id"])
    await service.create(harbor_source(False), "offline", 3)
    from domain.play.session import storyline

    for uid in [start["id"], sequel["id"]]:
        lines = {r["id"]: storyline(r) for r in store.related(uid)}
        assert set(lines) == {start["id"], sequel["id"]}
        assert lines[sequel["id"]]["origin"] == end["scene"]["id"]
        assert "backstage" not in str(lines) and "有人在上游" not in str(lines)


def test_sse_only_public_prose_and_verified_snapshots(store):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from interfaces.api.dependencies import get_llm_service
    from interfaces.api.v1.play import repo, router

    class Streaming:
        broken = False

        async def stream_generate(self, prompt, config):
            assert '"vista"' in prompt.system and json.loads(prompt.user)["玩家本次尝试"]
            text = beat(minds={"甲": {"plan": "PRIVATE"}}, canon="PRIVATE", trace="PRIVATE")
            if self.broken:
                text = text[:-3]
            for i in range(0, len(text), 4):
                yield text[i : i + 4]

    app = FastAPI()
    app.include_router(router)
    model = Streaming()
    app.dependency_overrides[repo] = lambda: store
    app.dependency_overrides[get_llm_service] = lambda: model
    with TestClient(app) as client:
        body = client.post(
            "/play/runs?stream=true", json={"mode": "open", "kind": "custom", "text": "木箱漂来了。"}
        ).text
        assert "PRIVATE" not in body and "backstage" not in body
        frames = [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: ")]
        assert len(frames) > 2 and all(set(f) <= {"text", "vista"} for f in frames[:-1])
        state = frames[-1]
        assert frames[-2]["text"] == state["scene"]["text"]
        from hashlib import sha256

        item = store.recent()[0]
        assert item["opening"] == sha256("木箱漂来了。".encode()).hexdigest()
        assert "seed" not in item
        url = "/play/runs/" + state["id"]
        model.broken = True
        args = {"operation": "act", "choice": "0", "version": 1, "request_id": "never"}
        failed = client.post(url + "?stream=true", json=args).text
        assert "event: failure" in failed and "503" in failed and "PRIVATE" not in failed
        assert client.get(url).json() == state
        assert "PRIVATE" not in client.get(url + "/storyline").text
        assert "409" in client.post(url + "?stream=true", json={**args, "version": 2}).text


async def test_ordinary_action_and_manual_ending_can_replay_independently(store):
    model = ScriptedModel(
        beat(),
        beat(text="你退到上游，听见山林里的钟声。"),
        beat(text="你下了山，山林里的钟声再也听不到了。", events=[], ending="归途", reason="没有回头"),
    )
    service = PlayService(store, Narrator(model))
    root = await service.create(harbor_source(False), "open", 0)
    uid = root["id"]
    one = await move(service, root, "0")
    rewind = await service.update(uid, one["version"], "resume", node_id=root["scene"]["id"])
    end = await service.update(uid, rewind["version"], "finish", text="离开", request_id="ending")
    state = end
    for op, expected in (("act", one), ("finish", end)):
        rewind = await service.update(uid, state["version"], "resume", node_id=root["scene"]["id"])
        state = await service.update(uid, rewind["version"], op, text="离开", request_id="repeat-" + op)
        assert state["scene"] == expected["scene"]
        assert state["history"] == end["history"]
    assert len(model.calls) == 3


def test_long_game_keeps_a_bounded_current_path():
    from domain.play.continuity import advance, context

    stage = {}
    path = []
    for i in range(100):
        stage = advance(
            stage,
            canon=f"起因{i}",
            minds={str(i): {"memory": "记得"}},
            ledger={str(i): "仍在"},
            text=f"全文{i}",
            seeds=[],
            payoffs=[],
            ended=False,
        )
        path.append({"text": f"全文{i}", "action": "敲门", "trace": f"旧事{i}", "backstage": stage})
    view = context(path[-1], path, False)
    assert stage["canon"] == "起因0"
    assert len(stage["minds"]) == 12 and len(stage["ledger"]) == 24
    assert view["旧事"] == ["旧事0"] + [f"旧事{i}" for i in range(87, 97)]
    assert [r["实际结果"] for r in view["此前经过"]] == ["全文97", "全文98", "全文99"]


async def test_scene_rules_hidden_lore_bonus_and_trust_are_branch_local(store):
    # The model tries to replace rules and override the chosen cost. It also
    # repeats the reserved offer as an ordinary event (observed in live play).
    events = json.loads(beat())["events"]
    events[1]["name"] = "船工来访"
    model = ScriptedModel(
        beat(),
        beat(
            text="船主向你点头，被救的水手抱紧桅杆。",
            trust={"船主": 20},
            delta={"改写": 999},
            spec={"win": "作弊"},
            events=events,
        ),
        beat(text="船工补上了船底的窟窿，跳回了岸上。", events=events),
        beat(text="你听见了那个声音，扬起手中的灯。", delta={"声望": 5}),
    )
    service = PlayService(store, Narrator(model))
    start = await service.create(harbor_source(False), "open", 0)
    assert "PRIVATE" not in str(start) and "暗格" not in str(start)
    assert len(start["scene"]["choices"]) == 6
    saved = await move(service, start, "2")
    material = json.loads(model.calls[1])
    assert material["触及的世界规则"] == {"木箱": "暗格"}
    assert material["已结算，严格演绎"] == {"声望": 20}
    assert material["角色底色与当前态度"][0]["drive"] == "PRIVATE"
    assert "船工来访" not in str(material)
    assert saved["scene"]["board"]["contacts"][0]["attitude"] == "信任"
    assert saved["scene"]["board"]["meters"][2]["value"] == 50
    choices = saved["scene"]["choices"]
    assert len(choices) == 5 and choices[0]["bonus"]
    assert choices[0]["delta"] == {"进度": 20, "船体": 10}
    used = await move(service, saved, "0")
    assert used["scene"]["board"]["used"]
    assert [m["value"] for m in used["scene"]["board"]["meters"]] == [30, 50, 50]
    assert all(c["event"] != "船工来访" for c in used["scene"]["choices"])
    rewind = await service.update(start["id"], used["version"], "resume", node_id=start["path"][0])
    alternate = await service.update(
        start["id"], rewind["version"], "act", text="【港外】照向声音传来的方向", request_id="light"
    )
    assert json.loads(model.calls[-1])["本次事件"] == {"港外": "传来一声叫喊"}
    assert not alternate["scene"]["board"]["unlocked"]
    assert alternate["scene"]["board"]["contacts"][0]["trust"] == 55
    assert sum("spec" in n for n in store.load(start["id"])["nodes"].values()) == 1


async def test_loss_precedes_victory_and_preview_matches_settlement(store):
    events = json.loads(beat())["events"]
    events[1]["actions"][1]["delta"] = {"进度": 25, "船体": -15}
    model = ScriptedModel(
        beat(events=events),
        beat(events=events, text="你请来了援军，沉重的锚砸穿了船板。"),
        beat(ending="意外获胜", reason="船体破裂", events=[]),
    )
    service = PlayService(store, Narrator(model))
    start = await service.create(harbor_source(False), "open", 0)
    mid = await move(service, start, "3")
    assert mid["scene"]["choices"][3]["outcome"] == "loss"
    end = await move(service, mid, "3")
    assert end["scene"]["ending"] == "搁浅"
    assert end["scene"]["board"]["result"] == "loss"
    assert not end["scene"]["choices"]
    assert json.loads(model.calls[-1])["确定结局"] == "搁浅"


@pytest.mark.parametrize("bad", [{"进度": 26}, {"船体": "20"}, {"未知": 5}, {}])
async def test_free_move_rejects_invalid_mutations_without_changing_save(store, bad):
    invalid = beat(text="你把一枚铜钱扔进了深深的水里。", delta=bad)
    service = PlayService(store, Narrator(ScriptedModel(beat(), invalid, invalid)))
    start = await service.create(harbor_source(False), "open", 0)
    with pytest.raises(NarrationFailed):
        await service.update(start["id"], 1, "act", text="投币", request_id="invalid")
    assert present(store.load(start["id"])) == start


async def test_stream_metadata_repair_keeps_first_complete_scene(store):
    class Streaming:
        async def stream_generate(self, prompt, config):
            if "重试" in prompt.user:
                assert json.loads(beat())["text"] in prompt.user
                yield beat(text="这段文字不应在屏幕上出现或存盘。")
            else:
                yield beat(events=[])

    narrator = Narrator(Streaming())
    frames = []
    narrator.preview = frames.append
    state = await PlayService(store, narrator).create(harbor_source(False), "open", 0)
    assert frames == [{"text": state["scene"]["text"]}]
    assert "木箱" in state["scene"]["text"] and len(state["scene"]["choices"]) == 6


async def test_silent_stream_cancels_before_retry_and_commits_once(store, monkeypatch):
    monkeypatch.setattr("application.play.narrator._FIRST_CHUNK_SECONDS", 0.01)
    calls = []

    class Delayed:
        async def stream_generate(self, prompt, config):
            if not calls:
                calls.append("silent")
                try:
                    await asyncio.sleep(10)
                finally:
                    calls.append("cancelled")
            else:
                calls.append("retry")
                yield beat()

    narrator = Narrator(Delayed())
    frames = []
    narrator.preview = frames.append
    run = await PlayService(store, narrator).create(harbor_source(False), "open", 0)
    assert calls == ["silent", "cancelled", "retry"]
    assert len(run["history"]) == 1 and len(store.recent()) == 1
    assert frames[-1]["text"] == run["scene"]["text"]


async def test_previous_plain_story_gets_rules_only_on_new_fork(store):
    narrator = Narrator(ScriptedModel(beat(), beat(text="那条木船靠了岸，一位妇人来取她的木箱。")))
    service = PlayService(store, narrator)
    start = await service.create(harbor_source(False), "open", 0)
    legacy = store.load(start["id"])
    root = legacy["nodes"][legacy["head"]]
    del root["spec"], root["board"]
    root["choices"] = [{"title": "靠岸", "id": "0", "locked": False}]
    await service._save(legacy)
    next_scene = await move(service, present(legacy), "0")
    assert next_scene["scene"]["board"]["meters"][0]["value"] == 10
    assert "创建规则" in narrator.model.calls[-1]
    back = await service.update(start["id"], next_scene["version"], "resume", node_id=root["id"])
    assert "board" not in back["scene"]
    assert (await move(service, back, "0"))["scene"] == next_scene["scene"]
    assert len(narrator.model.calls) == 2


def _stage(store, run):
    return store.load(run["id"])["nodes"][run["scene"]["id"]]["backstage"]


async def test_oldest_first_and_player_can_change_a_newer_thread(store):
    model = ScriptedModel(
        beat(
            text="旧铜钟锈住了，小贩在桥下剥梨。",
            seeds=[{"anchor": "铜钟", "key": "城门", "event": "铜钟响了就关城门", "after": 1}],
        ),
        beat(
            text="你刚走到桥边，卖梨的就指了指木箱。",
            seeds=[{"anchor": "木箱", "key": "船家", "event": "船家会来领走木箱", "after": 3}],
        ),
        beat(
            text="卖梨的小贩塞给你一个梨，又找回两枚铜板。",
            payoffs=[
                {"id": "F1", "quote": "铜钟响了，城门落锁。"},
                {"id": "F1", "quote": "卖梨的小贩塞给你一个梨"},
            ],
        ),
        beat(
            text="你把木箱劈成了柴火。船家冲你直瞪眼。",
            payoffs=[{"id": "F3", "kind": "changed", "quote": "你把木箱劈成了柴火。"}],
        ),
        beat(
            text="城门被铜钟的最后一声震得闭紧了。",
            payoffs=[{"id": "F1", "quote": "城门被铜钟的最后一声震得闭紧了。"}],
            ending="迟到",
            reason="船早已走远",
            events=[],
        ),
    )
    s = PlayService(store, Narrator(model))
    start = await s.create(harbor_source(False), "open", 0)
    a = await move(s, start, "0")
    b = await move(s, a, "2")
    assert [r["id"] for r in _stage(store, b)["threads"]] == ["F1", "F3"]
    assert json.loads(model.calls[2])["本段兑现"] == ["F1"]
    c = await s.update(b["id"], b["version"], "act", text="把木箱劈成柴火", request_id="change")
    cue = json.loads(model.calls[3])
    assert [r["id"] for r in cue["伏笔（从旧到新）"]] == ["F1", "F3"]
    assert cue["本段优先回应玩家触及的伏笔"] == ["F3"]
    assert [r["id"] for r in _stage(store, c)["threads"]] == ["F1"]
    assert _stage(store, c)["closed"][0]["result"] == "changed"
    end = await s.update(c["id"], c["version"], "finish", request_id="finish")
    assert not _stage(store, end)["threads"]
    assert "铜钟响了就关城门" not in str(end)
    back = await s.update(end["id"], end["version"], "resume", node_id=b["scene"]["id"])
    replay = await s.update(back["id"], back["version"], "act", text="把木箱劈成柴火", request_id="again")
    assert len(model.calls) == 5 and replay["scene"] == c["scene"]


async def test_missing_payoff_rejects_ending_without_advancing(store):
    missing = beat(text="你走到城下，卖梨的小贩冲你笑了笑。", ending="散场", reason="买到了梨", events=[])
    model = ScriptedModel(
        beat(seeds=[{"anchor": "木箱", "key": "船家", "event": "打开木箱才知道是谁送的", "after": 5}]),
        missing,
        missing,
    )
    s = PlayService(store, Narrator(model))
    start = await s.create(harbor_source(False), "open", 0)
    with pytest.raises(NarrationFailed):
        await s.update(start["id"], 1, "finish", request_id="finish")
    assert "F1" in json.loads(model.calls[-1])["重试"]
    assert present(store.load(start["id"])) == start
    assert len(_stage(store, start)["threads"]) == 1


async def test_streamed_finale_rewrites_prose_to_close_legacy_event(store):
    class Streaming:
        async def stream_generate(self, prompt, config):
            data = json.loads(prompt.user)
            if "重试" in data:
                assert "已播出的正文，按此补齐数据，省略 text" not in data
                assert "终幕编辑" in prompt.system and "创建规则" not in prompt.system
                yield json.dumps(
                    {
                        "payoffs": [{"id": "F0", "quote": "铜钟敲了三声，城门自内而开。"}],
                        "ending": "归来",
                        "reason": "城门开了",
                    },
                    ensure_ascii=False,
                )
            elif "本段兑现" in data:
                yield beat(text="卖梨的小贩塞给你一个梨，又找回两枚铜板。", ending="归来", reason="城门开了")
            else:
                yield beat()

    n = Narrator(Streaming())
    frames = []
    n.preview = frames.append
    s = PlayService(store, n)
    start = await s.create(harbor_source(False), "open", 0)
    row = store.load(start["id"])
    stage = row["nodes"][row["head"]]["backstage"]
    stage.pop("threads")
    stage["pending"] = {"due": 2, "event": "铜钟连响三下，城门从里面打开。"}
    row["version"] += 1
    assert await store.save(row)
    final = await s.update(start["id"], row["version"], "finish", request_id="end")
    assert "铜钟" in final["scene"]["text"] and "卖梨" not in str(final)
    assert not _stage(store, final)["threads"]
    assert frames[-2] == {"text": ""}
    assert "F0" not in str(frames)


def test_only_grounded_and_distinct_hints_are_planted_and_bounded():
    from domain.play.foreshadowing import guidance, transition

    seed = {"anchor": "木箱", "key": "领走", "event": "船家来取箱子", "after": 2}
    state = transition({}, "你捞起木箱。", [seed, {**seed, "anchor": "船家"}], [], False)
    assert len(state["threads"]) == 1
    for i in range(1, 10):
        state["step"] = i - 1
        state.update(
            transition(
                state,
                f"木箱旁搁着铜钱{i}。",
                [
                    {**seed, "event": "船家来取箱子。"},
                    {**seed, "anchor": f"铜钱{i}", "event": f"钱上有暗记{i}"},
                ],
                [],
                False,
            )
        )
    state["step"] = 9
    assert [r["anchor"] for r in state["threads"]] == ["木箱", "铜钱1", "铜钱2", "铜钱3"]
    view = guidance(state, "", False)
    assert view["本段兑现"] == ["F1"] and view["本回可新增伏笔上限"] == 0
    assert guidance(state, "", True)["本段兑现"] == [r["id"] for r in state["threads"]]


def test_a_repeated_detail_is_not_a_payoff():
    from domain.play.foreshadowing import transition

    seed = {"anchor": "墨点", "key": "换衣", "event": "凭墨点认出有人换衣", "after": 1}
    state = {"step": 0, **transition({}, "小满的袖口有一颗新鲜的墨点。", [seed], [], False)}
    for line in ["小满袖口的墨点蹭到了掌心。", "小满悄悄换了一件衣裳。"]:
        receipt = {"id": "F1", "kind": "paid", "quote": line}
        result = transition(state, line, [], [receipt], False)
        assert result["threads"] == state["threads"] and result["closed"] == []
    line = "墨点竟在太傅的袖子上，你这才明白他们换过衣裳。"
    receipt = {"id": "F1", "kind": "paid", "quote": line}
    result = transition(state, line, [seed], [receipt, receipt], True)
    assert not result["threads"] and len(result["closed"]) == 1
    assert result["closed"][0]["evidence"] == line


async def test_notes_keep_first_seen_order_after_updates(store):
    def note(title, detail):
        return {"title": title, "detail": detail, "who": "你"}

    model = ScriptedModel(
        beat(clue=note("木箱", "锁着")),
        beat(text="对岸亮起了一盏红色的灯笼。", clue=note("灯笼", "红色")),
        beat(text="木箱打开了，你摸到一根火柴。", clue=note("木箱", "打开了")),
    )
    service = PlayService(store, Narrator(model))
    start = await service.create(harbor_source(False), "open", 0)
    mid = await move(service, start, "0")
    end = await move(service, mid, "1")
    assert end["scene"]["clues"] == [note("木箱", "打开了"), note("灯笼", "红色")]
    assert present(store.load(start["id"]))["scene"]["clues"] == end["scene"]["clues"]
    assert mid["scene"]["clues"][0]["detail"] == "锁着"


async def test_ending_repair_cannot_reroll_free_action_or_trust(store):
    line = "木箱卡住了船舵，船家只好弃船。"
    model = ScriptedModel(
        beat(seeds=[{"anchor": "木箱", "key": "弃船", "event": "木箱导致弃船", "after": 4}]),
        beat(text="上游冲来的大水把船掀翻了。"),
        beat(
            text="风浪把船体撞出了一道裂缝。",
            delta={"船体": -20},
            trust={"船主": -10},
            ending="搁浅",
            reason="船体受损",
        ),
        beat(
            text=line,
            delta={"船体": 20},
            trust={"船主": 20},
            payoffs=[{"id": "F1", "quote": line}],
            reason="临时修好了",
        ),
    )
    service = PlayService(store, Narrator(model))
    start = await service.create(harbor_source(False), "open", 0)
    mid = await move(service, start, "3")
    end = await service.update(mid["id"], mid["version"], "act", text="硬闯乱石滩", request_id="crash")
    edit = json.loads(model.calls[-1])
    assert "终幕校订" in edit
    assert edit["此前经过"][-1]["实际结果"] == mid["scene"]["text"]
    assert edit["上次时地"] == [mid["scene"]["time"], mid["scene"]["location"]]
    scene = end["scene"]
    assert scene["board"]["result"] == "loss" and scene["board"]["contacts"][0]["trust"] == 45
    assert scene["text"] == line and scene["reason"] == "船体受损" and not scene["choices"]
    assert not _stage(store, end)["threads"]


async def test_chapter_hints_are_read_only_and_limited_to_the_excerpt(store):
    from domain.novel.entities.foreshadowing_registry import ForeshadowingRegistry
    from domain.novel.value_objects.foreshadowing import (
        Foreshadowing,
        ForeshadowingStatus,
        ImportanceLevel,
    )
    from domain.novel.value_objects.novel_id import NovelId
    from infrastructure.persistence.database.sqlite_foreshadowing_repository import (
        SqliteForeshadowingRepository,
    )

    novel = NovelId("chapter-test")
    store.db.execute("INSERT INTO novels(id, title, slug) VALUES (?, ?, ?)", (novel.value, "码头", "dock"))
    repo = SqliteForeshadowingRepository(store.db)
    registry = ForeshadowingRegistry("test", novel)
    for i, (name, start, stop) in enumerate(
        [
            ("铜扣", 2, None),
            ("银丝", 1, 5),
            ("木门", 3, None),
            ("暗号", 1, 1),
            ("废船", 1, None),
            ("其实船主还活着", 1, None),
        ]
    ):
        status = ForeshadowingStatus.RESOLVED if stop else ForeshadowingStatus.PLANTED
        if name == "废船":
            status = ForeshadowingStatus.ABANDONED
        registry.register(
            Foreshadowing(str(i), start, name, ImportanceLevel.MEDIUM, status, resolved_in_chapter=stop)
        )
    repo.save(registry)
    source = {
        **harbor_source(False),
        "novel_id": novel.value,
        "number": 2,
        "text": "银丝挂在铜扣上，木门背面刻着暗号。海里躺着废船。",
    }
    model = ScriptedModel(beat(), beat(text="一只海鸟带走了湿漉漉的银丝。"))
    service = PlayService(store, Narrator(model))
    start = await service.create(source, "open", 0)
    await move(service, start, "1")
    label = "原作本段已埋的细节，优先接续"
    assert json.loads(model.calls[0])[label] == ["银丝", "铜扣"]
    assert label not in model.calls[1] and label not in str(start)
    assert "其实船主还活着" not in str(model.calls)
    assert repo.get_by_novel_id(novel).foreshadowings == registry.foreshadowings


async def test_two_threads_can_share_a_single_final_paragraph(store):
    end = "你把木箱里的借据递给船家，他解开缆绳，咬牙放行。"
    model = ScriptedModel(
        beat(
            text="你把缆绳绕在木箱上，绳结打了三次。",
            seeds=[
                {"anchor": "缆绳", "key": "放行", "event": "缆绳解开，渡船放行", "after": 2},
                {"anchor": "木箱", "key": "借据", "event": "木箱里的借据能救人", "after": 3},
            ],
        ),
        beat(text="你把所有的东西都交给了船家。", ending="放行", reason="船家点了头"),
        json.dumps(
            {
                "intro": "渡口起了雾。",
                "payoffs": [{"id": "F1", "quote": end}, {"id": "F2", "quote": "木箱里的借据递给船家"}],
                "coda": "水声渐远。",
            }
        ),
    )
    s = PlayService(store, Narrator(model))
    start = await s.create(harbor_source(False), "open", 0)
    run = await s.update(start["id"], 1, "finish", request_id="end")
    assert run["scene"]["text"] == "渡口起了雾。\n\n" + end + "\n\n水声渐远。"
    assert [r["id"] for r in _stage(store, run)["closed"]] == ["F1", "F2"]
    assert not _stage(store, run)["threads"]


def test_new_consequence_can_show_a_power_failure_without_naming_it():
    from domain.play.foreshadowing import transition

    seed = {
        "anchor": "应急灯管",
        "key": "断电",
        "event": "应急灯管熄灭意味着备用电池提前耗尽",
        "after": 2,
    }
    state = {"step": 0, **transition({}, "值班室里，应急灯管刚换过。", [seed], [], False)}
    line = "应急灯管全灭，备用电池提前耗尽。"
    receipt = {"id": "F1", "kind": "paid", "quote": line}
    result = transition(state, line, [], [receipt], True)
    assert result["closed"][0]["evidence"] == line and not result["threads"]
    assert transition(state, "你又检查了一遍值班室。", [], [receipt], False)["threads"] == state["threads"]


def test_newer_due_thread_does_not_reorder_older_threads():
    from domain.play.foreshadowing import guidance, transition

    seeds = [
        {"anchor": "墨点", "key": "换衣", "event": "看到墨点识破换衣", "after": 6},
        {"anchor": "铜钟", "key": "开门", "event": "铜钟一响就开门", "after": 1},
    ]
    state = {"step": 0, **transition({}, "你袖口沾着墨点。旧铜钟响了一声。", seeds, [], False)}
    for remaining in [None, 2]:
        cue = guidance(state, "", False, remaining)
        assert [f["anchor"] for f in cue["伏笔（从旧到新）"]] == ["墨点", "铜钟"]
        assert cue["本段兑现"] == ["F2"]
    state["step"] = 6
    assert guidance(state, "先去开门", False)["本段优先回应玩家触及的伏笔"] == ["F2"]
    assert guidance(state, "", False)["本段兑现"] == ["F1"]
    assert guidance(state, "", True)["本回可新增伏笔上限"] == 0


def test_result_must_follow_anchor_in_current_public_prose():
    from domain.play.foreshadowing import transition

    seed = {
        "anchor": "敲了三下",
        "key": "漏拍",
        "event": "老麦再敲排期表时，节奏会暴露他记得当年那一拍",
        "after": 2,
    }
    state = {"step": 0, **transition({}, "老麦敲了三下，转身去了后台。", [seed], [], False)}
    line = "老麦在门框上敲了三下。"
    result = "你终于补上了十年前空着的那一拍。"
    receipt = {"id": "F1", "kind": "paid", "quote": line, "result": result}
    assert transition(state, line, [], [receipt], False)["threads"] == state["threads"]
    for text in [result + line, line + "转身去了后台。"]:
        invalid = {
            **receipt,
            "quote": text,
            "result": result if text.startswith(result) else "转身去了后台。",
        }
        assert transition(state, text, [], [invalid], False)["threads"] == state["threads"]
    paid = transition(state, line + result, [], [{**receipt, "quote": line + result}], True)
    assert not paid["threads"] and paid["closed"][0]["evidence"] == line + result


async def test_editor_shows_consequence_once_and_preserves_settlement(store):
    cue = "老麦在门框上敲了三下。"
    result = "你终于补上了十年前空着的那一拍。"
    model = ScriptedModel(
        beat(
            text="老麦敲了三下，转身去了后台。",
            seeds=[{"anchor": "敲了三下", "key": "漏拍", "event": "老麦记得当年的鼓点", "after": 3}],
        ),
        beat(text="掌声落了下来，灯火照亮了整个广场。", ending="返场", reason="老乐队重聚"),
        json.dumps(
            {"payoffs": [{"id": "F1", "quote": cue, "result": result}], "ending": "别处", "reason": "无关"}
        ),
    )
    s = PlayService(store, Narrator(model))
    start = await s.create(harbor_source(False), "open", 0)
    end = await s.update(start["id"], 1, "finish", request_id="end")
    assert end["scene"]["text"] == cue + result
    assert end["scene"]["ending"] == "返场" and end["scene"]["reason"] == "老乐队重聚"
    assert not _stage(store, end)["threads"]


async def test_open_story_retains_private_cast_without_scores_or_extra_events(store):
    spec = {
        "mode": "story",
        "experience": "PRIVATE",
        "background": "你们在渡口一起长大。",
        "cast": [
            {
                "name": "船主",
                "relation": "旧友",
                "drive": "想与你一起远航",
                "temperament": "怕欠人情",
                "voice": "PRIVATE",
                "boundary": "绝不弃船",
            }
        ],
    }
    event = {"name": "渡口", "hook": "船主要开船了", "actions": [{"title": "先送我回家"}]}
    model = ScriptedModel(
        beat(spec=spec, events=[event], delta={}, dispatch=""),
        beat(text="船主摇头道：“船上还有人在等我。”", events=[event], delta={}, dispatch=""),
        beat(text="船主解下系缆，送你回到对岸。", events=[event], delta={}, dispatch=""),
        beat(text="三个月后，茶馆换了新的说书人。", events=[event], delta={}, dispatch=""),
    )
    service = PlayService(store, Narrator(model))
    run = await service.create(harbor_source(False), "open", 0)
    board = run["scene"]["board"]
    assert board["meters"] == [] and board["contacts"] == [{"name": "船主", "relation": "旧友"}]
    assert len(run["scene"]["choices"]) == 1 and "PRIVATE" not in str(run)
    reply = await service.update(run["id"], run["version"], "act", text="你不走吗？", request_id="ask")
    prompt = json.loads(model.calls[1])
    assert prompt["演绎模式"] == "story" and prompt["角色底色与当前态度"][0]["boundary"] == "绝不弃船"
    assert "局势" not in prompt and "PRIVATE" not in str(reply)
    next_run = await move(service, reply, "0")
    assert next_run["scene"]["board"] == board
    away = await service.update(
        next_run["id"], next_run["version"], "act", text="三个月后，我一个人到了茶馆。", request_id="away"
    )
    assert "PRIVATE" not in model.calls[-1] and "独自转场" in model.calls[-1]
    assert away["source"]["role"] == run["source"]["role"]


def test_character_memory_is_incremental_private_and_branch_local():
    from domain.play.continuity import advance

    def step(old, **updates):
        return advance(
            old,
            canon="旧港",
            minds={"阿遥": updates},
            ledger={},
            ended=False,
            text="夜里潮水退了。",
            seeds=[],
            payoffs=[],
        )

    root = step({"minds": {"阿遥": "见过船票"}}, plan="出海", memory="曾一起等船")
    left = step(root, plan="回来", memory="曾一起等船")
    right = step(root, outlook="起疑", memory="听见汽笛")
    assert left["minds"]["阿遥"] == {"knowledge": "见过船票", "plan": "回来", "memories": ["曾一起等船"]}
    assert right["minds"]["阿遥"]["plan"] == "出海"
    assert root["minds"]["阿遥"]["memories"] == ["曾一起等船"]
    for i in range(6):
        right = step(right, memory=str(i))
    assert right["minds"]["阿遥"]["memories"] == ["2", "3", "4", "5"]


def test_empty_character_updates_are_noops_and_cannot_change_traits():
    from pydantic import ValidationError

    from application.play.game_data import Mind

    assert Mind(memory="", outlook=" ", knowledge=None, plan="买票").changes() == {"plan": "买票"}
    with pytest.raises(ValidationError):
        Mind.model_validate({"temperament": "换性格"})


async def test_dialogue_visibility_order_rewind_and_atomic_failure(store):
    cards = [
        {
            "name": name,
            "relation": "同行",
            "drive": "寻人",
            "temperament": "急躁",
            "voice": voice,
            "subtext": name + "私下打算",
            "boundary": "不弃船",
        }
        for name, voice in (("船主", "秘密甲"), ("水手", "秘密乙"))
    ]
    opening = beat(
        spec={"experience": "寻人", "background": "码头", "cast": cards, "world": {"船票": "昨日售罄"}},
        people=[{"name": c["name"], "status": "在场"} for c in cards],
        events=[],
        dispatch="",
        delta={},
    )

    class Cast(ScriptedModel):
        async def generate(self, prompt, config):
            if config.response_format:
                return await super().generate(prompt, config)
            self.calls.append(prompt.to_messages())
            return SimpleNamespace(content=next(self.replies), token_usage=SimpleNamespace(total_tokens=4))

    model = Cast(opening, "私话", "甲回答", "乙回答", "再回答", "新路线", "半句", "")
    svc = PlayService(store, Narrator(model))
    root = await svc.create(harbor_source(False), "open", 0)

    async def say(r, text, key):
        return await svc.update(r["id"], r["version"], "act", text=text, request_id=key)

    one = await say(root, "对船主说：船票呢？", "a")
    assert "昨日售罄" in str(model.calls[-1]) and "秘密乙" not in str(model.calls[-1])
    assert "船主私下打算" in str(model.calls[-1]) and "水手私下打算" not in str(model.calls[-1])
    assert "私下打算" not in str(one)
    both = "对船主、水手说：在哪？"
    two = await say(one, both, "b")
    assert "私话" in str(model.calls[-2])
    assert "私话" not in str(model.calls[-1]) and "秘密甲" not in str(model.calls[-1])
    assert "甲回答" in str(model.calls[-1]) and "audience" not in two["scene"]
    three = await say(two, "对船主说：还有呢？", "c")
    assert [m["role"] for m in model.calls[-1]] == [
        "system",
        "user",
        "assistant",
        "user",
        "assistant",
        "user",
    ]
    assert "乙回答" in model.calls[-1][-1]["content"]

    async def back(r, node):
        return await svc.update(r["id"], r["version"], "resume", node_id=node["scene"]["id"])

    replay = await say(await back(three, one), both, "d")
    assert replay["scene"]["id"] == two["scene"]["id"] and len(model.calls) == 5
    other = await say(await back(replay, root), "对船主说：到哪了？", "e")
    assert "私话" not in str(model.calls[-1])
    before = store.load(root["id"])
    with pytest.raises(NarrationFailed):
        await say(other, both, "f")
    assert store.load(root["id"]) == before


def test_hidden_past_survives_forks_without_leaking_the_plan():
    from domain.play.dialogue import actor_view
    from domain.play.foreshadowing import transition

    seed = {
        "anchor": "保温桶",
        "key": "发车",
        "after": 2,
        "event": "暴露里面装的是给你留的",
        "fact": "老陈给女儿留了桂花糕",
        "witnesses": ["老陈"],
    }
    opening = "旧保温桶没扣严，飘出一点甜味。"
    state = {"step": 0, **transition({}, opening, [seed], [], False)}
    spec = {"cast": [{"name": "老陈"}, {"name": "小周"}]}
    scene = {"time": "夜", "location": "车上", "people": spec["cast"], "text": opening}

    def view(s, name):
        return str(actor_view(spec, [{**scene, "backstage": s}], name, "里面是什么", "女儿"))

    smell = "老陈把保温桶往你面前推了推，盖子还没完全拧开，甜味先散出来。"
    reveal = "保温桶开了，老陈把给女儿留的桂花糕分给大家。"

    def fork(text):
        return transition(
            state,
            text,
            [],
            [{"id": "F1", "kind": "paid", "quote": text, "result": text.split("，", 1)[1]}],
            False,
        )

    assert fork(smell)["threads"] == state["threads"]
    paid = fork(reveal)
    assert not paid["threads"] and state["threads"]
    for s in (state, paid):
        assert "桂花糕" in view(s, "老陈") and "桂花糕" not in view(s, "小周")
        assert seed["event"] not in view(s, "老陈")


async def test_custom_opening_repairs_missing_ties_and_unanchored_fact(store):
    spec = {
        "mode": "story",
        "experience": "离别",
        "background": "老友相逢",
        "cast": [
            {
                "name": name,
                "relation": "旧友",
                "drive": "寻人",
                "voice": "慢",
                "boundary": "不弃船",
                "temperament": "多疑",
                "subtext": "怕被留下",
            }
            for name in ("阿九", "小周")
        ],
    }

    def opening(seeds):
        return beat(spec=spec, seeds=seeds, events=[], dispatch="", delta={})

    first = opening([])
    spec["cast"][0]["ties"] = {"小周": "欠小周一张船票"}
    spec["cast"][1]["ties"] = {"阿九": "怕阿九又失约"}
    second = opening(
        [
            {
                "anchor": "木箱",
                "key": "认领",
                "event": "认领时发现旧票",
                "fact": "阿九昨晚藏了票",
                "witnesses": ["阿九"],
                "after": 3,
            }
        ]
    )
    model = ScriptedModel(first, second)
    svc = PlayService(store, Narrator(model))
    r = await svc.create(source_for(Start(kind="custom", text="归乡"), store), "open", 0)
    assert "ties" in json.loads(model.calls[1])["重试"]
    assert _stage(store, r)["threads"][0]["fact"] == "阿九昨晚藏了票"
    assert "阿九昨晚藏了票" not in str(r) and "欠小周" not in str(r)


def test_overdue_only_prompts_for_current_branch_and_respects_other_focus():
    from domain.play.foreshadowing import guidance, transition

    seeds = [
        {"anchor": "胶布", "key": "换弦", "event": "旧弦断裂之后换弦", "after": 1},
        {"anchor": "琴盒", "key": "借琴", "event": "临时决定是否借琴", "after": 5},
    ]
    state = {"step": 0, **transition({}, "胶布贴在琴盒上。", seeds, [], False)}
    assert "已超过预定回合" not in guidance(state, "", False)
    state["step"] = 3
    assert guidance(state, "", False)["已超过预定回合"]["逾期回合"] == 3
    assert "已超过预定回合" not in guidance(state, "打开琴盒", False)
    assert "已超过预定回合" not in guidance(state, "", True)
