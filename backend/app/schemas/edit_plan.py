"""編集プラン関連スキーマ。"""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models import RenderStatus


class EditPlanCreate(BaseModel):
    target_duration: float = Field(gt=0, le=3600, description="完成動画の目標秒数")
    editing_style: Literal["auto", "highlight", "flow"] = "auto"
    excluded_scene_ids: list[uuid.UUID] = Field(
        default_factory=list, description="生成に使わないシーン（採用で見送ったシーン）"
    )


class EditPlanAccepted(BaseModel):
    job_id: uuid.UUID
    edit_plan_id: uuid.UUID


class EditSegmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_index: int
    scene_id: uuid.UUID | None
    source_start: float
    source_end: float
    output_duration: float
    reason: str | None


class RenderOutputOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: RenderStatus
    duration_seconds: float | None
    size_bytes: int | None
    error_message: str | None


class EditPlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    video_id: uuid.UUID
    target_duration: float
    editing_style: str
    model_name: str | None
    created_at: datetime
    segments: list[EditSegmentOut]
    # 最新のレンダリング結果（未実施ならNone）
    render_output: RenderOutputOut | None = None
