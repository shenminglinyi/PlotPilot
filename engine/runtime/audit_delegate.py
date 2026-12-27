"""章后审计委托 — Phase 5 从 AutopilotDaemon 迁入 engine/runtime"""
from __future__ import annotations

import logging
import hashlib
from datetime import datetime, timezone
from typing import Any, Mapping

from domain.novel.entities.novel import Novel, NovelStage, AutopilotStatus
from domain.novel.value_objects.novel_id import NovelId
from domain.novel.value_objects.chapter_id import ChapterId
from domain.novel.value_objects.generation_preferences import GenerationPreferences

logger = logging.getLogger(__name__)


def _read_shared_state(novel_id: str) -> dict[str, Any]:
    from application.ai_invocation.autopilot.shared_state import read_autopilot_shared_state

    return read_autopilot_shared_state(novel_id)


def _write_autopilot_invocation_input(
    *,
    novel_id: str,
    chapter_number: int,
    content: str,
    node_key: str,
) -> None:
    from application.ai_invocation.variable_hub import VariableWrite
    from infrastructure.persistence.database.connection import get_database
    from infrastructure.persistence.database.sqlite_ai_invocation_repository import SqliteVariableHubRepository

    SqliteVariableHubRepository(get_database()).set_value(
        VariableWrite(
            key="chapter.prose.draft",
            value=content,
            context_key=f"novel_id:{novel_id}|chapter_number:{chapter_number}",
            source_node_key=node_key,
            source_trace_id=node_key,
            scope="chapter",
            stage="audit",
            display_name="chapter.prose.draft",
        )
    )


def _extract_commit_continuation(outcome_payload: Mapping[str, Any] | None) -> dict[str, Any]:
    if not outcome_payload:
        return {}
    commit = outcome_payload.get("commit")
    result = getattr(commit, "result", None) if commit is not None else None
    continuation = result.get("continuation") if isinstance(result, Mapping) else None
    return dict(continuation or {}) if isinstance(continuation, Mapping) else {}


def _consume_pending_payload(
    host: Any,
    *,
    novel_id: str,
    chapter_number: int,
    number_key: str,
    payload_key: str,
) -> dict[str, Any] | None:
    shared_state = _read_shared_state(novel_id)
    pending_number = shared_state.get(number_key)
    pending_payload = shared_state.get(payload_key)
    if str(pending_number or "") != str(chapter_number) or not isinstance(pending_payload, dict):
        return None
    host._update_shared_state(
        novel_id,
        **{
            number_key: None,
            payload_key: None,
            "requires_ai_review": False,
            "active_invocation_session_id": "",
            "active_invocation_operation": "",
            "active_invocation_node_key": "",
            "active_invocation_status": "completed",
            "active_invocation_policy": "",
            "has_active_invocation": False,
            "autopilot_pause_reason": "",
        },
    )
    return dict(pending_payload)


def _pause_for_invocation(host: Any, novel: Novel, outcome) -> None:
    session = outcome.payload.get("session") if isinstance(outcome.payload, Mapping) else None
    policy_value = getattr(getattr(session, "policy", ""), "value", "") or "AUTOPILOT_PAUSE"
    host._update_shared_state(
        novel.novel_id.value,
        active_invocation_session_id=outcome.session_id,
        active_invocation_operation=outcome.operation,
        active_invocation_node_key=outcome.node_key,
        active_invocation_status=outcome.status,
        active_invocation_policy=policy_value,
        has_active_invocation=True,
        requires_ai_review=True,
        autopilot_pause_reason=outcome.autopilot_pause_reason or "awaiting_ai_review",
    )
    novel.current_stage = NovelStage.PAUSED_FOR_REVIEW
    novel.autopilot_status = AutopilotStatus.RUNNING
    host._flush_novel(novel)


