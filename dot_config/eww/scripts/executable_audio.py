#!/usr/bin/env python3
"""Stream audio state for the eww bar and its Sound panel as JSON lines.

Output volume/mute, input volume/mute, output and input devices, per-app
streams and the apps recording from a microphone, read with `pactl -f json` (PipeWire via pipewire-pulse). Re-read
whenever `pactl subscribe` reports a change, debounced.
"""

import json
import re
import select
import subprocess
import sys
import time

DEBOUNCE = 0.05
ICON_LOW, ICON_MEDIUM, ICON_HIGH = "\U000f057f", "\U000f0580", "\U000f057e"

# Per-app glyphs, matched against application.process.binary / application.name.
APP_ICONS = [
    (("zen", "firefox", "chrom", "brave", "librewolf"), "\U000f059f"),  # web
    (("discord", "vesktop", "webcord"), "\U000f066f"),                  # discord
    (("telegram",), "\U000f0501"),                                      # telegram
    (("mpv", "vlc", "spotify", "music", "rhythmbox", "celluloid"), "\U000f075a"),  # music
]
APP_DEFAULT_ICON = "\U000f057e"
EASYEFFECTS = "com.github.wwmm.easyeffects"
# Always-on microphone stream to the PC (~/.config/pipewire/pipewire.conf.d/
# vban-send.conf): not counted as recording, or the mic indicator never hides.
NOT_RECORDING = {"vban-laptop-mic"}


def pactl(*args):
    try:
        return subprocess.run(["pactl", *args], capture_output=True, text=True,
                              timeout=2, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return None


def pactl_json(*args):
    try:
        return json.loads(pactl("-f", "json", *args) or "[]")
    except ValueError:
        return []


def percent(volume):
    values = [int(ch["value_percent"].rstrip("%")) for ch in volume.values()
              if "value_percent" in ch]
    return round(sum(values) / len(values)) if values else 0


def pretty(description):
    """'Ryzen HD Audio Controller Analog Stereo' -> 'Ryzen HD Audio'."""
    text = re.sub(r"\s+Analog Stereo$", "", description)
    return re.sub(r"\s+Controller\b", "", text)


def devices(kind, default):
    result = []
    for dev in pactl_json("list", kind):
        if dev.get("properties", {}).get("device.class") == "monitor":
            continue
        result.append({
            "name": dev["name"],
            "label": pretty(dev.get("description", dev["name"])),
            "default": dev["name"] == default,
            "volume": percent(dev.get("volume", {})),
            "muted": bool(dev.get("mute")),
        })
    # Hardware devices first, then virtual ones (EasyEffects).
    result.sort(key=lambda d: (not d["name"].startswith("alsa_"), d["label"].lower()))
    return result


def app_icon(props):
    key = " ".join(props.get(k, "") for k in
                   ("application.process.binary", "application.name")).lower()
    for names, glyph in APP_ICONS:
        if any(n in key for n in names):
            return glyph
    return APP_DEFAULT_ICON


def apps():
    result = []
    for stream in pactl_json("list", "sink-inputs"):
        props = stream.get("properties", {})
        if props.get("application.id") == EASYEFFECTS:
            continue
        result.append({
            "id": stream["index"],
            "name": props.get("application.name")
                    or props.get("application.process.binary") or "app",
            "icon": app_icon(props),
            "volume": percent(stream.get("volume", {})),
            "muted": bool(stream.get("mute")),
        })
    return result


def recording(sources):
    """Names of the apps recording from a microphone (not from a monitor of
    an output, not level meters, not paused)."""
    monitors = {d["index"] for d in pactl_json("list", "sources")
                if d.get("properties", {}).get("device.class") == "monitor"}
    names = []
    for stream in pactl_json("list", "source-outputs"):
        props = stream.get("properties", {})
        if (stream.get("source") in monitors or stream.get("corked")
                or props.get("node.name") in NOT_RECORDING
                or props.get("application.id") == EASYEFFECTS
                or props.get("media.name") == "Peak detect"):
            continue
        name = (props.get("application.name")
                or props.get("application.process.binary") or "app")
        if name not in names:
            names.append(name)
    return names


def read_state():
    default_sink = (pactl("get-default-sink") or "").strip()
    default_source = (pactl("get-default-source") or "").strip()
    sinks = devices("sinks", default_sink)
    sources = devices("sources", default_source)
    out = next((d for d in sinks if d["default"]), None)
    mic = next((d for d in sources if d["default"]), None)
    volume = out["volume"] if out else 0
    icon = ICON_LOW if volume < 30 else ICON_MEDIUM if volume < 60 else ICON_HIGH
    return {
        "volume": volume,
        "muted": out["muted"] if out else True,
        "icon": icon,
        "output": out["label"] if out else "",
        "mic": {"volume": mic["volume"] if mic else 0,
                "muted": mic["muted"] if mic else True,
                "label": mic["label"] if mic else ""},
        "recording": ", ".join(recording(sources)),  # "" when nothing records
        "sinks": sinks,
        "sources": sources,
        "apps": apps(),
    }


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
            with subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE,
                                  text=True) as events:
                pending = False
                while True:
                    ready, _, _ = select.select([events.stdout], [], [],
                                                DEBOUNCE if pending else None)
                    if ready:
                        line = events.stdout.readline()
                        if not line:
                            break
                        if any(k in line for k in ("sink", "source", "server")):
                            pending = True
                    elif pending:
                        emit()
                        pending = False
        except OSError as error:
            print(f"audio.py: {error}", file=sys.stderr)
        time.sleep(1)
        emit()


if __name__ == "__main__":
    main()
