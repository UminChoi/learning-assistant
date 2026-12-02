"""HTTP API (FastAPI). 화면(Next.js)은 이 API만 쓴다.

실행: uvicorn app.api:app --reload --port 8000
"""
from __future__ import annotations

import os
from collections.abc import Iterator
from itertools import chain

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

from . import config, db, learner, notes, tools
from .llm import LLMClient, LLMError, make_client
from .tools import apply, lesson, recall, start_quiz, teach
from .tools.common import ToolError, states_for

config.load_env()
app = FastAPI(title="학습 노트 API", version="0.1")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(","),
    allow_methods=["*"], allow_headers=["*"],
)

_llm: LLMClient | None = None


def llm() -> LLMClient:
    global _llm
    if _llm is None:
        _llm = make_client()
    return _llm


@app.exception_handler(ToolError)
@app.exception_handler(ValueError)
async def _bad_request(_, e: Exception):
    return JSONResponse(status_code=400, content={"detail": str(e)})


@app.exception_handler(LLMError)
async def _llm_error(_, e: Exception):
    return JSONResponse(status_code=502, content={"detail": f"AI 호출 실패: {e}"})


# ── 공통 ───────────────────────────────────────────────────

def _note(note_id: str) -> dict:
    n = db.get_note(note_id)
    if n is None:
        raise HTTPException(404, "노트가 없습니다.")
    return n


def _ready_graph(note_id: str) -> dict:
    n = _note(note_id)
    if n["status"] != "ready":
        raise HTTPException(409, "지도가 아직 준비되지 않았습니다.")
    return notes.graph_of(note_id)


def _activity(activity_id: str, kind: str | None = None) -> tuple[dict, dict]:
    a = db.get_activity(activity_id)
    if a is None or (kind and a["kind"] != kind):
        raise HTTPException(404, "활동이 없습니다.")
    return a, _ready_graph(a["note_id"])


def _stream(gen: Iterator[str]) -> StreamingResponse:
    """첫 조각을 미리 받아 둔다 — 요청 오류(ToolError)를 스트림 시작 전에 400으로 돌려주기 위해."""
    try:
        first = next(gen)
    except StopIteration:
        first = ""
    return StreamingResponse(chain([first], gen), media_type="text/plain; charset=utf-8")


def _summary(note: dict) -> dict:
    out = {**note, "progress": None}
    if note["status"] == "ready":
        graph = notes.graph_of(note["id"])
        out["progress"] = states_for(graph, note["id"])["progress"]
        out["pages"] = graph["note"]["pages"]
    return out


# ── 노트 ───────────────────────────────────────────────────

@app.get("/api/health")
def health():
    return {"ok": True, "provider": os.environ.get("LLM_PROVIDER", "anthropic")}


@app.get("/api/notes")
def list_notes():
    return [_summary(n) for n in db.list_notes()]


@app.post("/api/notes", status_code=201)
async def upload_note(file: UploadFile = File(...), title: str = Form("")):
    data = await file.read()
    return notes.create_from_upload(llm, file.filename or "upload", data, title)


@app.post("/api/notes/sample", status_code=201)
def sample_note():
    return notes.create_from_sample()


@app.get("/api/notes/{note_id}")
def get_note(note_id: str):
    return _summary(_note(note_id))


@app.delete("/api/notes/{note_id}", status_code=204)
def delete_note(note_id: str):
    _note(note_id)
    db.delete_note(note_id)


@app.get("/api/notes/{note_id}/graph")
def get_graph(note_id: str):
    """그래프 뷰용 — 개념까지만 (항목 문장은 보내지 않는다, 지도설계 §8-4)."""
    graph = _ready_graph(note_id)
    states = states_for(graph, note_id)
    return {
        "topics": graph["topics"],
        "concepts": [{**{k: c[k] for k in ("id", "topic_id", "title", "order", "summary", "prerequisites")},
                      **states["concepts"][c["id"]]} for c in graph["concepts"]],
        "progress": states["progress"],
    }


