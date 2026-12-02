"use client";

// 2. 노트 — 학습 노트(피드) 탭과 그래프 뷰 탭. 기본은 학습 노트 (지도는 보조, 결정 3).
// 피드: 시작 퀴즈 → 학습 지도 요약 → 다음에 할 일 → 고른 활동 카드 → 다시 다음에 할 일 … 반복
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Activity, api, Feed, GraphData, Note, STATE_LABEL, State, TOOL_LABEL, ToolKind } from "@/lib/api";
import { ApplyCard } from "@/components/ApplyCard";
import { Card, useAction } from "@/components/common";
import { GraphView } from "@/components/GraphView";
import { LessonCard } from "@/components/LessonCard";
import { RecallCard } from "@/components/RecallCard";
import { StartQuizCard } from "@/components/StartQuizCard";
import { TeachCard } from "@/components/TeachCard";

const TOOLS: ToolKind[] = ["lesson", "recall", "teach", "apply"];

export default function NotePage() {
  const { id } = useParams<{ id: string }>();
  const [note, setNote] = useState<Note | null>(null);
  const [tab, setTab] = useState<"feed" | "graph">("feed");
  const [feed, setFeed] = useState<Feed | null>(null);
  const [graph, setGraph] = useState<GraphData | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const { busy, error, run } = useAction();
  const bottom = useRef<HTMLDivElement>(null);

  const loadNote = useCallback(() => api.note(id).then(setNote).catch(() => setNote(null)), [id]);
  const loadFeed = useCallback(() => api.feed(id).then(setFeed), [id]);
  useEffect(() => { loadNote(); }, [loadNote]);
  useEffect(() => {
    if (note?.status !== "preparing") return;
    const t = setInterval(loadNote, 3000);
    return () => clearInterval(t);
  }, [note, loadNote]);
  useEffect(() => { if (note?.status === "ready") loadFeed(); }, [note?.status, loadFeed]);
  useEffect(() => { if (tab === "graph" && note?.status === "ready") api.graph(id).then(setGraph); }, [tab, id, note?.status, feed]);

  function replace(a: Activity, finished?: boolean) {
    setFeed((f) => f && { ...f, activities: f.activities.map((x) => (x.id === a.id ? { ...a, concept_title: x.concept_title } : x)) as Activity[] });
    if (finished) loadFeed();
  }

  async function startActivity(kind: ToolKind, conceptId: string) {
    const a = await run(() => api.newActivity(id, kind, conceptId));
    if (!a) return;
    setTab("feed");
    await loadFeed();
    setTimeout(() => bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" }), 100);
  }

  if (!note) return <main className="wrap" style={{ paddingTop: 40 }}><p className="muted">불러오는 중…</p></main>;

  const quiz = feed?.activities.find((a) => a.kind === "start_quiz");
  const rest = feed?.activities.filter((a) => a.kind !== "start_quiz") ?? [];
  const last = rest[rest.length - 1];
  const canChoose = quiz?.status === "done" && (!last || last.status === "done");

  return (
    <main>
      <div className="wrap stack" style={{ paddingTop: 24, gap: 8 }}>
        <Link href="/" className="small muted" style={{ textDecoration: "none" }}>← 내 노트</Link>
        <div className="row between">
          <h1 style={{ fontSize: 22 }}>{note.title}</h1>
          {feed && <span className="small muted">숙달 {feed.progress.core_mastered} / {feed.progress.core_items} 핵심 항목</span>}
        </div>
        <div className="tabs">
          <button className={`tab ${tab === "feed" ? "on" : ""}`} onClick={() => setTab("feed")}>학습 노트</button>
          <button className={`tab ${tab === "graph" ? "on" : ""}`} onClick={() => setTab("graph")} disabled={note.status !== "ready"}>그래프 뷰</button>
        </div>
      </div>

      {note.status === "preparing" && (
        <div className="wrap narrow" style={{ paddingTop: 24 }}>
          <Card tag="준비 중" title="학습 지도를 만들고 있어요">
            <p className="muted small">자료를 읽고 개념과 확인할 항목을 정리하는 중이에요. 보통 30초~몇 분 걸려요. 이 화면은 자동으로 바뀝니다.</p>
          </Card>
        </div>
      )}
      {note.status === "failed" && (
        <div className="wrap narrow" style={{ paddingTop: 24 }}><p className="error">지도를 만들지 못했어요: {note.error}</p></div>
      )}

      {note.status === "ready" && tab === "feed" && (
        <div className="wrap narrow stack" style={{ paddingTop: 24, paddingBottom: 80, gap: 16 }}>
          {!feed ? <p className="muted">불러오는 중…</p> : <>
            {!quiz && (
              <Card tag="시작" title="먼저 짧은 퀴즈로 출발점을 찾을게요">
                <p className="muted small">{feed.map.concepts}개 개념에서 몇 문제만 골라 물어볼게요. 정답은 다 풀고 나서 보여 줘요.</p>
                <div className="row" style={{ justifyContent: "flex-end" }}>
                  <button className="btn primary" disabled={busy} onClick={() => run(() => api.startQuiz(id)).then(loadFeed)}>
                    {busy ? "문제를 만드는 중…" : "시작 퀴즈 풀기"}</button>
                </div>
              </Card>
            )}
            {quiz && <StartQuizCard a={quiz} onDone={(a) => replace(a, true)} />}
            {quiz?.status === "done" && <MapSummary feed={feed} />}

            {rest.map((a) => {
              switch (a.kind) {
                case "lesson": return <LessonCard key={a.id} a={a} onChange={replace} />;
                case "recall": return <RecallCard key={a.id} a={a} onChange={replace} />;
                case "teach": return <TeachCard key={a.id} a={a} onChange={replace} />;
                case "apply": return <ApplyCard key={a.id} a={a} onChange={replace} />;
              }
            })}

            {canChoose && (
              <Card tag="다음에 할 일" title="이어서 무엇을 할까요?">
                <div className="stack" style={{ gap: 10 }}>
                  {feed.recommendations.map((r) => (
                    <button key={r.concept_id + r.tool} className="choice" disabled={busy} onClick={() => startActivity(r.tool, r.concept_id)}
                            style={{ flexDirection: "column", alignItems: "flex-start", gap: 2 }}>
                      <span className="row" style={{ gap: 6 }}>
                        <span className={`dot s-${feed.concept_states[r.concept_id]}`} />
                        <b>{r.concept_title}</b> <span className="muted small">· {r.label} · 약 {r.minutes}분</span>
                      </span>
                      <span className="muted small">{r.reason}</span>
                    </button>
                  ))}
                  {feed.recommendations.length === 0 && <p className="muted small">모든 개념을 숙달했어요. 복습 일정이 생기면 여기에 보여 줄게요.</p>}
                </div>
                <p className="faint tiny">다른 개념을 고르고 싶다면 그래프 뷰에서 개념을 눌러 보세요.</p>
              </Card>
            )}
            {busy && !canChoose && <p className="muted small">준비 중…</p>}
            {error && <p className="error">{error}</p>}
            <div ref={bottom} />
          </>}
        </div>
      )}

      {note.status === "ready" && tab === "graph" && (
        <div style={{ display: "flex", height: "calc(100vh - 170px)", borderTop: "1px solid var(--line)" }}>
          <div style={{ flex: 1, position: "relative" }}>
            {graph ? <GraphView data={graph} selected={selected} onSelect={setSelected} /> : <p className="muted" style={{ padding: 24 }}>불러오는 중…</p>}
            <div className="row small" style={{ position: "absolute", left: 16, bottom: 12, gap: 14 }}>
              {(["mastered", "confirming", "weak", "unconfirmed"] as State[]).map((s) => (
                <span key={s}><span className={`dot s-${s}`} />{STATE_LABEL[s]}</span>
              ))}
            </div>
          </div>
          {graph && selected && <ConceptPanel graph={graph} id={selected} busy={busy} error={error}
                                              onStart={(k) => startActivity(k, selected)} onClose={() => setSelected(null)} />}
        </div>
      )}
    </main>
  );
}

function MapSummary({ feed }: { feed: Feed }) {
  const counts: Record<State, number> = { mastered: 0, confirming: 0, weak: 0, unconfirmed: 0 };
  Object.values(feed.concept_states).forEach((s) => counts[s]++);
  return (
    <Card tag="학습 지도" title="학습 지도를 만들었어요" tint>
      <p className="small">자료에서 <b>{feed.map.concepts}개 개념</b>, 확인할 <b>핵심 {feed.map.core_items}가지</b>를 찾았어요.</p>
      <div className="row small" style={{ gap: 14 }}>
        {(Object.keys(counts) as State[]).map((s) => (
          <span key={s}><span className={`dot s-${s}`} />{STATE_LABEL[s]} {counts[s]}</span>
        ))}
      </div>
      <p className="faint tiny">객관식으로 맞힌 개념은 ‘확인 중’이에요. 직접 떠올리거나 설명하면 숙달로 바뀌어요.</p>
    </Card>
  );
}

function ConceptPanel({ graph, id, busy, error, onStart, onClose }: {
  graph: GraphData; id: string; busy: boolean; error: string; onStart: (k: ToolKind) => void; onClose: () => void;
}) {
  const c = graph.concepts.find((x) => x.id === id);
  if (!c) return null;
  const title = (cid: string) => graph.concepts.find((x) => x.id === cid)?.title ?? cid;
  const next = graph.concepts.filter((x) => x.prerequisites.includes(id));
  return (
    <aside className="stack" style={{ width: 320, borderLeft: "1px solid var(--line)", padding: 20, gap: 12, overflowY: "auto" }}>
      <div className="row between">
        <span className="small"><span className={`dot s-${c.state}`} />{STATE_LABEL[c.state]}</span>
        <button className="btn ghost sm" onClick={onClose}>닫기</button>
      </div>
      <h2>{c.title}</h2>
      <p className="small">{c.summary}</p>
      <p className="small muted">핵심 항목 숙달 {c.core_mastered} / {c.core_total}{c.core_weak ? ` · 약점 ${c.core_weak}` : ""}</p>
      {c.prerequisites.length > 0 && <p className="small"><b>먼저 알아야 할 개념</b><br />{c.prerequisites.map(title).join(", ")}</p>}
      {next.length > 0 && <p className="small"><b>이 개념 다음에</b><br />{next.map((x) => x.title).join(", ")}</p>}
      <div className="stack" style={{ gap: 8, marginTop: 8 }}>
        {TOOLS.map((k) => <button key={k} className="btn" disabled={busy} onClick={() => onStart(k)}>{TOOL_LABEL[k]}</button>)}
      </div>
      {error && <p className="error">{error}</p>}
    </aside>
  );
}
