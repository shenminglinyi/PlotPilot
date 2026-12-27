"""持久化队列 - 单一写入者模式（CQRS / Actor Model）

核心设计：
1. 守护进程不直接写 DB，而是将持久化命令推入队列
2. API 进程启动专用线程消费队列，作为唯一的 DB 写入者
3. 彻底消除 SQLite 多进程锁竞争

架构优势：
- 隔离性：守护进程崩溃不影响 API 响应
- 一致性：所有写操作序列化，无锁竞争
- 数据安全：队列中的命令在内存中排队，亚秒级落盘
"""
import asyncio
import json
import logging
import multiprocessing as mp
import queue
import sqlite3
import threading
import time
from concurrent.futures import Future, TimeoutError as FutureTimeout
from dataclasses import dataclass, asdict
from enum import Enum
from typing import Any, Callable, Dict, List, Optional
from uuid import uuid4

from application.engine.services.persistence_queue_settings import (
    PersistentQueueSettings,
    get_persistent_queue_settings,
)

logger = logging.getLogger(__name__)


class PersistenceCommandType(Enum):
    """持久化命令类型"""
    # 章节相关
    UPSERT_CHAPTER = "upsert_chapter"
    WRITE_CHECKED_CHAPTER = "write_checked_chapter"
    UPDATE_CHAPTER_STATUS = "update_chapter_status"
    UPDATE_CHAPTER_TENSION = "update_chapter_tension"
    UPDATE_CHAPTER_WORD_COUNT = "update_chapter_word_count"

    # 小说相关
    PATCH_NOVEL = "patch_novel"
    SAVE_NOVEL = "save_novel"
    UPDATE_NOVEL_STATE = "update_novel_state"

    # 知识库相关
    UPSERT_KNOWLEDGE = "upsert_knowledge"

    # 故事节点相关
    SAVE_STORY_NODE = "save_story_node"

    # 伏笔
    UPDATE_FORESHADOWS = "update_foreshadows"

    # 故事线
    UPDATE_STORYLINES = "update_storylines"

    # 剧情弧光
    UPDATE_PLOT_ARC = "update_plot_arc"

    # 编年史
    UPDATE_CHRONICLES = "update_chronicles"

    # 叙事知识
    UPDATE_KNOWLEDGE = "update_knowledge"

    # Bible
    UPDATE_BIBLE = "update_bible"

    # 三元组
    UPDATE_TRIPLES = "update_triples"

    # 快照
    UPDATE_SNAPSHOTS = "update_snapshots"

    # 通用 SQL 执行（CQRS 统一写入通道——守护进程不再直接写 DB）
    EXECUTE_SQL = "execute_sql"

    # 单事务多语句批量写（内核高性能路径）
    EXECUTE_SQL_TXN_BATCH = "execute_sql_txn_batch"

    # 章节级联删除（含 try/except 可选表，必须在 writer 线程执行）
    DELETE_CHAPTER = "delete_chapter"

    # 批量命令
    BATCH = "batch"


@dataclass
class PersistenceCommand:
    """持久化命令"""
    command_type: str
    payload: Dict[str, Any]
    timestamp: float
    command_id: Optional[str] = None

    def to_dict(self) -> Dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict) -> "PersistenceCommand":
        return cls(**data)


