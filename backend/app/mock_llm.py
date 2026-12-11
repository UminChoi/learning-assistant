"""API 없이 파이프라인을 돌려 보기 위한 가짜 LLM.

context 로 받은 원문 구간만으로 그럴듯한 구조·항목을 만든다. 결과 품질은 의미 없고,
형식·검사·저장 흐름을 확인하는 용도다.
"""
from __future__ import annotations

import re

from .llm import LLMClient

_SENT = re.compile(r"(?<=[.!?。])\s+")


def _clean(text: str) -> str:
    return re.sub(r"^\s*#+\s*", "", text.strip().splitlines()[0]).strip()


class MockClient(LLMClient):
    name = "mock"
    model = "mock"

    def _complete_json(self, task, system, user, schema, context):
        usage = {"model": "mock", "input_tokens": len(system + user) // 2, "output_tokens": 200, "cost_usd": 0.0}
        if task == "structure":
            return self._structure(context["chunks"]), usage
        if task == "items":
            return self._items(context["chunks"]), usage
        handler = getattr(self, f"_t_{task}", None)
        if handler is None:
            raise ValueError(f"mock: 알 수 없는 작업 {task}")
        return handler(context), usage

    def _stream_text(self, task, system, messages, context, usage):
        usage.update({"model": "mock", "input_tokens": len(system) // 2, "output_tokens": 50, "cost_usd": 0.0})
        last = messages[-1]["content"] if messages else ""
        text = {"explain": "이 개념의 핵심은 다음과 같습니다. 첫째, 정의를 이해합니다. 둘째, 이유를 봅니다.",
                "chat": f"좋은 질문이에요. '{last[:20]}'에 대해 자료를 보면 이렇게 설명할 수 있어요.",
                "teach_student": "그러면 그게 왜 그런 건가요?"}.get(task, "응답")
        for i in range(0, len(text), 8):
            yield text[i:i + 8]

    # ── 검증 도구용 가짜 응답 (형식 확인용) ──
    @staticmethod
    def _t_rubrics(ctx):
        return {"rubrics": [{"item_id": i, "criteria": [f"{i}의 핵심 내용"]} for i in ctx["item_ids"]]}

    @staticmethod
    def _t_start_quiz(ctx):
        return {"questions": [{"item_id": it["id"], "prompt": f"다음 중 맞는 것은? ({it['id']})",
                               "choices": [it["statement"], "틀린 보기 1", "틀린 보기 2", "틀린 보기 3"],
                               "answer_index": 0, "explanation": "자료에 그렇게 나와 있다."} for it in ctx["items"]]}

    @staticmethod
    def _t_check_question(ctx):
        return {"prompt": f"{ctx['item']['statement'][:20]}…에 대해 설명해 보세요.",
                "hints": ["힌트 1", "힌트 2"], "model_answer": ctx["item"]["statement"]}

    @staticmethod
    def _t_grade_answer(ctx):
        ok = len(ctx["answer"].strip()) >= 10 and "모르" not in ctx["answer"]
        return {"outcome": "correct" if ok else "missing", "feedback": "잘 썼어요." if ok else "핵심이 빠졌어요."}

    @staticmethod
    def _t_recall_grade(ctx):
        ids = ctx["item_ids"]
        return {"results": [{"item_id": i, "outcome": "correct" if n < len(ids) / 2 else "missing", "note": ""}
                            for n, i in enumerate(ids)], "wrong_quotes": [], "comment": "절반을 떠올렸어요."}

    @staticmethod
    def _t_teach_grade(ctx):
        return {"results": [{"item_id": i, "outcome": "partial", "note": ""} for i in ctx["item_ids"]],
                "feedback": "이유를 조금 더 설명해 보세요."}

    @staticmethod
    def _t_apply_problem(ctx):
        questions = [
            {
                "prompt": "새로운 상황에서 이 개념을 적용할 때 가장 적절한 방법은?",
                "choices": ["핵심 원리를 적용한다", "무작위로 판단한다", "조건을 무시한다", "결과만 외운다"],
                "answer_index": 0,
                "explanation": "상황에 맞게 핵심 원리를 적용해야 합니다.",
            },
            {
                "prompt": "문제 해결 과정에서 가장 중요한 것은?",
                "choices": ["답만 확인한다", "조건과 원리를 함께 고려한다", "추측으로 해결한다", "문제를 생략한다"],
                "answer_index": 1,
                "explanation": "주어진 조건과 개념의 원리를 함께 고려해야 합니다.",
            },
        ]
        return {"multiple_choice": questions, "problem": "새로운 상황에서 이 개념을 적용해 보세요.", "item_ids": [it["id"] for it in ctx["items"]],
                "model_answer": "모범 풀이", "hints": ["힌트 1", "힌트 2"]}

    @staticmethod
    def _t_apply_grade(ctx):
        return {"results": [{"item_id": i, "outcome": "correct", "note": ""} for i in ctx["item_ids"]],
                "feedback": "잘 적용했어요."}

    @staticmethod
    def _structure(chunks: list[dict]) -> dict:
        # 구간 2개마다 개념 하나, 개념 3개마다 소주제 하나. 앞 개념을 선행으로 둔다.
        concepts, topics = [], []
        for i in range(0, len(chunks), 2):
            group = chunks[i:i + 2]
            n = len(concepts) + 1
            tk = f"t{(n - 1) // 3 + 1}"
            if not topics or topics[-1]["key"] != tk:
                topics.append({"key": tk, "title": f"소주제 {tk[1:]}: {_clean(group[0]['text'])[:20]}"})
            concepts.append({
                "key": f"k{n}", "topic_key": tk, "title": _clean(group[0]["text"])[:24] or f"개념 {n}",
                "summary": group[0]["text"][:80],
                "prerequisites": [f"k{n - 1}"] if n > 1 and n % 2 == 0 else [],
                "chunk_ids": [c["id"] for c in group],
            })
        return {"topics": topics, "concepts": concepts}

    @staticmethod
    def _items(chunks: list[dict]) -> dict:
        items = []
        for c in chunks:
            sentences = [s for s in _SENT.split(c["text"].replace("\n", " ")) if len(s.strip()) >= 10]
            for j, s in enumerate(sentences[:2]):
                quote = s.strip()[:60]
                items.append({"statement": f"{quote} — 를 설명할 수 있다", "kind": "definition" if j == 0 else "principle",
                              "core": j == 0, "chunk_id": c["id"], "quote": quote})
        if items:  # 근거 확인 실패 경로도 한 번 지나가게 한다
            items.append({"statement": "자료에 없는 주장", "kind": "application", "core": False,
                          "chunk_id": chunks[0]["id"], "quote": "원문에 없는 인용문입니다"})
        return {"items": items}
