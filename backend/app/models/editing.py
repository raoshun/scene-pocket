"""編集プランと出力動画。"""

import enum
import uuid

from sqlalchemy import JSON, BigInteger, Enum, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class RenderStatus(str, enum.Enum):
    QUEUED = "queued"
    RENDERING = "rendering"
    COMPLETED = "completed"
    FAILED = "failed"


class EditPlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "edit_plans"

    video_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), index=True, nullable=False
    )
    target_duration: Mapped[float] = mapped_column(Float, nullable=False)
    # editing_style: auto / highlight / flow（config/profiles.yaml に対応）
    editing_style: Mapped[str] = mapped_column(String(50), default="auto", nullable=False)
    # LLMの生のプラン出力（検証・再生成用）
    raw_output: Mapped[dict | None] = mapped_column(JSON)
    model_name: Mapped[str | None] = mapped_column(String(200))

    segments: Mapped[list["EditSegment"]] = relationship(
        back_populates="plan", order_by="EditSegment.order_index"
    )
    render_outputs: Mapped[list["RenderOutput"]] = relationship(back_populates="plan")


class EditSegment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "edit_segments"

    edit_plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("edit_plans.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # プラン内の並び順（0始まり）
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)
    scene_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("scenes.id", ondelete="SET NULL"))
    source_start: Mapped[float] = mapped_column(Float, nullable=False)
    source_end: Mapped[float] = mapped_column(Float, nullable=False)
    output_duration: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500))

    plan: Mapped["EditPlan"] = relationship(back_populates="segments")


class RenderOutput(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "render_outputs"

    edit_plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("edit_plans.id", ondelete="CASCADE"), index=True, nullable=False
    )
    storage_key: Mapped[str | None] = mapped_column(String(1000))
    status: Mapped[RenderStatus] = mapped_column(
        Enum(RenderStatus, name="render_status"), default=RenderStatus.QUEUED, nullable=False
    )
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    error_message: Mapped[str | None] = mapped_column(String(1000))

    plan: Mapped["EditPlan"] = relationship(back_populates="render_outputs")
