"""SQLite implementation of voice fingerprint repository."""
from typing import Optional
from uuid import uuid4

from domain.novel.repositories.voice_fingerprint_repository import (
    VoiceFingerprintRepository,
)


class SQLiteVoiceFingerprintRepository(VoiceFingerprintRepository):
    """SQLite implementation of voice fingerprint repository."""

    def __init__(self, db_connection):
        """Initialize repository with database connection.

        Args:
            db_connection: SQLite database connection
        """
        self.db = db_connection

    def get_by_novel(
        self, novel_id: str, pov_character_id: Optional[str] = None
    ) -> Optional[dict]:
        """Get fingerprint by novel ID and optional POV character."""
        row = self.db.fetch_one(
            """
            SELECT fingerprint_id, novel_id, pov_character_id,
                   adjective_density, avg_sentence_length, sentence_count,
                   sample_count, last_updated
            FROM voice_fingerprint
            WHERE novel_id = ? AND (pov_character_id = ? OR (pov_character_id IS NULL AND ? IS NULL))
            """,
            (novel_id, pov_character_id, pov_character_id),
        )
        if not row:
            return None

        return {
            "fingerprint_id": row["fingerprint_id"],
            "novel_id": row["novel_id"],
            "pov_character_id": row["pov_character_id"],
            "adjective_density": row["adjective_density"],
            "avg_sentence_length": row["avg_sentence_length"],
            "sentence_count": row["sentence_count"],
            "sample_count": row["sample_count"],
            "last_updated": row["last_updated"],
        }

    def upsert(
        self,
        novel_id: str,
        fingerprint_data: dict,
        pov_character_id: Optional[str] = None,
    ) -> str:
        """Insert or update fingerprint data."""
        existing = self.get_by_novel(novel_id, pov_character_id)
        fingerprint_id = existing["fingerprint_id"] if existing else str(uuid4())
        metrics = fingerprint_data["metrics"]

        # 直写时提交或回滚，非写线程则交给持久化队列。
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO voice_fingerprint
                    (fingerprint_id, novel_id, pov_character_id, adjective_density,
                     avg_sentence_length, sentence_count, sample_count)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(fingerprint_id) DO UPDATE SET
                    adjective_density = excluded.adjective_density,
                    avg_sentence_length = excluded.avg_sentence_length,
                    sentence_count = excluded.sentence_count,
                    sample_count = excluded.sample_count,
                    last_updated = CURRENT_TIMESTAMP
                """,
                (
                    fingerprint_id,
                    novel_id,
                    pov_character_id,
                    metrics["adjective_density"],
                    metrics["avg_sentence_length"],
                    metrics["sentence_count"],
                    fingerprint_data["sample_count"],
                ),
            )
        return fingerprint_id
