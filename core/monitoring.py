"""Read-only hardware queries used by the dashboard."""

import subprocess

PROBE_TIMEOUT_SECONDS = 3


def _read_lines(*command: str) -> list[str]:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=PROBE_TIMEOUT_SECONDS,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    return result.stdout.splitlines() if result.returncode == 0 else []


def read_gpu_names() -> list[str]:
    names = []
    for line in _read_lines("wmic", "path", "win32_VideoController", "get", "name"):
        name = line.strip()
        if name and name.lower() != "name" and name not in names:
            names.append(name)
    return names


def _reading(value: str, minimum: float, maximum: float) -> float | None:
    try:
        number = float(value)
    except ValueError:
        return None
    return number if minimum <= number <= maximum else None


def read_gpu_stats() -> tuple[float | None, float | None]:
    lines = _read_lines(
        "nvidia-smi", "--query-gpu=utilization.gpu,temperature.gpu", "--format=csv,noheader,nounits"
    )
    if not lines:
        return None, None
    usage, _, temperature = lines[0].partition(",")
    return _reading(usage, 0, 100), _reading(temperature, -10, 130)


def read_thermal_zone() -> float | None:
    lines = _read_lines(
        "wmic", r"/namespace:\\root\wmi", "PATH", "MSAcpi_ThermalZoneTemperature",
        "get", "CurrentTemperature", "/value",
    )
    readings = []
    for line in lines:
        key, _, raw = line.partition("=")
        if key.strip().lower() != "currenttemperature":
            continue
        try:
            celsius = int(raw) / 10 - 273.15
        except (ValueError, OverflowError):
            continue
        if -10 <= celsius <= 130:
            readings.append(celsius)
    return max(readings, default=None)
