import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Conversation, Message, User
from ..schemas import ConversationCreate, ConversationRead, MessageCreate, MessageRead
from ..services.chat_service import stream_answer
from ..services.rag_service import rag_store
from .dependencies import get_current_user


router = APIRouter(prefix="/api/conversations", tags=["conversations"])


def owned_conversation(db: Session, conversation_id: int, user_id: int) -> Conversation:
    conversation = db.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user_id))
    if conversation is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    return conversation


@router.get("", response_model=list[ConversationRead])
def list_conversations(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[Conversation]:
    return list(db.scalars(select(Conversation).where(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc())).all())


@router.post("", response_model=ConversationRead, status_code=status.HTTP_201_CREATED)
def create_conversation(payload: ConversationCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Conversation:
    conversation = Conversation(user_id=user.id, title=payload.title.strip() or "新对话")
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


@router.get("/{conversation_id}/messages", response_model=list[MessageRead])
def list_messages(conversation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[MessageRead]:
    conversation = owned_conversation(db, conversation_id, user.id)
    messages = db.scalars(select(Message).where(Message.conversation_id == conversation.id).order_by(Message.created_at.asc())).all()
    return [MessageRead(id=item.id, role=item.role, content=item.content, sources=json.loads(item.sources_json or "[]"), created_at=item.created_at) for item in messages]


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(conversation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> None:
    conversation = owned_conversation(db, conversation_id, user.id)
    db.delete(conversation)
    db.commit()


@router.post("/{conversation_id}/messages/stream")
def send_message(conversation_id: int, payload: MessageCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> StreamingResponse:
    conversation = owned_conversation(db, conversation_id, user.id)
    question = payload.content.strip()
    if not question:
        raise HTTPException(status_code=422, detail="问题不能为空")
    db.add(Message(conversation_id=conversation.id, role="user", content=question))
    conversation.updated_at = datetime.utcnow()
    if conversation.title == "新对话":
        conversation.title = question[:30] + ("…" if len(question) > 30 else "")
    db.commit()
    return StreamingResponse(stream_answer(db, conversation, question, rag_store), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
