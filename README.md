# Function Calling in Code (Topic 4)

The model chooses a tool, Python validates and runs it, and the result goes back to the model.

## Setup (Python 3.10+)

```bash
pip install -r requirements.txt
cp .env.example .env      # add OPENAI_API_KEY
```

## Run each task

| Task | Command | Code |
|---|---|---|
| 1 Schemas | `python run.py task1` | `fc/schemas.py` |
| 2 Dispatch loop | `python run.py task2` | `fc/agent.py` |
| 3 Parallel calls | `python run.py task3` | `fc/dispatch.py` |
| 4 Error paths | `python run.py task4` | `fc/dispatch.py` |
| 5 Test suite | `python run.py task5` | `tests/` |
| Guardrails | `python run.py guardrails` | `fc/agent.py` |

Add `--offline` to tasks 1 to 3 to run without a key. Offline mode uses a scripted local server, **not a real model**.

**No terminal:** add `OPENAI_API_KEY` under Settings > Secrets and variables > Actions, then Actions > Run live evidence > Run workflow. Results are committed to `traces/live/`.

## Evidence

- `traces/offline/`: scripted traces, terminal output and guardrail logs
- `traces/live/`: real model traces (present only after a live run)
- `traces/pytest-output.txt`, `traces/secret-scan.txt`

## Measurements (offline, scripted; token counts are fixed by the stand-in)

| Task | Mode | Model calls | Tool calls | Tool success | Model latency ms | Tokens in/out | Est. USD |
|---|---|---|---|---|---|---|---|
| task1 | offline-scripted | 2 | 1 | 1/1 | 25 | 100/20 | - |
| task2 | offline-scripted | 3 | 2 | 2/2 | 6 | 150/30 | - |
| task3 | offline-scripted | 2 | 3 | 3/3 | 4 | 100/20 | - |
| task4 | fault-injection | 0 | 4 | 0/4 | 0 | 0/0 | - |

## Test output

```
============================= test session starts ==============================
platform linux -- Python 3.13.18, pytest-9.1.1, pluggy-1.6.0 -- /usr/local/bin/python3
rootdir: /home/claude/function-calling
configfile: pytest.ini
testpaths: tests
plugins: platformdirs-4.13.5, anyio-4.15.1
collecting ... collected 23 items

tests/test_task1_schemas.py::test_three_strict_schemas_with_required_and_enum PASSED [  4%]
tests/test_task1_schemas.py::test_schema_rejects_invalid_arguments[args0] PASSED [  8%]
tests/test_task1_schemas.py::test_schema_rejects_invalid_arguments[args1] PASSED [ 13%]
tests/test_task1_schemas.py::test_schema_rejects_invalid_arguments[args2] PASSED [ 17%]
tests/test_task2_loop.py::test_loop_executes_tool_and_returns_answer PASSED [ 21%]
tests/test_task2_loop.py::test_step_limit PASSED                         [ 26%]
tests/test_task2_loop.py::test_retry_then_success PASSED                 [ 30%]
tests/test_task2_loop.py::test_timeout_fires_and_fails_gracefully PASSED [ 34%]
tests/test_task2_loop.py::test_non_transient_error_is_not_retried PASSED [ 39%]
tests/test_task2_loop.py::test_token_budget_refuses_before_calling PASSED [ 43%]
tests/test_task2_loop.py::test_invalid_answers_are_quarantined PASSED    [ 47%]
tests/test_task2_loop.py::test_empty_question_rejected PASSED            [ 52%]
tests/test_task3_parallel.py::test_all_calls_answered_in_order PASSED    [ 56%]
tests/test_task3_parallel.py::test_one_failure_does_not_stop_the_others PASSED [ 60%]
tests/test_task4_errors.py::test_error_is_structured_not_a_traceback[delete_database-{}-unknown_tool] PASSED [ 65%]
tests/test_task4_errors.py::test_error_is_structured_not_a_traceback[get_weather-{not json-bad_arguments] PASSED [ 69%]
tests/test_task4_errors.py::test_error_is_structured_not_a_traceback[get_weather-None-bad_arguments] PASSED [ 73%]
tests/test_task4_errors.py::test_error_is_structured_not_a_traceback[get_weather-[]-bad_arguments] PASSED [ 78%]
tests/test_task4_errors.py::test_error_is_structured_not_a_traceback[get_weather-{"city":"Bhopal","unit":"kelvin"}-bad_arguments] PASSED [ 82%]
tests/test_task4_errors.py::test_error_is_structured_not_a_traceback[calculate-{"operation":"add","a":"1","b":2}-bad_arguments] PASSED [ 86%]
tests/test_task4_errors.py::test_error_is_structured_not_a_traceback[calculate-{"operation":"divide","a":1,"b":0}-tool_exception] PASSED [ 91%]
tests/test_task4_errors.py::test_error_is_structured_not_a_traceback[get_order_status-{"order_id":"Z9","detail":"full"}-tool_exception] PASSED [ 95%]
tests/test_task4_errors.py::test_success_case PASSED                     [100%]

============================== 23 passed in 6.26s ==============================
```

## Reflection

I built function calling as a small, controlled system rather than a single API example. The model can only request a tool; my code decides whether that request is safe to run. Three tools are described with strict JSON Schemas that require every field, forbid extra fields and restrict choices with enums. I still validate arguments locally with jsonschema, because a provider may not enforce strict mode and a model can invent a tool name or send broken JSON.

The dispatch loop sends the conversation to the model, runs every requested call, appends one tool message for each call id and repeats until the model answers in text. Several calls in one message run concurrently while replies keep their original order, so one failing call does not block the others.

The main design decision was to treat errors as data. Unknown tools, bad arguments and tool exceptions all return the same small structure with a type and a message. The model can read it and try to recover, and the user never sees a traceback.

Guardrails limit the damage when something goes wrong: a hop limit stops endless loops, each request has a timeout, transient failures retry with exponential backoff, an estimated token budget refuses oversized requests, and empty, truncated or secret-like answers are quarantined.

Testing uses a local stand-in server that returns scripted replies. This makes timeouts and server errors repeatable and costs nothing, but it cannot show how a real model chooses tools. Live behaviour needs a separate run with an API key, stored in traces/live.

Limitations include sample data instead of real services, a rough token estimate, and no timeout around slow tool functions. Next I would add tool timeouts, a larger set of prompts to measure how often the model picks the correct tool, and checks that compare the final answer with the tool results.

## Not done

The stretch task (joining this to the Topic 1 agent loop) is not included.
