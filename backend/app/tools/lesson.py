"""② 설명 + 대화 / 확인 문제.

1. explain_stream — 개념 설명을 흘려보낸다 (근거: 개념 요약·항목·원문 구간만)
2. chat_stream    — 이 개념에 대해서만 묻고 답한다 (자유 Q&A 지양, 결정 4)
3. make_check     — 약점 → 확인 중 → 미확인 순으로 항목 하나를 골라 단답 확인 문제
4. hint / answer  — 힌트를 보면 '도움받은 성공'. 답은 떠올리기(recall) 방식으로 기록
"""
from __future__ import annotations

from collections.abc import Iterator

from ..graph.generate import render_prompt
from ..llm import LLMClient
from .. import db
from .common import (OUTCOME, STR, STR_LIST, ToolError, _obj, concept, context, ensure_rubrics, pick_items,
                     record, states_for, with_statements)

STYLES = {"plain": "핵심부터 차근차근 설명해 주세요.",
          "example": "실생활 사례를 들어 설명해 주세요.",
          "analogy": "비유를 들어 설명해 주세요.",
          "steps": "단계별로 나눠 설명해 주세요."}
CHECK_SCHEMA = _obj({"prompt": STR, "hints": STR_LIST, "model_answer": STR})
GRADE_SCHEMA = _obj({"outcome": OUTCOME, "feedback": STR})
MAX_CHAT = 6


def create(note_id: str, graph: dict, concept_id: str, style: str = "plain") -> dict:
    concept(graph, concept_id)
    if style not in STYLES:
        raise ToolError(f"알 수 없는 설명 방식: {style}")
    return db.create_activity(note_id, "lesson", concept_id,
                              {"style": style, "explanation": "", "chat": [], "check": None})


def _saving(activity: dict, stream: Iterator[str], save) -> Iterator[str]:
    """흘려보내면서 모으고, 끝나면 저장한다."""
    parts: list[str] = []
    for piece in stream:
        parts.append(piece)
        yield piece
    save("".join(parts))


def explain_stream(llm: LLMClient, graph: dict, activity: dict) -> Iterator[str]:
    p = activity["payload"]
    if p["explanation"]:
        yield p["explanation"]
        return
    system, _ = render_prompt("explain", context=context(graph, activity["concept_id"]))
    stream = llm.stream_text("explain", system, [{"role": "user", "content": STYLES[p["style"]]}],
                             context={"graph": graph, "concept_id": activity["concept_id"]})

    def save(text: str) -> None:
        cur = db.get_activity(activity["id"])["payload"]
        cur["explanation"] = text
        db.update_activity(activity["id"], payload=cur)
    yield from _saving(activity, stream, save)


def chat_stream(llm: LLMClient, graph: dict, activity: dict, message: str) -> Iterator[str]:
    message = message.strip()
    if not message:
        raise ToolError("질문을 입력해 주세요.")
    p = activity["payload"]
    if sum(m["role"] == "user" for m in p["chat"]) >= MAX_CHAT:
        raise ToolError("이 수업에서 할 수 있는 질문을 모두 했어요. 확인 문제로 넘어가요.")
    system, _ = render_prompt("chat", context=context(graph, activity["concept_id"]))
    history = ([{"role": "user", "content": "설명해 주세요."}, {"role": "assistant", "content": p["explanation"]}]
               if p["explanation"] else [])
    messages = history + p["chat"] + [{"role": "user", "content": message}]
    stream = llm.stream_text("chat", system, messages, context={"graph": graph, "concept_id": activity["concept_id"]})

    def save(text: str) -> None:
        cur = db.get_activity(activity["id"])["payload"]
        cur["chat"] += [{"role": "user", "content": message}, {"role": "assistant", "content": text}]
        db.update_activity(activity["id"], payload=cur)
    yield from _saving(activity, stream, save)


def make_check(llm: LLMClient, note_id: str, graph: dict, activity: dict) -> dict:
    p = activity["payload"]
    if p["check"]:
        return activity
    target = pick_items(graph, states_for(graph, note_id), activity["concept_id"], limit=1)[0]
    ensure_rubrics(llm, note_id, graph, [target["id"]])
    system, user = render_prompt("check_question", context=context(graph, activity["concept_id"]),
                                 item_id=target["id"], statement=target["statement"])
    raw = llm.complete_json("check_question", system, user, CHECK_SCHEMA, context={"item": target})
    p["check"] = {"item_id": target["id"], "prompt": raw["prompt"], "hints": raw["hints"][:2],
                  "model_answer": raw["model_answer"], "hints_used": 0}
    return db.update_activity(activity["id"], payload=p)


def hint(activity: dict) -> dict:
    p = activity["payload"]
    if not p["check"] or activity["status"] == "done":
        raise ToolError("힌트를 볼 확인 문제가 없습니다.")
    p["check"]["hints_used"] = min(p["check"]["hints_used"] + 1, len(p["check"]["hints"]))
    return db.update_activity(activity["id"], payload=p)


def answer(llm: LLMClient, note_id: str, graph: dict, activity: dict, text: str) -> dict:
    p = activity["payload"]
    if not p["check"]:
        raise ToolError("확인 문제가 아직 없습니다.")
    if activity["status"] == "done":
        raise ToolError("이미 답한 문제입니다.")
    if not text.strip():
        raise ToolError("답을 써야 제출할 수 있어요.")
    chk = p["check"]
    criteria = ensure_rubrics(llm, note_id, graph, [chk["item_id"]])[chk["item_id"]]
    system, user = render_prompt("grade_answer", prompt=chk["prompt"], model_answer=chk["model_answer"],
                                 criteria="\n".join(f"- {c}" for c in criteria), answer=text.strip())
    raw = llm.complete_json("grade_answer", system, user, GRADE_SCHEMA, context={"answer": text})
    results = [{"item_id": chk["item_id"], "outcome": raw["outcome"], "note": raw["feedback"]}]
    record(note_id, activity["id"], results, mode="recall", aided=chk["hints_used"] > 0)
    return db.update_activity(activity["id"], result={
        "answer": text.strip(), "results": with_statements(graph, results), "feedback": raw["feedback"],
        "model_answer": chk["model_answer"], "aided": chk["hints_used"] > 0}, done=True)


def view(activity: dict) -> dict:
    p = activity["payload"]
    chk = p["check"]
    if chk:
        chk = {"item_id": chk["item_id"], "prompt": chk["prompt"], "hints": chk["hints"][:chk["hints_used"]],
               "hints_left": len(chk["hints"]) - chk["hints_used"]}
    return {"style": p["style"], "explanation": p["explanation"], "chat": p["chat"], "check": chk,
            "result": activity["result"]}

