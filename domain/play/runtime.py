"""Rules for a generated game. The model supplies data, never executable rules."""

from __future__ import annotations

from typing import Any

Record = dict[str, Any]


def attitude(trust: int) -> str:
    if trust < 20:
        return "敌视"
    if trust < 40:
        return "戒备"
    if trust < 60:
        return "观望"
    if trust < 80:
        return "信任"
    return "同盟"


def _bounded(value: int) -> int:
    return min(100, max(0, value))


def initial(spec: Record) -> Record:
    cast = spec["cast"]
    names = {c["name"] for c in cast}
    if len(names) != len(cast):
        raise ValueError("duplicate people")
    if spec.get("mode") == "story":
        for card in cast:
            if card.get("ties", {}).keys() - (names - {card["name"]}):
                raise ValueError("ties 的键只写其他 cast 人物原名，不能写本人或玩家")
        # Only information the player already knows belongs in the public snapshot.
        return {
            "background": spec["background"],
            "meters": [],
            "contacts": [{"name": c["name"], "relation": c["relation"]} for c in cast],
            "result": "",
        }
    meters = spec["meters"]
    if len({m["name"] for m in meters}) != 3:
        raise ValueError("duplicate meters")
    for i, meter in enumerate(meters):
        if (meter["at"] - meter["start"]) * (-1 if i == 1 else 1) < (30, 20, 5)[i]:
            raise ValueError("game starts too close to a threshold")
    return {
        "cycle": spec["cycle"],
        "background": spec.get("background", ""),
        "meters": [
            {"name": m["name"], "value": m["start"], "at": m["at"], "change": 0, "rule": rule}
            for m, rule in zip(meters, ("达成", "失守", "解锁"), strict=True)
        ],
        "contacts": [
            {"name": c["name"], "trust": c["trust"], "attitude": attitude(c["trust"]), "change": 0}
            for c in cast
        ],
        "opportunity": spec["bonus"]["name"],
        "unlocked": False,
        "used": False,
        "result": "",
    }


def changes(board: Record, proposed: Record) -> Record:
    """One arithmetic path for previews, custom moves and committed results."""
    values = {m["name"]: m["value"] for m in board["meters"]}
    if proposed.keys() - values.keys():
        raise ValueError("unknown meter")
    return {
        name: actual
        for name, delta in proposed.items()
        if (actual := _bounded(values[name] + delta) - values[name])
    }


def settle(board: Record, delta: Record, trust: Record, *, bonus: bool = False) -> Record:
    adjustment = changes(board, delta)
    if not board["meters"]:
        return board
    meters = [
        {**m, "value": m["value"] + adjustment.get(m["name"], 0), "change": adjustment.get(m["name"], 0)}
        for m in board["meters"]
    ]
    goal, risk, key = meters
    result = ""
    if risk["value"] <= risk["at"]:
        result = "loss"
    elif goal["value"] >= goal["at"]:
        result = "win"
    contacts = []
    for person in board["contacts"]:
        score = _bounded(person["trust"] + trust.get(person["name"], 0))
        contacts.append(
            {
                "name": person["name"],
                "trust": score,
                "attitude": attitude(score),
                "change": score - person["trust"],
            }
        )
    return {
        **board,
        "meters": meters,
        "contacts": contacts,
        "result": result,
        "unlocked": board["unlocked"] or key["value"] >= key["at"],
        "used": board["used"] or bonus,
    }


def opportunities(spec: Record, board: Record, events: list[Record]) -> list[Record]:
    """Flatten events for the shared choice/replay protocol. No model-owned identifiers."""
    result = []
    seen = set()
    bonus = spec.get("bonus")
    available = bool(bonus and board["unlocked"] and not board["used"])
    # A narrator may repeat a one-time offer as a regular event. Never
    # let it overwrite the engine reward or offer a second way to claim it.
    events = [
        e
        for e in events
        if not bonus
        or (e["name"] != bonus["name"] and all(a["title"] != bonus["title"] for a in e["actions"]))
    ]
    if not events:
        raise ValueError("missing distinct events")
    if available:
        goal, risk, _ = board["meters"]
        reward = {goal["name"]: 20, risk["name"]: 10}
        events = [{**bonus, "actions": [{"title": bonus["title"], "delta": reward}]}] + events
    for index, event in enumerate(events):
        if event["name"] in seen:
            raise ValueError("repeated event")
        seen.add(event["name"])
        for action in event["actions"]:
            delta = changes(board, action["delta"])
            if (board["meters"] and not delta) or any(c["title"] == action["title"] for c in result):
                raise ValueError("empty effect or duplicate move")
            result.append(
                {
                    "id": str(len(result)),
                    "event": event["name"],
                    "hint": event["hook"],
                    "title": action["title"],
                    "delta": delta,
                    "bonus": available and index == 0,
                    "locked": False,
                    "icon": "",
                }
            )
    return result


def game_context(spec: Record, previous: Record, action: str, selected: Record | None) -> Record:
    board = previous["board"]
    offers = {c["event"]: c["hint"] for c in previous["choices"]}
    current = (
        selected["event"]
        if selected
        else next((name for name in offers if action.startswith(f"【{name}】")), "")
    )
    focus = " ".join((action, current, offers.get(current, ""), previous["text"], previous["location"]))
    contacts = {person["name"]: person for person in board["contacts"]}
    material = {
        "开场时你已知": spec.get("background", ""),
        "玩家期待的体验": spec.get("experience", ""),
        "角色底色与当前态度": [{**card, **contacts.get(card["name"], {})} for card in spec["cast"]],
        "触及的世界规则": {
            key: value for key, value in (spec.get("world", {}) | spec["lore"]).items() if key in focus
        },
        "本次事件": {current: offers[current]} if current else "玩家自由行动，以本次尝试为准",
        "其余动向": {k: v for k, v in offers.items() if k != current and k != board.get("opportunity")},
    }
    if not board["meters"]:
        if len(offers) == 1:
            material.pop("其余动向")
        return material
    material["周期单位"] = spec["cycle"]
    material["局势"] = board["meters"]
    if selected:
        projected = settle(board, selected["delta"], {}, bonus=selected["bonus"])
        material["已结算，严格演绎"] = selected["delta"]
        material["结算后局势"] = {m["name"]: m["value"] for m in projected["meters"]}
        if projected["result"]:
            material["确定结局"] = spec[projected["result"]]
    else:
        material["本回需结算"] = [m["name"] for m in board["meters"]]
    return material
