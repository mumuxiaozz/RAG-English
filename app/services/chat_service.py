import json
from collections.abc import Generator

from openai import OpenAI
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Conversation, Message
from ..rag.vector_store import VectorStore


def sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def stream_answer(db: Session, conversation: Conversation, question: str, rag: VectorStore) -> Generator[str, None, None]:
    settings = get_settings()
    sources = rag.search(question)
    context_parts = []
    for item in sources:
        page_note = f"，第{item['page']}页" if item.get("page") else ""
        context_parts.append(f"【资料：{item['source']}{page_note}】\n{item['text']}")
    context = "\n\n".join(context_parts)
    system = (
        "你是专业、耐心的四六级英语辅导老师。请用中文解释，必要时保留英文例句。"
        "优先依据提供的本地资料回答；如果资料不足，要明确说明‘本地资料中未找到充分依据’，"
        "不要编造资料来源。可以在此基础上提供通用英语学习建议，并区分资料结论与一般知识。"
    )
    if context:
        system += f"\n\n本次检索到的本地资料：\n{context}"
    else:
        system += "\n\n本次没有检索到本地资料，请明确告知用户当前资料库为空或没有匹配内容。"

    history = db.scalars(
        select(Message).where(Message.conversation_id == conversation.id).order_by(Message.created_at.desc(), Message.id.desc()).limit(12)
    ).all()
    messages = [{"role": "system", "content": system}]
    for item in reversed(history):
        messages.append({"role": item.role, "content": item.content})
    if not settings.llm_base_url or not settings.llm_api_key or not settings.llm_model:
        yield sse("error", {"message": "尚未配置大模型，请先在 backend/.env 中填写 LLM_BASE_URL、LLM_API_KEY 和 LLM_MODEL。"})
        return

    yield sse("message_start", {"sources": [{key: item[key] for key in ("source", "page", "snippet", "score")} for item in sources]})
    client = OpenAI(api_key=settings.llm_api_key, base_url=settings.llm_base_url.rstrip("/"))
    answer_parts: list[str] = []
    try:
        response = client.chat.completions.create(model=settings.llm_model, messages=messages, stream=True, temperature=0.25)
        for chunk in response:
            token = chunk.choices[0].delta.content if chunk.choices else None
            if token:
                answer_parts.append(token)
                yield sse("token", {"content": token})
        answer = "".join(answer_parts).strip()
        if answer:
            db.add(Message(conversation_id=conversation.id, role="assistant", content=answer, sources_json=json.dumps(sources, ensure_ascii=False)))
            db.commit()
        yield sse("sources", {"sources": [{key: item[key] for key in ("source", "page", "snippet", "score")} for item in sources]})
        yield sse("done", {"message": "回答完成"})
    except Exception as exc:
        yield sse("error", {"message": f"模型调用失败：{exc}"})
