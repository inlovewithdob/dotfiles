#!/usr/bin/env python3
"""Bluetooth pairing agent for the eww bar (BlueZ org.bluez.Agent1).

BlueZ asks the default agent to confirm a code, take a PIN or show a code to
type on a keyboard. This agent shows those requests in the eww window
`bt-pair` and streams its state for it as JSON lines (eww deflisten
`btpair`); the window's buttons answer through a socket:

  bt-agent.py                 run the agent (eww deflisten)
  bt-agent.py reply yes|no [--stdin|--stashed]
                              answer the open request; a PIN or passkey
                              comes from stdin (a heredoc in eww.yuck) or
                              from what stash kept
  bt-agent.py stash           keep the PIN being typed (stdin) for the
                              Pair button (a private file, removed after)

Device names come from the devices themselves, so they reach eww only as
JSON data, never a shell command. Needs python-gobject (GDBus).
"""

import json
import os
import socket
import subprocess
import sys

RUNTIME = os.environ.get("XDG_RUNTIME_DIR", "/tmp")
SOCKET = os.path.join(RUNTIME, "eww-bt-agent.sock")
STASH = os.path.join(RUNTIME, "eww-bt-typed")
PATH = "/eww/bt_agent"
CAPABILITY = "KeyboardDisplay"  # can show codes and take PINs and passkeys
IDLE = {"kind": "", "device": "", "code": "", "entered": 0}

INTERFACE = """
<node>
  <interface name="org.bluez.Agent1">
    <method name="Release"/>
    <method name="RequestPinCode">
      <arg type="o" direction="in"/><arg type="s" direction="out"/>
    </method>
    <method name="DisplayPinCode">
      <arg type="o" direction="in"/><arg type="s" direction="in"/>
    </method>
    <method name="RequestPasskey">
      <arg type="o" direction="in"/><arg type="u" direction="out"/>
    </method>
    <method name="DisplayPasskey">
      <arg type="o" direction="in"/><arg type="u" direction="in"/><arg type="q" direction="in"/>
    </method>
    <method name="RequestConfirmation">
      <arg type="o" direction="in"/><arg type="u" direction="in"/>
    </method>
    <method name="RequestAuthorization">
      <arg type="o" direction="in"/>
    </method>
    <method name="AuthorizeService">
      <arg type="o" direction="in"/><arg type="s" direction="in"/>
    </method>
    <method name="Cancel"/>
  </interface>
</node>
"""


