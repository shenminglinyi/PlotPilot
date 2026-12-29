"""Standalone branch rules exercise legacy snapshots and adversarial model receipts."""

from copy import deepcopy

from domain.play.progression import WAIT, Journey


def scene(turn, text, *, tasks=(), **values):
    return {
        "turn": turn,
        "action": "行动" if turn else "",
        "text": text,
        "people": [],
        "effects": {"tasks": tasks},
        **values,
    }


def snapshot(*path):
    return Journey({"goal": "让雨林复苏"}, list(path)).public()


def test_legacy_people_and_public_quotes_recovered_without_private_minds():
    first = scene(0, "园丁走进玻璃花房。", board={"contacts": [{"name": "园丁", "relation": "旧识"}]})
    visit = scene(
        1,
        "“慢着。”阿岚拉上围栏。“留一粒种子给我。”",
        people=[{"name": "阿岚", "status": "握着一捧土"}],
        backstage={"minds": {"阿岚": {"plan": "PRIVATE"}, "幕后人": {"plan": "PRIVATE"}}},
    )
    del first["effects"], visit["effects"]
    before = deepcopy(visit)
    j = snapshot(first, visit, scene(2, "玻璃花房空无一人。"))
    assert visit == before
    assert [p["name"] for p in j["people"]] == ["园丁", "阿岚"]
    assert j["people"][1]["intent"] == "留一粒种子给我。"
    assert not j["people"][1]["present"] and "PRIVATE" not in str(j)
    assert "幕后人" not in str(j)


def test_deadlines_bound_receipts_and_no_free_win_for_waiting():
    opening = scene(
        0,
        "天黑前要打开水闸。",
        tasks=[
            {
                "op": "offer",
                "id": "",
                "title": "开闸",
                "condition": "闸门开启",
                "within": 2,
                "quote": "打开水闸",
            },
            {"op": "offer", "id": "", "title": "虚构", "condition": "未发生", "quote": "没有这句话"},
            {"op": "done", "id": "q1", "quote": "打开水闸"},
        ],
    )
    one = scene(
        1,
        "钥匙在你手中。",
        tasks=[
            {"op": "done", "id": "q1", "quote": "闸门开启"},
            {"op": "active", "id": "main", "quote": "钥匙在你手中"},
        ],
    )
    j = snapshot(opening, one)
    assert len(j["tasks"]) == 2 and j["tasks"][1]["state"] == "active"
    assert j["tasks"][0]["evidence"] == "钥匙在你手中"
    finish = scene(
        2,
        "水闸已经开启。",
        tasks=[
            {"op": "done", "id": "main", "quote": "水闸已经开启"},
            {"op": "done", "id": "q1", "quote": "水闸已经开启"},
        ],
        ending="雨后",
        operation="finish",
        action=WAIT,
    )
    stopped = snapshot(opening, one, finish)
    assert [q["state"] for q in stopped["tasks"]] == ["active", "failed"]
    assert {b["id"] for b in stopped["badges"] if b["earned"]} == {"end"}
    acted = snapshot(opening, one, finish | {"action": "转动钥匙"})
    assert [q["state"] for q in acted["tasks"]] == ["done", "done"]


def test_talk_and_discovery_rules_only_count_new_events():
    people = [{"name": "园丁", "status": "在场"}]
    opening = scene(
        0,
        "请搜集种子，找我聊聊。",
        people=people,
        clues=[{"title": "图谱"}],
        tasks=[
            {"op": "offer", "id": "", "kind": "talk", "title": "拜访", "owner": "园丁", "quote": "找我聊聊"},
            {"op": "offer", "id": "", "kind": "clue", "title": "探索", "quote": "搜集种子"},
        ],
    )
    one = scene(
        1,
        "“先给你半张地图。”",
        people=people,
        lines=[{"name": "园丁", "text": "“先给你半张地图。”"}],
        audience=["园丁"],
        clues=opening["clues"],
        effects={"trust": {"园丁": 10}},
    )
    two = scene(
        2,
        "“还有这半张。”",
        people=people,
        lines=[{"name": "园丁", "text": "“还有这半张。”"}],
        audience=["园丁"],
        clues=[{"title": "图谱"}, {"title": "石碑"}],
        effects={"trust": {"园丁": 10}},
    )
    assert [q["state"] for q in snapshot(opening, one)["tasks"]] == ["active", "done", "active"]
    j = snapshot(opening, one, two)
    assert j["people"][0]["trust"] == 60 and j["people"][0]["change"] == 0
    assert j["tasks"][2]["evidence"] == "石碑"
    assert next(b for b in j["badges"] if b["id"] == "voices")["progress"] == 1


