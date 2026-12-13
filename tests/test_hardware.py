from types import SimpleNamespace

import pytest

from hardware import cpu, gpu, memory, storage
from hardware.platform_guard import UnsupportedPlatformError


@pytest.fixture(autouse=True)
def supported_test_platform(monkeypatch):
    monkeypatch.setattr("hardware.platform_guard.platform.system", lambda: "Linux")


def test_cpu_collection(monkeypatch):
    monkeypatch.setattr(cpu, "_cpu_model", lambda: "Example CPU")
    monkeypatch.setattr(cpu.psutil, "cpu_count", lambda logical: 8 if logical else 4)
    monkeypatch.setattr(cpu.psutil, "cpu_freq", lambda: SimpleNamespace(current=2100, min=800, max=4200))
    monkeypatch.setattr(cpu.psutil, "cpu_percent", lambda interval: 17.5)
    monkeypatch.setattr(cpu.platform, "machine", lambda: "x86_64")

    result = cpu.get_cpu_info()

    assert result.model == "Example CPU"
    assert result.physical_cores == 4
    assert result.logical_cores == 8
    assert result.usage_percent == 17.5
    assert result.frequency_max_mhz == 4200


def test_memory_collection(monkeypatch):
    monkeypatch.setattr(
        memory.psutil,
        "virtual_memory",
        lambda: SimpleNamespace(total=1000, available=400, used=600, percent=60.0),
    )

    result = memory.get_memory_info()

    assert result.total_bytes == 1000
    assert result.available_bytes == 400
    assert result.used_bytes == 600
    assert result.usage_percent == 60


def test_storage_collection(monkeypatch):
    monkeypatch.setattr(
        storage.psutil,
        "disk_partitions",
        lambda all=False: [SimpleNamespace(device="/dev/example", mountpoint="/", fstype="ext4")],
    )
    monkeypatch.setattr(
        storage.psutil,
        "disk_usage",
        lambda path: SimpleNamespace(total=1000, used=700, free=300, percent=70.0),
    )

    result = storage.get_storage_info()

    assert len(result.partitions) == 1
    assert result.total_bytes == 1000
    assert result.free_bytes == 300
    assert result.usage_percent == 70


def test_missing_lspci_reports_unknown_gpu(monkeypatch):
    monkeypatch.setattr(gpu.shutil, "which", lambda command: None)

    result = gpu.get_gpu_info()

    assert result.status == "unavailable"
    assert result.devices == []
    assert "could not be determined" in result.warning


def test_linux_gpu_reports_vendor_and_model(monkeypatch):
    monkeypatch.setattr(gpu.shutil, "which", lambda command: "lspci")
    monkeypatch.setattr(
        gpu.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0,
            stdout=(
                '00:02.0 "VGA compatible controller" "Intel Corporation" '
                '"Example Graphics" "(rev 01)"\n'
            ),
            stderr="",
        ),
    )

    result = gpu.get_gpu_info()

    assert result.status == "detected"
    assert result.devices[0].vendor == "Intel Corporation"
    assert result.devices[0].model == "Example Graphics"


def test_windows_gpu_uses_read_only_registry_entries(monkeypatch):
    class RegistryKey:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def enum_key(_key, index):
        if index == 0:
            return "0000"
        raise OSError("no more keys")

    def query_value(_key, name):
        if name == "DriverDesc":
            return "Example GPU", 1
        if name == "ProviderName":
            return "Example Vendor", 1
        raise OSError(name)

    fake_registry = SimpleNamespace(
        HKEY_LOCAL_MACHINE=object(),
        OpenKey=lambda *args: RegistryKey(),
        EnumKey=enum_key,
        QueryValueEx=query_value,
    )
    monkeypatch.setitem(__import__("sys").modules, "winreg", fake_registry)
    monkeypatch.setattr(gpu.sys, "platform", "win32")

    result = gpu._get_windows_gpus()

    assert result.status == "detected"
    assert result.devices[0].vendor == "Example Vendor"
    assert result.devices[0].model == "Example GPU"


def test_macos_gpu_parses_fixed_system_profiler_json(monkeypatch):
    monkeypatch.setattr(gpu, "current_platform", lambda: "macOS")
    monkeypatch.setattr(gpu.os.path, "isfile", lambda path: True)
    monkeypatch.setattr(
        gpu.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0,
            stdout='{"SPDisplaysDataType":[{"sppci_model":"Apple GPU","sppci_vendor":"Apple"}]}',
            stderr="",
        ),
    )

    result = gpu.get_gpu_info()

    assert result.status == "detected"
    assert result.devices[0].vendor == "Apple"
    assert result.devices[0].model == "Apple GPU"


def test_collector_refuses_unsupported_platform(monkeypatch):
    monkeypatch.setattr("hardware.platform_guard.platform.system", lambda: "FreeBSD")

    with pytest.raises(UnsupportedPlatformError, match="not supported"):
        memory.get_memory_info()


@pytest.mark.parametrize(
    ("system_name", "expected"),
    [("Linux", "Linux"), ("Windows", "Windows"), ("Darwin", "macOS")],
)
def test_platform_names_are_normalized(monkeypatch, system_name, expected):
    monkeypatch.setattr("hardware.platform_guard.platform.system", lambda: system_name)

    from hardware.platform_guard import current_platform

    assert current_platform() == expected


def test_psutil_memory_collection_is_supported_on_windows(monkeypatch):
    monkeypatch.setattr("hardware.platform_guard.platform.system", lambda: "Windows")
    monkeypatch.setattr(
        memory.psutil,
        "virtual_memory",
        lambda: SimpleNamespace(total=1000, available=400, used=600, percent=60.0),
    )

    assert memory.get_memory_info().usage_percent == 60


def test_macos_cpu_model_uses_fixed_sysctl_query(monkeypatch):
    monkeypatch.setattr(cpu.os.path, "isfile", lambda path: path == "/usr/sbin/sysctl")
    monkeypatch.setattr(
        cpu.subprocess,
        "run",
        lambda args, **kwargs: SimpleNamespace(
            returncode=0,
            stdout="Apple M-series",
            stderr="",
        ),
    )

    assert cpu._read_macos_cpu_model() == "Apple M-series"


def test_os_info_reports_windows_and_version(monkeypatch):
    from hardware import collector

    monkeypatch.setattr("hardware.platform_guard.platform.system", lambda: "Windows")
    monkeypatch.setattr(collector.platform, "win32_ver", lambda: ("11", "10.0.22631", "", ""))
    monkeypatch.setattr(collector.platform, "version", lambda: "10.0.22631")
    monkeypatch.setattr(collector.psutil, "boot_time", lambda: 100.0)
    monkeypatch.setattr(collector.time, "time", lambda: 200.0)

    result = collector.get_os_info()

    assert result.distribution == "Windows 11"
    assert result.version == "10.0.22631"
    assert result.kernel == "10.0.22631"
    assert result.uptime_seconds == 100


def test_os_info_reports_macos_version(monkeypatch):
    from hardware import collector

    monkeypatch.setattr("hardware.platform_guard.platform.system", lambda: "Darwin")
    monkeypatch.setattr(collector.platform, "mac_ver", lambda: ("15.2", ("", "", ""), "arm64"))
    monkeypatch.setattr(collector.psutil, "boot_time", lambda: 100.0)
    monkeypatch.setattr(collector.time, "time", lambda: 200.0)

    result = collector.get_os_info()

    assert result.distribution == "macOS 15.2"
    assert result.version == "15.2"
