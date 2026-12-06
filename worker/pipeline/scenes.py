"""PySceneDetectによるシーン検出と長時間シーンの分割。"""

from pathlib import Path

SceneRange = tuple[float, float]


def detect_scene_ranges(video_path: Path, threshold: float) -> list[SceneRange]:
    """カット検出し、(開始秒, 終了秒) のリストを返す。"""
    from scenedetect import ContentDetector, detect

    scene_list = detect(str(video_path), ContentDetector(threshold=threshold))
    return [(start.get_seconds(), end.get_seconds()) for start, end in scene_list]


def split_long_scenes(
    ranges: list[SceneRange], max_seconds: float
) -> list[SceneRange]:
    """max_secondsを超えるシーンを等間隔近くで分割する（docs/pipeline.md 3章）。"""
    if max_seconds <= 0:
        return list(ranges)
    result: list[SceneRange] = []
    for start, end in ranges:
        length = end - start
        if length <= max_seconds:
            result.append((start, end))
            continue
        count = int(length // max_seconds) + (1 if length % max_seconds else 0)
        step = length / count
        for i in range(count):
            piece_start = start + i * step
            piece_end = end if i == count - 1 else start + (i + 1) * step
            result.append((round(piece_start, 3), round(piece_end, 3)))
    return result


def representative_times(
    start: float, end: float, count: int
) -> list[float]:
    """シーンから代表フレームを抽出する時刻（VLM入力用、docs/pipeline.md 4章）。"""
    if count <= 1 or end <= start:
        return [round((start + end) / 2, 3)]
    step = (end - start) / count
    return [round(start + step * (i + 0.5), 3) for i in range(count)]
