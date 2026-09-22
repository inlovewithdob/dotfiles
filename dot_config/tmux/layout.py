#!/usr/bin/env python3
"""Keep a framed tmux status bar unless a client needs the compact layout."""

import subprocess
import sys


def update_layout(socket):
    tmux = ["tmux", "-S", socket]
    clients = subprocess.run(
        tmux + ["list-clients", "-F", "#{session_id} #{client_width} #{client_height}"],
        capture_output=True, text=True, check=True,
    ).stdout
    compact = {}
    for line in clients.splitlines():
        session, width, height = line.split()
        # Status height belongs to a session, so its smallest client must fit.
        compact[session] = compact.get(session, False) or int(width) < 40 or int(height) < 12
    sessions = subprocess.run(
        tmux + ["list-sessions", "-F", "#{session_id} #{status}"],
        capture_output=True, text=True, check=True,
    ).stdout
    changes = []
    for line in sessions.splitlines():
        session, current = line.split()
        wanted = "on" if compact.get(session, False) else "3"
        message_line = "0" if wanted == "on" else "1"
        if changes:
            changes.append(";")
        changes.extend(["set-option", "-t", session, "message-line", message_line])
        if current != wanted:
            if changes:
                changes.append(";")
            changes.extend(["set-option", "-t", session, "status", wanted])
    if changes:
        subprocess.run(tmux + changes, check=True, capture_output=True)


if __name__ == "__main__":
    try:
        update_layout(sys.argv[1])
    except subprocess.CalledProcessError:
        # A detach can coincide with the last session/server being closed.
        pass
