"""노트 그래프 저장·불러오기. data/notes/{note_id}/graph.json"""
from __future__ import annotations

import json
import re
import secrets
from datetime import datetime
from pathlib import Path

from .. import config


def new_note_id(title: str) -> str:
    slug = re.sub(r"[^0-9A-Za-z가-힣]+", "-", title).strip("-")[:30] or "note"
    return f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}-{slug}"


def note_dir(note_id: str) -> Path:
    return config.DATA_DIR / "notes" / note_id


def save_graph(graph: dict) -> Path:
    d = note_dir(graph["note"]["id"])
    d.mkdir(parents=True, exist_ok=True)
    path = d / "graph.json"
    path.write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_graph(path_or_id: str | Path) -> dict:
    p = Path(path_or_id)
    if not p.exists():
        p = note_dir(str(path_or_id)) / "graph.json"
    return json.loads(p.read_text(encoding="utf-8"))
