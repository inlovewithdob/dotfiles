#!/usr/bin/env python3
"""tmux dialogs and short-lived, unfocused notification cards (tmux 3.7)."""

import json
import fcntl
import hashlib
import tempfile
import os
from pathlib import Path
import re
import select
import shlex
import subprocess
import sys
import termios
import time
import tty
import unicodedata

SCRIPT = str(Path(__file__).resolve())
KINDS = {"success": ("✓", "Готово"), "warning": ("!", "Предупреждение"),
         "error": ("×", "Ошибка"), "info": ("i", "Информация")}


def tmux(socket, *args, check=True):
    result = subprocess.run(["tmux", "-S", socket, *map(str, args)],
                            text=True, capture_output=True)
    cancelled = not result.stderr.strip() and (
        (args[0] == "confirm-before" and result.returncode == 1) or
        (args[0] == "display-popup" and result.returncode in (129, 130))
    )
    if check and result.returncode and not cancelled:
        raise RuntimeError(result.stderr.strip() or f"{args[0]} exited {result.returncode}")
    return result.stdout.strip()


def clean(text):
    # Text from programs must never become terminal escapes or tmux formats.
    return "".join(c if c == "\n" or not unicodedata.category(c).startswith("C") else " "
                   for c in str(text))


def cells(text):
    return sum(0 if unicodedata.combining(c) else
               2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in text)


def wrap(text, width):
    lines = []
    for paragraph in clean(text).splitlines() or [""]:
        line = ""
        for word in paragraph.split():
            if line and cells(line + " " + word) > width:
                lines.append(line)
                line = ""
            for char in ((" " if line else "") + word):
                if cells(line + char) > width:
                    lines.append(line)
                    line = ""
                line += char
        lines.append(line)
    return lines


def palette(socket):
    values = {}
    for line in tmux(socket, "show-options", "-g").splitlines():
        match = re.fullmatch(r'@ui-(\w+) "?(#[0-9a-fA-F]{6})"?', line)
        if match:
            values[match[1]] = match[2]
    if not {"background", "foreground", "muted", *KINDS} <= values.keys():
        raise RuntimeError("tmux UI palette is missing; reload the generated theme")
    return values


def context(socket, client, target):
    fields = tmux(socket, "display-message", "-p", "-c", client, "-t", target,
                  "#{client_width} #{client_height} #{status} #{window_id} #{pane_id} #{window_width} #{window_height}").split()
    width, height = map(int, fields[:2])
    status = {"on": 1, "off": 0}.get(fields[2])
    if status is None:
        status = int(fields[2])
    return width, height - status, fields[3], fields[4], int(fields[5]), int(fields[6])


def ansi(color, background=False):
    rgb = [int(color[i:i+2], 16) for i in (1, 3, 5)]
    return f"\033[{48 if background else 38};2;{';'.join(map(str, rgb))}m"


def draw(width, height, title, text, colors, kind, selected=None):
    """Draw inside our own rectangle, including rounded corners and padding."""
    if width < 8 or height < 4:
        return "\033[H\033[2J"
    border = ansi(colors[kind])
    foreground = ansi(colors["foreground"])
    background = "\033[49m"
    inner = width - 2
    pad = 2 if width >= 30 else 1
    usable = max(1, inner - 2 * pad)
    body = wrap(text, usable)
    content = [("", foreground), (wrap(title, usable)[0], border), ("", foreground)]
    reserve = 3 if selected is not None else 1
    available = max(0, height - 2 - len(content) - reserve)
    if available == 0:
        content = [(wrap(title, usable)[0], border)]
        available = max(0, height - 2 - len(content) - reserve)
    # Prefer complete text over empty padding on short terminals.
    while len(body) > available and any(not line for line, _ in content):
        content.pop(next(i for i, (line, _) in enumerate(content) if not line))
        available += 1
    shown = body[:available]
    if len(body) > available and shown:
        shown[-1] = wrap(shown[-1], max(1, usable - 1))[0] + "…"
    content += [(line, foreground) for line in shown]
    buttons = None
    if selected is not None:
        while len(content) < height - 4:
            content.append(("", foreground))
        left, right = "[ Отмена ]", "[ Закрыть ]"
        if cells(left + "  " + right) > usable:
            left, right = "[Нет]", "[Да]"
        buttons = (left, right)
        content.append(("", foreground))
    while len(content) < height - 2:
        content.append(("", foreground))
    rows = [border + "╭" + "─" * inner + "╮"]
    for index, (line, color) in enumerate(content[:height-2]):
        if buttons and index == height - 4:
            left, right = buttons
            gap = max(1, usable - cells(left + right))
            active = ansi(colors[kind], True) + ansi(colors["background"])
            chunks = [(active if selected == 0 else foreground) + left,
                      background + foreground + " " * gap,
                      (active if selected == 1 else foreground) + right]
            line = "".join(chunks) + background
            length = cells(left + right) + gap
        else:
            length = cells(line)
        rows.append(border + "│" + color + " " * pad + line +
                    background + " " * max(0, inner - pad - length) + border + "│")
    rows.append(border + "╰" + "─" * inner + "╯")
    # Absolute cursor positioning avoids scrolling at the lower-right corner.
    return "\033[?25l" + background + "".join(f"\033[{i+1};1H{row}" for i, row in enumerate(rows)) + "\033[0m"


