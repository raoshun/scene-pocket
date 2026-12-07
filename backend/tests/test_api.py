"""プロジェクト・アップロード・解析・ジョブAPIのテスト。"""

import uuid

from sqlalchemy.orm import Session

from app.api import jobs as jobs_module
from app.models import Job, JobStatus, Scene, SceneAnalysis, Video, VideoStatus


def _create_project(client) -> str:
    resp = client.post("/api/projects", json={"name": "家族旅行"})
    assert resp.status_code == 201
    return resp.json()["id"]


class TestProjects:
    def test_crud(self, client):
        pid = _create_project(client)

        got = client.get(f"/api/projects/{pid}")
        assert got.status_code == 200
        assert got.json()["name"] == "家族旅行"

        listed = client.get("/api/projects").json()
        assert [p["id"] for p in listed] == [pid]

        assert client.delete(f"/api/projects/{pid}").status_code == 204
        assert client.get(f"/api/projects/{pid}").status_code == 404

    def test_name_required(self, client):
        assert client.post("/api/projects", json={"name": ""}).status_code == 422

    def test_rename(self, client):
        pid = _create_project(client)
        resp = client.patch(f"/api/projects/{pid}", json={"name": "おでかけ"})
        assert resp.status_code == 200
        assert resp.json()["name"] == "おでかけ"
        # 空名は拒否、存在しないプロジェクトは404
        assert client.patch(f"/api/projects/{pid}", json={"name": ""}).status_code == 422
        assert client.patch(f"/api/projects/{uuid.uuid4()}", json={"name": "x"}).status_code == 404

    def test_not_found(self, client):
        assert client.get(f"/api/projects/{uuid.uuid4()}").status_code == 404

    def test_delete_cascades_videos_scenes_and_objects(
        self, client, session, fake_storage
    ):
        """動画・シーンがあってもプロジェクト削除が成功し、子行とストレージが消えること。"""
        pid = _create_project(client)
        upload = client.post(
            f"/api/projects/{pid}/upload",
            files={"file": ("mov.mp4", b"fake-video", "video/mp4")},
        )
        assert upload.status_code == 201
        video = upload.json()["video"]
        # workerが書くメインサムネイルも模す
        main_thumb_key = f"{pid}/thumbnails/{video['id']}_main.jpg"
        fake_storage.put_object(main_thumb_key, b"jpeg", "image/jpeg")

        # シーンと解析結果はワーカーがDBへ直接書き込む想定のデータを模す
        scene = Scene(
            video_id=uuid.UUID(video["id"]),
            index=0,
            start_seconds=0.0,
            end_seconds=1.0,
            thumbnail_key=f"{pid}/thumbnails/0.jpg",
        )
        session.add(scene)
        session.flush()
        scene_id = scene.id
        session.add(SceneAnalysis(scene_id=scene.id, description="テスト"))
        session.commit()
        source_key = session.query(Video).one().storage_key

        assert client.delete(f"/api/projects/{pid}").status_code == 204

        assert client.get(f"/api/projects/{pid}").status_code == 404
        # identity map を経由せずDBの実体を確認する
        assert session.query(Scene).filter(Scene.id == scene_id).count() == 0
        assert (
            session.query(SceneAnalysis)
            .filter(SceneAnalysis.scene_id == scene_id)
            .count()
            == 0
        )
        assert session.query(Video).filter_by(project_id=uuid.UUID(pid)).count() == 0
        assert sorted(fake_storage.deleted) == sorted(
            [source_key, main_thumb_key, f"{pid}/thumbnails/0.jpg"]
        )


class TestUpload:
    def test_upload_creates_video_and_object(self, client, fake_storage, session):
        pid = _create_project(client)
        resp = client.post(
            f"/api/projects/{pid}/upload",
            files={"file": ("IMG_0001.mov", b"fake-movie-bytes", "video/mp4")},
        )
        assert resp.status_code == 201
        body = resp.json()["video"]
        assert body["original_filename"] == "IMG_0001.mov"
        assert body["status"] == "pending"
        assert body["size_bytes"] == len(b"fake-movie-bytes")

        video = session.get(Video, uuid.UUID(body["id"]))
        assert video is not None
        assert video.storage_key in fake_storage.objects
        assert fake_storage.objects[video.storage_key] == b"fake-movie-bytes"
        assert video.storage_key.startswith(f"{pid}/source/")

    def test_reject_non_video(self, client):
        pid = _create_project(client)
        resp = client.post(
            f"/api/projects/{pid}/upload",
            files={"file": ("note.txt", b"hello", "text/plain")},
        )
        assert resp.status_code == 415

    def test_reject_empty(self, client):
        pid = _create_project(client)
        resp = client.post(
            f"/api/projects/{pid}/upload",
            files={"file": ("empty.mov", b"", "video/mp4")},
        )
        assert resp.status_code == 400

    def test_unknown_project(self, client):
        resp = client.post(
            f"/api/projects/{uuid.uuid4()}/upload",
            files={"file": ("a.mov", b"x", "video/mp4")},
        )
        assert resp.status_code == 404


