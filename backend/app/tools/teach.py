"""④ 선생님 모드 — 사용자가 AI 학생에게 개념을 설명한다 (설명하기 방식).

AI 학생은 설명에서 빠진 항목을 골라 꼬리 질문을 최대 MAX_FOLLOW_UPS 번 한다.
평가는 사용자 말만 근거로 항목마다 판정한다. 대상은 원리·비교 항목(설명이 필요한 항목) 우선.
"""
from __future__ import annotations

from collections.abc import Iterator

from ..graph.generate import render_prompt
from ..llm import LLMClient
from .. import db
from .common import (ITEM_RESULTS, STR, ToolError, _obj, clean_results, concept, concept_items, context, record,
                     with_statements)

MAX_FOLLOW_UPS = 2
SCHEMA = _obj({"results": ITEM_RESULTS, "feedback": STR})


def create(note_id: str, graph: dict, concept_id: str) -> dict:
    c = concept(graph, concept_id)
    core = concept_items(graph, concept_id, core_only=True)
    targets = [it for it in core if it["required_mode"] == "explain"] or core
    if not targets:
        raise ToolError(f"'{c['title']}'에 핵심 항목이 없습니다.")
    opening = f"선생님, '{c['title']}'이(가) 뭔지 잘 모르겠어요. 설명해 주실 수 있어요?"
    return db.create_activity(note_id, "teach", concept_id, {
        "item_ids": [it["id"] for it in targets],
        "history": [{"role": "assistant", "content": opening}]})


def follow_ups(activity: dict) -> int:
    return sum(m["role"] == "assistant" for m in activity["payload"]["history"]) - 1   # 첫 인사 제외


def reply_stream(llm: LLMClient, graph: dict, activity: dict, message: str) -> Iterator[str]:
    """사용자 설명을 받고 AI 학생의 꼬리 질문을 흘려보낸다."""
    if activity["status"] == "done":
        raise ToolError("이미 평가를 받은 수업입니다.")
    message = message.strip()
    if not message:
        raise ToolError("설명을 입력해 주세요.")
    hist = activity["payload"]["history"]
    if hist[-1]["role"] == "user":
        raise ToolError("AI 학생의 답을 기다리는 중입니다.")
    if follow_ups(activity) > MAX_FOLLOW_UPS:
        raise ToolError("AI 학생과의 대화가 끝났어요. 평가를 받아 보세요.")
    last_turn = follow_ups(activity) == MAX_FOLLOW_UPS
    ids = activity["payload"]["item_ids"]
    system, _ = render_prompt("teach_student", context=context(graph, activity["concept_id"]), item_ids=", ".join(ids))
    if last_turn:
        system += "\n\n이번이 마지막 답입니다. 더 묻지 말고, 설명을 듣고 이해한 점을 한두 문장으로 말하며 고마움을 표하세요."
    messages = hist[1:] + [{"role": "user", "content": message}]      # 첫 인사는 시스템 쪽 상황이라 빼고 보낸다
    parts: list[str] = []
    for piece in llm.stream_text("teach_student", system, messages,
                                 context={"graph": graph, "concept_id": activity["concept_id"]}):
        parts.append(piece)
        yield piece
    cur = db.get_activity(activity["id"])["payload"]
    cur["history"] += [{"role": "user", "content": message}, {"role": "assistant", "content": "".join(parts)}]
    db.update_activity(activity["id"], payload=cur)


def finish(llm: LLMClient, note_id: str, graph: dict, activity: dict) -> dict:
    if activity["status"] == "done":
        raise ToolError("이미 평가를 받았습니다.")
    hist = activity["payload"]["history"]
    if not any(m["role"] == "user" for m in hist):
        raise ToolError("설명을 한 번 이상 해야 평가를 받을 수 있어요.")
    ids = activity["payload"]["item_ids"]
    convo = "\n".join(f"{'사용자(선생님)' if m['role'] == 'user' else 'AI 학생'}: {m['content']}" for m in hist)
    system, user = render_prompt("teach_grade", context=context(graph, activity["concept_id"], ids),
                                 item_ids=", ".join(ids), history=convo)
    raw = llm.complete_json("teach_grade", system, user, SCHEMA, context={"item_ids": ids})
    results = clean_results(raw["results"], ids)
    record(note_id, activity["id"], results, mode="explain")
    return db.update_activity(activity["id"], result={
        "results": with_statements(graph, results), "feedback": raw["feedback"]}, done=True)


def view(activity: dict) -> dict:
    n = follow_ups(activity)
    return {"history": activity["payload"]["history"], "follow_ups_left": max(0, MAX_FOLLOW_UPS - n),
            "can_reply": activity["status"] == "open" and n <= MAX_FOLLOW_UPS,
            "result": activity["result"]}
