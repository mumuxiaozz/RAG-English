import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .database import init_db
from .routers import auth, conversations, knowledge
from .services.rag_service import rag_store


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    if settings.auto_reindex_on_startup:
        try:
            rag_store.rebuild()
        except Exception:
            logger.exception("资料库启动索引失败；应用仍将启动，可稍后手动重建索引")
    else:
        logger.info("已跳过启动时自动重建索引，可通过知识库接口手动重建")
    yield


settings = get_settings()
app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(auth.router)
app.include_router(conversations.router)
app.include_router(knowledge.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
