"""그래프 미리보기(HTML)와 검토 보고서(Markdown).

- preview.html: 사용자 그래프 뷰의 원형. **개념까지만** 보여 준다 (지도설계 §8-4). 소주제별 띠, 선행 화살표.
- report.md: 개발자 검토용. 항목·인용 확인 결과·경고·비용까지 모두.
"""
from __future__ import annotations

import json

from .schema import KIND_LABEL

_HTML = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__ — 학습 지도</title>
<style>
:root{--bg:#fff;--fg:#111827;--muted:#4b5563;--line:#e5e7eb;--node:#fff;--edge:#9ca3af;--accent:#2563eb}
@media (prefers-color-scheme: dark){:root{--bg:#111318;--fg:#e5e7eb;--muted:#9ca3af;--line:#2a2f3a;--node:#1a1d24;--edge:#6b7280;--accent:#60a5fa}}
body{margin:0;background:var(--bg);color:var(--fg);font-family:'Noto Sans KR',system-ui,sans-serif;font-size:14px}
header{padding:16px 24px;border-bottom:1px solid var(--line)}
h1{margin:0;font-size:18px}
.meta{color:var(--muted);font-size:13px;margin-top:4px}
.wrap{display:flex;gap:16px;padding:16px 24px;align-items:flex-start;flex-wrap:wrap}
.canvas{flex:1 1 640px;overflow:auto;border:1px solid var(--line);border-radius:10px}
aside{flex:0 1 300px;border:1px solid var(--line);border-radius:10px;padding:16px;min-height:120px}
aside h2{margin:0 0 6px;font-size:16px}
aside p{margin:6px 0;line-height:1.6}
.muted{color:var(--muted)}
svg text{fill:var(--fg)}
.node rect{fill:var(--node);stroke:var(--line);stroke-width:1.5;cursor:pointer}
.node.sel rect{stroke:var(--accent);stroke-width:2.5}
.node.dim{opacity:.35}
.edge{fill:none;stroke:var(--edge);stroke-width:1.4}
.edge.hi{stroke:var(--accent);stroke-width:2.2}
.band{fill:none;stroke:var(--line)}
</style></head><body>
<header><h1>__TITLE__</h1><div class="meta" id="meta"></div></header>
<div class="wrap"><div class="canvas"><svg id="g"></svg></div>
<aside id="panel"><p class="muted">개념을 누르면 요약과 선행 개념이 보입니다. 화살표는 "먼저 알아야 하는 개념 → 개념"입니다.</p></aside></div>
<script>
const G = __DATA__;
const NW=176, NH=52, GX=28, GY=22, LEFT=150, PER_ROW=5, PAD=18;
const svg=document.getElementById('g'), NS='http://www.w3.org/2000/svg';
const colors=['#2563eb','#16a34a','#d97706','#9333ea','#db2777','#0891b2','#65a30d','#dc2626'];
const pos={}; let y=PAD;
const el=(t,a,p)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);(p||svg).appendChild(e);return e};
document.getElementById('meta').textContent=`소주제 ${G.topics.length} · 개념 ${G.concepts.length} · ${G.source}`;
const bandLayer=el('g',{}), edgeLayer=el('g',{}), nodeLayer=el('g',{});
G.topics.forEach((t,ti)=>{
  const cs=G.concepts.filter(c=>c.topic_id===t.id);
  const rows=Math.max(1,Math.ceil(cs.length/PER_ROW)), h=rows*NH+(rows-1)*GY+2*PAD;
  el('rect',{x:8,y:y,width:LEFT+PER_ROW*(NW+GX),height:h,rx:10,class:'band'},bandLayer);
  el('rect',{x:8,y:y,width:5,height:h,rx:2,fill:colors[ti%colors.length]},bandLayer);
  const tt=el('text',{x:22,y:y+PAD+16,'font-size':13,'font-weight':700},bandLayer); tt.textContent=t.title.length>10?t.title.slice(0,10)+'…':t.title;
  const tn=document.createElementNS(NS,'title'); tn.textContent=t.title; tt.appendChild(tn);
  cs.forEach((c,i)=>{pos[c.id]={x:LEFT+(i%PER_ROW)*(NW+GX), y:y+PAD+Math.floor(i/PER_ROW)*(NH+GY), color:colors[ti%colors.length]}});
  y+=h+12;
});
const W=LEFT+PER_ROW*(NW+GX)+20; svg.setAttribute('width',W); svg.setAttribute('height',y); svg.setAttribute('viewBox',`0 0 ${W} ${y}`);
const defs=el('defs',{}); const m=el('marker',{id:'ar',viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:7,markerHeight:7,orient:'auto-start-reverse'},defs);
el('path',{d:'M0,0L10,5L0,10z',fill:'#9ca3af'},m);
const edges=[];
G.concepts.forEach(c=>c.prerequisites.forEach(p=>{
  const a=pos[p], b=pos[c.id]; if(!a||!b) return;
  let d;
  if(Math.abs(a.y-b.y)<1 && a.x<b.x) d=`M${a.x+NW},${a.y+NH/2} L${b.x},${b.y+NH/2}`;
  else {const x1=a.x+NW/2,y1=a.y+(a.y<b.y?NH:0),x2=b.x+NW/2,y2=b.y+(a.y<b.y?0:NH),k=(y2-y1)/2||40; d=`M${x1},${y1} C${x1},${y1+k} ${x2},${y2-k} ${x2},${y2}`;}
  edges.push({from:p,to:c.id,e:el('path',{d,class:'edge','marker-end':'url(#ar)'},edgeLayer)});
}));
const byId=Object.fromEntries(G.concepts.map(c=>[c.id,c]));
const nodes={};
G.concepts.forEach(c=>{
  const p=pos[c.id]; if(!p) return;
  const g=el('g',{class:'node',transform:`translate(${p.x},${p.y})`},nodeLayer);
  el('rect',{width:NW,height:NH,rx:9},g); el('rect',{width:4,height:NH-16,x:8,y:8,rx:2,fill:p.color},g);
  const t=el('text',{x:20,y:22,'font-size':13,'font-weight':600},g); t.textContent=c.title.length>12?c.title.slice(0,12)+'…':c.title;
  const s=el('text',{x:20,y:40,'font-size':11,fill:'currentColor',opacity:.65},g); s.textContent=`${c.id} · 핵심 항목 ${c.core_items}`;
  const tn=document.createElementNS(NS,'title'); tn.textContent=c.title; g.appendChild(tn);
  g.addEventListener('click',()=>select(c.id)); nodes[c.id]=g;
});
function esc(s){return String(s).replace(/[&<>"]/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[ch]))}
function select(id){
  const c=byId[id], near=new Set([id,...c.prerequisites]);
  G.concepts.forEach(o=>{if(o.prerequisites.includes(id)) near.add(o.id)});
  for(const k in nodes){nodes[k].classList.toggle('sel',k===id); nodes[k].classList.toggle('dim',!near.has(k))}
  edges.forEach(e=>e.e.classList.toggle('hi',e.from===id||e.to===id));
  const pre=c.prerequisites.map(p=>esc(byId[p]?.title||p)).join(', ')||'없음';
  const next=G.concepts.filter(o=>o.prerequisites.includes(id)).map(o=>esc(o.title)).join(', ')||'없음';
  document.getElementById('panel').innerHTML=`<h2>${esc(c.title)}</h2><p class="muted">${esc(c.id)} · ${esc(c.topic)} · 자료 ${esc(c.pages)}</p><p>${esc(c.summary)}</p><p><b>먼저 알아야 할 개념</b><br>${pre}</p><p><b>이 개념 다음에</b><br>${next}</p>`;
}
</script></body></html>
"""


def render_preview(graph: dict) -> str:
    chunk_page = {c["id"]: c["page"] for c in graph["chunks"]}
    topic_title = {t["id"]: t["title"] for t in graph["topics"]}
    core_count: dict[str, int] = {}
    for it in graph["items"]:
        if it["core"] and not it["retired"]:
            core_count[it["concept_id"]] = core_count.get(it["concept_id"], 0) + 1
    multi_page = graph["note"]["pages"] > 1
    concepts = []
    for c in graph["concepts"]:
        pages = sorted({chunk_page[x] for x in c["chunk_ids"] if x in chunk_page})
        concepts.append({
            "id": c["id"], "title": c["title"], "summary": c["summary"], "topic_id": c["topic_id"],
            "topic": topic_title.get(c["topic_id"], ""), "prerequisites": c["prerequisites"],
            "core_items": core_count.get(c["id"], 0),
            "pages": (", ".join(f"p.{p}" for p in pages) if multi_page else
                      f"구간 {', '.join(c['chunk_ids'])}") or "-",
        })
    data = {"topics": graph["topics"], "concepts": concepts,
            "source": f"{graph['note']['source_type']} · {graph['note']['model']}"}
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    title = (graph["note"]["title"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    return _HTML.replace("__TITLE__", title).replace("__DATA__", payload)


def render_report(graph: dict) -> str:
    st = graph["checks"]["stats"]
    usage = graph.get("usage", {})
    concept_title = {c["id"]: c["title"] for c in graph["concepts"]}
    chunk_page = {c["id"]: c["page"] for c in graph["chunks"]}
    lines = [
        f"# 지도 검토 — {graph['note']['title']}", "",
        f"- 노트 id: `{graph['note']['id']}` · 모델: {graph['note']['model']} · 생성: {graph['note']['created_at']}",
        f"- 구간 {st['chunks']} · 소주제 {st['topics']} · 개념 {st['concepts']} · 항목 {st['items']} (핵심 {st['core_items']})",
        f"- 인용 확인 {st['verified_items']}/{st['items']} · 항목 근거가 없는 구간 {st['uncovered_chunks']}/{st['chunks']}"
        f" · 실패한 개념 {st['failed_concepts']}",
    ]
    if usage:
        cost = f"${usage['cost_usd']:.4f}" if usage.get("cost_usd") is not None else "-"
        lines.append(f"- LLM 호출 {usage['calls']}회 · 입력 {usage['input_tokens']:,} / 출력 {usage['output_tokens']:,} 토큰"
                     f" · 추정 비용 {cost} · 호출 시간 합계 {usage['seconds_total']}초")
    lines += ["", "## 개념과 검증 항목", ""]
    for t in graph["topics"]:
        lines.append(f"### {t['id']} {t['title']}")
        for c in [c for c in graph["concepts"] if c["topic_id"] == t["id"]]:
            pre = ", ".join(f"{p} {concept_title.get(p, '')}" for p in c["prerequisites"]) or "없음"
            lines += ["", f"**{c['id']} {c['title']}** — 선행: {pre} · 구간: {', '.join(c['chunk_ids']) or '없음'}",
                      f"> {c['summary']}", ""]
            items = [i for i in graph["items"] if i["concept_id"] == c["id"]]
            if not items:
                lines.append("- (항목 없음)")
            for i in items:
                mark = "✓" if i["source"]["verified"] else "✗ 인용 못 찾음"
                core = "핵심" if i["core"] else "부가"
                page = chunk_page.get(i["source"]["chunk_id"], "?")
                lines.append(f"- `{i['id']}` [{core}·{KIND_LABEL[i['kind']]}→{i['required_mode']}] {i['statement']}")
                lines.append(f"  - 근거 {i['source']['chunk_id']} (p.{page}) {mark}: \"{i['source']['quote']}\"")
        lines.append("")
    if graph["checks"]["uncovered_chunks"]:
        lines += ["## 항목 근거가 없는 구간", "",
                  "지도가 빠뜨렸거나, 원래 확인할 내용이 없는 구간(목차·예시 등)이다.", ""]
        text = {c["id"]: c["text"] for c in graph["chunks"]}
        for cid in graph["checks"]["uncovered_chunks"]:
            snippet = " ".join(text[cid].split())[:90]
            lines.append(f"- {cid} (p.{chunk_page[cid]}): {snippet}…")
        lines.append("")
    if graph["checks"]["warnings"]:
        lines += ["## 검사 경고", ""] + [f"- {w}" for w in graph["checks"]["warnings"]] + [""]
    return "\n".join(lines)
