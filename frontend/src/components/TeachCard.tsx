"use client";

// ④ 선생님 모드 — 사용자가 AI 학생에게 설명한다. AI 학생은 빠진 부분을 꼬리 질문하고, 마지막에 항목별 평가.
import { useState } from "react";
import { api, stream, Teach } from "@/lib/api";
import { Card, ItemResults, useAction } from "./common";

export function TeachCard({ a, onChange }: { a: Teach; onChange: (a: Teach, finished?: boolean) => void }) {
  const [history, setHistory] = useState(a.history);
  const [msg, setMsg] = useState("");
  const { busy, error, run } = useAction();
  const done = a.status === "done";

  async function send() {
    const m = msg.trim();
    if (!m) return;
    setMsg("");
    const base = [...history, { role: "user" as const, content: m }];
    setHistory([...base, { role: "assistant", content: "" }]);
    const reply = await run(() => stream(`/api/activities/${a.id}/reply`, { message: m },
      (t) => setHistory([...base, { role: "assistant", content: t }])));
    if (reply === undefined) { setHistory(history); setMsg(m); return; }
    const fresh = await api.activity(a.id);
    onChange(fresh as Teach);
  }

  return (
    <Card tag="선생님 모드" title={a.concept_title} done={done}>
      <p className="muted small">이번엔 당신이 선생님이에요. AI 학생이 이해할 수 있게 설명해 주세요.</p>
      <div className="stack" style={{ gap: 8 }}>
        {history.map((m, i) => (
          <div key={i} className={`bubble ${m.role === "user" ? "user" : "ai"}`}>
            {m.role === "assistant" && <span className="faint tiny" style={{ display: "block" }}>AI 학생</span>}
            {m.content || "…"}
          </div>
        ))}
      </div>
      {!done && <>
        {a.can_reply && (
          <div className="stack" style={{ gap: 8 }}>
            <textarea className="textarea" style={{ minHeight: 90 }} value={msg} onChange={(e) => setMsg(e.target.value)}
                      placeholder="설명을 써 주세요" />
            <div className="row between">
              <span className="faint tiny">꼬리 질문 {a.follow_ups_left}번 남음</span>
              <button className="btn" disabled={busy || !msg.trim()} onClick={send}>{busy ? "듣는 중…" : "설명하기"}</button>
            </div>
          </div>
        )}
        <div className="row" style={{ justifyContent: "flex-end" }}>
          {error && <span className="error grow">{error}</span>}
          <button className="btn primary" disabled={busy || !history.some((m) => m.role === "user")}
                  onClick={() => run(() => api.finish(a.id)).then((x) => x && onChange(x, true))}>
            설명 끝 · 평가 받기</button>
        </div>
      </>}
      {done && a.result && <>
        <p>{a.result.feedback}</p>
        <ItemResults results={a.result.results} title="설명한 항목" />
      </>}
    </Card>
  );
}
