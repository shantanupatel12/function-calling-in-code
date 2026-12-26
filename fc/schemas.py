"""Task 1: three strict JSON Schema tool definitions."""
from __future__ import annotations


def _tool(name: str, description: str, properties: dict) -> dict:
    """Strict mode: every property is required and no extra keys are allowed."""
    return {"type": "function", "function": {
        "name": name, "description": description, "strict": True,
        "parameters": {"type": "object", "properties": properties,
                       "required": list(properties), "additionalProperties": False}}}


TOOLS: list[dict] = [
    _tool("get_weather", "Sample current weather for a city.", {
        "city": {"type": "string", "description": "City name"},
        "unit": {"type": "string", "enum": ["c", "f"]}}),
    _tool("calculate", "Do one arithmetic operation on two numbers.", {
        "operation": {"type": "string", "enum": ["add", "subtract", "multiply", "divide"]},
        "a": {"type": "number"}, "b": {"type": "number"}}),
    _tool("get_order_status", "Look up an order by its ID, for example A100.", {
        "order_id": {"type": "string"},
        "detail": {"type": "string", "enum": ["summary", "full"]}}),
]

SCHEMAS: dict[str, dict] = {t["function"]["name"]: t["function"]["parameters"] for t in TOOLS}
