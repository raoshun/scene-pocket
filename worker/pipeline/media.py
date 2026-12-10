"""FFprobe・FFmpegによるメディア処理。subprocessはテストで差し替える。"""

import json
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

# レンダリング出力の標準設定（スマートフォン再生を見据えた720p相当）
RENDER_WIDTH = 1280
RENDER_FPS = 30.0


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


@dataclass(frozen=True)
class RenderSegment:
    """レンダリング1本分（元動画内の時間範囲）。"""

    start_seconds: float
    end_seconds: float


def has_audio_stream(path: Path) -> bool:
    info = ffprobe_json(path)
    return any(s.get("codec_type") == "audio" for s in info.get("streams", []))


def extract_audio_wav(video_path: Path, out_path: Path) -> Path:
    """文字起こし用の 16kHz モノラル WAV を書き出す。"""
    _run(
        [
            "ffmpeg",
            "-v",
            "quiet",
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(out_path),
        ]
    )
    return out_path


def _segment_filters(index: int, segment: RenderSegment, with_audio: bool) -> list[str]:
    trim = (
        f"[0:v]trim=start={segment.start_seconds:.3f}:end={segment.end_seconds:.3f},"
        "setpts=PTS-STARTPTS,"
        f"fps={RENDER_FPS:g},scale=w='min({RENDER_WIDTH},iw)':h=-2,setsar=1,"
        f"format=yuv420p[v{index}]"
    )
    graph = [trim]
    if with_audio:
        graph.append(
            f"[0:a]atrim=start={segment.start_seconds:.3f}:end={segment.end_seconds:.3f},"
            f"asetpts=PTS-STARTPTS[a{index}]"
        )
    return graph


def render_concat(
    video_path: Path, segments: list[RenderSegment], out_path: Path
) -> Path:
    """指定時間範囲を1本の動画へ結合して再エンコードする。"""
    if not segments:
        raise ValueError("結合する区間がありません")
    with_audio = has_audio_stream(video_path)
    graph: list[str] = []
    concat_labels: list[str] = []
    for i, segment in enumerate(segments):
        graph.extend(_segment_filters(i, segment, with_audio))
        concat_labels.append(f"[v{i}]")
        if with_audio:
            concat_labels.append(f"[a{i}]")
    if with_audio:
        graph.append(
            "".join(concat_labels)
            + f"concat=n={len(segments)}:v=1:a=1[outv][outa]"
        )
    else:
        graph.append(
            "".join(concat_labels) + f"concat=n={len(segments)}:v=1:a=0[outv]"
        )
    cmd = [
        "ffmpeg",
        "-v",
        "quiet",
        "-y",
        "-i",
        str(video_path),
        "-filter_complex",
        ";".join(graph),
        "-map",
        "[outv]",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-movflags",
        "+faststart",
    ]
    if with_audio:
        cmd += ["-map", "[outa]", "-c:a", "aac"]
    cmd.append(str(out_path))
    _run(cmd)
    return out_path
