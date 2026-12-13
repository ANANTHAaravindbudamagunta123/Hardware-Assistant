"""Platform identification and support guard for local hardware inspection."""

import platform

SUPPORTED_PLATFORMS = ("Linux", "Windows", "macOS")


class UnsupportedPlatformError(RuntimeError):
    """Raised when hardware inspection is requested on an unsupported platform."""


class PlatformSelectionError(RuntimeError):
    """Raised when the selected platform is not the local machine's platform."""


def current_platform() -> str:
    """Return a stable display name for the current host operating system."""
    name = platform.system()
    if name == "Darwin":
        return "macOS"
    if name in SUPPORTED_PLATFORMS:
        return name
    return name or "Unknown"


def require_supported_platform() -> None:
    if current_platform() not in SUPPORTED_PLATFORMS:
        raise UnsupportedPlatformError(
            f"Hardware inspection is not supported on {current_platform()}. "
            "Supported platforms are Linux, Windows, and macOS."
        )


def require_current_platform(selected_platform: str) -> None:
    """Prevent presenting local hardware as belonging to another operating system."""
    require_supported_platform()
    if selected_platform != current_platform():
        raise PlatformSelectionError(
            f"This app is running on {current_platform()}, not {selected_platform}. "
            "HardwareMind inspects only the computer running the app; run it on the "
            "selected operating system to inspect that machine."
        )
