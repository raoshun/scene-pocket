"""faster-whisper による音声文字起こしクライアント。

ライブラリとモデルの読み込みは重いので、Celery プロセス内で最初に
文字起こしするタイミングまで遅延させる（uninstalled 環境の import 防御も兼ねる）。
"""

import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from worker.config import TranscriptionConfig

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TranscriptSegment:
    """文字起こし1発話。"""

    start_seconds: float
    end_seconds: float
    text: str


@dataclass(frozen=True)
class Transcription:
    language: str | None
    segments: list[TranscriptSegment] = field(default_factory=list)

    def as_rows(self) -> list[dict]:
        """AudioAnalysis.segments に保存する辞書列へ変換する。"""
        return [
            {
                "start": round(s.start_seconds, 3),
                "end": round(s.end_seconds, 3),
                "text": s.text,
            }
            for s in self.segments
        ]


# (model, device, compute_type) 単位でプロセス内にモデルを1つだけ持つ
_model_cache: dict[tuple[str, str, str], Any] = {}
_model_lock = threading.Lock()


def _load_model(config: TranscriptionConfig) -> Any:
    key = (config.model, config.device, config.compute_type)
    with _model_lock:
        model = _model_cache.get(key)
        if model is None:
            from faster_whisper import WhisperModel

            logger.info(
                "faster-whisper モデル読み込み: %s (device=%s, compute_type=%s)",
                config.model,
                config.device,
                config.compute_type,
            )
            model = WhisperModel(
                config.model,
                device=config.device,
                compute_type=config.compute_type,
            )
            _model_cache[key] = model
    return model


class FasterWhisperTranscriber:
    """音声ファイルを文字起こしする。audio_path は 16kHz モノラル WAV を想定。"""

    def __init__(self, config: TranscriptionConfig) -> None:
        self._config = config

    def transcribe(self, audio_path: Path) -> Transcription:
        model = _load_model(self._config)
        rows, info = model.transcribe(
            str(audio_path),
            language=self._config.language,
            vad_filter=self._config.vad_filter,
        )
        segments = [
            TranscriptSegment(
                start_seconds=float(row.start),
                end_seconds=float(row.end),
                text=str(row.text).strip(),
            )
            for row in rows
        ]
        segments = [s for s in segments if s.text]
        language = getattr(info, "language", None)
        return Transcription(
            language=str(language) if language else None, segments=segments
        )


def build_transcriber(
    config: TranscriptionConfig,
) -> FasterWhisperTranscriber | None:
    """設定が無効なら None を返す。有効なら文字起こしクライアントを返す。"""
    if not config.enabled:
        return None
    return FasterWhisperTranscriber(config)
