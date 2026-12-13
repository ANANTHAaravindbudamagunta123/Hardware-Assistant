"""Aggregate collectors and local operating-system information."""

import platform
from pathlib import Path
import time

import psutil

from hardware.cpu import get_cpu_info
from hardware.gpu import get_gpu_info
from hardware.memory import get_memory_info
from hardware.storage import get_storage_info
from hardware.platform_guard import current_platform, require_supported_platform
from models.schemas import OSInfo, SystemSummary


def get_os_info() -> OSInfo:
    """Return the local operating system, version, kernel, architecture, and uptime."""
    require_supported_platform()
    operating_system = current_platform()
    version = None
    kernel_version = platform.release() or "unknown"
    if operating_system == "Linux":
        distribution = "Linux"
        try:
            release = platform.freedesktop_os_release()
            distribution = release.get("PRETTY_NAME") or release.get("NAME", distribution)
            version = release.get("VERSION_ID")
        except (OSError, AttributeError):
            pass
    elif operating_system == "Windows":
        release, version, _, _ = platform.win32_ver()
        distribution = f"Windows {release}" if release else "Windows"
        kernel_version = platform.version() or version or kernel_version
    else:
        distribution = "macOS"
        version, _, _ = platform.mac_ver()
        if version:
            distribution = f"macOS {version}"

    uptime = None
    try:
        uptime = max(0.0, time.time() - psutil.boot_time())
    except (OSError, psutil.Error, AttributeError):
        if operating_system == "Linux":
            proc_uptime = Path("/proc/uptime")
            try:
                uptime = float(proc_uptime.read_text(encoding="ascii").split()[0])
            except (OSError, ValueError, IndexError):
                pass

    return OSInfo(
        distribution=distribution,
        version=version,
        kernel=kernel_version,
        architecture=platform.machine() or "unknown",
        uptime_seconds=uptime,
    )


def get_system_summary() -> SystemSummary:
    """Collect and validate all supported system specifications."""
    return SystemSummary(
        cpu=get_cpu_info(),
        memory=get_memory_info(),
        storage=get_storage_info(),
        gpu=get_gpu_info(),
        operating_system=get_os_info(),
    )
