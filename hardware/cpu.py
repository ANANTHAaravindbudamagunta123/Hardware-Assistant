"""Cross-platform CPU information collection."""

import json
import os
import platform
from pathlib import Path
import subprocess
import sys

import psutil

from models.schemas import CPUInfo
from hardware.platform_guard import current_platform, require_supported_platform


def _read_linux_cpu_model() -> str | None:
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        try:
            for line in cpuinfo.read_text(encoding="utf-8", errors="replace").splitlines():
                key, separator, value = line.partition(":")
                if separator and key.strip().lower() in {"model name", "hardware", "processor"}:
                    value = value.strip()
                    if value and not value.isdigit():
                        return value
        except OSError:
            pass
    return None


def _read_windows_cpu_model() -> str | None:
    if sys.platform != "win32":
        return None
    try:
        import winreg

        key_path = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
            value, _ = winreg.QueryValueEx(key, "ProcessorNameString")
            return str(value).strip() or None
    except (ImportError, OSError):
        return None


def _read_macos_cpu_model() -> str | None:
    sysctl = "/usr/sbin/sysctl"
    if os.path.isfile(sysctl):
        try:
            result = subprocess.run(
                [sysctl, "-n", "machdep.cpu.brand_string"],
                check=False,
                capture_output=True,
                text=True,
                timeout=3,
            )
            if result.returncode == 0 and result.stdout.strip():
                return result.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            pass

    profiler = "/usr/sbin/system_profiler"
    if os.path.isfile(profiler):
        try:
            result = subprocess.run(
                [profiler, "SPHardwareDataType", "-json"],
                check=False,
                capture_output=True,
                text=True,
                timeout=8,
            )
            if result.returncode == 0:
                report = json.loads(result.stdout)
                for item in report.get("SPHardwareDataType", []):
                    chip = item.get("chip_type") or item.get("cpu_type")
                    if chip:
                        return str(chip)
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
            pass
    return None


def _cpu_model() -> str | None:
    operating_system = current_platform()
    if operating_system == "Linux":
        return _read_linux_cpu_model() or platform.processor() or None
    if operating_system == "Windows":
        return _read_windows_cpu_model() or os.getenv("PROCESSOR_IDENTIFIER") or platform.processor() or None
    if operating_system == "macOS":
        return _read_macos_cpu_model() or platform.processor() or None
    return platform.processor() or None


def get_cpu_info() -> CPUInfo:
    """Return CPU details; unavailable fields remain explicitly null."""
    require_supported_platform()
    frequency = psutil.cpu_freq()
    return CPUInfo(
        model=_cpu_model(),
        physical_cores=psutil.cpu_count(logical=False),
        logical_cores=psutil.cpu_count(logical=True),
        architecture=platform.machine() or "unknown",
        frequency_current_mhz=frequency.current if frequency else None,
        frequency_min_mhz=frequency.min if frequency else None,
        frequency_max_mhz=frequency.max if frequency else None,
        usage_percent=psutil.cpu_percent(interval=0.1),
    )
