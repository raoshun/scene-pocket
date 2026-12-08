"""Celeryアプリケーション定義。"""

from celery import Celery

from app.core.config import get_settings
from shared.constants import TASK_ANALYZE_VIDEO, TASK_RENDER_VIDEO

celery_app = Celery(
    "scene-pocket-worker",
    broker=get_settings().redis_url,
    backend=get_settings().redis_url,
)

celery_app.conf.update(
    task_always_eager=False,
    task_track_started=True,
    # SSEはDBの jobs テーブルを見るため、result backend は進捗に使用しない
    task_time_limit=3600,
    worker_prefetch_multiplier=1,
)

# タスク名は shared/constants で共有する（API側の send_task と一致させる）
celery_app.conf.task_routes = {
    TASK_ANALYZE_VIDEO: {"queue": "default"},
    TASK_RENDER_VIDEO: {"queue": "default"},
}

# ワーカー起動時に登録するタスクモジュール
celery_app.conf.imports = ("worker.tasks.analyze_video", "worker.tasks.render_video")
