"""編集プランAPIのテスト。"""

import uuid

from app.models import (
    EditPlan,
    EditSegment,
    Project,
    RenderOutput,
    RenderStatus,
    Video,
    VideoStatus,
)


def _video(session, status: VideoStatus = VideoStatus.ANALYZED) -> tuple[Project, Video]:
    project = Project(name="テスト")
    session.add(project)
    session.flush()
    video = Video(
        project_id=project.id,
        original_filename="a.mp4",
        storage_key=f"{project.id}/source/a.mp4",
        status=status,
    )
    session.add(video)
    session.commit()
    return project, video


def test_動画がなければ編集プラン作成は400(client):
    client_json = client.post("/api/projects", json={"name": "から"})
    assert client_json.status_code == 201
    resp = client.post(
        f"/api/projects/{client_json.json()['id']}/edit-plans",
        json={"target_duration": 30},
    )
    assert resp.status_code == 400


def test_解析前なら編集プラン作成は400(client, session):
    project, _ = _video(session, status=VideoStatus.PENDING)
    resp = client.post(
        f"/api/projects/{project.id}/edit-plans",
        json={"target_duration": 30},
    )
    assert resp.status_code == 400


def test_編集プラン作成でジョブが投入される(client, session, fake_dispatcher):
    project, video = _video(session)
    resp = client.post(
        f"/api/projects/{project.id}/edit-plans",
        json={"target_duration": 30, "editing_style": "highlight"},
    )
    assert resp.status_code == 202
    body = resp.json()
    plan = session.get(EditPlan, uuid.UUID(body["edit_plan_id"]))
    assert plan is not None
    assert plan.video_id == video.id
    assert plan.target_duration == 30
    assert plan.editing_style == "highlight"
    assert fake_dispatcher.sent == [
        {
            "task_name": "worker.render_video",
            "args": {"edit_plan_id": str(plan.id), "excluded_scene_ids": []},
            "task_id": body["job_id"],
        }
    ]


def test_見送りシーンをタスク引き数に含める(client, session, fake_dispatcher):
    project, _ = _video(session)
    excluded_id = str(uuid.uuid4())
    resp = client.post(
        f"/api/projects/{project.id}/edit-plans",
        json={"target_duration": 30, "excluded_scene_ids": [excluded_id]},
    )
    assert resp.status_code == 202
    assert fake_dispatcher.sent[0]["args"]["excluded_scene_ids"] == [excluded_id]


def test_存在しないスタイルは422(client, session):
    project, _ = _video(session)
    resp = client.post(
        f"/api/projects/{project.id}/edit-plans",
        json={"target_duration": 30, "editing_style": "jazz"},
    )
    assert resp.status_code == 422


def test_編集プラン一覧に区間とレンダリング結果が付く(client, session):
    project, video = _video(session)
    plan = EditPlan(video_id=video.id, target_duration=20.0)
    session.add(plan)
    session.flush()
    session.add(
        EditSegment(
            edit_plan_id=plan.id,
            order_index=0,
            source_start=1.0,
            source_end=5.0,
            output_duration=4.0,
            reason="冒頭",
        )
    )
    session.add(
        RenderOutput(
            edit_plan_id=plan.id,
            status=RenderStatus.COMPLETED,
            storage_key="k.mp4",
            duration_seconds=4.0,
            size_bytes=123,
        )
    )
    session.commit()

    resp = client.get(f"/api/projects/{project.id}/edit-plans")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    assert body[0]["editing_style"] == "auto"
    assert body[0]["segments"][0]["reason"] == "冒頭"
    assert body[0]["render_output"]["status"] == "completed"
    assert body[0]["render_output"]["id"]


def test_中継エンドポイントが動画とRangeを返す(client, session, fake_storage):
    project, video = _video(session)
    plan = EditPlan(video_id=video.id, target_duration=20.0)
    session.add(plan)
    session.flush()
    output = RenderOutput(
        edit_plan_id=plan.id,
        status=RenderStatus.COMPLETED,
        storage_key="renders/out.mp4",
    )
    session.add(output)
    session.commit()
    fake_storage.objects["renders/out.mp4"] = b"0123456789"

    resp = client.get(f"/api/render-outputs/{output.id}/video")
    assert resp.status_code == 200
    assert resp.content == b"0123456789"
    assert resp.headers["Accept-Ranges"] == "bytes"

    resp = client.get(
        f"/api/render-outputs/{output.id}/video", headers={"Range": "bytes=2-4"}
    )
    assert resp.status_code == 206
    assert resp.content == b"234"
    assert resp.headers["Content-Range"] == "bytes 2-4/10"

    resp = client.get(
        f"/api/render-outputs/{output.id}/video", headers={"Range": "bytes=99-"}
    )
    assert resp.status_code == 416


def test_未完了の出力動画の中継は404(client, session):
    project, video = _video(session)
    plan = EditPlan(video_id=video.id, target_duration=20.0)
    session.add(plan)
    session.flush()
    output = RenderOutput(edit_plan_id=plan.id, status=RenderStatus.RENDERING)
    session.add(output)
    session.commit()
    resp = client.get(f"/api/render-outputs/{output.id}/video")
    assert resp.status_code == 404
