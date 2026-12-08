"""FastAPI アプリケーション。"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import edit_plans as edit_plans_api
from app.api import jobs as jobs_api
from app.api import projects as projects_api
from app.core.config import get_settings
from app.core.db import Base, get_engine
from app.models import AppSetting  # noqa: F401  # 全モデルのメタデータ登録のため


@asynccontextmanager
async def lifespan(app: FastAPI):
    # MVPはAlembicを使わず起動時にテーブルを作成する（docs/roadmap.md 技術決定事項）
    Base.metadata.create_all(get_engine())
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level.upper())

    app = FastAPI(title="ScenePocket API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(projects_api.router)
    app.include_router(edit_plans_api.router)
    app.include_router(jobs_api.router)

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
