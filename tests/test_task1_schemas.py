import pytest
from jsonschema import Draft202012Validator

from fc.schemas import SCHEMAS, TOOLS


def test_three_strict_schemas_with_required_and_enum():
    assert len(TOOLS) == 3
    for tool in TOOLS:
        params = tool["function"]["parameters"]
        Draft202012Validator.check_schema(params)
        assert tool["function"]["strict"] is True
        assert params["additionalProperties"] is False
        assert set(params["required"]) == set(params["properties"])
        assert any("enum" in p for p in params["properties"].values())


@pytest.mark.parametrize("args", [{"city": "Bhopal"}, {"city": "Bhopal", "unit": "k"},
                                  {"city": "Bhopal", "unit": "c", "extra": 1}])
def test_schema_rejects_invalid_arguments(args):
    assert not Draft202012Validator(SCHEMAS["get_weather"]).is_valid(args)
