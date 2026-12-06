"""シーン検出・解析結果。"""

import uuid

from sqlalchemy import JSON, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class Scene(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "scenes"

    video_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # 動画内の並び順（0始まり）
    index: Mapped[int] = mapped_column(Integer, nullable=False)
    start_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    thumbnail_key: Mapped[str | None] = mapped_column(String(1000))

    analysis: Mapped["SceneAnalysis | None"] = relationship(
        back_populates="scene", uselist=False
    )


class SceneAnalysis(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """VLMによるシーン単位の解析結果（再実行時は上書き）。"""

    __tablename__ = "scene_analyses"

    scene_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scenes.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    subjects: Mapped[list] = mapped_column(JSON, default=list)
    actions: Mapped[list] = mapped_column(JSON, default=list)
    emotions: Mapped[list] = mapped_column(JSON, default=list)
    visual_quality: Mapped[int | None] = mapped_column(Integer)
    event_value: Mapped[int | None] = mapped_column(Integer)
    confidence: Mapped[float | None] = mapped_column(Float)
    # VLMの生の出力。再検証用に残す
    raw_output: Mapped[dict | None] = mapped_column(JSON)
    model_name: Mapped[str | None] = mapped_column(String(200))

    scene: Mapped["Scene"] = relationship(back_populates="analysis")


class AudioAnalysis(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """音声解析結果（将来フェーズ）。"""

    __tablename__ = "audio_analyses"

    video_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), index=True, nullable=False
    )
    language: Mapped[str | None] = mapped_column(String(20))
    # [{start, end, text}] のリスト
    segments: Mapped[list] = mapped_column(JSON, default=list)
    model_name: Mapped[str | None] = mapped_column(String(200))
