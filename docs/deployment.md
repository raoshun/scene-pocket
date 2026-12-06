# デプロイ構成

既存のホームサーバー環境に導入することを想定したDocker Compose構成。

## リポジトリ構成

```
scene-pocket/
├── docker-compose.yml
├── .env.example
│
├── frontend/
│   ├── Dockerfile
│   ├── package.json
│   └── src/
│
├── backend/
│   ├── Dockerfile
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── repositories/
│   └── tests/
│
├── worker/
│   ├── Dockerfile
│   ├── tasks/
│   ├── pipeline/
│   ├── analyzers/
│   ├── editors/
│   └── models/
│
├── shared/
│   ├── schemas/
│   └── constants/
│
├── config/
│   ├── profiles.yaml
│   └── models.yaml
│
└── docs/
    ├── architecture.md
    ├── api.md
    └── development.md
```

## コンテナ構成

| コンテナ | 役割 |
| --- | --- |
| frontend | React Webアプリ |
| backend | FastAPI |
| worker | Celery Worker |
| postgres | データベース |
| redis | ジョブキュー |
| minio | 動画ストレージ |

## ノート

- Ollamaは既存のホスト側サービスを利用し、コンテナから接続する。
- FFmpegやPySceneDetectはWorkerにインストールする。
- GPUを使用するWorkerにはNVIDIA Container Toolkitを利用する。
- GPUを使用するWorkerとCPU主体の前処理Workerは、必要になった段階で分離できる構成にする。
