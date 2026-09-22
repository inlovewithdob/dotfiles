"""Read the foreground Codex CLI's own rollout; never query account APIs."""

import json
import math
from pathlib import Path
import time


def process(pid):
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        name = Path(f"/proc/{pid}/comm").read_text().strip()
        return name, int(fields[2]), int(fields[5])  # name, pgrp, foreground pgrp
    except (OSError, ValueError, IndexError):
        return None


def foreground_codex(pane_pid):
    root = process(pane_pid)
    if root is None or root[2] <= 0:
        return None
    pending, seen, matches = [pane_pid], set(), []
    while pending and len(seen) < 4096:
        pid = pending.pop()
        if pid in seen:
            continue
        seen.add(pid)
        current = process(pid)
        if current and current[0] == "codex" and current[1] == root[2]:
            matches.append(pid)
        try:
            pending.extend(map(int, Path(f"/proc/{pid}/task/{pid}/children").read_text().split()))
        except (OSError, ValueError):
            continue
    return matches[0] if len(matches) == 1 else None


def rollout_path(pid):
    try:
        paths = set()
        for fd in Path(f"/proc/{pid}/fd").iterdir():
            try:
                path = fd.readlink()
                if path.name.startswith("rollout-") and path.suffix == ".jsonl" and "sessions" in path.parts:
                    paths.add(path)
            except OSError:
                continue
        return paths.pop() if len(paths) == 1 else None
    except OSError:
        return None


def token_events(path):
    """Newest complete events first; ignore a partially written final line."""
    try:
        with path.open("rb") as source:
            end = source.seek(0, 2)
            start = max(0, end - 4 * 1024 * 1024)
            source.seek(start)
            lines = source.read(end - start).split(b"\n")
            # The last element is either empty or an incomplete JSON record.
            lines.pop()
            if start:
                lines.pop(0)
            for line in reversed(lines):
                if b'"token_count"' not in line:
                    continue
                try:
                    event = json.loads(line)
                    payload = event.get("payload")
                    if event.get("type") == "event_msg" and isinstance(payload, dict) and payload.get("type") == "token_count":
                        yield payload
                except (ValueError, AttributeError):
                    continue
    except OSError:
        return


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def remaining_limits(limits, now):
    result = {300: None, 10080: None}
    for name in ("primary", "secondary"):
        window = limits.get(name)
        if not isinstance(window, dict):
            continue
        minutes, used, reset = (window.get(key) for key in ("window_minutes", "used_percent", "resets_at"))
        if number(minutes) and minutes in result and number(used) and 0 <= used <= 100:
            if not number(reset) or reset > now:
                result[minutes] = round(100 - used)
    return result[300], result[10080]


def remaining_context(info):
    usage = info.get("last_token_usage")
    window = info.get("model_context_window")
    used = usage.get("total_tokens") if isinstance(usage, dict) else None
    if number(window) and window > 0 and number(used) and used >= 0:
        return max(0, min(100, round(100 * (1 - used / window))))
    return None


def read_stats(pane_pid, command):
    if command != "codex":
        return None
    pid = foreground_codex(pane_pid)
    path = rollout_path(pid) if pid else None
    if path is None:
        return None, None, None
    limits = context = None
    for event in token_events(path):
        candidate = event.get("rate_limits")
        if limits is None and isinstance(candidate, dict) and candidate.get("limit_id") in (None, "codex"):
            limits = remaining_limits(candidate, time.time())
        info = event.get("info")
        if context is None and isinstance(info, dict):
            context = remaining_context(info)
        if limits is not None and context is not None:
            break
    return (*(limits or (None, None)), context)
