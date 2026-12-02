"""로컬 SQLite 저장소. 테이블 구조는 나중에 Supabase(PostgreSQL)로 옮기기 쉽게 단순하게 둔다.

- notes       노트 (지도 데이터 자체는 data/notes/<id>/graph.json)
- activities  피드에 쌓이는 활동 하나 (문제·대화·결과). 채점에 필요한 정답·기준도 여기 둔다
- attempts    학습 기록 — 항목 하나 × 시도 하나. **추가만 한다** (지도설계 ② 학습 기록)
- rubrics     항목별 채점 기준. 그 항목을 처음 출제할 때 만든다
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL,   -- preparing | ready | failed
    error TEXT, source_type TEXT, filename TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS activities (
    id TEXT PRIMARY KEY, note_id TEXT NOT NULL, kind TEXT NOT NULL, concept_id TEXT,
    status TEXT NOT NULL,                                               -- open | done
    payload TEXT NOT NULL, result TEXT, created_at TEXT NOT NULL, done_at TEXT
);
CREATE INDEX IF NOT EXISTS activities_note ON activities(note_id, created_at);
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, note_id TEXT NOT NULL, item_id TEXT NOT NULL,
    activity_id TEXT, mode TEXT NOT NULL,                               -- recognize | recall | explain | apply
    outcome TEXT NOT NULL,                                              -- correct | partial | missing | wrong
    aided INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS attempts_note ON attempts(note_id, item_id, created_at);
CREATE TABLE IF NOT EXISTS rubrics (
    note_id TEXT NOT NULL, item_id TEXT NOT NULL, criteria TEXT NOT NULL, created_at TEXT NOT NULL,
    PRIMARY KEY (note_id, item_id)
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


@contextmanager
def connect():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DATA_DIR / "app.db", timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


# ── 노트 ───────────────────────────────────────────────────

def create_note(note_id: str, title: str, source_type: str, filename: str) -> None:
    t = now()
    with connect() as c:
        c.execute("INSERT INTO notes VALUES (?,?,?,?,?,?,?,?)",
                  (note_id, title, "preparing", None, source_type, filename, t, t))


def set_note_status(note_id: str, status: str, error: str | None = None) -> None:
    with connect() as c:
        c.execute("UPDATE notes SET status=?, error=?, updated_at=? WHERE id=?", (status, error, now(), note_id))


def touch_note(note_id: str) -> None:
    with connect() as c:
        c.execute("UPDATE notes SET updated_at=? WHERE id=?", (now(), note_id))


def get_note(note_id: str) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone()
    return dict(row) if row else None


def list_notes() -> list[dict]:
    with connect() as c:
        return [dict(r) for r in c.execute("SELECT * FROM notes ORDER BY updated_at DESC")]


def delete_note(note_id: str) -> None:
    with connect() as c:
        for table in ("attempts", "activities", "rubrics"):
            c.execute(f"DELETE FROM {table} WHERE note_id=?", (note_id,))
        c.execute("DELETE FROM notes WHERE id=?", (note_id,))


# ── 활동 ───────────────────────────────────────────────────

def _activity(row) -> dict:
    d = dict(row)
    d["payload"] = json.loads(d["payload"])
    d["result"] = json.loads(d["result"]) if d["result"] else None
    return d


def create_activity(note_id: str, kind: str, concept_id: str | None, payload: dict) -> dict:
    aid = new_id("act")
    with connect() as c:
        c.execute("INSERT INTO activities VALUES (?,?,?,?,?,?,?,?,?)",
                  (aid, note_id, kind, concept_id, "open", json.dumps(payload, ensure_ascii=False), None, now(), None))
    touch_note(note_id)
    return get_activity(aid)


def get_activity(activity_id: str) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT * FROM activities WHERE id=?", (activity_id,)).fetchone()
    return _activity(row) if row else None


def update_activity(activity_id: str, payload: dict | None = None, result: dict | None = None,
                    done: bool = False) -> dict:
    with connect() as c:
        if payload is not None:
            c.execute("UPDATE activities SET payload=? WHERE id=?", (json.dumps(payload, ensure_ascii=False), activity_id))
        if result is not None:
            c.execute("UPDATE activities SET result=? WHERE id=?", (json.dumps(result, ensure_ascii=False), activity_id))
        if done:
            c.execute("UPDATE activities SET status='done', done_at=? WHERE id=?", (now(), activity_id))
    return get_activity(activity_id)


def list_activities(note_id: str) -> list[dict]:
    with connect() as c:
        rows = c.execute("SELECT * FROM activities WHERE note_id=? ORDER BY created_at, rowid", (note_id,)).fetchall()
    return [_activity(r) for r in rows]


# ── 학습 기록 ───────────────────────────────────────────────

def add_attempts(note_id: str, activity_id: str | None, records: list[dict]) -> None:
    """records: [{item_id, mode, outcome, aided}]"""
    t = now()
    with connect() as c:
        c.executemany(
            "INSERT INTO attempts (note_id, item_id, activity_id, mode, outcome, aided, created_at) VALUES (?,?,?,?,?,?,?)",
            [(note_id, r["item_id"], activity_id, r["mode"], r["outcome"], int(bool(r.get("aided"))), r.get("created_at", t))
             for r in records])


def list_attempts(note_id: str) -> list[dict]:
    with connect() as c:
        rows = c.execute("SELECT * FROM attempts WHERE note_id=? ORDER BY created_at, id", (note_id,)).fetchall()
    return [dict(r) for r in rows]


# ── 채점 기준 ───────────────────────────────────────────────

def get_rubrics(note_id: str, item_ids: list[str]) -> dict[str, list[str]]:
    if not item_ids:
        return {}
    with connect() as c:
        q = f"SELECT item_id, criteria FROM rubrics WHERE note_id=? AND item_id IN ({','.join('?' * len(item_ids))})"
        return {r["item_id"]: json.loads(r["criteria"]) for r in c.execute(q, (note_id, *item_ids))}


def save_rubrics(note_id: str, rubrics: dict[str, list[str]]) -> None:
    t = now()
    with connect() as c:
        c.executemany("INSERT OR REPLACE INTO rubrics VALUES (?,?,?,?)",
                      [(note_id, k, json.dumps(v, ensure_ascii=False), t) for k, v in rubrics.items()])
