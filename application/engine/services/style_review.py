"""章末文风审阅。原文只读，草稿与本次审计的正文版本绑定。"""
from __future__ import annotations

import asyncio
import hashlib
import math
import re

from application.audit.services.anti_ai_audit import AntiAIAuditor
from domain.ai.services.llm_service import GenerationConfig
from infrastructure.ai.prompt_keys import STYLE_PARAGRAPH_REVISION
from infrastructure.ai.prompt_registry import get_prompt_registry


def _target(content, hits):
    """按命中权重选择一个完整自然段。同分时保留前一段。"""
    hits = iter(sorted(hits, key=lambda hit: hit.start))
    hit = next(hits, None)
    best, weight = None, 0
    for number, match in enumerate(re.finditer(r"[^\r\n]+", content), 1):
        group = []
        while hit and hit.start < match.end():
            if hit.start >= match.start() and hit.end <= match.end():
                group.append(hit)
            hit = next(hits, None)
        paragraph = match.group().strip()
        total = sum(AntiAIAuditor.SEVERITY_WEIGHTS.get(h.severity, 0.5) for h in group)
        if total > weight and 0 < len(paragraph) <= 1000:
            patterns = list(dict.fromkeys(h.pattern for h in group))
            best, weight = (number, paragraph, "、".join(patterns[:6])), total
    return best


async def style_review(prefs, report, content, chapter_number, previous, llm):
    """Return a single hold reason, optionally including a draft. Never modify the chapter."""
    if not prefs.audit_pause_on_anti_ai_severe:
        return None
    metrics = getattr(report, "metrics", None)
    assessment = getattr(metrics, "overall_assessment", None)
    score = getattr(metrics, "severity_score", None)
    threshold = prefs.audit_style_threshold
    issue = {"code": "chapter_audit.style", "severity": "high"}
    if not isinstance(score, (int, float)) or not math.isfinite(score):
        if threshold is not None or not assessment:
            return dict(issue, message="未取得有效的文风评分，已暂停。请核对本章。")
    if threshold is not None:
        if score < threshold:
            return None
        message = f"文风评分 {score:g} 分，达到暂停阈值 {threshold:g} 分。"
    elif assessment == "严重":
        message = "文风检测为「严重」，请核对原文。"
    else:
        return None
    issue["message"] = message
    if not prefs.audit_suggest_style_rewrite:
        return issue

    revision = hashlib.sha256(f"{chapter_number}:{content}".encode()).hexdigest()
    issue["revision"] = revision
    for old in previous or []:
        if isinstance(old, dict) and old.get("code") == issue["code"] and old.get("revision") == revision:
            # Re-auditing unchanged text should not trigger another paid request.
            return {**old, "message": message + old.get("draft_status", "")}

    target = _target(content, getattr(report, "hits", []))
    status = "未找到适合单独修订的段落，请手动检查。"
    if target:
        number, paragraph, patterns = target
        try:
            prompt = get_prompt_registry().render_to_prompt(
                STYLE_PARAGRAPH_REVISION, {"paragraph": paragraph, "patterns": patterns},
            )
            if not prompt or not prompt.user.strip():
                raise ValueError("missing paragraph prompt")
            config = GenerationConfig(max_tokens=1500, temperature=0.35)
            result = await asyncio.wait_for(llm.generate(prompt, config), timeout=45)
            draft = result.content.strip()
            if (not draft or draft == paragraph or len(draft.splitlines()) != 1
                    or len(draft) > min(1500, len(paragraph) * 2 + 20)):
                raise ValueError("invalid paragraph")
            issue.update(paragraph=number, original=paragraph, draft=draft)
            status = "已生成一段修订建议，正文未改动。"
        except Exception:
            status = "未能生成有效建议，已保留原文，请手动核对。"
    issue.update(message=message + status, draft_status=status)
    return issue