@app.get("/api/notes/{note_id}/feed")
def get_feed(note_id: str):
    graph = _ready_graph(note_id)
    states = states_for(graph, note_id)
    titles = {c["id"]: c["title"] for c in graph["concepts"]}
    acts = []
    for a in db.list_activities(note_id):
        v = tools.view(a)
        v["concept_title"] = titles.get(a["concept_id"])
        acts.append(v)
    return {
        "note": _summary(_note(note_id)),
        "map": {"topics": len(graph["topics"]), "concepts": len(graph["concepts"]),
                "core_items": states["progress"]["core_items"]},
        "activities": acts,
        "progress": states["progress"],
        "concept_states": {cid: s["state"] for cid, s in states["concepts"].items()},
        "recommendations": learner.recommend(graph, states),
    }


# ── 검증 도구 ───────────────────────────────────────────────

class NewActivity(BaseModel):
    kind: str                     # lesson | recall | teach | apply
    concept_id: str
    style: str = "plain"          # lesson 설명 방식


class Answer(BaseModel):
    text: str = ""
    answers: dict[str, int] = {}  # 시작 문제: {qid: 보기 번호, 모르겠어요 = -1}


class Message(BaseModel):
    message: str


@app.post("/api/notes/{note_id}/start-quiz", status_code=201)
def create_start_quiz(note_id: str):
    graph = _ready_graph(note_id)
    existing = [a for a in db.list_activities(note_id) if a["kind"] == "start_quiz"]
    if existing:
        return tools.view(existing[0])
    return tools.view(start_quiz.create(llm(), note_id, graph))


@app.post("/api/notes/{note_id}/activities", status_code=201)
def create_activity(note_id: str, body: NewActivity):
    graph = _ready_graph(note_id)
    if body.kind == "lesson":
        a = lesson.create(note_id, graph, body.concept_id, body.style)
    elif body.kind == "recall":
        a = recall.create(note_id, graph, body.concept_id)
    elif body.kind == "teach":
        a = teach.create(note_id, graph, body.concept_id)
    elif body.kind == "apply":
        a = apply.create(llm(), note_id, graph, body.concept_id)
    else:
        raise ToolError(f"알 수 없는 활동: {body.kind}")
    return tools.view(a)


@app.get("/api/activities/{activity_id}")
def get_activity(activity_id: str):
    a, _ = _activity(activity_id)
    return tools.view(a)


@app.post("/api/activities/{activity_id}/answer")
def answer(activity_id: str, body: Answer):
    a, graph = _activity(activity_id)
    nid = a["note_id"]
    if a["kind"] == "start_quiz":
        a = start_quiz.answer(nid, a, body.answers)
    elif a["kind"] == "lesson":
        a = lesson.answer(llm(), nid, graph, a, body.text)
    elif a["kind"] == "recall":
        a = recall.submit(llm(), nid, graph, a, body.text)
    elif a["kind"] == "apply":
        a = apply.answer(llm(), nid, graph, a, body.text)
    else:
        raise ToolError("이 활동은 답을 제출하지 않습니다.")
    return tools.view(a)


@app.post("/api/activities/{activity_id}/hint")
def hint(activity_id: str):
    a, _ = _activity(activity_id)
    if a["kind"] == "lesson":
        return tools.view(lesson.hint(a))
    if a["kind"] == "apply":
        return tools.view(apply.hint(a))
    raise ToolError("이 활동에는 힌트가 없습니다.")


@app.post("/api/activities/{activity_id}/explain")
def explain(activity_id: str):
    a, graph = _activity(activity_id, "lesson")
    return _stream(lesson.explain_stream(llm(), graph, a))


@app.post("/api/activities/{activity_id}/chat")
def chat(activity_id: str, body: Message):
    a, graph = _activity(activity_id, "lesson")
    return _stream(lesson.chat_stream(llm(), graph, a, body.message))


@app.post("/api/activities/{activity_id}/check")
def check(activity_id: str):
    a, graph = _activity(activity_id, "lesson")
    return tools.view(lesson.make_check(llm(), a["note_id"], graph, a))


@app.post("/api/activities/{activity_id}/reply")
def reply(activity_id: str, body: Message):
    a, graph = _activity(activity_id, "teach")
    return _stream(teach.reply_stream(llm(), graph, a, body.message))


@app.post("/api/activities/{activity_id}/finish")
def finish(activity_id: str):
    a, graph = _activity(activity_id, "teach")
    return tools.view(teach.finish(llm(), a["note_id"], graph, a))
