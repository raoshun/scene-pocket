"""編集プランスキーマの検証。"""

import pytest
from pydantic import ValidationError

from shared.schemas import EditPlanData, EditSegmentData


def test_valid_plan() -> None:
    plan = EditPlanData(
        target_duration=30,
        segments=[
            EditSegmentData(
                scene_id="scene-001",
                source_start=0,
                source_end=10,
                output_duration=10,
                reason="冒頭",
            )
        ],
    )
    assert plan.segments[0].source_end == 10


def test_invalid_segment_range() -> None:
    with pytest.raises(ValidationError):
        EditSegmentData(
            scene_id="s", source_start=5, source_end=5, output_duration=1
        )


def test_empty_segments_rejected() -> None:
    with pytest.raises(ValidationError):
        EditPlanData(target_duration=30, segments=[])
