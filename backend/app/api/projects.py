"""プロジェクト CRUD・アップロード・解析開始。"""

import logging
import posixpath
import uuid

from fastapi import APIRouter, HTTPException, Response, UploadFile
from sqlalchemy import select

from app.api.deps import DbSession, DispatcherDep, StorageDep
from app.models import Job, JobStatus, Project, Scene, SceneAnalysis, Video, VideoStatus
from app.schemas import (
    AnalyzeOut,
    ProjectCreate,
    ProjectOut,
    ProjectUpdate,
    UploadOut,
    VideoOut,
)
from app.schemas.project import SceneOut
from shared.constants import TASK_ANALYZE_VIDEO

router = APIRouter(prefix="/api/projects", tags=["projects"])

logger = logging.getLogger(__name__)

_ALLOWED_CONTENT_TYPES = ("video/", "application/octet-stream")


def _get_project(session, project_id: uuid.UUID) -> Project:
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="プロジェクトが見つかりません")
    return project


@router.get("", response_model=list[ProjectOut])
def list_projects(session: DbSession) -> list[Project]:
    return list(session.scalars(select(Project).order_by(Project.created_at.desc())))


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectCreate, session: DbSession) -> Project:
    project = Project(name=body.name)
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: uuid.UUID, session: DbSession) -> Project:
    return _get_project(session, project_id)


@router.patch("/{project_id}", response_model=ProjectOut)
def rename_project(
    project_id: uuid.UUID, body: ProjectUpdate, session: DbSession
) -> Project:
    project = _get_project(session, project_id)
    project.name = body.name
    session.commit()
    session.refresh(project)
    return project


@router.delete("/{project_id}", status_code=204)
def delete_project(
    project_id: uuid.UUID, session: DbSession, storage: StorageDep
) -> None:
    project = _get_project(session, project_id)
    # DBのCASCADE削除に先立ち、オブジェクトストレージ上のファイルを削除する。
    # メインサムネイルはworker/pipeline/analyze.pyと同じキー規則で復元する
    # （DBに保持していないため、規則が変わったら両方を直す）
    videos = list(
        session.scalars(select(Video).where(Video.project_id == project_id))
    )
    thumbnail_keys = session.scalars(
        select(Scene.thumbnail_key)
        .join(Video, Scene.video_id == Video.id)
        .where(Video.project_id == project_id, Scene.thumbnail_key.is_not(None))
    ).all()
    keys = [
        *(v.storage_key for v in videos),
        *(f"{project_id}/thumbnails/{v.id}_main.jpg" for v in videos),
        *thumbnail_keys,
    ]
    for key in keys:
        storage.delete_object(key)
    session.delete(project)
    session.commit()


@router.post("/{project_id}/upload", response_model=UploadOut, status_code=201)
def upload_video(
    project_id: uuid.UUID,
    file: UploadFile,
    session: DbSession,
    storage: StorageDep,
) -> UploadOut:
    from app.core.config import get_settings

    _get_project(session, project_id)

    if file.content_type and not file.content_type.startswith(_ALLOWED_CONTENT_TYPES):
        raise HTTPException(status_code=415, detail="動画ファイルのみ受け付けます")

    max_bytes = get_settings().upload_max_mb * 1024 * 1024
    data = file.file.read()
    if len(data) == 0:
        raise HTTPException(status_code=400, detail="空のファイルです")
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail="ファイルが大きすぎます")

    video = Video(
        project_id=project_id,
        original_filename=file.filename or "video.mov",
        storage_key="",
        mime_type=file.content_type,
        size_bytes=len(data),
    )
    session.add(video)
    session.flush()
    # docs/storage.md の配置 + 同一プロジェクト複数動画を区別するため動画IDを含める
    key = posixpath.normpath(f"{project_id}/source/{video.id}_{video.original_filename}")
    storage.put_object(key, data, file.content_type or "application/octet-stream")
    video.storage_key = key
    session.commit()
    session.refresh(video)
    return UploadOut(video=VideoOut.model_validate(video))


@router.post("/{project_id}/analyze", response_model=AnalyzeOut, status_code=202)
def analyze_project(
    project_id: uuid.UUID,
    session: DbSession,
    dispatcher: DispatcherDep,
) -> AnalyzeOut:
    _get_project(session, project_id)

    video = session.scalars(
        select(Video)
        .where(Video.project_id == project_id)
        .order_by(Video.created_at.desc())
        .limit(1)
    ).first()
    if video is None:
        raise HTTPException(status_code=400, detail="先に動画をアップロードしてください")

    job = Job(
        task_name=TASK_ANALYZE_VIDEO,
        status=JobStatus.QUEUED,
        resource_type="video",
        resource_id=str(video.id),
    )
    session.add(job)
    video.status = VideoStatus.ANALYZING
    session.commit()

    dispatcher.send(TASK_ANALYZE_VIDEO, {"video_id": str(video.id)}, str(job.id))
    return AnalyzeOut(job_id=job.id, video_id=video.id)


@router.get("/{project_id}/scenes", response_model=list[SceneOut])
def list_scenes(project_id: uuid.UUID, session: DbSession) -> list[SceneOut]:
    _get_project(session, project_id)
    rows = session.execute(
        select(Scene, SceneAnalysis)
        .outerjoin(SceneAnalysis, SceneAnalysis.scene_id == Scene.id)
        .where(
            Scene.video_id.in_(select(Video.id).where(Video.project_id == project_id))
        )
        .order_by(Scene.video_id, Scene.index)
    ).all()
    return [
        SceneOut(
            id=scene.id,
            index=scene.index,
            start_seconds=scene.start_seconds,
            end_seconds=scene.end_seconds,
            thumbnail_key=scene.thumbnail_key,
            description=analysis.description if analysis else None,
            event_value=analysis.event_value if analysis else None,
            confidence=analysis.confidence if analysis else None,
        )
        for scene, analysis in rows
    ]


@router.get("/{project_id}/scenes/{scene_id}/thumbnail")
def scene_thumbnail(
    project_id: uuid.UUID,
    scene_id: uuid.UUID,
    session: DbSession,
    storage: StorageDep,
) -> Response:
    """workerが生成したシーンサムネイル（JPEG）をそのまま返す。

    MinIO はブラウザから直接到達できないため、API経由で中継する。
    """
    thumbnail_key = session.scalar(
        select(Scene.thumbnail_key)
        .join(Video, Scene.video_id == Video.id)
        .where(Scene.id == scene_id, Video.project_id == project_id)
    )
    if not thumbnail_key:
        raise HTTPException(status_code=404, detail="サムネイルが見つかりません")
    try:
        data = storage.get_object(thumbnail_key)
    except Exception:
        # 対象消失などストレージ側の高レベル失敗は、ブラウザには404として扱う
        logger.warning("サムネイルの読み込みに失敗: key=%s", thumbnail_key, exc_info=True)
        raise HTTPException(
            status_code=404, detail="サムネイルを読み込めません"
        ) from None
    return Response(
        content=data,
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=86400"},
    )
