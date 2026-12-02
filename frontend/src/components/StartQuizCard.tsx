"use client";

// ① 시작 퀴즈 — 개념마다 객관식 하나. "모르겠어요"를 고를 수 있다. 다 고르면 제출.
import { useState } from "react";
import { api, StartQuiz } from "@/lib/api";
import { Card, useAction } from "./common";

export function StartQuizCard({ a, onDone }: { a: StartQuiz; onDone: (a: StartQuiz) => void }) {
  const [picked, setPicked] = useState<Record<string, number>>({});
  const { busy, error, run } = useAction();
  const done = a.status === "done";
  const chosen = (qid: string) => done ? a.result!.answers.find((x) => x.qid === qid)?.chosen : picked[qid];
  const all = a.questions.every((q) => picked[q.qid] !== undefined);

  return (
    <Card tag="시작 퀴즈" title={done ? `시작 퀴즈 결과 ${a.result!.correct} / ${a.result!.total}` : `지금 얼마나 알고 있는지 볼게요 (${a.questions.length}문제)`} done={done}>
      {!done && <p className="muted small">점수가 아니라 출발점을 찾는 거예요. 모르면 ‘모르겠어요’를 골라 주세요.</p>}
      {a.questions.map((q, n) => (
        <div key={q.qid} className="stack" style={{ gap: 8 }}>
          <p style={{ fontWeight: 500 }}>{n + 1}. {q.prompt}</p>
          {[...q.choices, "모르겠어요"].map((c, i) => {
            const idx = i === q.choices.length ? -1 : i;
            const on = chosen(q.qid) === idx;
            let cls = on ? "choice on" : "choice";
            if (done) cls = idx === q.answer_index ? "choice right" : on ? "choice bad" : "choice";
            return (
              <button key={i} className={cls} disabled={done} onClick={() => setPicked((p) => ({ ...p, [q.qid]: idx }))}>
                <span className="faint small">{idx === -1 ? "?" : String.fromCharCode(65 + i)}</span>
                <span style={idx === -1 ? { color: "var(--muted)" } : undefined}>{c}</span>
              </button>
            );
          })}
          {done && q.explanation && <p className="muted small">{q.explanation}</p>}
        </div>
      ))}
      {!done && (
        <div className="row" style={{ justifyContent: "flex-end" }}>
          {error && <span className="error grow">{error}</span>}
          <button className="btn primary" disabled={!all || busy}
                  onClick={() => run(() => api.answer(a.id, { answers: picked })).then((x) => x && onDone(x as StartQuiz))}>
            {busy ? "채점 중…" : "제출"}</button>
        </div>
      )}
    </Card>
  );
}
