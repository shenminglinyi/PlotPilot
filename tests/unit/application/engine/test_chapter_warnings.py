import json

from application.engine.services.audit_snapshot import audit_snapshot, chapter_warnings
from application.engine.services.query_service import _merge_runtime_fields_from_raw


def test_live_and_cold_status_keep_identical_warnings_without_repeating_old_entries():
    other = {"code": "narrative_progress_review_required"}
    result = {"vector_stored": False, "narrative_sync_ok": False}
    issues = chapter_warnings([other], result, "严重")
    assert len(issues) == 4
    row = {"last_audit_chapter_number": 3, "last_audit_issues": json.dumps(issues)}
    live = _merge_runtime_fields_from_raw({"current_stage": "writing"}, row)
    assert live["last_chapter_audit"] == audit_snapshot(row)
    assert live["last_chapter_audit"]["issues"] == issues
    assert chapter_warnings(issues, {"vector_stored": True}, None) == [other]


def test_missing_or_bad_legacy_data_does_not_break_polling():
    assert audit_snapshot({}) is None
    assert audit_snapshot({"last_audit_chapter_number": 1, "last_audit_issues": "broken"})["issues"] == []


def test_only_opted_in_severe_assessment_requires_review():
    from application.engine.services.audit_snapshot import requires_style_review
    from domain.novel.value_objects.generation_preferences import GenerationPreferences

    prefs = GenerationPreferences(audit_pause_on_anti_ai_severe=True)
    assert not requires_style_review(prefs, chapter_warnings([], {}, "中等"))
    issues = chapter_warnings([], {}, "严重")
    assert not requires_style_review(GenerationPreferences(), issues)
    assert requires_style_review(prefs, issues)
    assert not requires_style_review(prefs, chapter_warnings(issues, {}, "轻微"))


def test_manual_save_reports_failed_followup_without_returning_provider_details(monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock
    from types import SimpleNamespace
    from interfaces.api.v1.core.chapters import _run_chapter_aftermath

    state = {}
    shared = SimpleNamespace(
        merge_raw_state=lambda book, **kw: state.update(kw),
        get_raw_state=lambda book: state,
    )
    monkeypatch.setattr("application.engine.services.shared_state_repository.get_shared_state_repository", lambda: shared)
    pipeline = SimpleNamespace(run_after_chapter_saved=AsyncMock(side_effect=RuntimeError("private-error")))
    asyncio.run(_run_chapter_aftermath("one", 3, "text", pipeline))
    payload = _merge_runtime_fields_from_raw({"current_stage": "writing"}, state)
    assert payload["manual_sync_result"]["chapter_number"] == 3
    assert payload["manual_sync_result"]["issues"][0]["code"] == "chapter_audit.sync"
    assert "private-error" not in str(payload)
