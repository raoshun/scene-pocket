# 動画解析・編集パイプライン

処理を細分化して、途中から再実行できるようにする。

## 1. 処理ステップ

| Step | 処理 | 使用技術 |
| --- | --- | --- |
| 1 | 動画アップロード | FastAPI / MinIO |
| 2 | メタデータ取得 | FFprobe |
| 3 | サムネイル生成 | FFmpeg |
| 4 | シーン検出 | PySceneDetect |
| 5 | 代表フレーム抽出 | FFmpeg |
| 6 | シーン内容解析 | VLM |
| 7 | 音声解析 | faster-whisper |
| 8 | シーン評価 | LLM |
| 9 | 編集プラン生成 | LLM + Python |
| 10 | 動画再構成 | FFmpeg |
| 11 | 出力・保存 | MinIO |

## 2. 解析結果のキャッシュ

一度解析した動画について、目標時間を変更しただけでVLMによる解析を最初からやり直す必要はない。そのため、解析結果と編集プロジェクトを分離する。

```
Video
 ├── Metadata
 ├── Scene Analysis
 │    ├── Scene 1
 │    ├── Scene 2
 │    └── Scene N
 │
 ├── Audio Analysis
 │
 └── Editing Projects
      ├── 15秒版
      ├── 30秒版
      └── 60秒版
```

この構成により、同じ元動画から複数の編集バリエーションを生成できる。AI解析は一度だけ実行し、編集プランを変更するだけで再生成できるようにする。これによってVLMの推論時間とGPUリソースを節約できる。

## 3. シーン検出

PySceneDetectで映像のカットや場面転換を検出する。ただし家庭で撮影した動画は、1つのシーンが長時間続くことが多い。例えば子どもが遊んでいる動画を撮影した場合、カットがなくても途中で重要なイベントが発生する。単純なカット検出だけでは不十分である。

MVPでは以下の方式を推奨する。

1. PySceneDetectでカット位置を検出する。
2. 長すぎるシーンを一定時間で分割する。
3. 各シーンから代表フレームを複数抽出する。
4. VLMで内容を解析する。

長時間シーンの分割は、例えば10秒を初期値にして、設定で調整可能にする。

## 4. VLMによる映像解析

VLMにはシーン単位のフレーム画像を入力する。例えば10秒のシーンから以下を抽出する。

```
Scene 01
 ├── 0.0秒
 ├── 2.5秒
 ├── 5.0秒
 └── 7.5秒
```

モデルには以下の情報を出力させる。

```json
{
  "description": "子どもが公園の遊具で遊んでいる",
  "subjects": ["child"],
  "actions": ["playing", "running"],
  "emotions": ["happy"],
  "visual_quality": 8,
  "event_value": 9,
  "confidence": 0.92
}
```

VLMの出力をそのまま最終評価には使わない。複数フレームの内容を集約してシーン単位の情報に変換する。また、VLMが人物の感情や行動を誤認する可能性があるため、確信度も記録する。

## 5. LLMによる編集プラン生成

LLMには以下のようなデータを渡す。

```json
{
  "video_duration": 155,
  "target_duration": 30,
  "editing_style": "highlight",
  "scenes": [
    {
      "id": "scene-001",
      "start": 0,
      "end": 10,
      "description": "子どもが歩いている",
      "importance": 5,
      "confidence": 0.91
    },
    {
      "id": "scene-002",
      "start": 10,
      "end": 20,
      "description": "子どもが走っている",
      "importance": 9,
      "confidence": 0.95
    }
  ]
}
```

LLMは編集方針を決定する。出力はPydanticで検証する。

```python
class EditSegment(BaseModel):
    scene_id: str
    source_start: float
    source_end: float
    output_duration: float
    reason: str

class EditPlan(BaseModel):
    target_duration: float
    segments: list[EditSegment]
```

時間配分についてはLLMの判断だけに依存しない。Python側で次の制約を検証する。

- 元動画の範囲を超えない。
- 開始位置より終了位置が後になる。
- 指定時間を超過しない。
- 同じ区間を不必要に重複採用しない。
- シーンの連続性を維持する。

LLMが不正な編集プランを生成した場合は、プログラム側で修正するか再生成する。

### 実装時の対応

- LLMにはシーンID、開始・終了時刻、タイトル、説明、感情、活動量、映像品質を渡す。シーン一覧で見送り指定したシーンは入力から除外する。
- LLMクライアントはパース失敗時に例外を投げず、その場合はPython側で重要度順にクリップを組んで動画を生成できる。
- LLMが組んだタイムラインはPython側で各シーンの範囲内に補正し、範囲外にはみ出したクリップや短すぎるクリップ（0.5秒未満）は捨てる。
- レンダリングは各クリップをFFmpegで切り出したのち、再エンコードで連結する。H.264のGOP境界とカット位置は一致しないため、切り出し位置から再生しても映像が破綻する。再エンコードはコストがかかるが、正確さを優先する。
