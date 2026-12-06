"""ジョブ状況取得とSSE進捗通知。"""

import asyncio
import json
import uuid

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import orm, select

from app.api.deps import DbSession
from app.core.db import get_engine
from app.models import Job, JobStatus
from app.schemas import JobOut

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

_TERMINAL = {JobStatus.SUCCEEDED, JobStatus.FAILED, JobStatus.CANCELLED}
_POLL_SECONDS = 1.0


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: uuid.UUID, session: DbSession) -> Job:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="ジョブが見つかりません")
    return job


@router.get("/{job_id}/events")
async def job_events(job_id: uuid.UUID) -> StreamingResponse:
    """ジョブ進捗をSSEで配信する。進捗はDBの jobs テーブルを見る（data-model.md 設計方針）。"""

    async def stream():
        session_factory = orm.sessionmaker()
        session_factory.configure(bind=get_engine())
        last_body: str | None = None
        while True:
            with session_factory() as session:
                job = session.execute(
                    select(Job).where(Job.id == job_id)
                ).scalar_one_or_none()
                if job is None:
                    yield _sse("error", {"detail": "ジョブが見つかりません"})
                    return
                body = JobOut.model_validate(job).model_dump_json()
                terminal = job.status in _TERMINAL
            if body != last_body:
                yield _sse("progress", json.loads(body))
                last_body = body
            if terminal:
                yield _sse("done", json.loads(body))
                return
            await asyncio.sleep(_POLL_SECONDS)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
