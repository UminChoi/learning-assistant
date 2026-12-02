"""LLM 결과를 코드로 검사·정리한다. LLM을 믿지 않고 확인할 수 있는 것은 모두 여기서 확인한다.

- 구조: id 부여, 없는 구간·개념 참조 제거, 선행 관계 순환 제거
- 항목: 원문 인용을 실제 구간에서 찾아 확인, 종류 → 확인 방식, id 부여
- 전체: 항목이 근거로 쓰지 않은 구간(빈틈), 크기 기준 경고
"""
from __future__ import annotations

import re

from .schema import KINDS, REQUIRED_MODE

_WS = re.compile(r"\s+")
_QUOTE_CHARS = "\"'“”‘’「」『』"


def normalize(text: str) -> str:
    return _WS.sub(" ", text).strip().strip(_QUOTE_CHARS).strip()


# ── 구조 ───────────────────────────────────────────────────

def normalize_structure(raw: dict, chunk_ids: list[str]) -> tuple[list[dict], list[dict], list[str]]:
    """LLM 구조 응답 → (topics, concepts, warnings). 최종 id: 소주제 t1.., 개념 n1.."""
    warnings: list[str] = []
    valid_chunks = set(chunk_ids)

    topics: list[dict] = []
    topic_id_by_key: dict[str, str] = {}
    for t in raw.get("topics", []):
        if t["key"] in topic_id_by_key:
            continue
        tid = f"t{len(topics) + 1}"
        topic_id_by_key[t["key"]] = tid
        topics.append({"id": tid, "title": t["title"].strip(), "order": len(topics)})

    concepts: list[dict] = []
    concept_id_by_key: dict[str, str] = {}
    for c in raw.get("concepts", []):
        if c["key"] in concept_id_by_key:
            warnings.append(f"개념 key 중복 무시: {c['key']} ({c['title']})")
            continue
        cid = f"n{len(concepts) + 1}"
        concept_id_by_key[c["key"]] = cid
        topic_id = topic_id_by_key.get(c["topic_key"])
        if topic_id is None:  # 없는 소주제를 가리키면 '기타' 소주제로
            if "_etc" not in topic_id_by_key:
                topic_id_by_key["_etc"] = f"t{len(topics) + 1}"
                topics.append({"id": topic_id_by_key["_etc"], "title": "기타", "order": len(topics)})
            topic_id = topic_id_by_key["_etc"]
            warnings.append(f"{cid} {c['title']}: 없는 소주제 '{c['topic_key']}' → 기타")
        bad = [x for x in c["chunk_ids"] if x not in valid_chunks]
        if bad:
            warnings.append(f"{cid} {c['title']}: 없는 구간 제거 {bad}")
        cids = list(dict.fromkeys(x for x in c["chunk_ids"] if x in valid_chunks))
        if not cids:
            warnings.append(f"{cid} {c['title']}: 근거 구간 없음")
        concepts.append({"id": cid, "topic_id": topic_id, "title": c["title"].strip(), "order": len(concepts),
                         "summary": c["summary"].strip(), "prerequisites": list(c["prerequisites"]),
                         "chunk_ids": cids})

    # 선행 관계: key → id, 없는 개념·자기 자신 제거
    for c in concepts:
        resolved = []
        for key in c["prerequisites"]:
            pid = concept_id_by_key.get(key)
            if pid is None or pid == c["id"]:
                warnings.append(f"{c['id']} {c['title']}: 잘못된 선행 '{key}' 제거")
            elif pid not in resolved:
                resolved.append(pid)
        c["prerequisites"] = resolved
    warnings += remove_cycles(concepts)

    # 개념이 하나도 없는 소주제는 뺀다
    used = {c["topic_id"] for c in concepts}
    topics = [t for t in topics if t["id"] in used]
    return topics, concepts, warnings


