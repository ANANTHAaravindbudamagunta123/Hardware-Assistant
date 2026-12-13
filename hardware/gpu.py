"""Best-effort GPU discovery using fixed, read-only platform utilities."""

import json
import os
import shutil
import subprocess
import sys

from hardware.platform_guard import current_platform, require_supported_platform
from models.schemas import GPUDevice, GPUInfo

_GPU_CLASSES = ("VGA compatible controller", "3D controller", "Display controller")
_TIMEOUT_SECONDS = 8
_WINDOWS_GPU_KEY = (
    r"SYSTEM\CurrentControlSet\Control\Class"
    r"\{4d36e968-e325-11ce-bfc1-08002be10318}"
)


def _unavailable(utility: str, reason: str) -> GPUInfo:
    return GPUInfo(devices=[], status="unavailable", utility=utility, warning=reason)


def _get_linux_gpus() -> GPUInfo:
    executable = shutil.which("lspci")
    if executable is None:
        return _unavailable("lspci", "lspci is not installed; GPU presence could not be determined.")
    try:
        result = subprocess.run(
            [executable, "-mm", "-nn"],
            check=False,
            capture_output=True,
            text=True,
            timeout=3,
        )
    except subprocess.TimeoutExpired:
        return _unavailable("lspci", "GPU discovery timed out; GPU presence could not be determined.")
    except OSError as exc:
        return _unavailable("lspci", f"Could not run lspci: {exc}")

    if result.returncode != 0:
        message = result.stderr.strip() or f"lspci exited with status {result.returncode}."
        return _unavailable("lspci", message)

    devices = []
    for line in result.stdout.splitlines():
        if not any(device_class in line for device_class in _GPU_CLASSES):
            continue
        quoted_fields = [field.strip() for field in line.split('"')[1::2]]
        if len(quoted_fields) >= 3:
            devices.append(
                GPUDevice(
                    vendor=quoted_fields[1],
                    model=quoted_fields[2],
                    details=line.strip(),
                )
            )
        else:
            devices.append(GPUDevice(vendor="Unknown", model=line.strip()))

    if devices:
        return GPUInfo(devices=devices, status="detected", utility="lspci")
    return GPUInfo(
        devices=[],
        status="not_detected",
        utility="lspci",
        warning=(
            "lspci found no display-class adapter; this does not rule out unusual "
            "or unsupported hardware."
        ),
    )


def _get_windows_gpus() -> GPUInfo:
    if sys.platform != "win32":
        return _unavailable("Windows registry", "Windows GPU registry is unavailable.")
    try:
        import winreg

        devices = []
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _WINDOWS_GPU_KEY) as key:
            index = 0
            while True:
                try:
                    child_name = winreg.EnumKey(key, index)
                except OSError:
                    break
                index += 1
                try:
                    with winreg.OpenKey(key, child_name) as device_key:
                        model, _ = winreg.QueryValueEx(device_key, "DriverDesc")
                        try:
                            vendor, _ = winreg.QueryValueEx(device_key, "ProviderName")
                        except OSError:
                            vendor = "Unknown"
                        devices.append(
                            GPUDevice(
                                vendor=str(vendor),
                                model=str(model),
                            )
                        )
                except OSError:
                    continue
    except (ImportError, OSError) as exc:
        return _unavailable("Windows registry", f"Could not read Windows display adapters: {exc}")

    if devices:
        return GPUInfo(devices=devices, status="detected", utility="Windows registry")
    return GPUInfo(
        devices=[],
        status="not_detected",
        utility="Windows registry",
        warning="No display adapters were found in the Windows display-device registry.",
    )


def _get_macos_gpus() -> GPUInfo:
    executable = "/usr/sbin/system_profiler"
    if not os.path.isfile(executable):
        return _unavailable(
            "system_profiler",
            "system_profiler is unavailable; GPU presence could not be determined.",
        )
    try:
        result = subprocess.run(
            [executable, "SPDisplaysDataType", "-json"],
            check=False,
            capture_output=True,
            text=True,
            timeout=_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return _unavailable(
            "system_profiler",
            "GPU discovery timed out; GPU presence could not be determined.",
        )
    except OSError as exc:
        return _unavailable("system_profiler", f"Could not run system_profiler: {exc}")
    if result.returncode != 0:
        message = result.stderr.strip() or f"system_profiler exited with status {result.returncode}."
        return _unavailable("system_profiler", message)
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        return _unavailable("system_profiler", f"Could not parse GPU information: {exc}")

    devices = []
    for item in report.get("SPDisplaysDataType", []):
        model = item.get("sppci_model") or item.get("spdisplays_device-name")
        if model:
            devices.append(
                GPUDevice(
                    vendor=str(item.get("sppci_vendor") or item.get("spdisplays_vendor") or "Unknown"),
                    model=str(model),
                    details=str(item.get("spdisplays_vram") or "") or None,
                )
            )
    if devices:
        return GPUInfo(devices=devices, status="detected", utility="system_profiler")
    return GPUInfo(
        devices=[],
        status="not_detected",
        utility="system_profiler",
        warning="system_profiler did not report a display adapter.",
    )


def get_gpu_info() -> GPUInfo:
    """Detect graphics adapters on the local operating system."""
    require_supported_platform()
    operating_system = current_platform()
    if operating_system == "Linux":
        return _get_linux_gpus()
    if operating_system == "Windows":
        return _get_windows_gpus()
    if operating_system == "macOS":
        return _get_macos_gpus()
    return _unavailable("unknown", "GPU discovery is not supported on this operating system.")
