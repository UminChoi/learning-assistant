"""⑤ 응용 문제 — 새 상황에 개념을 적용한다 (적용하기 방식). 적용·절차 항목 우선, 문제가 확인하는 항목을 함께 받는다."""
from __future__ import annotations

from ..graph.generate import render_prompt
from ..llm import LLMClient
from .. import db
from .common import (ITEM_RESULTS, STR, STR_LIST, ToolError, _obj, clean_results, concept, concept_items, context,
                     ensure_rubrics, pick_items, record, states_for, with_statements)

PROBLEM_SCHEMA = _obj({"problem": STR, "item_ids": STR_LIST, "model_answer": STR, "hints": STR_LIST})
GRADE_SCHEMA = _obj({"results": ITEM_RESULTS, "feedback": STR})


def create(llm: LLMClient, note_id: str, graph: dict, concept_id: str) -> dict:
    concept(graph, concept_id)
    targets = pick_items(graph, states_for(graph, note_id), concept_id, modes={"apply"}, limit=3)
    if not targets:
        raise ToolError("응용 문제를 만들 항목이 없습니다.")
    ids = [t["id"] for t in targets]
    system, user = render_prompt("apply_problem", context=context(graph, concept_id), item_ids=", ".join(ids))
    raw = llm.complete_json("apply_problem", system, user, PROBLEM_SCHEMA, context={"items": targets})
    valid = {it["id"] for it in concept_items(graph, concept_id)}
    checked = [i for i in dict.fromkeys(raw["item_ids"]) if i in valid] or ids[:1]
    ensure_rubrics(llm, note_id, graph, checked)
    return db.create_activity(note_id, "apply", concept_id, {
        "problem": raw["problem"], "item_ids": checked, "model_answer": raw["model_answer"],
        "hints": raw["hints"][:2], "hints_used": 0})


def hint(activity: dict) -> dict:
    p = activity["payload"]
    if activity["status"] == "done":
        raise ToolError("이미 제출한 문제입니다.")
    p["hints_used"] = min(p["hints_used"] + 1, len(p["hints"]))
    return db.update_activity(activity["id"], payload=p)


def answer(llm: LLMClient, note_id: str, graph: dict, activity: dict, text: str) -> dict:
    if activity["status"] == "done":
        raise ToolError("이미 제출한 문제입니다.")
    if not text.strip():
        raise ToolError("풀이를 써야 제출할 수 있어요.")
    p = activity["payload"]
    rubrics = ensure_rubrics(llm, note_id, graph, p["item_ids"])
    criteria = "\n".join(f"- {i}: " + " / ".join(rubrics[i]) for i in p["item_ids"])
    system, user = render_prompt("apply_grade", problem=p["problem"], model_answer=p["model_answer"],
                                 criteria=criteria, answer=text.strip())
    raw = llm.complete_json("apply_grade", system, user, GRADE_SCHEMA, context={"item_ids": p["item_ids"]})
    results = clean_results(raw["results"], p["item_ids"])
    record(note_id, activity["id"], results, mode="apply", aided=p["hints_used"] > 0)
    return db.update_activity(activity["id"], result={
        "answer": text.strip(), "results": with_statements(graph, results), "feedback": raw["feedback"],
        "model_answer": p["model_answer"], "aided": p["hints_used"] > 0}, done=True)


def view(activity: dict) -> dict:
    p = activity["payload"]
    return {"problem": p["problem"], "hints": p["hints"][:p["hints_used"]],
            "hints_left": len(p["hints"]) - p["hints_used"], "result": activity["result"]}