def dialog(socket, target, kind, colors):
    title = "! Закрыть панель?" if kind == "pane" else "! Закрыть окно?"
    text = ("Программа в этой панели будет завершена." if kind == "pane" else
            "Все панели и программы в этом окне будут завершены.")
    saved = termios.tcgetattr(sys.stdin.fileno())
    selected, previous = 0, None
    confirmed = False
    try:
        tty.setraw(sys.stdin.fileno())
        sys.stdout.write("\033[?1000h\033[?1006h")
        sys.stdout.flush()
        while True:
            size = os.get_terminal_size()
            state = size.columns, size.lines, selected
            if state != previous:
                sys.stdout.write(draw(*state[:2], title, text, colors, "warning", selected))
                sys.stdout.flush()
                previous = state
            if not select.select([sys.stdin], [], [], 0.1)[0]:
                continue
            key = os.read(sys.stdin.fileno(), 1)
            if key == b"\033":
                if select.select([sys.stdin], [], [], 0.04)[0]:
                    key += os.read(sys.stdin.fileno(), 32)
                else:
                    break
            mouse = re.match(rb"\x1b\[<0;(\d+);(\d+)M", key)
            if mouse:
                x, y = map(int, mouse.groups())
                if y == size.lines - 2:
                    pad = 2 if size.columns >= 30 else 1
                    usable = size.columns - 2 - 2 * pad
                    left, right = ("[ Отмена ]", "[ Закрыть ]") if usable >= 23 else ("[Нет]", "[Да]")
                    if 2 + pad <= x < 2 + pad + cells(left):
                        break
                    if size.columns - pad - cells(right) <= x < size.columns - pad:
                        confirmed = True
                        break
            if key in (b"\x03", b"n", b"N"):
                break
            if key in (b"y", b"Y"):
                confirmed = True
                break
            if key in (b"\t", b"\033[C", b"\033[D", b"\033[A", b"\033[B"):
                selected = 1 - selected
            elif key in (b"\r", b"\n"):
                confirmed = selected == 1
                break
    finally:
        termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, saved)
        sys.stdout.write("\033[?1000l\033[?1006l\033[0m\033[?25h")
        sys.stdout.flush()
    if confirmed:
        # IDs never change when focus or pane indices change while waiting.
        tmux(socket, "kill-pane" if kind == "pane" else "kill-window", "-t", target)


def confirm(socket, client, target, kind):
    if kind not in ("pane", "window") or not re.fullmatch(r"[%@]\d+", target):
        raise ValueError("invalid confirmation target")
    width, height, *_ = context(socket, client, target)
    if width < 26 or height < 8:
        tmux(socket, "confirm-before", "-t", client, "-p", "Закрыть? (y/n)",
             ("kill-pane" if kind == "pane" else "kill-window") + " -t " + target)
        return
    colors = palette(socket)
    command = shlex.join([sys.executable, SCRIPT, "dialog", socket, target, kind, json.dumps(colors)])
    tmux(socket, "display-popup", "-B", "-E", "-c", client, "-t", target,
         "-s", "bg=terminal",
         "-x", "#{e|-|:#{e|-|:#{client_width},#{popup_width}},1}",
         "-y", "#{e|-|:#{popup_status_line_y},1}",
         "-w", min(50, width - 4), "-h", min(11, height - 1), command)


