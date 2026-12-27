"""叙事契约文本：向导与 Bible 中「长期约束」的统一格式化。

供 ContextBudgetAllocator、DAG ctx_blueprint 等复用，避免各处重复拼接。"""
from __future__ import annotations

from domain.bible.entities.style_note import effective_style_notes
from typing import Dict, List, Optional

from domain.bible.entities.bible import Bible
from domain.worldbuilding.worldbuilding import Worldbuilding
from application.world.worldbuilding_merge import (
    WORLD_BUILDING_DIMENSION_KEYS,
    WORLD_BUILDING_FIELD_KEYS_BY_DIMENSION,
    worldbuilding_slices_nonempty,
)
from application.world.worldbuilding_schema import WORLDBUILDING_DIMENSION_DEFS


_DIM_DISPLAY: Dict[str, str] = {
    dim_key: str(dim_cfg.get("label") or dim_key)
    for dim_key, dim_cfg in WORLDBUILDING_DIMENSION_DEFS.items()
}

_FIELD_LABELS: Dict[str, str] = {}
for _dim in WORLDBUILDING_DIMENSION_DEFS.values():
    for _key, _label in (_dim.get("fields") or {}).items():
        _FIELD_LABELS.setdefault(_key, str(_label).split("（", 1)[0])


def format_worldbuilding_slices_for_prompt(
    slices: Optional[Dict[str, Dict[str, str]]],
) -> str:
    """合并后的五维 dict → writer 基础字段顺序的紧凑正文。"""
    if not slices or not worldbuilding_slices_nonempty(slices):
        return ""

    lines: List[str] = ["【世界观五维（作者确认）】"]
    for dim in WORLD_BUILDING_DIMENSION_KEYS:
        blk = slices.get(dim) or {}
        items = [
            (k, _FIELD_LABELS.get(k, k), str(blk.get(k) or "").strip())
            for k in WORLD_BUILDING_FIELD_KEYS_BY_DIMENSION.get(dim, ())
            if str(blk.get(k) or "").strip()
        ]
        if not items:
            continue
        lines.append(f"▸ {_DIM_DISPLAY.get(dim, dim)}")
        for _key, label, val in items:
            lines.append(f"- {label}：{val}")

    if len(lines) <= 1:
        return ""
    return "\n".join(lines)


def build_worldbuilding_prompt_fields(
    *,
    bible: Optional[Bible] = None,
    worldbuilding: Optional[Worldbuilding] = None,
    worldbuilding_slices: Optional[Dict[str, Dict[str, str]]] = None,
) -> Dict[str, str]:
    """将世界观切片展开为全量块与独立维度字段。"""
    if worldbuilding_slices is None:
        from application.world.services.narrative_contract_loader import load_merged_worldbuilding_slices

        worldbuilding_slices = load_merged_worldbuilding_slices(
            bible=bible,
            worldbuilding=worldbuilding,
        )

    full_text = format_worldbuilding_slices_for_prompt(worldbuilding_slices)
    fields: Dict[str, str] = {
        "worldbuilding_full": full_text,
    }
    for dim in WORLD_BUILDING_DIMENSION_KEYS:
        fields[dim] = format_worldbuilding_slices_for_prompt({dim: (worldbuilding_slices or {}).get(dim) or {}})
    return fields


def format_worldbuilding_for_prompt(wb: Optional[Worldbuilding]) -> str:
    """将 worldbuilding 表实体转为紧凑正文（仅非空字段）。"""
    if wb is None:
        return ""

    lines: List[str] = ["【世界观五维（作者确认）】"]
    empty = True
    for dim in WORLD_BUILDING_DIMENSION_KEYS:
        block: List[str] = []
        for attr in WORLD_BUILDING_FIELD_KEYS_BY_DIMENSION.get(dim, ()):
            val = (getattr(wb, attr, None) or "").strip()
            if val:
                block.append(f"- {_FIELD_LABELS.get(attr, attr)}：{val}")
        if block:
            lines.append(f"▸ {_DIM_DISPLAY.get(dim, dim)}")
            lines.extend(block)
            empty = False

    if empty:
        return ""
    return "\n".join(lines)


