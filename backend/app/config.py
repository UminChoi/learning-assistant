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
TASK_EFFORT = {"structure": "high", "items": "medium"}
TASK_MAX_TOKENS = {"structure": 32000, "items": 16000}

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
