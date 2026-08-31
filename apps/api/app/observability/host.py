"""Host and process resource snapshot. Linux /proc first; degrades on other OS."""

from __future__ import annotations

import os
import platform
import shutil
import time
from typing import Any

_prev_cpu: tuple[float, float] | None = None  # (idle, total)
_prev_net: tuple[float, int, int] | None = None  # (ts, rx, tx)


def _read(path: str) -> str:
    with open(path, encoding="utf-8", errors="ignore") as f:
        return f.read()


def _cpu_times() -> tuple[float, float] | None:
    try:
        line = next(x for x in _read("/proc/stat").splitlines() if x.startswith("cpu "))
    except (OSError, StopIteration):
        return None
    parts = [float(x) for x in line.split()[1:8]]
    idle = parts[3] + (parts[4] if len(parts) > 4 else 0.0)
    return idle, sum(parts)


def _mem() -> dict[str, Any]:
    out: dict[str, Any] = {}
    try:
        kv: dict[str, int] = {}
        for line in _read("/proc/meminfo").splitlines():
            name, _, rest = line.partition(":")
            num = rest.strip().split()[0]
            kv[name] = int(num) * 1024
        total = kv.get("MemTotal") or 0
        avail = kv.get("MemAvailable") or kv.get("MemFree") or 0
        used = max(0, total - avail)
        out = {
            "totalBytes": total,
            "availableBytes": avail,
            "usedBytes": used,
            "usedPercent": round(100.0 * used / total, 1) if total else None,
            "swapTotalBytes": kv.get("SwapTotal") or 0,
            "swapFreeBytes": kv.get("SwapFree") or 0,
        }
    except OSError:
        pass
    return out


def _disk(path: str) -> dict[str, Any]:
    try:
        u = shutil.disk_usage(path)
    except OSError:
        return {"path": path, "ok": False}
    used = u.total - u.free
    return {
        "path": path,
        "ok": True,
        "totalBytes": u.total,
        "usedBytes": used,
        "freeBytes": u.free,
        "usedPercent": round(100.0 * used / u.total, 1) if u.total else None,
    }


def _net_totals() -> tuple[int, int, int, int] | None:
    try:
        rx = tx = rp = tp = 0
        for line in _read("/proc/net/dev").splitlines()[2:]:
            if ":" not in line:
                continue
            name, rest = line.split(":", 1)
            iface = name.strip()
            cols = rest.split()
            if iface == "lo" or len(cols) < 16:
                continue
            rx += int(cols[0])
            rp += int(cols[1])
            tx += int(cols[8])
            tp += int(cols[9])
        return rx, tx, rp, tp
    except OSError:
        return None


def _self_rss() -> int | None:
    try:
        for line in _read("/proc/self/status").splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) * 1024
    except OSError:
        return None
    return None


def snapshot() -> dict[str, Any]:
    """CPU/memory/disk/network for the machine this API process sees (container or host)."""
    global _prev_cpu, _prev_net
    now = time.time()
    cpu_pct: float | None = None
    times = _cpu_times()
    if times:
        idle, total = times
        if _prev_cpu:
            d_idle = idle - _prev_cpu[0]
            d_total = total - _prev_cpu[1]
            if d_total > 0:
                cpu_pct = round(100.0 * (1.0 - d_idle / d_total), 1)
        _prev_cpu = times

    load: list[float] | None = None
    try:
        load = [round(x, 2) for x in os.getloadavg()]
    except OSError:
        pass

    rx_s = tx_s = None
    net = _net_totals()
    net_out: dict[str, Any] = {}
    if net:
        rx, tx, rp, tp = net
        net_out = {"rxBytes": rx, "txBytes": tx, "rxPackets": rp, "txPackets": tp}
        if _prev_net:
            dt = max(now - _prev_net[0], 1e-6)
            rx_s = round((rx - _prev_net[1]) / dt)
            tx_s = round((tx - _prev_net[2]) / dt)
        _prev_net = (now, rx, tx)
        net_out["rxBytesPerSec"] = rx_s
        net_out["txBytesPerSec"] = tx_s

    try:
        uptime_s = float(_read("/proc/uptime").split()[0])
    except OSError:
        uptime_s = None

    return {
        "hostname": platform.node(),
        "os": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
        "pid": os.getpid(),
        "cpuCount": os.cpu_count(),
        "cpuPercent": cpu_pct,
        "loadavg": load,
        "uptimeSeconds": uptime_s,
        "memory": _mem(),
        "disk": [_disk("/"), _disk("/app")],
        "network": net_out,
        "process": {
            "rssBytes": _self_rss(),
        },
    }
