from __future__ import annotations
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from evallakehouse.api.routes import router
from evallakehouse.config.settings import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s")
logging.getLogger("py4j").setLevel(logging.WARNING)
logging.getLogger("py4j.clientserver").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    from evallakehouse.api.jobs import init_pool, close_pool
    init_pool(settings.postgres.dsn)
    logger.info("API startup complete")
    yield
    close_pool()
    logger.info("API shutdown complete")


app = FastAPI(
    title="LLM Eval Lakehouse API",
    description="REST API for the LLM Evaluation Lakehouse platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(router, prefix="/api/v1")


@app.get("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn
    settings = get_settings()
    uvicorn.run("evallakehouse.api.main:app", host=settings.api.host, port=settings.api.port, reload=True)
