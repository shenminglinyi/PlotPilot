"""Keep one small, atomic branching run per row through the normal single writer."""

import asyncio
import json
from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

from domain.novel.value_objects.foreshadowing import ForeshadowingStatus
from domain.novel.value_objects.novel_id import NovelId
from infrastructure.persistence.database.connection import DatabaseConnection
from infrastructure.persistence.database.sqlite_foreshadowing_repository import (
    SqliteForeshadowingRepository,
)


class PlayRepository:
    def __init__(self, db: DatabaseConnection):
        self.db = db

    def recent(self) -> list[dict]:
        rows = self.db.fetch_all(
            """SELECT id,title,role,turn,ending,updated_at,
                      json_extract(payload,'$.source.sample') AS sample,
                      json_extract(payload,'$.mode') AS mode,
                      coalesce(json_extract(payload,'$.source.act'),1) AS act,
                      json_extract(payload,'$.source.prior.ending') AS prior_ending,
                      CASE WHEN json_extract(payload,'$.source.prior') IS NULL
                            AND json_extract(payload,'$.source.sample')=0
                            AND json_extract(payload,'$.source.novel_id') IS NULL
                            AND json_extract(payload,'$.limit')=0
                           THEN json_extract(payload,'$.source.text') END AS seed
               FROM play_runs ORDER BY updated_at DESC LIMIT 100"""
        )

        # Only expose an equality key. The library doesn't need the player's prompt.
        for row in rows:
            seed = row.pop("seed", None)
            if seed:
                row["opening"] = sha256(seed.encode()).hexdigest()
        return rows

    def load(self, run_id: str) -> dict | None:
        row = self.db.fetch_one("SELECT payload FROM play_runs WHERE id=?", (run_id,))
        return json.loads(row["payload"]) if row else None

    def related(self, uid: str) -> list[dict]:
        """Read this story's connected acts, independent of the recent shelf and cursor."""
        rows = self.db.fetch_all(
            """WITH RECURSIVE
               links(id, parent) AS (
                 SELECT id, json_extract(payload, '$.source.prior.id') FROM play_runs
                 WHERE title = (SELECT title FROM play_runs WHERE id = ?)
               ),
               story(id) AS (
                 SELECT id FROM links WHERE id = ?
                 UNION SELECT l.parent FROM links l JOIN story s ON l.id=s.id WHERE l.parent IS NOT NULL
                 UNION SELECT l.id FROM links l JOIN story s ON l.parent=s.id
               )
               SELECT payload FROM play_runs JOIN story USING(id) ORDER BY updated_at""",
            (uid, uid),
        )
        return [json.loads(row["payload"]) for row in rows]

    async def save(self, run: dict) -> bool:
        """The queued writer's rowcount is synthetic. Wait for our actual committed version."""
        version = run["version"]
        node = run["nodes"][run["head"]]
        token = uuid4().hex
        payload = json.dumps(run, ensure_ascii=False, separators=(",", ":"))
        with self.db.transaction() as conn:
            conn.execute(
                """INSERT INTO play_runs(id,title,role,turn,ending,version,write_id,payload,updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET turn=excluded.turn,ending=excluded.ending,role=excluded.role,
                     version=excluded.version,write_id=excluded.write_id,payload=excluded.payload,
                     updated_at=excluded.updated_at
                   WHERE play_runs.version=excluded.version-1""",
                (
                    run["id"],
                    run["source"]["book"],
                    run["source"]["role"],
                    node["turn"],
                    node["ending"],
                    version,
                    token,
                    payload,
                    datetime.now(UTC).isoformat(),
                ),
            )
        for _ in range(120):
            row = self.db.fetch_one("SELECT version,write_id FROM play_runs WHERE id=?", (run["id"],))
            if row and row["version"] >= version:
                return row["write_id"] == token
            await asyncio.sleep(0.05)
        raise TimeoutError("存档尚未确认，请重新读取本局")

    def books(self) -> list[dict]:
        return self.db.fetch_all(
            """SELECT n.id, n.title, n.slug, c.number, c.title AS chapter
               FROM novels n LEFT JOIN chapters c ON n.id=c.novel_id AND length(trim(c.content))>0
               ORDER BY n.title, n.id, c.number"""
        )

    def chapter_hints(self, novel_id: str, number: int, excerpt: str) -> list[str]:
        """Only mark details already visible at the selected cut. Never send future notes."""
        registry = SqliteForeshadowingRepository(self.db).get_by_novel_id(NovelId(novel_id))
        if not registry:
            return []
        visible = [
            f.description
            for f in registry.foreshadowings
            if f.status != ForeshadowingStatus.ABANDONED
            and f.planted_in_chapter <= number
            and (f.resolved_in_chapter is None or f.resolved_in_chapter >= number)
            and f.description in excerpt
            and len(f.description) <= 150
        ]
        return sorted(set(visible), key=excerpt.index)[:4]

    def chapter(self, novel_id: str, number: int) -> dict | None:
        return self.db.fetch_one(
            """SELECT n.title AS book, n.id AS novel_id, c.number, c.title AS chapter, c.content
               FROM novels n JOIN chapters c ON n.id=c.novel_id
               WHERE n.id=? AND c.number=?""",
            (novel_id, number),
        )
