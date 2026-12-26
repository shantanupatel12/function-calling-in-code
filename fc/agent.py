"""Task 2: the dispatch loop, with step limit, timeout, retry, token budget and validation."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass

import openai

from fc.dispatch import dispatch_all
from fc.schemas import TOOLS
from fc.trace import KEY_PATTERN, Trace

TRANSIENT = (openai.APITimeoutError, openai.APIConnectionError,
             openai.RateLimitError, openai.InternalServerError)


@dataclass
class Limits:
    max_hops: int = 5
    timeout_s: float = 30.0
    max_attempts: int = 3
    backoff_s: float = 1.0
    token_budget: int = 8000
    max_output_tokens: int = 500
    max_answer_chars: int = 4000


def estimate_tokens(messages: list) -> int:
    """Rough estimate (about 4 characters per token), used only to refuse oversize requests."""
    return len(json.dumps([messages, TOOLS], default=str)) // 4


def call_model(client, model: str, messages: list, limits: Limits, trace: Trace):
    for attempt in range(1, limits.max_attempts + 1):
        start = time.perf_counter()
        try:
            response = client.chat.completions.create(
                model=model, messages=messages, tools=TOOLS,
                max_tokens=limits.max_output_tokens, timeout=limits.timeout_s)
        except TRANSIENT as exc:
            kind = "timeout" if isinstance(exc, openai.APITimeoutError) else "transient_error"
            trace.add(kind, attempt=attempt, error=type(exc).__name__,
                      latency_ms=round((time.perf_counter() - start) * 1000))
            if attempt == limits.max_attempts:
                raise
            delay = limits.backoff_s * 2 ** (attempt - 1)
            trace.add("retry", next_attempt=attempt + 1, backoff_s=delay)
            time.sleep(delay)
            continue
        usage = response.usage
        choice = response.choices[0]
        trace.add("model_call", attempt=attempt, model=model,
                  latency_ms=round((time.perf_counter() - start) * 1000),
                  input_tokens=usage.prompt_tokens if usage else 0,
                  output_tokens=usage.completion_tokens if usage else 0,
                  finish_reason=choice.finish_reason,
                  tool_calls=[c.function.name for c in choice.message.tool_calls or []])
        return response


def validate_answer(text: str | None, finish_reason: str, limits: Limits) -> str | None:
    """Return the reason an answer must be quarantined, or None if it may be shown."""
    if not text or not text.strip():
        return "empty answer"
    if finish_reason == "length":
        return "answer was cut off"
    if len(text) > limits.max_answer_chars:
        return "answer too long"
    if KEY_PATTERN.search(text):
        return "answer contains something that looks like a secret"
    return None


def run(user: str, client, model: str, trace: Trace, limits: Limits | None = None) -> str:
    limits = limits or Limits()
    if not user or not user.strip():
        return "Rejected: the question is empty."
    messages: list = [{"role": "user", "content": user}]
    used = 0
    trace.add("user", content=user)
    for hop in range(1, limits.max_hops + 1):
        needed = estimate_tokens(messages) + limits.max_output_tokens
        if used + needed > limits.token_budget:
            trace.add("budget_rejected", used=used, needed=needed, budget=limits.token_budget)
            return "Rejected: token budget exceeded."
        try:
            response = call_model(client, model, messages, limits, trace)
        except openai.APIError as exc:
            trace.add("api_failed", error=type(exc).__name__, message=str(exc)[:300])
            return f"The model service failed ({type(exc).__name__}). Please try again."
        usage = response.usage
        used += usage.total_tokens if usage else needed
        choice = response.choices[0]
        message = choice.message
        if not message.tool_calls:
            reason = validate_answer(message.content, choice.finish_reason, limits)
            if reason:
                trace.add("quarantined", reason=reason, raw=(message.content or "")[:500])
                return "The model's answer failed validation and was withheld."
            trace.add("final_answer", hop=hop, content=message.content)
            return message.content
        messages.append(message.model_dump(exclude_none=True))
        messages.extend(dispatch_all(message.tool_calls, trace))
    trace.add("step_limit", max_hops=limits.max_hops)
    return "Stopped: hop limit reached."
