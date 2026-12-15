#!/usr/bin/env python3
"""Open, close and switch the bar's panels.

  panel.py NAME    toggle panel NAME (from panels.json); with another panel
                   open, the plate slides over to the new one and its content
                   fades in there
  panel.py close   close the open panel (Hyprland calls this on a click or Esc
                   outside the panel, see hyprland.lua)

Panels are listed in ~/.config/eww/panels.json (how to add one: panels.yuck).
Each opens as the eww window "panel-window" with --id panel-NAME, placed under its
bar icon. Animation values are tweened by scripts/anim.py (commands through a
FIFO).

eww kills a command started from a click after ~200 ms, and a switch takes
about half a second, so the script runs detached: the bar starts it with
setsid and EWW_PANEL_DETACHED=1, otherwise it re-runs itself detached. Runs
are serialized with a lock, so quick repeated clicks play one after another.
"""

import fcntl
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME = os.environ.get("XDG_RUNTIME_DIR", "/tmp")
FIFO = os.path.join(RUNTIME, "eww-panel-anim")
LOCK = os.path.join(RUNTIME, "eww-panel.lock")
SIZES = os.path.join(RUNTIME, "eww-panel-sizes.json")  # last panel window sizes
BAR_HEIGHT = 38     # bar window height (eww.yuck); the morph plate and panels.yuck use it too
GAP = 8            # .panel-frame top padding: gap between bar and panel
EDGE = 10          # least gap to the screen edge: Hyprland's gaps_out, as windows have
DEFAULT_WIDTH = 376  # guess for a panel never opened before

with open(os.path.join(HERE, "..", "panels.json")) as f:
    PANELS = json.load(f)

# Durations in seconds.
OPEN, CLOSE = 0.26, 0.16   # zoom-in (ease-out quint) / zoom-out (ease-out: starts at once)
SLIDE = 0.296              # plate moves and resizes (ease-in-out)
MORPH_WIDTH = 425          # morph window: at least the widest panel plus its offset
COVER = 0.025             # a window shown over another is surely drawn by then
FADE = 0.209               # cross-fade of the old and new content during the slide


def eww(*args):
    return subprocess.run(["eww", *args], capture_output=True, text=True).stdout.strip()


def anim(*commands):
    try:
        fd = os.open(FIFO, os.O_WRONLY | os.O_NONBLOCK)
    except OSError:
        return  # anim.py not running
    with os.fdopen(fd, "w") as fifo:
        fifo.write(";".join(commands) + "\n")


def panel_layers():
    """Geometry of the open eww-panel layer surfaces, keyed by address."""
    out = subprocess.run(["hyprctl", "-j", "layers"], capture_output=True, text=True).stdout
    found = {}
    try:
        for monitor in json.loads(out).values():
            for level in monitor.get("levels", {}).values():
                for layer in level:
                    if layer.get("namespace") == "eww-panel":
                        found[layer["address"]] = layer
    except (ValueError, AttributeError):
        pass
    return found