class PersistenceQueue:
    """持久化队列 - 跨进程安全"""

    def __init__(self):
        self._queue: Optional[mp.Queue] = None
        self._consumer_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._handlers: Dict[str, Callable] = {}
        self._local_replies: dict[str, Future] = {}
        self._reply_lock = threading.Lock()
        self._stats = {"queued": 0, "processed": 0, "failed": 0}
        self._settings: PersistentQueueSettings = get_persistent_queue_settings()

    def initialize(self) -> mp.Queue:
        """初始化队列（在主进程调用）"""
        if self._queue is None:
            self._queue = mp.Queue()
            logger.info("持久化队列已初始化")
        return self._queue

    def get_queue(self) -> Optional[mp.Queue]:
        """获取队列实例"""
        return self._queue

    def inject_queue(self, queue: mp.Queue) -> None:
        """注入队列（守护进程启动时调用）"""
        self._queue = queue
        logger.info("持久化队列已注入")

    def register_handler(self, command_type: str, handler: Callable) -> None:
        """注册命令处理器"""
        self._handlers[command_type] = handler

    def push(self, command_type: str, payload: Dict[str, Any], *, command_id: str | None = None) -> bool:
        """推入持久化命令（守护进程调用）"""
        if self._queue is None:
            logger.warning(f"持久化队列未初始化，丢弃命令: {command_type}")
            return False

        try:
            command = PersistenceCommand(
                command_type=command_type,
                payload=payload,
                timestamp=time.time(),
                command_id=command_id,
            )
            self._queue.put(command.to_dict(), block=False)
            self._stats["queued"] += 1
            return True
        except Exception as e:
            logger.error(f"推入持久化队列失败: {e}")
            return False

    async def execute_confirmed(self, command_type: str, payload: Dict, timeout: float = 5.0):
        """Await the same writer as synchronous callers. Check the business ID after a timeout."""
        if not self.is_consumer_running():
            raise RuntimeError("Persistence writer is unavailable")
        token = uuid4().hex
        reply = Future()
        with self._reply_lock:
            if len(self._local_replies) >= 32:
                raise RuntimeError("Persistence confirmed-command capacity reached")
            if command_type not in self._handlers:
                raise ValueError(f"Unknown persistence command: {command_type}")
            self._local_replies[token] = reply

        def release(_future):
            with self._reply_lock:
                self._local_replies.pop(token, None)

        reply.add_done_callback(release)
        try:
            if not self.push(command_type, payload, command_id=token):
                raise RuntimeError("Persistence queue is unavailable")
        except Exception:
            reply.cancel()
            raise
        return await asyncio.wait_for(asyncio.wrap_future(reply), timeout)

    def submit_and_wait(self, command_type: str, payload: dict, timeout: float):
        """API 进程等待本条命令被写入者执行，并取得执行结果。"""
        if not self.is_consumer_running():
            raise RuntimeError("持久化消费者未启动")
        if command_type not in self._handlers:
            raise ValueError(f"未注册的持久化命令: {command_type}")
        token = uuid4().hex
        reply = Future()
        with self._reply_lock:
            self._local_replies[token] = reply
        try:
            if not self.push(command_type, payload, command_id=token):
                raise RuntimeError("持久化命令未能入队")
            try:
                return reply.result(timeout=timeout)
            except FutureTimeout:
                if reply.cancel():
                    raise TimeoutError("持久化命令在开始执行前超时") from None
                # 写入已经开始时，以真实提交结果为准。
                return reply.result()
        finally:
            with self._reply_lock:
                self._local_replies.pop(token, None)

    def push_batch(self, commands: List[tuple]) -> bool:
        """批量推入命令"""
        if not commands:
            return True

        batch_payload = [
            {"command_type": ct, "payload": p}
            for ct, p in commands
        ]
        return self.push(PersistenceCommandType.BATCH.value, {"commands": batch_payload})

    def submit_from_daemon(self, command_type: str, payload: dict, timeout: float):
        """Wait for the single writer's committed result across a process boundary."""
        if self.is_consumer_running():
            return self.submit_and_wait(command_type, payload, timeout)
        if self._queue is None:
            raise RuntimeError("持久化队列未就绪")
        receive, send = mp.Pipe(duplex=False)
        try:
            command = PersistenceCommand(command_type, payload, time.time()).to_dict()
            command.update(reply_pipe=send, deadline=time.monotonic() + timeout)
            self._queue.put(command, block=False)
            if not receive.poll(timeout):
                raise TimeoutError("守护进程未收到持久化确认")
            ok, result = receive.recv()
            if not ok:
                raise RuntimeError(result)
            return result
        finally:
            receive.close()
            send.close()

    def is_consumer_running(self) -> bool:
        """持久化消费者线程是否已启动且存活（用于启动链多阶段复用）。"""
        t = self._consumer_thread
        return t is not None and t.is_alive()

    def start_consumer(self) -> None:
        """启动消费者线程（API 进程调用）"""
        if self.is_consumer_running():
            logger.debug("持久化消费者线程已在运行，跳过重复 start")
            return

        self._stop_event.clear()
        self._consumer_thread = threading.Thread(
            target=self._consume_loop,
            name="PersistenceConsumer",
            daemon=True,
        )
        self._consumer_thread.start()
        logger.info("持久化消费者线程已启动")

    def stop_consumer(self) -> None:
        """停止消费者线程"""
        from infrastructure.persistence.database.write_dispatch import clear_sqlite_writer_thread

        self._stop_event.set()
        if self._consumer_thread:
            self._consumer_thread.join(timeout=self._settings.consumer_stop_timeout_seconds)
        clear_sqlite_writer_thread()
        logger.info("持久化消费者线程已停止")

    def _consume_loop(self) -> None:
        """消费者主循环（运行在 API 进程）"""
        from infrastructure.persistence.database.write_dispatch import (
            register_sqlite_writer_thread,
        )

        register_sqlite_writer_thread()
        logger.info("持久化消费者开始轮询...")

        while not self._stop_event.is_set():
            try:
                try:
                    item = self._queue.get(
                        block=True,
                        timeout=self._settings.consumer_idle_sleep_seconds,
                    )
                except queue.Empty:
                    continue

                self._process_command(item)

            except Exception as e:
                logger.error(f"持久化消费者异常: {e}", exc_info=True)

        # 处理剩余命令
        self._drain_queue()

    def _process_command(self, item: Dict) -> None:
        """处理单个命令"""
        command_type = item.get("command_type")
        payload = item.get("payload", {})
        pipe = item.get("reply_pipe")
        reply = None
        if token := item.get("command_id"):
            with self._reply_lock:
                reply = self._local_replies.get(token)
            if reply is None or not reply.set_running_or_notify_cancel():
                return

        try:
            result = None
            if pipe is not None and time.monotonic() > item["deadline"]:
                return
            if pipe is not None and command_type == PersistenceCommandType.WRITE_CHECKED_CHAPTER.value:
                payload = {**payload, "_commit_deadline": item["deadline"]}
            if command_type == PersistenceCommandType.BATCH.value:
                # 批量命令
                commands = payload.get("commands", [])
                for cmd in commands:
                    self._process_single_command(
                        cmd.get("command_type"),
                        cmd.get("payload", {})
                    )
            else:
                result = self._process_single_command(command_type, payload)
            if reply is not None:
                reply.set_result(result)
            if pipe is not None:
                pipe.send((True, result))

            self._stats["processed"] += 1

        except Exception as e:
            if reply is not None:
                reply.set_exception(e)
            if pipe is not None:
                try:
                    pipe.send((False, str(e)))
                except (OSError, EOFError):
                    pass  # Caller already timed out or shut down.
            logger.error(f"处理持久化命令失败: {command_type}, {e}")
            self._stats["failed"] += 1
        finally:
            if pipe is not None:
                pipe.close()

    def _process_single_command(self, command_type: str, payload: Dict):
        """处理单个命令，DB 被锁时按配置进行指数退避。"""
        handler = self._handlers.get(command_type)
        if not handler:
            logger.warning(f"未注册的命令类型: {command_type}")
            return

        max_retries = self._settings.legacy_lock_max_retries
        for attempt in range(max_retries):
            try:
                return handler(payload)
            except sqlite3.OperationalError as e:
                if "locked" in str(e).lower() or "busy" in str(e).lower():
                    if attempt < max_retries - 1:
                        wait = min(
                            self._settings.legacy_lock_backoff_base_seconds * (2**attempt),
                            self._settings.legacy_lock_backoff_max_seconds,
                        )
                        logger.warning(
                            "DB 被锁，重试 %d/%d (等待%.2fs): %s",
                            attempt + 1, max_retries, wait, command_type,
                        )
                        time.sleep(wait)
                        continue
                    else:
                        logger.error(
                            "DB 被锁，重试耗尽，放弃命令（将向上抛以便观测）: %s",
                            command_type,
                        )
                        raise sqlite3.OperationalError(
                            f"persistence retries exhausted for {command_type}: {e}"
                        ) from e
                else:
                    raise
            except Exception as e:
                # 非 DB 锁错误，不重试
                raise

    def _drain_queue(self) -> None:
        """排空队列（带超时保护，避免 DB 被锁时无限等待）"""
        drained = 0
        drain_timeout = self._settings.legacy_drain_timeout_seconds
        deadline = time.monotonic() + drain_timeout
        while time.monotonic() < deadline:
            try:
                item = self._queue.get(block=False)
                self._process_command(item)
                drained += 1
            except queue.Empty:
                break
            except Exception as e:
                logger.error(f"排空队列时处理命令失败: {e}")
                break
        if drained > 0:
            logger.info(f"队列已排空，处理了 {drained} 条命令")
        if time.monotonic() >= deadline:
            logger.warning("排空队列超时（%.1fs），可能还有未处理命令", drain_timeout)

    def wait_until_idle(self, timeout: float = 5.0) -> bool:
        """等待持久化队列排空（启动/停止等关键路径：守护进程依赖 DB 读到最新状态）。"""
        if self._queue is None:
            return True

        deadline = time.monotonic() + timeout
        stable_empty = 0
        while time.monotonic() < deadline:
            try:
                pending = self._queue.qsize()
            except Exception:
                pending = 0
            if pending <= 0:
                stable_empty += 1
                if stable_empty >= self._settings.legacy_idle_stable_checks:
                    return True
            else:
                stable_empty = 0
            time.sleep(self._settings.legacy_idle_wait_sleep_seconds)

        try:
            pending = self._queue.qsize()
        except Exception:
            pending = -1
        logger.warning(
            "持久化队列 wait_until_idle 超时 (%.1fs)，剩余约 %s 条",
            timeout,
            pending,
        )
        return False

    def get_stats(self) -> Dict:
        """获取统计信息"""
        queue_size = 0
        if self._queue:
            try:
                # 尝试获取队列大小（不保证准确）
                queue_size = self._queue.qsize()
            except Exception:
                pass

        return {
            **self._stats,
            "queue_size": queue_size,
        }