async def _request_autopilot_invocation(
    host: Any,
    *,
    novel: Novel,
    chapter_number: int,
    operation: str,
    node_key: str,
    continuation_handler_key: str,
    explicit_variables: Mapping[str, Any],
) -> Any:
    from application.ai_invocation.autopilot.factory import get_or_create_autopilot_orchestrator
    from application.ai_invocation.autopilot.intents import AutopilotInvocationIntent
    from application.ai_invocation.autopilot.policy import AutopilotInvocationPolicyResolver
    from application.ai_invocation.contracts import ensure_invocation_contract
    from infrastructure.persistence.database.connection import get_database

    ensure_invocation_contract(operation, node_key, get_database())
    policy = AutopilotInvocationPolicyResolver().resolve(
        operation=operation,
        node_key=node_key,
        novel=novel,
        context={"novel_id": novel.novel_id.value, "chapter_number": chapter_number},
    )
    return await get_or_create_autopilot_orchestrator(host).request(
        AutopilotInvocationIntent(
            novel_id=novel.novel_id.value,
            stage="audit",
            operation=operation,
            node_key=node_key,
            context={"novel_id": novel.novel_id.value, "chapter_number": chapter_number},
            explicit_variables=dict(explicit_variables or {}),
            continuation_handler_key=continuation_handler_key,
            policy_hint=policy,
            metadata={"source": "audit_delegate"},
        )
    )


