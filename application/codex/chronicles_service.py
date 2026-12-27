"""双螺旋编年史：按 chapter_index 拉链聚合剧情时间线与语义快照（BFF 聚合，底层表物理隔离）。"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

TimelineNote = Tuple[str, str, str, str]

_CHAPTER_IN_TEXT = re.compile(r"第\s*(\d+)\s*章")


def infer_chapter_from_texts(*parts: str) -> Optional[int]:
    for p in parts:
        if not p:
            continue
        m = _CHAPTER_IN_TEXT.search(p)
        if m:
            return int(m.group(1))
    return None


def anchor_chapter_from_pointers(
    pointer_ids: List[str],
    id_to_number: Dict[str, int],
) -> Optional[int]:
    return max((id_to_number[i] for i in pointer_ids if i in id_to_number), default=None)


def timeline_notes_from_bible(bible: dict) -> List[TimelineNote]:
    """共享内存中的旧版笔记使用 time、title，新版使用 time_point、event。"""
    notes = bible.get("timeline_notes") if isinstance(bible, dict) else None
    return [
        (
            note.get("id") or f"tn-{idx}",
            note.get("time_point") or note.get("time") or "",
            note.get("event") or note.get("title") or "",
            note.get("description") or "",
        )
        for idx, note in enumerate(notes or [])
        if isinstance(note, dict)
    ]


def build_chronicles_rows(
    timeline_notes: List[TimelineNote],
    snapshots: List[Dict[str, Any]],
    id_to_number: Dict[str, int],
) -> List[Dict[str, Any]]:
    """
    timeline_notes: list of (id, time_point, event, description)
    snapshots: rows with id, name, trigger_type, branch_name, created_at, description, chapter_pointers (list)
    """
    snap_fallback = max(1, max(id_to_number.values(), default=1))

    buckets: Dict[int, Dict[str, List]] = {}

    def ensure(ch: int) -> Dict[str, List]:
        if ch not in buckets:
            buckets[ch] = {"story_events": [], "snapshots": []}
        return buckets[ch]

    for idx, (nid, tp, ev, desc) in enumerate(timeline_notes):
        inferred = infer_chapter_from_texts(tp or "", ev or "", desc or "")
        ch = inferred if inferred is not None else idx + 1
        ch = max(1, ch)
        ensure(ch)["story_events"].append(
            {
                "note_id": nid,
                "time": (tp or "").strip() or "（未标注时间）",
                "title": (ev or "").strip(),
                "description": (desc or "").strip(),
                "source_chapter": inferred,
            }
        )

    for snap in snapshots:
        ptrs = snap.get("chapter_pointers") or []
        if not isinstance(ptrs, list):
            ptrs = []
        anchor = anchor_chapter_from_pointers([str(x) for x in ptrs], id_to_number)
        ch = anchor if anchor is not None else snap_fallback
        ch = max(1, ch)
        ensure(ch)["snapshots"].append(
            {
                "id": snap.get("id") or "",
                "kind": snap.get("trigger_type") or snap.get("kind") or "AUTO",
                "name": snap.get("name") or "",
                "branch_name": snap.get("branch_name") or "main",
                "created_at": snap.get("created_at"),
                "description": (snap.get("description") or "").strip() or None,
                "anchor_chapter": anchor,
            }
        )

    return [{"chapter_index": ch, **buckets[ch]} for ch in sorted(buckets)]
