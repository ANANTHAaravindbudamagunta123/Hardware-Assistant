"""HardwareMind Streamlit interface."""

import os
from datetime import datetime

import psutil
import streamlit as st
from pydantic import ValidationError

from ai.assistant import HardwareAssistant
from ai.ollama_client import OllamaUnavailableError
from ai.tool_registry import InvalidToolRequest
from database import SQLiteHistory
from hardware.collector import get_system_summary
from hardware.platform_guard import (
    PlatformSelectionError,
    SUPPORTED_PLATFORMS,
    UnsupportedPlatformError,
    current_platform,
    require_current_platform,
)
from models.schemas import SystemSummary


def _gibibytes(value: int) -> str:
    return f"{value / (1024 ** 3):.1f} GiB"


def _format_mhz(value: float | None) -> str:
    return f"{value:,.0f} MHz" if value is not None else "Unavailable"


def _format_uptime(seconds: float | None) -> str:
    if seconds is None:
        return "Unavailable"
    minutes = int(seconds // 60)
    days, minutes = divmod(minutes, 24 * 60)
    hours, minutes = divmod(minutes, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    parts.append(f"{minutes}m")
    return " ".join(parts)


def _render_key_value_table(rows: list[tuple[str, str]], alt: str) -> None:
    st.table(
        {property_name: value for property_name, value in rows},
        border="horizontal",
        width="stretch",
        alt=alt,
    )


def _refresh_snapshot() -> None:
    try:
        require_current_platform(
            st.session_state.get("selected_platform", current_platform())
        )
        summary = get_system_summary()
    except PlatformSelectionError as exc:
        st.warning(str(exc))
        return
    except UnsupportedPlatformError as exc:
        st.session_state["platform_error"] = str(exc)
        return
    except (OSError, psutil.Error, ValidationError) as exc:
        st.error(f"System information could not be collected: {exc}")
        return
    st.session_state["system_summary"] = summary.model_dump(mode="json")
    st.session_state["last_updated"] = datetime.now().astimezone().strftime(
        "%Y-%m-%d %H:%M:%S %Z"
    )
    st.session_state.pop("platform_error", None)
    assistant = st.session_state.get("assistant")
    if assistant:
        assistant.clear_cache()


def _summary() -> SystemSummary | None:
    raw = st.session_state.get("system_summary")
    return SystemSummary.model_validate(raw) if raw else None


st.set_page_config(page_title="HardwareMind", layout="wide")
st.title("HardwareMind")
st.caption("A local-first hardware assistant for Linux, Windows, and macOS")

host_platform = current_platform()
with st.sidebar:
    st.subheader("Computer")
    selected_platform = st.selectbox(
        "Operating system",
        options=SUPPORTED_PLATFORMS,
        index=(
            SUPPORTED_PLATFORMS.index(host_platform)
            if host_platform in SUPPORTED_PLATFORMS
            else 0
        ),
        key="selected_platform",
    )
    st.caption(f"Detected on this computer: {host_platform}")

is_local_selection = selected_platform == host_platform
is_supported_host = host_platform in SUPPORTED_PLATFORMS

if "assistant" not in st.session_state:
    st.session_state["assistant"] = HardwareAssistant()
if "messages" not in st.session_state:
    history_path = os.getenv("HARDWAREMIND_HISTORY_DB")
    if history_path:
        st.session_state["history_store"] = SQLiteHistory(history_path)
        recent = st.session_state["history_store"].load_recent(limit=1)
        st.session_state["messages"] = recent[-1] if recent else []
    else:
        st.session_state["messages"] = []

if not is_supported_host:
    st.warning(
        f"Hardware inspection is not supported on {host_platform}. "
        "Supported platforms are Linux, Windows, and macOS."
    )
elif not is_local_selection:
    st.warning(
        f"You selected {selected_platform}, but this app is running on {host_platform}. "
        "HardwareMind only inspects the computer running the app. Run it on the selected "
        "operating system to inspect that machine."
    )
elif "system_summary" not in st.session_state:
    _refresh_snapshot()

if st.session_state.get("platform_error"):
    st.warning(st.session_state["platform_error"])

dashboard_tab, chat_tab, system_tab, diagnostics_tab = st.tabs(
    ["Dashboard", "Assistant chat", "System information", "Diagnostics"]
)
snapshot = _summary() if is_supported_host and is_local_selection else None

with dashboard_tab:
    st.subheader("At a glance")
    if snapshot is None:
        if is_supported_host and is_local_selection:
            st.info("System information is not available yet. Try refreshing the collection.")
        else:
            st.info("Select the detected operating system to inspect this computer.")
    else:
        cpu_col, memory_col, storage_col, gpu_col = st.columns(4)
        with cpu_col:
            st.metric(
                "Processor",
                snapshot.cpu.model or "Not detected",
                border=True,
                height="stretch",
            )
            st.caption(
                f"{snapshot.cpu.physical_cores or '—'} physical / "
                f"{snapshot.cpu.logical_cores or '—'} logical cores"
            )
        with memory_col:
            st.metric(
                "Memory",
                _gibibytes(snapshot.memory.total_bytes),
                border=True,
                height="stretch",
            )
            st.caption(f"{snapshot.memory.usage_percent:.1f}% currently used")
        with storage_col:
            st.metric(
                "Mounted storage",
                _gibibytes(snapshot.storage.total_bytes),
                border=True,
                height="stretch",
            )
            st.caption(f"{_gibibytes(snapshot.storage.free_bytes)} available")
        with gpu_col:
            gpu_label = ", ".join(device.model for device in snapshot.gpu.devices)
            st.metric(
                "Graphics",
                gpu_label or "Not detected",
                border=True,
                height="stretch",
            )
            st.caption(snapshot.gpu.status.replace("_", " ").title())
        st.markdown(
            f"**Operating system:** {snapshot.operating_system.distribution} · "
            f"kernel {snapshot.operating_system.kernel}"
        )
        if snapshot.gpu.warning:
            st.info(snapshot.gpu.warning)

with chat_tab:
    st.subheader("Ask about this computer")
    if st.button("Clear conversation", key="clear_conversation"):
        st.session_state["messages"] = []
        st.session_state["assistant"].clear_cache()
        if "history_store" in st.session_state:
            st.session_state["history_store"].save([])
        st.rerun()

    for message in st.session_state["messages"]:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    prompt = st.chat_input(
        "Ask about your CPU, memory, storage, GPU, or system",
        disabled=not (is_supported_host and is_local_selection),
    )
    if prompt:
        previous_messages = list(st.session_state["messages"])
        st.session_state["messages"].append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            try:
                answer = st.session_state["assistant"].answer(prompt, previous_messages)
                st.markdown(answer)
                st.session_state["messages"].append({"role": "assistant", "content": answer})
            except OllamaUnavailableError as exc:
                st.error(str(exc))
            except (
                InvalidToolRequest,
                UnsupportedPlatformError,
                RuntimeError,
                OSError,
                psutil.Error,
                ValidationError,
            ) as exc:
                st.error(f"Could not answer this question: {exc}")
            if "history_store" in st.session_state:
                st.session_state["history_store"].save(st.session_state["messages"])

with system_tab:
    st.subheader("Detailed system information")
    if st.button(
        "Refresh system information",
        key="refresh_system",
        disabled=not (is_supported_host and is_local_selection),
    ):
        _refresh_snapshot()
        st.rerun()
    if snapshot is not None:
        st.caption(f"Last updated: {st.session_state.get('last_updated', 'Unknown')}")
        with st.container(border=True):
            st.subheader("Processor")
            _render_key_value_table(
                [
                    ("Model", snapshot.cpu.model or "Unavailable"),
                    ("Physical cores", str(snapshot.cpu.physical_cores or "Unavailable")),
                    ("Logical cores", str(snapshot.cpu.logical_cores or "Unavailable")),
                    ("Architecture", snapshot.cpu.architecture),
                    ("Current frequency", _format_mhz(snapshot.cpu.frequency_current_mhz)),
                    ("Minimum frequency", _format_mhz(snapshot.cpu.frequency_min_mhz)),
                    ("Maximum frequency", _format_mhz(snapshot.cpu.frequency_max_mhz)),
                    (
                        "Current utilization",
                        f"{snapshot.cpu.usage_percent:.1f}%"
                        if snapshot.cpu.usage_percent is not None
                        else "Unavailable",
                    ),
                ],
                "Processor model, core counts, architecture, frequency, and utilization",
            )
        with st.container(border=True):
            st.subheader("Memory")
            _render_key_value_table(
                [
                    ("Total", _gibibytes(snapshot.memory.total_bytes)),
                    ("Used", _gibibytes(snapshot.memory.used_bytes)),
                    ("Available", _gibibytes(snapshot.memory.available_bytes)),
                    ("Utilization", f"{snapshot.memory.usage_percent:.1f}%"),
                ],
                "Installed, used, and available system memory",
            )

        with st.container(border=True):
            st.subheader("Storage")
            _render_key_value_table(
                [
                    ("Total", _gibibytes(snapshot.storage.total_bytes)),
                    ("Used", _gibibytes(snapshot.storage.used_bytes)),
                    ("Free", _gibibytes(snapshot.storage.free_bytes)),
                    ("Utilization", f"{snapshot.storage.usage_percent:.1f}%"),
                ],
                "Combined capacity and utilization of accessible mounted storage",
            )
            st.markdown("**Mounted volumes**")
            st.dataframe(
                [
                    {
                        "Device": partition.device,
                        "Mount point": partition.mountpoint,
                        "File system": partition.filesystem,
                        "Total": _gibibytes(partition.total_bytes),
                        "Used": _gibibytes(partition.used_bytes),
                        "Free": _gibibytes(partition.free_bytes),
                        "Utilization": f"{partition.usage_percent:.1f}%",
                    }
                    for partition in snapshot.storage.partitions
                ],
                hide_index=True,
                alt="Mounted storage volumes and their capacity",
            )

        with st.container(border=True):
            st.subheader("Graphics")
            if snapshot.gpu.devices:
                st.dataframe(
                    [
                        {
                            "Manufacturer": device.vendor,
                            "Model": device.model,
                            "Details": device.details or "Unavailable",
                        }
                        for device in snapshot.gpu.devices
                    ],
                    hide_index=True,
                    alt="Detected graphics adapters",
                )
            else:
                _render_key_value_table(
                    [
                        ("Detection status", snapshot.gpu.status.replace("_", " ").title()),
                        ("Details", snapshot.gpu.warning or "No additional details"),
                    ],
                    "Graphics adapter detection status",
                )
        with st.container(border=True):
            st.subheader("Operating system")
            _render_key_value_table(
                [
                    ("System", snapshot.operating_system.distribution),
                    ("Version", snapshot.operating_system.version or "Unavailable"),
                    ("Kernel / build", snapshot.operating_system.kernel),
                    ("Architecture", snapshot.operating_system.architecture),
                    ("Uptime", _format_uptime(snapshot.operating_system.uptime_seconds)),
                ],
                "Operating system version, kernel, architecture, and uptime",
            )
    else:
        st.info("Select the detected operating system to inspect this computer.")

with diagnostics_tab:
    st.subheader("System diagnostics")
    if snapshot is None:
        st.info("Select the detected operating system to inspect this computer.")
    else:
        st.caption(f"Collected: {st.session_state.get('last_updated', 'Unknown')}")
        cpu_col, memory_col, storage_col = st.columns(3)
        with cpu_col:
            cpu_usage = snapshot.cpu.usage_percent
            st.metric(
                "CPU utilization",
                f"{cpu_usage:.1f}%" if cpu_usage is not None else "Unavailable",
            )
            if cpu_usage is not None and cpu_usage >= 85:
                st.warning("CPU utilization is high at the time of collection.")
            if not snapshot.cpu.model:
                st.warning("Processor model could not be detected.")
        with memory_col:
            st.metric("Memory utilization", f"{snapshot.memory.usage_percent:.1f}%")
            if snapshot.memory.usage_percent >= 90:
                st.warning("Memory utilization is high at the time of collection.")
        with storage_col:
            st.metric("Storage utilization", f"{snapshot.storage.usage_percent:.1f}%")
            if snapshot.storage.usage_percent >= 90:
                st.warning("Mounted storage is nearly full.")
        for warning in (snapshot.gpu.warning,):
            if warning:
                st.warning(warning)
        if not snapshot.storage.partitions:
            st.warning("No accessible mounted storage volumes were detected.")
