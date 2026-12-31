"""Autopilot recovery decision service.

The API expresses intent to run/stop. This service decides the stable runtime
entry point from persisted domain state.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Optional

from domain.novel.entities.novel import NovelStage

logger = logging.getLogger(__name__)


RETRYABLE_STAGES = {
    NovelStage.MACRO_PLANNING.value,
    NovelStage.ACT_PLANNING.value,
    NovelStage.WRITING.value,
    NovelStage.AUDITING.value,
}


@dataclass(frozen=True)
class AutopilotRecoveryDecision:
    novel_id: str
    next_stage: str
    chapter_number: Optional[int] = None
    discard_transient_generation: bool = False
    discard_transient_invocations: bool = False
    clear_stop_signal: bool = True
    clear_pending_invocation: bool = False
    preserve_review_gate: bool = False
    story_pipeline_mode: bool = True
    reason: str = ""


class AutopilotRecoveryPolicy:
    def __init__(
        self,
        db: Any = None,
        *,
        workspace: Any = None,
        story_pipeline_writing_enabled: Optional[bool] = None,
    ) -> None:
        self._database = db
        self._workspace = workspace
        self._story_pipeline_writing_enabled = story_pipeline_writing_enabled

    def decide_on_start(self, novel_id: str) -> AutopilotRecoveryDecision:
        row = self._fetch_novel(str(novel_id))
        if row is None:
            raise ValueError("novel_not_found")
        return self._decide_from_row(row, for_start=True)

    def decide_on_daemon_tick(self, novel: Any) -> AutopilotRecoveryDecision:
        novel_id = novel.novel_id.value if hasattr(getattr(novel, "novel_id", None), "value") else str(getattr(novel, "novel_id", ""))
        row = self._fetch_novel(novel_id)
        if row is None:
            current_stage = getattr(novel, "current_stage", NovelStage.MACRO_PLANNING)
            current_stage = current_stage.value if hasattr(current_stage, "value") else str(current_stage)
            return AutopilotRecoveryDecision(
                novel_id=novel_id,
                next_stage=current_stage or NovelStage.MACRO_PLANNING.value,
                clear_stop_signal=False,
                reason="novel_state_unavailable",
            )
        return self._decide_from_row(row, for_start=False)

    def apply_transient_cleanup(self, decision: AutopilotRecoveryDecision) -> None:
        if decision.discard_transient_generation and decision.chapter_number:
            if self._workspace is not None:
                self._workspace.discard(decision.novel_id, decision.chapter_number)
            self._archive_legacy_draft(decision.novel_id, decision.chapter_number)
            self._discard_transient_chapter_preplan(decision.novel_id, decision.chapter_number)
        if decision.discard_transient_invocations:
            self._discard_transient_invocations(decision)
        if decision.clear_pending_invocation:
            self._cancel_retryable_pending_invocations(decision.novel_id)

    def _decide_from_row(self, row: dict[str, Any], *, for_start: bool) -> AutopilotRecoveryDecision:
        novel_id = str(row["id"])
        stage = str(row.get("current_stage") or NovelStage.MACRO_PLANNING.value)
        autopilot_stopped = str(row.get("autopilot_status") or "").strip().lower() == "stopped"
        if stage == NovelStage.PLANNING.value:
            stage = NovelStage.MACRO_PLANNING.value
        if row.get("pending_audit_chapter_number") and (
            stage == NovelStage.WRITING.value
            or (for_start and autopilot_stopped and stage == NovelStage.PAUSED_FOR_REVIEW.value)
        ):
            stage = NovelStage.AUDITING.value

        pending = self._find_pending_invocation(novel_id)
        if stage == NovelStage.PAUSED_FOR_REVIEW.value:
            if for_start and autopilot_stopped:
                next_stage = self._retry_stage_after_interrupted_review(novel_id)
                chapter_number = self._current_chapter_number(novel_id)
                story_pipeline = self._is_story_pipeline_writing_enabled()
                return AutopilotRecoveryDecision(
                    novel_id=novel_id,
                    next_stage=next_stage,
                    chapter_number=chapter_number,
                    discard_transient_generation=story_pipeline
                    and next_stage == NovelStage.WRITING.value
                    and chapter_number is not None,
                    discard_transient_invocations=True,
                    clear_stop_signal=True,
                    clear_pending_invocation=True,
                    preserve_review_gate=False,
                    story_pipeline_mode=story_pipeline,
                    reason="discard_interrupted_review_gate",
                )
            return AutopilotRecoveryDecision(
                novel_id=novel_id,
                next_stage=stage,
                chapter_number=self._current_chapter_number(novel_id),
                clear_stop_signal=True,
                clear_pending_invocation=False,
                preserve_review_gate=True,
                story_pipeline_mode=self._is_story_pipeline_writing_enabled(),
                reason="paused_for_review_preserved",
            )

        if stage == NovelStage.COMPLETED.value:
            return AutopilotRecoveryDecision(
                novel_id=novel_id,
                next_stage=stage,
                clear_stop_signal=False,
                story_pipeline_mode=self._is_story_pipeline_writing_enabled(),
                reason="completed",
            )

        if stage == NovelStage.AUDITING.value:
            chapter_number = row.get("pending_audit_chapter_number") or self._latest_completed_chapter_number(novel_id)
            if chapter_number is not None:
                return AutopilotRecoveryDecision(
                    novel_id=novel_id,
                    next_stage=NovelStage.AUDITING.value,
                    chapter_number=chapter_number,
                    clear_stop_signal=True,
                    clear_pending_invocation=self._is_retryable_pending(pending),
                    story_pipeline_mode=self._is_story_pipeline_writing_enabled(),
                    reason="completed_chapter_reaudit",
                )
            stage = NovelStage.WRITING.value

        if stage == NovelStage.WRITING.value:
            chapter_number = self._current_uncompleted_chapter_number(novel_id)
            story_pipeline = self._is_story_pipeline_writing_enabled()
            if (
                not (for_start and autopilot_stopped)
                and story_pipeline
                and chapter_number is not None
                and self._has_committed_story_pipeline_prose(
                    novel_id,
                    chapter_number,
                    run_epoch=row.get("autopilot_run_epoch"),
                )
            ):
                return AutopilotRecoveryDecision(
                    novel_id=novel_id,
                    next_stage=NovelStage.WRITING.value,
                    chapter_number=chapter_number,
                    discard_transient_generation=False,
                    discard_transient_invocations=False,
                    clear_stop_signal=True,
                    clear_pending_invocation=False,
                    story_pipeline_mode=story_pipeline,
                    reason="resume_committed_story_pipeline_prose",
                )
            return AutopilotRecoveryDecision(
                novel_id=novel_id,
                next_stage=NovelStage.WRITING.value,
                chapter_number=chapter_number,
                discard_transient_generation=story_pipeline and chapter_number is not None,
                discard_transient_invocations=for_start and autopilot_stopped and story_pipeline and chapter_number is not None,
                clear_stop_signal=True,
                clear_pending_invocation=self._is_retryable_pending(pending),
                story_pipeline_mode=story_pipeline,
                reason="retry_writing_step" if story_pipeline else "resume_legacy_writing",
            )

        if stage == NovelStage.ACT_PLANNING.value:
            return AutopilotRecoveryDecision(
                novel_id=novel_id,
                next_stage=NovelStage.ACT_PLANNING.value,
                chapter_number=self._current_chapter_number(novel_id),
                discard_transient_invocations=for_start and autopilot_stopped,
                clear_stop_signal=True,
                clear_pending_invocation=self._is_retryable_pending(pending),
                story_pipeline_mode=self._is_story_pipeline_writing_enabled(),
                reason="retry_act_planning",
            )

        return AutopilotRecoveryDecision(
            novel_id=novel_id,
            next_stage=NovelStage.MACRO_PLANNING.value,
            chapter_number=self._current_chapter_number(novel_id),
            discard_transient_invocations=for_start and autopilot_stopped,
            clear_stop_signal=True,
            clear_pending_invocation=self._is_retryable_pending(pending),
            story_pipeline_mode=self._is_story_pipeline_writing_enabled(),
            reason="retry_macro_planning",
        )

    def _retry_stage_after_interrupted_review(self, novel_id: str) -> str:
        latest = self._find_latest_autopilot_invocation(novel_id)
        operation = str((latest or {}).get("operation") or "")
        if operation in {"autopilot.chapter.prose", "autopilot.prose.from_script", "autopilot.outline.partition"}:
            return NovelStage.WRITING.value
        if operation == "autopilot.act.plan":
            return NovelStage.ACT_PLANNING.value
        if operation == "autopilot.macro.plan":
            if self._macro_structure_exists(novel_id):
                return NovelStage.ACT_PLANNING.value
            return NovelStage.MACRO_PLANNING.value
        if self._current_uncompleted_chapter_number(novel_id) is not None and self._macro_structure_exists(novel_id):
            return NovelStage.WRITING.value
        if self._macro_structure_exists(novel_id):
            return NovelStage.ACT_PLANNING.value
        return NovelStage.MACRO_PLANNING.value

    def _is_story_pipeline_writing_enabled(self) -> bool:
        if self._story_pipeline_writing_enabled is not None:
            return bool(self._story_pipeline_writing_enabled)
        try:
            from infrastructure.engine.story_pipeline_environment import StoryPipelineEnvironmentSettings

            return StoryPipelineEnvironmentSettings.from_env().mode in {"writing", "full"}
        except Exception:
            return True

    def _get_db(self) -> Any:
        if self._database is None:
            from application.paths import get_db_path
            from infrastructure.persistence.database.connection import get_database

            self._database = get_database(get_db_path())
        return self._database

    def _fetch_novel(self, novel_id: str) -> Optional[dict[str, Any]]:
        row = self._get_db().fetch_one("SELECT * FROM novels WHERE id = ?", (novel_id,))
        return dict(row) if row else None

    def _latest_completed_chapter_number(self, novel_id: str) -> Optional[int]:
        row = self._get_db().fetch_one(
            "SELECT MAX(number) AS n FROM chapters WHERE novel_id = ? AND status = 'completed'",
            (novel_id,),
        )
        return int(row["n"]) if row and row.get("n") is not None else None

    def _current_uncompleted_chapter_number(self, novel_id: str) -> Optional[int]:
        row = self._get_db().fetch_one(
            """
            SELECT number FROM chapters
            WHERE novel_id = ? AND status != 'completed'
            ORDER BY number ASC LIMIT 1
            """,
            (novel_id,),
        )
        if row and row.get("number") is not None:
            return int(row["number"])
        row = self._get_db().fetch_one(
            """
            SELECT sn.number
            FROM story_nodes sn
            LEFT JOIN chapters c ON c.novel_id = sn.novel_id AND c.number = sn.number
            WHERE sn.novel_id = ? AND sn.node_type = 'chapter'
              AND COALESCE(c.status, 'draft') != 'completed'
            ORDER BY sn.number ASC LIMIT 1
            """,
            (novel_id,),
        )
        if row and row.get("number") is not None:
            return int(row["number"])
        completed = self._latest_completed_chapter_number(novel_id)
        return (completed + 1) if completed is not None else None

    def _current_chapter_number(self, novel_id: str) -> Optional[int]:
        return self._current_uncompleted_chapter_number(novel_id) or self._latest_completed_chapter_number(novel_id)

    def _macro_structure_exists(self, novel_id: str) -> bool:
        try:
            row = self._get_db().fetch_one(
                """
                SELECT 1 AS present
                FROM story_nodes
                WHERE novel_id = ? AND node_type = 'volume'
                LIMIT 1
                """,
                (novel_id,),
            )
            return bool(row)
        except Exception:
            return False

    def _has_committed_story_pipeline_prose(
        self,
        novel_id: str,
        chapter_number: int,
        *,
        run_epoch: Any = None,
    ) -> bool:
        try:
            row = self._get_db().fetch_one(
                """
                SELECT s.id, s.metadata_json
                FROM ai_invocation_sessions s
                JOIN ai_adoption_decisions d ON d.session_id = s.id
                JOIN ai_adoption_commits c ON c.decision_id = d.id
                WHERE s.operation = 'autopilot.chapter.prose'
                  AND s.status = 'completed'
                  AND c.status = 'succeeded'
                  AND COALESCE(TRIM(d.accepted_content), '') != ''
                  AND json_extract(s.context_json, '$.novel_id') = ?
                  AND CAST(json_extract(s.context_json, '$.chapter_number') AS INTEGER) = ?
                  AND json_extract(s.metadata_json, '$.commit_owner') = 'story_pipeline_save_step'
                ORDER BY c.updated_at DESC, d.accepted_at DESC
                LIMIT 1
                """,
                (novel_id, int(chapter_number)),
            )
        except Exception:
            return False
        if not row:
            return False

        metadata = self._json_object(row.get("metadata_json"))
        writing_binding = metadata.get("writing_binding")
        if isinstance(writing_binding, dict) and writing_binding.get("epoch") is not None and run_epoch is not None:
            try:
                if int(writing_binding["epoch"]) != int(run_epoch):
                    return False
            except (TypeError, ValueError):
                return False

        session_input_revision = metadata.get("writing_input_revision")
        if isinstance(session_input_revision, str) and session_input_revision.strip():
            current_input_revision = self._compute_current_writing_input_revision(novel_id, int(chapter_number))
            if current_input_revision is not None and current_input_revision != session_input_revision.strip():
                return False

        return True

    def _compute_current_writing_input_revision(
        self,
        novel_id: str,
        chapter_number: int,
    ) -> Optional[str]:
        try:
            from dataclasses import asdict

            from application.engine.services.checked_chapter_write import manuscript_stamp
            from domain.novel.value_objects.novel_id import NovelId
            from domain.structure.narrative_progress import NarrativeProgressPolicy
            from domain.structure.writing_target import fingerprint, select_writing_target
            from infrastructure.persistence.database.connection import DatabaseConnection
            from infrastructure.persistence.database.sqlite_chapter_repository import SqliteChapterRepository
            from infrastructure.persistence.database.story_node_repository import StoryNodeRepository

            db = self._get_db()
            novel_row = self._fetch_novel(novel_id)
            target_chapters = (novel_row or {}).get("target_chapters")
            if isinstance(target_chapters, bool) or target_chapters is None:
                return None
            if type(target_chapters) is not int:
                try:
                    target_chapters = int(target_chapters)
                except (TypeError, ValueError):
                    return None
            if target_chapters <= 0:
                return None

            if isinstance(db, DatabaseConnection):
                nodes = StoryNodeRepository(db).get_plan_nodes_sync(novel_id)
            else:
                node_rows = self._fetch_all(
                    """
                    SELECT id, novel_id, parent_id, node_type, number, title, description, order_index,
                           planning_status, planning_source, chapter_start, chapter_end, chapter_count,
                           suggested_chapter_count, NULL AS content, outline, word_count, status,
                           themes, key_events, narrative_arc, conflicts, pov_character_id, timeline_start,
                           timeline_end, metadata, created_at, updated_at
                    FROM story_nodes
                    WHERE novel_id = ?
                    ORDER BY order_index
                    """,
                    (novel_id,),
                )
                repo = StoryNodeRepository.__new__(StoryNodeRepository)
                nodes = [repo._row_to_entity(row) for row in node_rows]
            if not nodes:
                return None

            chapter_repo = SqliteChapterRepository(db)
            nid = NovelId(novel_id)
            revisions = chapter_repo.completed_revisions(nid)
            policy = NarrativeProgressPolicy(nodes, target_chapters, revisions)
            target = select_writing_target(policy)
            if target is None or target.chapter_number != int(chapter_number):
                return ""
            existing = chapter_repo.get_by_novel_and_number(nid, target.chapter_number)
            return fingerprint([asdict(target), manuscript_stamp(existing)])
        except Exception as exc:
            logger.debug(
                "计算当前章节 writing_input_revision 跳过 novel=%s ch=%s: %s",
                novel_id,
                chapter_number,
                exc,
            )
            return None

    def _find_latest_autopilot_invocation(self, novel_id: str) -> Optional[dict[str, Any]]:
        try:
            row = self._get_db().fetch_one(
                """
                SELECT id, operation, status, context_json, metadata_json
                FROM ai_invocation_sessions
                WHERE json_extract(context_json, '$.novel_id') = ?
                  AND operation LIKE 'autopilot.%'
                ORDER BY updated_at DESC
                LIMIT 1
                """,
                (novel_id,),
            )
            return dict(row) if row else None
        except Exception:
            return None

    def _find_pending_invocation(self, novel_id: str) -> Optional[dict[str, Any]]:
        try:
            row = self._get_db().fetch_one(
                """
                SELECT id, operation, status, context_json, metadata_json
                FROM ai_invocation_sessions
                WHERE json_extract(context_json, '$.novel_id') = ?
                  AND status IN (
                    'requested', 'spec_resolved', 'context_resolved', 'variables_resolved',
                    'prompt_compiled', 'awaiting_pre_call_review', 'generating',
                    'awaiting_acceptance', 'awaiting_commit', 'blocked',
                    'failed', 'cancelled'
                  )
                ORDER BY updated_at DESC
                LIMIT 1
                """,
                (novel_id,),
            )
            return dict(row) if row else None
        except Exception:
            return None

    def _fetch_all(self, sql: str, params: tuple[Any, ...]) -> list[dict[str, Any]]:
        db = self._get_db()
        try:
            rows = db.fetch_all(sql, params)
        except AttributeError:
            rows = db.conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def _commit(self) -> None:
        db = self._get_db()
        try:
            db.commit()
        except AttributeError:
            try:
                db.conn.commit()
            except AttributeError:
                pass

    def _is_retryable_pending(self, pending: Optional[dict[str, Any]]) -> bool:
        if not pending:
            return False
        try:
            ctx = json.loads(pending.get("context_json") or "{}")
            meta = json.loads(pending.get("metadata_json") or "{}")
        except Exception:
            ctx, meta = {}, {}
        stage = str(meta.get("stage") or ctx.get("stage") or "").strip()
        if stage == NovelStage.PAUSED_FOR_REVIEW.value:
            return False
        if self._session_has_human_decision(str(pending.get("id") or "")):
            return False
        status = str(pending.get("status") or "")
        operation = str(pending.get("operation") or "")
        retryable_operation = operation.startswith("autopilot.") or operation.startswith("pipeline.")
        return stage in RETRYABLE_STAGES or (retryable_operation and status in {"failed", "cancelled", "blocked"})

    def _session_has_human_decision(self, session_id: str) -> bool:
        if not session_id:
            return False
        try:
            row = self._get_db().fetch_one(
                """
                SELECT 1 AS present
                FROM ai_adoption_decisions
                WHERE session_id = ?
                  AND COALESCE(accepted_by, '') NOT IN ('', 'system', 'autopilot')
                LIMIT 1
                """,
                (session_id,),
            )
            return bool(row)
        except Exception:
            return False

    def _cancel_retryable_pending_invocations(self, novel_id: str) -> int:
        try:
            rows = self._fetch_all(
                """
                SELECT id, operation, status, context_json, metadata_json
                FROM ai_invocation_sessions
                WHERE json_extract(context_json, '$.novel_id') = ?
                  AND status IN (
                    'requested', 'spec_resolved', 'context_resolved', 'variables_resolved',
                    'prompt_compiled', 'awaiting_pre_call_review', 'generating',
                    'awaiting_acceptance', 'awaiting_commit', 'blocked',
                    'failed'
                  )
                """,
                (novel_id,),
            )
        except Exception:
            return 0

        cancelled = 0
        for row in rows:
            if not self._is_retryable_pending(row):
                continue
            metadata = {}
            try:
                metadata = json.loads(row.get("metadata_json") or "{}")
            except Exception:
                metadata = {}
            metadata.update(
                {
                    "recovery_cancelled": True,
                    "recovery_reason": "retryable_step_restarted",
                }
            )
            try:
                self._get_db().execute(
                    """
                    UPDATE ai_invocation_sessions
                    SET status = 'cancelled',
                        metadata_json = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (json.dumps(metadata, ensure_ascii=False, sort_keys=True), row["id"]),
                )
                cancelled += 1
            except Exception as exc:
                logger.debug("pending invocation cleanup skipped session=%s: %s", row.get("id"), exc)
        if cancelled:
            self._commit()
            logger.info("清理可重试 pending invocation novel=%s count=%d", novel_id, cancelled)
        return cancelled

    def _discard_transient_invocations(self, decision: AutopilotRecoveryDecision) -> int:
        operations = self._transient_operations_for_stage(decision.next_stage)
        if not operations:
            return 0
        placeholders = ",".join("?" for _ in operations)
        params: list[Any] = [decision.novel_id, *sorted(operations)]
        chapter_filter = ""
        if decision.next_stage == NovelStage.WRITING.value and decision.chapter_number is not None:
            chapter_filter = "AND CAST(json_extract(context_json, '$.chapter_number') AS INTEGER) = ?"
            params.append(int(decision.chapter_number))
        try:
            rows = self._fetch_all(
                f"""
                SELECT id, operation, status, context_json, metadata_json
                FROM ai_invocation_sessions
                WHERE json_extract(context_json, '$.novel_id') = ?
                  AND operation IN ({placeholders})
                  {chapter_filter}
                  AND status IN (
                    'requested', 'spec_resolved', 'context_resolved', 'variables_resolved',
                    'prompt_compiled', 'awaiting_pre_call_review', 'generating',
                    'awaiting_acceptance', 'awaiting_commit', 'committing',
                    'completed', 'blocked', 'failed'
                  )
                """,
                tuple(params),
            )
        except Exception:
            return 0

        session_ids: list[str] = []
        for row in rows:
            session_id = str(row.get("id") or "")
            if not session_id:
                continue
            metadata = {}
            try:
                metadata = json.loads(row.get("metadata_json") or "{}")
            except Exception:
                metadata = {}
            metadata.update(
                {
                    "recovery_cancelled": True,
                    "recovery_reason": "interrupted_generation_discarded",
                }
            )
            try:
                self._get_db().execute(
                    """
                    UPDATE ai_invocation_sessions
                    SET status = 'cancelled',
                        metadata_json = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (json.dumps(metadata, ensure_ascii=False, sort_keys=True), session_id),
                )
                session_ids.append(session_id)
            except Exception as exc:
                logger.debug("transient invocation discard skipped session=%s: %s", session_id, exc)
        if not session_ids:
            return 0
        self._clear_current_variable_outputs(session_ids)
        self._commit()
        logger.info(
            "丢弃被打断的 autopilot invocation novel=%s stage=%s count=%d",
            decision.novel_id,
            decision.next_stage,
            len(session_ids),
        )
        return len(session_ids)

    @staticmethod
    def _transient_operations_for_stage(stage: str) -> set[str]:
        if stage == NovelStage.WRITING.value:
            return {
                "autopilot.chapter.prose",
                "autopilot.prose.from_script",
                "autopilot.outline.partition",
            }
        if stage == NovelStage.ACT_PLANNING.value:
            return {"autopilot.act.plan"}
        if stage == NovelStage.MACRO_PLANNING.value:
            return {"autopilot.macro.plan"}
        return set()

    def _clear_current_variable_outputs(self, session_ids: list[str]) -> None:
        if not session_ids:
            return
        placeholders = ",".join("?" for _ in session_ids)
        try:
            self._get_db().execute(
                f"""
                UPDATE variable_values
                SET is_current = 0
                WHERE source_session_id IN ({placeholders})
                  AND is_current = 1
                """,
                tuple(session_ids),
            )
        except Exception as exc:
            logger.debug("variable output discard skipped sessions=%s: %s", session_ids, exc)

    def _discard_transient_chapter_preplan(self, novel_id: str, chapter_number: int) -> None:
        """Reset pre-writing chapter plans for an unfinished writing retry.

        Chapter preplanning is part of the writing step. If generation is stopped
        before the chapter is completed, the seven-section plan and its
        continuity context must not be reused as stable input on the next run.
        """
        try:
            db = self._get_db()
            row = db.fetch_one(
                """
                SELECT id, outline, metadata
                FROM story_nodes
                WHERE novel_id = ? AND node_type = 'chapter' AND number = ?
                LIMIT 1
                """,
                (novel_id, int(chapter_number)),
            )
            lightweight_outline = ""
            metadata: dict[str, Any] = {}
            if row:
                metadata = self._json_object(row.get("metadata"))
                act_plan = metadata.get("act_chapter_plan")
                if isinstance(act_plan, dict) and act_plan:
                    from application.blueprint.services.chapter_plan_renderer import (
                        render_lightweight_act_chapter_outline,
                    )

                    lightweight_outline = render_lightweight_act_chapter_outline(act_plan)
                if metadata.pop("chapter_preplan", None) is not None:
                    db.execute(
                        """
                        UPDATE story_nodes
                        SET outline = ?, metadata = ?, updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                        """,
                        (
                            lightweight_outline,
                            json.dumps(metadata, ensure_ascii=False, sort_keys=True),
                            row["id"],
                        ),
                    )

            db.execute(
                """
                UPDATE chapters
                SET outline = ?,
                    content = '',
                    word_count = 0,
                    status = 'draft',
                    updated_at = CURRENT_TIMESTAMP
                WHERE novel_id = ? AND number = ? AND status != 'completed'
                """,
                (lightweight_outline, novel_id, int(chapter_number)),
            )
            scope_key = f"novel_id:{novel_id}|chapter_number:{int(chapter_number)}"
            db.execute(
                """
                UPDATE variable_values
                SET is_current = 0
                WHERE scope_key = ?
                  AND is_current = 1
                  AND source_node_key = 'planning-chapter-preplan'
                  AND variable_key IN ('chapter.outline', 'chapter.continuity_context')
                """,
                (scope_key,),
            )
            self._commit()
            logger.info(
                "丢弃未完成章节的章前规划 novel=%s chapter=%s",
                novel_id,
                chapter_number,
            )
        except Exception as exc:
            logger.debug(
                "章前规划清理跳过 novel=%s ch=%s: %s",
                novel_id,
                chapter_number,
                exc,
            )

    @staticmethod
    def _json_object(raw: Any) -> dict[str, Any]:
        if isinstance(raw, dict):
            return dict(raw)
        if not raw:
            return {}
        try:
            data = json.loads(str(raw))
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}

    def _archive_legacy_draft(self, novel_id: str, chapter_number: int) -> None:
        try:
            row = self._get_db().fetch_one(
                """
                SELECT id, content, outline, status
                FROM chapters
                WHERE novel_id = ? AND number = ? AND status != 'completed'
                """,
                (novel_id, int(chapter_number)),
            )
            if not row or not str(row.get("content") or "").strip():
                return
            from infrastructure.persistence.database.chapter_draft_repository import ChapterDraftRepository

            repo = ChapterDraftRepository(self._get_db())
            content = str(row.get("content") or "")
            for existing in repo.list_drafts(novel_id, int(chapter_number), limit=10):
                if existing.source == "pre_regen" and existing.content == content:
                    return
            repo.save_draft(
                novel_id=novel_id,
                chapter_id=str(row.get("id") or f"chapter-{novel_id}-{chapter_number}"),
                chapter_number=int(chapter_number),
                content=content,
                outline=str(row.get("outline") or ""),
                source="pre_regen",
            )
            self._commit()
        except Exception as exc:
            logger.debug("旧 draft 归档跳过 novel=%s ch=%s: %s", novel_id, chapter_number, exc)