def test_grounded_relationships_and_challenge_result_take_precedence():
    people = [{"name": "园丁", "status": "在场"}]
    changes = {"actors": {"园丁": {"intent": "你踩坏了幼苗"}}, "trust": {"园丁": -25}}
    opening = scene(0, "园丁停了下来。", people=people)
    one = scene(1, "园丁望着围栏。", people=people, effects=changes)
    assert snapshot(opening, one)["people"][0]["trust"] == 50
    two = scene(2, "园丁喊道：“你踩坏了幼苗！”", people=people, effects=changes)
    assert snapshot(opening, one, two)["people"][0]["trust"] == 35
    end = scene(
        3,
        "雨林已经复苏。",
        tasks=[{"id": "main", "op": "done", "quote": "雨林已经复苏"}],
        board={"contacts": [{"name": "园丁", "trust": 28}], "result": "loss", "meters": [{}]},
        ending="失守",
        reason="耗尽水源",
    )
    j = snapshot(opening, one, two, end)
    assert j["people"][0]["trust"] == 28 and j["tasks"][0]["state"] == "failed"


def test_phone_consequence_survives_sequel_without_leaking_private_text_or_winning_by_chat():
    npc = {"name": "船医", "status": "收好药箱"}
    opening = scene(0, "船医在码头等你。", people=[npc])
    first = scene(
        1,
        "船医离开了码头。",
        ending="分道",
        inbox=[
            {
                "name": "船医",
                "text": "保密约定我不管了",
                "reply": "以后别来我的诊所了，门我会锁上。",
                "effect": {
                    "bond": "疏远",
                    "quote": "以后别来我的诊所了",
                    "kind": "拒绝",
                    "impact": "船医决定关闭诊所",
                },
            },
            {
                "name": "船医",
                "text": "我要强行进去",
                "reply": "请你离开这里。",
                "effect": {"bond": "疏远", "quote": "请你离开这里"},
            },
        ],
    )
    j = Journey({"goal": "求医"}, [opening, first])
    assert j.people["船医"]["trust"] == 40 and len(j.people["船医"]["history"]) == 1
    assert j.tasks["main"]["state"] == "active" and j.ended
    prior = {"cast": list(j.cast.values()), "journey": j.carry()}
    continuation = Journey({"goal": "寻找新的诊所", "prior": prior, "act": 2}, [])
    assert continuation.people["船医"]["trust"] == 40
    assert continuation.phone.context("")[0]["impact"] == "船医决定关闭诊所"
    assert "保密约定" not in str(continuation.phone.context(""))
    assert not continuation.phone.resolve({"P1": "并没有这个场景"}, "有人在敲门。")
    assert continuation.phone.pending["船医"]["kind"] == "拒绝"
    assert continuation.phone.resolve({"P1": "诊所已落锁"}, "你看到诊所已落锁。")
    assert "船医" in j.phone.pending


