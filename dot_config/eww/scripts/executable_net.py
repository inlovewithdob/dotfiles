#!/usr/bin/env python3
"""Wired and Wi-Fi state for the network panel, and its actions (NetworkManager).

  net.py              stream the state as JSON lines (eww deflisten `net`)
  net.py wifi on|off  switch the Wi-Fi radio
  net.py rescan       scan for Wi-Fi networks
  net.py connect ID   connect to network ID: a saved or open one at once,
                      otherwise ask for the password (window wifi-pass);
                      a saved one whose password no longer works asks too
  net.py down ID      disconnect from network ID
  net.py forget ID    delete the saved profile of network ID
  net.py password ID  connect to network ID with the password read from
                      stdin (the wifi-pass window passes it in a heredoc);
                      with --stashed, the password stashed while typing
  net.py stash        keep the password being typed (stdin) for Connect
  net.py cancel       close the password window

Networks are named by an ID (a hash of the SSID) in eww commands, never by
the SSID: an SSID is chosen by whoever runs the access point and must not
reach a shell. The listener keeps ID -> SSID in $XDG_RUNTIME_DIR.

eww kills a command started from a click after ~200 ms, so actions re-run
themselves detached. Connect, disconnect, forget and joining with a password
mark the network's row busy at once (busy.py, key wifi-ID: a spinner instead
of its buttons) until they end.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import busy  # noqa: E402

RUNTIME = os.environ.get("XDG_RUNTIME_DIR", "/tmp")
IDS = os.path.join(RUNTIME, "eww-net-ids.json")
SCANNING = os.path.join(RUNTIME, "eww-net-scanning")
STASH = os.path.join(RUNTIME, "eww-net-typed")  # password being typed (0600)
MAX_NETWORKS = 30  # the panel shows 5.5 rows and scrolls
REFRESH = 15  # seconds between updates without NetworkManager events
SIGNAL_ICONS = ((75, "󰤨"), (50, "󰤥"), (25, "󰤢"), (0, "󰤟"))
BUSY = {"connect": "Connecting…", "down": "Disconnecting…", "forget": "Forgetting…"}


def run(*args, timeout=10, **kw):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout, **kw)
    except (OSError, subprocess.SubprocessError):
        return None


def out(*args, **kw):
    result = run(*args, **kw)
    return result.stdout if result and result.returncode == 0 else ""


def split_terse(line):
    """Split an `nmcli -t` line on unescaped colons."""
    return [f.replace("\\:", ":").replace("\\\\", "\\") for f in re.split(r"(?<!\\):", line)]


def net_id(ssid):
    return hashlib.sha1(ssid.encode()).hexdigest()[:12]


def notify(text):
    run("notify-send", "-a", "Network", "Wi-Fi", text, timeout=3)


# ---------- state ----------

def saved_wifi():
    """SSID -> profile name of the saved Wi-Fi profiles."""
    saved = {}
    for line in out("nmcli", "-t", "-f", "NAME,TYPE", "connection", "show").splitlines():
        fields = split_terse(line)
        if len(fields) == 2 and fields[1] == "802-11-wireless":
            ssid = out("nmcli", "-g", "802-11-wireless.ssid", "connection", "show", "id", fields[0]).strip()
            saved[ssid or fields[0]] = fields[0]
    return saved


def security_kind(security):
    """open, psk, sae or unsupported (enterprise, WEP)."""
    if security in ("", "--"):
        return "open"
    if "802.1X" in security or "WEP" in security:
        return "unsupported"
    if "WPA3" in security and "WPA2" not in security and "WPA1" not in security:
        return "sae"
    return "psk"


def state():
    devices = out("nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device")
    wired, wifi_dev = [], ""
    for line in devices.splitlines():
        fields = split_terse(line)
        if len(fields) != 4:
            continue
        device, kind, dev_state, conn = fields
        if kind == "ethernet" and dev_state != "unmanaged":
            wired.append({"device": device, "name": conn or device,
                          "active": dev_state == "connected"})
        elif kind == "wifi" and not wifi_dev:
            wifi_dev = device
    wifi_on = out("nmcli", "radio", "wifi").strip() == "enabled"

    networks, ids = {}, {}
    if wifi_on:
        saved = saved_wifi()
        listing = out("nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY",
                      "device", "wifi", "list", "--rescan", "no")
        for line in listing.splitlines():
            fields = split_terse(line)
            if len(fields) != 4 or not fields[1]:
                continue
            in_use, ssid, signal, security = fields
            signal = int(signal) if signal.isdigit() else 0
            nid = net_id(ssid)
            ids[nid] = {"ssid": ssid, "security": security, "profile": saved.get(ssid, "")}
            net = networks.setdefault(ssid, {
                "id": nid, "ssid": ssid, "signal": 0, "icon": "",
                "secure": security_kind(security) != "open",
                "saved": ssid in saved, "active": False,
            })
            net["signal"] = max(net["signal"], signal)  # strongest access point
            net["active"] = net["active"] or bool(in_use.strip())
    for net in networks.values():
        net["icon"] = next(icon for limit, icon in SIGNAL_ICONS if net["signal"] >= limit)
    ordered = sorted(networks.values(), key=lambda n: (not n["active"], -n["signal"]))
    with open(IDS + ".tmp", "w") as f:
        json.dump(ids, f)
    os.replace(IDS + ".tmp", IDS)
    return {
        "wifi_on": wifi_on,
        "wifi_dev": wifi_dev,
        "wired": wired,
        "networks": ordered[:MAX_NETWORKS],
        "scanning": os.path.exists(SCANNING),
    }


def listen():
    wake = threading.Event()

    def monitor():
        proc = subprocess.Popen(["nmcli", "monitor"], stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True)
        for _ in proc.stdout:
            wake.set()

    threading.Thread(target=monitor, daemon=True).start()
    last = None
    while True:
        current = json.dumps(state(), ensure_ascii=False)
        if current != last:
            print(current, flush=True)
            last = current
        # while a scan runs, refresh every second: new networks cause no event
        wake.wait(1 if os.path.exists(SCANNING) else REFRESH)
        time.sleep(0.3)  # events come in bursts
        wake.clear()


# ---------- actions ----------

def lookup(nid):
    try:
        with open(IDS) as f:
            return json.load(f).get(nid)
    except (OSError, ValueError):
        return None


def rescan():
    open(SCANNING, "w").close()
    run("nmcli", "device", "wifi", "rescan", timeout=20)
    time.sleep(3)  # results keep arriving after the command returns
    os.unlink(SCANNING)


def ask_password(nid, net):
    run(os.path.expanduser("~/.config/eww/scripts/panel.py"), "close",
        env=dict(os.environ, EWW_PANEL_DETACHED="1"))
    run("eww", "update", "wifi_pw_show=false")
    run("eww", "open", "wifi-pass", "--arg", f"id={nid}", "--arg", f"ssid={net['ssid']}")


def connect(nid):
    net = lookup(nid)
    if not net:
        return
    kind = security_kind(net["security"])
    if net["profile"]:
        result = run("nmcli", "--wait", "30", "connection", "up", "id", net["profile"], timeout=40)
        if result and result.returncode == 0:
            return
        # nmcli has no agent to ask for a new password, so a saved password
        # that no longer works ends with "Secrets were required, but not provided"
        said = (result.stdout + result.stderr).lower() if result else ""
        if "secrets" in said and kind in ("psk", "sae"):
            ask_password(nid, net)
        else:
            notify(f"Could not connect to {net['ssid']}")
        return
    if kind == "open":
        result = run("nmcli", "--wait", "30", "device", "wifi", "connect", net["ssid"], timeout=40)
        if not result or result.returncode != 0:
            notify(f"Could not connect to {net['ssid']}")
    elif kind == "unsupported":
        notify(f"{net['ssid']}: this kind of network ({net['security']}) "
               "can't be set up from the bar")
    else:
        ask_password(nid, net)


def join(nid, secret_file):
    """Create a profile for network ID and bring it up with the password in
    secret_file (never on a command line). The profile is removed on failure.
    A saved network keeps its profile: NetworkManager stores the new password
    in it once the connection succeeds."""
    try:
        net = lookup(nid)
        if not net:
            return
        if net["profile"]:
            result = run("nmcli", "--wait", "30", "connection", "up", "id", net["profile"],
                         "passwd-file", secret_file, timeout=40)
            if not result or result.returncode != 0:
                notify(f"Could not connect to {net['ssid']}: wrong password?")
            return
        name = net["ssid"]
        key_mgmt = "sae" if security_kind(net["security"]) == "sae" else "wpa-psk"
        run("nmcli", "connection", "delete", "id", name)  # a leftover of a failed try
        added = run("nmcli", "connection", "add", "type", "wifi", "con-name", name,
                    "ssid", net["ssid"], "wifi-sec.key-mgmt", key_mgmt)
        if not added or added.returncode != 0:
            notify(f"Could not set up {name}")
            return
        result = run("nmcli", "--wait", "30", "connection", "up", "id", name,
                     "passwd-file", secret_file, timeout=40)
        if not result or result.returncode != 0:
            run("nmcli", "connection", "delete", "id", name)
            notify(f"Could not connect to {name}: wrong password?")
    finally:
        busy.clear(f"wifi-{nid}")
        try:
            os.unlink(secret_file)
        except OSError:
            pass


def private_write(path, text):
    fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(path + ".tmp", path)


def stash():
    private_write(STASH, sys.stdin.read().rstrip("\n"))


def close_dialog():
    run("eww", "close", "wifi-pass")
    run("eww", "update", "wifi_pw_show=false")
    try:
        os.unlink(STASH)
    except OSError:
        pass


def password(nid, stashed=False):
    """Take the password (stdin or the stash) into a private file, close the
    window and connect in the background."""
    if stashed:
        try:
            with open(STASH) as f:
                secret = f.read()
        except OSError:
            secret = ""
    else:
        secret = sys.stdin.read().rstrip("\n")
    close_dialog()
    if not secret:
        return
    busy.mark(f"wifi-{nid}", BUSY["connect"])
    fd, path = tempfile.mkstemp(prefix="eww-net-", dir=RUNTIME)  # mode 0600
    with os.fdopen(fd, "w") as f:
        f.write(f"802-11-wireless-security.psk:{secret}\n")
    detached("join", nid, path)


def detached(*args):
    subprocess.Popen([sys.executable, os.path.abspath(__file__), *args],
                     start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     env=dict(os.environ, EWW_NET_DETACHED="1"))


def main():
    args = sys.argv[1:]
    if not args:
        listen()
        return
    cmd, rest = args[0], args[1:]
    if cmd == "password" and rest:
        password(rest[0], "--stashed" in rest)  # detaches itself for the slow part
        return
    if cmd == "stash":
        stash()
        return
    if cmd == "cancel":
        close_dialog()
        return
    if not os.environ.get("EWW_NET_DETACHED"):
        if cmd in BUSY and rest:
            busy.mark(f"wifi-{rest[0]}", BUSY[cmd])
        detached(*args)
        return
    try:
        act(cmd, rest)
    finally:
        if cmd in BUSY and rest:
            busy.clear(f"wifi-{rest[0]}")


def act(cmd, rest):
    if cmd == "wifi" and rest in (["on"], ["off"]):
        run("nmcli", "radio", "wifi", rest[0])
        time.sleep(1.5)  # the listener has the real state by now
        run("eww", "update", "sw_wifi=")  # the switch follows it again
    elif cmd == "rescan":
        rescan()
    elif cmd == "connect" and rest:
        connect(rest[0])
    elif cmd == "down" and rest:
        net = lookup(rest[0])
        if net and net["profile"]:
            run("nmcli", "connection", "down", "id", net["profile"])
    elif cmd == "forget" and rest:
        net = lookup(rest[0])
        if net and net["profile"]:
            run("nmcli", "connection", "delete", "id", net["profile"])
    elif cmd == "join" and len(rest) == 2:
        join(*rest)


if __name__ == "__main__":
    main()
