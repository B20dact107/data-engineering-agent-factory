"""Steady-state load runner for S04-load-baseline-regression."""
from __future__ import annotations

import threading
import time
from typing import Any

from .adapters import ComposeEnv
from .metrics import (
    compute_run_metrics,
    extract_worker_metrics,
    fetch_actuator_prometheus,
    median_metrics,
    sample_docker_container_stats,
)
from .workload import generate_workload


def _run_single_load_window(
    env: ComposeEnv,
    *,
    seed: int,
    batch_events: int,
    measure_seconds: float,
    worker_container: str,
    prom_url: str,
) -> dict[str, float]:
    before = extract_worker_metrics(fetch_actuator_prometheus(prom_url))
    cpu_samples: list[float] = []
    mem_samples: list[float] = []
    stop_event = threading.Event()

    def _sampler() -> None:
        while not stop_event.is_set():
            cpu, mem = sample_docker_container_stats(worker_container)
            if cpu > 0 or mem > 0:
                cpu_samples.append(cpu)
                mem_samples.append(mem)
            stop_event.wait(2.0)

    sampler_thread = threading.Thread(target=_sampler, daemon=True)
    sampler_thread.start()
    start = time.monotonic()
    batch_idx = 0
    try:
        while time.monotonic() - start < measure_seconds:
            bundle = generate_workload(
                seed=seed + batch_idx,
                valid_events=batch_events,
                duplicate_ratio=0.0,
                poison_events=0,
                only_purchase=True,
            )
            env.publish_kafka_messages("events.raw", bundle.messages)
            batch_idx += 1
    finally:
        elapsed = time.monotonic() - start
        stop_event.set()
        sampler_thread.join(timeout=3.0)

    after = extract_worker_metrics(fetch_actuator_prometheus(prom_url))
    return compute_run_metrics(
        before=before,
        after=after,
        duration_seconds=elapsed,
        cpu_samples=cpu_samples,
        memory_samples_mb=mem_samples,
    )


def execute_load_scenario(
    env: ComposeEnv,
    *,
    workload_cfg: dict[str, Any],
    worker_container: str = "defactory-core-pipeline-worker-1",
    prom_url: str = "http://localhost:18080/actuator/prometheus",
) -> tuple[dict[str, float], list[dict[str, float]]]:
    base_seed = int(workload_cfg.get("seed", 20261231))
    warmup_s = float(workload_cfg.get("warmup_seconds", 15))
    measure_s = float(workload_cfg.get("measure_seconds", 60))
    runs_count = max(1, int(workload_cfg.get("runs", 3)))
    batch_events = int(workload_cfg.get("batch_events", 500))

    # Warm-up eliminates cold JIT / HikariCP / Kafka metadata bias
    _run_single_load_window(
        env,
        seed=base_seed - 1000,
        batch_events=batch_events,
        measure_seconds=warmup_s,
        worker_container=worker_container,
        prom_url=prom_url,
    )

    per_run: list[dict[str, float]] = []
    for idx in range(runs_count):
        run_metrics = _run_single_load_window(
            env,
            seed=base_seed + idx * 1000,
            batch_events=batch_events,
            measure_seconds=measure_s,
            worker_container=worker_container,
            prom_url=prom_url,
        )
        per_run.append(run_metrics)

    return median_metrics(per_run), per_run
