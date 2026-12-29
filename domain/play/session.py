"""A playthrough owns its own event tree. No chapter, model or storage access."""

from __future__ import annotations

from copy import deepcopy
from uuid import uuid4

from .harbor import HARBOR as H
from .progression import Journey
from .runtime import Record, settle


class InvalidAction(ValueError):
    pass


def ancestry(run: Record) -> list[Record]:
    node_id = run["head"]
    path = []
    while node_id:
        node = run["nodes"][node_id]
        path.append(node)
        node_id = node["parent"]
    return path[::-1]


def append(
    run: Record, scene: Record, action: str = "", key: str = "", request_id: str = "", operation: str = "act"
) -> None:
    uid = uuid4().hex
    parent = run["head"]
    run["nodes"][uid] = {
        **scene,
        "id": uid,
        "parent": parent,
        # Freeze the parent's inbox at the fork. Returning later to chat at
        # the parent must not inject those messages into an existing child.
        "inbox_cursor": len(run["nodes"][parent].get("inbox", [])) if parent else 0,
        "persona_revision": run.get("persona_revision", 0),
        "action": action,
        "key": key,
        "request_id": request_id,
        "operation": operation,
        "turn": run["nodes"][parent]["turn"] + 1 if parent else 0,
    }
    run["head"] = uid


def recorded(run: Record, operation: str, action: str, choice: str) -> str | None:
    """Only an identical move from this exact snapshot can reuse its result."""
    for node in reversed(run["nodes"].values()):
        if node["parent"] != run["head"] or node.get("operation", "act") != operation:
            continue
        if run["mode"] == "open":
            # Only the resolved text, not the suggested choice id, enters direct().
            if node.get("persona_revision", 0) != run.get("persona_revision", 0):
                continue
            if node.get("inbox_cursor", 0) != len(run["nodes"][run["head"]].get("inbox", [])):
                continue
            if node["action"] == action:
                return node["id"]
        elif node["key"] == choice:
            return node["id"]
    return None


def harbor_source(strict: bool) -> Record:
    return {
        "book": H["book"],
        "chapter": H["chapter"],
        "role": H["role"],
        "goal": H["goal"],
        "text": H["source"],
        "strict": strict,
        "sample": True,
    }


def options(path: list[str], facts: list[str], strict: bool) -> list[Record]:
    step = len(path)
    if step >= len(H["rounds"]):
        return []
    available = H["rounds"][step]
    keys = available[path[-1]] if isinstance(available, dict) else available
    result = []
    for key in keys:
        spec = H["actions"][key]
        needs = spec.get("need", []) + (spec.get("strictNeed", []) if strict else [])
        missing = set(needs).difference(facts)
        hint = "还不知道灯号" if "code" in missing else "老周尚未核准" if missing else spec["hint"]
        result.append(
            {
                "id": key,
                "title": "改用西堤的灯号" if "code" in missing else spec["title"],
                "hint": hint,
                "locked": bool(missing),
                "icon": spec["icon"],
            }
        )
    return result


def harbor_scene(path: list[str], strict: bool) -> Record:
    facts = ["clock"]
    text = H["source"].split("\n\n")[-1] + "\n\n" + "\n\n".join(H["opening"])
    dispatch = ending = reason = outcome = ""
    task = H["returnEvent"]
    for i, key in enumerate(path):
        if not any(o["id"] == key and not o["locked"] for o in options(path[:i], facts, strict)):
            raise InvalidAction("当前场景无法执行这个行动")
        spec = H["actions"][key]
        text = spec.get("text", "")
        facts.extend(spec.get("give", []))
        dispatch = ""
        if i >= task["delay"] and path[i - task["delay"]] == task["after"]:
            facts = [f for f in facts if f not in task["take"]] + task["give"]
            dispatch = task["text"]
        for route in spec.get("outcomes", []):
            if set(route["if"]).issubset(facts):
                outcome = route["end"]
                end = H["ends"][outcome]
                ending, reason, text = end["name"], end["why"], "\n\n".join(end["body"])
                if "signed" in facts and key != "west":
                    reason += " 你署过名，天亮后还要接受问询。"
                if "air" in facts and key != "west":
                    reason += " 孩子听见了广播，离开了值班室。"
                break
    clues = []
    for f in reversed(facts):
        title, detail, who = H["facts"][f]
        if f == "code":
            if "air" in facts or "signed" in facts:
                who = "全港听见了灯号"
            elif "wire" in facts:
                who = "你、老周和孩子"
        if f == "signed" and outcome == "witness":
            detail = "你以自己的名义担保灯号，已经签过笔录。"
        if f == "promise" and "air" in facts:
            who = "约定已打破"
        if f == "letter":
            if "notice" in facts:
                who = "内容已广播"
            elif "inspect" in path:
                who = "已向老周核实"
            if "verified" in facts:
                detail = detail.replace("尚待核实", "测距结果与通报一致")
        clues.append({"title": title, "detail": detail, "who": who})
    child = "她希望你替她保密。"
    keeper = "他在守着电台等你的决定。"
    if "promise" in facts:
        child = "她愿意把母亲的灯号交给你。"
    if "air" in facts:
        child = "她已经离开了值班室。" if ending else "她听到公频里的声音，松开了手。"
    if "task" in facts:
        keeper = "他在海上，等你再行动一次就会回电。"
    if "verified" in facts:
        keeper = "他确认西堤可用。"
    if outcome in {"home", "witness"}:
        child = "她和母亲在西堤团聚，守住了你们之间的秘密。"
    if outcome == "witness":
        keeper = "天已亮，他收到了你签字的笔录。"
    elif outcome == "rescue":
        keeper = "他报出的坐标帮救援艇接到了船。"
    return {
        "text": text,
        "location": H["place"],
        "time": "翌日清晨" if outcome == "witness" else H["clock"][len(path)],
        "prompt": "" if ending else H["prompts"][len(path)],
        "choices": options(path, facts, strict),
        "ending": ending,
        "reason": reason,
        "dispatch": dispatch,
        "clues": clues,
        "facts": facts,
        "people": [{"name": "孩子", "status": child}, {"name": "老周", "status": keeper}],
    }


