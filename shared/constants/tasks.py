"""Celeryタスク名。バックエンドは send_task、ワーカーは name で参照する。"""

TASK_ANALYZE_VIDEO = "worker.analyze_video"
TASK_RENDER_VIDEO = "worker.render_video"  # 編集プラン生成 + FFmpegレンダリング

VIDEO_TASK_NAMES: frozenset[str] = frozenset({TASK_ANALYZE_VIDEO, TASK_RENDER_VIDEO})
