# v2 백엔드 — 자료 → 학습 지도

> 기준 문서: [../지도설계.md](../지도설계.md) (§8 결정), [../코어설계_검증항목.md](../코어설계_검증항목.md)
> 범위: 자료를 넣으면 지도(그래프)를 만드는 단계까지. 화면·학습 기록·출제는 아직 없다.

## 흐름

```
자료(txt·md·pdf)
 ① 원문 구간 나누기 ── 코드. 문단 경계, 최대 800자, 쪽을 넘지 않음
 ② 구조 ────────────── LLM 1회. 자료 전체 → 소주제·개념·개념 선행 관계·근거 구간
 ③ 검증 항목 ───────── LLM 개념마다 1회 (동시 4개). 그 개념의 구간만 보냄
 ④ 검사 ────────────── 코드. 인용을 원문에서 찾아 확인 · 순환 선행 제거 · 없는 id 제거
                        · 종류 → 확인 방식 · 근거 없는 구간 · 크기 기준 경고
 → data/notes/<노트 id>/ graph.json · preview.html · report.md
```

- LLM은 Claude(`claude-opus-5-5`)를 구조화 출력(JSON 스키마 강제)으로 부른다. 구조는 effort `high`, 항목은 `medium`.
- 거절 시 서버 측 대체 모델(`fallbacks: "default"`)을 켜 두었다.
- `rubric`(채점 기준)은 여기서 만들지 않는다. 항목을 처음 출제할 때 만든다.
- 선행 관계는 개념 단위만 둔다.
- `preview.html`은 개념까지만 보여 준다. 항목은 `report.md`에서 검토한다.
- 그래프를 다시 그리려면 `python -m app render <graph.json 경로>` — 그 graph.json 옆에 다시 쓴다.

## 실행

```powershell
cd prototype_v2\backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env      # ANTHROPIC_API_KEY 채우기
```

```powershell
# 구간 나누기만 (호출 없음)
.venv\Scripts\python -m app chunks samples\운영체제_프로세스와_스레드.md
# 가짜 LLM으로 흐름 확인 (비용 없음)
.venv\Scripts\python -m app build samples\운영체제_프로세스와_스레드.md --provider mock
# 실제 Claude — 호출 전에 추정 비용을 보여 주고 확인을 받는다
.venv\Scripts\python -m app build 내자료.pdf
# 미리보기·보고서만 다시 만들기
.venv\Scripts\python -m app render <노트 id>
# 테스트
.venv\Scripts\python -m pytest -q
```

모든 LLM 호출은 `data/llm_calls.jsonl`에 토큰 수·추정 비용과 함께 남는다.
`data/`, `.env`, `.venv/`는 `prototype_v2/.gitignore`로 git에서 제외된다.

## 샘플 지도

API 키 없이 결과를 보려면 `samples/maps/운영체제_프로세스와_스레드/`를 연다.
`samples/운영체제_프로세스와_스레드.md`를 실제 Claude(`claude-opus-5-5`)로 만든 지도다 (2026-12-02, 28초, 약 $0.21).

| 파일 | 내용 |
|---|---|
| `graph.json` | 지도 데이터. 이후 단계(출제·학습 기록) 개발의 입력으로 쓴다 |
| `preview.html` | 브라우저로 열면 개념 그래프가 보인다 (옵시디언식: 끌기·스크롤 확대·클릭 시 이웃 강조) |
| `report.md` | 개념별 검증 항목·원문 인용·검사 결과 |

알려진 문제: 핵심 항목이 지나치게 많고(37개 중 35개), 다른 항목과 겹치거나 종류가 어긋난 항목이 있다. 프롬프트 조정 예정.

## 파일

| 파일 | 역할 |
|---|---|
| `app/ingest.py` | 자료 읽기, 원문 구간 나누기 |
| `app/llm.py` | Claude 연결, 호출 기록·비용. `mock_llm.py`는 API 없이 흐름 확인용 |
| `app/prompts/structure.md`, `items.md` | 프롬프트 (`===USER===` 위는 system) |
| `app/graph/schema.py` | 항목 종류·확인 방식, LLM 응답 스키마 |
| `app/graph/generate.py` | ①~④ 파이프라인 |
| `app/graph/check.py` | 코드 검사 |
| `app/graph/store.py`, `render.py` | 저장, 미리보기·보고서 |
| `app/graph/graph_view.html` | 그래프 뷰 템플릿 — 원 노드, 장력 엔진, 호버 시 제목, 끌기·이동·확대, 클릭 시 이웃 강조. 외부 라이브러리 없음 |
| `app/cli.py` | 명령줄 도구 |

## graph.json 형식

```jsonc
{
  "note":     {"id", "title", "source_type", "pages", "structure_version", "created_at", "model"},
  "chunks":   [{"id": "c1", "order", "page", "text"}],
  "topics":   [{"id": "t1", "title", "order"}],
  "concepts": [{"id": "n1", "topic_id", "title", "order", "summary", "prerequisites": ["n…"], "chunk_ids": ["c…"]}],
  "items":    [{"id": "n1.1", "concept_id", "statement", "kind", "required_mode", "core",
                "source": {"chunk_id", "quote", "verified"}, "retired": false}],
  "checks":   {"stats", "uncovered_chunks", "failed_concepts", "warnings"},
  "usage":    {"calls", "input_tokens", "output_tokens", "cost_usd"}
}
```

## 아직 안 한 것
- 근거 없는 구간을 다시 LLM에 보내 항목을 채우는 단계 (지금은 보고서에 목록만)
- 주제만으로 시작하기(AI가 자료 생성), PPTX 입력
- 지도 다시 만들 때 기존 항목 id 이어 쓰기
