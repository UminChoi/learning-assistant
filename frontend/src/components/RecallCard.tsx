"use client";

// ③ 백지복습 — 자료를 보지 않고 기억나는 것을 모두 쓴다. 핵심 항목마다 떠올렸는지 판정.
import { useState } from "react";
import { api, Recall } from "@/lib/api";
import { Card, ItemResults, useAction } from "./common";

export function RecallCard({ a, onChange }: { a: Recall; onChange: (a: Recall, finished?: boolean) => void }) {
  const [text, setText] = useState("");
  const { busy, error, run } = useAction();
  const r = a.result;

  return (
    <Card tag="백지복습" title={a.concept_title} done={a.status === "done"}>
      {!r ? <>
        <p className="muted small">자료를 덮고, 이 개념에 대해 기억나는 것을 모두 써 보세요. 확인할 핵심은 {a.item_count}가지예요.</p>
        <textarea className="textarea" style={{ minHeight: 160 }} value={text} onChange={(e) => setText(e.target.value)}
                  placeholder="정의, 이유, 다른 것과의 차이… 생각나는 대로" />
        <div className="row" style={{ justifyContent: "flex-end" }}>
          {error && <span className="error grow">{error}</span>}
          <button className="btn primary" disabled={busy || text.trim().length < 10}
                  onClick={() => run(() => api.answer(a.id, { text })).then((x) => x && onChange(x as Recall, true))}>
            {busy ? "확인 중…" : "다 썼어요"}</button>
        </div>
      </> : <>
        <div className="bubble user" style={{ maxWidth: "100%" }}>{r.answer}</div>
        <p>{r.comment}</p>
        <ItemResults results={r.results} title="떠올린 항목" />
        {r.wrong_quotes.length > 0 && (
          <div className="stack" style={{ gap: 4 }}>
            <p className="small" style={{ fontWeight: 600 }}>바로잡을 부분</p>
            {r.wrong_quotes.map((w, i) => (
              <p key={i} className="small"><s className="faint">{w.quote}</s> → {w.correction}</p>
            ))}
          </div>
        )}
      </>}
    </Card>
  );
}
