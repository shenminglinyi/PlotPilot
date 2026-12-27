"""从共享内存聚合剧情时间线和存档。"""
from typing import List, Optional

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from application.codex.chronicles_service import build_chronicles_rows, timeline_notes_from_bible

router = APIRouter(prefix="/novels", tags=["chronicles"])


class StoryEventItem(BaseModel):
    note_id: str
    time: str
    title: str
    description: str
    source_chapter: Optional[int] = None


class SnapshotItem(BaseModel):
    id: str
    kind: str = Field(..., description="AUTO / MANUAL")
    name: str
    branch_name: str = "main"
    created_at: Optional[str] = None
    description: Optional[str] = None
    anchor_chapter: Optional[int] = None


class ChronicleRow(BaseModel):
    chapter_index: int
    story_events: List[StoryEventItem] = Field(default_factory=list)
    snapshots: List[SnapshotItem] = Field(default_factory=list)


class ChroniclesResponse(BaseModel):
    rows: List[ChronicleRow]
    max_chapter_in_book: int
    note: str = (
        "剧情节点来自共享内存（Bible.timeline_notes）；快照来自共享内存。"
        "chapter_index 由「第N章」文案或快照内章节指针推断。"
    )


@router.get("/{novel_id}/chronicles", response_model=ChroniclesResponse)
async def get_chronicles(novel_id: str) -> ChroniclesResponse:
    """读取实时编年史，按章节聚合时间线与快照。"""
    from application.engine.services.query_service import get_query_service

    query = get_query_service()

    # 检查小说是否存在
    novel_status = query.get_novel_status(novel_id)
    if novel_status is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Novel not found")

    # 从共享内存获取原始数据（全部走内存，零 DB IO）
    bible = query.get_bible(novel_id) or {}
    snapshots_raw = query.get_snapshots(novel_id) or []
    chapters = query.get_chapters(novel_id)

    id_to_number = {
        chapter["id"]: chapter["number"]
        for chapter in chapters if chapter.get("id") and chapter.get("number")
    }
    rows = build_chronicles_rows(timeline_notes_from_bible(bible), snapshots_raw, id_to_number)
    return ChroniclesResponse(
        rows=[ChronicleRow.model_validate(row) for row in rows],
        max_chapter_in_book=max((c.get("number", 0) for c in chapters), default=1),
    )
