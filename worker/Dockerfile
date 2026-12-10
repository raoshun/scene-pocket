# ScenePocket ワーカー（Celery + FFmpeg）
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/srv \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /srv

COPY worker/requirements.txt /srv/requirements.txt
RUN pip install --no-cache-dir -r /srv/requirements.txt

# テスト実行のため開発依存も入れる（運用時に削るのは将来の最適化）
COPY backend/requirements-dev.txt /srv/requirements-dev.txt
RUN pip install --no-cache-dir -r /srv/requirements-dev.txt

# ワーカーはバックエンドのORM・設定・ストレージを再利用する
COPY backend/app /srv/app
COPY shared /srv/shared
COPY worker /srv/worker
# config/models.yaml の読み込みテスト用（運用時は /config へボリュームマウントする）
COPY config /srv/config

CMD ["celery", "-A", "worker.celery_app", "worker", "--loglevel=info"]
