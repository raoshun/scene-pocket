"""文字起こしクライアントのテスト（faster_whisper はフェイクで差し替える）。"""

import sys
from types import ModuleType

import pytest

from worker.analyzers import transcription
from worker.analyzers.transcription import build_transcriber
from worker.config import TranscriptionConfig


class FakeSegment:
    def __init__(self, start: float, end: float, text: str) -> None:
        self.start = start
        self.end = end
        self.text = text


class FakeInfo:
    language = "ja"


class FakeWhisperModel:
    instances = 0

    def __init__(self, model: str, device: str, compute_type: str) -> None:
        FakeWhisperModel.instances += 1
        self.args = (model, device, compute_type)

    def transcribe(self, path: str, language=None, vad_filter=True):
        self.transcribe_calls = {"path": path, "language": language, "vad_filter": vad_filter}
        return (
            iter(
                [
                    FakeSegment(0.0, 2.5, " おかえり "),
                    FakeSegment(2.5, 4.0, "  "),
                    FakeSegment(4.0, 7.2, "ただいま"),
                ]
            ),
            FakeInfo(),
        )


@pytest.fixture()
def fake_faster_whisper(monkeypatch: pytest.MonkeyPatch) -> type[FakeWhisperModel]:
    module = ModuleType("faster_whisper")
    module.WhisperModel = FakeWhisperModel  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "faster_whisper", module)
    monkeypatch.setattr(transcription, "_model_cache", {})
    FakeWhisperModel.instances = 0
    return FakeWhisperModel


def test_文字起こしを発話列へ変換する(fake_faster_whisper, tmp_path) -> None:
    config = TranscriptionConfig(enabled=True, model="small", language="ja")
    result = transcription.FasterWhisperTranscriber(config).transcribe(
        tmp_path / "audio.wav"
    )

    assert result.language == "ja"
    assert [s.text for s in result.segments] == ["おかえり", "ただいま"]
    assert result.as_rows() == [
        {"start": 0.0, "end": 2.5, "text": "おかえり"},
        {"start": 4.0, "end": 7.2, "text": "ただいま"},
    ]


def test_モデルはプロセス内で1回だけ読み込む(fake_faster_whisper, tmp_path) -> None:
    config = TranscriptionConfig(enabled=True, model="small")
    transcriber = transcription.FasterWhisperTranscriber(config)
    transcriber.transcribe(tmp_path / "a.wav")
    transcriber.transcribe(tmp_path / "b.wav")
    assert fake_faster_whisper.instances == 1


def test_設定は無効ならモデルを読まない(fake_faster_whisper) -> None:
    assert build_transcriber(TranscriptionConfig(enabled=False)) is None
    assert fake_faster_whisper.instances == 0


def test_有効時はクライアントを返す(fake_faster_whisper) -> None:
    transcriber = build_transcriber(TranscriptionConfig(enabled=True, model="base"))
    assert isinstance(transcriber, transcription.FasterWhisperTranscriber)
