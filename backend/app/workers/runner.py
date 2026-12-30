from __future__ import annotations

import asyncio
import logging
import os
import socket
import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import AppError, ErrorCode
from app.db.base import utcnow
from app.models.enums import TaskStatus
from app.models.task import AnalysisTask
from app.models.ticket import Ticket
from app.services.analysis_service import load_analysis_context, run_analysis


logger = logging.getLogger("app.workers")


@dataclass(slots=True)
class ClaimedTask:
    task_id: str
    attempts: int
    worker_id: str


@dataclass(slots=True)
class WorkerHandle:
    runner: "AnalysisWorker"
    task: asyncio.Task


class AnalysisWorker:
    def __init__(self, app) -> None:
        self.app = app
        self.settings = app.state.settings
        self.session_factory: async_sessionmaker[AsyncSession] = app.state.session_factory
        self.stop_event = asyncio.Event()
        self.worker_id = f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"

    async def recover_stale(self) -> int:
        now = utcnow()
        cutoff = now - timedelta(seconds=self.settings.worker_stale_seconds)
        async with self.session_factory() as session:
            tasks = (
                await session.scalars(
                    select(AnalysisTask)
                    .where(
                        AnalysisTask.status == TaskStatus.RUNNING.value,
                        or_(
                            AnalysisTask.heartbeat_at.is_(None),
                            AnalysisTask.heartbeat_at < cutoff,
                        ),
                    )
                    .order_by(AnalysisTask.created_at.asc())
                    .limit(20)
                    .with_for_update(skip_locked=True)
                )
            ).all()
            for task in tasks:
                if task.attempts >= self.settings.analysis_max_attempts:
                    task.status = TaskStatus.FAILED.value
                    task.error_code = int(ErrorCode.INTERNAL_ERROR)
                    task.error = "worker 心跳超时，任务未能完成"
                    task.finished_at = now
                else:
                    task.status = TaskStatus.PENDING.value
                    task.worker_id = None
                    task.heartbeat_at = None
                    task.started_at = None
                    task.error_code = None
                    task.error = None
                logger.warning("recovered stale analysis task task_id=%s", task.task_id)
            if tasks:
                await session.commit()
        return len(tasks)

    async def claim(self) -> ClaimedTask | None:
        async with self.session_factory() as session:
            task = await session.scalar(
                select(AnalysisTask)
                .where(AnalysisTask.status == TaskStatus.PENDING.value)
                .order_by(AnalysisTask.created_at.asc(), AnalysisTask.id.asc())
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if task is None:
                return None
            now = utcnow()
            task.status = TaskStatus.RUNNING.value
            task.attempts += 1
            task.worker_id = self.worker_id
            task.heartbeat_at = now
            task.started_at = now
            task.finished_at = None
            task.error_code = None
            task.error = None
            await session.commit()
            return ClaimedTask(task_id=task.task_id, attempts=task.attempts, worker_id=self.worker_id)

    async def _heartbeat(self, claimed: ClaimedTask) -> None:
        interval = self.settings.worker_heartbeat_seconds
        while True:
            try:
                await asyncio.wait_for(self.stop_event.wait(), timeout=interval)
                return
            except TimeoutError:
                pass
            try:
                async with self.session_factory() as session:
                    await session.execute(
                        update(AnalysisTask)
                        .where(
                            AnalysisTask.task_id == claimed.task_id,
                            AnalysisTask.status == TaskStatus.RUNNING.value,
                            AnalysisTask.worker_id == claimed.worker_id,
                            AnalysisTask.attempts == claimed.attempts,
                        )
                        .values(heartbeat_at=utcnow())
                    )
                    await session.commit()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("analysis heartbeat failed task_id=%s", claimed.task_id, exc_info=True)

    async def _fail(self, claimed: ClaimedTask, code: int, message: str) -> None:
        async with self.session_factory() as session:
            await session.execute(
                update(AnalysisTask)
                .where(
                    AnalysisTask.task_id == claimed.task_id,
                    AnalysisTask.status == TaskStatus.RUNNING.value,
                    AnalysisTask.worker_id == claimed.worker_id,
                    AnalysisTask.attempts == claimed.attempts,
                )
                .values(
                    status=TaskStatus.FAILED.value,
                    error_code=int(code),
                    error=(message or "分析任务失败")[:1000],
                    finished_at=utcnow(),
                )
            )
            await session.commit()

    async def _requeue_after_cancel(self, claimed: ClaimedTask) -> None:
        try:
            async with self.session_factory() as session:
                task = await session.scalar(
                    select(AnalysisTask)
                    .where(
                        AnalysisTask.task_id == claimed.task_id,
                        AnalysisTask.status == TaskStatus.RUNNING.value,
                        AnalysisTask.worker_id == claimed.worker_id,
                        AnalysisTask.attempts == claimed.attempts,
                    )
                    .with_for_update()
                )
                if task is None:
                    return
                if task.attempts >= self.settings.analysis_max_attempts:
                    task.status = TaskStatus.FAILED.value
                    task.error_code = int(ErrorCode.INTERNAL_ERROR)
                    task.error = "worker 停止且达到最大尝试次数"
                    task.finished_at = utcnow()
                else:
                    task.status = TaskStatus.PENDING.value
                    task.worker_id = None
                    task.heartbeat_at = None
                    task.started_at = None
                await session.commit()
        except Exception:
            logger.warning("requeue after cancel failed task_id=%s", claimed.task_id, exc_info=True)

    async def _persist_success(self, claimed: ClaimedTask, result: dict) -> bool:
        async with self.session_factory() as session:
            task = await session.scalar(
                select(AnalysisTask)
                .where(AnalysisTask.task_id == claimed.task_id)
                .with_for_update()
            )
            if (
                task is None
                or task.status != TaskStatus.RUNNING.value
                or task.worker_id != claimed.worker_id
                or task.attempts != claimed.attempts
            ):
                logger.warning("lost analysis task fence task_id=%s", claimed.task_id)
                return False
            ticket = await session.scalar(
                select(Ticket).where(Ticket.id == task.ticket_id).with_for_update()
            )
            if ticket is None or ticket.is_deleted:
                task.status = TaskStatus.FAILED.value
                task.error_code = int(ErrorCode.TICKET_DELETED)
                task.error = "工单已删除，分析结果未写入"
                task.finished_at = utcnow()
                await session.commit()
                return True
            task.status = TaskStatus.DONE.value
            task.result = result
            task.error_code = None
            task.error = None
            task.finished_at = utcnow()
            ticket.ai_analysis = result
            await session.commit()
            return True

    async def process(self, claimed: ClaimedTask) -> None:
        heartbeat_task = asyncio.create_task(self._heartbeat(claimed))
        try:
            context = await load_analysis_context(self.session_factory, claimed.task_id)
            result = await run_analysis(
                context,
                settings=self.settings,
                session_factory=self.session_factory,
                embeddings=self.app.state.embedding_provider,
                vector_store=self.app.state.vector_store,
                chat_model=self.app.state.chat_model,
            )
            await self._persist_success(claimed, result)
        except asyncio.CancelledError:
            await self._requeue_after_cancel(claimed)
            raise
        except AppError as exc:
            await self._fail(claimed, exc.code, exc.message)
            logger.info("analysis task failed task_id=%s code=%s", claimed.task_id, int(exc.code))
        except Exception as exc:
            logger.exception("analysis task crashed task_id=%s", claimed.task_id)
            await self._fail(claimed, int(ErrorCode.INTERNAL_ERROR), "分析任务执行失败")
        finally:
            heartbeat_task.cancel()
            await asyncio.gather(heartbeat_task, return_exceptions=True)

    async def run(self) -> None:
        logger.info("analysis worker started worker_id=%s", self.worker_id)
        try:
            while not self.stop_event.is_set():
                try:
                    await self.recover_stale()
                    claimed = await self.claim()
                    if claimed is not None:
                        await self.process(claimed)
                        continue
                except asyncio.CancelledError:
                    raise
                except Exception:
                    logger.exception("analysis worker loop error")
                try:
                    await asyncio.wait_for(
                        self.stop_event.wait(),
                        timeout=self.settings.worker_poll_interval_seconds,
                    )
                except TimeoutError:
                    pass
        except asyncio.CancelledError:
            logger.info("analysis worker cancelled worker_id=%s", self.worker_id)
            raise
        finally:
            logger.info("analysis worker stopped worker_id=%s", self.worker_id)


def start_worker(app) -> WorkerHandle:
    runner = AnalysisWorker(app)
    task = asyncio.create_task(runner.run(), name="analysis-worker")
    app.state.worker = runner
    return WorkerHandle(runner=runner, task=task)


async def stop_worker(handle: WorkerHandle) -> None:
    handle.runner.stop_event.set()
    if not handle.task.done():
        handle.task.cancel()
    try:
        await handle.task
    except asyncio.CancelledError:
        pass

