"""解析パイプラインのエンドツーエンドテスト（外部I/Oはすべてフェイク）。"""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AudioAnalysis, Scene, SceneAnalysis, Video, VideoStatus
from worker.analyzers.transcription import Transcription, TranscriptSegment
from worker.config import TranscriptionConfig, WorkerConfig
from worker.pipeline import media as media_module
from worker.pipeline import scenes as scenes_module
from worker.pipeline.analyze import AnalyzePipeline
from worker.pipeline.media import MediaMetadata


class FakeVlm:
    def __init__(self) -> None:
        self.calls = 0

    def describe_scene(self, frames):
        self.calls += 1
        from worker.analyzers.ollama import SceneDescription

        return SceneDescription(
            description=f"シーン{self.calls}",
            subjects=["人"],
            actions=["歩く"],
            emotions=["普通"],
            visual_quality=7,
            event_value=6,
            confidence=0.8,
        )


@pytest.fixture()
def patched(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        media_module,
        "read_metadata",
        lambda path: MediaMetadata(duration_seconds=30.0, width=1920, height=1080, fps=30.0),
    )
    monkeypatch.setattr(media_module, "extract_jpeg", lambda path, at, out: out.write_bytes(b"jpg"))
    monkeypatch.setattr(media_module, "extract_jpeg_bytes", lambda path, at: b"frame")
    monkeypatch.setattr(
        scenes_module,
        "detect_scene_ranges",
        lambda path, threshold: [(0.0, 12.0), (12.0, 30.0)],
    )


def test_解析でシーンと解析結果が保存される(
    session: Session, video: Video, storage, worker_config: WorkerConfig, progress, patched
) -> None:
    vlm = FakeVlm()
    pipeline = AnalyzePipeline(session=session, storage=storage, vlm=vlm, config=worker_config)

    pipeline.run(video.id, progress)

    session.refresh(video)
    assert video.status == VideoStatus.ANALYZED
    assert video.duration_seconds == 30.0
    assert video.width == 1920

    # 30秒 → カット [(0,12),(12,30)] が max_scene_seconds=10 で4分割される
    scenes = session.scalars(select(Scene).where(Scene.video_id == video.id)).all()
    assert [round(s.start_seconds, 1) for s in scenes] == [0.0, 6.0, 12.0, 21.0]

    analyses = session.scalars(select(SceneAnalysis)).all()
    assert len(analyses) == 4
    assert all(a.description for a in analyses)
    assert vlm.calls == 4

    # サムネイルがストレージへ保存されている
    assert any("/scenes/" in key and key.endswith("_thumb.jpg") for key in storage.objects)
    assert any("/thumbnails/" in key for key in storage.objects)

    kinds = [event[2] for event in progress.events if event[0] == "step"]
    assert "シーン検出" in kinds and "シーン解析" in kinds


def test_VLM失敗時は例外が伝播し呼び出し元がJobを失敗にする(
    session: Session, video: Video, storage, worker_config: WorkerConfig, progress, patched
) -> None:
    class BrokenVlm:
        def describe_scene(self, frames):
            raise RuntimeError("Ollama 接続失敗")

    pipeline = AnalyzePipeline(session=session, storage=storage, vlm=BrokenVlm(), config=worker_config)
    with pytest.raises(RuntimeError):
        pipeline.run(video.id, progress)


def test_長時間シーンは上限で分割される(
    session: Session, video: Video, storage, worker_config: WorkerConfig, progress, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        media_module,
        "read_metadata",
        lambda path: MediaMetadata(duration_seconds=5.0, width=640, height=480, fps=30.0),
    )
    monkeypatch.setattr(media_module, "extract_jpeg", lambda path, at, out: out.write_bytes(b"jpg"))
    monkeypatch.setattr(media_module, "extract_jpeg_bytes", lambda path, at: b"frame")
    monkeypatch.setattr(
        scenes_module,
        "detect_scene_ranges",
        lambda path, threshold: [(0.0, 45.0)],  # 45秒 → max_scene_seconds=10 で分割
    )
    pipeline = AnalyzePipeline(session=session, storage=storage, vlm=FakeVlm(), config=worker_config)
    pipeline.run(video.id, progress)

    scenes = session.scalars(select(Scene).where(Scene.video_id == video.id)).all()
    assert len(scenes) == 5