def stash():
    fd = os.open(STASH + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(sys.stdin.read().strip())
    os.replace(STASH + ".tmp", STASH)


def take_stash():
    try:
        with open(STASH) as f:
            return f.read().strip()
    except OSError:
        return ""
    finally:
        try:
            os.unlink(STASH)
        except OSError:
            pass


def reply(answer, source=""):
    if answer == "yes" and source == "--stdin":
        value = sys.stdin.read().strip()
        take_stash()
    elif answer == "yes" and source == "--stashed":
        value = take_stash()
    else:
        value = ""
        take_stash()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.connect(SOCKET)
        s.sendall(f"{answer}\n{value}".encode())


class Agent:
    def __init__(self, bus, Gio, GLib):
        self.bus, self.Gio, self.GLib = bus, Gio, GLib
        self.state = dict(IDLE)
        self.pending = None  # (invocation, kind) waiting for the user
        self.shown = False

    # ---------- eww ----------

    def emit(self, **state):
        self.state = dict(IDLE, **state)
        print(json.dumps(self.state, ensure_ascii=False), flush=True)
        want = bool(self.state["kind"])
        if want != self.shown:
            self.shown = want
            subprocess.Popen(["eww", "open" if want else "close", "bt-pair"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def device_name(self, path):
        try:
            result = self.bus.call_sync(
                "org.bluez", path, "org.freedesktop.DBus.Properties", "Get",
                self.GLib.Variant("(ss)", ("org.bluez.Device1", "Alias")),
                self.GLib.VariantType("(v)"), self.Gio.DBusCallFlags.NONE, 2000, None)
            return result.unpack()[0]
        except Exception:
            return path.rsplit("/", 1)[-1].replace("dev_", "").replace("_", ":")

    # ---------- requests ----------

    def ask(self, invocation, kind, device, code=""):
        self.reject_pending()
        self.pending = (invocation, kind)
        self.emit(kind=kind, device=self.device_name(device), code=code, path=device)

    def reject_pending(self):
        if self.pending:
            self.pending[0].return_dbus_error("org.bluez.Error.Rejected", "Rejected")
            self.pending = None

    def answer(self, yes, value):
        if not self.pending:
            if not yes and self.state["kind"] == "display":  # stop that pairing
                self.bus.call("org.bluez", self.state["path"],
                              "org.bluez.Device1", "CancelPairing", None, None,
                              self.Gio.DBusCallFlags.NONE, 5000, None, None)
            self.emit()
            return
        invocation, kind = self.pending
        self.pending = None
        if not yes:
            invocation.return_dbus_error("org.bluez.Error.Rejected", "Rejected")
        elif kind == "pin":
            if not value:
                invocation.return_dbus_error("org.bluez.Error.Rejected", "Rejected")
            else:
                invocation.return_value(self.GLib.Variant("(s)", (value[:16],)))
        elif kind == "passkey":
            if not value.isdigit() or int(value) > 999999:
                invocation.return_dbus_error("org.bluez.Error.Rejected", "Rejected")
            else:
                invocation.return_value(self.GLib.Variant("(u)", (int(value),)))
        else:
            invocation.return_value(None)
        self.emit()

    def method_call(self, _conn, _sender, _path, _iface, method, params, invocation):
        args = params.unpack()
        if method == "RequestPinCode":
            self.ask(invocation, "pin", args[0])
        elif method == "RequestPasskey":
            self.ask(invocation, "passkey", args[0])
        elif method == "RequestConfirmation":
            self.ask(invocation, "confirm", args[0], f"{args[1]:06d}")
        elif method == "RequestAuthorization":
            self.ask(invocation, "authorize", args[0])
        elif method == "AuthorizeService":
            self.ask(invocation, "service", args[0])
        elif method == "DisplayPinCode":
            self.reject_pending()
            self.emit(kind="display", device=self.device_name(args[0]), code=args[1],
                      path=args[0])
            invocation.return_value(None)
        elif method == "DisplayPasskey":
            if self.state.get("path") != args[0] or self.state["kind"] != "display":
                self.reject_pending()
            self.emit(kind="display", device=self.device_name(args[0]),
                      code=f"{args[1]:06d}", entered=args[2], path=args[0])
            invocation.return_value(None)
        elif method in ("Cancel", "Release"):
            self.reject_pending()
            self.emit()
            invocation.return_value(None)
        else:
            invocation.return_dbus_error("org.bluez.Error.Rejected", "Unknown method")

    def properties_changed(self, _conn, _sender, path, _iface, _signal, params):
        # a code shown to type on a keyboard has no answer: close on Paired
        iface, changed, _ = params.unpack()
        if (iface == "org.bluez.Device1" and changed.get("Paired")
                and self.state["kind"] == "display" and self.state.get("path") == path):
            self.emit()

    # ---------- BlueZ ----------

    def register(self, *_):
        for method, args in (("RegisterAgent", ("(os)", (PATH, CAPABILITY))),
                             ("RequestDefaultAgent", ("(o)", (PATH,)))):
            try:
                self.bus.call_sync("org.bluez", "/org/bluez", "org.bluez.AgentManager1",
                                   method, self.GLib.Variant(*args), None,
                                   self.Gio.DBusCallFlags.NONE, 5000, None)
            except Exception as error:
                if "AlreadyExists" not in str(error):
                    print(f"bt-agent.py: {method}: {error}", file=sys.stderr)

    def gone(self, *_):
        self.pending = None
        self.emit()


def listen_socket(agent, GLib):
    try:
        os.unlink(SOCKET)
    except OSError:
        pass
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(SOCKET)
    os.chmod(SOCKET, 0o600)
    server.listen(4)

    def accept(*_):
        conn, _ = server.accept()
        with conn:
            conn.settimeout(1)
            try:
                data = conn.recv(256).decode(errors="replace")
            except OSError:
                return True
        answer, _, value = data.partition("\n")
        agent.answer(answer == "yes", value.strip())
        return True

    GLib.io_add_watch(server.fileno(), GLib.IO_IN, accept)
    return server


def run_agent():
    print(json.dumps(IDLE), flush=True)
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib
    except (ImportError, AttributeError, ValueError) as error:
        print(f"bt-agent.py: python-gobject is missing ({error}); "
              "Bluetooth pairing codes cannot be shown", file=sys.stderr)
        while True:  # keep the deflisten quiet instead of failing again and again
            os.pause()

    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    agent = Agent(bus, Gio, GLib)
    node = Gio.DBusNodeInfo.new_for_xml(INTERFACE)
    bus.register_object(PATH, node.interfaces[0], agent.method_call, None, None)
    bus.signal_subscribe("org.bluez", "org.freedesktop.DBus.Properties", "PropertiesChanged",
                         None, "org.bluez.Device1", Gio.DBusSignalFlags.NONE,
                         agent.properties_changed)
    # (re)register whenever bluetoothd starts
    Gio.bus_watch_name_on_connection(bus, "org.bluez", Gio.BusNameWatcherFlags.NONE,
                                     agent.register, agent.gone)
    server = listen_socket(agent, GLib)
    try:
        GLib.MainLoop().run()
    finally:
        server.close()


def main():
    args = sys.argv[1:]
    if (args[:1] == ["reply"] and args[1:2] in (["yes"], ["no"])
            and args[2:] in ([], ["--stdin"], ["--stashed"])):
        reply(args[1], "".join(args[2:]))
    elif args == ["stash"]:
        stash()
    elif not args:
        run_agent()
    else:
        sys.exit(f"usage: {sys.argv[0]} [reply yes|no [--stdin|--stashed] | stash]")


if __name__ == "__main__":
    main()
