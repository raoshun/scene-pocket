# AIモデルの選定方針

RTX 3070 8GBを前提に、モデルを固定せず差し替え可能にする。

| 用途 | 候補 | 方針 |
| --- | --- | --- |
| シーン検出 | PySceneDetect | CPU処理 |
| 画像理解 | 軽量VLM | GPU優先 |
| 音声認識 | faster-whisper | GPU/CPU |
| 編集プラン生成 | Qwen系LLM | Ollama |
| 動画変換 | FFmpeg | CPU/GPU |

## 方針

- VLMは最初から高性能モデルを要求しない。代表フレームを4枚程度抽出して内容を説明させる方式から始め、必要に応じてフレーム数を増やす。
- 既存のStrata環境との連携は将来の拡張候補とし、MVPではOllamaのAPIを基本にする。
- モデルの指定は設定ファイルで行い、モデルを変更してもアプリケーション本体の修正を最小限にできる状態にする。

## 設定例（models.yaml）

```yaml
models:
  vision:
    provider: ollama
    model: configurable-vlm

  planner:
    provider: ollama
    model: configurable-llm

  transcription:
    provider: faster-whisper
    model: small            # tiny / base / small / medium
    device: auto            # auto / cpu / cuda
    compute_type: int8      # int8 / float16
    language: ja
    vad_filter: true
```
