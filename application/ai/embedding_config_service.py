"""EmbeddingConfigService — 嵌入模型配置管理服务（数据库驱动）。

将嵌入模型配置持久化到 SQLite embedding_config 表；
默认模型 ID / 本地路径由环境变量或用户在设置中填写，不在代码中写死。
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel
from infrastructure.ai.embedding_environment import EmbeddingEnvironmentSettings

logger = logging.getLogger(__name__)


class EmbeddingConfigModel(BaseModel):
    """嵌入配置数据模型。"""
    model_config = {"protected_namespaces": ()}
    id: str = "default"
    mode: str = "openai"  # local | openai（默认云端，轻量）
    api_key: str = ""
    base_url: str = ""
    model: str = ""
    use_gpu: bool = True
    model_path: str = ""
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode,
            "api_key": self.api_key,
            "base_url": self.base_url,
            "model": self.model,
            "use_gpu": self.use_gpu,
            "model_path": self.model_path,
        }

    def to_api_dict(self) -> Dict[str, Any]:
        """Expose the same persisted fields for both reads and writes."""
        return self.model_dump(exclude={"id"})

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> "EmbeddingConfigModel":
        return cls(
            id=row["id"],
            mode=row.get("mode", "openai"),
            api_key=row.get("api_key", ""),
            base_url=row.get("base_url", ""),
            model=row.get("model", ""),
            use_gpu=bool(row.get("use_gpu", 1)),
            model_path=row.get("model_path", ""),
            created_at=row.get("created_at", ""),
            updated_at=row.get("updated_at", ""),
        )


class EmbeddingConfigService:
    """嵌入模型配置服务 — 数据库 CRUD。

    设计决策：
    - 单行配置（id='default'），全局唯一
    - 首次读取时自动插入默认行
    - 所有写操作更新 updated_at
    """

    def __init__(self, db_connection=None):
        self._db = db_connection

    @staticmethod
    def _default_row_values() -> dict[str, Any]:
        env = EmbeddingEnvironmentSettings.from_env()
        return {
            "id": "default",
            "mode": "openai",
            "api_key": "",
            "base_url": "",
            "model": env.model,
            "use_gpu": 1,
            "model_path": env.db_default_model_path,
        }

    def _get_db(self):
        """获取数据库连接（延迟导入避免循环依赖）。"""
        if self._db is not None:
            return self._db
        from infrastructure.persistence.database.connection import get_database

        return get_database()

    def _ensure_row(self) -> None:
        """确保存在默认配置行（幂等）。"""
        db = self._get_db()
        row = db.execute(
            "SELECT id FROM embedding_config WHERE id = ? LIMIT 1",
            ("default",),
        ).fetchone()
        if row:
            return
        now = datetime.now().isoformat()
        defaults = self._default_row_values()
        db.execute("""
            INSERT OR IGNORE INTO embedding_config
            (id, mode, api_key, base_url, model, use_gpu, model_path, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            defaults["id"],
            defaults["mode"],
            defaults["api_key"],
            defaults["base_url"],
            defaults["model"],
            defaults["use_gpu"],
            defaults["model_path"],
            now,
            now,
        ))
        db.get_connection().commit()
        logger.info("EmbeddingConfigService: 已初始化默认嵌入配置")

    def get_config(self) -> EmbeddingConfigModel:
        """获取当前嵌入配置。"""
        self._ensure_row()
        db = self._get_db()
        row = db.execute(
            "SELECT * FROM embedding_config WHERE id = ? LIMIT 1",
            ("default",),
        ).fetchone()
        if not row:
            # 兜底：返回默认模型
            return EmbeddingConfigModel()
        return EmbeddingConfigModel.from_row(dict(row))

    def update_config(self, **kwargs) -> EmbeddingConfigModel:
        """更新嵌入配置。

        Args:
            **kwargs: 要更新的字段（mode, api_key, base_url, model, use_gpu, model_path）

        Returns:
            更新后的配置
        """
        self._ensure_row()
        db = self._get_db()

        # 构建动态 UPDATE
        allowed = {"mode", "api_key", "base_url", "model", "use_gpu", "model_path"}
        set_clauses = []
        params: list = []
        for key, value in kwargs.items():
            if key not in allowed:
                continue
            if key == "use_gpu":
                value = 1 if value else 0
            set_clauses.append(f"{key} = ?")
            params.append(value)

        if not set_clauses:
            return self.get_config()

        now = datetime.now().isoformat()
        set_clauses.append("updated_at = ?")
        params.append(now)
        params.append("default")  # WHERE id = ?

        sql = f"UPDATE embedding_config SET {', '.join(set_clauses)} WHERE id = ?"
        conn = db.get_connection()
        conn.execute(sql, tuple(params))
        conn.commit()

        logger.info("EmbeddingConfigService: 配置已更新，字段: %s", list(kwargs.keys()))
        return self.get_config()

    def to_api_dict(self) -> Dict[str, Any]:
        """返回 API 友好的字典格式。"""
        return self.get_config().to_api_dict()


# ── 单例 ──────────────────────────────────────────────

_service_instance: Optional[EmbeddingConfigService] = None


def get_embedding_config_service() -> EmbeddingConfigService:
    """获取全局 EmbeddingConfigService 单例。"""
    global _service_instance
    if _service_instance is None:
        _service_instance = EmbeddingConfigService()
    return _service_instance
