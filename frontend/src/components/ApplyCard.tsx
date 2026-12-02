"use client";

// ⑤ 응용 문제 — 새 상황에 개념을 적용한다. 힌트는 단계별로, 답을 쓰기 전에는 제출할 수 없다.
import { useState } from "react";
import { api, Apply } from "@/lib/api";
import { Card, Hints, ItemResults, useAction } from "./common";

export function ApplyCard({ a, onChange }: { a: Apply; onChange: (a: Apply, finished?: boolean) => void }) {
  const [text, setText] = useState("");
  const { busy, error, run } = useAction();
  const r = a.result;

  return (
    <Card tag="응용 문제" title={a.concept_title} done={a.status === "done"}>
      <p className="prose" style={{ fontWeight: 500 }}>{a.problem}</p>
      {!r ? <>
        <Hints hints={a.hints} left={a.hints_left} busy={busy}
               onHint={() => run(() => api.hint(a.id)).then((x) => x && onChange(x as Apply))} />
        <textarea className="textarea" style={{ minHeight: 140 }} value={text} onChange={(e) => setText(e.target.value)}
                  placeholder="풀이 과정을 써 주세요" />
        <div className="row" style={{ justifyContent: "flex-end" }}>
          {error && <span className="error grow">{error}</span>}
          <button className="btn primary" disabled={busy || !text.trim()}
                  onClick={() => run(() => api.answer(a.id, { text })).then((x) => x && onChange(x as Apply, true))}>
            {busy ? "채점 중…" : "제출"}</button>
        </div>
      </> : <>
        <div className="bubble user" style={{ maxWidth: "100%" }}>{r.answer}</div>
        <p>{r.feedback}</p>
        <ItemResults results={r.results} title="적용한 항목" />
        <details><summary className="small muted">모범 풀이</summary><p className="small prose" style={{ marginTop: 6 }}>{r.model_answer}</p></details>
        {r.aided && <p className="faint tiny">힌트를 본 풀이라 ‘도움받은 성공’으로 기록했어요.</p>}
      </>}
    </Card>
  );
}
