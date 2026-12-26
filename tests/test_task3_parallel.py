import json

from fc.agent import run
from fc.standin import StandIn, text, tool_calls
from fc.trace import Trace


def parallel(*calls):
    with StandIn([tool_calls(*calls), text("done")]) as server:
        answer = run("go", server.client, "stand-in", Trace("t", "test"))
    replies = [m for m in server.requests[1]["messages"] if m["role"] == "tool"]
    return answer, replies


def test_all_calls_answered_in_order():
    add = ("calculate", '{"operation":"add","a":1,"b":2}')
    weather = ("get_weather", '{"city":"Delhi","unit":"c"}')
    answer, replies = parallel(add, weather)
    assert answer == "done"
    assert [r["tool_call_id"] for r in replies] == ["call_0", "call_1"]
    assert all(json.loads(r["content"])["ok"] for r in replies)


def test_one_failure_does_not_stop_the_others():
    answer, replies = parallel(("nope", "{}"), ("calculate", '{"operation":"add","a":1,"b":2}'))
    assert answer == "done"
    assert [json.loads(r["content"])["ok"] for r in replies] == [False, True]
