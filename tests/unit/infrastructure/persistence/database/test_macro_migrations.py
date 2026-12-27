import sqlite3
from contextlib import closing
from pathlib import Path
from shutil import copyfile

from infrastructure.persistence.database import migration_runner


def test_macro_context_available_on_first_launch_and_reopen(tmp_path):
    folder = Path(migration_runner.__file__).parent / "migrations"
    for path in folder.glob("add_macro_diagnosis_*.sql"):
        copyfile(path, tmp_path / path.name)
    with closing(sqlite3.connect(":memory:")) as db:
        for _ in range(2):
            migration_runner.apply_migration_files(db, tmp_path)
            names = {row[1] for row in db.execute("PRAGMA table_info(macro_diagnosis_results)")}
            assert {"context_patch", "total_words_at_run"} <= names
            assert not db.in_transaction
