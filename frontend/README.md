# v2 프론트엔드 — 학습 노트 화면

Next.js 16 (App Router, TypeScript). 백엔드는 `../backend`의 FastAPI 서버.

> 이 Next.js는 학습 데이터와 API가 다를 수 있다. 코드를 고치기 전에 `node_modules/next/dist/docs/`를 확인한다 (AGENTS.md).

## 실행

```powershell
cd prototype_v2\frontend
npm install
copy .env.example .env.local   # NEXT_PUBLIC_API_URL (기본 http://127.0.0.1:8000)
npm run dev                    # http://localhost:3000
```

백엔드를 먼저 띄운다 (`../backend/README.md`의 "API 서버"). 비용 없이 보려면 백엔드를 `LLM_PROVIDER=mock`으로 띄우고 "샘플 지도로 만들기"를 쓴다.

## 화면

| 경로 | 내용 |
|---|---|
| `/` | 내 노트: 목록·검색, 자료 올리기, 샘플 노트, 준비 중이면 3초마다 갱신 |
| `/notes/[id]` | **학습 노트** 탭: 시작 퀴즈 → 학습 지도 요약 → 다음에 할 일(추천 3개) → 활동 카드 → 다시 추천 …<br>**그래프 뷰** 탭: 개념 그래프(색 = 상태), 개념을 누르면 옆 패널에서 요약·선행 관계·도구 시작 |

## 파일

| 파일 | 역할 |
|---|---|
| `src/lib/api.ts` | 타입, API 호출, 스트리밍(`stream`), 표시용 이름 |
| `src/app/page.tsx`, `src/app/notes/[id]/page.tsx` | 위 두 화면 |
| `src/components/StartQuizCard.tsx` | ① 시작 퀴즈 (객관식, 다 풀고 정답 공개) |
| `src/components/LessonCard.tsx` | ② 설명(스트리밍) + 질문 + 확인 문제·힌트 |
| `src/components/RecallCard.tsx` | ③ 백지복습 |
| `src/components/TeachCard.tsx` | ④ 선생님 모드 (AI 학생의 꼬리 질문 2번 + 마무리, 평가) |
| `src/components/ApplyCard.tsx` | ⑤ 응용 문제 (단계별 힌트) |
| `src/components/GraphView.tsx` | 옵시디언식 그래프 뷰 (`backend/app/graph/graph_view.html`의 React 판) |
| `src/components/common.tsx` | 카드 틀, 항목별 결과, 힌트, `useAction` |
