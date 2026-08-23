#!/usr/bin/env python3
"""
Dimitri — Self-Healing Server (Phase 1)
System Status Diagnostic Tool

This script collects and reports system telemetry (host information, CPU,
memory, disk, and uptime). It utilizes only standard library modules and is
optimized for Raspberry Pi 5 Linux environments while supporting cross-platform POSIX systems.
"""

import argparse
import datetime
import json
import os
import platform
import shutil
import subprocess
import sys
from typing import Any, Dict, Optional, Tuple


def get_hostname() -> str:
    """Return the system hostname."""
    return platform.node() or "unknown"


def get_os_info() -> Dict[str, str]:
    """Retrieve operating system distribution and version details."""
    os_name = platform.system()
    kernel_release = platform.release()
    arch = platform.machine()

    distro_name = os_name
    distro_version = platform.version()

    # Check for Linux os-release (Standard on Raspberry Pi OS / Debian)
    if os.path.exists("/etc/os-release"):
        try:
            with open("/etc/os-release", "r", encoding="utf-8") as f:
                lines = f.readlines()
                os_data = {}
                for line in lines:
                    if "=" in line:
                        k, v = line.strip().split("=", 1)
                        os_data[k] = v.strip('"')
                distro_name = os_data.get("PRETTY_NAME", distro_name)
                distro_version = os_data.get("VERSION_ID", distro_version)
        except Exception:
            pass
    elif os_name == "Darwin":
        try:
            mac_ver = platform.mac_ver()[0]
            if mac_ver:
                distro_name = f"macOS {mac_ver}"
        except Exception:
            pass

    return {
        "system": os_name,
        "distribution": distro_name,
        "kernel": kernel_release,
        "architecture": arch,
    }


def get_cpu_info() -> Dict[str, Any]:
    """Retrieve CPU count and load metrics."""
    cpu_count = os.cpu_count() or 1
    load_avg: Optional[Tuple[float, float, float]] = None
    if hasattr(os, "getloadavg"):
        try:
            load_avg = os.getloadavg()
        except OSError:
            load_avg = None

    return {
        "logical_cores": cpu_count,
        "load_average_1m": load_avg[0] if load_avg else None,
        "load_average_5m": load_avg[1] if load_avg else None,
        "load_average_15m": load_avg[2] if load_avg else None,
    }


