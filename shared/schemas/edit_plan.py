"""LLMが生成する編集プランのスキーマ（docs/pipeline.md 対応）。"""

from pydantic import BaseModel, Field, model_validator


class EditSegmentData(BaseModel):
    scene_id: str
    source_start: float = Field(ge=0)
    source_end: float = Field(ge=0)
    output_duration: float = Field(gt=0)
    reason: str = ""

    @model_validator(mode="after")
    def check_range(self) -> "EditSegmentData":
        if self.source_end <= self.source_start:
            raise ValueError("source_end must be greater than source_start")
        return self


class EditPlanData(BaseModel):
    target_duration: float = Field(gt=0)
    segments: list[EditSegmentData] = Field(min_length=1)
