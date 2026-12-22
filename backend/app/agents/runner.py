import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from collections.abc import Callable
from threading import BoundedSemaphore, RLock

import structlog
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.models.investigation import InvestigationStatus
from app.services.investigation_store import InvestigationStore

logger = structlog.get_logger(__name__)


class InvestigationRunner:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        max_pending: int | None = None,
        worker: Callable[[uuid.UUID], None] | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._capacity = BoundedSemaphore(
            (max_pending if max_pending is not None else get_settings().investigation_max_pending) + 1
        )
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="opspilot-investigation")
        self._lock = RLock()
        self._active: set[uuid.UUID] = set()
        self._closed = False
        self._worker = worker or self._execute

    def submit(self, investigation_id: uuid.UUID) -> bool:
        if not self._capacity.acquire(blocking=False):
            return False
        with self._lock:
            if self._closed or investigation_id in self._active:
                self._capacity.release()
                return False
            self._active.add(investigation_id)
            try:
                future: Future[None] = self._executor.submit(self._worker, investigation_id)
            except RuntimeError:
                self._active.discard(investigation_id)
                self._capacity.release()
                return False
            future.add_done_callback(lambda completed: self._finished(investigation_id, completed))
        return True

    def is_active(self, investigation_id: uuid.UUID) -> bool:
        with self._lock:
            return investigation_id in self._active

    def fail_orphaned(self, investigation_id: uuid.UUID) -> bool:
        return InvestigationStore(self._session_factory).fail_orphaned(investigation_id)

    def shutdown(self) -> None:
        with self._lock:
            self._closed = True
        self._executor.shutdown(wait=True, cancel_futures=False)

    def _execute(self, investigation_id: uuid.UUID) -> None:
        from app.agents.workflow import execute_investigation

        execute_investigation(investigation_id, self._session_factory)

    def _finished(self, investigation_id: uuid.UUID, future: Future[None]) -> None:
        with self._lock:
            self._active.discard(investigation_id)
            self._capacity.release()
        error = future.exception()
        if error is not None:
            logger.error(
                "investigation worker raised an uncaught error",
                investigation_id=str(investigation_id),
                error_type=type(error).__name__,
            )
            try:
                InvestigationStore(self._session_factory).complete(
                    investigation_id,
                    status=InvestigationStatus.FAILED,
                    error=f"worker_error: {type(error).__name__}",
                )
            except Exception:
                logger.exception(
                    "failed to persist uncaught investigation worker error",
                    investigation_id=str(investigation_id),
                )