def format_style_notes_for_prompt(bible: Optional[Bible]) -> str:
    """Bible 文风/惯例类 style_notes。"""
    if bible is None:
        return ""
    notes = getattr(bible, "style_notes", None) or []
    if not notes:
        return ""

    lines: List[str] = ["【文风与叙述公约】"]
    for sn in effective_style_notes(notes):
        cat = (getattr(sn, "category", None) or "").strip()
        content = (getattr(sn, "content", None) or "").strip()
        if not content:
            continue
        if cat:
            lines.append(f"- [{cat}] {content}")
        else:
            lines.append(f"- {content}")

    if len(lines) <= 1:
        return ""
    return "\n".join(lines)


def format_world_setting_rules_for_prompt(bible: Optional[Bible]) -> str:
    """Bible 中 setting_type=rule 的条目（补充五维表之外的硬规则）。"""
    if bible is None:
        return ""
    settings = getattr(bible, "world_settings", None) or []
    rules = [s for s in settings if getattr(s, "setting_type", "") == "rule"]
    if not rules:
        return ""

    lines: List[str] = ["【世界规则条目（Bible）】"]
    for s in rules:
        name = (getattr(s, "name", None) or "").strip()
        desc = (getattr(s, "description", None) or "").strip()
        if not name and not desc:
            continue
        if name and desc:
            lines.append(f"- {name}：{desc}")
        elif name:
            lines.append(f"- {name}")
        else:
            lines.append(f"- {desc}")

    if len(lines) <= 1:
        return ""
    return "\n".join(lines)


def build_narrative_contract_block(
    *,
    bible: Optional[Bible],
    worldbuilding: Optional[Worldbuilding] = None,
    worldbuilding_slices: Optional[Dict[str, Dict[str, str]]] = None,
) -> str:
    """合并：文风公约 → 五维世界观 → Bible 规则条目。空段自动省略。"""
    parts: List[str] = []
    style = format_style_notes_for_prompt(bible)
    if style:
        parts.append(style)
    if worldbuilding_slices is not None:
        wb_text = format_worldbuilding_slices_for_prompt(worldbuilding_slices)
    else:
        wb_text = format_worldbuilding_for_prompt(worldbuilding)
    if wb_text:
        parts.append(wb_text)
    rules = format_world_setting_rules_for_prompt(bible)
    if rules:
        parts.append(rules)

    if not parts:
        return ""
    return "\n\n".join(parts)


def build_ctx_blueprint_outputs(
    *,
    bible: Optional[Bible],
    worldbuilding: Optional[Worldbuilding] = None,
    worldbuilding_slices: Optional[Dict[str, Dict[str, str]]] = None,
) -> Dict[str, str]:
    """ctx_blueprint 节点三路输出：规则摘要 / 禁忌 / 氛围感。"""
    if worldbuilding_slices is None and (bible is not None or worldbuilding is not None):
        from application.world.services.narrative_contract_loader import load_merged_worldbuilding_slices

        worldbuilding_slices = load_merged_worldbuilding_slices(
            bible=bible, worldbuilding=worldbuilding
        )

    world_rules = ""
    if bible:
        world_rules = format_world_setting_rules_for_prompt(bible)
    wb_for_rules = format_worldbuilding_slices_for_prompt(worldbuilding_slices)
    if not wb_for_rules:
        wb_for_rules = format_worldbuilding_for_prompt(worldbuilding)
    if wb_for_rules:
        world_rules = f"{wb_for_rules}\n\n{world_rules}".strip() if world_rules else wb_for_rules

    taboos = ""
    culture = (worldbuilding_slices or {}).get("culture") or {}
    t = (culture.get("taboos") or "").strip()
    if not t and worldbuilding is not None:
        t = (worldbuilding.taboos or "").strip()
    if t:
        taboos = f"【文化禁忌】\n{t}"

    atmosphere = format_style_notes_for_prompt(bible)

    return {
        "world_rules": world_rules,
        "taboos": taboos,
        "atmosphere": atmosphere,
    }
