"""編集プラン生成パイプライン。

シーン一覧と目標尺からLLMへ編集プランを依頼し、返ったJSONを
シーン範囲・目標尺へクランプして EditPlanData として確定させる。
"""

import json
from dataclasses import dataclass

from shared.schemas.edit_plan import EditPlanData, EditSegmentData
from worker.analyzers.planner import parse_plan_output

# 切り出しの最短長（秒）。これが残らないセグメントは落とす
MIN_SEGMENT_SECONDS = 0.5

STYLE_GUIDES = {
    "auto": "イベント価値と画質のバランスを見て、全体 chronologically に流れる自然なショートムービーにしてください。",
    "highlight": "イベント価値の高いシーンだけを優先して選び、見どころのハイライトにしてください。",
    "flow": "場面転換のつながりと物語の流れを重視し、前後のシーンが自然につながる順に並べてください。",
}
DEFAULT_STYLE = "auto"


@dataclass(frozen=True)
class SceneCue:
    """プラン生成に渡す1シーン分の情報。"""

    scene_id: str
    index: int
    start_seconds: float
    end_seconds: float
    description: str = ""
    event_value: int | None = None
    # シーン範囲と重なる音声文字起こし（なければ空文字）
    transcript: str = ""


@dataclass(frozen=True)
class PlannerInput:
    scenes: list[SceneCue]
    target_duration: float
    editing_style: str = DEFAULT_STYLE


def build_prompt(request: PlannerInput) -> str:
    """LLMに渡す編集プラン依頼プロンプトを組み立てる。"""
    guide = STYLE_GUIDES.get(request.editing_style, STYLE_GUIDES[DEFAULT_STYLE])
    scene_lines = "\n".join(
        json.dumps(_scene_payload(scene), ensure_ascii=False)
        for scene in request.scenes
    )
    transcript_note = (
        "\n- s（文字起こし）がある場合はそのときの会話を意味する。大切なやりとりが残るように意識する。"
        if any(scene.transcript for scene in request.scenes)
        else ""
    )
    return f"""あなたは動画編集者です。家族動画のシーン一覧から、{request.target_duration:.0f}秒前後のショートムービーを作る編集全案を提案してください。

編集方針: {guide}

シーン一覧 (id: シーンID, i: 通し番号, t: 開始秒, d: 内容, v: 見どころ評価1-10, s: 文字起こし):\n{scene_lines}

ルール:
- 採用する順序どおりに segments へ並べる (再生は segments の順になる)。
- 各セグメントは シーン開始〜終了秒の範囲内 でのみ切り出す (start_seconds/end_seconds は動画内の絶対秒)。
- 全セグメントの合計は {request.target_duration:.0f}秒を大きく超えないようにする。
- 1セグメントは0.5秒以上、同じシーンは基本1回だけ使う。{transcript_note}

出力は次のJSONのみとしてください。
{{"segments": [{{"scene_id": "...", "start_seconds": 0.0, "end_seconds": 3.0, "reason": "日本語で採択理由"}}]}}"""


def _scene_payload(scene: SceneCue) -> dict:
    """シーン1件分のJSONペイロード。文字起こしはあるときだけ含める。"""
    payload: dict = {
        "id": scene.scene_id,
        "i": scene.index,
        "t": round(scene.start_seconds, 1),
        "d": scene.description,
        "v": scene.event_value,
    }
    if scene.transcript:
        payload["s"] = scene.transcript
    return payload


def clamp_segments(
    cues: list, scenes_by_id: dict[str, SceneCue], target_duration: float
) -> EditPlanData:
    """LLMのセグメント指示をシーン範囲・目標尺へ収めて確定させる。

    - 未知の scene_id、シーン範囲外の値はクランプまたは破棄する
    - 予算（目標尺）を超える分は後のセグメントから切り捨てる
    - 結果が空の場合は ValueError
    """
    segments: list[EditSegmentData] = []
    budget = target_duration

    for cue in cues:
        scene = scenes_by_id.get(cue.scene_id)
        if scene is None:
            continue
        start = max(cue.start_seconds, scene.start_seconds)
        end = min(cue.end_seconds, scene.end_seconds)
        length = end - start
        if length < MIN_SEGMENT_SECONDS:
            continue
        if length > budget:
            if budget < MIN_SEGMENT_SECONDS:
                break
            end = start + budget
            length = budget
        budget -= length
        segments.append(
            EditSegmentData(
                scene_id=scene.scene_id,
                source_start=round(start, 3),
                source_end=round(end, 3),
                output_duration=round(length, 3),
                reason=cue.reason,
            )
        )
        if budget < MIN_SEGMENT_SECONDS:
            break

    if not segments:
        raise ValueError("編集プランから有効なセグメントを作成できませんでした")
    return EditPlanData(
        target_duration=target_duration,
        segments=segments,
    )


class EditPlanPipeline:
    def __init__(self, planner, model_name: str) -> None:
        self._planner = planner
        self.model_name = model_name

    def generate(self, request: PlannerInput) -> tuple[EditPlanData, str]:
        """LLMへプランを依頼し、(確定プラン, 生出力) を返す。"""
        raw = self._planner.generate(build_prompt(request))
        cues = parse_plan_output(raw)
        scenes_by_id = {scene.scene_id: scene for scene in request.scenes}
        plan = clamp_segments(cues, scenes_by_id, request.target_duration)
        return plan, raw