# 全局单例
_persistence_queue: Optional[PersistenceQueue] = None


def get_persistence_queue() -> PersistenceQueue:
    """获取全局持久化队列实例"""
    global _persistence_queue
    if _persistence_queue is None:
        _persistence_queue = PersistenceQueue()
    return _persistence_queue


def shutdown_persistence_queue_if_initialized() -> None:
    """Stop the persistence consumer without initializing the queue during shutdown."""
    if _persistence_queue is None:
        return
    _persistence_queue.stop_consumer()


def initialize_persistence_queue() -> mp.Queue:
    """初始化持久化队列（主进程启动时调用）"""
    pq = get_persistence_queue()
    return pq.initialize()


def inject_persistence_queue(queue: mp.Queue) -> None:
    """注入持久化队列（守护进程启动时调用）"""
    pq = get_persistence_queue()
    pq.inject_queue(queue)


def register_persistence_handlers() -> None:
    """注册所有持久化处理器（主进程启动时调用）"""
    pq = get_persistence_queue()

    def handle_plugin_pilot(payload: Dict):
        from infrastructure.persistence.database.connection import get_database
        from infrastructure.persistence.database.plugin_pilot_store import PilotStore
        return PilotStore(get_database()).handle(payload)

    pq.register_handler("plugin_pilot", handle_plugin_pilot)

    def handle_prompt_library(payload: Dict):
        from application.ai.prompt_library import apply_edit

        return apply_edit(payload)

    pq.register_handler("prompt_library", handle_prompt_library)

    # ── 通用 SQL 执行器（CQRS 统一写入通道）──
    # 守护进程不再直接写 DB，所有写操作统一推 (sql, params) 到队列，
    # 由 API 进程的消费者线程串行执行，从根本上消除 SQLite 多进程写锁竞争。
    def handle_execute_sql(payload: Dict):
        """执行任意 SQL 写操作（INSERT/UPDATE/DELETE）。

        payload 格式:
            {
                "sql": "UPDATE novels SET current_stage = ? WHERE id = ?",
                "params": ["writing", "novel-xxx"]  // 可选，默认 []
            }
        """
        from infrastructure.persistence.database.connection import get_database

        sql = payload.get("sql", "")
        params = payload.get("params", [])

        if not sql.strip():
            return

        db = get_database()
        try:
            cursor = db.execute(sql, params)
            result = None
            if payload.get("return_row"):
                try:
                    result = cursor.fetchone()
                finally:
                    cursor.close()
            db.get_connection().commit()
            logger.debug("[PersistenceQueue] EXECUTE_SQL 已执行: %s", sql[:120])
            return tuple(result) if result is not None else None
        except sqlite3.OperationalError:
            # 必须向上抛：外层 _process_single_command 才对 database locked / busy 退避重试
            db.get_connection().rollback()
            raise
        except Exception as e:
            db.get_connection().rollback()
            logger.error(
                "[PersistenceQueue] EXECUTE_SQL 失败: %s | SQL: %s",
                e,
                sql[:120],
            )
            raise

    def handle_execute_sql_txn_batch(payload: Dict) -> None:
        """BEGIN IMMEDIATE 下单事务执行多条写（与连接层 collect 路径配对）。"""
        from infrastructure.persistence.database.connection import get_database

        operations = payload.get("operations") or []
        if not operations:
            return
        db = get_database()
        conn = db.get_connection()
        try:
            conn.execute("BEGIN IMMEDIATE")
            for op in operations:
                conn.execute(op.get("sql", ""), op.get("params", []))
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        db.commit()

    def handle_delete_chapter(payload: Dict) -> None:
        from domain.novel.value_objects.chapter_id import ChapterId
        from infrastructure.persistence.database.sqlite_chapter_repository import (
            SqliteChapterRepository,
        )
        from infrastructure.persistence.database.connection import get_database

        cid = payload.get("chapter_db_id")
        if not cid:
            return
        SqliteChapterRepository(get_database()).execute_delete_on_writer(ChapterId(cid))

    pq.register_handler(PersistenceCommandType.EXECUTE_SQL.value, handle_execute_sql)
    pq.register_handler(
        PersistenceCommandType.EXECUTE_SQL_TXN_BATCH.value, handle_execute_sql_txn_batch
    )
    pq.register_handler(PersistenceCommandType.DELETE_CHAPTER.value, handle_delete_chapter)

    # 章节相关处理器
    def handle_upsert_chapter(payload: Dict) -> None:
        """处理章节内容更新"""
        try:
            from domain.novel.value_objects.novel_id import NovelId
            from domain.novel.entities.chapter import Chapter, ChapterStatus
            from infrastructure.persistence.database.connection import get_database

            db = get_database()
            novel_id = payload.get("novel_id")
            chapter_number = payload.get("chapter_number")
            chapter_id = payload.get("chapter_id") or f"autopilot:{novel_id}:{chapter_number}"
            title = payload.get("title") or f"第{chapter_number}章"
            outline = payload.get("outline") or ""
            content = payload.get("content", "")
            status = payload.get("status", "draft")
            word_count = int(payload.get("word_count") or len(str(content or "")))

            # 使用轻量 SQL 更新
            db.execute(
                """INSERT INTO chapters (id, novel_id, number, title, outline, content, status, word_count, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                ON CONFLICT(novel_id, number) DO UPDATE SET
                    title = COALESCE(NULLIF(excluded.title, ''), chapters.title),
                    outline = COALESCE(NULLIF(excluded.outline, ''), chapters.outline),
                    content = excluded.content,
                    status = excluded.status,
                    word_count = excluded.word_count,
                    updated_at = CURRENT_TIMESTAMP""",
                (chapter_id, novel_id, chapter_number, title, outline, content, status, word_count)
            )
            db.get_connection().commit()
            logger.debug(f"[PersistenceQueue] 章节已持久化: novel={novel_id} ch={chapter_number}")

        except sqlite3.OperationalError:
            raise
        except Exception as e:
            logger.error(f"[PersistenceQueue] 章节持久化失败: {e}")

    def handle_update_chapter_tension(payload: Dict) -> None:
        """处理章节张力值更新"""
        try:
            from infrastructure.persistence.database.connection import get_database

            db = get_database()
            novel_id = payload.get("novel_id")
            chapter_number = payload.get("chapter_number")
            tension_score = payload.get("tension_score")

            db.execute(
                "UPDATE chapters SET tension_score = ?, updated_at = CURRENT_TIMESTAMP WHERE novel_id = ? AND number = ?",
                (tension_score, novel_id, chapter_number)
            )
            db.get_connection().commit()
            logger.debug(f"[PersistenceQueue] 张力值已持久化: novel={novel_id} ch={chapter_number}")

        except Exception as e:
            logger.error(f"[PersistenceQueue] 张力值持久化失败: {e}")

    def handle_patch_novel(payload: Dict) -> None:
        """处理小说增量更新"""
        try:
            from infrastructure.persistence.database.connection import get_database

            db = get_database()
            novel_id = payload.get("novel_id")
            fields = payload.get("fields", {})

            if not fields:
                return

            # 构建 SET 子句
            set_clauses = [f"{k} = ?" for k in fields.keys()]
            set_clauses.append("updated_at = CURRENT_TIMESTAMP")

            sql = f"UPDATE novels SET {', '.join(set_clauses)} WHERE id = ?"
            db.execute(sql, list(fields.values()) + [novel_id])
            db.get_connection().commit()
            logger.debug(f"[PersistenceQueue] 小说已持久化: {novel_id}")

        except Exception as e:
            logger.error(f"[PersistenceQueue] 小说持久化失败: {e}")

    # 注册处理器
    pq.register_handler(PersistenceCommandType.UPSERT_CHAPTER.value, handle_upsert_chapter)
    from application.engine.services.checked_chapter_write import commit_checked_chapter
    pq.register_handler(PersistenceCommandType.WRITE_CHECKED_CHAPTER.value, commit_checked_chapter)
    pq.register_handler(PersistenceCommandType.UPDATE_CHAPTER_TENSION.value, handle_update_chapter_tension)
    pq.register_handler(PersistenceCommandType.PATCH_NOVEL.value, handle_patch_novel)

    # 新增：小说状态更新处理器
    def handle_update_novel_state(payload: Dict) -> None:
        """处理小说状态更新"""
        try:
            from infrastructure.persistence.database.connection import get_database

            db = get_database()
            novel_id = payload.get("novel_id")

            # 更新小说状态字段
            # needs_review 是计算字段（由 current_stage == paused_for_review 推导），
            # novels 表无此列，不能写入 DB，否则会导致 "no such column: needs_review" 错误
            fields = {
                "autopilot_status": payload.get("autopilot_status"),
                "current_stage": payload.get("current_stage"),
                "current_act": payload.get("current_act"),
                "current_chapter_in_act": payload.get("current_chapter_in_act"),
                "current_beat_index": payload.get("current_beat_index"),
                "current_auto_chapters": payload.get("current_auto_chapters"),
                "consecutive_error_count": payload.get("consecutive_error_count"),
                "last_chapter_tension": payload.get("last_chapter_tension"),
                "auto_approve_mode": payload.get("auto_approve_mode"),
            }

            # 过滤掉 None 值
            fields = {k: v for k, v in fields.items() if v is not None}
            if not fields:
                return

            set_clauses = [f"{k} = ?" for k in fields.keys()]
            set_clauses.append("updated_at = CURRENT_TIMESTAMP")

            sql = f"UPDATE novels SET {', '.join(set_clauses)} WHERE id = ?"
            db.execute(sql, list(fields.values()) + [novel_id])
            db.get_connection().commit()
            logger.debug(f"[PersistenceQueue] 小说状态已持久化: {novel_id}")

        except Exception as e:
            logger.error(f"[PersistenceQueue] 小说状态持久化失败: {e}")

    # 新增：章节状态更新处理器
    def handle_update_chapter_status(payload: Dict) -> None:
        """处理章节状态更新"""
        try:
            from infrastructure.persistence.database.connection import get_database

            db = get_database()
            novel_id = payload.get("novel_id")
            chapter_number = payload.get("chapter_number")
            status = payload.get("status")

            db.execute(
                "UPDATE chapters SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE novel_id = ? AND number = ?",
                (status, novel_id, chapter_number)
            )
            db.get_connection().commit()
            logger.debug(f"[PersistenceQueue] 章节状态已持久化: novel={novel_id} ch={chapter_number}")

        except sqlite3.OperationalError:
            raise
        except Exception as e:
            logger.error(f"[PersistenceQueue] 章节状态持久化失败: {e}")

    # 新增：章节字数更新处理器
    def handle_update_chapter_word_count(payload: Dict) -> None:
        """处理章节字数更新"""
        try:
            from infrastructure.persistence.database.connection import get_database

            db = get_database()
            novel_id = payload.get("novel_id")
            chapter_number = payload.get("chapter_number")
            word_count = payload.get("word_count")

            db.execute(
                "UPDATE chapters SET word_count = ?, updated_at = CURRENT_TIMESTAMP WHERE novel_id = ? AND number = ?",
                (word_count, novel_id, chapter_number)
            )
            db.get_connection().commit()
            logger.debug(f"[PersistenceQueue] 章节字数已持久化: novel={novel_id} ch={chapter_number}")

        except Exception as e:
            logger.error(f"[PersistenceQueue] 章节字数持久化失败: {e}")

    # 新增：伏笔更新处理器
    def handle_update_foreshadows(payload: Dict) -> None:
        """处理伏笔更新"""
        try:
            from infrastructure.persistence.database.connection import get_database
            import json
            from datetime import datetime

            db = get_database()
            novel_id = payload.get("novel_id")
            entries = payload.get("entries", [])

            payload_json = json.dumps({"subtext_entries": entries}, ensure_ascii=False)
            now = datetime.utcnow().isoformat()

            db.execute(
                """INSERT INTO novel_foreshadow_registry (novel_id, payload, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(novel_id) DO UPDATE SET
                    payload = excluded.payload,
                    updated_at = excluded.updated_at""",
                (novel_id, payload_json, now)
            )
            db.get_connection().commit()
            logger.debug(f"[PersistenceQueue] 伏笔已持久化: {novel_id}")

        except Exception as e:
            logger.error(f"[PersistenceQueue] 伏笔持久化失败: {e}")

    # 注册新处理器
    pq.register_handler(PersistenceCommandType.UPDATE_NOVEL_STATE.value, handle_update_novel_state)
    pq.register_handler(PersistenceCommandType.UPDATE_CHAPTER_STATUS.value, handle_update_chapter_status)
    pq.register_handler(PersistenceCommandType.UPDATE_CHAPTER_WORD_COUNT.value, handle_update_chapter_word_count)
    pq.register_handler(PersistenceCommandType.UPDATE_FORESHADOWS.value, handle_update_foreshadows)

    # 故事线更新处理器（守护进程通过持久化队列写入，避免长连接锁竞争）
    def handle_update_storylines(payload: Dict) -> None:
        """处理故事线更新"""
        try:
            from domain.novel.value_objects.novel_id import NovelId
            from infrastructure.persistence.database.sqlite_storyline_repository import SqliteStorylineRepository
            from infrastructure.persistence.database.connection import get_database

            db = get_database()
            repo = SqliteStorylineRepository(db)
            novel_id = payload.get("novel_id")
            storylines_data = payload.get("storylines", [])

            # storylines_data 是序列化后的故事线列表，逐条 save
            for sl_data in storylines_data:
                try:
                    # 尝试从 DB 获取已有故事线并更新
                    existing = repo.get_by_id(sl_data.get("id", ""))
                    if existing:
                        # 更新进度
                        if sl_data.get("progress_summary"):
                            existing.progress_summary = sl_data["progress_summary"]
                        if sl_data.get("last_active_chapter"):
                            existing.last_active_chapter = sl_data["last_active_chapter"]
                        if sl_data.get("current_milestone_index") is not None:
                            existing.current_milestone_index = sl_data["current_milestone_index"]
                        repo.save(existing)
                    else:
                        # 新建故事线（从序列化数据重建）
                        from domain.novel.entities.storyline import Storyline
                        from domain.novel.value_objects.storyline_type import StorylineType
                        from domain.novel.value_objects.storyline_status import StorylineStatus
                        sl = Storyline(
                            id=sl_data.get("id", ""),
                            novel_id=NovelId(novel_id),
                            storyline_type=StorylineType(sl_data.get("storyline_type", "main_plot")),
                            status=StorylineStatus(sl_data.get("status", "active")),
                            name=sl_data.get("name", ""),
                            description=sl_data.get("description", ""),
                            estimated_chapter_start=sl_data.get("estimated_chapter_start"),
                            estimated_chapter_end=sl_data.get("estimated_chapter_end"),
                        )
                        sl.current_milestone_index = sl_data.get("current_milestone_index", 0)
                        sl.last_active_chapter = sl_data.get("last_active_chapter", 0)
                        sl.progress_summary = sl_data.get("progress_summary", "")
                        repo.save(sl)
                except Exception as e:
                    logger.error(f"[PersistenceQueue] 故事线单条持久化失败: {e}")

            logger.debug(f"[PersistenceQueue] 故事线已持久化: novel={novel_id} count={len(storylines_data)}")
        except Exception as e:
            logger.error(f"[PersistenceQueue] 故事线持久化失败: {e}")

    pq.register_handler(PersistenceCommandType.UPDATE_STORYLINES.value, handle_update_storylines)

    logger.info(
        "持久化处理器已注册: execute_sql, txn_batch, delete_chapter, upsert_chapter, "
        "update_chapter_tension, patch_novel, update_novel_state, update_chapter_status, "
        "update_foreshadows, update_storylines"
    )
