"""Local stand-in server with scripted replies, for tests and fault injection.

It is NOT a language model. Traces made with it are labelled mode=offline-scripted.
"""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from openai import OpenAI


def tool_calls(*calls: tuple[str, str]) -> dict:
    return {"role": "assistant", "content": None, "tool_calls": [
        {"id": f"call_{i}", "type": "function", "function": {"name": n, "arguments": a}}
        for i, (n, a) in enumerate(calls)]}


def text(content: str) -> dict:
    return {"role": "assistant", "content": content}


class StandIn:
    """Script items: a message dict, an int HTTP status, or ("sleep", seconds)."""

    def __init__(self, script: list) -> None:
        self.script, self.requests = list(script), []

    def __enter__(self) -> "StandIn":
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                pass

            def do_POST(self) -> None:
                size = int(self.headers["Content-Length"])
                owner.requests.append(json.loads(self.rfile.read(size)))
                item = owner.script.pop(0) if owner.script else 400
                status, body = 200, {}
                if isinstance(item, tuple):
                    time.sleep(item[1])
                    return
                if isinstance(item, int):
                    status, body = item, {"error": {"message": "injected failure"}}
                else:
                    body = {"id": "x", "object": "chat.completion", "created": 0,
                            "model": "stand-in", "choices": [{
                                "index": 0, "message": item,
                                "finish_reason": "tool_calls" if item.get("tool_calls") else "stop"}],
                            "usage": {"prompt_tokens": 50, "completion_tokens": 10,
                                      "total_tokens": 60}}
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{self.server.server_address[1]}/v1"
        # trust_env=False keeps system proxies away from this local address
        from openai import DefaultHttpxClient
        self.client = OpenAI(api_key="offline", base_url=url, max_retries=0,
                             http_client=DefaultHttpxClient(trust_env=False))
        return self

    def __exit__(self, *exc) -> None:
        self.server.shutdown()
        self.server.server_close()
