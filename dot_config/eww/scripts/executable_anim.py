#!/usr/bin/env python3
"""Animation driver for the bar's panels (eww cannot interpolate values).

Keeps a small state tree and emits it as one JSON line per frame (~60 fps)
while something is moving:

  {"bt": {"p": 0..1, "c": 0..1}, ...one per panel in panels.json...,
   "m": {"x": px, "y": px, "w": px, "h": px, "a": 0..1, "b": 0..1, "v": 0|1}}

  p  panel open progress (scale + opacity of the whole panel)
  c  opacity of the panel content (the background stays)
  m  the "morph" plate that slides between two panels: rectangle x y w h,
     opacity a of the old and b of the new panel's content, v of the plate

Commands come through a FIFO in $XDG_RUNTIME_DIR, one per line, several
per line separated by ";":

  set KEY VALUE                              e.g. set bt.p 0
  tween KEY VALUE SECONDS [EASING] [DELAY]   e.g. tween m.b 1 0.2 inout 0.1

EASING: out (cubic, default), outquint, in (cubic), inout (cubic), linear.
"""

import json
import os
import select
import time

FIFO = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "eww-panel-anim")
PANELS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "panels.json")
FRAME = 1 / 60


def panel_names():
    try:
        with open(PANELS) as f:
            return list(json.load(f))
    except (OSError, ValueError):
        return []


state = {name: {"p": 0.0, "c": 1.0} for name in panel_names()}
state["m"] = {"x": 0.0, "y": 0.0, "w": 0.0, "h": 0.0, "a": 1.0, "b": 0.0, "v": 0.0}
tweens = {}  # (group, field) -> (start, target, begin, duration, easing)

EASINGS = {
    "out": lambda t: 1 - (1 - t) ** 3,
    "outquint": lambda t: 1 - (1 - t) ** 5,
    "in": lambda t: t ** 3,
    "linear": lambda t: t,
    "inout": lambda t: 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2,
}


def emit():
    print(json.dumps({g: {k: round(v, 3) for k, v in f.items()} for g, f in state.items()}),
          flush=True)


def apply(command):
    parts = command.split()
    if len(parts) < 3 or "." not in parts[1]:
        return
    group, field = parts[1].split(".", 1)
    if group not in state or field not in state[group]:
        return
    try:
        value = float(parts[2])
        if parts[0] == "set":
            tweens.pop((group, field), None)
            state[group][field] = value
        elif parts[0] == "tween" and len(parts) >= 4:
            easing = EASINGS.get(parts[4] if len(parts) > 4 else "out", EASINGS["out"])
            delay = float(parts[5]) if len(parts) > 5 else 0.0
            # the start value is taken when the tween actually begins
            tweens[(group, field)] = (None, value, time.monotonic() + delay,
                                      max(float(parts[3]), 0.001), easing)
    except ValueError:
        pass


def step():
    now = time.monotonic()
    for key, (start, target, begin, duration, easing) in list(tweens.items()):
        if now < begin:
            continue
        if start is None:
            start = state[key[0]][key[1]]
            tweens[key] = (start, target, begin, duration, easing)
        t = min(1.0, (now - begin) / duration)
        state[key[0]][key[1]] = start + (target - start) * easing(t)
        if t >= 1.0:
            del tweens[key]


def main():
    if not os.path.exists(FIFO):
        os.mkfifo(FIFO)
    # O_RDWR keeps the FIFO open even when no writer is connected.
    fd = os.open(FIFO, os.O_RDWR | os.O_NONBLOCK)
    emit()
    buffer = b""
    while True:
        ready, _, _ = select.select([fd], [], [], FRAME if tweens else None)
        changed = False
        if ready:
            buffer += os.read(fd, 4096)
            *lines, buffer = buffer.split(b"\n")
            for line in lines:
                for command in line.decode(errors="ignore").split(";"):
                    apply(command.strip())
                    changed = True
        if tweens:
            step()
            changed = True
        if changed:
            emit()


if __name__ == "__main__":
    main()
