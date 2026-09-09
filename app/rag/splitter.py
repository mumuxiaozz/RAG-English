import re
from dataclasses import dataclass

from .loaders import RawDocument


@dataclass
class TextChunk:
    id: str
    source: str
    text: str
    page: int | None


def split_documents(documents: list[RawDocument], chunk_size: int = 900, overlap: int = 120) -> list[TextChunk]:
    chunks: list[TextChunk] = []
    for document in documents:
        normalized = re.sub(r"\n{3,}", "\n\n", document.text).strip()
        if not normalized:
            continue
        start = 0
        index = 0
        while start < len(normalized):
            end = min(start + chunk_size, len(normalized))
            if end < len(normalized):
                boundary = max(normalized.rfind("\n", start, end), normalized.rfind("。", start, end), normalized.rfind(".", start, end))
                if boundary > start + chunk_size // 2:
                    end = boundary + 1
            text = normalized[start:end].strip()
            if text:
                page_key = f"p{document.page}" if document.page else "p0"
                chunks.append(TextChunk(id=f"{document.source}:{page_key}:c{index}", source=document.source, text=text, page=document.page))
                index += 1
            if end >= len(normalized):
                break
            start = max(end - overlap, start + 1)
    return chunks