class TestAnalyze:
    def test_dispatches_celery_task(self, client, fake_dispatcher, session):
        pid = _create_project(client)
        vid = client.post(
            f"/api/projects/{pid}/upload",
            files={"file": ("a.mov", b"data", "video/mp4")},
        ).json()["video"]["id"]

        resp = client.post(f"/api/projects/{pid}/analyze")
        assert resp.status_code == 202
        job_id = resp.json()["job_id"]
        assert resp.json()["video_id"] == vid

        assert len(fake_dispatcher.sent) == 1
        sent = fake_dispatcher.sent[0]
        assert sent["task_name"] == "worker.analyze_video"
        assert sent["args"] == {"video_id": vid}
        assert sent["task_id"] == job_id

        job = session.get(Job, uuid.UUID(job_id))
        assert job is not None
        assert job.status == JobStatus.QUEUED
        assert job.resource_type == "video"

        video = session.get(Video, uuid.UUID(vid))
        assert video.status == VideoStatus.ANALYZING

    def test_requires_video(self, client):
        pid = _create_project(client)
        assert client.post(f"/api/projects/{pid}/analyze").status_code == 400


class TestJobs:
    def _make_job(self, session: Session, status: JobStatus) -> Job:
        job = Job(task_name="worker.analyze_video", status=status)
        session.add(job)
        session.commit()
        return job

    def test_get_job(self, client, session):
        job = self._make_job(session, JobStatus.RUNNING)
        resp = client.get(f"/api/jobs/{job.id}")
        assert resp.status_code == 200
        assert resp.json()["status"] == "running"

    def test_get_missing_job(self, client):
        assert client.get(f"/api/jobs/{uuid.uuid4()}").status_code == 404

    def test_sse_terminal(self, client, session, engine, monkeypatch):
        job = self._make_job(session, JobStatus.SUCCEEDED)
        monkeypatch.setattr(jobs_module, "get_engine", lambda: engine)
        resp = client.get(f"/api/jobs/{job.id}/events")
        assert resp.status_code == 200
        body = resp.text
        assert "event: progress" in body
        assert "event: done" in body

    def test_sse_missing_job(self, client, engine, monkeypatch):
        monkeypatch.setattr(jobs_module, "get_engine", lambda: engine)
        resp = client.get(f"/api/jobs/{uuid.uuid4()}/events")
        assert "event: error" in resp.text


class TestScenes:
    def test_scenes_with_analysis(self, client, session):

        pid = _create_project(client)
        video = Video(
            project_id=uuid.UUID(pid),
            original_filename="a.mov",
            storage_key="x",
            mime_type="video/mp4",
        )
        session.add(video)
        session.flush()
        scene = Scene(
            video_id=video.id,
            index=0,
            start_seconds=0.0,
            end_seconds=5.0,
            thumbnail_key=f"{pid}/thumbs/0.jpg",
        )
        session.add(scene)
        session.flush()
        session.add(
            SceneAnalysis(
                scene_id=scene.id,
                description="公園で遊ぶ子ども",
                event_value=8,
                confidence=0.9,
            )
        )
        session.commit()

        resp = client.get(f"/api/projects/{pid}/scenes")
        assert resp.status_code == 200
        scenes = resp.json()
        assert len(scenes) == 1
        assert scenes[0]["description"] == "公園で遊ぶ子ども"
        assert scenes[0]["event_value"] == 8

    def test_scenes_empty(self, client):
        pid = _create_project(client)
        assert client.get(f"/api/projects/{pid}/scenes").json() == []

    def _make_scene(self, client, session, thumbnail_key: str | None):
        pid = _create_project(client)
        video = Video(
            project_id=uuid.UUID(pid),
            original_filename="a.mov",
            storage_key="x",
            mime_type="video/mp4",
        )
        session.add(video)
        session.flush()
        scene = Scene(
            video_id=video.id,
            index=0,
            start_seconds=0.0,
            end_seconds=5.0,
            thumbnail_key=thumbnail_key,
        )
        session.add(scene)
        session.commit()
        return pid, scene

    def test_serves_scene_thumbnail(self, client, session, fake_storage):
        key = "scenes/x_thumb.jpg"
        pid, scene = self._make_scene(client, session, key)
        fake_storage.put_object(key, b"jpeg-bytes", "image/jpeg")

        resp = client.get(f"/api/projects/{pid}/scenes/{scene.id}/thumbnail")
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "image/jpeg"
        assert resp.content == b"jpeg-bytes"

    def test_thumbnail_not_found(self, client, session, fake_storage):
        # サムネイル未生成
        pid, scene = self._make_scene(client, session, None)
        assert (
            client.get(f"/api/projects/{pid}/scenes/{scene.id}/thumbnail").status_code
            == 404
        )

        # DBにキーはあるがストレージから消えた
        pid2, scene2 = self._make_scene(client, session, "scenes/y_thumb.jpg")
        assert (
            client.get(f"/api/projects/{pid2}/scenes/{scene2.id}/thumbnail").status_code
            == 404
        )

        # 別プロジェクトのシーンは参照できない
        assert (
            client.get(f"/api/projects/{pid}/scenes/{scene2.id}/thumbnail").status_code
            == 404
        )
