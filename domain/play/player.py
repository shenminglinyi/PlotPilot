"""The player owns their identity. Only committed scenes can change their attributes."""

from .runtime import Record

BASE = {"精力": 80, "专注": 65, "胆识": 50}


def identity(source: Record, *, public: bool = False) -> Record:
    """Keep images out of prompts and personal history out of other characters' minds."""
    profile = source.get("player", {})
    fields = {"name": "称呼", "gender": "性别", "age": "年龄", "traits": "性格与特长"}
    if not public:
        fields["background"] = "个人经历"
    return {"身份": source["role"], **{label: profile[k] for k, label in fields.items() if profile.get(k)}}


def speaker_identity(source: Record) -> Record | str:
    return identity(source, public=True) if source.get("player") else source["role"]


def set_profile(source: Record, profile: Record) -> None:
    # Keep a single role field for the shelf, historical clients and generated scenes.
    source["role"] = profile["role"]
    source["player"] = {k: v for k, v in profile.items() if k != "role"}


def attribute_events(raw: object, text: str) -> list[Record]:
    if not isinstance(raw, list):
        return []
    accepted = {}
    for row in raw[:6]:
        if not isinstance(row, dict):
            continue
        name, delta, quote = (row.get(k) for k in ("name", "delta", "quote"))
        if (
            not isinstance(name, str)
            or name not in BASE
            or type(delta) is not int
            or not 1 <= abs(delta) <= 15
        ):
            continue
        if isinstance(quote, str) and 4 <= len(quote) <= 120 and quote in text:
            accepted.setdefault(name, {"name": name, "delta": delta, "quote": quote})
    return list(accepted.values())


class Player:
    def __init__(self, carried: Record):
        self.stats = {name: {"name": name, "value": value} for name, value in BASE.items()}
        for stat in carried.get("attributes", []):
            self.stats[stat["name"]] = dict(stat)

    def apply(self, events: list[Record], act: int, turn: int) -> list[str]:
        news = []
        for event in events:
            stat = self.stats[event["name"]]
            value = max(0, min(100, stat["value"] + event["delta"]))
            if change := value - stat["value"]:
                stat.update(value=value, change=change, reason=event["quote"], act=act, turn=turn)
                news.append(f"{stat['name']} {change:+}")
        return news

    def context(self) -> Record:
        return {name: stat["value"] for name, stat in self.stats.items()}

    def public(self) -> list[Record]:
        return list(self.stats.values())
