from pathlib import Path

from app.rag.loaders import iter_supported_files, load_all
from app.rag.splitter import split_documents


def test_load_and_split_text_documents(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("Vocabulary and grammar notes.\n\nA useful example sentence.", encoding="utf-8")
    (tmp_path / "ignored.csv").write_text("not supported", encoding="utf-8")
    assert [item.name for item in iter_supported_files(tmp_path)] == ["notes.txt"]
    documents = load_all(tmp_path)
    chunks = split_documents(documents, chunk_size=40, overlap=5)
    assert len(chunks) >= 1
    assert chunks[0].source == "notes.txt"
    assert "Vocabulary" in chunks[0].text
