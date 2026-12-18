// FastAPI 백엔드 호출. 타입은 backend/app/api.py · tools/*.py 의 view() 와 맞춘다.

export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

export type Outcome = "correct" | "partial" | "missing" | "wrong";
export type State = "mastered" | "confirming" | "weak" | "unconfirmed";

export interface Progress { core_items: number; core_mastered: number; concepts: number; concepts_mastered: number }
export interface Note {
  id: string; title: string; status: "preparing" | "ready" | "failed"; error: string | null;
  source_type: string; filename: string; created_at: string; updated_at: string;
  progress: Progress | null; pages?: number;
}
export interface ItemResult { item_id: string; outcome: Outcome; note?: string; statement?: string }

interface Base { id: string; concept_id: string | null; concept_title?: string | null; status: "open" | "done"; created_at: string }
export interface QuizQuestion { qid: string; item_id: string; concept_id: string; prompt: string; choices: string[]; answer_index?: number; explanation?: string }
export interface StartQuiz extends Base {
  kind: "start_quiz"; questions: QuizQuestion[];
  result: { answers: { qid: string; chosen: number; outcome: Outcome }[]; correct: number; total: number } | null;
}
export interface Lesson extends Base {
  kind: "lesson"; style: string; explanation: string; chat: { role: "user" | "assistant"; content: string }[];
  check: { item_id: string; prompt: string; hints: string[]; hints_left: number } | null;
  result: { answer: string; results: ItemResult[]; feedback: string; model_answer: string; aided: boolean } | null;
}
export interface Recall extends Base {
  kind: "recall"; item_count: number;
  result: { answer: string; results: ItemResult[]; wrong_quotes: { quote: string; correction: string }[]; comment: string; recalled: number; total: number } | null;
}
export interface Teach extends Base {
  kind: "teach"; history: { role: "user" | "assistant"; content: string }[]; follow_ups_left: number; can_reply: boolean;
  result: { results: ItemResult[]; feedback: string } | null;
}
export interface Apply extends Base {
  kind: "apply"; problem: string; hints: string[]; hints_left: number;
  result: { answer: string; results: ItemResult[]; feedback: string; model_answer: string; aided: boolean } | null;
}
export type Activity = StartQuiz | Lesson | Recall | Teach | Apply;
export type ToolKind = "lesson" | "recall" | "teach" | "apply";

export interface Recommendation { concept_id: string; concept_title: string; tool: ToolKind; label: string; minutes: number; reason: string }
export interface Feed {
  note: Note; map: { topics: number; concepts: number; core_items: number }; activities: Activity[];
  progress: Progress; concept_states: Record<string, State>; recommendations: Recommendation[];
}
export interface GraphData {
  topics: { id: string; title: string; order: number }[];
  concepts: { id: string; topic_id: string; title: string; order: number; summary: string; prerequisites: string[];
    state: State; core_total: number; core_mastered: number; core_weak: number }[];
  progress: Progress;
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(API + path, init);
  } catch {
    throw new Error("서버에 연결할 수 없어요. 백엔드(uvicorn)가 켜져 있는지 확인해 주세요.");
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new Error(body?.detail ?? `요청 실패 (${res.status})`);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

const json = (method: string, body?: unknown): RequestInit => ({
  method, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body),
});

export const api = {
  notes: () => call<Note[]>("/api/notes"),
  note: (id: string) => call<Note>(`/api/notes/${id}`),
  upload: (file: File, title: string) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("title", title);
    return call<Note>("/api/notes", { method: "POST", body: fd });
  },
  sample: () => call<Note>("/api/notes/sample", { method: "POST" }),
  remove: (id: string) => call<void>(`/api/notes/${id}`, { method: "DELETE" }),
  feed: (id: string) => call<Feed>(`/api/notes/${id}/feed`),
  graph: (id: string) => call<GraphData>(`/api/notes/${id}/graph`),
  startQuiz: (id: string) => call<StartQuiz>(`/api/notes/${id}/start-quiz`, json("POST")),
  newActivity: (id: string, kind: ToolKind, concept_id: string, style = "plain") =>
    call<Activity>(`/api/notes/${id}/activities`, json("POST", { kind, concept_id, style })),
  activity: (aid: string) => call<Activity>(`/api/activities/${aid}`),
  answer: (aid: string, body: { text?: string; answers?: Record<string, number> }) =>
    call<Activity>(`/api/activities/${aid}/answer`, json("POST", body)),
  hint: (aid: string) => call<Activity>(`/api/activities/${aid}/hint`, json("POST")),
  check: (aid: string) => call<Lesson>(`/api/activities/${aid}/check`, json("POST")),
  finish: (aid: string) => call<Teach>(`/api/activities/${aid}/finish`, json("POST")),
};

/** 글자 조각을 받는 대로 onText 로 넘긴다 (설명·대화·AI 학생). 끝나면 전체 글을 돌려준다. */
export async function stream(path: string, body: unknown, onText: (all: string) => void): Promise<string> {
  let res: Response;
  try {
    res = await fetch(API + path, json("POST", body));
  } catch {
    throw new Error("서버에 연결할 수 없어요.");
  }
  if (!res.ok || !res.body) {
    const err = await res.json().catch(() => null);
    throw new Error(err?.detail ?? `요청 실패 (${res.status})`);
  }
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let all = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    all += dec.decode(value, { stream: true });
    onText(all);
  }
  return all;
}

export const OUTCOME_LABEL: Record<Outcome, string> = { correct: "맞음", partial: "부분", missing: "빠짐", wrong: "틀림" };
export const STATE_LABEL: Record<State, string> = { mastered: "숙달", confirming: "확인 중", weak: "약점", unconfirmed: "아직 모름" };
export const TOOL_LABEL: Record<ToolKind, string> = {
  lesson: "설명 듣고 확인하기", recall: "백지에 떠올리기", teach: "AI 학생에게 설명하기", apply: "응용 문제 풀기",
};

export type ApplyMCQ = {
  prompt: string;
  choices: string[];
};

export type ApplyMCQResult = {
  prompt: string;
  selected_index: number;
  answer_index: number;
  correct: boolean;
  explanation: string;
};

export type ApplyExtended = Apply & {
  multiple_choice?: ApplyMCQ[];
  result: (NonNullable<Apply["result"]> & {
    mcq_results?: ApplyMCQResult[];
  }) | null;
};