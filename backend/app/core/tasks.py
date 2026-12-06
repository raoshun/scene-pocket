"""Celeryクライアント。API側はタスク定義をImportせず名前でディスパッチする。"""

from typing import Protocol

from celery import Celery

from app.core.config import get_settings


class TaskDispatcher(Protocol):
    def send(self, task_name: str, args: dict, task_id: str) -> None: ...


class CeleryDispatcher:
    def __init__(self) -> None:
        self._app = Celery("scene-pocket", broker=get_settings().redis_url)

    def send(self, task_name: str, args: dict, task_id: str) -> None:
        # ワーカー側で同じ task_id となるように明示する（Job行と紐付け）
        self._app.send_task(task_name, args=[args], task_id=task_id)


_dispatcher: CeleryDispatcher | None = None


def get_dispatcher() -> TaskDispatcher:
    """FastAPI依存注入用。テストでは差し替える。"""
    global _dispatcher
    if _dispatcher is None:
        _dispatcher = CeleryDispatcher()
    return _dispatcher