def harbor_hearing(path: list[Record]) -> str:
    """Testimony is derived from the radio channel, never from the private narration."""
    facts = path[-1]["facts"]
    if "air" in facts:
        evidence = "公频里人人都听见了。林遥说，孩子在她的值班室。灯号是三短一长。"
    elif "signed" in facts:
        evidence = "听见了，三短一长。报信人林遥。她报了两遍自己的名字，没提过旁人。"
    elif "wire" in facts:
        evidence = "三短一长。这四个字是她单线告诉我的。谁先告诉她的，我不知道。"
    elif "notice" in facts:
        evidence = "公频里念过东标偏移的通报，可她没念落款的日子。"
    elif path[1]["key"] == "send":
        evidence = "浮标是我出港量的。我回电时说过，签字算我一份。"
    elif "verified" in facts:
        evidence = "林遥在单线里念过坐标，测距我复核过。东标确实偏了六十米。"
    else:
        evidence = "她没在电台里说过消息是从哪儿来的。我只能为自己听到的事签字。"
    return f"次日上午，港务处问询室。老周把录音机按停了。\n\n“{evidence}”"


def switch_or_clip(run: Record, operation: str, node_id: str) -> None:
    if node_id not in run["nodes"]:
        raise InvalidAction("找不到这一步")
    if operation == "resume":
        run["head"] = node_id
    elif operation == "clip" and node_id not in run["clips"]:
        run["clips"].append(node_id)
    elif operation == "unclip" and node_id in run["clips"]:
        run["clips"].remove(node_id)


def history(run: Record) -> list[Record]:
    return [
        {k: n[k] for k in ("id", "parent", "turn", "action", "ending", "key", "time", "location")}
        for n in run["nodes"].values()
    ]


def storyline(run: Record) -> Record:
    """An act connects to the precise ending it was created from, even after a rewind."""
    prior = run["source"].get("prior") or {}
    return {
        "id": run["id"],
        "version": run["version"],
        "act": run["source"].get("act", 1),
        "origin": prior.get("node", ""),
        "history": history(run),
    }


def present(run: Record) -> Record:
    """Return only the selected timeline, not the rules, hidden outcomes or prompts."""
    path = ancestry(run)
    scene = deepcopy({k: v for k, v in path[-1].items() if k not in ("inbox", "inbox_cursor", "persona_revision")})
    if run["mode"] != "open":
        # Resolve controls for old snapshots too. Keep the authored/model prose verbatim.
        keys = [node["key"] for node in path[1:]]
        scene["choices"] = options(keys, scene["facts"], run["source"]["strict"])
        if scene["ending"]:
            scene["outcome"] = next(
                (key for key, end in H["ends"].items() if end["name"] == scene["ending"]), ""
            )
    elif (board := scene.get("board")) and board["meters"]:
        for c in scene["choices"]:
            # Preview the same boundary check as a committed move, including simultaneous loss.
            c["outcome"] = settle(board, c["delta"], {})["result"]
    # Snapshots keep newest evidence first for the context budget. Read notes chronologically.
    scene.setdefault("clues", []).reverse()
    scene.pop("operation", None)
    scene.pop("facts", None)
    scene.pop("request_id", None)
    scene.pop("backstage", None)
    scene.pop("trace", None)
    scene.pop("spec", None)
    scene.pop("audience", None)
    scene.pop("effects", None)
    if run["mode"] == "open":
        journey = Journey(run["source"], path)
        scene["journey"] = journey.public()
        if scene.get("board"):
            scene["board"] = journey.align_board(scene["board"])
    source = dict(run["source"])
    if prior := source.get("prior"):
        source["prior"] = {k: prior[k] for k in ("id", "ending", "node")}
    return {
        **{k: run[k] for k in ("id", "version", "mode", "limit", "tokens")},
        "source": source,
        "scene": scene,
        "replays": [
            choice["id"]
            for choice in scene["choices"]
            if not choice["locked"] and recorded(run, "act", choice["title"], choice["id"])
        ],
        "path": [n["id"] for n in path],
        "history": history(run),
        "clips": [
            {k: run["nodes"][i][k] for k in ("id", "action", "turn", "text", "ending", "dispatch")}
            for i in run["clips"]
        ],
    }
