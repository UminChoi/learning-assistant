"""노트: 자료 업로드 → 백그라운드에서 지도 생성 → 상태 조회."""
from __future__ import annotations

import threading
from pathlib import Path

from . import db
from .graph.generate import build_graph
from .graph.store import load_graph, new_note_id, note_dir, save_graph
from .ingest import load_file
from .llm import LLMClient

ALLOWED = {".pdf", ".txt", ".md"}
MAX_BYTES = 20 * 1024 * 1024


def create_from_upload(llm_factory, filename: str, data: bytes, title: str | None = None,
                       background: bool = True) -> dict:
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED:
        raise ValueError(f"지원하지 않는 형식입니다: {suffix or '확장자 없음'} (PDF, 텍스트, 마크다운)")
    if not data:
        raise ValueError("빈 파일입니다.")
    if len(data) > MAX_BYTES:
        raise ValueError("파일이 너무 큽니다 (최대 20MB).")
    title = (title or "").strip() or Path(filename).stem
    note_id = new_note_id(title)
    d = note_dir(note_id)
    d.mkdir(parents=True, exist_ok=True)
    src = d / f"source{suffix}"
    src.write_bytes(data)
    db.create_note(note_id, title, "pdf" if suffix == ".pdf" else "text", filename)
    if background:
        threading.Thread(target=_build, args=(llm_factory, note_id, title, src), daemon=True).start()
    else:
        _build(llm_factory, note_id, title, src)
    return db.get_note(note_id)


def _build(llm_factory, note_id: str, title: str, src: Path) -> None:
    try:
        doc = load_file(src)
        doc.title = title
        llm: LLMClient = llm_factory()
        graph = build_graph(doc, llm, note_id=note_id)
        save_graph(graph)
        db.set_note_status(note_id, "ready")
    except Exception as e:  # noqa: BLE001 - 실패 이유를 노트에 남긴다
        db.set_note_status(note_id, "failed", str(e)[:500])


def graph_of(note_id: str) -> dict:
    return load_graph(note_dir(note_id) / "graph.json")


SAMPLE_MAPS = Path(__file__).resolve().parent.parent / "samples" / "maps"


def create_from_sample(name: str = "운영체제_프로세스와_스레드") -> dict:
    """저장해 둔 샘플 지도로 노트를 만든다 — LLM 호출 없이 화면·도구를 시험할 때."""
    src = SAMPLE_MAPS / name / "graph.json"
    if not src.exists():
        raise ValueError(f"샘플 지도가 없습니다: {name}")
    graph = load_graph(src)
    title = f"{graph['note']['title'].replace('_', ' ')} (샘플)"
    note_id = new_note_id(title)
    graph["note"] = {**graph["note"], "id": note_id, "title": title}
    save_graph(graph)
    db.create_note(note_id, title, graph["note"]["source_type"], f"sample:{name}")
    db.set_note_status(note_id, "ready")
    return db.get_note(note_id)