def wait_layer(known, match=lambda layer: True, timeout=1.0):
    """The first eww-panel layer not in known that satisfies match."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        for address, layer in panel_layers().items():
            if address not in known and match(layer):
                return layer
        time.sleep(0.005)
    return None


def plate(layer):
    """Panel rectangle inside a panel window (the window includes the gap)."""
    return {"x": layer["x"], "y": layer["y"] + GAP, "w": layer["w"], "h": layer["h"] - GAP}


def load_sizes():
    """Last window size of each panel: {"w": .., "h": ..}."""
    try:
        with open(SIZES) as f:
            sizes = json.load(f)
        return {k: v for k, v in sizes.items() if isinstance(v, dict)}
    except (OSError, ValueError):
        return {}


def save_size(name, layer):
    sizes = load_sizes()
    if sizes.get(name) != {"w": layer["w"], "h": layer["h"]}:
        sizes[name] = {"w": layer["w"], "h": layer["h"]}
        with open(SIZES, "w") as f:
            json.dump(sizes, f)


def offset(name, width):
    """Window offset from the screen's right edge: centered under the icon,
    but kept EDGE away from the screen edge."""
    return max(EDGE, round(PANELS[name]["center"] - width / 2))


def open_window(name, x):
    return subprocess.Popen(["eww", "open", "panel-window", "--id", f"panel-{name}",
                             "--arg", f"name={name}", "--arg", f"x={x}",
                             "--arg", f"cls={PANELS[name].get('class', '')}"],
                            stdout=subprocess.DEVNULL)


def placed(name, x, known, match=lambda layer: True):
    """Wait for panel NAME's window, opened at offset x for the width known
    from an earlier opening (or a guess), and return its layer. If the
    width turns out different, the window is opened again in place."""
    layer = wait_layer(known, match)
    if layer:
        save_size(name, layer)
        if offset(name, layer["w"]) != x:
            eww("close", f"panel-{name}")
            open_window(name, offset(name, layer["w"])).wait()
            # the new window may get the closed one's address: tell it by place
            moved = layer["x"]
            layer = wait_layer(known, lambda l: match(l) and l["x"] != moved)
    return layer


def show(name, known, match=lambda layer: True):
    """Open panel NAME's window (invisible until its p is raised) under its
    icon and return its layer."""
    x = offset(name, load_sizes().get(name, {}).get("w", DEFAULT_WIDTH))
    open_window(name, x).wait()
    return placed(name, x, known, match)


def reset_vars():
    if reset_updates():
        eww("update", *reset_updates())


def close(name):
    anim(f"tween {name}.p 0 {CLOSE} out")
    # its size by now is final (when the window first shows, the content may
    # still be filling): kept for the next switch to it
    layers = list(panel_layers().values())
    if len(layers) == 1:
        save_size(name, layers[0])
    # the bar's update would delay the first frames: done once the panel is gone
    time.sleep(CLOSE + 0.01)
    eww("close", f"panel-{name}")
    eww("update", "open_panel=", *reset_updates())


def reset_updates():
    return [u for panel in PANELS.values() for u in panel.get("reset", [])]


def opened(name, delay=0.0):
    """Run the panel's "opened" command (panels.json) in the background once
    its animation is over (after delay): whatever it changes then can't
    stall the animation."""
    command = PANELS[name].get("opened")
    if command:
        subprocess.Popen(["sh", "-c", f"sleep {delay}; {command}"], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)


def open_panel(name):
    anim(f"set {name}.c 1", f"set {name}.p 0")
    eww("update", *reset_updates(), f"open_panel={name}")
    show(name, set(panel_layers()))
    anim(f"tween {name}.p 1 {OPEN} outquint")
    opened(name, OPEN)


def monitor_size():
    """Logical width and height of monitor 0, where the panels open."""
    out = subprocess.run(["hyprctl", "-j", "monitors"], capture_output=True, text=True).stdout
    try:
        mon = next(m for m in json.loads(out) if m.get("id") == 0)
        size = (mon["width"], mon["height"])
        if mon.get("transform", 0) % 2:
            size = size[::-1]
        return round(size[0] / mon["scale"]), round(size[1] / mon["scale"])
    except (ValueError, StopIteration, KeyError, ZeroDivisionError):
        return None


def switch(old, new):
    before = panel_layers()
    old_layer = next(iter(before.values()), None)
    size = monitor_size()
    if not old_layer or not size:
        eww("close", f"panel-{old}")
        open_panel(new)
        return
    a = plate(old_layer)
    save_size(old, old_layer)  # final by now, unlike when it first showed
    subprocess.Popen(["eww", "update", f"open_panel={new}"], stdout=subprocess.DEVNULL)

    # The morph plate's window covers the right part of the screen below the
    # bar, so it fits any panel. The new panel's window (invisible, only to
    # learn its size and place) is opened right after it: eww builds windows
    # one at a time, and when the new panel's size is known from an earlier
    # opening, the plate starts sliding as soon as it is up, while the new
    # panel is still being built.
    left = min(size[0] - MORPH_WIDTH, a["x"])

    def is_morph(layer):
        return (layer["x"], layer["w"]) == (left, size[0] - left)

    anim(f"set {new}.c 1", f"set {new}.p 0",
         *(f"set m.{k} {a[k]}" for k in ("x", "y", "w", "h")),
         "set m.a 0", "set m.b 0", "set m.v 0")
    subprocess.Popen(["eww", "open", "panel-morph", "--arg", f"ux={left}",
                      "--arg", f"uw={size[0] - left}",
                      "--arg", f"uh={size[1] - BAR_HEIGHT}",
                      "--arg", f"from={old}",
                      "--arg", f"from_cls={PANELS[old].get('class', '')}",
                      "--arg", f"to={new}",
                      "--arg", f"to_cls={PANELS[new].get('class', '')}"],
                     stdout=subprocess.DEVNULL)
    known = load_sizes().get(new)
    x = offset(new, known["w"] if known else DEFAULT_WIDTH)
    open_window(new, x)

    morph_layer = wait_layer(set(before), is_morph)
    new_layer = None
    if known:
        b = plate({"x": size[0] - x - known["w"], "y": BAR_HEIGHT,
                   "w": known["w"], "h": known["h"]})
    else:
        new_layer = placed(new, x, set(before), lambda layer: not is_morph(layer))
        b = plate(new_layer) if new_layer else None
    if not morph_layer or not b:
        eww("close", "panel-morph", f"panel-{old}")
        anim(f"tween {new}.p 1 {OPEN} outquint")
        return

    # The plate is opaque and shows over the old panel exactly like it. It
    # slides and resizes to the new panel, cross-fading the old and new
    # content (same curve and timing: the two opacities add up to 1, so the
    # content never disappears). The old panel stays under it until the
    # plate is surely drawn, then hides.
    anim("set m.a 1", "set m.v 1",
         *(f"tween m.{k} {b[k]} {SLIDE} inout" for k in ("x", "w", "h")),
         f"tween m.a 0 {FADE} inout",
         f"tween m.b 1 {FADE} inout")
    start = time.monotonic()
    if known:
        # The real size may differ from the last one (e.g. another app is
        # playing): then the plate heads for the real one from where it is.
        new_layer = placed(new, x, set(before) | {morph_layer["address"]},
                           lambda layer: not is_morph(layer))
        if new_layer and plate(new_layer) != b:
            b = plate(new_layer)
            left_time = max(0.05, SLIDE - (time.monotonic() - start))
            anim(*(f"tween m.{k} {b[k]} {left_time:.3f} out" for k in ("x", "w", "h")))
    time.sleep(max(0.0, COVER - (time.monotonic() - start)))
    anim(f"set {old}.p 0")
    eww("close", f"panel-{old}")
    time.sleep(max(0.0, max(SLIDE, FADE) + 0.01 - (time.monotonic() - start)))

    # The real new panel, by now looking the same, shows under the plate,
    # then the plate goes.
    anim(f"set {new}.p 1")
    time.sleep(COVER)
    eww("close", "panel-morph")
    anim("set m.v 0", "set m.b 0")
    if PANELS[old].get("reset"):
        eww("update", *PANELS[old]["reset"])
    opened(new)


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else "close"
    ids = {line.split(":", 1)[0] for line in eww("active-windows").splitlines()}
    current = next((name for name in PANELS if f"panel-{name}" in ids), "")

    if target == "close" or target == current:
        if current:
            close(current)
        else:
            eww("update", "open_panel=")
        return
    if target not in PANELS:
        return
    if current:
        switch(current, target)
    else:
        open_panel(target)


def detach():
    """Re-run this script in a new session and return at once."""
    if os.environ.get("EWW_PANEL_DETACHED"):
        return False
    env = dict(os.environ, EWW_PANEL_DETACHED="1")
    subprocess.Popen([sys.executable, os.path.abspath(__file__), *sys.argv[1:]], env=env,
                     start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


if __name__ == "__main__":
    if not detach():
        with open(LOCK, "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            main()
