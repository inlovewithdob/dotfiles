#!/usr/bin/env python3
"""Bluetooth actions of the panel's device rows, through BlueZ D-Bus:

  bt-action.py pair PATH         pair, trust and connect a found device
  bt-action.py connect PATH      connect a paired device
  bt-action.py disconnect PATH
  bt-action.py forget PATH       remove a paired device

PATH is the device's BlueZ object path (bt.py gives it). The row shows a
spinner while the action runs (busy.py, key bt-MAC) and a notification
tells when it fails. eww kills a click's command after ~200 ms, so the row
is marked busy at once and the action re-runs itself detached.

Pair calls Device1.Pair through busctl, which has no agent of its own, so
BlueZ asks the default agent, bt-agent.py, for a code (bluetoothctl would
answer with its own agent, which nobody sees).
"""

import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import busy  # noqa: E402

DEVICE = re.compile(r"^/org/bluez/hci\d+/dev_([0-9A-F]{2}(?:_[0-9A-F]{2}){5})$")
LABELS = {"pair": "Pairing…", "connect": "Connecting…",
          "disconnect": "Disconnecting…", "forget": "Forgetting…"}
# the user declined or cancelled: no notification for that
QUIET = ("AuthenticationRejected", "AuthenticationCanceled", "Error.Canceled")


def busctl(*args, timeout=30):
    try:
        result = subprocess.run(["busctl", "--system", f"--timeout={timeout}", *args],
                                capture_output=True, text=True, timeout=timeout + 5)
        return result.returncode == 0, result.stderr.strip()
    except (OSError, subprocess.SubprocessError) as error:
        return False, str(error)


def call(path, iface, method, *args, timeout=30):
    return busctl("call", "org.bluez", path, iface, method, *args, timeout=timeout)


def name_of(path):
    try:
        out = subprocess.run(["busctl", "--system", "--json=short", "get-property", "org.bluez",
                              path, "org.bluez.Device1", "Alias"],
                             capture_output=True, text=True, timeout=3).stdout
        return json.loads(out)["data"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        return "the device"


def notify(text):
    subprocess.run(["notify-send", "-a", "Bluetooth", "Bluetooth", text],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)


def failed(text, error):
    if not any(q in error for q in QUIET):
        notify(text)


def act(action, path, key):
    device = "org.bluez.Device1"
    try:
        if action == "pair":
            ok, error = call(path, device, "Pair", timeout=60)
            if not ok:
                failed(f"Could not pair with {name_of(path)}", error)
                return
            busy.mark(key, LABELS["connect"])
            busctl("set-property", "org.bluez", path, device, "Trusted", "b", "true")
            ok, error = call(path, device, "Connect")
            if not ok:
                failed(f"Paired with {name_of(path)}, but could not connect", error)
        elif action == "connect":
            ok, error = call(path, device, "Connect")
            if not ok:
                failed(f"Could not connect to {name_of(path)}", error)
        elif action == "disconnect":
            ok, error = call(path, device, "Disconnect")
            if not ok:
                failed(f"Could not disconnect {name_of(path)}", error)
        elif action == "forget":
            name = name_of(path)
            ok, error = call(os.path.dirname(path), "org.bluez.Adapter1", "RemoveDevice",
                             "o", path)
            if not ok:
                failed(f"Could not forget {name}", error)
    finally:
        busy.clear(key)


def main():
    args = sys.argv[1:]
    match = DEVICE.match(args[1]) if len(args) == 2 else None
    if not match or args[0] not in LABELS:
        sys.exit(f"usage: {sys.argv[0]} pair|connect|disconnect|forget DEVICE_PATH")
    action, path = args
    key = "bt-" + match.group(1).replace("_", ":")
    if os.environ.get("EWW_BT_DETACHED"):
        act(action, path, key)
        return
    busy.mark(key, LABELS[action])
    subprocess.Popen([sys.executable, os.path.abspath(__file__), action, path],
                     start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     env=dict(os.environ, EWW_BT_DETACHED="1"))


if __name__ == "__main__":
    main()
