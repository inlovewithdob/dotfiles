#!/usr/bin/env python3
"""Stream system state for the eww bar as one JSON line every few seconds."""

import json
import re
import subprocess
import time
from pathlib import Path

INTERVAL = 3
BATTERY = Path("/sys/class/power_supply/BAT0")
VPN_ROUTE = re.compile(r" dev (tun\d+) ")  # AmneziaVPN tunnel (tun2)


def run(*args, timeout=2):
    try:
        return subprocess.run(args, capture_output=True, text=True,
                              timeout=timeout, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return None


# ---------- network, VPN ----------

def split_terse(line):
    """Split an `nmcli -t` line on unescaped colons."""
    return [field.replace("\\:", ":")
            for field in re.split(r"(?<!\\):", line)]


def network():
    devices = run("nmcli", "-t", "-f", "TYPE,STATE,DEVICE", "device") or ""
    connected = {}
    for line in devices.splitlines():
        fields = split_terse(line)
        if len(fields) == 3 and fields[1] == "connected":
            connected.setdefault(fields[0], fields[2])
    if "ethernet" in connected:
        return {"type": "ethernet", "device": connected["ethernet"],
                "ssid": "", "signal": None}
    if "wifi" in connected:
        ssid, signal = "", None
        listing = run("nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL",
                      "device", "wifi", "list", "--rescan", "no") or ""
        for line in listing.splitlines():
            fields = split_terse(line)
            if len(fields) == 3 and fields[0] == "*":
                ssid = fields[1]
                signal = int(fields[2]) if fields[2].isdigit() else None
                break
        return {"type": "wifi", "device": connected["wifi"],
                "ssid": ssid, "signal": signal}
    return {"type": "none", "device": "", "ssid": "", "signal": None}


def vpn():
    route = run("ip", "-o", "route", "get", "1.1.1.1") or ""
    match = VPN_ROUTE.search(route)
    return {"on": bool(match), "device": match.group(1) if match else ""}


# ---------- battery ----------

LEVEL_ICONS = ["\U000f007a", "\U000f007b", "\U000f007c", "\U000f007d",
               "\U000f007e", "\U000f007f", "\U000f0080", "\U000f0081",
               "\U000f0082", "\U000f0079"]  # 10% .. 100%


def battery():
    try:
        capacity = int((BATTERY / "capacity").read_text())
        status = (BATTERY / "status").read_text().strip()
    except (OSError, ValueError):
        return None
    if status == "Charging":
        icon, state = "\U000f0084", "charging"
    elif status == "Full" or capacity >= 100:
        icon, state = "\U000f0079", "full"
    elif capacity < 10:
        icon, state = "\U000f0083", "critical"  # battery with "!"
    else:
        icon = LEVEL_ICONS[max(0, min(9, round(capacity / 10) - 1))]
        state = "low" if capacity < 25 else "half" if capacity < 50 else "normal"
    return {"capacity": capacity, "status": status, "state": state, "icon": icon}


def main():
    delay = 0.3  # first state quickly, then every INTERVAL seconds
    while True:
        time.sleep(delay)
        delay = INTERVAL
        state = {
            "net": network(),
            "vpn": vpn(),
            "bat": battery(),
        }
        print(json.dumps(state, ensure_ascii=False), flush=True)

if __name__ == "__main__":
    main()
