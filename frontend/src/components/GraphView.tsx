"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { GraphData, State } from "@/lib/api";

const COLORS: Record<State, {
  bg: string;
  border: string;
  text: string;
}> = {
  mastered: {
    bg: "#DCE8FF",
    border: "#7299F5",
    text: "#315BC4"
  },
  confirming: {
    bg: "#FFF3C9",
    border: "#E4C45D",
    text: "#8B7026"
  },
  weak: {
    bg: "#FFE5DB",
    border: "#E8A18A",
    text: "#A3543C"
  },
  unconfirmed: {
    bg: "#FFFFFF",
    border: "#CCD8EB",
    text: "#526683"
  }
};

export function GraphView({
  data,
  selected,
  onSelect
}: {
  data: GraphData;
  selected: string | null;
  onSelect: (id: string | null) => void;
}) {
  const [stateFilter, setStateFilter] = useState<State | "all">("all");

  const filters: { value: State | "all"; label: string }[] = [
    { value: "all", label: "전체" },
    { value: "mastered", label: "숙달 완료" },
    { value: "confirming", label: "확인 중" },
    { value: "weak", label: "복습 필요" },
    { value: "unconfirmed", label: "미확인" }
  ];

  const [showLinks, setShowLinks] = useState(true);
  // 화면(캔버스) 상태: 끌어서 이동, 휠로 확대/축소. 스크롤바 없이 캔버스 안에서만 움직인다.
  const [view, setView] = useState({ x: 0, y: 0, k: 1 });
  const canvasRef = useRef<HTMLDivElement>(null);
  const sizeRef = useRef({ w: 0, h: 0 });
  const touchedRef = useRef(false);   // 사용자가 움직였으면 창 크기가 바뀌어도 다시 맞추지 않는다
  const movedRef = useRef(false);     // 끌기 직후의 클릭은 선택으로 치지 않는다
  const [panning, setPanning] = useState(false);

  const layout = useMemo(() => {
    const concepts = data.concepts;
    const ids = new Set(concepts.map(c => c.id));

    const levels: Record<string, number> =
      Object.fromEntries(concepts.map(c => [c.id, 0]));

    for (let i = 0; i < concepts.length; i++) {
      let changed = false;

      concepts.forEach(c => {
        const parents = c.prerequisites.filter(
          p => ids.has(p)
        );

        if (parents.length) {
          const level = Math.min(
            concepts.length - 1,
            Math.max(...parents.map(p => levels[p])) + 1
          );

          if (level > levels[c.id]) {
            levels[c.id] = level;
            changed = true;
          }
        }
      });

      if (!changed) break;
    }

    const groups: Record<number, typeof concepts> = {};

    concepts.forEach(c => {
      const level = levels[c.id];
      (groups[level] ??= []).push(c);
    });

    const maxCount = Math.max(
      1,
      ...Object.values(groups).map(g => g.length)
    );

    const height = Math.max(650, maxCount * 90 + 100);

    const nodes = Object.entries(groups).flatMap(
      ([level, items]) =>
        items.map((c, i) => ({
          ...c,
          x: 300 + Number(level) * 280,
          y: height / 2 +
            (i - (items.length - 1) / 2) * 90
        }))
    );

    const byId = Object.fromEntries(
      nodes.map(n => [n.id, n])
    );

    const links = nodes.flatMap(n =>
      n.prerequisites
        .filter(p => byId[p])
        .map(p => ({
          source: byId[p],
          target: n
        }))
    );

    const width = Math.max(
      1000,
      ...nodes.map(n => n.x + 180)
    );

    return { nodes, links, width, height };
  }, [data]);

  const MIN_K = 0.2, MAX_K = 2.5;
  const clampK = (k: number) => Math.min(MAX_K, Math.max(MIN_K, k));

  // 지도 전체가 캔버스에 들어오게 맞춘다
  const fit = useCallback(() => {
    const { w, h } = sizeRef.current;
    if (!w || !h) return;
    const k = clampK(Math.min((w - 48) / layout.width, (h - 48) / layout.height, 1.2));
    setView({ k, x: (w - layout.width * k) / 2, y: (h - layout.height * k) / 2 });
  }, [layout.width, layout.height]);

  // 캔버스 크기를 따라가고, 처음과 지도가 바뀔 때 화면에 맞춘다
  useEffect(() => {
    const el = canvasRef.current;
    if (!el) return;
    touchedRef.current = false;
    const ro = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      sizeRef.current = { w: width, h: height };
      if (!touchedRef.current) fit();
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [fit]);

  // 커서 위치를 중심으로 확대/축소 (페이지 스크롤을 막으려고 passive: false)
  const zoomAt = useCallback((factor: number, px?: number, py?: number) => {
    touchedRef.current = true;
    setView(v => {
      const k = clampK(v.k * factor);
      const cx = px ?? sizeRef.current.w / 2, cy = py ?? sizeRef.current.h / 2;
      return { k, x: cx - (cx - v.x) * (k / v.k), y: cy - (cy - v.y) * (k / v.k) };
    });
  }, []);
  useEffect(() => {
    const el = canvasRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const r = el.getBoundingClientRect();
      zoomAt(Math.exp(-e.deltaY * 0.0015), e.clientX - r.left, e.clientY - r.top);
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [zoomAt]);

  // 빈 곳이든 노드 위든 끌면 지도 전체가 움직인다. 3px 넘게 움직이면 클릭이 아니다.
  function onPointerDown(e: React.PointerEvent) {
    if (e.button !== 0) return;
    const sx = e.clientX, sy = e.clientY, start = view;
    movedRef.current = false;
    const move = (ev: PointerEvent) => {
      const dx = ev.clientX - sx, dy = ev.clientY - sy;
      if (!movedRef.current && Math.hypot(dx, dy) < 3) return;
      if (!movedRef.current) { movedRef.current = true; touchedRef.current = true; setPanning(true); }
      setView({ ...start, x: start.x + dx, y: start.y + dy });
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      setPanning(false);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  }

  const mastered = data.concepts.filter(
    c => c.state === "mastered"
  ).length;

  return (
    <div style={{
      width: "100%",
      height: "100%",
      minHeight: 0,
      display: "flex",
      flexDirection: "column",
      background: "#F5F8FF",
      borderRadius: 20,
      overflow: "hidden"
    }}>

      <div style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        flexWrap: "wrap",
        gap: 12,
        padding: "18px 24px",
        background: "#FFFFFF",
        borderBottom: "1px solid #E1E9F8"
      }}>
        <div>
          <strong style={{
            fontSize: 18,
            color: "#315BC4"
          }}>
            나의 지식 지도
          </strong>

          <div style={{
            fontSize: 12,
            color: "#8494B0",
            marginTop: 4
          }}>
            {mastered} / {data.concepts.length} 개념 숙달
          </div>
        </div>

        <div style={{
          display: "flex",
          alignItems: "center",
          gap: 8
        }}>
          <button
            className="btn sm"
            onClick={() => setShowLinks(v => !v)}
          >
            {showLinks ? "연결선 숨기기" : "연결선 보기"}
          </button>

          <button
            className="btn sm"
            aria-label="축소"
            onClick={() => zoomAt(1 / 1.2)}
          >
            −
          </button>

          <button
            className="btn sm"
            title="화면에 맞추기"
            onClick={() => { touchedRef.current = false; fit(); }}
          >
            {Math.round(view.k * 100)}%
          </button>

          <button
            className="btn sm"
            aria-label="확대"
            onClick={() => zoomAt(1.2)}
          >
            +
          </button>
        </div>
      </div>

      <div style={{
        display: "flex",
        flexWrap: "wrap",
        gap: 8,
        padding: "12px 24px",
        background: "#FFFFFF",
        borderBottom: "1px solid #E1E9F8"
      }}>
        {filters.map(f => {
          const active = stateFilter === f.value;
          const color = f.value === "all"
            ? { bg: "#E8EFFF", border: "#7299F5", text: "#315BC4" }
            : COLORS[f.value];

          const count = data.concepts.filter(
            c => f.value === "all" || c.state === f.value
          ).length;

          return (
            <button
              key={f.value}
              type="button"
              aria-pressed={active}
              onClick={() => setStateFilter(f.value)}
              style={{
                padding: "7px 14px",
                borderRadius: 20,
                border: `1.5px solid ${active ? color.border : "#DDE5F5"}`,
                background: active ? color.bg : "#FFFFFF",
                color: color.text,
                fontSize: 12,
                fontWeight: active ? 700 : 500,
                cursor: "pointer"
              }}
            >
              {f.label} {count}
            </button>
          );
        })}
      </div>

      <div
        ref={canvasRef}
        onPointerDown={onPointerDown}
        style={{
          flex: 1,
          minHeight: 0,
          position: "relative",
          overflow: "hidden",
          touchAction: "none",
          userSelect: "none",
          cursor: panning ? "grabbing" : "grab",
          backgroundImage:
            "radial-gradient(#D9E4FA 1px, transparent 1px)",
          backgroundSize: `${22 * view.k}px ${22 * view.k}px`,
          backgroundPosition: `${view.x}px ${view.y}px`
        }}
      >
        <svg
          width="100%"
          height="100%"
          style={{ display: "block", position: "absolute", inset: 0 }}
          onClick={() => { if (!movedRef.current) onSelect(null); }}
        >
          <g transform={`translate(${view.x},${view.y}) scale(${view.k})`}>
          <defs>
            <marker
              id="map-arrow"
              markerWidth="8"
              markerHeight="8"
              refX="7"
              refY="4"
              orient="auto"
            >
              <path
                d="M0 0 L8 4 L0 8 Z"
                fill="#9BB9E8"
              />
            </marker>
          </defs>

          {layout.nodes
            .filter(n => !n.prerequisites.some(
              p => layout.nodes.some(v => v.id === p)
            ))
            .map(n => (
              <path
                key={`root-${n.id}`}
                d={`M190 ${layout.height / 2}
                    C230 ${layout.height / 2},
                    170 ${n.y},
                    ${n.x - 100} ${n.y}`}
                stroke="#C0D4F5"
                strokeWidth="2"
                fill="none"
              />
            ))}

          {showLinks && layout.links.map(
            ({ source, target }, i) => {
              const active =
                selected === source.id ||
                selected === target.id;

              const middle = (source.x + target.x) / 2;

              return (
                <path
                  key={i}
                  d={`M${source.x + 100} ${source.y}
                      C${middle} ${source.y},
                      ${middle} ${target.y},
                      ${target.x - 100} ${target.y}`}
                  fill="none"
                  stroke={active ? "#4F7DF3" : "#AFC8ED"}
                  strokeWidth={active ? 3 : 1.6}
                  strokeDasharray={active ? undefined : "5 4"}
                  markerEnd="url(#map-arrow)"
                />
              );
            }
          )}

          <g transform={`translate(110,${layout.height / 2})`}>
            <rect
              x="-80" y="-24"
              width="160" height="56"
              rx="16" fill="#315BC4"
            />
            <rect
              x="-80" y="-30"
              width="160" height="56"
              rx="16" fill="#4F7DF3"
            />
            <text
              textAnchor="middle"
              y="3"
              fill="white"
              fontSize="15"
              fontWeight="700"
            >
              나의 학습 주제
            </text>
          </g>

          {layout.nodes.map(n => {
            const color = COLORS[n.state];
            const active = selected === n.id;

            return (
              <g
                key={n.id}
                transform={`translate(${n.x},${n.y})`}
                onClick={e => {
                  e.stopPropagation();
                  if (!movedRef.current) onSelect(n.id);
                }}
                style={{
                  cursor: "pointer",
                  opacity: stateFilter === "all" || stateFilter === n.state ? 1 : 0.15,
                  transition: "opacity 0.2s ease"
                }}
              >
                <title>{n.title}</title>

                <rect
                  x="-100" y="-25"
                  width="200" height="60"
                  rx="16"
                  fill={color.border}
                  opacity=".7"
                />

                <rect
                  x="-100" y="-30"
                  width="200" height="60"
                  rx="16"
                  fill={color.bg}
                  stroke={active ? "#4F7DF3" : color.border}
                  strokeWidth={active ? 3 : 1.5}
                />

                <circle
                  cx="-83"
                  cy="0"
                  r="5"
                  fill={color.border}
                />

                <foreignObject
                  x="-70" y="-24"
                  width="160" height="48"
                >
                  <div style={{
                    width: "100%",
                    height: "100%",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    textAlign: "center",
                    fontSize: 12,
                    lineHeight: 1.4,
                    fontWeight: 700,
                    color: color.text,
                    overflow: "hidden"
                  }}>
                    {n.state === "mastered" ? "✓ " : ""}
                    {n.title}
                  </div>
                </foreignObject>
              </g>
            );
          })}
          </g>
        </svg>
      </div>
    </div>
  );
}