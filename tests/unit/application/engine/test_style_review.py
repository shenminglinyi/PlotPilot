from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from application.audit.services.anti_ai_audit import AntiAIAuditReport, AntiAIMetrics
from application.audit.services.cliche_scanner import ClicheHit
from application.engine.services.audit_snapshot import requires_style_review
from application.engine.services.style_review import style_review
from domain.novel.value_objects.generation_preferences import GenerationPreferences
from infrastructure.ai import prompt_manager, prompt_registry
from infrastructure.persistence.database.connection import DatabaseConnection


def report():
    return AntiAIAuditReport(
        metrics=AntiAIMetrics(severity_score=91.9, overall_assessment="严重"),
        hits=[ClicheHit("重复", "开头", 0, 2), ClicheHit("套话", "中间", 4, 6, "critical")],
    )


async def test_gate_respects_author_threshold_without_triggering_paid_generation():
    llm = SimpleNamespace(generate=AsyncMock())
    prefs = GenerationPreferences()
    assert await style_review(prefs, report(), "开头", 41, [], llm) is None
    prefs = GenerationPreferences.merge_patch(prefs, {
        "audit_pause_on_anti_ai_severe": True, "audit_style_threshold": 92,
    })
    assert await style_review(prefs, report(), "开头", 41, [], llm) is None
    prefs.audit_style_threshold = 91.9
    for value in (report(), None):
        issue = await style_review(prefs, value, "开头", 41, [], llm)
        assert requires_style_review(prefs, [issue])
    llm.generate.assert_not_called()
    assert GenerationPreferences.from_dict({"audit_style_threshold": "nan"}).audit_style_threshold is None
    assert not GenerationPreferences.from_dict({"audit_suggest_style_rewrite": "false"}).audit_suggest_style_rewrite


@pytest.mark.parametrize("reply", ["暮色落进院子。", "开头\n中间", "", TimeoutError("secret")])
async def test_propose_one_local_revision_and_preserve_hold_on_failure(tmp_path, monkeypatch, reply):
    monkeypatch.setenv("PLOTPILOT_ALLOW_DIRECT_SQLITE_WRITES", "1")
    db = DatabaseConnection(str(tmp_path / "style.db"))
    try:
        manager = prompt_manager.PromptManager(db)
        monkeypatch.setattr(prompt_manager, "_manager_instance", manager)
        monkeypatch.setattr(prompt_registry, "_registry_instance", None)
        manager.ensure_seeded()
        generate = AsyncMock(return_value=SimpleNamespace(content=reply))
        if isinstance(reply, Exception):
            generate.side_effect = reply
        prefs = GenerationPreferences(audit_pause_on_anti_ai_severe=True, audit_suggest_style_rewrite=True)
        args = prefs, report(), "开头。\n中间一段。\n尾声。", 41
        llm = SimpleNamespace(generate=generate)
        issue = await style_review(*args, [], llm)
        assert requires_style_review(prefs, [issue])
        assert await style_review(*args, [issue], llm) == issue
        generate.assert_awaited_once()
        prompt = generate.await_args.args[0]
        assert "中间一段。" in prompt.user and "开头" not in prompt.user and "尾声" not in prompt.user
        if reply == "暮色落进院子。":
            assert issue["draft"] == reply and issue["original"] == "中间一段。"
            assert issue["paragraph"] == 2
        else:
            assert "draft" not in issue and "secret" not in str(issue)
    finally:
        db.close_all()
