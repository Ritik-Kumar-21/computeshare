"""System resource monitoring module using psutil."""

import platform
from typing import Any, Dict

import psutil


# Prime CPU percent sampling once at module import
psutil.cpu_percent(interval=None)


def collect_system_profile() -> Dict[str, Any]:
    """Collect static hardware/OS capabilities and initial live telemetry."""
    vm = psutil.virtual_memory()
    cores = psutil.cpu_count(logical=True) or 1
    cpu_pct = psutil.cpu_percent(interval=0.1)

    return {
        "os_name": platform.system() or "Unknown",
        "os_version": platform.release() or platform.version(),
        "architecture": platform.machine() or "unknown",
        "cpu_cores": int(cores),
        "total_memory_mb": round(vm.total / (1024.0 * 1024.0), 2),
        "available_memory_mb": round(vm.available / (1024.0 * 1024.0), 2),
        "cpu_utilization": round(float(cpu_pct), 2),
        "memory_utilization": round(float(vm.percent), 2),
    }


def collect_live_telemetry(active_chunks_count: int = 0) -> Dict[str, Any]:
    """Collect real-time CPU and RAM telemetry via psutil."""
    vm = psutil.virtual_memory()
    cpu_pct = psutil.cpu_percent(interval=None)
    status = "busy" if active_chunks_count > 0 else "idle"

    return {
        "cpu_utilization": round(float(cpu_pct), 2),
        "available_memory_mb": round(vm.available / (1024.0 * 1024.0), 2),
        "memory_utilization": round(float(vm.percent), 2),
        "active_chunks_count": int(active_chunks_count),
        "status": status,
    }
