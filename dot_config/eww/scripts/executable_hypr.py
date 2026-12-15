#!/usr/bin/env python3
"""Stream Hyprland state for the eww bar as one JSON line per change.

Output: {"workspaces": [...], "window": {...}, "layout": "US"}
Listens to Hyprland's event socket and re-reads the state via hyprctl on
every event, so the exact event names do not matter.
"""

import json
import os
import socket
import subprocess
import sys
import time

LETTERS = "АБВГДЕЁЖЗИ"  # workspaces 1..10
MIN_SHOWN = 4            # workspaces 1..4 are always shown
TITLE_LIMIT = 70

urgent = set()           # workspace ids with an urgent window


def hyprctl(*args):
    try:
        result = subprocess.run(["hyprctl", "-j", *args], capture_output=True,
                                text=True, timeout=2, check=True)
        return json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def letter(ws_id):
    return LETTERS[ws_id - 1] if 1 <= ws_id <= len(LETTERS) else str(ws_id)


def workspaces():
    existing = {ws["id"]: ws for ws in hyprctl("workspaces") or [] if ws["id"] > 0}
    active = (hyprctl("activeworkspace") or {}).get("id")
    urgent.discard(active)
    ids = sorted(set(range(1, MIN_SHOWN + 1)) | set(existing))
    result = []
    for ws_id in ids:
        if ws_id == active:
            state = "active"
        elif ws_id in urgent:
            state = "urgent"
        elif existing.get(ws_id, {}).get("windows", 0) > 0:
            state = "occupied"
        else:
            state = "empty"
        result.append({"id": ws_id, "letter": letter(ws_id), "state": state})
    return result


def window():
    data = hyprctl("activewindow") or {}
    title = data.get("title") or ""
    if len(title) > TITLE_LIMIT:
        title = title[:TITLE_LIMIT - 1] + "…"
    return {"class": data.get("class") or "", "title": title}


def layout_code(name):
    if name.startswith("English"):
        return "US"
    if name.startswith("Russian"):
        return "RU"
    return name[:2].upper()


def initial_layout():
    keyboards = (hyprctl("devices") or {}).get("keyboards", [])
    for keyboard in keyboards:
        if keyboard.get("main"):
            return layout_code(keyboard.get("active_keymap", ""))
    return layout_code(keyboards[0].get("active_keymap", "")) if keyboards else ""


def urgent_workspace(address):
    for client in hyprctl("clients") or []:
        if client.get("address", "").removeprefix("0x") == address.removeprefix("0x"):
            return client.get("workspace", {}).get("id")
    return None


def main():
    layout = initial_layout()
    last = None

    def emit():
        nonlocal last
        state = json.dumps({"workspaces": workspaces(), "window": window(),
                            "layout": layout}, ensure_ascii=False)
        if state != last:
            print(state, flush=True)
            last = state

    path = os.path.join(os.environ["XDG_RUNTIME_DIR"], "hypr",
                        os.environ["HYPRLAND_INSTANCE_SIGNATURE"], ".socket2.sock")
    emit()
    while True:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.connect(path)
                buffer = b""
                while chunk := sock.recv(4096):
                    buffer += chunk
                    *lines, buffer = buffer.split(b"\n")
                    for line in lines:
                        event, _, data = line.decode(errors="replace").partition(">>")
                        if event == "activelayout":
                            layout = layout_code(data.rpartition(",")[2])
                        elif event == "urgent":
                            ws_id = urgent_workspace(data)
                            if ws_id is not None:
                                urgent.add(ws_id)
                    emit()
        except OSError as error:
            print(f"hypr.py: {error}", file=sys.stderr)
        time.sleep(1)


if __name__ == "__main__":
    main()
