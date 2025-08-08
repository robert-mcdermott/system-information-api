from __future__ import annotations

import datetime as dt
import json
import os
import platform
import socket
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import psutil
from fastapi import FastAPI
from fastapi.responses import JSONResponse

app = FastAPI(title="InfoAPI", version="0.1.0", description="Reports host system information")


def _format_bytes(num_bytes: int) -> Dict[str, Any]:
    units = ["B", "KB", "MB", "GB", "TB", "PB"]
    size = float(num_bytes)
    unit_index = 0
    while size >= 1024.0 and unit_index < len(units) - 1:
        size /= 1024.0
        unit_index += 1
    return {"bytes": int(num_bytes), "human_readable": f"{size:.2f} {units[unit_index]}"}


def _uptime_seconds(boot_time: float) -> int:
    return int(time.time() - boot_time)


def _get_ip_addresses() -> List[str]:
    addresses: List[str] = []
    for interface_addrs in psutil.net_if_addrs().values():
        for snic in interface_addrs:
            # psutil on macOS may represent AF_LINK as family value with no .AF_LINK attr
            if getattr(snic.family, "name", str(snic.family)) in ("AddressFamily.AF_INET", "AF_INET"):
                addresses.append(snic.address)
    # Best-effort add hostname resolution
    try:
        host = socket.gethostname()
        ip = socket.gethostbyname(host)
        if ip not in addresses:
            addresses.append(ip)
    except Exception:
        pass
    return sorted(set(addresses))


@app.get("/healthz")
async def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/system-info")
async def system_info() -> JSONResponse:
    boot_time = psutil.boot_time()

    # OS and Python
    uname = platform.uname()
    python_impl = platform.python_implementation()
    python_version = platform.python_version()

    # CPU
    physical_cores = psutil.cpu_count(logical=False) or 0
    logical_cpus = psutil.cpu_count(logical=True) or 0
    cpu_freq = psutil.cpu_freq()  # may be None on some systems

    # Memory
    vm = psutil.virtual_memory()
    sm = psutil.swap_memory()

    # Disks
    disk_partitions = []
    for part in psutil.disk_partitions(all=False):
        try:
            usage = psutil.disk_usage(part.mountpoint)
        except PermissionError:
            continue
        disk_partitions.append(
            {
                "device": part.device,
                "mountpoint": part.mountpoint,
                "fstype": part.fstype,
                "opts": part.opts,
                "usage": {
                    "total": _format_bytes(usage.total),
                    "used": _format_bytes(usage.used),
                    "free": _format_bytes(usage.free),
                    "percent": usage.percent,
                },
            }
        )

    # Network
    net_io = psutil.net_io_counters(pernic=False)

    # Users
    users_info = []
    for u in psutil.users():
        users_info.append(
            {
                "name": u.name,
                "terminal": u.terminal,
                "host": u.host,
                "started": dt.datetime.fromtimestamp(u.started, tz=dt.timezone.utc).isoformat(),
                "pid": getattr(u, "pid", None),
            }
        )

    # Processes summary
    process_summary = {
        "num_processes": len(psutil.pids()),
        "top_memory_processes": [],
    }
    try:
        procs = []
        for p in psutil.process_iter(attrs=["pid", "name", "username", "memory_info", "cpu_percent"]):
            with p.oneshot():
                info = p.info
                mem = info.get("memory_info")
                mem_rss = getattr(mem, "rss", 0) if mem else 0
                procs.append(
                    {
                        "pid": info.get("pid"),
                        "name": info.get("name"),
                        "username": info.get("username"),
                        "cpu_percent": info.get("cpu_percent"),
                        "memory_rss": _format_bytes(mem_rss),
                    }
                )
        procs.sort(key=lambda x: x["memory_rss"]["bytes"], reverse=True)
        process_summary["top_memory_processes"] = procs[:5]
    except Exception:
        pass

    data: Dict[str, Any] = {
        "timestamp": dt.datetime.now(tz=dt.timezone.utc).isoformat(),
        "hostname": socket.gethostname(),
        "fqdn": socket.getfqdn(),
        "ip_addresses": _get_ip_addresses(),
        "os": {
            "system": uname.system,
            "node": uname.node,
            "release": uname.release,
            "version": uname.version,
            "machine": uname.machine,
            "processor": uname.processor,
            "platform": sys.platform,
        },
        "python": {
            "implementation": python_impl,
            "version": python_version,
            "executable": sys.executable,
        },
        "uptime": {
            "boot_time": dt.datetime.fromtimestamp(boot_time, tz=dt.timezone.utc).isoformat(),
            "uptime_seconds": _uptime_seconds(boot_time),
        },
        "cpu": {
            "physical_cores": physical_cores,
            "logical_cpus": logical_cpus,
            "frequency_mhz": cpu_freq.current if cpu_freq else None,
            "min_mhz": cpu_freq.min if cpu_freq else None,
            "max_mhz": cpu_freq.max if cpu_freq else None,
            "load_percent_per_core": psutil.cpu_percent(percpu=True, interval=0.1),
            "load_percent_total": psutil.cpu_percent(interval=0.1),
        },
        "memory": {
            "total": _format_bytes(vm.total),
            "available": _format_bytes(vm.available),
            "used": _format_bytes(vm.used),
            "percent": vm.percent,
            "swap": {
                "total": _format_bytes(sm.total),
                "used": _format_bytes(sm.used),
                "free": _format_bytes(sm.free),
                "percent": sm.percent,
            },
        },
        "disks": disk_partitions,
        "network": {
            "bytes_sent": _format_bytes(getattr(net_io, "bytes_sent", 0)),
            "bytes_recv": _format_bytes(getattr(net_io, "bytes_recv", 0)),
            "packets_sent": getattr(net_io, "packets_sent", 0),
            "packets_recv": getattr(net_io, "packets_recv", 0),
            "errin": getattr(net_io, "errin", 0),
            "errout": getattr(net_io, "errout", 0),
            "dropin": getattr(net_io, "dropin", 0),
            "dropout": getattr(net_io, "dropout", 0),
        },
        "users": users_info,
        "processes": process_summary,
        "environment": {
            "user": os.environ.get("USER") or os.environ.get("USERNAME"),
            "home": str(Path.home()),
            "shell": os.environ.get("SHELL"),
            "env_vars_sample": {k: os.environ.get(k) for k in ["PATH", "HOME", "SHELL"] if k in os.environ},
        },
    }

    return JSONResponse(content=data)


# Local dev entrypoint
if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
