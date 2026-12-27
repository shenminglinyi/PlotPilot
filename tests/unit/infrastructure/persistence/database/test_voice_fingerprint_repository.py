import sqlite3
from contextlib import closing

from infrastructure.persistence.database.connection import DatabaseConnection
from infrastructure.persistence.database.sqlite_voice_fingerprint_repository import (
    SQLiteVoiceFingerprintRepository,
)


def test_fingerprint_writes_are_visible_and_release_the_writer_lock(tmp_path):
    path = tmp_path / "fingerprints.db"
    db = DatabaseConnection(str(path))
    try:
        with db.transaction() as conn:
            conn.execute("INSERT INTO novels(id, title, slug) VALUES ('book', 'Book', 'book')")
        repo = SQLiteVoiceFingerprintRepository(db)
        metrics = {"adjective_density": 0.2, "avg_sentence_length": 12, "sentence_count": 40}
        with closing(sqlite3.connect(path, timeout=0)) as other:
            for count in (10, 20):
                key = repo.upsert("book", {"metrics": metrics, "sample_count": count})
                rows = other.execute("SELECT fingerprint_id, sample_count FROM voice_fingerprint")
                assert rows.fetchall() == [(key, count)]
                with other:
                    other.execute("UPDATE novels SET target_chapters = ? WHERE id = 'book'", (count,))
    finally:
        db.close_all()
