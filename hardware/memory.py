"""Physical memory collection."""

import psutil

from models.schemas import MemoryInfo
from hardware.platform_guard import require_supported_platform


def get_memory_info() -> MemoryInfo:
    """Return total, available, used memory and current utilization."""
    require_supported_platform()
    memory = psutil.virtual_memory()
    return MemoryInfo(
        total_bytes=memory.total,
        available_bytes=memory.available,
        used_bytes=memory.used,
        usage_percent=memory.percent,
    )
