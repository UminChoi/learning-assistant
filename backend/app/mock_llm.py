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
        raise ValueError(f"mock: 알 수 없는 작업 {task}")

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
