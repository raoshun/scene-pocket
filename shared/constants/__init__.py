"""バックエンド・ワーカー共通の定数。"""

from shared.constants.tasks import (
    TASK_ANALYZE_VIDEO,
    TASK_RENDER_VIDEO,
    VIDEO_TASK_NAMES,
)

__all__ = ["TASK_ANALYZE_VIDEO", "TASK_RENDER_VIDEO", "VIDEO_TASK_NAMES"]
