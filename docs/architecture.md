# アーキテクチャ

iPhoneで撮影した動画を自宅サーバーにアップロードし、サーバー側のローカルAIが解析・編集する非同期処理型のWebアプリとして設計する。

特に次の5点を重視する。

1. iPhoneのSafariから簡単に動画をアップロードできる。
2. アップロード後はブラウザを閉じてもサーバー側で処理が継続する。
3. AIがシーンを選定し、共有先の制限に合わせて編集する。
4. 編集結果をスマホで確認し、必要に応じて修正できる。
5. 元動画・解析データ・編集結果を管理できる。

## システム全体構成

```
                   iPhone / Smartphone
                           │
                           │ HTTPS
                           ▼
                ┌─────────────────────┐
                │     Web Browser     │
                │                     │
                │  Upload / Dashboard │
                │  Editor / Preview   │
                └──────────┬──────────┘
                           │
                           ▼
                ┌─────────────────────┐
                │      FastAPI        │
                │                     │
                │  REST API           │
                │  Authentication     │
                │  Job Management     │
                └──────────┬──────────┘
                           │
              ┌────────────┼────────────┐
              │            │            │
              ▼            ▼            ▼
        ┌──────────┐ ┌──────────┐ ┌──────────┐
        │PostgreSQL│ │  Redis   │ │ MinIO    │
        │          │ │          │ │          │
        │Metadata  │ │ Job Queue│ │ Videos   │
        │Settings  │ │          │ │ Results  │
        └──────────┘ └────┬─────┘ └──────────┘
                          │
                          ▼
                ┌─────────────────────┐
                │   Video Worker      │
                │                     │
                │  FFmpeg             │
                │  PySceneDetect      │
                │  VLM                │
                │  Whisper            │
                │  LLM                │
                └──────────┬──────────┘
                           │
                           ▼
                ┌─────────────────────┐
                │   RTX 3070 / Ollama │
                │                     │
                │   Local AI Models   │
                └─────────────────────┘
```

## コンポーネント

| コンポーネント | 技術 | 役割 |
| --- | --- | --- |
| Frontend | React + TypeScript | スマホ対応Web UI |
| UI Framework | Tailwind CSS | レスポンシブUI |
| Backend | FastAPI | API・ジョブ管理 |
| Database | PostgreSQL | 動画・シーン・設定管理 |
| Queue | Redis | 非同期処理キュー |
| Worker | Python | 動画解析・編集 |
| Storage | MinIO | 元動画・生成動画の保存 |
| Video | FFmpeg | 動画変換・編集 |
| Scene Detection | PySceneDetect | シーン分割 |
| VLM | Ollama | 映像理解 |
| LLM | Ollama | 編集プラン生成 |
| STT | faster-whisper | 音声解析 |

## 設計方針

- フロントエンドとバックエンドを分離し、Workerは独立したDockerコンテナとして実行する。これにより、Webアプリの再起動や更新によって動画処理が中断されることを防ぐ。
- 動画処理は独立したWorkerに分離し、既存のOllamaやGPU環境を活用する。
- 進行中の処理状況はRedisだけでなくPostgreSQLにも保存し、ブラウザを再アクセスしても正しい進捗を表示できるようにする（[画面設計](ui.md#3-解析編集画面)参照）。

## 関連ドキュメント

- [処理パイプライン](pipeline.md)
- [API設計](api.md)
- [デプロイ構成](deployment.md)
