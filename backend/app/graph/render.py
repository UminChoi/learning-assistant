"""그래프 미리보기(HTML)와 검토 보고서(Markdown).

- preview.html: 사용자 그래프 뷰의 원형 (graph_view.html). **개념까지만** 보여 준다 (지도설계 §8-4).
  옵시디언식 힘 기반 그래프: 원 노드, 호버 시 제목, 끌기·확대/축소, 클릭 시 이웃 강조.
- report.md: 개발자 검토용. 항목·인용 확인 결과·경고·비용까지 모두.
"""
from __future__ import annotations

import json
from pathlib import Path

from .schema import KIND_LABEL

_VIEW_TEMPLATE = Path(__file__).with_name("graph_view.html")


def render_preview(graph: dict) -> str:
    chunk_page = {c["id"]: c["page"] for c in graph["chunks"]}
    topic_title = {t["id"]: t["title"] for t in graph["topics"]}
    core_count: dict[str, int] = {}
    for it in graph["items"]:
        if it["core"] and not it["retired"]:
            core_count[it["concept_id"]] = core_count.get(it["concept_id"], 0) + 1
    multi_page = graph["note"]["pages"] > 1
    concepts = []
    for c in graph["concepts"]:
        pages = sorted({chunk_page[x] for x in c["chunk_ids"] if x in chunk_page})
        concepts.append({
            "id": c["id"], "title": c["title"], "summary": c["summary"], "topic_id": c["topic_id"],
            "topic": topic_title.get(c["topic_id"], ""), "prerequisites": c["prerequisites"],
            "core_items": core_count.get(c["id"], 0),
            "pages": (", ".join(f"p.{p}" for p in pages) if multi_page else
                      f"구간 {', '.join(c['chunk_ids'])}") or "-",
        })
    data = {"topics": graph["topics"], "concepts": concepts,
            "source": f"{graph['note']['source_type']} · {graph['note']['model']}"}
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    title = (graph["note"]["title"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    return _VIEW_TEMPLATE.read_text(encoding="utf-8").replace("__TITLE__", title).replace("__DATA__", payload)


def render_report(graph: dict) -> str:
    st = graph["checks"]["stats"]
    usage = graph.get("usage", {})
    concept_title = {c["id"]: c["title"] for c in graph["concepts"]}
    chunk_page = {c["id"]: c["page"] for c in graph["chunks"]}
    lines = [
        f"# 지도 검토 — {graph['note']['title']}", "",
        f"- 노트 id: `{graph['note']['id']}` · 모델: {graph['note']['model']} · 생성: {graph['note']['created_at']}",
        f"- 구간 {st['chunks']} · 소주제 {st['topics']} · 개념 {st['concepts']} · 항목 {st['items']} (핵심 {st['core_items']})",
        f"- 인용 확인 {st['verified_items']}/{st['items']} · 항목 근거가 없는 구간 {st['uncovered_chunks']}/{st['chunks']}"
        f" · 실패한 개념 {st['failed_concepts']}",
    ]
    if usage:
        cost = f"${usage['cost_usd']:.4f}" if usage.get("cost_usd") is not None else "-"
        lines.append(f"- LLM 호출 {usage['calls']}회 · 입력 {usage['input_tokens']:,} / 출력 {usage['output_tokens']:,} 토큰"
                     f" · 추정 비용 {cost} · 호출 시간 합계 {usage['seconds_total']}초")
    lines += ["", "## 개념과 검증 항목", ""]
    for t in graph["topics"]:
        lines.append(f"### {t['id']} {t['title']}")
        for c in [c for c in graph["concepts"] if c["topic_id"] == t["id"]]:
            pre = ", ".join(f"{p} {concept_title.get(p, '')}" for p in c["prerequisites"]) or "없음"
            lines += ["", f"**{c['id']} {c['title']}** — 선행: {pre} · 구간: {', '.join(c['chunk_ids']) or '없음'}",
                      f"> {c['summary']}", ""]
            items = [i for i in graph["items"] if i["concept_id"] == c["id"]]
            if not items:
                lines.append("- (항목 없음)")
            for i in items:
                mark = "✓" if i["source"]["verified"] else "✗ 인용 못 찾음"
                core = "핵심" if i["core"] else "부가"
                page = chunk_page.get(i["source"]["chunk_id"], "?")
                lines.append(f"- `{i['id']}` [{core}·{KIND_LABEL[i['kind']]}→{i['required_mode']}] {i['statement']}")
                lines.append(f"  - 근거 {i['source']['chunk_id']} (p.{page}) {mark}: \"{i['source']['quote']}\"")
        lines.append("")
    if graph["checks"]["uncovered_chunks"]:
        lines += ["## 항목 근거가 없는 구간", "",
                  "지도가 빠뜨렸거나, 원래 확인할 내용이 없는 구간(목차·예시 등)이다.", ""]
        text = {c["id"]: c["text"] for c in graph["chunks"]}
        for cid in graph["checks"]["uncovered_chunks"]:
            snippet = " ".join(text[cid].split())[:90]
            lines.append(f"- {cid} (p.{chunk_page[cid]}): {snippet}…")
        lines.append("")
    if graph["checks"]["warnings"]:
        lines += ["## 검사 경고", ""] + [f"- {w}" for w in graph["checks"]["warnings"]] + [""]
    return "\n".join(lines)
