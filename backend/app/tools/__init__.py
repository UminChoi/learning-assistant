"""검증 도구 — 시작 문제 · 설명+대화/확인 문제 · 백지복습 · 선생님 모드 · 응용 문제.

각 도구는 서로를 import 하지 않는다. 공통 규칙은 common.py 에 있다.
"""
from __future__ import annotations

from . import apply, lesson, recall, start_quiz, teach

MODULES = {"start_quiz": start_quiz, "lesson": lesson, "recall": recall, "teach": teach, "apply": apply}


def view(activity: dict) -> dict:
    """활동 → 화면용 (정답·채점 기준을 빼고)."""
    return {"id": activity["id"], "kind": activity["kind"], "concept_id": activity["concept_id"],
            "status": activity["status"], "created_at": activity["created_at"],
            **MODULES[activity["kind"]].view(activity)}
