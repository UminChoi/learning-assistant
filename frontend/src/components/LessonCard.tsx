"use client";

// ② 설명 + 대화 / 확인 문제 — 설명을 흘려 받고, 이 개념에 대해서만 질문하고, 확인 문제로 마무리.
import { useEffect, useRef, useState } from "react";
import { api, Lesson, stream } from "@/lib/api";
import { Card, Hints, ItemResults, useAction } from "./common";

export function LessonCard({ a, onChange }: { a: Lesson; onChange: (a: Lesson, finished?: boolean) => void }) {
  const [explanation, setExplanation] = useState(a.explanation);
  const [chat, setChat] = useState(a.chat);
  const [msg, setMsg] = useState("");
  const [answer, setAnswer] = useState("");
  const { busy, error, run } = useAction();
  const started = useRef(false);

  useEffect(() => {
    if (a.explanation || started.current) return;
    started.current = true;
    run(() => stream(`/api/activities/${a.id}/explain`, {}, setExplanation));
  }, [a.id, a.explanation]); // eslint-disable-line react-hooks/exhaustive-deps

  async function ask() {
    const q = msg.trim();
    if (!q) return;
    setMsg("");
    const base = [...chat, { role: "user" as const, content: q }];
    setChat([...base, { role: "assistant", content: "" }]);
    const reply = await run(() => stream(`/api/activities/${a.id}/chat`, { message: q },
      (t) => setChat([...base, { role: "assistant", content: t }])));
    if (reply === undefined) setChat(chat);
  }

  const done = a.status === "done";
  const check = a.check;

  return (
    <Card tag="설명 + 확인" title={a.concept_title} done={done}>
      <div className="prose" style={{ fontSize: 15 }}>{explanation || (busy ? "설명을 준비하고 있어요…" : "")}</div>

      {(chat.length > 0 || (!check && explanation)) && (
        <div className="stack" style={{ gap: 8, borderTop: "1px solid var(--line)", paddingTop: 12 }}>
          {chat.map((m, i) => <div key={i} className={`bubble ${m.role === "user" ? "user" : "ai"}`}>{m.content || "…"}</div>)}
          {!check && (
            <div className="row">
              <input className="input grow" placeholder="이 개념에서 궁금한 점을 물어보세요" value={msg}
                     onChange={(e) => setMsg(e.target.value)} onKeyDown={(e) => e.key === "Enter" && !e.nativeEvent.isComposing && ask()} />
              <button className="btn" onClick={ask} disabled={busy || !msg.trim()}>묻기</button>
            </div>
          )}
        </div>
      )}

      {!check && explanation && (
        <div className="row" style={{ justifyContent: "flex-end" }}>
          <button className="btn primary" disabled={busy}
                  onClick={() => run(() => api.check(a.id)).then((x) => x && onChange(x))}>
            {busy ? "준비 중…" : "이해했어요 · 확인 문제 풀기"}</button>
        </div>
      )}

      {check && (
        <div className="stack" style={{ gap: 10, borderTop: "1px solid var(--line)", paddingTop: 14 }}>
          <p style={{ fontWeight: 600 }}>확인 문제. {check.prompt}</p>
          {!done && <>
            <Hints hints={check.hints} left={check.hints_left} busy={busy}
                   onHint={() => run(() => api.hint(a.id)).then((x) => x && onChange(x as Lesson))} />
            <textarea className="textarea" placeholder="자료를 보지 말고, 자기 말로 써 보세요" value={answer}
                      onChange={(e) => setAnswer(e.target.value)} />
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <button className="btn primary" disabled={busy || !answer.trim()}
                      onClick={() => run(() => api.answer(a.id, { text: answer })).then((x) => x && onChange(x as Lesson, true))}>
                {busy ? "채점 중…" : "제출"}</button>
            </div>
          </>}
          {done && a.result && <>
            <div className="bubble user" style={{ maxWidth: "100%" }}>{a.result.answer}</div>
            <p>{a.result.feedback}</p>
            <ItemResults results={a.result.results} />
            <details><summary className="small muted">모범 답안</summary><p className="small" style={{ marginTop: 6 }}>{a.result.model_answer}</p></details>
            {a.result.aided && <p className="faint tiny">힌트를 본 답이라 ‘도움받은 성공’으로 기록했어요.</p>}
          </>}
        </div>
      )}
      {error && <p className="error">{error}</p>}
    </Card>
  );
}