def test_カット検出なしは全編1シーン(
    session: Session, video: Video, storage, worker_config: WorkerConfig, progress, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        media_module,
        "read_metadata",
        lambda path: MediaMetadata(duration_seconds=8.0, width=640, height=480, fps=30.0),
    )
    monkeypatch.setattr(media_module, "extract_jpeg", lambda path, at, out: out.write_bytes(b"jpg"))
    monkeypatch.setattr(media_module, "extract_jpeg_bytes", lambda path, at: b"frame")
    monkeypatch.setattr(scenes_module, "detect_scene_ranges", lambda path, threshold: [])
    pipeline = AnalyzePipeline(session=session, storage=storage, vlm=FakeVlm(), config=worker_config)
    pipeline.run(video.id, progress)

    scenes = session.scalars(select(Scene).where(Scene.video_id == video.id)).all()
    assert len(scenes) == 1
    assert scenes[0].end_seconds == 8.0


class FakeTranscriber:
    def __init__(self, error: Exception | None = None) -> None:
        self.calls = 0
        self._error = error

    def transcribe(self, wav_path):
        self.calls += 1
        if self._error:
            raise self._error
        return Transcription(
            language="ja",
            segments=[
                TranscriptSegment(0.5, 2.0, "おかえり"),
                TranscriptSegment(3.0, 5.5, "ただいま"),
            ],
        )


@pytest.fixture()
def transcribed_config(worker_config: WorkerConfig) -> WorkerConfig:
    worker_config.transcription = TranscriptionConfig(enabled=True, model="small")
    return worker_config


@pytest.fixture()
def audio_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(media_module, "has_audio_stream", lambda p: True)
    calls: list[str] = []

    def fake_wav(src, out):
        calls.append("wav")
        out.write_bytes(b"RIFF")

    monkeypatch.setattr(media_module, "extract_audio_wav", fake_wav)
    return calls


def test_音声解析でAudioAnalysisが保存される(
    session: Session, video: Video, storage, transcribed_config: WorkerConfig, progress, patched, audio_env
) -> None:
    transcriber = FakeTranscriber()
    pipeline = AnalyzePipeline(
        session=session, storage=storage, vlm=FakeVlm(),
        config=transcribed_config, transcriber=transcriber,
    )
    pipeline.run(video.id, progress)

    assert audio_env == ["wav"]
    row = session.scalars(select(AudioAnalysis)).one()
    assert row.video_id == video.id
    assert row.language == "ja"
    assert row.segments[0] == {"start": 0.5, "end": 2.0, "text": "おかえり"}
    assert row.model_name == "small"
    assert ("step", 94, "音声解析", "2件の発話を保存") in progress.events


def test_音声解析の再実行では前の結果が置き換わる(
    session: Session, video: Video, storage, transcribed_config: WorkerConfig, progress, patched, audio_env
) -> None:
    session.add(AudioAnalysis(video_id=video.id, language="en", segments=[{"start": 0, "end": 1, "text": "old"}]))
    session.commit()
    pipeline = AnalyzePipeline(
        session=session, storage=storage, vlm=FakeVlm(),
        config=transcribed_config, transcriber=FakeTranscriber(),
    )
    pipeline.run(video.id, progress)

    rows = session.scalars(select(AudioAnalysis)).all()
    assert len(rows) == 1
    assert rows[0].language == "ja"


def test_音声ストリームなしは文字起こしをスキップ(
    session: Session, video: Video, storage, transcribed_config: WorkerConfig, progress, patched, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(media_module, "has_audio_stream", lambda p: False)
    transcriber = FakeTranscriber()
    pipeline = AnalyzePipeline(
        session=session, storage=storage, vlm=FakeVlm(),
        config=transcribed_config, transcriber=transcriber,
    )
    pipeline.run(video.id, progress)

    assert transcriber.calls == 0
    assert session.scalars(select(AudioAnalysis)).first() is None
    assert ("step", 92, "音声解析", "音声ストリームなし") in progress.events


def test_文字起こし失敗でも動画解析は成功する(
    session: Session, video: Video, storage, transcribed_config: WorkerConfig, progress, patched, audio_env
) -> None:
    pipeline = AnalyzePipeline(
        session=session, storage=storage, vlm=FakeVlm(),
        config=transcribed_config, transcriber=FakeTranscriber(RuntimeError("モデル破損")),
    )
    pipeline.run(video.id, progress)

    session.refresh(video)
    assert video.status == VideoStatus.ANALYZED
    assert session.scalars(select(AudioAnalysis)).first() is None


def test_音声解析が無効なら文字起こししない(
    session: Session, video: Video, storage, worker_config: WorkerConfig, progress, patched, monkeypatch: pytest.MonkeyPatch
) -> None:
    # transcriber なし（既定）では ffprobe を呼ばずに進む
    pipeline = AnalyzePipeline(session=session, storage=storage, vlm=FakeVlm(), config=worker_config)
    pipeline.run(video.id, progress)

    assert session.scalars(select(AudioAnalysis)).first() is None
    assert ("step", 92, "音声解析", "無効のためスキップ") in progress.events
