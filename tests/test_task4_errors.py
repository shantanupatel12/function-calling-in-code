import json

import pytest

from fc.dispatch import execute


@pytest.mark.parametrize("name,args,kind", [
    ("delete_database", "{}", "unknown_tool"),
    ("get_weather", "{not json", "bad_arguments"),
    ("get_weather", None, "bad_arguments"),
    ("get_weather", "[]", "bad_arguments"),
    ("get_weather", '{"city":"Bhopal","unit":"kelvin"}', "bad_arguments"),
    ("calculate", '{"operation":"add","a":"1","b":2}', "bad_arguments"),
    ("calculate", '{"operation":"divide","a":1,"b":0}', "tool_exception"),
    ("get_order_status", '{"order_id":"Z9","detail":"full"}', "tool_exception"),
])
def test_error_is_structured_not_a_traceback(name, args, kind):
    outcome = execute(name, args)
    assert outcome["ok"] is False and outcome["error"]["type"] == kind
    assert "Traceback" not in json.dumps(outcome)


def test_success_case():
    assert execute("calculate", '{"operation":"multiply","a":12,"b":8}') == {
        "ok": True, "result": {"result": 96}}
