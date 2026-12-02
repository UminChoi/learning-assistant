"""지도의 상수와 LLM 응답 스키마 (구조화 출력용 JSON Schema)."""
from __future__ import annotations

KINDS = ["definition", "principle", "comparison", "procedure", "application"]
KIND_LABEL = {"definition": "정의·사실", "principle": "원리·이유", "comparison": "비교·구분",
              "procedure": "절차", "application": "적용·조건"}
# 항목 종류 → 숙달에 필요한 확인 방식 (코어설계_검증항목.md)
REQUIRED_MODE = {"definition": "recall", "principle": "explain", "comparison": "explain",
                 "procedure": "apply", "application": "apply"}

SCHEMA_VERSION = 1


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props,
            "required": required or list(props), "additionalProperties": False}


_STR = {"type": "string"}
_STR_LIST = {"type": "array", "items": _STR}

STRUCTURE_SCHEMA = _obj({
    "topics": {"type": "array", "items": _obj({"key": _STR, "title": _STR})},
    "concepts": {"type": "array", "items": _obj({
        "key": _STR, "topic_key": _STR, "title": _STR, "summary": _STR,
        "prerequisites": _STR_LIST, "chunk_ids": _STR_LIST,
    })},
})

ITEMS_SCHEMA = _obj({
    "items": {"type": "array", "items": _obj({
        "statement": _STR,
        "kind": {"type": "string", "enum": KINDS},
        "core": {"type": "boolean"},
        "chunk_id": _STR,
        "quote": _STR,
    })},
})
