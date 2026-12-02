# v2 백엔드 — 자료 → 학습 지도 → 검증 도구

> 기준 문서: [../지도설계.md](../지도설계.md) (§8 결정), [../코어설계_검증항목.md](../코어설계_검증항목.md)
> 범위: 자료 업로드 → 지도(그래프) 생성, 학습 기록(SQLite), 검증 도구 5가지(시작 퀴즈·설명+대화/확인 문제·백지복습·선생님 모드·응용 문제)와 이를 여는 HTTP API. 화면은 `../frontend`.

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

## API 서버

```powershell
cd prototype_v2\backend
.venv\Scripts\python -m uvicorn app.api:app --reload --port 8000
# 비용 없이 화면을 시험할 때 (가짜 LLM, 따로 둔 데이터 폴더)
$env:LLM_PROVIDER='mock'; $env:APP_DATA_DIR="$env:TEMP\lv2_mockdata"; .venv\Scripts\python -m uvicorn app.api:app --port 8000
```

- 이미 설정된 환경 변수가 `.env`보다 우선한다. `GET /api/health`가 지금 쓰는 provider를 알려 준다.
- 데이터: `data/app.db`(노트·활동·시도·채점 기준), `data/notes/<id>/`(원본 자료·graph.json).
- "샘플 지도로 만들기"(`POST /api/notes/sample`)는 `samples/maps/`의 지도를 복사한다. LLM 호출 없음.

| 메서드·경로 | 하는 일 |
|---|---|
| `GET /api/notes` · `POST /api/notes` (multipart: file, title) | 노트 목록 · 자료 올리기(pdf·txt·md, 20MB). 지도는 백그라운드에서 만들고 status가 preparing → ready/failed |
| `POST /api/notes/sample` | 샘플 지도로 노트 만들기 |
| `GET` · `DELETE /api/notes/{id}` | 노트 하나 · 지우기 |
| `GET /api/notes/{id}/graph` | 그래프 뷰용 개념(상태 포함, 항목 문장 없음) |
| `GET /api/notes/{id}/feed` | 학습 노트 피드: 활동 목록, 진행도, 개념 상태, 추천 3개 |
| `POST /api/notes/{id}/start-quiz` | 시작 퀴즈 (있으면 그것을 돌려줌) |
| `POST /api/notes/{id}/activities` `{kind, concept_id, style?}` | 도구 시작: `lesson` · `recall` · `teach` · `apply` |
| `GET /api/activities/{aid}` | 활동 하나 |
| `POST …/answer` `{text}` 또는 `{answers}` | 답 제출·채점 (퀴즈·확인 문제·백지복습·응용) |
| `POST …/hint` · `…/check` · `…/finish` | 힌트 · 확인 문제 만들기 · 선생님 모드 평가 |
| `POST …/explain` · `…/chat {message}` · `…/reply {message}` | 스트리밍 텍스트: 설명 · 질문 답변 · AI 학생 응답 |

오류: 잘못된 요청 400, LLM 실패 502.

### 학습 상태 규칙 (`app/learner.py`, 값은 `config.RULES`)
- 시도는 항목마다 쌓기만 한다 (`attempts`). 상태는 매번 계산한다.
- 약점: 마지막 2번이 빠짐·틀림. 숙달: 요구 방식 이상으로 도움 없이 2번 맞힘, 그 사이 30분 이상, 마지막이 맞음.
- 개념 상태는 핵심 항목으로 정한다. 추천은 약점 → 확인 중 → 아직 모름 순, 선행 개념이 약점이면 건너뛴다.
- 채점 기준(rubric)은 항목을 처음 출제할 때 만들어 저장한다.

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
| `app/prompts/*.md` | 프롬프트 (`===USER===` 위는 system, `{이름}` 자리 채움) |
| `app/graph/schema.py` | 항목 종류·확인 방식, LLM 응답 스키마 |
| `app/graph/generate.py` | ①~④ 파이프라인 |
| `app/graph/check.py` | 코드 검사 |
| `app/graph/store.py`, `render.py` | 저장, 미리보기·보고서 |
| `app/graph/graph_view.html` | 그래프 뷰 템플릿 — 원 노드, 장력 엔진, 호버 시 제목, 끌기·이동·확대, 클릭 시 이웃 강조. 외부 라이브러리 없음 |
| `app/api.py` | FastAPI 서버 |
| `app/db.py`, `app/learner.py` | SQLite 저장, 항목·개념 상태와 추천 |
| `app/notes.py` | 업로드·지도 만들기(백그라운드)·샘플 노트 |
| `app/tools/` | 검증 도구: `start_quiz` · `lesson` · `recall` · `teach` · `apply`, 공통 `common.py` |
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
- 복습 일정(간격 반복), 사용자 계정
- 근거 없는 구간을 다시 LLM에 보내 항목을 채우는 단계 (지금은 보고서에 목록만)
- 주제만으로 시작하기(AI가 자료 생성), PPTX 입력
- 지도 다시 만들 때 기존 항목 id 이어 쓰기
