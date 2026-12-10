"""shared.transcripts のシーン範囲切り出しテスト。"""

from shared.transcripts import transcript_for_range

SEGMENTS = [
    {"start": 0.0, "end": 2.0, "text": "ただいま"},
    {"start": 3.0, "end": 5.0, "text": "おかえり"},
    {"start": 9.5, "end": 12.0, "text": "ごはんだよ"},
    {"start": 20.0, "end": 24.0, "text": " longer "},
]


def test_重なる発話だけつなぐ() -> None:
    assert transcript_for_range(SEGMENTS, 0.0, 6.0) == "ただいま おかえり"
    assert transcript_for_range(SEGMENTS, 9.0, 13.0) == "ごはんだよ"


def test_重なりが短い発話は除外する() -> None:
    # 9.9〜13.0 は [0,10) と0.5秒しか重ならないので対象外
    assert transcript_for_range(SEGMENTS, 0.0, 10.0) == "ただいま おかえり"


def test_該当なしは空文字() -> None:
    assert transcript_for_range(SEGMENTS, 30.0, 40.0) == ""
    assert transcript_for_range([], 0.0, 10.0) == ""


def test_異常な発話と空テキストは読み飛ばす() -> None:
    rows = [
        {"start": "x", "end": 3.0, "text": "カオス"},
        {"start": 1.0, "end": 3.0, "text": "   "},
        "dictではない",
        {"start": 1.0, "end": 4.0, "text": "だいじょうぶ"},
    ]
    assert transcript_for_range(rows, 0.0, 5.0) == "だいじょうぶ"


def test_上限文字数で切る() -> None:
    rows = [{"start": 0.0, "end": 5.0, "text": "あ" * 300}]
    assert transcript_for_range(rows, 0.0, 6.0, max_chars=50) == "あ" * 50
