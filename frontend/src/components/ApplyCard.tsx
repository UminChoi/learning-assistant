"use client";

import { useState } from "react";
import { api, Apply, ApplyExtended } from "@/lib/api";
import { Card, Hints, ItemResults, useAction } from "./common";

export function ApplyCard({
  a,
  onChange
}: {
  a: Apply;
  onChange: (a: Apply, finished?: boolean) => void;
}) {
  const activity = a as ApplyExtended;
  const questions = activity.multiple_choice ?? [];
  const [text, setText] = useState("");
  const [selected, setSelected] = useState<Record<number, number>>({});
  const { busy, error, run } = useAction();

  const r = activity.result;
  const total = questions.length + 1;
  const completed = r
    ? total
    : questions.filter((_, i) => selected[i] !== undefined).length
      + (text.trim() ? 1 : 0);

  const ready = completed === total;
  const mcqResults = r?.mcq_results ?? [];

  const submit = () => {
    const answer = questions.length
      ? JSON.stringify({
          choices: questions.map((_, i) => selected[i]),
          text: text.trim()
        })
      : text.trim();

    run(() => api.answer(a.id, { text: answer }))
      .then((x) => x && onChange(x as Apply, true));
  };

  return (
    <Card tag="응용 문제" title={a.concept_title} done={a.status === "done"}>

      <div style={{
        padding: 16,
        borderRadius: 16,
        background: "#F0F4FF",
        marginBottom: 20
      }}>
        <div style={{
          display: "flex",
          justifyContent: "space-between",
          color: "#315BC4",
          fontWeight: 700,
          marginBottom: 10
        }}>
          <span>응용 문제 진행률</span>
          <span>{completed} / {total}</span>
        </div>

        <div style={{
          display: "flex",
          gap: 6
        }}>
          {Array.from({ length: total }, (_, i) => (
            <div key={i} style={{
              flex: 1,
              height: 8,
              borderRadius: 10,
              background: i < completed ? "#7299F5" : "#DCE7F8"
            }} />
          ))}
        </div>
      </div>

      {r && mcqResults.length > 0 && (
        <div style={{
          padding: 16,
          borderRadius: 14,
          background: "#E8EFFF",
          marginBottom: 20,
          color: "#315BC4"
        }}>
          <b>객관식 결과</b>
          <h2 style={{ margin: "8px 0" }}>
            {mcqResults.filter(q => q.correct).length}
            {" / "}
            {mcqResults.length} 정답
          </h2>
          <span className="small">
            주관식 채점 결과는 아래에서 확인하세요.
          </span>
        </div>
      )}

      {questions.map((q, i) => {
        const result = mcqResults[i];

        return (
          <div key={i} style={{
            padding: 18,
            border: "1px solid #DCE7F8",
            borderRadius: 18,
            marginBottom: 18
          }}>
            <div style={{
              color: "#4F7DF3",
              fontSize: 12,
              fontWeight: 800,
              marginBottom: 10
            }}>
              QUESTION 0{i + 1} · 객관식
            </div>

            <p style={{
              fontWeight: 600,
              lineHeight: 1.7,
              marginBottom: 16
            }}>{q.prompt}</p>

            {q.choices.map((choice, j) => {
              const chosen = result
                ? result.selected_index === j
                : selected[i] === j;

              const correct = result?.answer_index === j;
              const wrong = !!result && chosen && !correct;

              return (
                <button
                  key={j}
                  type="button"
                  disabled={busy || !!r}
                  aria-pressed={chosen}
                  onClick={() => setSelected(prev => ({
                    ...prev,
                    [i]: j
                  }))}
                  style={{
                    width: "100%",
                    display: "flex",
                    alignItems: "center",
                    gap: 12,
                    padding: "13px 14px",
                    marginBottom: 8,
                    borderRadius: 12,
                    textAlign: "left",
                    fontSize: 14,
                    cursor: r ? "default" : "pointer",
                    color: "#34486A",
                    background: wrong
                      ? "#FDE8E3"
                      : correct || chosen
                        ? "#E5EDFF"
                        : "#FFFFFF",
                    border: `1.5px solid ${
                      wrong
                        ? "#E6A18C"
                        : correct || chosen
                          ? "#7299F5"
                          : "#DFE7F5"
                    }`
                  }}
                >
                  <span style={{
                    minWidth: 28,
                    height: 28,
                    borderRadius: 8,
                    display: "grid",
                    placeItems: "center",
                    background: chosen || correct
                      ? "#7299F5"
                      : "#F0F4FF",
                    color: chosen || correct ? "#FFFFFF" : "#56709B",
                    fontWeight: 700
                  }}>
                    {String.fromCharCode(65 + j)}
                  </span>

                  <span style={{ flex: 1 }}>{choice}</span>
                  {correct && <b>✓</b>}
                  {wrong && <b>×</b>}
                </button>
              );
            })}

            {result && (
              <div style={{
                padding: 12,
                marginTop: 12,
                borderRadius: 10,
                background: "#F4F7FF",
                lineHeight: 1.7
              }}>
                <b>{result.correct ? "정답이에요!" : "다시 확인해 봐요."}</b>
                <p className="small">{result.explanation}</p>
              </div>
            )}
          </div>
        );
      })}

      <div style={{
        padding: 18,
        border: "1px solid #DCE7F8",
        borderRadius: 18,
        marginBottom: 16
      }}>
        <div style={{
          color: "#4F7DF3",
          fontSize: 12,
          fontWeight: 800,
          marginBottom: 10
        }}>
          QUESTION 0{total} · 주관식
        </div>

        <p className="prose" style={{ fontWeight: 500 }}>
          {a.problem}
        </p>

        {!r ? <>
          <Hints
            hints={a.hints}
            left={a.hints_left}
            busy={busy}
            onHint={() => run(() => api.hint(a.id))
              .then(x => x && onChange(x as Apply))}
          />

          <textarea
            className="textarea"
            style={{ minHeight: 140 }}
            value={text}
            onChange={e => setText(e.target.value)}
            placeholder="개념을 활용해 풀이 과정을 설명해 주세요."
          />
        </> : <>
          <div className="bubble user" style={{ maxWidth: "100%" }}>
            {r.answer}
          </div>

          <p>{r.feedback}</p>

          <ItemResults
            results={r.results}
            title="주관식 적용 결과"
          />

          <details>
            <summary className="small muted">모범 풀이 보기</summary>
            <p className="small prose" style={{ marginTop: 6 }}>
              {r.model_answer}
            </p>
          </details>

          {r.aided && (
            <p className="faint tiny">
              힌트를 본 풀이라 도움받은 성공으로 기록했어요.
            </p>
          )}
        </>}
      </div>

      {!r && (
        <div className="row" style={{ justifyContent: "flex-end" }}>
          {error && <span className="error grow">{error}</span>}

          <button
            className="btn primary"
            disabled={busy || !ready}
            onClick={submit}
          >
            {busy
              ? "채점 중..."
              : ready
                ? "답안 제출하기"
                : `${completed} / ${total} 문제 완료`}
          </button>
        </div>
      )}
    </Card>
  );
}