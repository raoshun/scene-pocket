# ScenePocket

**AI-powered Private Video Editing**

大切な瞬間を、ちょうどいい長さに。

スマートフォンで撮影した動画をアップロードするだけで、ローカルAIが映像の内容を理解し、指定された時間に収まるように自動編集するプライベート動画編集アプリ。

## Core Principles

### 1. Mobile First

- iPhone Safariを主要な利用環境とする。
- PCでも利用可能なレスポンシブWebアプリとする。

### 2. Local AI First

- 映像解析・音声解析・編集計画生成をローカルで実行する。
- 外部AI APIへの依存を避ける。

### 3. Asynchronous Processing

- 動画解析・編集はバックグラウンドジョブとして実行する。
- ブラウザを閉じても処理を継続する。

### 4. Human-in-the-loop

- AIによる自動編集を基本とする。
- シーンの採用・除外・時間調整をユーザーが変更できる。

### 5. Analysis Reusability

- 動画解析結果と編集プランを分離する。
- 同一動画から複数の編集結果を生成可能にする。

## Technology Stack

| 分野 | 技術 |
| --- | --- |
| Frontend | React / TypeScript |
| Backend | Python / FastAPI |
| Database | PostgreSQL |
| Job Queue | Redis / Celery |
| Storage | MinIO |
| Video Processing | FFmpeg |
| Scene Detection | PySceneDetect |
| Vision | Local VLM / Ollama |
| Language Model | Local LLM / Ollama |
| Speech Recognition | faster-whisper |
| Deployment | Docker Compose |

## MVP Scope

1. スマートフォンからの動画アップロード
2. 動画メタデータの取得
3. シーン検出
4. シーンサムネイルの生成
5. VLMによるシーン内容理解
6. LLMによる編集プラン生成
7. 時間制約付きの動画レンダリング
8. シーン選択・調整UI
9. 動画のプレビューとダウンロード
10. バックグラウンドジョブ管理

## Future Extensions

- 複数の編集スタイル
- 音声を考慮した編集
- 動作・イベント検出
- 自然言語による編集指示
- 出力長さの複数プロファイル
- 再開可能なアップロード
- 動画の自動整理
- 家族向けの動画コレクション

## ドキュメント

| ドキュメント | 内容 |
| --- | --- |
| [アーキテクチャ](docs/architecture.md) | システム全体構成とコンポーネント |
| [画面設計](docs/ui.md) | ユーザー操作・画面まわりの仕様 |
| [処理パイプライン](docs/pipeline.md) | 動画解析・編集パイプライン |
| [API設計](docs/api.md) | REST API・SSE |
| [データモデル](docs/data-model.md) | テーブル設計 |
| [ストレージ設計](docs/storage.md) | MinIOのバケット構成と保存方針 |
| [デプロイ構成](docs/deployment.md) | リポジトリ構成とDocker Compose |
| [AIモデル選定](docs/ai-models.md) | モデルの方針と設定 |
| [セキュリティ・運用](docs/security.md) | セキュリティ方針とiPhone対応 |
| [ロードマップ](docs/roadmap.md) | MVP開発ロードマップと技術決定事項 |
| [開発ガイド](docs/development.md) | ローカル起動手順・テスト実行 |
