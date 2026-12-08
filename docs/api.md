# API設計

## 1. 非同期ジョブ管理

動画解析は時間がかかるため、HTTPリクエスト内で処理を完結させない。Redis + Celeryを採用する。

```
FastAPI
  │
  ├── 動画アップロード
  │
  ├── DBにプロジェクト登録
  │
  └── Celery Task登録
          │
          ▼
        Redis
          │
          ▼
      Video Worker
          │
          ├── Metadata Task
          ├── Scene Detection Task
          ├── VLM Analysis Task
          ├── Audio Analysis Task
          ├── Edit Planning Task
          └── Rendering Task
```

- 各タスクは独立させ、失敗した場合に該当ステップだけ再実行できるようにする。
- GPUを使用するVLM・LLM処理は同時実行数を制限する。RTX 3070のVRAM 8GBでは、複数の大きなモデルを同時にロードする設計を避けたい。

## 2. REST API

| Method | Endpoint | 内容 |
| --- | --- | --- |
| GET | `/api/projects` | プロジェクト一覧 |
| POST | `/api/projects` | プロジェクト作成 |
| GET | `/api/projects/{id}` | プロジェクト詳細 |
| PATCH | `/api/projects/{id}` | プロジェクト名前変更 |
| DELETE | `/api/projects/{id}` | プロジェクト削除 |
| POST | `/api/projects/{id}/upload` | 動画アップロード |
| POST | `/api/projects/{id}/analyze` | AI解析開始 |
| GET | `/api/projects/{id}/scenes` | シーン一覧 |
| PATCH | `/api/projects/{id}/scenes/{scene_id}` | シーン編集 |
| POST | `/api/projects/{id}/edit-plans` | 編集プラン生成開始（そのまま動画生成タスクも投入） |
| GET | `/api/projects/{id}/edit-plans` | 編集プラン一覧（セグメントと再生成結果を含む） |
| GET | `/api/render-outputs/{output_id}/video` | 完成動画の中継配信（Range指定によるシーク対応） |
| GET | `/api/jobs/{job_id}` | ジョブ状況 |
| GET | `/api/jobs/{job_id}/events` | SSE進捗通知 |

### 編集プラン生成のリクエスト

`POST /api/projects/{id}/edit-plans` は `target_duration`（秒）、`editing_style`（auto / highlight / dialogue / kids / pets）、`excluded_scene_ids`（シーン一覧で見送り指定したシーン）を受け取る。`excluded_scene_ids` に含まれるシーンはLLMへの入力から除外される。プラン生成と動画生成は1つのCeleryタスク（`worker.render_video`）で連続実行され、進捗はSSEでジョブに紐づいて通知される。

### 完成動画の配信

MinIOのURLは署名付きで期限があるため、ブラウザへは恒久的な中継URLを返す。中継APIはMinIOから取得して返し、`Range` ヘッダー付きのリクエストには `206 Partial Content` で応答してシークを可能にする。生成中の動画へのアクセスは404とする。

## 3. アップロードについて

MVPではFastAPI経由のアップロードで問題ない。将来的にはMinIOへの直接アップロードも検討できる。大容量動画への対応を考えると、アップロード処理と通常のAPI処理は分離したい。
