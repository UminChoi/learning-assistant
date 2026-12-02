"""LLM 연결.

모든 호출은 complete_json(task, system, user, schema, context) 하나로 한다.
- schema: 응답 JSON 스키마. 실제 API는 구조화 출력(output_config.format)으로 이 형식을 강제한다.
- context: 프롬프트에 넣은 원본 값. 실제 API는 쓰지 않고 mock만 쓴다.
모든 호출은 data/llm_calls.jsonl 에 토큰·추정 비용과 함께 기록한다.
"""
from __future__ import annotations

import json
import os
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Iterator
from datetime import datetime, timezone

from . import config


class LLMError(RuntimeError):
    pass


_log_lock = threading.Lock()


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    price = config.PRICES.get(model)
    if not price:
        return None
    return round(input_tokens / 1e6 * price[0] + output_tokens / 1e6 * price[1], 5)


class LLMClient(ABC):
    name = "base"
    model = ""

    def __init__(self) -> None:
        self.calls: list[dict] = []       # 이 클라이언트로 한 호출 기록 (CLI 요약용)

    def complete_json(self, task: str, system: str, user: str, schema: dict,
                      context: dict | None = None) -> dict:
        start = time.perf_counter()
        usage: dict = {}
        error = ""
        try:
            data, usage = self._complete_json(task, system, user, schema, context or {})
            return data
        except Exception as e:  # noqa: BLE001 - 기록 후 그대로 전달
            error = str(e)[:300]
            raise
        finally:
            self._log(task, time.perf_counter() - start, len(system) + len(user), usage, error)

    @abstractmethod
    def _complete_json(self, task: str, system: str, user: str, schema: dict,
                       context: dict) -> tuple[dict, dict]:
        """(응답 JSON, 사용량 dict) 를 돌려준다."""

    def stream_text(self, task: str, system: str, messages: list[dict],
                    context: dict | None = None) -> Iterator[str]:
        """여러 턴 대화의 다음 답변을 글자 조각으로 돌려준다 (설명·대화·AI 학생)."""
        start = time.perf_counter()
        usage: dict = {}
        error = ""
        try:
            yield from self._stream_text(task, system, messages, context or {}, usage)
        except Exception as e:  # noqa: BLE001
            error = str(e)[:300]
            raise
        finally:
            chars = len(system) + sum(len(str(m.get("content", ""))) for m in messages)
            self._log(task, time.perf_counter() - start, chars, usage, error)

    def _stream_text(self, task: str, system: str, messages: list[dict], context: dict,
                     usage: dict) -> Iterator[str]:
        """글자 조각을 내보내고, 끝나면 usage dict 를 채운다."""
        raise NotImplementedError(f"{self.name}: 스트리밍 미지원")

    def _log(self, task: str, seconds: float, prompt_chars: int, usage: dict, error: str) -> None:
        record = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "provider": self.name, "model": usage.get("model", self.model), "task": task,
            "seconds": round(seconds, 2), "prompt_chars": prompt_chars, "ok": not error, "error": error,
            "input_tokens": usage.get("input_tokens", 0), "output_tokens": usage.get("output_tokens", 0),
            "cost_usd": usage.get("cost_usd"),
        }
        with _log_lock:
            self.calls.append(record)
            try:
                config.DATA_DIR.mkdir(parents=True, exist_ok=True)
                with (config.DATA_DIR / "llm_calls.jsonl").open("a", encoding="utf-8") as f:
                    f.write(json.dumps(record, ensure_ascii=False) + "\n")
            except OSError:
                pass

    def usage_summary(self) -> dict:
        costs = [c["cost_usd"] for c in self.calls if c.get("cost_usd") is not None]
        return {
            "calls": len(self.calls),
            "failed": sum(1 for c in self.calls if not c["ok"]),
            "input_tokens": sum(c["input_tokens"] for c in self.calls),
            "output_tokens": sum(c["output_tokens"] for c in self.calls),
            "cost_usd": round(sum(costs), 4) if costs else None,
            "seconds_total": round(sum(c["seconds"] for c in self.calls), 1),
        }