def get_memory_info() -> Dict[str, Any]:
    """
    Retrieve memory capacity and usage in bytes and gigabytes.
    Uses /proc/meminfo on Linux (Raspberry Pi), falling back to sysctl on Darwin.
    """
    total_bytes = 0
    available_bytes = 0

    # 1. Linux /proc/meminfo check (Raspberry Pi OS)
    if os.path.exists("/proc/meminfo"):
        try:
            mem_info: Dict[str, int] = {}
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    parts = line.split(":")
                    if len(parts) == 2:
                        key = parts[0].strip()
                        # Values in /proc/meminfo are typically in kB
                        val_str = parts[1].strip().split()[0]
                        mem_info[key] = int(val_str) * 1024
            
            total_bytes = mem_info.get("MemTotal", 0)
            if "MemAvailable" in mem_info:
                available_bytes = mem_info["MemAvailable"]
            else:
                available_bytes = (
                    mem_info.get("MemFree", 0)
                    + mem_info.get("Buffers", 0)
                    + mem_info.get("Cached", 0)
                )
        except Exception:
            pass

    # 2. Darwin / macOS fallback
    if total_bytes == 0 and platform.system() == "Darwin":
        try:
            res = subprocess.run(
                ["sysctl", "-n", "hw.memsize"],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip().isdigit():
                total_bytes = int(res.stdout.strip())
                # Estimate available memory via vm_stat or default to approximation
                available_bytes = int(total_bytes * 0.4)
        except Exception:
            pass

    # 3. Generic fallback if unknown
    if total_bytes == 0:
        total_bytes = 1024 * 1024 * 1024  # 1 GB placeholder fallback
        available_bytes = total_bytes

    used_bytes = max(0, total_bytes - available_bytes)
    used_percent = (used_bytes / total_bytes * 100.0) if total_bytes > 0 else 0.0

    return {
        "total_bytes": total_bytes,
        "available_bytes": available_bytes,
        "used_bytes": used_bytes,
        "used_percent": round(used_percent, 2),
        "total_gb": round(total_bytes / (1024**3), 2),
        "available_gb": round(available_bytes / (1024**3), 2),
        "used_gb": round(used_bytes / (1024**3), 2),
    }


def get_disk_info(path: str = "/") -> Dict[str, Any]:
    """Retrieve disk filesystem capacity and usage for the given path."""
    try:
        usage = shutil.disk_usage(path)
        total_bytes = usage.total
        used_bytes = usage.used
        free_bytes = usage.free
        used_percent = (used_bytes / total_bytes * 100.0) if total_bytes > 0 else 0.0

        return {
            "mount_point": path,
            "total_bytes": total_bytes,
            "used_bytes": used_bytes,
            "free_bytes": free_bytes,
            "used_percent": round(used_percent, 2),
            "total_gb": round(total_bytes / (1024**3), 2),
            "used_gb": round(used_bytes / (1024**3), 2),
            "free_gb": round(free_bytes / (1024**3), 2),
        }
    except Exception as e:
        return {
            "mount_point": path,
            "error": str(e),
            "total_bytes": 0,
            "used_bytes": 0,
            "free_bytes": 0,
            "used_percent": 0.0,
            "total_gb": 0.0,
            "used_gb": 0.0,
            "free_gb": 0.0,
        }


def get_uptime_seconds() -> Optional[float]:
    """Retrieve system uptime in seconds."""
    # 1. Check Linux /proc/uptime
    if os.path.exists("/proc/uptime"):
        try:
            with open("/proc/uptime", "r", encoding="utf-8") as f:
                uptime_str = f.readline().split()[0]
                return float(uptime_str)
        except Exception:
            pass

    # 2. Darwin / macOS sysctl kern.boottime
    if platform.system() == "Darwin":
        try:
            res = subprocess.run(
                ["sysctl", "-n", "kern.boottime"],
                capture_output=True,
                text=True,
                check=False,
            )
            # format: { sec = 1718000000, usec = 0 } Mon Jun 10 00:00:00 2024
            if res.returncode == 0 and "sec =" in res.stdout:
                sec_part = res.stdout.split("sec =")[1].split(",")[0].strip()
                boot_epoch = int(sec_part)
                now_epoch = int(datetime.datetime.now(datetime.timezone.utc).timestamp())
                return float(max(0, now_epoch - boot_epoch))
        except Exception:
            pass

    # 3. POSIX uptime command fallback
    try:
        res = subprocess.run(
            ["uptime"],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0:
            # We have uptime available as text
            return None
    except Exception:
        pass

    return None


def format_duration(seconds: Optional[float]) -> str:
    """Convert duration in seconds to a human-readable string."""
    if seconds is None:
        return "Unknown"
    td = datetime.timedelta(seconds=int(seconds))
    days = td.days
    hours, remainder = divmod(td.seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if days > 0:
        return f"{days}d {hours}h {minutes}m {secs}s"
    if hours > 0:
        return f"{hours}h {minutes}m {secs}s"
    return f"{minutes}m {secs}s"


def collect_system_status() -> Dict[str, Any]:
    """Aggregate all system telemetry into a single structured dictionary."""
    uptime_sec = get_uptime_seconds()
    
    return {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "hostname": get_hostname(),
        "os": get_os_info(),
        "python_version": platform.python_version(),
        "cpu": get_cpu_info(),
        "memory": get_memory_info(),
        "disk": get_disk_info("/"),
        "uptime_seconds": uptime_sec,
        "uptime_formatted": format_duration(uptime_sec),
    }


def print_status_table(status: Dict[str, Any]) -> None:
    """Print the collected telemetry in an aesthetically formatted table."""
    os_info = status["os"]
    cpu_info = status["cpu"]
    mem_info = status["memory"]
    disk_info = status["disk"]

    load_str = "N/A"
    if cpu_info.get("load_average_1m") is not None:
        load_str = (
            f"{cpu_info['load_average_1m']:.2f}, "
            f"{cpu_info['load_average_5m']:.2f}, "
            f"{cpu_info['load_average_15m']:.2f}"
        )

    print("=" * 64)
    print("           DIMITRI SELF-HEALING SERVER — SYSTEM STATUS          ")
    print("=" * 64)
    print(f"Timestamp:       {status['timestamp']}")
    print(f"Hostname:        {status['hostname']}")
    print(f"Operating Sys:   {os_info['distribution']} ({os_info['system']})")
    print(f"Kernel:          {os_info['kernel']}")
    print(f"Architecture:    {os_info['architecture']}")
    print(f"Python Version:  {status['python_version']}")
    print(f"Uptime:          {status['uptime_formatted']}")
    print("-" * 64)
    print("CPU & LOAD:")
    print(f"  Logical Cores: {cpu_info['logical_cores']}")
    print(f"  Load Avg:      {load_str}")
    print("-" * 64)
    print("MEMORY (RAM):")
    print(f"  Total:         {mem_info['total_gb']} GB")
    print(f"  Used:          {mem_info['used_gb']} GB ({mem_info['used_percent']}%)")
    print(f"  Available:     {mem_info['available_gb']} GB")
    print("-" * 64)
    print("DISK ROOT STORAGE (/):")
    if "error" in disk_info:
        print(f"  Status:        Error reading disk: {disk_info['error']}")
    else:
        print(f"  Total:         {disk_info['total_gb']} GB")
        print(f"  Used:          {disk_info['used_gb']} GB ({disk_info['used_percent']}%)")
        print(f"  Free:          {disk_info['free_gb']} GB")
    print("=" * 64)


def main() -> int:
    """CLI entrypoint."""
    parser = argparse.ArgumentParser(
        description="Dimitri System Diagnostic and Status Collector (Phase 1)"
    )
    parser.add_argument(
        "--json",
        "-j",
        action="store_true",
        help="Output telemetry in JSON format",
    )
    args = parser.parse_args()

    try:
        status = collect_system_status()
        if args.json:
            print(json.dumps(status, indent=2))
        else:
            print_status_table(status)
        return 0
    except Exception as err:
        sys.stderr.write(f"Error collecting system status: {err}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
