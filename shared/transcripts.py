"""動画全体の文字起こしをシーン範囲で切り出すユーティリティ。

faster-whisper の発話は動画全体の座標系だが、編集プランにもシーン一覧
APIにも「そのシーンで何が話されていたか」を渡したい。そのため
{start, end, text} の発話列からシーン範囲と重なるものだけをつなぐ。
"""

from typing import Any

# この重なり秒数に満たない発話はシーンに含まれないものとして扱う
MIN_OVERLAP_SECONDS = 1.0
# 1シーンに渡す文字起こしの上限（プロンプトとAPIのサイズ制御）
MAX_TRANSCRIPT_CHARS = 200


def transcript_for_range(
    segments: list[Any],
    start: float,
    end: float,
    *,
    min_overlap: float = MIN_OVERLAP_SECONDS,
    max_chars: int = MAX_TRANSCRIPT_CHARS,
) -> str:
    """[start, end) と重なる発話の text を時系列でつないで返す。

    該当発話がない場合は空文字列を返す。
    """
    parts: list[str] = []
    used = 0
    for segment in segments:
        if not isinstance(segment, dict):
            continue
        try:
            seg_start = float(segment.get("start", -1))
            seg_end = float(segment.get("end", -1))
        except (TypeError, ValueError):
            continue
        text = str(segment.get("text", "")).strip()
        if not text:
            continue
        if min(seg_end, end) - max(seg_start, start) < min_overlap:
            continue
        parts.append(text)
        used += len(text)
        if used >= max_chars:
            break
    return " ".join(parts)[:max_chars]
