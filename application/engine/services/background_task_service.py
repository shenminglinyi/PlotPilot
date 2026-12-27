"""后台任务服务 - 真实执行（战役二 v2）

设计理念：
1. 主线冲锋：写作流程不等待分析完成
2. 副线扇出：分析任务在后台线程异步执行
3. 最终一致性：分析结果最终会更新到数据库
4. 熔断保护：队列满时丢弃任务，避免内存爆炸

改进（v3）：
- 多工作线程（3 个），避免单线程瓶颈
- 持久事件循环，避免每次 asyncio.run() 重建 httpx 资源
- 异步重试等待，不阻塞工作线程
"""
import logging
import asyncio
import threading
import queue
import uuid
from typing import Dict, Any, Optional
from enum import Enum

from domain.novel.value_objects.novel_id import NovelId
from domain.novel.value_objects.chapter_id import ChapterId
from application.engine.services.background_task_settings import (
    background_task_retry_delay,
    get_background_task_settings,
)

logger = logging.getLogger(__name__)


class TaskType(Enum):
    """后台任务类型"""

    VOICE_ANALYSIS = "voice_analysis"
    # 一次 LLM：章末叙事 + 三元组 + 伏笔 + 向量（与 ChapterAftermathPipeline 第一步同源）
    EXTRACT_BUNDLE = "extract_bundle"


class BackgroundTask:
    """后台任务"""
    def __init__(
        self,
        task_id: str,
        task_type: TaskType,
        novel_id: NovelId,
        chapter_id: ChapterId,
        payload: Dict[str, Any]
    ):
        self.task_id = task_id
        self.task_type = task_type
        self.novel_id = novel_id
        self.chapter_id = chapter_id
        self.payload = payload