def remove_cycles(concepts: list[dict]) -> list[str]:
    """개념 순서대로 선행 간선을 하나씩 받아들이고, 순환을 만드는 간선은 버린다."""
    accepted: dict[str, list[str]] = {c["id"]: [] for c in concepts}

    def reaches(start: str, target: str) -> bool:
        stack, seen = [start], set()
        while stack:
            node = stack.pop()
            if node == target:
                return True
            if node in seen:
                continue
            seen.add(node)
            stack.extend(accepted.get(node, []))
        return False

    warnings = []
    for c in concepts:
        kept = []
        for p in c["prerequisites"]:
            if reaches(p, c["id"]):           # p 가 이미 (간접적으로) c 를 선행으로 둔다 → 순환
                warnings.append(f"{c['id']} {c['title']}: 순환 선행 {p} 제거")
            else:
                kept.append(p)
                accepted[c["id"]].append(p)
        c["prerequisites"] = kept
    return warnings


# ── 항목 ───────────────────────────────────────────────────

def locate_quote(quote: str, preferred: str, candidates: list[str], chunk_text: dict[str, str]) -> str | None:
    """인용문이 실제로 있는 구간 id. 지정 구간 → 개념의 구간 → 전체 구간 순으로 찾는다."""
    q = normalize(quote)
    if len(q) < 5:
        return None
    order = [preferred] + [c for c in candidates if c != preferred] + [c for c in chunk_text if c not in candidates and c != preferred]
    for cid in order:
        if cid in chunk_text and q in normalize(chunk_text[cid]):
            return cid
    return None


def check_items(concept: dict, raw_items: list[dict], chunk_text: dict[str, str]) -> tuple[list[dict], list[str]]:
    """개념 하나의 LLM 항목 → 확정 항목 목록. id: {개념id}.{번호}"""
    items, warnings = [], []
    seen: set[str] = set()
    for raw in raw_items:
        statement = raw["statement"].strip()
        if not statement or normalize(statement) in seen:
            continue
        seen.add(normalize(statement))
        kind = raw["kind"] if raw["kind"] in KINDS else "definition"
        found = locate_quote(raw["quote"], raw["chunk_id"], concept["chunk_ids"], chunk_text)
        item_id = f"{concept['id']}.{len(items) + 1}"
        if found is None:
            warnings.append(f"{item_id}: 원문에서 인용을 찾지 못함 — \"{raw['quote'][:40]}\"")
        elif found != raw["chunk_id"]:
            warnings.append(f"{item_id}: 인용 구간 정정 {raw['chunk_id']} → {found}")
        items.append({
            "id": item_id, "concept_id": concept["id"], "statement": statement, "kind": kind,
            "required_mode": REQUIRED_MODE[kind], "core": bool(raw["core"]),
            "source": {"chunk_id": found or raw["chunk_id"], "quote": raw["quote"].strip(), "verified": found is not None},
            "retired": False,
        })
    core = sum(1 for i in items if i["core"])
    if not 2 <= core <= 5:
        warnings.append(f"{concept['id']} {concept['title']}: 핵심 항목 {core}개 (기준 2~5)")
    return items, warnings


# ── 전체 ───────────────────────────────────────────────────

def coverage(chunks: list[dict], items: list[dict]) -> dict[str, list[str]]:
    """구간 id → 그 구간을 근거로 쓰는 (확인된) 항목 id."""
    covered: dict[str, list[str]] = {c["id"]: [] for c in chunks}
    for it in items:
        if it["source"]["verified"] and it["source"]["chunk_id"] in covered:
            covered[it["source"]["chunk_id"]].append(it["id"])
    return covered


def size_warnings(concepts: list[dict]) -> list[str]:
    n = len(concepts)
    if n < 5:
        return [f"개념 {n}개 — 기준(5~30)보다 적음. 자료가 짧으면 정상"]
    if n > 30:
        return [f"개념 {n}개 — 기준(5~30)보다 많음"]
    return []
