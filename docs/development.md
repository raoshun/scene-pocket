# 開発ガイド

ローカルでの開発・起動手順。

## 必要条件

- Docker / Docker Compose
- Ollama（ホスト側で稼働済み。VisionモデルとLLMを1つ以上 pull 済みであること）

## 起動

```bash
cp .env.example .env   # 値を埋める（POSTGRES_PASSWORD、MINIO_ROOT_* は必ず変更）
docker compose up --build -d
```

- フロントエンド: http://localhost:3000
- API: http://localhost:8000 （ヘルスチェック: `/healthz`）
- MinIO コンソール: http://localhost:9001 （compose定義ではポート未公開。必要なら追記）

Ollamaはホスト側サービスを利用するため、コンテナからは `host.docker.internal:11434` でアクセスする。Compose定義に `extra_hosts: host.docker.internal:host-gateway` を設定済み。

## テスト

テスト実行には Docker イメージのビルドが必要（ホストへの直接インストールは行わない）。バックエンドおよびワーカーのテストはUnit 2・Unit 4の実装で追加される。

```bash
# 既存テストの実行（実装後）
docker compose run --rm api pytest
docker compose run --rm worker pytest

# フロントエンドの型チェック・ビルド検証
docker compose build frontend
```

## 設定ファイル

| ファイル | 内容 |
| --- | --- |
| `config/profiles.yaml` | 目標時間・編集スタイルのプリセット |
| `config/models.yaml` | AIモデル指定とパイプライン調整値 |

両方とも `/config` にボリュームマウントされ、コンテナ内で読み込まれる。

## ディレクトリ構成

[docs/deployment.md](deployment.md) を参照。

## 認証について

MVPではアプリ内認証を持たない。公開する場合はCloudflare Access等でアクセス制御を行う（[docs/security.md](security.md)参照）。
