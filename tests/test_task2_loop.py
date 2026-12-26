import json

from fc.agent import Limits, run
from fc.standin import StandIn, text, tool_calls
from fc.trace import Trace

WEATHER = ("get_weather", '{"city":"Bhopal","unit":"c"}')


def go(script, question="hi", **limits):
    trace = Trace("t", "test")
    with StandIn(script) as server:
        answer = run(question, server.client, "stand-in", trace, Limits(backoff_s=0.01, **limits))
    return answer, trace, server


def events(trace):
    return [e["event"] for e in trace.events]


def test_loop_executes_tool_and_returns_answer():
    answer, _, server = go([tool_calls(WEATHER), text("24 C")])
    assert answer == "24 C"
    reply = server.requests[1]["messages"][-1]
    assert reply["role"] == "tool" and reply["tool_call_id"] == "call_0"
    assert json.loads(reply["content"])["result"]["temperature"] == 24


def test_step_limit():
    answer, trace, _ = go([tool_calls(WEATHER)] * 3, max_hops=3)
    assert answer == "Stopped: hop limit reached."
    assert "step_limit" in events(trace)


def test_retry_then_success():
    answer, trace, server = go([500, 429, text("ok")])
    assert answer == "ok" and len(server.requests) == 3
    assert [e["backoff_s"] for e in trace.events if e["event"] == "retry"] == [0.01, 0.02]


def test_timeout_fires_and_fails_gracefully():
    answer, trace, _ = go([("sleep", 0.6)] * 2, timeout_s=0.2, max_attempts=2)
    assert "APITimeoutError" in answer
    assert events(trace).count("timeout") == 2


def test_non_transient_error_is_not_retried():
    answer, trace, server = go([400])
    assert "BadRequestError" in answer and len(server.requests) == 1


def test_token_budget_refuses_before_calling():
    answer, trace, server = go([], token_budget=100)
    assert answer == "Rejected: token budget exceeded." and server.requests == []


def test_invalid_answers_are_quarantined():
    for bad in ("", "key sk-" + "a" * 30, "x" * 5000):
        answer, trace, _ = go([text(bad)])
        assert "withheld" in answer and "quarantined" in events(trace)


def test_empty_question_rejected():
    answer, _, server = go([], question="   ")
    assert answer.startswith("Rejected") and server.requests == []
