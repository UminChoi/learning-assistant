"""경로·환경 변수·가격표."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # backend/
DATA_DIR = Path(os.environ.get("APP_DATA_DIR", ROOT / "data"))
PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"

# 원문 구간 길이 (지도설계 §7: 300~800자)
CHUNK_MIN = 300
CHUNK_MAX = 800

# 작업별 사고 깊이. 구조는 자료 전체를 보고 판단하므로 깊게, 항목은 개념 하나씩이라 보통.
TASK_EFFORT = {
    "structure": "high", "items": "medium",
    "rubrics": "low", "start_quiz": "medium", "check_question": "medium", "grade_answer": "low",
    "explain": "medium", "chat": "low", "recall_grade": "low",
    "teach_student": "low", "teach_grade": "low", "apply_problem": "medium", "apply_grade": "low",
}
TASK_MAX_TOKENS = {"structure": 32000}

# 항목 숙달 판정 규칙 (코어설계_검증항목.md §4). 검증하며 조정한다.
RULES = {
    "mastery_successes": 2,      # 필요한 확인 방식으로 도움 없이 성공한 횟수
    "mastery_gap_minutes": 30,   # 그 성공들 사이 최소 간격 (다른 수업)
    "weak_streak": 2,            # 연속 실패(빠뜨림·틀림) 횟수 → 약점
}

# 1M 토큰당 달러 (입력, 출력). 비용 기록용 추정치.
PRICES = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
}
DEFAULT_MODEL = "claude-opus-5-5"


def load_env(path: Path = ROOT / ".env") -> None:
    """backend/.env 의 KEY=VALUE 를 환경 변수로 읽는다. 이미 있는 값과 빈 값은 건드리지 않는다."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        if value:
            os.environ.setdefault(key.strip(), value)
