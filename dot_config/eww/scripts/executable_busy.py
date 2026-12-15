#!/usr/bin/env python3
"""Rows of the panels that are busy with a slow action (pairing,
connecting, ...): eww variable `busy`, {key: label}, e.g.
{"bt-AA:BB:CC:DD:EE:FF": "Pairing…", "wifi-1a2b3c4d5e6f": "Connecting…"}.
A busy row shows a spinner and the label instead of its buttons.

Imported by bt-action.py and net.py; from a shell:
  busy.py set KEY LABEL
  busy.py clear KEY

The keys are kept in $XDG_RUNTIME_DIR (with a lock: actions run in
parallel); an entry older than STALE seconds is dropped, so a crashed
action does not leave its row spinning.
"""

import fcntl
import json
import os
import subprocess
import sys
import time

RUNTIME = os.environ.get("XDG_RUNTIME_DIR", "/tmp")
STATE = os.path.join(RUNTIME, "eww-busy.json")
STALE = 120  # seconds; the slowest action (pairing) gives up after 60


def _change(key, label):
    with open(STATE + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            with open(STATE) as f:
                entries = json.load(f)
        except (OSError, ValueError):
            entries = {}
        now = time.time()
        entries = {k: v for k, v in entries.items() if now - v[1] < STALE}
        if label:
            entries[key] = [label, now]
        else:
            entries.pop(key, None)
        with open(STATE + ".tmp", "w") as f:
            json.dump(entries, f)
        os.replace(STATE + ".tmp", STATE)
        shown = {k: v[0] for k, v in entries.items()}
        subprocess.run(["eww", "update", "busy=" + json.dumps(shown, ensure_ascii=False)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)


def mark(key, label):
    _change(key, label)


def clear(key):
    _change(key, "")


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 3 and args[0] == "set":
        mark(args[1], args[2])
    elif len(args) == 2 and args[0] == "clear":
        clear(args[1])
    else:
        sys.exit(f"usage: {sys.argv[0]} set KEY LABEL | clear KEY")
