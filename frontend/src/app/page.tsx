"use client";

// 1. 노트 관리 — 노트 목록, 검색, 새 노트(자료 올리기). 준비 중인 노트는 몇 초마다 다시 확인한다.
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api, Note } from "@/lib/api";

function when(iso: string) {
  const diff = (Date.now() - new Date(iso).getTime()) / 1000;
  if (diff < 60) return "방금";
  if (diff < 3600) return `${Math.floor(diff / 60)}분 전`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}시간 전`;
  const d = Math.floor(diff / 86400);
  return d === 1 ? "어제" : `${d}일 전`;
}

export default function NotesPage() {
  const [notes, setNotes] = useState<Note[] | null>(null);
  const [query, setQuery] = useState("");
  const [showNew, setShowNew] = useState(false);
  const [title, setTitle] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(() => api.notes().then(setNotes).catch((e) => setError(e.message)), []);
  useEffect(() => { load(); }, [load]);
  // 준비 중인 노트가 있으면 3초마다 갱신
  useEffect(() => {
    if (!notes?.some((n) => n.status === "preparing")) return;
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [notes, load]);

  async function create() {
    if (!file) { setError("자료 파일을 골라 주세요."); return; }
    setBusy(true); setError("");
    try {
      await api.upload(file, title);
      setShowNew(false); setTitle(""); setFile(null);
      await load();
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  async function sample() {
    setBusy(true); setError("");
    try { await api.sample(); setShowNew(false); await load(); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  async function remove(n: Note) {
    if (!confirm(`'${n.title}' 노트를 지울까요? 학습 기록도 함께 지워집니다.`)) return;
    await api.remove(n.id).catch((e) => setError(e.message));
    load();
  }

  const shown = (notes ?? []).filter((n) => !query.trim() || n.title.includes(query.trim()));

  return (
    <main className="wrap stack" style={{ paddingTop: 40, paddingBottom: 64, gap: 24 }}>
      <div className="row between" style={{ alignItems: "flex-end" }}>
        <div className="stack" style={{ gap: 4 }}>
          <h1>내 노트</h1>
          <p className="muted small">공부할 자료를 올리면 노트가 만들어져요. 노트를 열어 이어서 공부하세요.</p>
        </div>
        <div className="row">
          <input className="input" style={{ width: 220 }} type="search" placeholder="노트 검색" aria-label="노트 검색"
                 value={query} onChange={(e) => setQuery(e.target.value)} />
          <button className="btn dark" style={{ height: 44 }} onClick={() => setShowNew(!showNew)}>+ 새 노트</button>
        </div>
      </div>

      {error && <p className="error">{error}</p>}

      {showNew && (
        <section className="card soft stack" aria-label="새 노트 만들기" style={{ gap: 16, padding: 24 }}>
          <h2>새 노트</h2>
          <label className="stack" style={{ gap: 6 }}>
            <span className="small" style={{ fontWeight: 500 }}>노트 이름 (비우면 파일 이름)</span>
            <input className="input" placeholder="예: 운영체제 중간고사" value={title} onChange={(e) => setTitle(e.target.value)} />
          </label>
          <label className="card stack" style={{ alignItems: "center", textAlign: "center", borderStyle: "dashed", cursor: "pointer", gap: 4 }}>
            <span style={{ fontWeight: 500 }}>{file ? file.name : "자료 올리기"}</span>
            <span className="muted small">PDF · 텍스트 · 마크다운 (최대 20MB)</span>
            <input type="file" accept=".pdf,.txt,.md" style={{ display: "none" }}
                   onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </label>
          <p className="faint tiny">자료를 올리면 AI가 학습 지도를 만듭니다. 몇십 초~몇 분 걸리고, 실제 API 비용이 듭니다.</p>
          <div className="row" style={{ justifyContent: "flex-end" }}>
            <button className="btn ghost" onClick={sample} disabled={busy}>샘플 지도로 만들기 (비용 없음)</button>
            <button className="btn" onClick={() => setShowNew(false)}>취소</button>
            <button className="btn primary" onClick={create} disabled={busy || !file}>{busy ? "올리는 중…" : "노트 만들기"}</button>
          </div>
        </section>
      )}

      {notes === null ? <p className="muted">불러오는 중…</p> : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))", gap: 16 }}>
          {shown.map((n) => (
            <div key={n.id} className="card stack" style={{ minHeight: 168, gap: 10 }}>
              <div className="row between" style={{ alignItems: "flex-start" }}>
                <Link href={`/notes/${n.id}`} style={{ color: "inherit", textDecoration: "none", fontWeight: 700, fontSize: 16 }}>
                  {n.title}
                </Link>
                <span className="muted tiny">{when(n.updated_at)}</span>
              </div>
              <span className="muted small">{n.source_type === "pdf" ? `PDF${n.pages ? ` · ${n.pages}쪽` : ""}` : "텍스트"}</span>
              <div style={{ marginTop: "auto" }}>
                {n.status === "ready" && n.progress && (
                  <div className="stack" style={{ gap: 6 }}>
                    <div className="bar"><div style={{ width: `${n.progress.core_items ? (n.progress.core_mastered / n.progress.core_items) * 100 : 0}%` }} /></div>
                    <div className="row between">
                      <span className="small">숙달 {n.progress.concepts_mastered} / {n.progress.concepts} 개념</span>
                      <button className="btn ghost sm" onClick={() => remove(n)}>지우기</button>
                    </div>
                  </div>
                )}
                {n.status === "preparing" && <span className="small" style={{ color: "#1d4ed8" }}>준비 중 · 학습 지도를 만들고 있어요</span>}
                {n.status === "failed" && (
                  <div className="row between">
                    <span className="error">만들지 못했어요: {n.error}</span>
                    <button className="btn ghost sm" onClick={() => remove(n)}>지우기</button>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
      {notes && shown.length === 0 && (
        <p className="muted" style={{ padding: 40, textAlign: "center", border: "1px dashed var(--input)", borderRadius: 12 }}>
          {notes.length ? "찾는 노트가 없어요." : "아직 노트가 없어요. + 새 노트로 자료를 올려 보세요."}
        </p>
      )}
    </main>
  );
}