class BackgroundTaskService:
    """后台任务服务（多工作线程 + 持久事件循环模式）

    改进：
    - 3 个工作线程并行处理任务，避免单线程瓶颈
    - 每个工作线程持有持久事件循环，避免 asyncio.run() 每次重建资源
    - 重试使用 asyncio.sleep 异步等待，不阻塞工作线程
    """

    def __init__(
        self,
        voice_drift_service=None,
        llm_service=None,
        foreshadowing_repo=None,
        triple_repository=None,
        knowledge_service=None,
        chapter_indexing_service=None,
        storyline_repository=None,
        chapter_repository=None,
        plot_arc_repository=None,
        narrative_event_repository=None,
    ):
        self.voice_drift_service = voice_drift_service
        self.llm_service = llm_service
        self.foreshadowing_repo = foreshadowing_repo
        self.triple_repository = triple_repository
        self.knowledge_service = knowledge_service
        self.chapter_indexing_service = chapter_indexing_service
        self.storyline_repository = storyline_repository
        self.chapter_repository = chapter_repository
        self.plot_arc_repository = plot_arc_repository
        self.narrative_event_repository = narrative_event_repository
        self._settings = get_background_task_settings()
        self._stopping = threading.Event()

        self._queue = queue.Queue(maxsize=self._settings.queue_max_size)  # 防队列无限增长
        self._workers: list[threading.Thread] = []
        for i in range(self._settings.worker_count):
            w = threading.Thread(target=self._worker_loop, daemon=True, name=f"bg-task-worker-{i}")
            w.start()
            self._workers.append(w)
        logger.info("BackgroundTaskService started with %d worker threads", self._settings.worker_count)

    async def submit_task(self, task_type, novel_id, chapter_id, payload):
        """队列饱和时向生产者施加背压，不阻塞事件循环或静默丢弃章末同步。"""
        task = BackgroundTask(
            task_id=str(uuid.uuid4()), task_type=task_type,
            novel_id=novel_id, chapter_id=chapter_id, payload=payload,
        )
        while not self._stopping.is_set():
            try:
                self._queue.put_nowait(task)
                return
            except queue.Full:
                await asyncio.sleep(0.1)
        raise RuntimeError("后台任务服务已停止")

    def shutdown(self) -> None:
        """Signal worker threads to stop and wait briefly for their loops to exit."""
        if self._stopping.is_set():
            return
        self._stopping.set()
        for _ in self._workers:
            try:
                self._queue.put_nowait(None)
            except queue.Full:
                break
        for worker in self._workers:
            worker.join(timeout=self._settings.worker_join_timeout_seconds)

    def _worker_loop(self):
        """工作线程主循环（持有持久事件循环，避免 asyncio.run() 每次重建）"""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            while True:
                try:
                    task = self._queue.get(timeout=self._settings.queue_get_timeout_seconds)
                except queue.Empty:
                    if self._stopping.is_set():
                        break
                    continue
                try:
                    if task is None:
                        break
                    loop.run_until_complete(self._execute_with_retry_async(task))
                except Exception:
                    logger.exception("[BG] Worker loop error")
                finally:
                    self._queue.task_done()
        finally:
            try:
                close = getattr(self.llm_service, "close_worker_clients", None)
                if close:
                    loop.run_until_complete(close())
                loop.run_until_complete(loop.shutdown_asyncgens())
            finally:
                loop.close()

    async def _execute_with_retry_async(self, task, max_retries=None):
        """执行任务（带异步重试，不阻塞工作线程）"""
        resolved_max_retries = self._settings.task_max_retries if max_retries is None else max_retries
        for attempt in range(resolved_max_retries + 1):
            try:
                await self._execute_task_async(task)
                return
            except Exception as e:
                if attempt == resolved_max_retries:
                    logger.error(f"[BG] 任务最终失败 {task.task_type.value}：{e}")
                else:
                    wait = background_task_retry_delay(attempt, self._settings)
                    logger.warning(f"[BG] 任务失败，{wait}s 后重试：{e}")
                    await asyncio.sleep(wait)  # 异步等待，不阻塞工作线程

    async def _execute_task_async(self, task):
        """分发任务到具体处理器（异步）"""
        if task.task_type == TaskType.VOICE_ANALYSIS:
            self._handle_voice_analysis(task)
        elif task.task_type == TaskType.EXTRACT_BUNDLE:
            await self._handle_extract_bundle_async(task)

    def _handle_voice_analysis(self, task):
        """文风分析处理器"""
        if not self.voice_drift_service:
            return
        content = task.payload.get("content", "")
        chapter_number = task.payload.get("chapter_number", 0)
        if not content:
            return

        self.voice_drift_service.score_chapter(
            novel_id=task.novel_id.value,
            chapter_number=chapter_number,
            content=content
        )
        logger.info(f"[BG] 文风分析完成：第 {chapter_number} 章")

    async def _handle_extract_bundle_async(self, task):
        """章末 bundle：一次 LLM → 叙事落库 + 三元组 + 伏笔 + 故事线 + 张力 + 对话 + 向量。

        使用当前线程的持久事件循环直接 await，不再 asyncio.run()。
        """
        if not self.llm_service or not self.knowledge_service:
            return
        content = (task.payload.get("content") or "").strip()
        chapter_number = int(task.payload.get("chapter_number") or 0)
        if not content:
            return

        from application.world.services.chapter_narrative_sync import sync_chapter_narrative_after_save

        await sync_chapter_narrative_after_save(
            task.novel_id.value,
            chapter_number,
            content,
            self.knowledge_service,
            self.chapter_indexing_service,
            self.llm_service,
            triple_repository=self.triple_repository,
            foreshadowing_repo=self.foreshadowing_repo,
            storyline_repository=self.storyline_repository,
            chapter_repository=self.chapter_repository,
            plot_arc_repository=self.plot_arc_repository,
            narrative_event_repository=self.narrative_event_repository,
            causal_edge_repository=getattr(self, 'causal_edge_repository', None),
            character_state_repository=getattr(self, 'character_state_repository', None),
            debt_repository=getattr(self, 'debt_repository', None),
            bible_repository=getattr(self, 'bible_repository', None),
        )
        logger.info(f"[BG] extract_bundle 完成：第 {chapter_number} 章")
