"""ジョブ関連スキーマ。"""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models import JobStatus


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_name: str
    status: JobStatus
    progress: float
    step: str | None
    message: str | None
    error: str | None
    resource_type: str | None
    resource_id: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
