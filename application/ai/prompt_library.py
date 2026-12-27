"""Serialize prompt mutations with the same writer that owns manuscript changes."""
from __future__ import annotations

import logging
from typing import Any
from uuid import uuid4

from infrastructure.ai.prompt_manager import PromptManager, get_prompt_manager
from infrastructure.persistence.database.write_dispatch import allow_direct_sqlite_writes

logger = logging.getLogger(__name__)


class PromptEditError(Exception):
    def __init__(self, status: int, message: str):
        self.status = status
        super().__init__(message)


async def edit_library(action: str, **params: Any) -> dict:
    command = {"action": action, **params}
    if allow_direct_sqlite_writes():
        return apply_edit(command)

    from application.engine.services.persistence_queue import get_persistence_queue

    queue = get_persistence_queue()
    return await queue.execute_confirmed("prompt_library", command, timeout=15.0)


def apply_edit(command: dict) -> dict:
    """Run a whole edit on the writer, including version allocation and readback."""
    manager = get_prompt_manager()
    manager.ensure_seeded()
    action = command["action"]
    with manager.write_scope():
        if action == "template":
            template = manager.create_template(**command["data"])
            return {"template": template.to_dict()}
        if action == "import":
            return _import(manager, command["items"], command["on_conflict"], command.get("expected_versions"))
        if action == "create":
            data = command["data"]
            if manager.get_node(data["node_key"]):
                raise PromptEditError(409, "模板标识已存在")
            template_id = data.get("template_id") or _default_template(manager)
            node = manager.create_node(**{**data, "template_id": template_id})
            return {"node": node.to_dict()}

        if action == "delete":
            node = manager.get_node(command["node_id"], by_key=False)
        else:
            key = command["node_key"]
            node = manager.get_node(key) or manager.get_node(key, by_key=False)
        if not node:
            raise PromptEditError(404, "模板不存在")
        # Check in the writer, never before queuing. Two windows can submit the
        # same base version before the first write has reached SQLite.
        expected = command.get("expected_version_id")
        if expected is not None and node.active_version_id != expected:
            raise PromptEditError(409, "模板已在其他窗口更新。请先另存草稿或重新加载。")
        if action == "delete":
            if node.is_builtin:
                raise PromptEditError(403, "内置模板不能删除")
            manager.delete_node(node.id)
            return {"node_id": node.id}
        if action == "update":
            updated = manager.update_node(node.id, **command["data"])
        elif action == "rollback":
            updated = manager.rollback_node(node.id, command["version_id"])
        else:
            raise ValueError("Unknown prompt operation")
        if not updated:
            raise PromptEditError(400, "找不到此模板的目标版本")
        return {"node": updated.to_dict(), "message": "已创建新版本"}


def _default_template(manager: PromptManager) -> str:
    templates = manager.list_templates()
    if not templates:
        raise PromptEditError(400, "没有可用的模板包")
    return next((item.id for item in templates if item.is_builtin), templates[0].id)


def _import(
    manager: PromptManager, items: list[dict], policy: str, expected_versions: dict[str, str] | None,
) -> dict:
    """Recheck collisions inside the writer. A bad item must not leave a partial version."""
    template_id = _default_template(manager)
    changed: list[str] = []
    errors: list[str] = []
    created = updated = 0
    for item in items:
        data = item["data"].copy()
        key = data.pop("node_key")
        try:
            with manager.write_scope():
                current = manager.get_node(key)
                if policy == "update" and expected_versions is not None:
                    actual = current.active_version_id if current else None
                    if actual != expected_versions.get(key):
                        errors.append(f"第 {item['index']} 项「{key}」在预览后发生变化，已跳过。请重新打开文件核对。")
                        continue
                if current and policy == "skip":
                    continue
                if current and policy == "copy":
                    key = f"custom-{uuid4().hex}"
                    data["name"] = (data.get("name") or current.name) + " · 副本"
                    current = None
                if current:
                    if current.is_builtin:
                        data = {k: v for k, v in data.items() if k in ("system_prompt", "user_template")}
                    manager.update_node(current.id, change_summary="从文件导入", **data)
                    updated += 1
                else:
                    data["name"] = data.get("name") or f"导入提示词-{item['index']}"
                    manager.create_node(template_id=template_id, node_key=key, **data)
                    created += 1
                changed.append(key)
        except Exception:
            logger.exception("Failed to import prompt %d", item["index"])
            errors.append(f"第 {item['index']} 项写入失败")
    return {"created": created, "updated": updated, "changed_keys": changed, "errors": errors}
