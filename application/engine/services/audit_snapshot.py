"""Compact chapter audit shared by live status, startup hydration and DB fallback."""
import json


def audit_snapshot(row):
    number = row.get("last_audit_chapter_number")
    if not number:
        return None
    issues = row.get("last_audit_issues") or []
    if isinstance(issues, str):
        try:
            issues = json.loads(issues)
        except ValueError:
            issues = []
    return {
        "chapter_number": number,
        "at": row.get("last_audit_at"),
        "similarity_score": row.get("last_audit_similarity"),
        "drift_alert": bool(row.get("last_audit_drift_alert")),
        "narrative_sync_ok": bool(row.get("last_audit_narrative_ok", True)),
        "vector_stored": bool(row.get("last_audit_vector_stored")),
        "foreshadow_stored": bool(row.get("last_audit_foreshadow_stored")),
        "triples_extracted": bool(row.get("last_audit_triples_extracted")),
        "tension": row.get("last_chapter_tension"),
        "issues": [item for item in issues if isinstance(item, dict)] if isinstance(issues, list) else [],
    }


def chapter_warnings(previous, result, assessment, *, voice_alert=False, style_hold=None, custom_threshold=False):
    # Keep independent review decisions. Replace transient warnings on each audit.
    issues = [item for item in previous or [] if isinstance(item, dict)
              and not str(item.get("code", "")).startswith("chapter_audit.")]
    def warn(code, message, severe=False):
        issues.append({"code": "chapter_audit." + code, "severity": "high" if severe else "warning",
                       "message": message})

    if style_hold:
        issues.append(style_hold)
    elif assessment in ("中等", "严重"):
        warn("style", f"AI 文风检测为「{assessment}」，请核对原文和重复表达。检测结果仅供参考。",
             assessment == "严重" and not custom_threshold)
    if not result.get("narrative_sync_ok", True):
        warn("sync", "章后叙事同步失败，请核对本章摘要、人物与故事线。", True)
    if result.get("vector_stored") is False:
        warn("vector", "本章未写入向量索引，跨章检索可能不完整。请在 AI 工具的嵌入模型中测试连接。")
    if voice_alert:
        warn("voice", "本章文风相似度偏低，请对照作者公约检查。")
    if result.get("tension_evaluated") is False:
        warn("tension", "本章张力评估未完成，暂无有效分数。")
    return issues


def requires_style_review(prefs, issues):
    """An explicitly enabled severe-result hold survives automatic approval ticks."""
    return bool(getattr(prefs, "audit_pause_on_anti_ai_severe", False)) and any(
        isinstance(item, dict) and item.get("code") == "chapter_audit.style" and item.get("severity") == "high"
        for item in issues or []
    )
