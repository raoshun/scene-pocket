"""解析進捗の jobs テーブルへの反映。"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import sessionmaker

from app.core.db import get_engine
from app.models import Job, JobStatus


class ProgressReporter:
    """Celeryタスクの進捗をJob行へ書き込む。テストではフェイクに差し替える。"""

    def __init__(
        self,
        job_id: uuid.UUID | None,
        session_factory: sessionmaker | None = None,
    ) -> None:
        self._job_id = job_id
        self._factory = session_factory

    def _sessions(self) -> sessionmaker:
        if self._factory is None:
            self._factory = sessionmaker(bind=get_engine(), expire_on_commit=False)
        return self._factory

    def begin(self) -> None:
        self._update(status=JobStatus.RUNNING, progress=0.0, step=None, message=None)

    def step(self, percent: float, step: str, message: str | None = None) -> None:
        self._update(progress=percent, step=step, message=message)

    def succeed(self) -> None:
        self._update(
            status=JobStatus.SUCCEEDED, progress=100.0, step="完了", message=None
        )

    def fail(self, error: str) -> None:
        self._update(
            status=JobStatus.FAILED, progress=100.0, step="失敗", error=error
        )

    def _update(self, **fields) -> None:
        if self._job_id is None:
            return
        with self._sessions()() as session:
            job = session.get(Job, self._job_id)
            if job is None:
                return
            if "status" in fields:
                job.status = fields["status"]
                if fields["status"] == JobStatus.RUNNING:
                    job.started_at = datetime.now(UTC)
                if fields["status"] in (
                    JobStatus.SUCCEEDED,
                    JobStatus.FAILED,
                    JobStatus.CANCELLED,
                ):
                    job.finished_at = datetime.now(UTC)
            if "progress" in fields:
                job.progress = fields["progress"]
            if "step" in fields:
                job.step = fields["step"]
            if "message" in fields:
                job.message = fields["message"]
            if "error" in fields:
                job.error = fields["error"]
            session.commit()
