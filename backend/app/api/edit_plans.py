"""編集プランの作成・一覧・出力動画の中継配信。"""

import re
import uuid

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import DbSession, DispatcherDep, StorageDep
from app.models import EditPlan, Job, JobStatus, RenderOutput, RenderStatus, Video, VideoStatus
from app.schemas import (
    EditPlanAccepted,
    EditPlanCreate,
    EditPlanOut,
    RenderOutputOut,
)
from shared.constants import TASK_RENDER_VIDEO

router = APIRouter(prefix="/api", tags=["edit-plans"])

_RANGE_PATTERN = re.compile(r"bytes=(\d*)-(\d*)")


def _latest_video(session, project_id: uuid.UUID) -> Video | None:
    return session.scalars(
        select(Video)
        .where(Video.project_id == project_id)
        .order_by(Video.created_at.desc())
        .limit(1)
    ).first()


@router.post(
    "/projects/{project_id}/edit-plans",
    response_model=EditPlanAccepted,
    status_code=202,
)
def create_edit_plan(
    project_id: uuid.UUID,
    body: EditPlanCreate,
    session: DbSession,
    dispatcher: DispatcherDep,
) -> EditPlanAccepted:
    video = _latest_video(session, project_id)
    if video is None:
        raise HTTPException(status_code=400, detail="先に動画をアップロードしてください")
    if video.status != VideoStatus.ANALYZED:
        raise HTTPException(status_code=400, detail="先にシーン解析を完了してください")

    plan = EditPlan(
        video_id=video.id,
        target_duration=body.target_duration,
        editing_style=body.editing_style,
    )
    session.add(plan)
    session.flush()

    job = Job(
        task_name=TASK_RENDER_VIDEO,
        status=JobStatus.QUEUED,
        resource_type="edit_plan",
        resource_id=str(plan.id),
    )
    session.add(job)
    session.commit()

    dispatcher.send(
        TASK_RENDER_VIDEO,
        {
            "edit_plan_id": str(plan.id),
            "excluded_scene_ids": [str(scene_id) for scene_id in body.excluded_scene_ids],
        },
        str(job.id),
    )
    return EditPlanAccepted(job_id=job.id, edit_plan_id=plan.id)


@router.get(
    "/projects/{project_id}/edit-plans", response_model=list[EditPlanOut]
)
def list_edit_plans(
    project_id: uuid.UUID, session: DbSession
) -> list[EditPlanOut]:
    videos = select(Video.id).where(Video.project_id == project_id)
    plans = session.scalars(
        select(EditPlan)
        .where(EditPlan.video_id.in_(videos))
        .options(selectinload(EditPlan.segments))
        .order_by(EditPlan.created_at.desc())
    ).all()
    result = []
    for plan in plans:
        outputs = session.scalars(
            select(RenderOutput)
            .where(RenderOutput.edit_plan_id == plan.id)
            .order_by(RenderOutput.created_at.desc())
            .limit(1)
        ).all()
        data = EditPlanOut.model_validate(plan)
        data.render_output = (
            RenderOutputOut.model_validate(outputs[0]) if outputs else None
        )
        result.append(data)
    return result


@router.get("/render-outputs/{output_id}/video")
def stream_render_video(
    output_id: uuid.UUID,
    request: Request,
    session: DbSession,
    storage: StorageDep,
) -> Response:
    """出力動画をMinIOから中継する。Range指定（シーク）に対応する。"""
    output = session.get(RenderOutput, output_id)
    if (
        output is None
        or output.status != RenderStatus.COMPLETED
        or not output.storage_key
    ):
        raise HTTPException(status_code=404, detail="完成した出力動画がありません")
    try:
        data = storage.get_object(output.storage_key)
    except Exception as exc:  # noqa: BLE001 - ストレージ異常は404として扱う
        raise HTTPException(status_code=404, detail="出力動画を取得できません") from exc

    total = len(data)
    headers = {"Accept-Ranges": "bytes"}
    match = _RANGE_PATTERN.match(request.headers.get("range") or "")
    if match and (match.group(1) or match.group(2)):
        start = int(match.group(1) or 0)
        end = int(match.group(2)) if match.group(2) else total - 1
        if start >= total:
            return Response(
                status_code=416,
                headers={"Content-Range": f"bytes */{total}"},
            )
        end = min(end, total - 1)
        headers["Content-Range"] = f"bytes {start}-{end}/{total}"
        return Response(
            content=data[start : end + 1],
            status_code=206,
            media_type="video/mp4",
            headers=headers,
        )
    return Response(content=data, media_type="video/mp4", headers=headers)
