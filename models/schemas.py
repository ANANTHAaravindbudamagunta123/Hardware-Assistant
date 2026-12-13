"""Pydantic models for collected hardware and system information."""

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CPUInfo(StrictModel):
    model: str | None = None
    physical_cores: int | None = None
    logical_cores: int | None = None
    architecture: str
    frequency_current_mhz: float | None = None
    frequency_min_mhz: float | None = None
    frequency_max_mhz: float | None = None
    usage_percent: float | None = Field(default=None, ge=0, le=100)


class MemoryInfo(StrictModel):
    total_bytes: int = Field(ge=0)
    available_bytes: int = Field(ge=0)
    used_bytes: int = Field(ge=0)
    usage_percent: float = Field(ge=0, le=100)


class PartitionInfo(StrictModel):
    device: str
    mountpoint: str
    filesystem: str
    total_bytes: int = Field(ge=0)
    used_bytes: int = Field(ge=0)
    free_bytes: int = Field(ge=0)
    usage_percent: float = Field(ge=0, le=100)


class StorageInfo(StrictModel):
    partitions: list[PartitionInfo]
    total_bytes: int = Field(ge=0)
    used_bytes: int = Field(ge=0)
    free_bytes: int = Field(ge=0)
    usage_percent: float = Field(ge=0, le=100)


class GPUDevice(StrictModel):
    vendor: str
    model: str
    details: str | None = None


class GPUInfo(StrictModel):
    devices: list[GPUDevice]
    status: str
    utility: str = "lspci"
    warning: str | None = None


class OSInfo(StrictModel):
    distribution: str
    version: str | None = None
    kernel: str
    architecture: str
    uptime_seconds: float | None = Field(default=None, ge=0)


class SystemSummary(StrictModel):
    cpu: CPUInfo
    memory: MemoryInfo
    storage: StorageInfo
    gpu: GPUInfo
    operating_system: OSInfo
