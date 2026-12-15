#!/usr/bin/env python3
"""Print keyboard layouts for the eww layout menu as one JSON object.

Layouts and the switch shortcut come from Hyprland's input:kb_layout /
input:kb_options; layout names from the xkb rules list.
"""

import json
import subprocess

BASE_LST = "/usr/share/X11/xkb/rules/base.lst"
# xkb grp: options -> shortcut shown in the menu
SHORTCUTS = {
    "grp:alt_shift_toggle": "Alt+Shift",
    "grp:ctrl_shift_toggle": "Ctrl+Shift",
    "grp:win_space_toggle": "Super+Space",
    "grp:alt_space_toggle": "Alt+Space",
    "grp:caps_toggle": "Caps Lock",
}


def option(name):
    try:
        out = subprocess.run(["hyprctl", "-j", "getoption", name], capture_output=True,
                             text=True, timeout=2, check=True).stdout
        return json.loads(out).get("str", "")
    except (OSError, subprocess.SubprocessError, ValueError):
        return ""


def layout_names():
    names, section = {}, None
    try:
        with open(BASE_LST, encoding="utf-8") as source:
            for line in source:
                if line.startswith("!"):
                    section = line.strip()
                elif section == "! layout" and line.strip():
                    code, _, description = line.strip().partition(" ")
                    names[code] = description.strip()
    except OSError:
        pass
    return names


def main():
    names = layout_names()
    codes = [c.strip() for c in option("input:kb_layout").split(",") if c.strip()]
    layouts = [{"index": i, "code": c.upper(), "name": names.get(c, c)}
               for i, c in enumerate(codes)]
    shortcut = next((SHORTCUTS[o] for o in option("input:kb_options").split(",")
                     if o in SHORTCUTS), "")
    print(json.dumps({"layouts": layouts, "shortcut": shortcut}, ensure_ascii=False))


if __name__ == "__main__":
    main()
