#!/usr/bin/env python3
"""Keep the eww bar running: start the eww daemon, open the bar, and start
them again when the daemon dies (a crash or `eww kill`).

Hyprland runs this at its start (hyprland.lua), so eww and everything it
launches from the bar get the session's environment. A systemd service would
not: it lacks variables such as QT_QPA_PLATFORM, and apps started from the
bar crashed without them.

One copy runs per session (a lock in $XDG_RUNTIME_DIR). A daemon that was
already running when this starts is watched until it ends. After 5 deaths
within a minute it gives up and says so in a notification. It exits with
the Hyprland session.
"""

import fcntl
import os
import subprocess
import sys
import time

RUNTIME = os.environ.get("XDG_RUNTIME_DIR", "/tmp")
LOCK = os.path.join(RUNTIME, "eww-supervise.lock")
SESSION = os.path.join(RUNTIME, "hypr", os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", ""))
CRASHES, WINDOW = 5, 60  # give up after this many deaths in this many seconds


def quiet(*args, timeout=5):
    try:
        return subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=timeout).returncode
    except (OSError, subprocess.SubprocessError):
        return -1


def alive():
    return quiet("eww", "ping", timeout=2) == 0


def session_alive():
    return bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")) and os.path.isdir(SESSION)


def start():
    """Start the daemon (as a child) and open the bar once it answers."""
    daemon = subprocess.Popen(["eww", "daemon", "--no-daemonize"], stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        if daemon.poll() is not None or alive():
            break
        time.sleep(0.1)
    if daemon.poll() is None:
        quiet("eww", "open", "bar")
    return daemon


def main():
    lock = open(LOCK, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit(0)  # another copy is already watching

    while alive():  # started by hand before this: watch it
        time.sleep(2)
        if not session_alive():
            return

    deaths = []
    while session_alive():
        daemon = start()
        daemon.wait()
        if not session_alive():
            return
        now = time.monotonic()
        deaths = [t for t in deaths if now - t < WINDOW] + [now]
        if len(deaths) >= CRASHES:
            quiet("notify-send", "-u", "critical", "-a", "eww", "eww bar",
                  f"eww died {CRASHES} times in a minute; not restarting it. "
                  "See `eww logs` after starting it by hand.")
            return
        time.sleep(1)


if __name__ == "__main__":
    main()
