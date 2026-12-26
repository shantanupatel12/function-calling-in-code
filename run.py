"""One command per task:  python run.py task1|task2|task3|task4|task5|guardrails|all [--offline]"""
from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
from pathlib import Path

from openai import OpenAI

from fc.agent import Limits, run
from fc.dispatch import execute
from fc.schemas import TOOLS
from fc.standin import StandIn, text, tool_calls
from fc.trace import Trace

PROMPTS = {
    "task1": "What is the weather in Bhopal in celsius?",
    "task2": "Check order A100, then multiply its number of items by 250.",
    "task3": "At the same time: weather in Delhi (c), weather in Mumbai (f), and 12 times 8.",
}
WEATHER = ("get_weather", '{"city":"Bhopal","unit":"c"}')
SCRIPTS = {
    "task1": [tool_calls(WEATHER), text("Bhopal is 24 C (sample data).")],
    "task2": [tool_calls(("get_order_status", '{"order_id":"A100","detail":"full"}')),
              tool_calls(("calculate", '{"operation":"multiply","a":3,"b":250}')),
              text("Order A100 has 3 items; 3 x 250 = 750.")],
    "task3": [tool_calls(("get_weather", '{"city":"Delhi","unit":"c"}'),
                         ("get_weather", '{"city":"Mumbai","unit":"f"}'),
                         ("calculate", '{"operation":"multiply","a":12,"b":8}')),
              text("Delhi 19 C, Mumbai 84.2 F, 12 x 8 = 96.")],
}
BAD_CALLS = [("delete_database", "{}"), ("get_weather", '{"city":"Bhopal","unit":"kelvin"}'),
             ("get_weather", "{not json"), ("calculate", '{"operation":"divide","a":1,"b":0}')]


def load_env() -> None:
    env = Path(".env")
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.strip().partition("=")
            if sep and value and not key.startswith("#"):
                os.environ.setdefault(key, value.strip().strip("\"'"))


def live_client() -> OpenAI:
    if not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("OPENAI_API_KEY is not set. Add it to .env, or use --offline.")
    return OpenAI(base_url=os.environ.get("OPENAI_BASE_URL") or None, max_retries=0)


def ask(task: str, offline: bool, folder: Path) -> Trace:
    trace = Trace(task, "offline-scripted" if offline else "live")
    if offline:
        with StandIn(SCRIPTS[task]) as server:
            answer = run(PROMPTS[task], server.client, "stand-in", trace)
    else:
        answer = run(PROMPTS[task], live_client(), os.environ.get("MODEL") or "gpt-4o-mini", trace)
    print(f"\n[{task}] ANSWER: {answer}\n[{task}] trace: {trace.save(folder)}\n")
    return trace


def task4(offline: bool, folder: Path) -> Trace:
    """Error paths are injected directly, so they are deterministic in both modes."""
    trace = Trace("task4", "fault-injection")
    for name, args in BAD_CALLS:
        outcome = execute(name, args)
        trace.add("tool_call", name=name, arguments=args, outcome=outcome)
        print(f"{name} {args}\n  -> {json.dumps(outcome)}")
    trace.save(folder)
    return trace


def guardrails(folder: Path) -> list[Trace]:
    """Trigger each control with the local stand-in server."""
    fast = Limits(timeout_s=0.5, backoff_s=0.1)
    cases = {
        "step_limit": ([tool_calls(WEATHER)] * 2, Limits(max_hops=2)),
        "timeout": ([("sleep", 1.0)] * 3, fast),
        "retry": ([500, 429, text("Recovered after retries.")], fast),
        "token_budget": ([], Limits(token_budget=100)),
        "quarantine": ([text("")], Limits()),
    }
    traces = []
    for name, (script, limits) in cases.items():
        trace = Trace(name, "offline-scripted")
        with StandIn(script) as server:
            print(f"\n[{name}] {run('Guardrail check', server.client, 'stand-in', trace, limits)}")
        trace.save(folder / "guardrails")
        traces.append(trace)
    return traces


def metrics(traces: list[Trace], folder: Path) -> None:
    rows = ["| Task | Mode | Model calls | Tool calls | Tool success | Model latency ms "
            "| Tokens in/out | Est. USD |", "|---|---|---|---|---|---|---|---|"]
    price_in = float(os.environ.get("PRICE_IN_PER_M") or 0.15)
    price_out = float(os.environ.get("PRICE_OUT_PER_M") or 0.60)
    for t in traces:
        models = [e for e in t.events if e["event"] == "model_call"]
        tools = [e for e in t.events if e["event"] == "tool_call"]
        tin, tout = (sum(e[k] for e in models) for k in ("input_tokens", "output_tokens"))
        ok = sum(e["outcome"]["ok"] for e in tools)
        rate = f"{ok}/{len(tools)}" if tools else "-"
        cost = f"{(tin * price_in + tout * price_out) / 1e6:.6f}" if t.mode == "live" else "-"
        rows.append(f"| {t.name} | {t.mode} | {len(models)} | {len(tools)} | {rate} | "
                    f"{sum(e['latency_ms'] for e in models)} | {tin}/{tout} | {cost} |")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "metrics.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print("\n" + "\n".join(rows))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=["task1", "task2", "task3", "task4", "task5",
                                         "guardrails", "all"])
    parser.add_argument("--offline", action="store_true", help="use the scripted stand-in")
    args = parser.parse_args()
    load_env()
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    logging.getLogger("fc").setLevel(logging.INFO)
    folder = Path("traces") / ("offline" if args.offline else "live")

    if args.task == "task5":
        return subprocess.call([sys.executable, "-m", "pytest", "-v"])
    if args.task == "guardrails":
        guardrails(folder)
        return 0
    if args.task == "task1":
        print(json.dumps(TOOLS, indent=2))
    if args.task == "task4":
        metrics([task4(args.offline, folder)], folder)
        return 0
    names = list(PROMPTS) if args.task == "all" else [args.task]
    traces = [ask(n, args.offline, folder) for n in names]
    if args.task == "all":
        traces.append(task4(args.offline, folder))
        guardrails(folder)
    metrics(traces, folder)
    failed = any(e["event"] in ("api_failed", "quarantined", "step_limit")
                 for t in traces for e in t.events)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
