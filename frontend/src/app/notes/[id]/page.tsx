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
  const graphBox = useRef<HTMLDivElement>(null);

  // 그래프 뷰는 창의 남은 높이를 꽉 채운다 (머리 부분 높이가 바뀌어도 페이지 스크롤이 생기지 않게)
  useEffect(() => {
    const el = graphBox.current;
    if (tab !== "graph" || !el) return;
    const size = () => { el.style.height = `${Math.max(360, window.innerHeight - el.getBoundingClientRect().top - window.scrollY)}px`; };
    size();
    window.addEventListener("resize", size);
    return () => window.removeEventListener("resize", size);
  }, [tab, graph, note?.status]);

  const loadNote = useCallback(() => api.note(id).then(setNote).catch(() => setNote(null)), [id]);
  const loadFeed = useCallback(() => api.feed(id).then(setFeed), [id]);
  useEffect(() => { loadNote(); }, [loadNote]);
  useEffect(() => {
    if (note?.status !== "preparing") return;
    const t = setInterval(loadNote, 3000);
    return () => clearInterval(t);
  }, [note, loadNote]);
  useEffect(() => { if (note?.status === "ready") loadFeed(); }, [note?.status, loadFeed]);
  useEffect(() => { if (note?.status === "ready") api.graph(id).then(setGraph); }, [tab, id, note?.status, feed]);

  function replace(a: Activity, finished?: boolean) {
    setFeed((f) => f && { ...f, activities: f.activities.map((x) => (x.id === a.id ? { ...a, concept_title: x.concept_title } : x)) as Activity[] });
    if (finished) loadFeed();
  }

  async function startActivity(kind: ToolKind, conceptId: string) {
    const a = await run(() => api.newActivity(id, kind, conceptId));
    if (!a) return;
    setTab("feed");
    await loadFeed();
    setTimeout(() => revealActivity(a.id), 200);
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

            {rest.length > 0 && (
  <div style={{
    padding: 20,
    background: "#F0F4FF",
    border: "1px solid #DCE7FA",
    borderRadius: 18
  }}>
    <p className="small muted">최근 학습</p>
    <h2 style={{ fontSize: 19, margin: "6px 0 12px" }}>
      이어서 학습하기
    </h2>
    <b>{last.concept_title ?? "최근 학습 활동"}</b>
    <p className="small muted" style={{ margin: "6px 0 14px" }}>
      {TOOL_LABEL[last.kind]}
      {" · "}
      {last.status === "done" ? "활동 완료" : "학습 중"}
    </p>
    <button
      className="btn primary"
      style={{ width: "100%", borderRadius: 12 }}
      onClick={() => {
        if (last.status === "done") {
  document.getElementById("next-learning")?.scrollIntoView({
    behavior: "smooth", block: "start"
  });
} else {
  revealActivity(last.id);
}
      }}
    >
      {last.status === "done" ? "다음 학습으로 이동" : "학습 이어가기"} →
    </button>
  </div>
)}

{graph ? (
  <LearningArchive
    graph={graph}
    activities={rest}
    onChange={replace}
    onStart={startActivity}
    busy={busy}
  />
) : <p className="muted">단원별 학습 기록을 불러오는 중…</p>}
<div id="next-learning" style={{ scrollMarginTop: 24 }} />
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
        <div ref={graphBox} style={{ display: "flex", height: 600, overflow: "hidden", borderTop: "1px solid var(--line)" }}>
          <div style={{ flex: 1, minWidth: 0, position: "relative" }}>
            {graph ? <GraphView data={graph} selected={selected} onSelect={setSelected} /> : <p className="muted" style={{ padding: 24 }}>불러오는 중…</p>}
            <div className="row small" style={{ position: "absolute", left: 16, bottom: 12, gap: 14 }}>
              {(["mastered", "confirming", "weak", "unconfirmed"] as State[]).map((s) => (
                <span key={s}><span className={`dot s-${s}`} />{STATE_LABEL[s]}</span>
              ))}
            </div>
          </div>
          {graph && selected && <ConceptPanel graph={graph} id={selected} activities={feed?.activities ?? []} busy={busy} error={error}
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

function ConceptPanel({ graph, id, activities, busy, error, onStart, onClose }: {
  graph: GraphData; id: string; activities: Activity[]; busy: boolean; error: string; onStart: (k: ToolKind) => void; onClose: () => void;
}) {
  const c = graph.concepts.find((x) => x.id === id);
  if (!c) return null;

  const completedTools = TOOLS.filter(k =>
    activities.some(a =>
      a.concept_id === id &&
      a.kind === k &&
      a.status === "done"
    )
  );

  const progress = Math.round(completedTools.length / TOOLS.length * 100);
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
        <div style={{
  padding: 16,
  background: "#F0F4FF",
  borderRadius: 16,
  border: "1px solid #DCE7FA"
}}>
  <div className="row between">
    <b>학습 활동 진행률</b>
    <strong style={{ color: "#4F7DF3" }}>{progress}%</strong>
  </div>

  <div style={{
    height: 9,
    background: "#DCE8FA",
    borderRadius: 20,
    overflow: "hidden",
    margin: "12px 0 8px"
  }}>
    <div style={{
      width: `${progress}%`,
      height: "100%",
      background: "#7299F5",
      borderRadius: 20,
      transition: "width 0.3s ease"
    }} />
  </div>

  <p className="small muted">
    학습 활동 {completedTools.length} / {TOOLS.length} 완료
  </p>
</div>

<div style={{
  padding: 14,
  borderRadius: 12,
  background: "#F7F9FF",
  border: "1px solid #E0E7F5",
  fontSize: 12,
  lineHeight: 1.8,
  color: "#526683"
}}>
  <b>개념 숙달 조건</b>
  <div>• 요구되는 학습 방식으로 도움 없이 2회 정답</div>
  <div>• 정답 사이 최소 30분 간격</div>
  <div>• 모든 핵심 항목 숙달 및 마지막 시도 정답</div>

  <p style={{ marginTop: 10, fontWeight: 500 }}>
    {c.state === "mastered"
      ? "개념 숙달을 완료했어요!"
      : c.state === "weak"
      ? "연속으로 놓친 내용이 있어요. 설명부터 다시 확인해 보세요."
      : progress === 100
      ? "모든 학습 활동을 완료했어요! 숙달 조건을 충족할 때까지 추가 복습해 보세요."
      : "학습 활동을 하나씩 완료해 보세요."}
  </p>
</div>

{TOOLS.map(k => {
  const done = completedTools.includes(k);
  return (
    <button
      key={k}
      className="btn"
      disabled={busy}
      onClick={() => onStart(k)}
      style={{
        display: "flex",
        justifyContent: "space-between",
        alignItems: "center",
        padding: "14px 12px",
        borderRadius: 12,
        background: done ? "#E8EFFF" : "#FFFFFF",
        border: `1px solid ${done ? "#B7CCFA" : "#DCE5F5"}`,
        color: "#315BC4"
      }}
    >
      <span>{done ? "✓ " : "○ "}{TOOL_LABEL[k]}</span>
      <span style={{ fontSize: 11 }}>
        {done ? "완료" : "미완료"}
      </span>
    </button>
  );
})}
      </div>
      {error && <p className="error">{error}</p>}
    </aside>
  );
}

function revealActivity(id: string) {
  const target = document.getElementById(`activity-${id}`);
  if (!target) return;

  let parent: HTMLElement | null = target;
  while (parent) {
    if (parent instanceof HTMLDetailsElement) {
      parent.open = true;
    }
    parent = parent.parentElement;
  }

  requestAnimationFrame(() => {
    target.scrollIntoView({
      behavior: "smooth",
      block: "start"
    });
  });
}

function LearningArchive({
  graph, activities, onChange, onStart, busy
}: {
  graph: GraphData;
  activities: Activity[];
  onChange: (a: Activity, finished?: boolean) => void;
  onStart: (kind: ToolKind, conceptId: string) => void;
  busy: boolean;
}) {
  const completed = (cid: string) =>
    TOOLS.filter(k => activities.some(a =>
      a.concept_id === cid &&
      a.kind === k &&
      a.status === "done"
    )).length;

  const renderActivity = (a: Activity) => {
    switch (a.kind) {
      case "lesson":
        return <LessonCard a={a} onChange={onChange} />;
      case "recall":
        return <RecallCard a={a} onChange={onChange} />;
      case "teach":
        return <TeachCard a={a} onChange={onChange} />;
      case "apply":
        return <ApplyCard a={a} onChange={onChange} />;
      default:
        return null;
    }
  };

  const topics = [...graph.topics].sort((a,b) => a.order-b.order);

  return (
    <section className="stack" style={{ gap: 12 }}>
      <div style={{ margin: "12px 0 4px" }}>
        <h2 style={{ fontSize: 21 }}>단원별 학습 기록</h2>
        <p className="small muted">
          지식 지도와 연결된 나의 학습 기록이에요.
        </p>
      </div>

      {topics.map((topic, index) => {
        const concepts = graph.concepts
          .filter(c => c.topic_id === topic.id)
          .sort((a,b) => a.order-b.order);

        const total = concepts.length * TOOLS.length;
        const done = concepts.reduce((sum,c) => sum+completed(c.id),0);
        const progress = total ? Math.round(done/total*100) : 0;

        return (
          <details key={topic.id} className="archive-unit">
            <summary className="archive-summary">
              <span className="archive-number">
                {String(index+1).padStart(2,"0")}
              </span>

              <div style={{ flex: 1, minWidth: 0 }}>
                <b>{topic.title}</b>
                <p className="small muted">
                  개념 {concepts.length}개 · 활동 {done}/{total}
                </p>
                <div className="archive-track">
                  <div style={{ width: `${progress}%` }} />
                </div>
              </div>

              <span className="archive-percent">{progress}%</span>
              <span className="archive-arrow">⌄</span>
            </summary>

            <div className="archive-content">
              {concepts.map(c => (
                <details key={c.id} className="archive-concept">
                  <summary className="archive-summary">
                    <span className={`dot s-${c.state}`} />
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <b>{c.title}</b>
                      <p className="small muted">
                        {STATE_LABEL[c.state]} · 활동 {completed(c.id)}/4
                      </p>
                      <div className="archive-track">
                        <div style={{
                          width: `${completed(c.id)/4*100}%`
                        }} />
                      </div>
                    </div>
                    <span className="archive-arrow">⌄</span>
                  </summary>

                  <div className="archive-content">
                    {TOOLS.map(k => {
                      const records = activities.filter(a =>
                        a.concept_id === c.id && a.kind === k
                      );

                      const done = records.some(a => a.status === "done");
                      const active = records.some(a => a.status === "open");

                      return (
                        <details key={k} className="archive-tool">
                          <summary className="archive-summary">
                            <span style={{
                              color: done ? "#4F7DF3" : "#9AA9C0"
                            }}>
                              {done ? "✓" : "○"}
                            </span>
                            <span style={{ flex: 1 }}>
                              {TOOL_LABEL[k]}
                            </span>
                            <span className="small muted">
                              {active ? "학습 중" : done ? "완료" : "미완료"}
                              {" · "}{records.length}회
                            </span>
                            <span className="archive-arrow">⌄</span>
                          </summary>

                          <div className="archive-content">
                            {records.map((a,i) => (
                              <details
                                key={a.id}
                                id={`activity-${a.id}`}
                                className="archive-record"
                                style={{ scrollMarginTop: 24 }}
                              >
                                <summary className="archive-summary">
                                  <span style={{ flex: 1 }}>
                                    {i+1}회차 학습
                                  </span>
                                  <span className="small muted">
                                    {new Date(a.created_at).toLocaleDateString("ko-KR")}
                                    {" · "}
                                    {a.status === "done" ? "완료" : "진행 중"}
                                  </span>
                                  <span className="archive-arrow">⌄</span>
                                </summary>
                                <div className="archive-content">
                                  {renderActivity(a)}
                                </div>
                              </details>
                            ))}

                            <button
                              className="btn"
                              disabled={busy || active}
                              style={{ width: "100%", marginTop: 8 }}
                              onClick={() => onStart(k,c.id)}
                            >
                              {active ? "진행 중인 기록을 열어 주세요" :
                               records.length ? "다시 학습하기" : "학습 시작하기"}
                            </button>
                          </div>
                        </details>
                      );
                    })}
                  </div>
                </details>
              ))}
            </div>
          </details>
        );
      })}

      {activities.filter(a =>
        !graph.concepts.some(c => c.id === a.concept_id &&
          graph.topics.some(t => t.id === c.topic_id))
      ).map(a => (
        <details key={a.id} id={`activity-${a.id}`} className="archive-record">
          <summary className="archive-summary">
            기타 학습 기록 · {a.concept_title ?? a.kind}
          </summary>
          <div className="archive-content">{renderActivity(a)}</div>
        </details>
      ))}
    </section>
  );
}