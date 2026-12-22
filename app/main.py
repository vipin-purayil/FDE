from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import router
from app.core.config import get_settings
from app.core.http import register_error_handlers, request_logging
from app.db import get_engine


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    get_settings()
    try:
        yield
    finally:
        if get_engine.cache_info().currsize:
            get_engine().dispose()
            get_engine.cache_clear()


app = FastAPI(
    title="EVABOT Employee Profile API",
    version="0.1.0",
    description="Week 1: health and authenticated, own-employee profile access.",
    lifespan=lifespan,
)
app.middleware("http")(request_logging)
register_error_handlers(app)
app.include_router(router)
