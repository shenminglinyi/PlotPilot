"""Model-selected portrait IDs are story facts. Local artwork overrides never enter this module."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .runtime import Record

_FILE = Path(__file__).resolve().parents[2] / "shared" / "play" / "portraits.json"
CATALOG = {row["id"]: row for row in json.loads(_FILE.read_text(encoding="utf-8"))}


def _catalog_text() -> str:
    """Group shared tags once. The model sees metadata, never URLs or image bytes."""
    groups: dict[str, list[str]] = {}
    for key, row in CATALOG.items():
        group = " ".join(row[k] for k in ("theme", "gender", "age"))
        words = " ".join([row["title"], *row["tags"]])
        groups.setdefault(group, []).append(f"{key}={words}")
    return "\n".join(f"{label}｜{'；'.join(entries)}" for label, entries in groups.items())


CATALOG_TEXT = _catalog_text()


def saved_portraits(raw: object) -> dict[str, str]:
    # Older saves contain approximate tag strings, which are not a model choice.
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items() if isinstance(v, str) and v in CATALOG}


class PortraitMismatch(ValueError):
    """Invalid or missing model choice. The narrator can repair the same beat."""


def _age_group(label: str) -> str:
    if re.fullmatch(r"\d{1,3}岁?", label):
        years = int(label.removesuffix("岁"))
        for cutoff, group in ((13, "儿童"), (18, "少年"), (40, "青年"), (60, "中年")):
            if years < cutoff:
                return group
        return "老年"
    return label if label in {"儿童", "少年", "青年", "中年", "老年", "无龄"} else ""


def _check(name: str, identity: str, selection: object, profile: Record) -> str:
    """Validate the model's explicit selection. Never substitute a different face."""
    if not isinstance(selection, dict):
        raise PortraitMismatch(f"{name}缺少头像，请填写 portrait 的 gender、age、id")
    key = selection.get("id")
    row = CATALOG.get(key) if isinstance(key, str) else None
    if not row:
        raise PortraitMismatch(f"{name}的头像编号不存在，请从头像库选择原始 id")
    gender, age = row["gender"], row["age"]
    if selection.get("gender") != gender or selection.get("age") != age:
        raise PortraitMismatch(f"{name}的头像 {key} 属于{gender} {age}，请保留人物性别年龄，改选同标签编号")
    # Only explicit labels can veto a choice. Never infer gender from a name or occupation.
    label = re.split(r"[，、,·（(]", identity, maxsplit=1)[0].rsplit("的", 1)[-1].strip()
    declared = re.match(
        r"^(?:一名|一位)?(?P<age>\d{1,3}岁|中年|老年|年轻|年迈)?(?P<gender>男|女)(?!装|校|团|队)",
        label,
    )
    expected_gender = profile.get("gender", "").removesuffix("性")
    if expected_gender not in {"男", "女", "机械", "异族"}:
        expected_gender = declared["gender"] if declared else ""
    expected_age = _age_group(profile.get("age", ""))
    if not expected_age and declared:
        expected_age = _age_group(declared["age"] or "")
    if expected_gender and expected_gender != gender:
        raise PortraitMismatch(f"{name}的头像必须符合人设性别「{expected_gender}」")
    if expected_age and expected_age != age:
        raise PortraitMismatch(f"{name}的头像必须符合人设年龄段「{expected_age}」")
    return key


def match_cast(
    data: Record,
    *,
    opening: bool,
    existing: dict[str, str],
    pending: dict[str, str],
    player: Record,
) -> dict[str, str]:
    """Read the inline selections after validating the beat; discard unrequested names."""
    requests = dict(pending)
    picks = data.get("portraits")
    chosen = dict(picks) if isinstance(picks, dict) else {}
    if opening and not player.get("portrait"):
        requests["我"] = data["role"]
    if "player_portrait" in data:
        chosen["我"] = data["player_portrait"]
    cards = data["spec"]["cast"] if opening else []
    for person in [*cards, *data.get("people", [])]:
        name = person["name"].strip()
        if name == "我" or name in existing:
            continue
        identity = person.get("relation") or person.get("identity")
        requests.setdefault(name, identity if isinstance(identity, str) else "")
        if person.get("portrait") and name not in chosen:
            chosen[name] = person["portrait"]
    return {
        name: _check(name, identity, chosen.get(name), player if name == "我" else {})
        for name, identity in requests.items()
        if name not in existing
    }
