"""ワーカーテスト共通フィクスチャ。外部コマンド・HTTP・MinIOはすべてフェイクにする。"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.db import Base
from app.models import Job, JobStatus, Project, Video
from worker.config import PipelineConfig, VisionConfig, WorkerConfig


@pytest.fixture()
def engine():
    eng = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def session(engine):
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    s = factory()
    yield s
    s.close()


@pytest.fixture()
def video(session):
    project = Project(name="テスト")
    session.add(project)
    session.flush()
    v = Video(
        project_id=project.id,
        original_filename="a.mov",
        storage_key=f"{project_id_str(project)}/source/v.mov",
        mime_type="video/mp4",
    )
    session.add(v)
    session.commit()
    return v


def project_id_str(project: Project) -> str:
    return str(project.id)


@pytest.fixture()
def job(session):
    j = Job(task_name="worker.analyze_video", status=JobStatus.QUEUED)
    session.add(j)
    session.commit()
    return j


@pytest.fixture()
def worker_config() -> WorkerConfig:
    return WorkerConfig(
        vision=VisionConfig(model="test-vlm", frames_per_scene=2, timeout_seconds=5),
        pipeline=PipelineConfig(max_scene_seconds=10.0, scene_detect_threshold=27.0),
    )


class FakeStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {"key": b""}

    def put_object(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = data

    def get_object(self, key: str) -> bytes:
        return b"fake-video"

    def presigned_url(self, key: str, expires_seconds: int = 3600) -> str:
        return f"http://minio.test/{key}"


@pytest.fixture()
def storage() -> FakeStorage:
    return FakeStorage()


class RecordingProgress:
    def __init__(self) -> None:
        self.events: list[tuple] = []

    def begin(self) -> None:
        self.events.append(("begin",))

    def step(self, percent: float, step: str, message: str | None = None) -> None:
        self.events.append(("step", percent, step, message))

    def succeed(self) -> None:
        self.events.append(("succeed",))

    def fail(self, error: str) -> None:
        self.events.append(("fail", error))


@pytest.fixture()
def progress() -> RecordingProgress:
    return RecordingProgress()
