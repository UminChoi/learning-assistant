"""③ 학습 상태 — 학습 기록(attempts)에서 계산한다. 저장하지 않는다.

항목 상태 (코어설계_검증항목.md §4)
- unconfirmed  아직 묻지 않음
- weak         최근 연속 실패(빠뜨림·틀림)가 weak_streak 번 이상
- mastered     필요한 확인 방식 이상으로 도움 없이 mastery_successes 번 성공,
               첫 성공과 마지막 성공 사이가 mastery_gap_minutes 이상, 마지막 시도도 성공
- confirming   그 밖 (시도는 있으나 숙달 조건 미달)

개념 상태: 핵심 항목이 모두 숙달 → mastered, 핵심 항목 하나라도 약점 → weak,
           시도가 하나도 없음 → unconfirmed, 그 밖 → confirming
"""
from __future__ import annotations

from datetime import datetime

from . import config

MODE_RANK = {"recognize": 0, "recall": 1, "explain": 2, "apply": 3}
FAIL = {"missing", "wrong"}

# 활동 종류 (피드·추천에서 쓰는 이름)
TOOLS = {
    "lesson": {"label": "설명 듣고 확인하기", "minutes": 5},
    "recall": {"label": "백지에 떠올리기", "minutes": 3},
    "teach": {"label": "AI 학생에게 설명하기", "minutes": 5},
    "apply": {"label": "응용 문제 풀기", "minutes": 5},
}
TOOL_FOR_MODE = {"recall": "recall", "explain": "teach", "apply": "apply"}


def _t(s: str) -> datetime:
    return datetime.fromisoformat(s)


def item_state(item: dict, attempts: list[dict], rules: dict | None = None) -> str:
    """attempts: 이 항목의 기록, 시간 순."""
    r = rules or config.RULES
    if not attempts:
        return "unconfirmed"
    tail = attempts[-r["weak_streak"]:]
    if len(tail) >= r["weak_streak"] and all(a["outcome"] in FAIL for a in tail):
        return "weak"
    need = MODE_RANK[item["required_mode"]]
    ok = [a for a in attempts if a["outcome"] == "correct" and not a["aided"] and MODE_RANK[a["mode"]] >= need]
    if (len(ok) >= r["mastery_successes"] and attempts[-1]["outcome"] == "correct"
            and (_t(ok[-1]["created_at"]) - _t(ok[0]["created_at"])).total_seconds() >= r["mastery_gap_minutes"] * 60):
        return "mastered"
    return "confirming"


def compute_states(graph: dict, attempts: list[dict]) -> dict:
    by_item: dict[str, list[dict]] = {}
    for a in attempts:
        by_item.setdefault(a["item_id"], []).append(a)
    items = {}
    for it in graph["items"]:
        if it.get("retired"):
            continue
        hist = by_item.get(it["id"], [])
        items[it["id"]] = {
            "state": item_state(it, hist),
            "attempts": len(hist),
            "best_mode": max((a["mode"] for a in hist if a["outcome"] == "correct"), key=MODE_RANK.get, default=None),
        }
    concepts = {}
    for c in graph["concepts"]:
        core = [it for it in graph["items"] if it["concept_id"] == c["id"] and it["core"] and not it.get("retired")]
        states = [items[it["id"]]["state"] for it in core]
        tried = any(items[it["id"]]["attempts"] for it in graph["items"] if it["concept_id"] == c["id"] and it["id"] in items)
        if states and all(s == "mastered" for s in states):
            state = "mastered"
        elif "weak" in states:
            state = "weak"
        elif not tried:
            state = "unconfirmed"
        else:
            state = "confirming"
        concepts[c["id"]] = {"state": state, "core_total": len(core),
                             "core_mastered": states.count("mastered"), "core_weak": states.count("weak")}
    total = sum(c["core_total"] for c in concepts.values())
    mastered = sum(c["core_mastered"] for c in concepts.values())
    return {
        "items": items,
        "concepts": concepts,
        "progress": {"core_items": total, "core_mastered": mastered,
                     "concepts": len(concepts), "concepts_mastered": sum(c["state"] == "mastered" for c in concepts.values())},
    }


def recommend(graph: dict, states: dict, limit: int = 3) -> list[dict]:
    """다음에 할 일 후보. 강제가 아니라 제안이다 (철학 2). 우선순위: 약점 → 확인 중 → 미확인(선행 순서)."""
    concepts = sorted(graph["concepts"], key=lambda c: c["order"])
    cstate = states["concepts"]
    items_of = {c["id"]: [it for it in graph["items"] if it["concept_id"] == c["id"] and it["core"] and not it.get("retired")]
                for c in concepts}
    out: list[dict] = []
    used: set[str] = set()

    def add(concept: dict, tool: str, reason: str) -> None:
        if concept["id"] in used or len(out) >= limit:
            return
        used.add(concept["id"])
        out.append({"concept_id": concept["id"], "concept_title": concept["title"], "tool": tool,
                    "label": TOOLS[tool]["label"], "minutes": TOOLS[tool]["minutes"], "reason": reason})

    # 1. 약점 — 같은 방식 반복 대신 설명부터 다시
    for c in concepts:
        if cstate[c["id"]]["state"] == "weak":
            add(c, "lesson", f"'{c['title']}'에서 연속으로 놓친 내용이 있어요. 설명부터 다시 봐요.")
    # 2. 확인 중 — 숙달에 필요한 방식으로 확인
    for c in concepts:
        if cstate[c["id"]]["state"] != "confirming":
            continue
        pending = [it for it in items_of[c["id"]] if states["items"][it["id"]]["state"] != "mastered"]
        if pending:
            mode = max((it["required_mode"] for it in pending), key=MODE_RANK.get)
            tool = TOOL_FOR_MODE[mode]
            add(c, tool, f"'{c['title']}'의 핵심 {len(pending)}개가 아직 숙달 전이에요.")
    # 3. 미확인 — 선행 개념이 약점이 아닌 것부터, 자료 순서대로
    for c in concepts:
        if cstate[c["id"]]["state"] != "unconfirmed":
            continue
        if any(cstate.get(p, {}).get("state") == "weak" for p in c["prerequisites"]):
            continue
        add(c, "lesson", f"아직 확인하지 않은 개념이에요." + (
            f" 먼저 알아야 할 '{_title(graph, c['prerequisites'][0])}' 다음 순서예요." if c["prerequisites"] else ""))
    return out


def _title(graph: dict, concept_id: str) -> str:
    return next((c["title"] for c in graph["concepts"] if c["id"] == concept_id), concept_id)
