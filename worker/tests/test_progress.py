"""進捗報告のテスト。"""

from uuid import uuid4

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.models import Job, JobStatus
from worker.progress import ProgressReporter


@pytest.fixture()
def reporter_factory(session: Session, engine):
    def make(job: Job | None = None) -> ProgressReporter:
        job_id = job.id if job else uuid4()
        return ProgressReporter(job_id, session_factory=sessionmaker(bind=engine))

    return make


def test_進捗がJobへ書き込まれる(session: Session, job: Job, reporter_factory) -> None:
    reporter = reporter_factory(job)
    reporter.begin()
    reporter.step(75.0, "シーン解析", "3/8")
    reporter.succeed()

    session.refresh(job)
    assert job.status == JobStatus.SUCCEEDED
    assert job.progress == 100.0
    assert job.started_at is not None
    assert job.finished_at is not None


def test_失敗が記録される(session: Session, job: Job, reporter_factory) -> None:
    reporter_factory(job).fail("Ollama 接続失敗")
    session.refresh(job)
    assert job.status == JobStatus.FAILED
    assert "Ollama" in job.error


def test_不明ジョブでも例外にならない(reporter_factory) -> None:
    reporter_factory().step(10.0, "ダウンロード")  # 例外にならないこと
