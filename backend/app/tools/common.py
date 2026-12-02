"""검증 도구들이 함께 쓰는 것: 개념 컨텍스트(R3), 채점 기준 준비, 대상 항목 고르기, 결과 기록.

모든 도구는 같은 규칙을 따른다.
- 문제·과제는 **어느 항목을 확인하는지**와 함께 만든다. 코드가 그 항목이 실제로 있는지 검사한다
- 채점은 **항목 단위**로 판정하고 attempts 에 남긴다 (correct | partial | missing | wrong)
- 정답·채점 기준은 activity.payload 에 서버가 보관하고, 화면에는 답을 낸 뒤에만 보낸다
"""
from __future__ import annotations

from ..graph.generate import format_chunks, render_prompt
from ..graph.schema import KIND_LABEL
from ..llm import LLMClient
from .. import db, learner

OUTCOMES = ["correct", "partial", "missing", "wrong"]


def _obj(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


STR = {"type": "string"}
STR_LIST = {"type": "array", "items": STR}
OUTCOME = {"type": "string", "enum": OUTCOMES}
ITEM_RESULTS = {"type": "array", "items": _obj({"item_id": STR, "outcome": OUTCOME, "note": STR})}


class ToolError(ValueError):
    """사용자 요청이 잘못됐을 때 (없는 개념, 이미 끝난 활동 등)."""


def concept(graph: dict, concept_id: str) -> dict:
    c = next((c for c in graph["concepts"] if c["id"] == concept_id), None)
    if c is None:
        raise ToolError(f"지도에 없는 개념: {concept_id}")
    return c


def concept_items(graph: dict, concept_id: str, core_only: bool = False) -> list[dict]:
    return [it for it in graph["items"] if it["concept_id"] == concept_id and not it.get("retired")
            and (it["core"] or not core_only)]


def context(graph: dict, concept_id: str, item_ids: list[str] | None = None) -> str:
    """LLM 에 보내는 개념 자료: 요약 + 검증 항목 + 근거 원문 구간만 (지도설계 R3)."""
    c = concept(graph, concept_id)
    items = [it for it in concept_items(graph, concept_id) if item_ids is None or it["id"] in item_ids]
    chunk_ids = set(c["chunk_ids"]) | {it["source"]["chunk_id"] for it in items}
    chunks = [ch for ch in graph["chunks"] if ch["id"] in chunk_ids]
    lines = [f'<개념 id="{c["id"]}" 제목="{c["title"]}">', c["summary"], "", "<검증 항목>"]
    lines += [f'- {it["id"]} [{KIND_LABEL[it["kind"]]}{"" if it["core"] else ", 부가"}] {it["statement"]}' for it in items]
    lines += ["</검증 항목>", "", "<원문>", format_chunks(chunks), "</원문>", "</개념>"]
    return "\n".join(lines)


def ensure_rubrics(llm: LLMClient, note_id: str, graph: dict, item_ids: list[str]) -> dict[str, list[str]]:
    """채점 기준이 없는 항목만 한 번에 만든다 (지도설계 §8-2: 처음 출제할 때)."""
    have = db.get_rubrics(note_id, item_ids)
    missing = [i for i in item_ids if i not in have]
    if missing:
        by_concept: dict[str, list[str]] = {}
        for iid in missing:
            by_concept.setdefault(iid.split(".")[0], []).append(iid)
        made: dict[str, list[str]] = {}
        for cid, ids in by_concept.items():
            system, user = render_prompt("rubrics", context=context(graph, cid, ids), item_ids=", ".join(ids))
            raw = llm.complete_json("rubrics", system, user, _obj({"rubrics": {"type": "array", "items": _obj(
                {"item_id": STR, "criteria": STR_LIST})}}), context={"item_ids": ids, "graph": graph})
            for r in raw["rubrics"]:
                if r["item_id"] in ids and r["criteria"]:
                    made[r["item_id"]] = [x.strip() for x in r["criteria"] if x.strip()][:3]
        # 기준을 못 받은 항목은 항목 문장을 기준으로 쓴다
        for iid in missing:
            made.setdefault(iid, [item(graph, iid)["statement"]])
        db.save_rubrics(note_id, made)
        have.update(made)
    return have


def item(graph: dict, item_id: str) -> dict:
    it = next((i for i in graph["items"] if i["id"] == item_id), None)
    if it is None:
        raise ToolError(f"지도에 없는 항목: {item_id}")
    return it


def pick_items(graph: dict, states: dict, concept_id: str, *, modes: set[str] | None = None, limit: int = 1) -> list[dict]:
    """확인할 항목: 약점 → 확인 중 → 미확인 순 (앞에서부터 고르지 않는다). 숙달 항목은 마지막."""
    order = {"weak": 0, "confirming": 1, "unconfirmed": 2, "mastered": 3}
    cands = [it for it in concept_items(graph, concept_id, core_only=True) if modes is None or it["required_mode"] in modes]
    if not cands:
        cands = concept_items(graph, concept_id, core_only=True)
    cands.sort(key=lambda it: (order[states["items"][it["id"]]["state"]], states["items"][it["id"]]["attempts"]))
    return cands[:limit]


def clean_results(raw: list[dict], allowed: list[str]) -> list[dict]:
    """LLM 항목 판정 → 허용된 항목만, 빠진 항목은 missing 으로 채운다."""
    got = {r["item_id"]: r for r in raw if r["item_id"] in allowed}
    return [got.get(i, {"item_id": i, "outcome": "missing", "note": ""}) for i in allowed]


def record(note_id: str, activity_id: str, results: list[dict], mode: str, aided: bool = False) -> None:
    db.add_attempts(note_id, activity_id, [{"item_id": r["item_id"], "mode": mode, "outcome": r["outcome"],
                                            "aided": aided} for r in results])


def states_for(graph: dict, note_id: str) -> dict:
    return learner.compute_states(graph, db.list_attempts(note_id))


def with_statements(graph: dict, results: list[dict]) -> list[dict]:
    return [{**r, "statement": item(graph, r["item_id"])["statement"]} for r in results]
