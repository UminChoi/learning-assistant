"""자료 → 학습 지도.

  ① 원문 구간 나누기 (코드)
  ② 구조: 소주제·개념·선행 관계·근거 구간 (LLM 1회, 자료 전체)
  ③ 항목: 개념마다 검증 항목 (LLM 개념 수만큼, 동시에)
  ④ 검사: 인용 확인·순환 제거·빈틈·크기 기준 (코드)

rubric 은 여기서 만들지 않는다 — 항목을 처음 출제할 때 만든다 (지도설계 §8-2).
"""
from __future__ import annotations

import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

from .. import config
from ..ingest import Document, chunk_document
from ..llm import LLMClient
from . import check
from .schema import ITEMS_SCHEMA, SCHEMA_VERSION, STRUCTURE_SCHEMA

Progress = Callable[[str], None]


def render_prompt(name: str, **values: str) -> tuple[str, str]:
    """prompts/{name}.md → (system, user). {key} 자리표시자를 한 번에 바꾼다 (원문 속 중괄호는 건드리지 않음)."""
    text = (config.PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")
    system, user = text.split("===USER===", 1)
    fill = lambda part: re.sub(r"\{(\w+)\}", lambda m: str(values.get(m.group(1), m.group(0))), part)
    return fill(system).strip(), fill(user).strip()


def format_chunks(chunks: list[dict]) -> str:
    return "\n\n".join(f'<chunk id="{c["id"]}" page="{c["page"]}">\n{c["text"]}\n</chunk>' for c in chunks)


def build_graph(doc: Document, llm: LLMClient, *, note_id: str, max_workers: int = 4,
                progress: Progress = lambda _msg: None) -> dict:
    # ① 구간
    chunks = [c.to_dict() for c in chunk_document(doc)]
    if not chunks:
        raise ValueError("자료에 글자가 없습니다.")
    chunk_text = {c["id"]: c["text"] for c in chunks}
    progress(f"원문 구간 {len(chunks)}개 ({sum(len(c['text']) for c in chunks):,}자)")

    # ② 구조
    progress("구조 만드는 중 (소주제·개념·선행 관계)…")
    system, user = render_prompt("structure", title=doc.title, chunks=format_chunks(chunks))
    raw = llm.complete_json("structure", system, user, STRUCTURE_SCHEMA, context={"chunks": chunks})
    topics, concepts, warnings = check.normalize_structure(raw, [c["id"] for c in chunks])
    if not concepts:
        raise ValueError("구조 생성 결과에 개념이 없습니다.")
    progress(f"소주제 {len(topics)}개, 개념 {len(concepts)}개")

    # ③ 항목 (개념마다 동시에)
    topic_title = {t["id"]: t["title"] for t in topics}
    items_by_concept: dict[str, list[dict]] = {}
    failed: list[str] = []

    def make_items(concept: dict) -> tuple[list[dict], list[str]]:
        if not concept["chunk_ids"]:
            return [], [f"{concept['id']} {concept['title']}: 근거 구간이 없어 항목을 만들지 않음"]
        cs = [c for c in chunks if c["id"] in concept["chunk_ids"]]
        others = ", ".join(c["title"] for c in concepts if c["id"] != concept["id"]) or "없음"
        system, user = render_prompt(
            "items", title=doc.title, topic=topic_title.get(concept["topic_id"], ""),
            concept_title=concept["title"], concept_summary=concept["summary"],
            other_concepts=others, chunks=format_chunks(cs))
        raw = llm.complete_json("items", system, user, ITEMS_SCHEMA, context={"chunks": cs, "concept": concept})
        return check.check_items(concept, raw.get("items", []), chunk_text)

    progress(f"검증 항목 만드는 중 (개념 {len(concepts)}개, 동시 {max_workers})…")
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(make_items, c): c for c in concepts}
        for done, fut in enumerate(as_completed(futures), start=1):
            concept = futures[fut]
            try:
                items, w = fut.result()
                items_by_concept[concept["id"]] = items
                warnings += w
                progress(f"  [{done}/{len(concepts)}] {concept['id']} {concept['title']}: 항목 {len(items)}개")
            except Exception as e:  # noqa: BLE001 - 개념 하나 실패해도 나머지는 살린다
                failed.append(concept["id"])
                items_by_concept[concept["id"]] = []
                warnings.append(f"{concept['id']} {concept['title']}: 항목 생성 실패 — {e}")
                progress(f"  [{done}/{len(concepts)}] {concept['id']} 실패: {e}")
    items = [it for c in concepts for it in items_by_concept.get(c["id"], [])]

    # ④ 검사
    covered = check.coverage(chunks, items)
    uncovered = [cid for cid, its in covered.items() if not its]
    warnings += check.size_warnings(concepts)
    verified = sum(1 for i in items if i["source"]["verified"])

    return {
        "schema_version": SCHEMA_VERSION,
        "note": {
            "id": note_id, "title": doc.title, "source_type": doc.source_type, "pages": len(doc.pages),
            "structure_version": 1, "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "provider": llm.name, "model": llm.model, "source_notes": doc.notes,
        },
        "chunks": chunks,
        "topics": topics,
        "concepts": concepts,
        "items": items,
        "checks": {
            "stats": {
                "chunks": len(chunks), "topics": len(topics), "concepts": len(concepts),
                "items": len(items), "core_items": sum(1 for i in items if i["core"]),
                "verified_items": verified, "uncovered_chunks": len(uncovered),
                "failed_concepts": len(failed),
            },
            "uncovered_chunks": uncovered,
            "failed_concepts": failed,
            "warnings": warnings,
        },
        "usage": llm.usage_summary(),
    }
