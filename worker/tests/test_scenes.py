"""シーン分割ロジックのテスト。"""

from worker.pipeline.scenes import representative_times, split_long_scenes


def test_上限超えシーンを均等分割() -> None:
    ranges = split_long_scenes([(0.0, 25.0)], max_seconds=10.0)
    assert ranges[0][0] == 0.0
    assert ranges[-1][1] == 25.0
    assert all(end - start <= 10.0 + 0.01 for start, end in ranges)


def test_上限内はそのまま() -> None:
    assert split_long_scenes([(0.0, 5.0)], max_seconds=10.0) == [(0.0, 5.0)]


def test_代表時刻の個数() -> None:
    times = representative_times(0.0, 10.0, 3)
    assert len(times) == 3
    assert all(0.0 <= t < 10.0 for t in times)


def test_1枠なら区分の中央() -> None:
    assert representative_times(2.0, 12.0, 1) == [7.0]
