"""Tool implementations. Weather and orders are fixed sample data, not live services."""
from __future__ import annotations

import operator
from typing import Callable

WEATHER_C = {"bhopal": 24, "delhi": 19, "mumbai": 29}
ORDERS = {"A100": {"status": "shipped", "items": 3}, "A200": {"status": "processing", "items": 1}}
OPS = {"add": operator.add, "subtract": operator.sub,
       "multiply": operator.mul, "divide": operator.truediv}


def get_weather(city: str, unit: str) -> dict:
    celsius = WEATHER_C.get(city.strip().lower())
    if celsius is None:
        raise LookupError(f"no sample weather for city '{city}'")
    temp = celsius if unit == "c" else round(celsius * 9 / 5 + 32, 1)
    return {"city": city, "temperature": temp, "unit": unit}


def calculate(operation: str, a: float, b: float) -> dict:
    return {"result": OPS[operation](a, b)}


def get_order_status(order_id: str, detail: str) -> dict:
    order = ORDERS.get(order_id.strip().upper())
    if order is None:
        raise LookupError(f"order '{order_id}' not found")
    return dict(order) if detail == "full" else {"status": order["status"]}


IMPL: dict[str, Callable[..., dict]] = {
    "get_weather": get_weather, "calculate": calculate, "get_order_status": get_order_status}
