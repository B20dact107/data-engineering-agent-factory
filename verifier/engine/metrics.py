"""Performance metrics parser and sampler (Actuator Prometheus + Docker stats)."""
from __future__ import annotations

import math
import re
import statistics
import subprocess
import urllib.request
from typing import Any

PROM_LINE_RE = re.compile(
    r"^(?P<name>[a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{(?P<labels>[^}]*)\})?\s+(?P<value>[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?|NaN|\+Inf|-Inf)$"
)
LABEL_RE = re.compile(r'([a-zA-Z_][a-zA-Z0-9_]*)="([^"]*)"')


def parse_prometheus_text(text: str) -> list[tuple[str, dict[str, str], float]]:
    samples: list[tuple[str, dict[str, str], float]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        match = PROM_LINE_RE.match(line)
        if not match:
            continue
        value = float(match.group("value"))
        if math.isnan(value) or math.isinf(value):
            continue
        labels_raw = match.group("labels") or ""
        labels = {k: v for k, v in LABEL_RE.findall(labels_raw)}
        samples.append((match.group("name"), labels, value))
    return samples


def _sum_metric(samples: list[tuple[str, dict[str, str], float]], metric_name: str) -> float:
    return sum(v for name, _labels, v in samples if name == metric_name)


def _quantile_ms(
    samples: list[tuple[str, dict[str, str], float]],
    metric_name: str,
    quantile: str,
) -> float:
    for name, labels, value in samples:
        if name == metric_name and labels.get("quantile") == quantile:
            return round(value * 1000.0, 2)
    return 0.0


def extract_worker_metrics(prom_text: str) -> dict[str, float]:
    """Extract Micrometer Prometheus metrics exposed by pipeline-worker."""
    samples = parse_prometheus_text(prom_text)
    processed = _sum_metric(samples, "defactory_events_processed_total")
    duplicate = _sum_metric(samples, "defactory_events_duplicate_total")
    dlq = _sum_metric(samples, "defactory_events_dlq_total")
    gc_pause_max_s = max(
        (v for name, _labels, v in samples if name == "jvm_gc_pause_seconds_max"),
        default=0.0,
    )
    jvm_mem_bytes = _sum_metric(samples, "jvm_memory_used_bytes")

    return {
        "processed_total": processed,
        "duplicate_total": duplicate,
        "dlq_total": dlq,
        "e2e_latency_p50_ms": _quantile_ms(samples, "defactory_events_e2e_latency_seconds", "0.5"),
        "e2e_latency_p95_ms": _quantile_ms(samples, "defactory_events_e2e_latency_seconds", "0.95"),
        "e2e_latency_p99_ms": _quantile_ms(samples, "defactory_events_e2e_latency_seconds", "0.99"),
        "gc_pause_max_ms": round(gc_pause_max_s * 1000.0, 2),
        "jvm_memory_used_mb": round(jvm_mem_bytes / (1024.0 * 1024.0), 2),
    }


def fetch_actuator_prometheus(url: str = "http://localhost:18080/actuator/prometheus") -> str:
    with urllib.request.urlopen(url, timeout=5) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse_memory_mb(raw_mem: str) -> float:
    """Parse docker stats memory string like '412.5MiB / 768MiB' -> 412.5."""
    used = raw_mem.split("/", 1)[0].strip()
    match = re.match(r"^([\d.]+)\s*([KMG]?i?B)$", used, flags=re.IGNORECASE)
    if not match:
        return 0.0
    value = float(match.group(1))
    unit = match.group(2).lower()
    if unit in ("b",):
        return round(value / (1024.0 * 1024.0), 2)
    if unit in ("kb", "kib"):
        return round(value / 1024.0, 2)
    if unit in ("mb", "mib"):
        return round(value, 2)
    if unit in ("gb", "gib"):
        return round(value * 1024.0, 2)
    return 0.0


def parse_cpu_percent(raw_cpu: str) -> float:
    cleaned = raw_cpu.strip().rstrip("%")
    try:
        return round(float(cleaned), 2)
    except ValueError:
        return 0.0


def sample_docker_container_stats(container_name: str) -> tuple[float, float]:
    """Sample single (cpu_percent, memory_mb) reading from docker stats."""
    proc = subprocess.run(
        ["docker", "stats", "--no-stream", "--format", "{{.CPUPerc}}|{{.MemUsage}}", container_name],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or "|" not in proc.stdout:
        return (0.0, 0.0)
    cpu_raw, mem_raw = proc.stdout.strip().splitlines()[0].split("|", 1)
    return (parse_cpu_percent(cpu_raw), parse_memory_mb(mem_raw))


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 2)


def compute_run_metrics(
    *,
    before: dict[str, float],
    after: dict[str, float],
    duration_seconds: float,
    cpu_samples: list[float],
    memory_samples_mb: list[float],
    expected_poison_delta: float = 0.0,
) -> dict[str, float]:
    processed_delta = max(0.0, after.get("processed_total", 0.0) - before.get("processed_total", 0.0))
    dlq_delta = max(0.0, after.get("dlq_total", 0.0) - before.get("dlq_total", 0.0))
    unexpected_errors = max(0.0, dlq_delta - expected_poison_delta)
    total_attempts = processed_delta + unexpected_errors
    error_rate_pct = (unexpected_errors / total_attempts * 100.0) if total_attempts > 0 else 0.0
    throughput = (processed_delta / duration_seconds) if duration_seconds > 0 else 0.0
    mem_peak = max(memory_samples_mb) if memory_samples_mb else after.get("jvm_memory_used_mb", 0.0)

    return {
        "throughput_msg_per_sec": round(throughput, 2),
        "e2e_latency_p50_ms": round(after.get("e2e_latency_p50_ms", 0.0), 2),
        "e2e_latency_p95_ms": round(after.get("e2e_latency_p95_ms", 0.0), 2),
        "e2e_latency_p99_ms": round(after.get("e2e_latency_p99_ms", 0.0), 2),
        "cpu_p95_percent": percentile(cpu_samples, 95.0),
        "memory_peak_mb": round(mem_peak, 2),
        "gc_pause_max_ms": round(after.get("gc_pause_max_ms", 0.0), 2),
        "error_rate_percent": round(error_rate_pct, 4),
    }


def median_metrics(runs: list[dict[str, float]]) -> dict[str, float]:
    """Compute per-metric median across multiple runs to reduce dev/CI noise."""
    if not runs:
        return {}
    keys = sorted({k for r in runs for k in r.keys()})
    return {k: round(float(statistics.median(r[k] for r in runs if k in r)), 4) for k in keys}
