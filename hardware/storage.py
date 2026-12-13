"""Mounted filesystem capacity collection."""

import psutil

from models.schemas import PartitionInfo, StorageInfo
from hardware.platform_guard import require_supported_platform


def get_storage_info() -> StorageInfo:
    """Collect accessible mounted filesystems without invoking system commands."""
    require_supported_platform()
    partitions: list[PartitionInfo] = []
    seen: set[tuple[str, str]] = set()
    for partition in psutil.disk_partitions(all=False):
        key = (partition.device, partition.mountpoint)
        if key in seen:
            continue
        seen.add(key)
        try:
            usage = psutil.disk_usage(partition.mountpoint)
        except (OSError, PermissionError):
            continue
        partitions.append(
            PartitionInfo(
                device=partition.device,
                mountpoint=partition.mountpoint,
                filesystem=partition.fstype or "unknown",
                total_bytes=usage.total,
                used_bytes=usage.used,
                free_bytes=usage.free,
                usage_percent=usage.percent,
            )
        )

    total = sum(part.total_bytes for part in partitions)
    used = sum(part.used_bytes for part in partitions)
    free = sum(part.free_bytes for part in partitions)
    return StorageInfo(
        partitions=partitions,
        total_bytes=total,
        used_bytes=used,
        free_bytes=free,
        usage_percent=(used / total * 100) if total else 0,
    )
