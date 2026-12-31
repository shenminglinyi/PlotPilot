import sqlite3
import json

import pytest

from application.engine.services.autopilot_recovery_policy import AutopilotRecoveryPolicy


class _Db:
    def __init__(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            """
            CREATE TABLE novels (
                id TEXT PRIMARY KEY,
                current_stage TEXT DEFAULT 'writing',
                autopilot_status TEXT DEFAULT 'running'
            );
            CREATE TABLE chapters (
                id TEXT PRIMARY KEY,
                novel_id TEXT NOT NULL,
                number INTEGER NOT NULL,
                status TEXT DEFAULT 'draft',
                content TEXT DEFAULT '',
                outline TEXT DEFAULT '',
                word_count INTEGER DEFAULT 0,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(novel_id, number)
            );
            CREATE TABLE story_nodes (
                id TEXT PRIMARY KEY,
                novel_id TEXT NOT NULL,
                number INTEGER NOT NULL,
                node_type TEXT NOT NULL,
                outline TEXT DEFAULT '',
                metadata TEXT DEFAULT '{}',
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE ai_invocation_sessions (
                id TEXT PRIMARY KEY,
                operation TEXT,
                status TEXT,
                context_json TEXT DEFAULT '{}',
                metadata_json TEXT DEFAULT '{}',
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE ai_adoption_decisions (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                attempt_id TEXT DEFAULT '',
                decision TEXT DEFAULT 'accepted',
                accepted_by TEXT DEFAULT ''
            );
            CREATE TABLE variable_values (
                id TEXT PRIMARY KEY,
                variable_key TEXT NOT NULL,
                scope_level TEXT NOT NULL DEFAULT 'global',
                scope_key TEXT NOT NULL DEFAULT 'global',
                value_json TEXT NOT NULL,
                value_hash TEXT NOT NULL DEFAULT '',
                version_number INTEGER NOT NULL DEFAULT 1,
                is_current INTEGER NOT NULL DEFAULT 1,
                source_session_id TEXT NOT NULL DEFAULT '',
                source_attempt_id TEXT NOT NULL DEFAULT '',
                source_trace_id TEXT NOT NULL DEFAULT '',
                source_node_key TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                metadata_json TEXT NOT NULL DEFAULT '{}'
            );
            """
        )

    def execute(self, sql, params=()):
        return self.conn.execute(sql, params)

    def fetch_one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row else None

    def fetch_all(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def commit(self):
        self.conn.commit()


def test_recovery_policy_retries_writing_and_discards_transient_generation():
    db = _Db()
    db.execute("INSERT INTO novels (id, current_stage) VALUES ('novel-1', 'writing')")
    db.execute("INSERT INTO chapters (id, novel_id, number, status, content) VALUES ('c1', 'novel-1', 1, 'draft', '半章')")

    decision = AutopilotRecoveryPolicy(db).decide_on_start("novel-1")

    assert decision.next_stage == "writing"
    assert decision.chapter_number == 1
    assert decision.discard_transient_generation is True
    assert decision.reason == "retry_writing_step"


def test_recovery_policy_preserves_completed_chapter_for_auditing():
    db = _Db()
    db.execute("INSERT INTO novels (id, current_stage) VALUES ('novel-1', 'auditing')")
    db.execute("INSERT INTO chapters (id, novel_id, number, status, content) VALUES ('c1', 'novel-1', 2, 'completed', '完整正文')")

    decision = AutopilotRecoveryPolicy(db).decide_on_start("novel-1")

    assert decision.next_stage == "auditing"
    assert decision.chapter_number == 2
    assert decision.discard_transient_generation is False
    assert decision.reason == "completed_chapter_reaudit"


def test_recovery_policy_preserves_paused_review_gate():
    db = _Db()
    db.execute("INSERT INTO novels (id, current_stage) VALUES ('novel-1', 'paused_for_review')")

    decision = AutopilotRecoveryPolicy(db).decide_on_start("novel-1")

    assert decision.next_stage == "paused_for_review"
    assert decision.preserve_review_gate is True
    assert decision.clear_pending_invocation is False
    assert decision.discard_transient_invocations is False


def test_recovery_policy_discards_stopped_paused_prose_review_gate():
    db = _Db()
    db.execute(
        "INSERT INTO novels (id, current_stage, autopilot_status) VALUES ('novel-1', 'paused_for_review', 'stopped')"
    )
    db.execute(
        "INSERT INTO chapters (id, novel_id, number, status, content) VALUES ('c1', 'novel-1', 1, 'draft', '')"
    )
    db.execute(
        """
        INSERT INTO ai_invocation_sessions (id, operation, status, context_json, metadata_json)
        VALUES (
          's-prose',
          'autopilot.chapter.prose',
          'completed',
          '{"novel_id":"novel-1","chapter_number":1}',
          '{"stage":"writing","commit_owner":"story_pipeline_save_step"}'
        )
        """
    )
    db.execute(
        """
        INSERT INTO variable_values
          (id, variable_key, scope_level, scope_key, value_json, is_current, source_session_id)
        VALUES
          ('v1', 'chapter.prose.draft', 'novel', 'novel_id:novel-1|chapter_number:1', '"旧正文"', 1, 's-prose')
        """
    )

    policy = AutopilotRecoveryPolicy(db)
    decision = policy.decide_on_start("novel-1")

    assert decision.next_stage == "writing"
    assert decision.preserve_review_gate is False
    assert decision.discard_transient_generation is True
    assert decision.discard_transient_invocations is True
    assert decision.reason == "discard_interrupted_review_gate"

    policy.apply_transient_cleanup(decision)

    assert db.fetch_one("SELECT status FROM ai_invocation_sessions WHERE id = 's-prose'")["status"] == "cancelled"
    assert db.fetch_one("SELECT is_current FROM variable_values WHERE id = 'v1'")["is_current"] == 0


def test_recovery_policy_discards_stopped_paused_macro_review_gate_before_structure_applied():
    db = _Db()
    db.execute(
        "INSERT INTO novels (id, current_stage, autopilot_status) VALUES ('novel-1', 'paused_for_review', 'stopped')"
    )
    db.execute(
        """
        INSERT INTO ai_invocation_sessions (id, operation, status, context_json, metadata_json)
        VALUES (
          's-macro',
          'autopilot.macro.plan',
          'completed',
          '{"novel_id":"novel-1"}',
          '{"stage":"planning"}'
        )
        """
    )
    db.execute(
        """
        INSERT INTO variable_values
          (id, variable_key, scope_level, scope_key, value_json, is_current, source_session_id)
        VALUES
          ('v1', 'novel.planning.macro.parts', 'novel', 'novel_id:novel-1', '[]', 1, 's-macro')
        """
    )

    policy = AutopilotRecoveryPolicy(db)
    decision = policy.decide_on_start("novel-1")

    assert decision.next_stage == "macro_planning"
    assert decision.discard_transient_invocations is True

    policy.apply_transient_cleanup(decision)

    assert db.fetch_one("SELECT status FROM ai_invocation_sessions WHERE id = 's-macro'")["status"] == "cancelled"
    assert db.fetch_one("SELECT is_current FROM variable_values WHERE id = 'v1'")["is_current"] == 0


def test_recovery_policy_preserves_legacy_writing_resume_semantics():
    db = _Db()
    db.execute("INSERT INTO novels (id, current_stage) VALUES ('novel-1', 'writing')")
    db.execute("INSERT INTO chapters (id, novel_id, number, status, content) VALUES ('c1', 'novel-1', 1, 'draft', '半章')")

    decision = AutopilotRecoveryPolicy(db, story_pipeline_writing_enabled=False).decide_on_start("novel-1")

    assert decision.next_stage == "writing"
    assert decision.chapter_number == 1
    assert decision.discard_transient_generation is False
    assert decision.reason == "resume_legacy_writing"


def test_recovery_cleanup_discards_transient_chapter_preplan_for_writing_retry():
    db = _Db()
    preplan_metadata = {
        "act_chapter_plan": {
            "number": 1,
            "title": "第1章",
            "main_event": "轻量主事件",
            "handoff_from_previous": "本幕入口",
            "handoff_to_next": "下一章钩子",
            "required_threads": ["主线"],
        },
        "chapter_preplan": {
            "detail_outline": "一、开篇切入点：临时七段细纲",
            "continuity_context": "坏的连续性上下文",
        },
    }
    db.execute(
        "INSERT INTO novels (id, current_stage, autopilot_status) VALUES ('novel-1', 'writing', 'stopped')"
    )
    db.execute(
        """
        INSERT INTO story_nodes (id, novel_id, number, node_type, outline, metadata)
        VALUES ('sn-1', 'novel-1', 1, 'chapter', '一、开篇切入点：临时七段细纲', ?)
        """,
        (json.dumps(preplan_metadata, ensure_ascii=False),),
    )
    db.execute(
        """
        INSERT INTO chapters (id, novel_id, number, status, content)
        VALUES ('c1', 'novel-1', 1, 'draft', '半章草稿')
        """
    )
    db.execute(
        """
        INSERT INTO variable_values
          (id, variable_key, scope_level, scope_key, value_json, is_current, source_node_key)
        VALUES
          ('v-preplan-outline', 'chapter.outline', 'chapter', 'novel_id:novel-1|chapter_number:1', '"七段细纲"', 1, 'planning-chapter-preplan'),
          ('v-preplan-context', 'chapter.continuity_context', 'chapter', 'novel_id:novel-1|chapter_number:1', '"坏上下文"', 1, 'planning-chapter-preplan'),
          ('v-act-outline', 'chapter.outline', 'chapter', 'novel_id:novel-1|chapter_number:1', '"轻量链条"', 1, 'planning-act')
        """
    )

    policy = AutopilotRecoveryPolicy(db)
    decision = policy.decide_on_start("novel-1")
    assert decision.discard_transient_generation is True

    policy.apply_transient_cleanup(decision)

    story_node = db.fetch_one("SELECT outline, metadata FROM story_nodes WHERE id = 'sn-1'")
    chapter = db.fetch_one("SELECT outline, content, word_count, status FROM chapters WHERE id = 'c1'")
    preplan_flags = {
        row["id"]: row["is_current"]
        for row in db.fetch_all(
            "SELECT id, is_current FROM variable_values WHERE id LIKE 'v-preplan-%'",
            (),
        )
    }
    act_flag = db.fetch_one("SELECT is_current FROM variable_values WHERE id = 'v-act-outline'")["is_current"]

    assert "主事件：轻量主事件" in story_node["outline"]
    assert "chapter_preplan" not in json.loads(story_node["metadata"])
    assert chapter["content"] == ""
    assert chapter["word_count"] == 0
    assert chapter["status"] == "draft"
    assert "主事件：轻量主事件" in chapter["outline"]
    assert preplan_flags == {"v-preplan-outline": 0, "v-preplan-context": 0}
    assert act_flag == 1


def test_recovery_cleanup_cancels_only_retryable_pending_invocations():
    db = _Db()
    db.execute("INSERT INTO novels (id, current_stage) VALUES ('novel-1', 'writing')")
    db.execute(
        """
        INSERT INTO ai_invocation_sessions (id, operation, status, context_json, metadata_json)
        VALUES
          ('s-retry', 'autopilot.chapter.prose', 'generating', '{"novel_id":"novel-1"}', '{"stage":"writing"}'),
          ('s-review', 'autopilot.chapter.review', 'awaiting_acceptance', '{"novel_id":"novel-1"}', '{"stage":"paused_for_review"}'),
          ('s-human', 'autopilot.chapter.prose', 'awaiting_acceptance', '{"novel_id":"novel-1"}', '{"stage":"writing"}')
        """
    )
    db.execute(
        "INSERT INTO ai_adoption_decisions (id, session_id, accepted_by) VALUES ('d1', 's-human', 'user')"
    )

    policy = AutopilotRecoveryPolicy(db)
    decision = policy.decide_on_start("novel-1")
    assert decision.clear_pending_invocation is True

    policy.apply_transient_cleanup(decision)

    statuses = {
        row["id"]: row["status"]
        for row in db.fetch_all("SELECT id, status FROM ai_invocation_sessions", ())
    }
    assert statuses["s-retry"] == "cancelled"
    assert statuses["s-review"] == "awaiting_acceptance"
    assert statuses["s-human"] == "awaiting_acceptance"


def _setup_story_pipeline_committed_prose_db(tmp_path, *, epoch: int = 2, autopilot_status: str = "running"):
    from types import SimpleNamespace
    from application.engine.services.checked_chapter_write import ChapterWritingSession, manuscript_stamp
    from domain.novel.entities.chapter import Chapter, ChapterStatus
    from domain.novel.entities.novel import AutopilotStatus, Novel, NovelStage
    from domain.novel.value_objects.novel_id import NovelId
    from domain.structure.narrative_progress import NarrativeProgressPolicy
    from domain.structure.story_node import NodeType, StoryNode
    from domain.structure.writing_target import select_writing_target
    from infrastructure.persistence.database.connection import DatabaseConnection
    from infrastructure.persistence.database.sqlite_chapter_repository import SqliteChapterRepository
    from infrastructure.persistence.database.sqlite_novel_repository import SqliteNovelRepository
    from infrastructure.persistence.database.story_node_repository import StoryNodeRepository
    from infrastructure.persistence.database.write_dispatch import sqlite_writes_bypass_queue

    db = DatabaseConnection(str(tmp_path / "plotpilot.db"))
    novel_id = "novel-sp-1"
    preplan_outline = "一、开篇切入点：雨夜书房对峙\n二、核心冲突：密信被提前拆封"
    preplan_metadata = {
        "act_chapter_plan": {
            "number": 1,
            "title": "第1章",
            "main_event": "轻量主事件",
            "handoff_from_previous": "本幕入口",
            "handoff_to_next": "下一章钩子",
            "required_threads": ["主线"],
        },
        "chapter_preplan": {
            "detail_outline": preplan_outline,
            "continuity_context": "已保存的连续性上下文",
        },
    }

    novel_repo = SqliteNovelRepository(db)
    chapter_repo = SqliteChapterRepository(db)
    node_repo = StoryNodeRepository(db)

    with sqlite_writes_bypass_queue():
        novel = Novel(
            NovelId(novel_id),
            "测试长篇",
            "测试设定",
            2,
            current_stage=NovelStage.WRITING,
            autopilot_status=AutopilotStatus(autopilot_status),
        )
        novel_repo.save(novel)
        db.execute(
            "UPDATE novels SET autopilot_run_epoch = ?, autopilot_status = ?, current_stage = 'writing' WHERE id = ?",
            (epoch, autopilot_status, novel_id),
        )
        node_repo.save_sync(StoryNode("v1", novel_id, NodeType.VOLUME, 1, "第一卷", 1))
        node_repo.save_sync(StoryNode("a1", novel_id, NodeType.ACT, 1, "第一幕", 1, parent_id="v1"))
        node_repo.save_sync(
            StoryNode(
                "c1",
                novel_id,
                NodeType.CHAPTER,
                1,
                "第1章",
                1,
                parent_id="a1",
                outline=preplan_outline,
                metadata=preplan_metadata,
            )
        )
        node_repo.save_sync(
            StoryNode(
                "c2",
                novel_id,
                NodeType.CHAPTER,
                2,
                "第2章",
                2,
                parent_id="a1",
                outline="第2章轻量大纲",
            )
        )
        chapter_repo.save(
            Chapter(
                "c1",
                NovelId(novel_id),
                1,
                "第1章",
                content="",
                outline=preplan_outline,
                status=ChapterStatus.DRAFT,
            )
        )

        nodes = node_repo.get_plan_nodes_sync(novel_id)
        revisions = chapter_repo.completed_revisions(NovelId(novel_id))
        policy_model = NarrativeProgressPolicy(nodes, 2, revisions)
        target = select_writing_target(policy_model)
        existing = chapter_repo.get_by_novel_and_number(NovelId(novel_id), 1)
        writing_session = ChapterWritingSession(
            novel_id=novel_id,
            epoch=epoch,
            target=target,
            node=policy_model.by_id[target.chapter_id],
            manuscript=manuscript_stamp(existing),
        )
        writing_input_revision = writing_session.input_revision()
        session_metadata = {
            "source": "story_pipeline.chapter_prose_composer",
            "commit_owner": "story_pipeline_save_step",
            "writing_binding": writing_session.binding(),
            "writing_input_revision": writing_input_revision,
        }

        db.execute(
            """
            INSERT INTO ai_invocation_sessions
              (id, operation, node_key, policy, status, context_json, metadata_json)
            VALUES
              ('s-prose-1', 'autopilot.chapter.prose', 'chapter-prose', 'autopilot_pause', 'completed', ?, ?)
            """,
            (
                json.dumps({"novel_id": novel_id, "chapter_number": 1}, ensure_ascii=False),
                json.dumps(session_metadata, ensure_ascii=False),
            ),
        )
        db.execute(
            """
            INSERT INTO ai_invocation_attempts
              (id, session_id, status)
            VALUES
              ('att-1', 's-prose-1', 'succeeded')
            """
        )
        db.execute(
            """
            INSERT INTO ai_adoption_decisions
              (id, session_id, attempt_id, decision, accepted_content, accepted_by)
            VALUES
              ('dec-1', 's-prose-1', 'att-1', 'accepted', '这是人工审阅后采纳的完整第一章正文。', 'user')
            """
        )
        db.execute(
            """
            INSERT INTO ai_adoption_commits
              (id, session_id, decision_id, status, idempotency_key)
            VALUES
              ('com-1', 's-prose-1', 'dec-1', 'succeeded', 'idem-prose-1')
            """
        )
        db.execute(
            """
            INSERT OR IGNORE INTO variable_definitions (id, variable_key, scope_level)
            VALUES
              ('vd-chapter-outline', 'chapter.outline', 'chapter'),
              ('vd-chapter-continuity', 'chapter.continuity_context', 'chapter')
            """
        )
        db.execute(
            """
            INSERT INTO variable_values
              (id, variable_key, scope_level, scope_key, value_json, is_current, source_session_id, source_node_key)
            VALUES
              ('v-preplan-outline', 'chapter.outline', 'chapter', 'novel_id:novel-sp-1|chapter_number:1', '"七段细纲"', 1, '', 'planning-chapter-preplan'),
              ('v-preplan-context', 'chapter.continuity_context', 'chapter', 'novel_id:novel-sp-1|chapter_number:1', '"连续性上下文"', 1, '', 'planning-chapter-preplan')
            """
        )
        db.commit()

    novel_ref = SimpleNamespace(novel_id=NovelId(novel_id), current_stage=NovelStage.WRITING)
    return db, novel_ref, preplan_outline, writing_input_revision


def test_daemon_tick_preserves_preplan_for_committed_story_pipeline_prose(tmp_path, monkeypatch):
    from engine.pipeline.prose_composer import ChapterProseInvocationComposer, ProseCompositionRequest
    import infrastructure.persistence.database.connection as db_conn

    db, novel_ref, preplan_outline, writing_input_revision = _setup_story_pipeline_committed_prose_db(tmp_path)
    try:
        policy = AutopilotRecoveryPolicy(db)
        decision = policy.decide_on_daemon_tick(novel_ref)

        assert decision.next_stage == "writing"
        assert decision.chapter_number == 1
        assert decision.discard_transient_generation is False
        assert decision.discard_transient_invocations is False
        assert decision.clear_stop_signal is True
        assert decision.clear_pending_invocation is False
        assert decision.story_pipeline_mode is True
        assert decision.reason == "resume_committed_story_pipeline_prose"

        policy.apply_transient_cleanup(decision)

        story_node = db.fetch_one("SELECT outline, metadata FROM story_nodes WHERE id = 'c1'")
        chapter = db.fetch_one("SELECT outline, status FROM chapters WHERE id = 'c1'")
        preplan_flags = {
            row["id"]: row["is_current"]
            for row in db.fetch_all(
                "SELECT id, is_current FROM variable_values WHERE id LIKE 'v-preplan-%'",
                (),
            )
        }
        assert story_node["outline"] == preplan_outline
        assert json.loads(story_node["metadata"])["chapter_preplan"]["detail_outline"] == preplan_outline
        assert chapter["outline"] == preplan_outline
        assert preplan_flags == {"v-preplan-outline": 1, "v-preplan-context": 1}

        monkeypatch.setattr(db_conn, "get_database", lambda *_args, **_kwargs: db)
        preserved_revision = policy._compute_current_writing_input_revision("novel-sp-1", 1)
        assert preserved_revision == writing_input_revision
        loaded = ChapterProseInvocationComposer._load_committed_story_pipeline_content(
            ProseCompositionRequest(
                novel_id="novel-sp-1",
                chapter_number=1,
                metadata={"writing_input_revision": preserved_revision},
            )
        )
        assert loaded == "这是人工审阅后采纳的完整第一章正文。"
    finally:
        db.close_all()


def test_explicit_stop_and_restart_still_discards_committed_story_pipeline_prose(tmp_path):
    db, _novel_ref, _preplan_outline, _writing_input_revision = _setup_story_pipeline_committed_prose_db(
        tmp_path,
        autopilot_status="stopped",
    )
    try:
        policy = AutopilotRecoveryPolicy(db)
        decision = policy.decide_on_start("novel-sp-1")

        assert decision.next_stage == "writing"
        assert decision.chapter_number == 1
        assert decision.discard_transient_generation is True
        assert decision.discard_transient_invocations is True
        assert decision.reason == "retry_writing_step"

        policy.apply_transient_cleanup(decision)

        story_node = db.fetch_one("SELECT outline, metadata FROM story_nodes WHERE id = 'c1'")
        session_row = db.fetch_one("SELECT status FROM ai_invocation_sessions WHERE id = 's-prose-1'")
        assert "chapter_preplan" not in json.loads(story_node["metadata"])
        assert "主事件：轻量主事件" in story_node["outline"]
        assert session_row["status"] == "cancelled"
    finally:
        db.close_all()


def test_daemon_tick_discards_preplan_when_autopilot_run_epoch_mismatches(tmp_path):
    from infrastructure.persistence.database.write_dispatch import sqlite_writes_bypass_queue

    db, novel_ref, _preplan_outline, _writing_input_revision = _setup_story_pipeline_committed_prose_db(
        tmp_path,
        epoch=2,
    )
    try:
        with sqlite_writes_bypass_queue():
            db.execute("UPDATE novels SET autopilot_run_epoch = 3 WHERE id = 'novel-sp-1'")
            db.commit()

        policy = AutopilotRecoveryPolicy(db)
        decision = policy.decide_on_daemon_tick(novel_ref)

        assert decision.next_stage == "writing"
        assert decision.chapter_number == 1
        assert decision.discard_transient_generation is True
        assert decision.reason == "retry_writing_step"
    finally:
        db.close_all()


@pytest.mark.parametrize(
    "mutation_sql",
    [
        "UPDATE story_nodes SET title = '第1章（作者已修改标题）' WHERE id = 'c1'",
        "UPDATE chapters SET outline = '作者重写后的大纲' WHERE id = 'c1'",
        "UPDATE chapters SET generation_hint = '增加反转' WHERE id = 'c1'",
    ],
)
def test_daemon_tick_discards_preplan_when_writing_input_revision_is_stale(tmp_path, mutation_sql):
    from infrastructure.persistence.database.write_dispatch import sqlite_writes_bypass_queue

    db, novel_ref, _preplan_outline, _writing_input_revision = _setup_story_pipeline_committed_prose_db(tmp_path)
    try:
        with sqlite_writes_bypass_queue():
            db.execute(mutation_sql)
            db.commit()

        policy = AutopilotRecoveryPolicy(db)
        decision = policy.decide_on_daemon_tick(novel_ref)

        assert decision.next_stage == "writing"
        assert decision.chapter_number == 1
        assert decision.discard_transient_generation is True
        assert decision.reason == "retry_writing_step"
    finally:
        db.close_all()


def test_daemon_tick_preserves_legacy_committed_story_pipeline_record_without_binding():
    from types import SimpleNamespace

    db = _Db()
    db.conn.executescript(
        """
        ALTER TABLE ai_adoption_decisions ADD COLUMN accepted_content TEXT DEFAULT '';
        ALTER TABLE ai_adoption_decisions ADD COLUMN accepted_at TEXT DEFAULT CURRENT_TIMESTAMP;
        CREATE TABLE ai_adoption_commits (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            decision_id TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    db.execute("INSERT INTO novels (id, current_stage, autopilot_status) VALUES ('novel-legacy', 'writing', 'running')")
    db.execute(
        """
        INSERT INTO story_nodes (id, novel_id, number, node_type, outline, metadata)
        VALUES ('sn-1', 'novel-legacy', 1, 'chapter', '七段细纲正文', '{"chapter_preplan":{"detail_outline":"七段细纲正文"}}')
        """
    )
    db.execute(
        """
        INSERT INTO chapters (id, novel_id, number, status, content, outline)
        VALUES ('c1', 'novel-legacy', 1, 'draft', '', '七段细纲正文')
        """
    )
    db.execute(
        """
        INSERT INTO ai_invocation_sessions (id, operation, status, context_json, metadata_json)
        VALUES (
          's-legacy',
          'autopilot.chapter.prose',
          'completed',
          '{"novel_id":"novel-legacy","chapter_number":1}',
          '{"commit_owner":"story_pipeline_save_step"}'
        )
        """
    )
    db.execute(
        """
        INSERT INTO ai_adoption_decisions (id, session_id, accepted_content, accepted_by)
        VALUES ('d-legacy', 's-legacy', '旧版已采纳正文', 'user')
        """
    )
    db.execute(
        """
        INSERT INTO ai_adoption_commits (id, session_id, decision_id, status)
        VALUES ('c-legacy', 's-legacy', 'd-legacy', 'succeeded')
        """
    )

    policy = AutopilotRecoveryPolicy(db)
    novel_ref = SimpleNamespace(novel_id="novel-legacy", current_stage="writing")
    decision = policy.decide_on_daemon_tick(novel_ref)

    assert decision.next_stage == "writing"
    assert decision.chapter_number == 1
    assert decision.discard_transient_generation is False
    assert decision.discard_transient_invocations is False
    assert decision.clear_pending_invocation is False
    assert decision.reason == "resume_committed_story_pipeline_prose"

    policy.apply_transient_cleanup(decision)

    story_node = db.fetch_one("SELECT outline, metadata FROM story_nodes WHERE id = 'sn-1'")
    assert story_node["outline"] == "七段细纲正文"
    assert json.loads(story_node["metadata"])["chapter_preplan"]["detail_outline"] == "七段细纲正文"