async def run_chapter_audit(host: Any, novel: Novel) -> None:
    """处理审计（含张力打分）— host 提供基础设施 helper"""
    if not host._is_still_running(novel):
        return

    chapter_num = host._latest_completed_chapter_number(NovelId(novel.novel_id.value))
    if chapter_num is None:
        novel.current_stage = NovelStage.WRITING
        host._update_shared_state(
            novel.novel_id.value,
            current_stage="writing",
            audit_progress=None,
        )
        return

    chapter = host.chapter_repository.get_by_novel_and_number(
        NovelId(novel.novel_id.value), chapter_num
    )
    if not chapter:
        novel.current_stage = NovelStage.WRITING
        host._update_shared_state(
            novel.novel_id.value,
            current_stage="writing",
            audit_progress=None,
        )
        return

    content = chapter.content or ""
    original_content = content
    original_content_sha256 = hashlib.sha256(content.encode("utf-8")).hexdigest()
    host._sync_novel_current_act_from_chapter_number(novel, chapter_num)
    host._cache_stats_to_shared_memory(novel)
    chapter_id = ChapterId(chapter.id)

    # 🔥 发布审计开始事件
    host._publish_audit_event(
        novel.novel_id.value,
        "audit_start",
        {"chapter_number": chapter_num, "word_count": len(content)}
    )

    # 1. 先做文风预检；若严重偏离则定向改写，最多两轮，再执行章后管线，避免分析结果与最终正文错位
    novel.audit_progress = "voice_check"
    # 🔥 架构优化：写共享内存，零 DB IO
    host._update_shared_state(
        novel.novel_id.value,
        current_stage="auditing",
        audit_progress="voice_check",
        last_chapter_number=chapter_num,
        writing_substep="audit_voice_check",
        writing_substep_label="文风预检",
    )
    # 🔥 发布文风预检事件
    host._publish_audit_event(
        novel.novel_id.value,
        "audit_voice_check",
        {"chapter_number": chapter_num}
    )
    drift_result = await host._call_with_timeout(
        host._score_voice_only(novel.novel_id.value, chapter_num, content),
        timeout=180.0,  # 文风预检最多 3 分钟
        novel_id=novel.novel_id.value,
        label="voice_check",
        timeout_default={"drift_alert": False, "similarity_score": None},
    )
    content, drift_result = await host._apply_voice_rewrite_loop(
        novel,
        chapter,
        content,
        drift_result,
    )
    content_changed_by_audit = content != original_content
    # 🔥 发布文风预检结果事件
    host._publish_audit_event(
        novel.novel_id.value,
        "audit_voice_result",
        {
            "similarity_score": drift_result.get("similarity_score"),
            "drift_alert": drift_result.get("drift_alert"),
        }
    )

    _write_autopilot_invocation_input(
        novel_id=novel.novel_id.value,
        chapter_number=chapter_num,
        content=content,
        node_key="anti-ai-chapter-audit",
    )

    audit_review_payload = _consume_pending_payload(
        host,
        novel_id=novel.novel_id.value,
        chapter_number=chapter_num,
        number_key="autopilot_pending_audit_chapter_number",
        payload_key="autopilot_pending_audit_report",
    )
    shared_state = _read_shared_state(novel.novel_id.value)
    if audit_review_payload is None and shared_state.get("requires_ai_review") and shared_state.get("active_invocation_session_id"):
        logger.info(
            "[%s] 审计报告已有待处理 invocation session=%s，等待面板处理",
            novel.novel_id.value,
            shared_state.get("active_invocation_session_id"),
        )
        novel.current_stage = NovelStage.PAUSED_FOR_REVIEW
        novel.autopilot_status = AutopilotStatus.RUNNING
        host._flush_novel(novel)
        return
    if audit_review_payload is None:
        audit_outcome = await _request_autopilot_invocation(
            host,
            novel=novel,
            chapter_number=chapter_num,
            operation="autopilot.chapter.audit",
            node_key="anti-ai-chapter-audit",
            continuation_handler_key="autopilot_audit",
            explicit_variables={"content": content},
        )
        if audit_outcome.status in {
            "awaiting_pre_call_review",
            "awaiting_acceptance",
            "awaiting_commit",
            "blocked",
            "failed",
            "cancelled",
        }:
            _pause_for_invocation(host, novel, audit_outcome)
            return
        audit_review_payload = _extract_commit_continuation(audit_outcome.payload)
    if audit_review_payload:
        logger.info(
            "[%s] 审计 Invocation 已提交 chapter=%s risk_flags=%s",
            novel.novel_id.value,
            chapter_num,
            len(audit_review_payload.get("chapter.audit.risk_flags", []) or []),
        )

    # 2. 统一章后管线：叙事/向量、文风（一次）、KG 推断；三元组与伏笔在叙事同步单次 LLM 中落库
    novel.audit_progress = "aftermath_pipeline"
    # 🔥 架构优化：写共享内存，零 DB IO
    pending_aftermath = None
    pending_map = getattr(host, "_pending_story_pipeline_aftermath", None)
    if isinstance(pending_map, dict):
        pending_aftermath = pending_map.pop((novel.novel_id.value, chapter_num), None)

    can_reuse_aftermath = (
        isinstance(pending_aftermath, dict)
        and not content_changed_by_audit
        and pending_aftermath.get("content_sha256") == original_content_sha256
    )
    should_rebuild_aftermath = not can_reuse_aftermath and content_changed_by_audit
    aftermath_label = (
        "结果复用"
        if can_reuse_aftermath
        else ("章后重建" if should_rebuild_aftermath else "章后校准")
    )

    host._update_shared_state(
        novel.novel_id.value,
        audit_progress="aftermath_pipeline",
        writing_substep="audit_aftermath",
        writing_substep_label=aftermath_label,
        audit_aftermath_reused=can_reuse_aftermath,
        audit_aftermath_rebuilt=should_rebuild_aftermath,
    )
    # 🔥 发布章后管线事件
    host._publish_audit_event(
        novel.novel_id.value,
        "audit_aftermath",
        {
            "chapter_number": chapter_num,
            "reused": can_reuse_aftermath,
            "rebuilt": should_rebuild_aftermath,
        }
    )
    _write_autopilot_invocation_input(
        novel_id=novel.novel_id.value,
        chapter_number=chapter_num,
        content=content,
        node_key="chapter-aftermath",
    )
    aftermath_payload = _consume_pending_payload(
        host,
        novel_id=novel.novel_id.value,
        chapter_number=chapter_num,
        number_key="autopilot_pending_aftermath_chapter_number",
        payload_key="autopilot_pending_aftermath_payload",
    )
    shared_state = _read_shared_state(novel.novel_id.value)
    if aftermath_payload is None and shared_state.get("requires_ai_review") and shared_state.get("active_invocation_session_id"):
        logger.info(
            "[%s] 章后抽取已有待处理 invocation session=%s，等待面板处理",
            novel.novel_id.value,
            shared_state.get("active_invocation_session_id"),
        )
        novel.current_stage = NovelStage.PAUSED_FOR_REVIEW
        novel.autopilot_status = AutopilotStatus.RUNNING
        host._flush_novel(novel)
        return
    if aftermath_payload is None:
        aftermath_outcome = await _request_autopilot_invocation(
            host,
            novel=novel,
            chapter_number=chapter_num,
            operation="autopilot.chapter.aftermath",
            node_key="chapter-aftermath",
            continuation_handler_key="autopilot_after_chapter_extract",
            explicit_variables={"content": content},
        )
        if aftermath_outcome.status in {
            "awaiting_pre_call_review",
            "awaiting_acceptance",
            "awaiting_commit",
            "blocked",
            "failed",
            "cancelled",
        }:
            _pause_for_invocation(host, novel, aftermath_outcome)
            return
        aftermath_payload = _extract_commit_continuation(aftermath_outcome.payload)
    if can_reuse_aftermath:
        audit_similarity = drift_result.get("similarity_score")
        drift_result = {
            **pending_aftermath,
            "similarity_score": audit_similarity
            if audit_similarity is not None
            else pending_aftermath.get("similarity_score"),
            "drift_alert": bool(
                drift_result.get("drift_alert", pending_aftermath.get("drift_alert", False))
            ),
            "reused": True,
        }
        logger.info(
            "[%s] 章后管线复用 StoryPipeline 第 8 步结果：第%s章",
            novel.novel_id.value,
            chapter_num,
        )
    elif host.aftermath_pipeline:
        try:
            _mb = host._pending_chapter_micro_beats.pop(
                (novel.novel_id.value, chapter_num), None
            )
            voice_result = drift_result if drift_result.get("similarity_score") is not None else None
            drift_result = await host._call_with_timeout(
                host.aftermath_pipeline.run_after_chapter_saved(
                    novel.novel_id.value,
                    chapter_num,
                    content,
                    chapter_micro_beats=_mb,
                    voice_result=voice_result,
                ),
                timeout=300.0,  # 章后管线最多 5 分钟（含多次 LLM）
                novel_id=novel.novel_id.value,
                label="aftermath_pipeline",
                timeout_default={"drift_alert": False, "similarity_score": None, "narrative_sync_ok": False, "vector_stored": False, "foreshadow_stored": False, "triples_extracted": False},
            )
            logger.info(
                f"[{novel.novel_id}] 章后管线完成: 相似度={drift_result.get('similarity_score')}, "
                f"drift_alert={drift_result.get('drift_alert')}"
            )
        except Exception as e:
            logger.warning(f"[{novel.novel_id}] 章后管线失败（降级旧逻辑）：{e}")
            drift_result = await host._legacy_auditing_tasks_and_voice(
                novel, chapter_num, content, chapter_id
            )
    else:
        drift_result = await host._legacy_auditing_tasks_and_voice(
            novel, chapter_num, content, chapter_id
        )

    if aftermath_payload:
        drift_result = {
            **drift_result,
            "chapter_aftermath_review": aftermath_payload,
            "chapter_summary": aftermath_payload.get("chapter.summary", ""),
        }

    # ── 停止检查：章后管线和文风预检完成后 ──
    if not host._is_still_running(novel):
        logger.info(f"[{novel.novel_id}] 用户已停止（章后管线完成后），跳过张力打分")
        return

    # 2. 张力打分（轻量 LLM 调用，~200 token）
    novel.audit_progress = "tension_scoring"
    # 🔥 架构优化：写共享内存，零 DB IO
    host._update_shared_state(
        novel.novel_id.value,
        audit_progress="tension_scoring",
        writing_substep="audit_tension",
        writing_substep_label="张力打分",
    )
    # 🔥 发布张力打分事件
    host._publish_audit_event(
        novel.novel_id.value,
        "audit_tension",
        {"chapter_number": chapter_num}
    )
    # ★ Phase 1: 统一张力刻度为 0-100（不再有损转换为 1-10）
    # 只接受章后管线中的多维张力评分；失败时显式标记未评估，不写固定 50 假分。
    tension_composite = drift_result.get("tension_composite") if drift_result else None
    tension = 0
    tension_evaluated = False
    if tension_composite is not None and tension_composite > 0:
        tension = int(tension_composite)  # 直接存 0-100，不再 /10 降级
        tension_evaluated = True
        logger.info(f"[{novel.novel_id}] 章节 {chapter_num} 多维张力值：{tension}/100")
    else:
        logger.warning(
            "[%s] 章节 %s 张力未评估：章后管线未返回有效多维张力，跳过旧式兜底与假分写入",
            novel.novel_id,
            chapter_num,
        )
    if drift_result is not None:
        drift_result["tension_evaluated"] = tension_evaluated

    if tension_evaluated:
        novel.last_chapter_tension = tension
        # 共享内存：供 /status 等高频读路径；章节张力另见下方 _write_tension_ephemeral
        host._update_shared_state(
            novel.novel_id.value,
            last_chapter_tension=tension,
        )
        # 同步章节张力到 chapters 表，供 /monitor/tension-curve 与「audit_tension_result」SSE 刷新一致读库
        #（章后管线可能已写过多维张力，此处幂等 UPDATE 覆盖 composite）
        try:
            from application.world.services.chapter_narrative_sync import _write_tension_ephemeral

            _write_tension_ephemeral(
                novel.novel_id.value, chapter_num, float(tension), None
            )
        except Exception as e:
            logger.debug(
                "[%s] 张力同步 chapters 表失败（非致命）: %s",
                novel.novel_id.value,
                e,
            )
    else:
        novel.last_chapter_tension = 0
        host._update_shared_state(
            novel.novel_id.value,
            last_chapter_tension=0,
        )
    # 🔥 发布张力打分结果事件
    host._publish_audit_event(
        novel.novel_id.value,
        "audit_tension_result",
        {"tension": tension if tension_evaluated else None, "chapter_number": chapter_num, "evaluated": tension_evaluated}
    )
    if tension_evaluated:
        logger.info(f"[{novel.novel_id}] 章节 {chapter_num} 张力值：{tension}/100（共享内存 + 章节表已对齐）")

    # 章末审阅快照（写入 novels，供 /autopilot/status 与前台「章节状态 / 章节元素」）
    previous_same_chapter_drift = (
        novel.last_audit_chapter_number == chapter_num
        and bool(novel.last_audit_drift_alert)
    )
    novel.last_audit_chapter_number = chapter_num
    novel.last_audit_similarity = drift_result.get("similarity_score")
    novel.last_audit_drift_alert = bool(drift_result.get("drift_alert", False))
    novel.last_audit_narrative_ok = bool(drift_result.get("narrative_sync_ok", True))
    novel.last_audit_vector_stored = bool(drift_result.get("vector_stored", False))
    novel.last_audit_foreshadow_stored = bool(drift_result.get("foreshadow_stored", False))
    novel.last_audit_triples_extracted = bool(drift_result.get("triples_extracted", False))
    novel.last_audit_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    drift_too_high = bool(drift_result.get("drift_alert", False))
    similarity_score = drift_result.get("similarity_score")
    similarity_below_threshold = host._similarity_below_warning_threshold(similarity_score)
    if drift_result.get("similarity_score") is not None:
        logger.info(
            f"[{novel.novel_id}] 文风相似度：{drift_result.get('similarity_score')}，"
            f"告警：{drift_too_high}"
        )

    # 3. 文风漂移仅保留告警，不再删章回滚
    if drift_too_high and similarity_below_threshold:
        logger.warning(
            f"[{novel.novel_id}] 章节 {chapter_num} 文风仍偏离，但已完成有限次定向修正，保留本章继续推进"
        )
    elif drift_too_high and previous_same_chapter_drift:
        logger.info(
            f"[{novel.novel_id}] 同章文风告警持续存在，但已从删除回滚切换为保留并继续"
        )
    elif drift_too_high and not similarity_below_threshold:
        logger.info(
            f"[{novel.novel_id}] 文风告警来自历史窗口，当前章节相似度未低于阈值，保留本章"
        )

    # ── 停止检查：张力打分完成后 ──
    if not host._is_still_running(novel):
        logger.info(f"[{novel.novel_id}] 用户已停止（张力打分完成后），跳过落库")
        return

    # 🛡️ Anti-AI：在章末闸门判定之前执行（结果落库），以便「严重」可触发 paused_for_review
    anti_report = await host._run_anti_ai_audit(
        novel.novel_id.value, chapter_num, content
    )

    prefs = getattr(novel, "generation_prefs", None) or GenerationPreferences()
    auto = bool(getattr(novel, "auto_approve_mode", False))

    hard_narrative = not bool(drift_result.get("narrative_sync_ok", True))
    hard_voice = drift_too_high and similarity_below_threshold
    hard_tension = not bool(drift_result.get("tension_evaluated", False))
    hard_fail = hard_narrative or hard_voice or hard_tension

    anti_assessment = None
    if anti_report is not None:
        anti_assessment = getattr(
            getattr(anti_report, "metrics", None), "overall_assessment", None
        )
    from application.engine.services.audit_snapshot import audit_snapshot, chapter_warnings, requires_style_review
    from application.engine.services.style_review import style_review

    previous = getattr(novel, "last_audit_issues", [])
    hold = await style_review(
        prefs, anti_report, content, chapter_num, previous, getattr(host, "llm_service", None),
    )
    novel.last_audit_issues = chapter_warnings(
        previous, drift_result, anti_assessment, voice_alert=hard_voice, style_hold=hold,
        custom_threshold=prefs.audit_pause_on_anti_ai_severe and prefs.audit_style_threshold is not None,
    )

    style_hold = requires_style_review(prefs, novel.last_audit_issues)
    pause_gate = style_hold or (not auto and (
        bool(getattr(prefs, "pause_after_each_chapter_audit", False))
        or (bool(getattr(prefs, "audit_pause_on_hard_fail", False)) and hard_fail)
    ))

    novel.audit_progress = None  # 审计完成，清除进度标记
    novel.current_beat_index = 0  # 🔥 重置节拍索引，下一章从节拍 0 开始
    novel.beats_completed = False  # 🔥 重置节拍完成标志

    # 5. 全书完成检测（用轻量 COUNT 查询替代 list_by_novel，减少 DB 锁持有时间）
    completed_count = host._count_completed_chapters(NovelId(novel.novel_id.value))
    book_done = completed_count >= novel.target_chapters

    if pause_gate:
        novel.current_stage = NovelStage.PAUSED_FOR_REVIEW
        logger.info(
            "[%s] 章末审阅闸门：进入 paused_for_review（每章一停=%s，硬伤停机=%s，文风复核=%s；"
            "narrative_ok=%s hard_voice=%s tension_evaluated=%s assessment=%s）",
            novel.novel_id.value,
            getattr(prefs, "pause_after_each_chapter_audit", False),
            bool(getattr(prefs, "audit_pause_on_hard_fail", False)) and hard_fail,
            style_hold,
            drift_result.get("narrative_sync_ok", True),
            hard_voice,
            drift_result.get("tension_evaluated", False),
            anti_assessment,
        )
    else:
        novel.current_stage = NovelStage.WRITING

    if book_done and not pause_gate:
        from engine.runtime.narrative_progress_guard import enforce_progress
        await enforce_progress(host, novel, force_limit=True)
    elif book_done and pause_gate:
        logger.info(
            "[%s] 全书已完成 %s 章，但章末闸门打开：保持待审阅，恢复后继续结束流程",
            novel.novel_id.value,
            completed_count,
        )

    # 🔥 发布审计完成事件
    host._publish_audit_event(
        novel.novel_id.value,
        "audit_complete",
        {
            "chapter_number": chapter_num,
            "tension": tension,
            "similarity_score": drift_result.get("similarity_score"),
            "completed_chapters": completed_count,
            "target_chapters": novel.target_chapters,
            "is_completed": novel.current_stage == NovelStage.COMPLETED,
            "paused_for_review": novel.current_stage == NovelStage.PAUSED_FOR_REVIEW,
            "hard_fail": hard_fail,
            "anti_ai_assessment": anti_assessment,
        },
    )

    # 🔥 审计完成：统一 save 到 DB（低频、一次落盘）
    # 同时更新共享内存，让前端立刻感知
    st_stats = host._read_chapter_stats_ephemeral(novel.novel_id.value)
    if st_stats:
        cc_sig, mc_sig, tw_sig = st_stats
    else:
        cc_sig, mc_sig, tw_sig = completed_count, completed_count, 0

    host._update_shared_state(
        novel.novel_id.value,
        current_stage=novel.current_stage.value,
        audit_progress=None,
        current_beat_index=0,  # 🔥 同步重置节拍索引到共享内存
        current_auto_chapters=novel.current_auto_chapters,  # 🔥 同步已完成章节数
        last_chapter_audit=audit_snapshot(vars(novel)),
        **({"writing_substep": "audit_review"} if pause_gate else {}),
        last_audit_issues=novel.last_audit_issues,
        last_audit_chapter_number=novel.last_audit_chapter_number,
        last_audit_similarity=novel.last_audit_similarity,
        last_audit_drift_alert=novel.last_audit_drift_alert,
        last_audit_narrative_ok=novel.last_audit_narrative_ok,
        last_audit_vector_stored=novel.last_audit_vector_stored,
        last_audit_foreshadow_stored=novel.last_audit_foreshadow_stored,
        last_audit_triples_extracted=novel.last_audit_triples_extracted,
        last_audit_causal_edges_stored=bool(drift_result.get("causal_edges_stored", False)),
        last_audit_character_mutations_stored=bool(drift_result.get("character_mutations_stored", False)),
        last_audit_debt_updated=bool(drift_result.get("debt_updated", False)),
        last_audit_at=novel.last_audit_at,
        last_chapter_tension=novel.last_chapter_tension,
        _cached_completed_chapters=cc_sig,
        _cached_manuscript_chapters=mc_sig,
        _cached_total_words=tw_sig,
        target_chapters=novel.target_chapters,
        target_words_per_chapter=novel.target_words_per_chapter,
        autopilot_status=novel.autopilot_status.value,
        consecutive_error_count=novel.consecutive_error_count,
    )

    # 🔥 审计完成时：不再用旧式 _score_tension (1-10) 写入 chapters.tension_score
    # 原因：章后管线（chapter_narrative_sync）已通过 TensionScoringService 进行多维评分
    # （0-100 刻度，含 plot/emotional/pacing），并通过 _write_tension_ephemeral 写入 DB。
    # 旧式评分仅取前500字、1-10 粗粒度，会覆盖真实多维评分，导致张力图变平。
    # ★ Phase 1: novel.last_chapter_tension 已统一为 0-100 刻度，用于余韵章判断。

    # 🔥 核心修复：novel_repository.save() 改为独立短连接写入
    # 原因：repository.save() 使用线程本地长连接，写锁持有时间不可控
    # 在守护进程（multiprocessing.Process）中，这会阻塞 API 进程的所有 DB 操作
    host._save_novel_ephemeral(novel, finishing_audit=True)
    logger.info(f"[{novel.novel_id}] 审计完成，状态已落盘")

    # 🔥 审计完成：同步编年史+故事线到共享内存
    # narrative_sync 会更新故事线进度到 DB，这里重新加载确保共享内存同步
    host._sync_chronicles_to_shared_memory(novel.novel_id.value)
    host._sync_storylines_to_shared_memory(novel.novel_id.value)

    if style_hold or novel.autopilot_status == AutopilotStatus.STOPPED:
        return

    # 🔗 衔接引擎：审计完成后提取章节桥段（供下一章首段衔接使用）
    await host._extract_chapter_bridge(novel.novel_id.value, chapter_num, content)

    # ── 停止检查：审计落盘完成后 ──
    if not host._is_still_running(novel):
        logger.info(f"[{novel.novel_id}] 用户已停止（审计落盘后），跳过摘要生成")
        return

    # 6. 自动触发宏观诊断（卷完结或约 6 万字间隔；静默注入，无前端提案交互）
    await host._auto_trigger_macro_diagnosis(novel, completed_count)

    # ── 停止检查：宏观诊断完成后 ──
    if not host._is_still_running(novel):
        logger.info(f"[{novel.novel_id}] 用户已停止（宏观诊断后），跳过摘要生成")
        return

    # 7. 🆕 摘要生成钩子（双轨融合 - 轨道一）
    await host._maybe_generate_summaries(novel, completed_count)
