"use client";

// 그래프 뷰 — backend/app/graph/graph_view.html 과 같은 동작(옵시디언식).
// 원 노드(색 = 개념 상태), 장력 엔진, 노드 끌기, 빈 곳 끌어 이동, 스크롤 확대/축소,
// 선행 관계 화살표, 호버 시 제목, 클릭 시 노드와 이웃 강조 + 제목. 개념까지만 보여 준다.
import { useEffect, useRef } from "react";
import { GraphData, State } from "@/lib/api";

const STATE_COLOR: Record<State, string> = { mastered: "#16a34a", confirming: "#2563eb", weak: "#dc2626", unconfirmed: "#9ca3af" };

interface N { id: string; title: string; state: State; x: number; y: number; vx: number; vy: number; fixed: boolean; deg: number;
  el?: SVGCircleElement; lab?: HTMLDivElement; shown: boolean }
interface L { s: N; t: N; el?: SVGGElement; line?: SVGLineElement; head?: SVGPathElement }

export function GraphView({ data, selected, onSelect }: { data: GraphData; selected: string | null; onSelect: (id: string | null) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const selectRef = useRef<(id: string | null) => void>(() => {});
  const onSelectRef = useRef(onSelect);
  useEffect(() => { onSelectRef.current = onSelect; }, [onSelect]);

  useEffect(() => {
    const root = box.current!;
    root.innerHTML = "";
    const NS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("class", "gv-svg");
    const world = document.createElementNS(NS, "g");
    const edgeLayer = document.createElementNS(NS, "g");
    const nodeLayer = document.createElementNS(NS, "g");
    world.append(edgeLayer, nodeLayer); svg.append(world); root.append(svg);
    const labelLayer = document.createElement("div"); root.append(labelLayer);

    const nodes: N[] = data.concepts.map((c, i) => {
      const a = i * 2.39996, r = 30 * Math.sqrt(i + 1);
      return { id: c.id, title: c.title, state: c.state, x: Math.cos(a) * r, y: Math.sin(a) * r, vx: 0, vy: 0, fixed: false, deg: 0, shown: false };
    });
    const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
    const links: L[] = [];
    data.concepts.forEach((c) => c.prerequisites.forEach((p) => { if (byId[p]) links.push({ s: byId[p], t: byId[c.id] }); }));
    links.forEach((l) => { l.s.deg++; l.t.deg++; });
    const neighbors: Record<string, Set<string>> = Object.fromEntries(nodes.map((n) => [n.id, new Set<string>()]));
    links.forEach((l) => { neighbors[l.s.id].add(l.t.id); neighbors[l.t.id].add(l.s.id); });
    const radius = (n: N) => 6 + Math.sqrt(n.deg) * 3;

    links.forEach((l) => {
      l.el = document.createElementNS(NS, "g"); l.el.setAttribute("class", "gv-edge");
      l.line = document.createElementNS(NS, "line"); l.head = document.createElementNS(NS, "path");
      l.el.append(l.line, l.head); edgeLayer.append(l.el);
    });
    nodes.forEach((n) => {
      n.el = document.createElementNS(NS, "circle");
      n.el.setAttribute("class", "gv-node"); n.el.setAttribute("r", String(radius(n)));
      n.el.style.fill = STATE_COLOR[n.state]; n.el.dataset.id = n.id; nodeLayer.append(n.el);
      n.lab = document.createElement("div"); n.lab.className = "gv-label"; n.lab.textContent = n.title; labelLayer.append(n.lab);
    });

    const P = { repel: 4000, spring: 0.03, length: 90, center: 0.006, damping: 0.82, maxSpeed: 40 };
    let alpha = 1, frame = 0;
    let dragging: N | null = null, panning: { x: number; y: number } | null = null, moved = false;
    let start: { x: number; y: number } | null = null, hovered: N | null = null;
    const view = { x: root.clientWidth / 2, y: root.clientHeight / 2, k: 1 };
    const applyView = () => world.setAttribute("transform", `translate(${view.x},${view.y}) scale(${view.k})`);
    const local = (e: { clientX: number; clientY: number }) => { const r = root.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };
    const toWorld = (p: { x: number; y: number }) => ({ x: (p.x - view.x) / view.k, y: (p.y - view.y) / view.k });

    function tick() {
      for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
        const a = nodes[i], b = nodes[j];
        let dx = b.x - a.x, dy = b.y - a.y, d2 = dx * dx + dy * dy;
        if (d2 < 0.01) { dx = Math.random() - .5; dy = Math.random() - .5; d2 = 0.5; }
        const d = Math.sqrt(d2), f = P.repel / d2 * alpha, fx = dx / d * f, fy = dy / d * f;
        a.vx -= fx; a.vy -= fy; b.vx += fx; b.vy += fy;
      }
      links.forEach(({ s, t }) => {
        const dx = t.x - s.x, dy = t.y - s.y, d = Math.sqrt(dx * dx + dy * dy) || 1;
        const f = (d - P.length) * P.spring * alpha, fx = dx / d * f, fy = dy / d * f;
        s.vx += fx; s.vy += fy; t.vx -= fx; t.vy -= fy;
      });
      nodes.forEach((n) => {
        if (n.fixed) { n.vx = n.vy = 0; return; }
        n.vx -= n.x * P.center * alpha; n.vy -= n.y * P.center * alpha;
        n.vx *= P.damping; n.vy *= P.damping;
        const sp = Math.hypot(n.vx, n.vy); if (sp > P.maxSpeed) { n.vx *= P.maxSpeed / sp; n.vy *= P.maxSpeed / sp; }
        n.x += n.vx; n.y += n.vy;
      });
      alpha = Math.max(alpha * 0.99, dragging ? 0.3 : 0);
    }
    function draw() {
      const H = 7, W = 3.5;
      links.forEach(({ s, t, line, head }) => {
        const dx = t.x - s.x, dy = t.y - s.y, d = Math.hypot(dx, dy) || 1, ux = dx / d, uy = dy / d;
        const tipX = t.x - ux * (radius(t) + 2), tipY = t.y - uy * (radius(t) + 2), bx = tipX - ux * H, by = tipY - uy * H;
        line!.setAttribute("x1", String(s.x + ux * radius(s))); line!.setAttribute("y1", String(s.y + uy * radius(s)));
        line!.setAttribute("x2", String(bx)); line!.setAttribute("y2", String(by));
        head!.setAttribute("d", `M${tipX},${tipY}L${bx - uy * W},${by + ux * W}L${bx + uy * W},${by - ux * W}Z`);
      });
      nodes.forEach((n) => {
        n.el!.setAttribute("cx", String(n.x)); n.el!.setAttribute("cy", String(n.y));
        const visible = n.shown || n === hovered;
        n.lab!.style.display = visible ? "block" : "none";
        if (visible) { n.lab!.style.left = `${view.x + n.x * view.k}px`; n.lab!.style.top = `${view.y + (n.y + radius(n)) * view.k + 4}px`; }
      });
    }
    const loop = () => { if (alpha > 0.002) tick(); draw(); frame = requestAnimationFrame(loop); };

    function select(id: string | null) {
      svg.classList.toggle("sel", !!id);
      const near = id ? neighbors[id] ?? new Set() : new Set<string>();
      nodes.forEach((n) => {
        const on = n.id === id, nb = near.has(n.id);
        n.el!.classList.toggle("on", on); n.el!.classList.toggle("near", nb);
        n.shown = on || nb; n.lab!.classList.toggle("near", nb);
      });
      links.forEach((l) => l.el!.classList.toggle("on", !!id && (l.s.id === id || l.t.id === id)));
    }
    selectRef.current = select;
    const setHover = (n: N | null) => { if (hovered) hovered.el!.classList.remove("hover"); hovered = n; if (n) n.el!.classList.add("hover"); };
    const nodeOf = (t: EventTarget | null) => { const id = (t as SVGElement)?.dataset?.id; return id ? byId[id] : null; };

    svg.addEventListener("wheel", (e) => {
      e.preventDefault();
      const k = Math.min(4, Math.max(0.2, view.k * Math.exp(-e.deltaY * 0.0015)));
      const p = local(e), w = toWorld(p);
      view.x = p.x - w.x * k; view.y = p.y - w.y * k; view.k = k; applyView();
    }, { passive: false });
    svg.addEventListener("pointerdown", (e) => {
      svg.setPointerCapture(e.pointerId); moved = false; start = { x: e.clientX, y: e.clientY };
      const n = nodeOf(e.target);
      if (n) { dragging = n; n.fixed = true; } else { panning = { x: e.clientX - view.x, y: e.clientY - view.y }; svg.classList.add("panning"); }
    });
    svg.addEventListener("pointermove", (e) => {
      if (start && Math.hypot(e.clientX - start.x, e.clientY - start.y) > 3) moved = true;
      if (dragging) { if (moved) { const w = toWorld(local(e)); dragging.x = w.x; dragging.y = w.y; alpha = Math.max(alpha, 0.3); } }
      else if (panning) { view.x = e.clientX - panning.x; view.y = e.clientY - panning.y; applyView(); }
      else { const n = nodeOf(e.target); if (n !== hovered) setHover(n); }
    });
    svg.addEventListener("pointerup", (e) => {
      if (dragging) { dragging.fixed = false; if (!moved) onSelectRef.current(dragging.id); }
      else if (panning && !moved) onSelectRef.current(null);
      dragging = panning = start = null; svg.classList.remove("panning"); setHover(nodeOf(e.target));
    });
    svg.addEventListener("pointerleave", () => { if (!dragging) setHover(null); });

    applyView(); loop();
    return () => cancelAnimationFrame(frame);
  }, [data]);

  useEffect(() => { selectRef.current(selected); }, [selected, data]);

  return <div ref={box} className="gv" />;
}
