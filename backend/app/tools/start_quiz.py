"""① 시작 문제 — 노트를 처음 열면 푸는 짧은 객관식. 개념마다 핵심 항목 하나씩 (알아보기 방식).

알아보기(객관식)로 맞힌 항목은 '확인 중'까지만 오른다 — 숙달 판정에는 쓰지 않는다.
"모르겠어요"(-1)는 빠뜨림으로 기록한다.
"""
from __future__ import annotations

from ..graph.generate import render_prompt
from ..llm import LLMClient
from .. import db
from .common import STR, STR_LIST, ToolError, _obj, concept_items, context, record

MAX_QUESTIONS = 5
SCHEMA = _obj({"questions": {"type": "array", "items": _obj({
    "item_id": STR, "prompt": STR, "choices": STR_LIST, "answer_index": {"type": "integer"}, "explanation": STR})}})


def select_items(graph: dict, limit: int = MAX_QUESTIONS) -> list[dict]:
    """개념을 자료 순서로 고르게 뽑고, 개념마다 핵심 항목 하나 (정의·사실 우선)."""
    concepts = sorted(graph["concepts"], key=lambda c: c["order"])
    if len(concepts) > limit:
        step = len(concepts) / limit
        concepts = [concepts[int(i * step)] for i in range(limit)]
    picked = []
    for c in concepts:
        core = concept_items(graph, c["id"], core_only=True)
        if core:
            picked.append(sorted(core, key=lambda it: it["kind"] != "definition")[0])
    return picked


def create(llm: LLMClient, note_id: str, graph: dict) -> dict:
    items = select_items(graph)
    if not items:
        raise ToolError("시작 문제를 만들 항목이 없습니다.")
    ids = [it["id"] for it in items]
    ctx = "\n\n".join(context(graph, cid, ids) for cid in dict.fromkeys(it["concept_id"] for it in items))
    system, user = render_prompt("start_quiz", context=ctx, item_ids=", ".join(ids))
    raw = llm.complete_json("start_quiz", system, user, SCHEMA, context={"items": items})
    questions, seen = [], set()
    for q in raw["questions"]:
        if q["item_id"] not in ids or q["item_id"] in seen:
            continue
        if len(q["choices"]) < 2 or not 0 <= q["answer_index"] < len(q["choices"]):
            continue
        seen.add(q["item_id"])
        concept_id = q["item_id"].split(".")[0]
        questions.append({"qid": f"q{len(questions) + 1}", "item_id": q["item_id"], "concept_id": concept_id,
                          "prompt": q["prompt"], "choices": q["choices"], "answer_index": q["answer_index"],
                          "explanation": q["explanation"]})
    if not questions:
        raise ToolError("시작 문제 생성에 실패했습니다.")
    questions.sort(key=lambda q: ids.index(q["item_id"]))
    return db.create_activity(note_id, "start_quiz", None, {"questions": questions})


def answer(note_id: str, activity: dict, answers: dict[str, int]) -> dict:
    if activity["status"] == "done":
        raise ToolError("이미 제출한 시작 문제입니다.")
    results = []
    for q in activity["payload"]["questions"]:
        chosen = answers.get(q["qid"])
        if chosen is None:
            raise ToolError("모든 문제에 답해 주세요 (모르면 '모르겠어요').")
        outcome = "missing" if chosen < 0 else ("correct" if chosen == q["answer_index"] else "wrong")
        results.append({"qid": q["qid"], "item_id": q["item_id"], "chosen": chosen, "outcome": outcome})
    record(note_id, activity["id"], results, mode="recognize")
    correct = sum(r["outcome"] == "correct" for r in results)
    return db.update_activity(activity["id"], result={"answers": results, "correct": correct, "total": len(results)},
                              done=True)


def view(activity: dict) -> dict:
    """화면에 보낼 것. 제출 전에는 정답·해설을 빼고 보낸다."""
    done = activity["status"] == "done"
    qs = [{k: v for k, v in q.items() if done or k not in ("answer_index", "explanation")}
          for q in activity["payload"]["questions"]]
    return {"questions": qs, "result": activity["result"]}
