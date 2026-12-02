"""자료 입력과 원문 구간 나누기.

- 입력(txt·md·pdf)은 모두 Document(쪽 목록)로 바꾼다.
- 구간은 문단 경계를 따르고, CHUNK_MAX 를 넘는 문단은 문장 경계에서 자른다 (지도설계 §8-3).
- 구간은 쪽을 넘지 않는다 (출처 쪽 표시를 정확히 하기 위해).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .config import CHUNK_MAX, CHUNK_MIN


@dataclass
class Document:
    title: str
    pages: list[str]
    source_type: str = "text"          # text | pdf
    notes: list[str] = field(default_factory=list)


@dataclass
class Chunk:
    id: str
    order: int
    page: int
    text: str

    def to_dict(self) -> dict:
        return {"id": self.id, "order": self.order, "page": self.page, "text": self.text}


def load_file(path: str | Path) -> Document:
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix in (".txt", ".md"):
        return Document(title=p.stem, pages=[p.read_text(encoding="utf-8", errors="replace")], source_type="text")
    if suffix == ".pdf":
        return _load_pdf(p)
    raise ValueError(f"지원하지 않는 형식: {suffix} (txt, md, pdf)")


def _load_pdf(p: Path) -> Document:
    from pypdf import PdfReader

    try:
        reader = PdfReader(str(p))
        pages = [(page.extract_text() or "").strip() for page in reader.pages]
    except Exception as e:  # noqa: BLE001 - pypdf 오류 종류가 많다
        raise ValueError(f"PDF를 읽을 수 없습니다: {e}") from e
    notes = [f"{i}쪽: 추출된 글자가 거의 없습니다 (스캔 이미지일 수 있음)"
             for i, t in enumerate(pages, start=1) if len(t) < 20]
    if not any(pages):
        raise ValueError("PDF에서 텍스트를 추출할 수 없습니다.")
    return Document(title=p.stem, pages=pages, source_type="pdf", notes=notes)


# ── 구간 나누기 ─────────────────────────────────────────────

_HEADING = re.compile(r"^\s{0,3}#{1,6}\s")
_SENTENCE_END = re.compile(r"(?<=[.!?。])\s+")


def _paragraphs(page_text: str) -> list[str]:
    """빈 줄과 마크다운 제목을 경계로 문단을 나눈다. 제목은 다음 문단에 붙인다."""
    blocks: list[str] = []
    current: list[str] = []
    for line in page_text.replace("\r\n", "\n").split("\n"):
        if not line.strip():
            if current:
                blocks.append("\n".join(current).strip())
                current = []
            continue
        if _HEADING.match(line) and current:
            blocks.append("\n".join(current).strip())
            current = []
        current.append(line.rstrip())
    if current:
        blocks.append("\n".join(current).strip())
    # 제목만 있는 블록은 다음 블록과 합친다
    merged: list[str] = []
    pending = ""
    for b in blocks:
        if _HEADING.match(b) and "\n" not in b:
            pending = f"{pending}\n{b}".strip() if pending else b
            continue
        merged.append(f"{pending}\n{b}" if pending else b)
        pending = ""
    if pending:
        merged.append(pending)
    return [m for m in merged if m.strip()]


def _split_long(text: str, limit: int) -> list[str]:
    """limit 을 넘는 문단을 문장 경계에서 나눈다. 문장 하나가 너무 길면 글자 수로 자른다."""
    if len(text) <= limit:
        return [text]
    pieces: list[str] = []
    current = ""
    for sentence in _SENTENCE_END.split(text):
        while len(sentence) > limit:            # 문장 하나가 limit 보다 길 때
            if current:
                pieces.append(current)
                current = ""
            pieces.append(sentence[:limit])
            sentence = sentence[limit:]
        if current and len(current) + 1 + len(sentence) > limit:
            pieces.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}" if current else sentence
    if current:
        pieces.append(current)
    return pieces


def chunk_document(doc: Document, min_len: int = CHUNK_MIN, max_len: int = CHUNK_MAX) -> list[Chunk]:
    chunks: list[Chunk] = []

    def emit(page: int, text: str) -> None:
        text = text.strip()
        if text:
            chunks.append(Chunk(id=f"c{len(chunks) + 1}", order=len(chunks), page=page, text=text))

    for page_no, page_text in enumerate(doc.pages, start=1):
        parts: list[str] = []
        for para in _paragraphs(page_text):
            parts.extend(_split_long(para, max_len))
        # 문단을 max_len 안에서 이어 붙인다. 제목으로 시작하는 문단은 min_len 을 채웠으면 새 구간을 연다.
        current = ""
        for part in parts:
            starts_section = bool(_HEADING.match(part))
            if current and (len(current) + 2 + len(part) > max_len or (starts_section and len(current) >= min_len)):
                emit(page_no, current)
                current = part
            else:
                current = f"{current}\n\n{part}" if current else part
        # 쪽 끝에 남은 아주 짧은 조각은 앞 구간에 붙인다 (들어가면)
        prev = chunks[-1] if chunks and chunks[-1].page == page_no else None
        if prev and current and len(current) < min_len // 2 and len(prev.text) + 2 + len(current) <= max_len:
            prev.text = f"{prev.text}\n\n{current.strip()}"
        else:
            emit(page_no, current)
    return chunks
