#!/usr/bin/env python3
"""Volume and brightness keys: change the value and show it in a plate at
the bottom of the screen (eww window `osd-window`) for 1.5 s after the last
press. The plate also tells when the camera switch is flipped. Not named `osd`: eww gives a window its name as a CSS class, and the
plate's .osd style would paint the window itself (square corners).

  osd.py volume up|down|mute
  osd.py brightness up|down
  osd.py camera on|off      only show it (camera.py watches the switch)

Hyprland binds the laptop keys to this (hyprland.lua). The commands are the
ones those binds ran before.
"""

import fcntl
import json
import os
import subprocess
import sys
import time

RUNTIME = os.environ.get("XDG_RUNTIME_DIR", "/tmp")
DEADLINE = os.path.join(RUNTIME, "eww-osd-deadline")
LOCK = os.path.join(RUNTIME, "eww-osd.lock")  # held while the plate is shown
SHOW = 1.5  # seconds after the last press

ACTIONS = {
    ("volume", "up"): ["wpctl", "set-volume", "-l", "1", "@DEFAULT_AUDIO_SINK@", "5%+"],
    ("volume", "down"): ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "5%-"],
    ("volume", "mute"): ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"],
    ("brightness", "up"): ["brightnessctl", "-q", "-e4", "-n2", "set", "5%+"],
    ("brightness", "down"): ["brightnessctl", "-q", "-e4", "-n2", "set", "5%-"],
}
VOLUME_ICONS = ((60, "\U000f057e"), (30, "\U000f0580"), (0, "\U000f057f"))
VOLUME_MUTED = "\U000f0581"
CAMERA_ICONS = {"on": "\U000f0567", "off": "\U000f0568"}
BRIGHTNESS_ICONS = ((67, "\U000f00e0"), (34, "\U000f00df"), (0, "\U000f00de"))


def run(*args):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def volume():
    # "Volume: 0.45" or "Volume: 0.45 [MUTED]"
    words = run("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@").split()
    try:
        value = round(float(words[1]) * 100)
    except (IndexError, ValueError):
        return None
    muted = "[MUTED]" in words
    icon = VOLUME_MUTED if muted else next(i for limit, i in VOLUME_ICONS if value >= limit)
    return {"icon": icon, "value": value, "muted": muted, "label": ""}


def brightness():
    # "nvidia_0,backlight,100,100%,100": device,class,current,percent,max
    fields = run("brightnessctl", "-m").strip().split(",")
    try:
        current, top = int(fields[2]), int(fields[4])
    except (IndexError, ValueError):
        return None
    # the keys step in brightnessctl's -e4 scale, so show that scale
    value = round(100 * (current / top) ** 0.25) if top else 0
    icon = next(i for limit, i in BRIGHTNESS_ICONS if value >= limit)
    return {"icon": icon, "value": value, "muted": False, "label": ""}


def camera(state):
    # a label instead of the bar and the percentage
    return {"icon": CAMERA_ICONS[state], "value": 0, "muted": state == "off",
            "label": f"Camera {state}"}


def keep_shown():
    """Show the plate and close it SHOW seconds after the last press: the
    first press forks a closer that holds LOCK; later ones push DEADLINE."""
    with open(DEADLINE, "w") as f:
        f.write(str(time.time() + SHOW))
    lock = open(LOCK, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return  # a closer is running and the plate is shown
    run("eww", "open", "osd-window")
    if os.fork():
        return
    os.setsid()
    while True:
        try:
            with open(DEADLINE) as f:
                left = float(f.read()) - time.time()
        except (OSError, ValueError):
            left = 0
        if left > 0:
            time.sleep(left)
            continue
        run("eww", "close", "osd-window")
        try:  # a press while closing saw the lock held and only pushed DEADLINE
            with open(DEADLINE) as f:
                if float(f.read()) > time.time():
                    run("eww", "open", "osd-window")
                    continue
        except (OSError, ValueError):
            pass
        os._exit(0)


def main():
    kind, action = (sys.argv[1:3] + ["", ""])[:2]
    command = ACTIONS.get((kind, action))
    if kind == "camera" and action in CAMERA_ICONS:
        state = camera(action)
    elif command:
        run(*command)
        state = volume() if kind == "volume" else brightness()
    else:
        sys.exit(f"usage: {sys.argv[0]} volume up|down|mute | brightness up|down | camera on|off")
    if state:
        run("eww", "update", "osd=" + json.dumps(state, ensure_ascii=False))
        keep_shown()


if __name__ == "__main__":
    main()
