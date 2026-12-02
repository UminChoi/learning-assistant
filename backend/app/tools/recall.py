"""③ 백지복습 — 자료를 보지 않고 개념에 대해 기억나는 것을 모두 쓴다. 핵심 항목마다 떠올렸는지 판정 (떠올리기 방식)."""
from __future__ import annotations

from ..graph.generate import render_prompt
from ..llm import LLMClient
from .. import db
from .common import (ITEM_RESULTS, STR, ToolError, _obj, clean_results, concept, concept_items, context, record,
                     with_statements)

SCHEMA = _obj({"results": ITEM_RESULTS,
               "wrong_quotes": {"type": "array", "items": _obj({"quote": STR, "correction": STR})},
               "comment": STR})
MIN_CHARS = 10


def create(note_id: str, graph: dict, concept_id: str) -> dict:
    c = concept(graph, concept_id)
    ids = [it["id"] for it in concept_items(graph, concept_id, core_only=True)]
    if not ids:
        raise ToolError(f"'{c['title']}'에 핵심 항목이 없습니다.")
    return db.create_activity(note_id, "recall", concept_id, {"item_ids": ids})


def submit(llm: LLMClient, note_id: str, graph: dict, activity: dict, text: str) -> dict:
    if activity["status"] == "done":
        raise ToolError("이미 제출했습니다.")
    if len(text.strip()) < MIN_CHARS:
        raise ToolError("기억나는 것을 조금이라도 써야 제출할 수 있어요.")
    ids = activity["payload"]["item_ids"]
    system, user = render_prompt("recall_grade", context=context(graph, activity["concept_id"], ids),
                                 item_ids=", ".join(ids), answer=text.strip())
    raw = llm.complete_json("recall_grade", system, user, SCHEMA, context={"item_ids": ids, "answer": text})
    results = clean_results(raw["results"], ids)
    record(note_id, activity["id"], results, mode="recall")
    return db.update_activity(activity["id"], result={
        "answer": text.strip(), "results": with_statements(graph, results),
        "wrong_quotes": raw["wrong_quotes"], "comment": raw["comment"],
        "recalled": sum(r["outcome"] == "correct" for r in results), "total": len(results)}, done=True)


def view(activity: dict) -> dict:
    # 제출 전에는 항목 문장을 보내지 않는다 (답을 보여 주는 셈이므로)
    return {"item_count": len(activity["payload"]["item_ids"]), "result": activity["result"]}
