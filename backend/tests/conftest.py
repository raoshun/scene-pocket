"""テスト共通フィクスチャ。SQLiteインメモリでORM・APIを検証する。"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.db import Base, get_session
from app.core.storage import get_storage
from app.core.tasks import get_dispatcher
from app.main import create_app


class FakeStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.deleted: list[str] = []

    def put_object(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = data

    def get_object(self, key: str) -> bytes:
        if key not in self.objects:
            raise KeyError(key)
        return self.objects[key]

    def delete_object(self, key: str) -> None:
        self.objects.pop(key, None)
        self.deleted.append(key)

    def presigned_url(self, key: str, expires_seconds: int = 3600) -> str:
        return f"http://minio.test/scene-pocket/{key}"


class FakeDispatcher:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    def send(self, task_name: str, args: dict, task_id: str) -> None:
        self.sent.append({"task_name": task_name, "args": args, "task_id": task_id})


@pytest.fixture()
def engine() -> Engine:
    eng = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    # ON DELETE CASCADE を SQLite でも有効化し、本番（PostgreSQL）と同じ
    # 外部キー挙動をテストする
    @event.listens_for(eng, "connect")
    def _enable_fk(dbapi_conn, _record):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def session(engine: Engine) -> Session:
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    s = factory()
    yield s
    s.close()


@pytest.fixture()
def fake_storage() -> FakeStorage:
    return FakeStorage()


@pytest.fixture()
def fake_dispatcher() -> FakeDispatcher:
    return FakeDispatcher()


@pytest.fixture()
def client(
    engine: Engine, fake_storage: FakeStorage, fake_dispatcher: FakeDispatcher
) -> TestClient:
    app = create_app()
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_session():
        s = factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_storage] = lambda: fake_storage
    app.dependency_overrides[get_dispatcher] = lambda: fake_dispatcher
    return TestClient(app)
