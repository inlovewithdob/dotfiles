#!/usr/bin/env python3
"""Watch the laptop's camera switch and show its changes (osd.py camera).

The switch on the case cuts the built-in camera off the USB bus, so it shows
only as the device coming and going. The kernel announces both on a netlink
socket; the state itself is read from sysfs. Prints it, on or off, for eww
(deflisten `camera`, which keeps this script running).
"""

import os
import socket
import subprocess
from pathlib import Path

CAMERA = ("174f", "2435")  # USB ID of the built-in "Integrated Camera"
DEVICES = Path("/sys/bus/usb/devices")
OSD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "osd.py")
NETLINK_KOBJECT_UEVENT = 15
KERNEL_EVENTS = 1  # multicast group


def present():
    for vendor in DEVICES.glob("*/idVendor"):
        try:
            ids = vendor.read_text().strip(), (vendor.parent / "idProduct").read_text().strip()
        except OSError:
            continue  # unplugged meanwhile
        if ids == CAMERA:
            return True
    return False


def main():
    events = socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, NETLINK_KOBJECT_UEVENT)
    events.bind((0, KERNEL_EVENTS))
    shown = present()
    print("on" if shown else "off", flush=True)
    while True:
        try:
            if b"DEVTYPE=usb_device" not in events.recv(65536).split(b"\0"):
                continue
        except OSError:
            pass  # events were lost (full buffer): look at the state anyway
        state = present()
        if state == shown:
            continue
        shown = state
        word = "on" if state else "off"
        print(word, flush=True)
        subprocess.run([OSD, "camera", word], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
