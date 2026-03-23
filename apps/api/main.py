from fastapi import FastAPI

from apps.api.routers.v1 import router as v1_router
from packages.common.bootstrap import get_container


def create_app() -> FastAPI:
    app = FastAPI(
        title="Agentic Energy AI",
        version="0.1.0",
        description="MVP autonomy loop for energy optimization",
    )
    get_container()
    app.include_router(v1_router, prefix="/v1")
    return app


app = create_app()
