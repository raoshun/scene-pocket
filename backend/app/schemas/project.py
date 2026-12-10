"""プロジェクト関連スキーマ。"""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models import VideoStatus


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class ProjectUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    created_at: datetime
    updated_at: datetime


class VideoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    original_filename: str
    status: VideoStatus
    duration_seconds: float | None
    width: int | None
    height: int | None
    size_bytes: int | None
    created_at: datetime


class UploadOut(BaseModel):
    video: VideoOut


class AnalyzeOut(BaseModel):
    job_id: uuid.UUID
    video_id: uuid.UUID


class SceneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    index: int
    start_seconds: float
    end_seconds: float
    thumbnail_key: str | None
    description: str | None = None
    event_value: int | None = None
    confidence: float | None = None
    transcript: str | None = None
