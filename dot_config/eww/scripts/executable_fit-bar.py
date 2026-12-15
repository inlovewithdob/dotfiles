#!/usr/bin/env python3
"""Reopen the eww bar if it no longer spans its monitor.

eww sizes the bar window ("100%" wide) only when it opens, so after a change
of the monitor's scale, mode or rotation the bar keeps its old width.
Hyprland runs this script on monitor and config changes (hyprland.lua); it
does nothing while the bar fits or is not open.
"""

import fcntl
import json
import os
import subprocess
import time

LOCK = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "eww-fit-bar.lock")


def hyprctl(what):
    out = subprocess.run(["hyprctl", "-j", what], capture_output=True, text=True).stdout
    try:
        return json.loads(out)
    except ValueError:
        return None


def logical_width(monitor):
    width, height = monitor["width"], monitor["height"]
    if monitor.get("transform", 0) % 2:
        width = height
    return round(width / monitor["scale"])


def bar_fits():
    layers, monitors = hyprctl("layers"), hyprctl("monitors")
    if not isinstance(layers, dict) or not isinstance(monitors, list):
        return True
    widths = {m["name"]: logical_width(m) for m in monitors}
    for name, monitor in layers.items():
        for level in monitor.get("levels", {}).values():
            for layer in level:
                if layer.get("namespace") == "eww-bar" and name in widths:
                    if layer["w"] != widths[name]:
                        return False
    return True


def main():
    time.sleep(0.5)  # let the monitor change settle
    if not bar_fits():
        subprocess.run(["eww", "close", "bar"], capture_output=True)
        subprocess.run(["eww", "open", "bar"], capture_output=True)


if __name__ == "__main__":
    with open(LOCK, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        main()
