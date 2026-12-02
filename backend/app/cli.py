"""명령줄 도구.

  python -m app chunks <자료>                 원문 구간 나누기만 (LLM 호출 없음)
  python -m app build <자료> [--provider mock] 자료 → 지도 생성 → data/notes/<id>/ 에 저장
  python -m app render <노트 id 또는 graph.json> 미리보기·보고서 다시 만들기
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from . import config
from .graph.generate import build_graph
from .graph.render import render_preview, render_report
from .graph.store import load_graph, new_note_id, note_dir, save_graph
from .ingest import chunk_document, load_file
from .llm import LLMError, make_client


def _write_views(graph: dict, d: Path | None = None) -> Path:
    d = d or note_dir(graph["note"]["id"])
    d.mkdir(parents=True, exist_ok=True)
    (d / "preview.html").write_text(render_preview(graph), encoding="utf-8")
    (d / "report.md").write_text(render_report(graph), encoding="utf-8")
    return d


def estimate(chunks: list, model: str) -> str:
    """호출 전 대략적인 비용 범위. 한국어는 글자 1개 ≈ 토큰 1개로 넉넉히 잡는다. 사고 토큰은 출력에 포함."""
    chars = sum(len(c.text) for c in chunks)
    n = min(30, max(5, len(chunks) // 2))
    price = config.PRICES.get(model)
    if not price:
        return f"개념 약 {n}개 예상 · 가격표에 없는 모델({model})이라 비용 추정 생략"
    lo_in = chars + 1500 + chars * 0.6 + n * 1500
    hi_in = chars + 1500 + chars * 1.2 + n * 2000
    lo_out, hi_out = 4000 + n * 1500, 12000 + n * 5000
    lo = (lo_in * price[0] + lo_out * price[1]) / 1e6
    hi = (hi_in * price[0] + hi_out * price[1]) / 1e6
    return f"LLM 호출 약 {n + 1}회 (구조 1 + 개념별 항목) · 추정 비용 ${lo:.2f} ~ ${hi:.2f} ({model})"


def cmd_chunks(args) -> int:
    doc = load_file(args.file)
    chunks = chunk_document(doc)
    for c in chunks:
        print(f"── {c.id} (p.{c.page}, {len(c.text)}자)")
        print(c.text if args.full else c.text[:160].replace("\n", " ") + ("…" if len(c.text) > 160 else ""))
    print(f"\n구간 {len(chunks)}개, 평균 {sum(len(c.text) for c in chunks) // max(1, len(chunks))}자")
    return 0


def cmd_build(args) -> int:
    doc = load_file(args.file)
    if args.title:
        doc.title = args.title
    for n in doc.notes:
        print(f"[자료] {n}")
    try:
        llm = make_client(args.provider, args.model)
    except LLMError as e:
        print(f"오류: {e}", file=sys.stderr)
        return 2
    chunks = chunk_document(doc)
    print(f"자료: {doc.title} ({doc.source_type}, {len(doc.pages)}쪽) → 구간 {len(chunks)}개")
    if llm.name != "mock":
        print(estimate(chunks, llm.model))
        if not args.yes and input("실제 API를 호출합니다. 계속할까요? [y/N] ").strip().lower() != "y":
            print("취소했습니다.")
            return 1

    note_id = new_note_id(doc.title)
    start = time.perf_counter()
    try:
        graph = build_graph(doc, llm, note_id=note_id, max_workers=args.workers, progress=print)
    except (LLMError, ValueError) as e:
        print(f"오류: {e}", file=sys.stderr)
        _print_usage(llm.usage_summary())
        return 2
    save_graph(graph)
    d = _write_views(graph)

    st = graph["checks"]["stats"]
    print(f"\n완료 ({time.perf_counter() - start:.0f}초)")
    print(f"  소주제 {st['topics']} · 개념 {st['concepts']} · 항목 {st['items']} (핵심 {st['core_items']})")
    print(f"  인용 확인 {st['verified_items']}/{st['items']} · 항목 근거가 없는 구간 {st['uncovered_chunks']}/{st['chunks']}"
          f" · 경고 {len(graph['checks']['warnings'])}")
    _print_usage(graph["usage"])
    print(f"  저장: {d}")
    print("    graph.json  — 지도 데이터\n    preview.html — 개념 그래프 미리보기\n    report.md   — 항목·검사 결과 검토용")
    return 0


def _print_usage(u: dict) -> None:
    cost = f"${u['cost_usd']:.4f}" if u.get("cost_usd") is not None else "-"
    print(f"  LLM 호출 {u['calls']}회 (실패 {u['failed']}) · 입력 {u['input_tokens']:,} / 출력 {u['output_tokens']:,} 토큰 · 비용 {cost}")


def cmd_render(args) -> int:
    graph = load_graph(args.note)
    p = Path(args.note)
    target = p.parent if p.is_file() else None   # graph.json 경로를 주면 그 옆에 쓴다
    print(f"저장: {_write_views(graph, target)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    config.load_env()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m app", description="자료 → 학습 지도")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("chunks", help="원문 구간 나누기만 해 본다")
    s.add_argument("file")
    s.add_argument("--full", action="store_true", help="구간 전문 출력")
    s.set_defaults(func=cmd_chunks)

    s = sub.add_parser("build", help="자료로 지도를 만든다")
    s.add_argument("file")
    s.add_argument("--title")
    s.add_argument("--provider", default=os.environ.get("LLM_PROVIDER"), help="anthropic | mock")
    s.add_argument("--model", help="기본 claude-opus-5-5")
    s.add_argument("--workers", type=int, default=4, help="항목 생성 동시 호출 수")
    s.add_argument("-y", "--yes", action="store_true", help="비용 확인 질문 생략")
    s.set_defaults(func=cmd_build)

    s = sub.add_parser("render", help="미리보기·보고서 다시 만들기")
    s.add_argument("note", help="노트 id 또는 graph.json 경로")
    s.set_defaults(func=cmd_render)

    args = p.parse_args(argv)
    return args.func(args)
