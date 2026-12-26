"""Tasks 3 and 4: safe execution with structured errors, and parallel calls."""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor

from jsonschema import Draft202012Validator

from fc.schemas import SCHEMAS
from fc.tools import IMPL
from fc.trace import Trace


def error(kind: str, message: str) -> dict:
    return {"ok": False, "error": {"type": kind, "message": message[:300]}}


def execute(name: str, raw_arguments: str) -> dict:
    """Run one tool call. Always returns a dict and never raises for model mistakes."""
    if name not in IMPL:
        return error("unknown_tool", f"'{name}' does not exist. Available: {sorted(IMPL)}")
    try:
        args = json.loads(raw_arguments)
    except (json.JSONDecodeError, TypeError) as exc:
        return error("bad_arguments", f"arguments are not valid JSON: {exc}")
    problems = sorted(Draft202012Validator(SCHEMAS[name]).iter_errors(args), key=str)
    if problems:
        return error("bad_arguments", "; ".join(p.message for p in problems))
    try:
        return {"ok": True, "result": IMPL[name](**args)}
    except Exception as exc:  # deliberate: any tool failure goes back to the model
        return error("tool_exception", f"{type(exc).__name__}: {exc}")


def _timed(call, trace: Trace) -> dict:
    start = time.perf_counter()
    outcome = execute(call.function.name, call.function.arguments)
    trace.add("tool_call", id=call.id, name=call.function.name,
              arguments=call.function.arguments, outcome=outcome,
              latency_ms=round((time.perf_counter() - start) * 1000, 2))
    return {"role": "tool", "tool_call_id": call.id, "content": json.dumps(outcome)}


def dispatch_all(tool_calls: list, trace: Trace) -> list[dict]:
    """Run all calls from one assistant message concurrently, keeping their order."""
    with ThreadPoolExecutor(max_workers=min(8, len(tool_calls))) as pool:
        return list(pool.map(lambda c: _timed(c, trace), tool_calls))
