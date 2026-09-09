from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader


SUPPORTED_EXTENSIONS = {".pdf", ".md", ".markdown", ".txt"}


@dataclass
class RawDocument:
    source: str
    text: str
    page: int | None = None


def iter_supported_files(root: Path) -> list[Path]:
    if not root.exists():
        return []
    return sorted(
        path for path in root.rglob("*")
        if path.is_file() and not path.name.startswith(".") and path.suffix.lower() in SUPPORTED_EXTENSIONS
    )


def load_file(path: Path, root: Path) -> list[RawDocument]:
    source = str(path.relative_to(root)).replace("\\", "/")
    if path.suffix.lower() == ".pdf":
        reader = PdfReader(str(path))
        return [RawDocument(source=source, text=page.extract_text() or "", page=index + 1) for index, page in enumerate(reader.pages)]
    return [RawDocument(source=source, text=path.read_text(encoding="utf-8", errors="ignore"))]


def load_all(root: Path) -> list[RawDocument]:
    documents: list[RawDocument] = []
    for file_path in iter_supported_files(root):
        try:
            documents.extend(load_file(file_path, root))
        except Exception as exc:  # keep one malformed file from blocking the remaining library
            documents.append(RawDocument(source=f"{file_path.name}（读取失败：{exc}）", text=""))
    return [item for item in documents if item.text.strip()]
