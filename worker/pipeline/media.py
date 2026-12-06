"""FFprobe・FFmpegによるメディア処理。subprocessはテストで差し替える。"""

import json
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class MediaMetadata:
    duration_seconds: float
    width: int
    height: int
    fps: float | None


def _run(cmd: list[str]) -> str:
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return result.stdout


def ffprobe_json(path: Path) -> dict:
    return json.loads(
        _run(
            [
                "ffprobe",
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(path),
            ]
        )
    )


def _parse_fps(rate: str | None) -> float | None:
    if not rate or "/" not in rate:
        return None
    num, _, den = rate.partition("/")
    try:
        denom = float(den)
    except ValueError:
        return None
    if denom == 0:
        return None
    return round(float(num) / denom, 3)


def read_metadata(path: Path) -> MediaMetadata:
    info = ffprobe_json(path)
    video_stream = next(
        (s for s in info.get("streams", []) if s.get("codec_type") == "video"), None
    )
    if video_stream is None:
        raise ValueError("動画ストリームが見つかりません")
    duration = float(
        info.get("format", {}).get("duration")
        or video_stream.get("duration")
        or 0.0
    )
    return MediaMetadata(
        duration_seconds=duration,
        width=int(video_stream.get("width") or 0),
        height=int(video_stream.get("height") or 0),
        fps=_parse_fps(video_stream.get("r_frame_rate")),
    )


def extract_jpeg(video_path: Path, seconds: float, out_path: Path) -> Path:
    """指定時刻のフレームをJPEGで書き出す。"""
    _run(
        [
            "ffmpeg",
            "-v",
            "quiet",
            "-y",
            "-ss",
            f"{seconds:.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-q:v",
            "3",
            str(out_path),
        ]
    )
    return out_path


def extract_jpeg_bytes(video_path: Path, seconds: float) -> bytes:
    """一時ファイルへフレームを書き出し、JPEGバイト列を返す。"""
    with tempfile.TemporaryDirectory() as tmpdir:
        out = Path(tmpdir) / "frame.jpg"
        extract_jpeg(video_path, seconds, out)
        return out.read_bytes()
