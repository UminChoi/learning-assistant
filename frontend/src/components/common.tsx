"use client";

import { ReactNode, useState } from "react";
import { ItemResult, OUTCOME_LABEL } from "@/lib/api";

/** 항목별 결과 — "떠올린 항목 1 / 3" 처럼 항목 단위로 보여 준다. */
export function ItemResults({ results, title }: { results: ItemResult[]; title?: string }) {
  const ok = results.filter((r) => r.outcome === "correct").length;
  return (
    <div className="stack" style={{ gap: 4 }}>
      <p className="small" style={{ fontWeight: 600 }}>{title ?? "확인한 항목"} {ok} / {results.length}</p>
      <div>
        {results.map((r) => (
          <div key={r.item_id} className="result">
            <span className={`badge b-${r.outcome}`}>{OUTCOME_LABEL[r.outcome]}</span>
            <div className="stack" style={{ gap: 2 }}>
              <span className="small">{r.statement}</span>
              {r.note && <span className="faint tiny">{r.note}</span>}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function Card({ tag, title, children, done, tint }: { tag: string; title: ReactNode; children: ReactNode; done?: boolean; tint?: boolean }) {
  return (
    <section className={`card stack${tint ? " tint" : ""}`} aria-label={tag} style={{ gap: 14, opacity: done ? 0.97 : 1 }}>
      <div className="row" style={{ gap: 10 }}>
        <span className="tag">{tag}</span>
        <h2 style={{ fontSize: 16 }}>{title}</h2>
      </div>
      {children}
    </section>
  );
}

/** 버튼을 누르면 비동기 작업을 돌리고, 도는 동안 막고, 오류를 보여 준다. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function run<T>(fn: () => Promise<T>): Promise<T | undefined> {
    setBusy(true); setError("");
    try { return await fn(); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  return { busy, error, run, setError };
}

export function Hints({ hints, left, onHint, busy }: { hints: string[]; left: number; onHint: () => void; busy: boolean }) {
  return (
    <div className="stack" style={{ gap: 6 }}>
      {hints.map((h, i) => <p key={i} className="small" style={{ color: "var(--warn)" }}>힌트 {i + 1}. {h}</p>)}
      {left > 0 && (
        <div><button className="btn ghost sm" onClick={onHint} disabled={busy}>
          모르겠어요 · 힌트 보기 ({left})</button>
          <span className="faint tiny">힌트를 보고 맞히면 ‘도움받은 성공’으로 기록돼요</span></div>
      )}
    </div>
  );
}