def toast(socket, client, target, kind, text):
    # Serialize replacement within a window; release automatically on exit.
    window = context(socket, client, target)[2]
    directory = Path(tempfile.gettempdir()) / f"tmux-ui-{os.getuid()}"
    directory.mkdir(mode=0o700, exist_ok=True)
    if directory.is_symlink() or directory.stat().st_uid != os.getuid() or directory.stat().st_mode & 0o077:
        raise RuntimeError("unsafe tmux UI runtime directory")
    key = hashlib.sha256((socket + window).encode()).hexdigest()
    with (directory / key).open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        show_toast(socket, client, target, kind, text)


def show_toast(socket, client, target, kind, text):
    if kind not in KINDS:
        raise ValueError("invalid notification kind")
    cw, ch, window, pane, ww, wh = context(socket, client, target)
    colors = palette(socket)
    width = min(46, cw - 4, ww - 4)
    height = min(10, 6 + len(wrap(text, max(1, width - 6))), ch - 2, wh - 2)
    if width < 20 or height < 6:
        tmux(socket, "display-message", "-C", "-l", "-c", client, "-d", "3500", clean(text))
        return
    # Replace only our own existing toast in this window; no unbounded stacks.
    existing = tmux(socket, "list-panes", "-t", window, "-F", "#{pane_id} #{@ui-toast}")
    for line in existing.splitlines():
        fields = line.split()
        if len(fields) == 2 and fields[1] == "1":
            tmux(socket, "kill-pane", "-t", fields[0], check=False)
    title = " ".join(KINDS[kind])
    args = [sys.executable, SCRIPT, "paint", socket, client, target, f"{cw} {ch} {ww} {wh}", title, clean(text), kind, json.dumps(colors)]
    created = tmux(socket, "new-pane", "-d", "-P", "-F", "#{pane_id}", "-t", pane,
                   "-x", width, "-y", height, "-X", max(1, min(cw, ww) - width - 1),
                   "-Y", max(1, min(ch, wh) - height - 1),
                   "-s", "bg=default",
                   "-S", "fg=" + colors["background"] + ",bg=default,hidden",
                   "-R", "fg=" + colors["background"] + ",bg=default,hidden", *args)
    tmux(socket, "set-option", "-p", "-t", created, "@ui-toast", "1", ";",
         "set-option", "-p", "-t", created, "remain-on-exit", "off", ";",
         "select-pane", "-d", "-t", created)


def paint(socket, client, target, geometry, title, text, kind, colors):
    deadline = time.monotonic() + 3.5
    previous = None
    while time.monotonic() < deadline:
        # Dismiss a transient card when its client changes size or origin dies.
        try:
            cw, ch, _, _, ww, wh = context(socket, client, target)
        except RuntimeError:
            return
        if f"{cw} {ch} {ww} {wh}" != geometry:
            return
        size = os.get_terminal_size()
        if size != previous:
            sys.stdout.write(draw(size.columns, size.lines, title, text, colors, kind))
            sys.stdout.flush()
            previous = size
        time.sleep(0.2)


def main(args):
    action, socket, *rest = args
    if action == "confirm":
        confirm(socket, *rest)
    elif action == "dialog":
        dialog(socket, *rest[:-1], json.loads(rest[-1]))
    elif action == "notify":
        toast(socket, *rest)
    elif action == "paint":
        paint(socket, *rest[:-1], json.loads(rest[-1]))
    elif action == "info":
        client, target = rest
        description = tmux(socket, "display-message", "-p", "-c", client, "-t", target,
                           "Сессия: #{session_name}\nОкно: #{window_index}\nПанель: #{pane_index}\nРазмер: #{pane_width} × #{pane_height}")
        toast(socket, client, target, "info", description)
    else:
        raise ValueError("unknown UI action")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (RuntimeError, ValueError, OSError) as error:
        print(f"tmux UI: {error}", file=sys.stderr)
        sys.exit(1)