# ── Claude ─────────────────────────────────────────────────

# 안전 분류기가 거절하면 서버가 같은 요청을 대체 모델로 다시 실행한다. 지원 모델에서만 켠다.
_FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1"}
_FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicClient(LLMClient):
    name = "anthropic"

    def __init__(self, model: str | None = None):
        super().__init__()
        try:
            import anthropic
        except ImportError as e:
            raise LLMError("pip install anthropic 이 필요합니다.") from e
        self.model = model or os.environ.get("LLM_MODEL") or config.DEFAULT_MODEL
        # 인증은 SDK가 ANTHROPIC_API_KEY → ANTHROPIC_AUTH_TOKEN → `ant auth login` 프로필 순으로 찾는다.
        self._client = anthropic.Anthropic()

    def _complete_json(self, task, system, user, schema, context):
        kwargs: dict = {}
        if self.model in _FALLBACK_MODELS:
            kwargs = {"betas": [_FALLBACK_BETA], "fallbacks": "default"}
        # 출력이 길 수 있어 스트리밍으로 받는다 (HTTP 타임아웃 방지). 사고는 항상 켜져 있고 깊이는 effort 로 조절.
        with self._client.beta.messages.stream(
            model=self.model,
            max_tokens=config.TASK_MAX_TOKENS.get(task, 16000),
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config={
                "effort": config.TASK_EFFORT.get(task, "medium"),
                "format": {"type": "json_schema", "schema": schema},
            },
            **kwargs,
        ) as stream:
            resp = stream.get_final_message()

        usage = {"model": resp.model, "input_tokens": resp.usage.input_tokens,
                 "output_tokens": resp.usage.output_tokens}
        usage["cost_usd"] = estimate_cost(resp.model, usage["input_tokens"], usage["output_tokens"])
        if resp.stop_reason == "refusal":
            category = getattr(resp.stop_details, "category", None) if resp.stop_details else None
            raise LLMError(f"모델이 요청을 거절했습니다 (분류: {category}).")
        if resp.stop_reason == "max_tokens":
            raise LLMError(f"응답이 max_tokens 에서 잘렸습니다 ({task}).")
        text = "".join(b.text for b in resp.content if b.type == "text")
        try:
            return json.loads(text), usage
        except json.JSONDecodeError as e:
            raise LLMError(f"JSON을 해석할 수 없습니다: {text[:200]}") from e


    def _stream_text(self, task, system, messages, context, usage):
        kwargs: dict = {}
        if self.model in _FALLBACK_MODELS:
            kwargs = {"betas": [_FALLBACK_BETA], "fallbacks": "default"}
        with self._client.beta.messages.stream(
            model=self.model,
            max_tokens=config.TASK_MAX_TOKENS.get(task, 16000),
            system=system,
            messages=messages,
            output_config={"effort": config.TASK_EFFORT.get(task, "medium")},
            **kwargs,
        ) as stream:
            for text in stream.text_stream:
                yield text
            resp = stream.get_final_message()
        usage.update({"model": resp.model, "input_tokens": resp.usage.input_tokens,
                      "output_tokens": resp.usage.output_tokens})
        usage["cost_usd"] = estimate_cost(resp.model, usage["input_tokens"], usage["output_tokens"])
        if resp.stop_reason == "refusal":
            raise LLMError("모델이 요청을 거절했습니다.")


def make_client(provider: str | None = None, model: str | None = None) -> LLMClient:
    provider = (provider or os.environ.get("LLM_PROVIDER") or "anthropic").lower()
    if provider == "mock":
        from .mock_llm import MockClient
        return MockClient()
    if provider == "anthropic":
        return AnthropicClient(model)
    raise LLMError(f"알 수 없는 LLM_PROVIDER: {provider} (anthropic | mock)")