def test_incoming_messages_require_a_motive_and_respect_contact_cooldowns():
    from domain.play.phone import Phone

    phone = Phone({})
    people = {name: {"trust": 50} for name in ("园丁", "船医", "陌生人")}
    cast = {name: {"drive": "守住花园" if name == "园丁" else ""} for name in people}
    tasks = {"q1": {"owner": "船医", "title": "找人送药", "state": "active", "due": 2}}

    def candidates(turn):
        return [c["name"] for c in phone.candidates(people, cast, {}, tasks, 1, turn)]

    assert candidates(1) == ["船医", "园丁"]
    phone.receive({"id": "m1", "name": "船医", "text": "我需要你带些药。"}, 1, 1)
    assert not candidates(2)
    assert candidates(3) == ["园丁"]
    assert "船医" in candidates(4)
    assert not phone.can_receive("船医", "我需要你 带些药！", 1, 4)


def test_inventory_attributes_require_visible_evidence_and_follow_the_selected_branch():
    from domain.play.inventory import item_events
    from domain.play.player import attribute_events

    quote = "你把暖手炉揣进衣兜，终于缓过劲来。"
    gain = {"op": "gain", "name": "暖手炉", "quote": quote, "kind": "工具"}
    attr = {"name": "精力", "delta": 12, "quote": quote}
    events = item_events([gain, gain, gain | {"name": "铜币"}, None, {"op": []}, gain | {"op": "win"}], quote)
    stats = attribute_events([attr, attr, attr | {"name": "财富"}, attr | {"delta": 55}, None], quote)
    first = scene(0, quote, effects={"items": events, "attributes": stats})
    loss = "暖手炉从你的兜里掉进了河中。"
    second = scene(1, loss, effects={"items": item_events([gain | {"op": "lose", "quote": loss}], loss)})
    carried = Journey({}, [first, second]).carry()
    fork = snapshot(first)
    assert len(fork["inventory"]) == 1 and len(fork["inventory"][0]["history"]) == 1
    assert fork["attributes"][0]["value"] == 92
    assert fork["inventory"][0]["held"] and not carried["inventory"][0]["held"]
    sequel = Journey({"act": 2, "prior": {"journey": carried}}, [scene(0, "天亮了。")]).public()
    assert sequel["inventory"] == carried["inventory"] and sequel["attributes"] == carried["attributes"]
    assert not item_events([gain], loss) and not attribute_events([attr], loss)


def test_gift_from_a_fork_cannot_consume_another_branch_or_duplicate_a_prop():
    text = "你捡起一颗松果。"
    item = {"op": "gain", "name": "松果", "quote": text}
    first = scene(
        0,
        text,
        people=[{"name": "林工", "status": "值班"}],
        effects={
            "items": [item],
            "incoming": {"id": "one", "name": "林工", "text": "松果送你。", "gift": item},
        },
        inbox=[
            {
                "name": "林工",
                "text": "送给你。",
                "reply": "松果我收下了。",
                "gift": {"name": "松果", "status": "accepted"},
                "effect": {"quote": "松果我收下了"},
            }
        ],
    )
    original = snapshot(first, scene(1, "你走进森林。", inbox_cursor=0))
    assert original["inventory"][0]["held"] and not original["leads"]
    assert "gift" not in original["messages"][0]
    gift = snapshot(first)
    assert not gift["inventory"][0]["held"] and gift["leads"][0]["kind"] == "赠礼"
    assert len(gift["inventory"][0]["history"]) == 2


def test_portraits_keep_only_known_cast_and_stable_model_ids():
    ids = {"我": "space-6", "领航员": "space-1", "未登场": "city-1", "过期": "都市 女 青年"}
    first = scene(
        0, "领航员回到了驾驶舱。", people=[{"name": "领航员", "status": "在场"}], effects={"portraits": ids}
    )
    later = scene(1, "天色渐暗。", effects={"portraits": {"领航员": "city-5"}})
    story = Journey({}, [first, later])
    expected = {"我": "space-6", "领航员": "space-1"}
    assert story.public()["portraits"] == expected
    assert Journey({"prior": {"journey": story.carry()}}, []).public()["portraits"] == expected
    assert snapshot(scene(0, "还未出发。", effects={"portraits": {"我": "都市 女 青年"}}))["portraits"] == {}
