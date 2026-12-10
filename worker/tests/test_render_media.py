"""media.render_concat のフィルタグラフ組み立てテスト。"""

from pathlib import Path

import pytest

from worker.pipeline import media


@pytest.fixture()
def captured(monkeypatch):
    calls: list[list[str]] = []
    monkeypatch.setattr(media, "_run", lambda cmd: calls.append(cmd) or "")
    return calls


def _ffprobe(with_audio: bool):
    streams = [{"codec_type": "video"}]
    if with_audio:
        streams.append({"codec_type": "audio"})
    return {
        "streams": streams,
        "format": {"duration": "30.0"},
    }


def test_音声ありは_atrimと_aacで結合する(tmp_path, captured, monkeypatch):
    monkeypatch.setattr(
        media, "ffprobe_json", lambda p: _ffprobe(with_audio=True)
    )
    segments = [
        media.RenderSegment(start_seconds=0.0, end_seconds=4.0),
        media.RenderSegment(start_seconds=10.5, end_seconds=16.0),
    ]
    out = tmp_path / "out.mp4"
    media.render_concat(Path("source.mov"), segments, out)

    cmd = captured[0]
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert graph.count("atrim=") == 2
    assert "concat=n=2:v=1:a=1[outv][outa]" in graph
    assert 'scale=w=\'min(1280,iw)\':h=-2' in graph
    assert cmd[cmd.index("-map") + 1] == "[outv]"
    assert "-c:a" in cmd and "aac" in cmd
    assert cmd[-1] == str(out)


def test_音声なしは映像のみで結合する(tmp_path, captured, monkeypatch):
    monkeypatch.setattr(
        media, "ffprobe_json", lambda p: _ffprobe(with_audio=False)
    )
    media.render_concat(
        Path("source.mov"),
        [media.RenderSegment(start_seconds=1.0, end_seconds=5.0)],
        tmp_path / "out.mp4",
    )
    graph = captured[0][captured[0].index("-filter_complex") + 1]
    assert "atrim" not in graph
    assert "concat=n=1:v=1:a=0[outv]" in graph
    assert "-c:a" not in captured[0]


def test_区間がなければエラー(tmp_path, captured):
    with pytest.raises(ValueError):
        media.render_concat(Path("s.mov"), [], tmp_path / "out.mp4")
    assert captured == []


def test_文字起こし用WAVは16kHzモノラルで書き出す(tmp_path, captured):
    out = tmp_path / "audio.wav"
    media.extract_audio_wav(Path("source.mov"), out)

    cmd = captured[0]
    assert "-vn" in cmd
    assert cmd[cmd.index("-ac") + 1] == "1"
    assert cmd[cmd.index("-ar") + 1] == "16000"
    assert cmd[cmd.index("-c:a") + 1] == "pcm_s16le"
    assert cmd[-1] == str(out)
