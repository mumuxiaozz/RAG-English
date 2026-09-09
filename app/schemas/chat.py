from datetime import datetime

from pydantic import BaseModel, Field


class ConversationCreate(BaseModel):
    title: str = Field(default="新对话", max_length=100)


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=8000)


class ConversationRead(BaseModel):
    id: int
    title: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SourceItem(BaseModel):
    source: str
    page: int | None = None
    snippet: str
    score: float | None = None


class MessageRead(BaseModel):
    id: int
    role: str
    content: str
    sources: list[SourceItem] = []
    created_at: datetime

    model_config = {"from_attributes": True}
