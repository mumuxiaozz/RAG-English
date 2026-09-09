from fastapi import APIRouter, Depends

from ..models import User
from ..schemas import KnowledgeStatus
from ..services.rag_service import rag_store
from .dependencies import get_current_user


router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


@router.get("/status", response_model=KnowledgeStatus)
def status(_: User = Depends(get_current_user)) -> dict:
    return rag_store.status()


@router.post("/reindex", response_model=KnowledgeStatus)
def reindex(_: User = Depends(get_current_user)) -> dict:
    return rag_store.rebuild()
