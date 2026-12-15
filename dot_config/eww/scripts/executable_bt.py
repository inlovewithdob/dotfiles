#!/usr/bin/env python3
"""Stream Bluetooth state for the eww bar and its Bluetooth panel as JSON lines.

Reads everything from BlueZ in one D-Bus call (ObjectManager.GetManagedObjects)
and re-reads it whenever BlueZ emits a signal (`gdbus monitor`), debounced.
"""

import json
import select
import subprocess
import sys
import time

DEBOUNCE = 0.3
MAX_DELAY = 1.0

# BlueZ Device1.Icon -> Nerd Font (Material Design) glyph
ICONS = {
    "audio-headset": "\U000f02cb",      # headphones
    "audio-headphones": "\U000f02cb",
    "audio-card": "\U000f04c3",         # speaker
    "input-mouse": "\U000f037d",        # mouse
    "input-keyboard": "\U000f030c",     # keyboard
    "input-gaming": "\U000f0297",       # gamepad
    "phone": "\U000f011c",              # cellphone
    "computer": "\U000f0322",           # laptop
}
DEFAULT_ICON = "\U000f00af"             # bluetooth


def managed_objects():
    try:
        out = subprocess.run(
            ["busctl", "--system", "--json=short", "call", "org.bluez", "/",
             "org.freedesktop.DBus.ObjectManager", "GetManagedObjects"],
            capture_output=True, text=True, timeout=3, check=True).stdout
        return json.loads(out)["data"][0]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError):
        return {}


def value(props, key, default=None):
    return props.get(key, {}).get("data", default)


def read_state():
    objects = managed_objects()
    powered = discovering = False
    paired, available = [], []
    for path, interfaces in objects.items():
        adapter = interfaces.get("org.bluez.Adapter1")
        if adapter:
            powered = powered or bool(value(adapter, "Powered", False))
            discovering = discovering or bool(value(adapter, "Discovering", False))
        device = interfaces.get("org.bluez.Device1")
        if not device:
            continue
        name = value(device, "Name")
        entry = {
            "mac": value(device, "Address", ""),
            "path": path,  # for Device1.Pair (see bt-found-row in panels.yuck)
            "name": value(device, "Alias", name or ""),
            "icon": ICONS.get(value(device, "Icon", ""), DEFAULT_ICON),
            "connected": bool(value(device, "Connected", False)),
        }
        if value(device, "Paired", False):
            paired.append(entry)
        elif name:  # skip anonymous advertisers found while scanning
            available.append(entry)
    paired.sort(key=lambda d: d["name"].lower())
    available.sort(key=lambda d: d["name"].lower())
    if not powered:
        state = "off"
    elif any(d["connected"] for d in paired):
        state = "connected"
    else:
        state = "on"
    # Hover hint rows (name, status); fixed structure, see bt-tip in eww.yuck.
    if not powered:
        tip = [{"name": "Bluetooth off", "status": ""}]
    elif not paired:
        tip = [{"name": "no paired devices", "status": ""}]
    else:
        tip = [{"name": d["name"], "status": "active" if d["connected"] else "inactive"}
               for d in paired]
    return {"powered": powered, "discovering": discovering, "state": state,
            "paired": paired, "available": available, "tip": tip}


def main():
    last = None

    def emit():
        nonlocal last
        line = json.dumps(read_state(), ensure_ascii=False)
        if line != last:
            print(line, flush=True)
            last = line

    emit()
    while True:
        try:
            with subprocess.Popen(["gdbus", "monitor", "--system", "--dest", "org.bluez"],
                                  stdout=subprocess.PIPE, text=True) as monitor:
                pending_since = None
                while True:
                    ready, _, _ = select.select([monitor.stdout], [], [],
                                                DEBOUNCE if pending_since else None)
                    if ready:
                        if not monitor.stdout.readline():
                            break  # monitor exited (bluetoothd restarted)
                        pending_since = pending_since or time.monotonic()
                    # Emit after a quiet DEBOUNCE, or at least every MAX_DELAY
                    # while signals keep coming (RSSI updates during a scan).
                    if pending_since and (not ready or
                                          time.monotonic() - pending_since > MAX_DELAY):
                        emit()
                        pending_since = None
        except OSError as error:
            print(f"bt.py: {error}", file=sys.stderr)
        time.sleep(2)
        emit()


if __name__ == "__main__":
    main()
