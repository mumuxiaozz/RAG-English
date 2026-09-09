from datetime import datetime

from pydantic import BaseModel


class KnowledgeStatus(BaseModel):
    document_count: int
    chunk_count: int
    indexed_at: datetime | None = None
    is_indexing: bool
    message: str | None = None
