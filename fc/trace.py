"""Structured trace of every model call, tool call and guardrail event."""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("fc")
KEY_PATTERN = re.compile(r"(sk-[A-Za-z0-9_-]{16,}|AIza[A-Za-z0-9_-]{20,})")


def redact(text: str) -> str:
    return KEY_PATTERN.sub("[REDACTED]", text)


class Trace:
    def __init__(self, name: str, mode: str) -> None:
        self.name, self.mode, self.events = name, mode, []

    def add(self, event: str, **data) -> None:
        record = {"time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                  "event": event, **data}
        self.events.append(record)
        log.info("%s %s", event, redact(json.dumps(data, default=str))[:400])

    def save(self, folder: Path) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{self.name}.json"
        body = {"name": self.name, "mode": self.mode, "events": self.events}
        path.write_text(redact(json.dumps(body, indent=2, default=str)), encoding="utf-8")
        return path
