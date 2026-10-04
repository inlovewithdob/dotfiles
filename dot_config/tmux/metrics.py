#!/usr/bin/env python3
"""Print the metrics segment for tmux's asynchronous #() status job."""

from codex_stats import read_stats
from pathlib import Path
import subprocess
import sys
import time


def cpu_sample():
    try:
        with open("/proc/stat", encoding="ascii") as source:
            # guest and guest_nice are already included in user and nice.
            values = [int(value) for value in source.readline().split()[1:9]]
        return sum(values), values[3] + values[4]
    except (OSError, ValueError, IndexError):
        return None


def cpu_percent(before, after):
    if before is None or after is None:
        return None
    total = after[0] - before[0]
    idle = after[1] - before[1]
    if total <= 0 or idle < 0:
        return None
    return max(0, min(100, round(100 * (total - idle) / total)))


def memory_percent():
    try:
        with open("/proc/meminfo", encoding="ascii") as source:
            fields = {line.split()[0].rstrip(":"): int(line.split()[1])
                      for line in source}
        return round(100 * (1 - fields["MemAvailable"] / fields["MemTotal"]))
    except (OSError, ValueError, KeyError, ZeroDivisionError):
        return None


def gpu_percent():
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=utilization.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=1, check=True)
        return max(0, min(100, int(result.stdout.splitlines()[0])))
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def fan_rpm():
    # Provided by the out-of-tree legion_laptop module; hwmonN is not stable.
    for name in Path("/sys/class/hwmon").glob("hwmon*/name"):
        try:
            if name.read_text().strip() != "legion_hwmon":
                continue
            return max(int(fan.read_text())
                       for fan in name.parent.glob("fan*_input"))
        except (OSError, ValueError):
            return None
    return None


def render(width, pane_pid, command, colors):
    def percentage(value):
        return "--" if value is None else str(value)

    parts = []
    stats = read_stats(pane_pid, command) if width >= 80 else None
    if stats is not None:
        five_hour, weekly, context = map(percentage, stats)
        parts.append(f"#[fg={colors[2]}]CLIM {five_hour}%/{weekly}%")
        if width >= 110:
            parts.append(f"#[fg={colors[3]}]CCTX {context}%")
    if width >= 40:
        before = cpu_sample()
        memory = memory_percent()
        gpu = gpu_percent()
        fan = fan_rpm()
        # tmux runs #() asynchronously; this never blocks input or resizing.
        time.sleep(0.15)
        cpu = cpu_percent(before, cpu_sample())
        gap = " " if width >= 100 else ""
        parts.extend((f"#[fg={colors[0]}]CPU{gap}{percentage(cpu)}%",
                      f"#[fg={colors[3]}]GPU{gap}{percentage(gpu)}%",
                      f"#[fg={colors[1]}]MEM{gap}{percentage(memory)}%",
                      f"#[fg={colors[0]}]FAN{gap}{percentage(fan)}",
                      f"#[fg={colors[2]}]{time.strftime('%H:%M')}"))
    return ("  " if width >= 100 else " ").join(parts)


if __name__ == "__main__":
    print(render(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4:8]))
