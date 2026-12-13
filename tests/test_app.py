from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from models.schemas import (
    CPUInfo,
    GPUDevice,
    GPUInfo,
    MemoryInfo,
    OSInfo,
    PartitionInfo,
    StorageInfo,
    SystemSummary,
)


def test_selecting_another_platform_does_not_claim_to_inspect_it():
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    with patch("hardware.platform_guard.platform.system", return_value="Windows"):
        with patch(
            "hardware.collector.get_system_summary",
            side_effect=AssertionError("Must not inspect a mismatched platform"),
        ):
            app = AppTest.from_file(str(app_path))
            app.session_state["selected_platform"] = "Linux"
            app.run()

    assert not app.exception
    assert any("You selected Linux, but this app is running on Windows" in item.value for item in app.warning)
    assert any("Select the detected operating system" in item.value for item in app.info)
    assert app.metric == []
    assert app.chat_input[0].disabled


def test_system_information_renders_hardware_as_tables():
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    summary = SystemSummary(
        cpu=CPUInfo(
            model="Example CPU",
            physical_cores=4,
            logical_cores=8,
            architecture="x86_64",
            frequency_current_mhz=2400,
            frequency_min_mhz=800,
            frequency_max_mhz=4200,
            usage_percent=15,
        ),
        memory=MemoryInfo(
            total_bytes=16 * 1024**3,
            available_bytes=8 * 1024**3,
            used_bytes=8 * 1024**3,
            usage_percent=50,
        ),
        storage=StorageInfo(
            partitions=[
                PartitionInfo(
                    device="C:",
                    mountpoint="C:\\",
                    filesystem="NTFS",
                    total_bytes=500 * 1024**3,
                    used_bytes=200 * 1024**3,
                    free_bytes=300 * 1024**3,
                    usage_percent=40,
                )
            ],
            total_bytes=500 * 1024**3,
            used_bytes=200 * 1024**3,
            free_bytes=300 * 1024**3,
            usage_percent=40,
        ),
        gpu=GPUInfo(
            devices=[GPUDevice(vendor="Example vendor", model="Example GPU")],
            status="detected",
        ),
        operating_system=OSInfo(
            distribution="Windows 11",
            version="11",
            kernel="10.0.22631",
            architecture="AMD64",
            uptime_seconds=3600,
        ),
    )
    with patch("hardware.platform_guard.platform.system", return_value="Windows"):
        with patch("hardware.collector.get_system_summary", return_value=summary):
            app = AppTest.from_file(str(app_path), default_timeout=10).run()

    assert not app.exception
    assert len(app.table) == 4
    assert len(app.dataframe) == 2
    assert "Example CPU" in str(app.table[0].value)
    assert "C:" in str(app.dataframe[0].value)
