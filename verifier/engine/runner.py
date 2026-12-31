"""Scenario execution orchestrator for the Automated Verification Engine."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from .adapters import ClickHouseClient, ComposeEnv, ToxiproxyClient, build_toxic_payload
from .discovery import ScenarioSpec
from .evaluator import ActualSnapshot, evaluate_invariants
from .perf_runner import execute_load_scenario
from .proof import build_run_id, current_git_sha, write_proof_bundle
from .regression import evaluate_regression, load_baseline
from .workload import generate_workload, hour_bucket_key

CORE_SERVICES = ["kafka", "postgres", "clickhouse", "toxiproxy", "pipeline-worker", "prometheus"]


def _wait_for_drain(
    env: ComposeEnv,
    *,
    expected_valid: int,
    timeout_s: float,
) -> float:
    """Wait using lightweight psql checks (avoiding spawning Kafka JVM every second)."""
    start = time.monotonic()
    last_lag_check = 0.0
    while time.monotonic() - start < timeout_s:
        cnt_raw = env.psql_query("SELECT COUNT(*) FROM processed_events;")
        pending_raw = env.psql_query("SELECT COUNT(*) FROM outbox_events WHERE status = 'PENDING';")
        pg_cnt = int(cnt_raw[0]) if cnt_raw else 0
        pending = int(pending_raw[0]) if pending_raw else 0
        now = time.monotonic()
        if pg_cnt >= expected_valid and pending == 0 and (now - last_lag_check >= 3.0):
            last_lag_check = now
            lag = env.consumer_lag()
            if lag == 0:
                return time.monotonic() - start
        time.sleep(1.0)
    return time.monotonic() - start


def _prepare_clean_scenario_state(env: ComposeEnv, ch: ClickHouseClient) -> None:
    """Isolate each scenario so leftover Kafka offsets or DB rows never bleed across runs."""
    env.stop_service("pipeline-worker", timeout_s=10)
    # Retry briefly in case Kafka coordinator is still finalizing leave-group
    for attempt in range(5):
        try:
            env.reset_consumer_offset("pipeline-worker", "events.raw", to_latest=True)
            break
        except Exception:
            if attempt == 4:
                raise
            time.sleep(2.0)
    env.psql_query("TRUNCATE TABLE processed_events, merchant_stats, outbox_events;")
    ch.execute("TRUNCATE TABLE defactory.event_facts")
    env.start_service("pipeline-worker")
    env.wait_for_http_health(timeout_s=90.0)


def _collect_snapshot(
    env: ComposeEnv,
    ch: ClickHouseClient,
    *,
    recovery_seconds: float,
    ch_wait_seconds: float = 30.0,
    expected_valid_count: int = 0,
) -> ActualSnapshot:
    # Single consistent query avoids skew between count(*) and event_id list
    pg_rows = env.psql_query("SELECT event_id FROM processed_events;")
    pg_total_rows = len(pg_rows)
    pg_ids = set(pg_rows)

    pg_buckets: dict[str, dict[str, int]] = {}
    for row in env.psql_query(
        "SELECT merchant_id, to_char(hour_bucket AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"'), "
        "event_count, total_amount_minor FROM merchant_stats;"
    ):
        merchant_id, hb, cnt, amt = row.split(",")
        pg_buckets[f"{merchant_id}|{hb}"] = {"event_count": int(cnt), "total_amount_minor": int(amt)}

    dlq_keys = env.read_dlq_keys()

    # Wait briefly for async outbox relay -> ClickHouse eventual consistency
    deadline = time.monotonic() + ch_wait_seconds
    ch_rows: list[dict[str, Any]] = []
    while time.monotonic() < deadline:
        ch_rows = ch.query_json("SELECT event_id FROM defactory.event_facts FINAL")
        if len({r["event_id"] for r in ch_rows}) >= expected_valid_count:
            break
        time.sleep(1.5)

    ch_distinct = {str(r["event_id"]) for r in ch_rows}
    ch_buckets: dict[str, dict[str, int]] = {}
    for r in ch.query_json(
        "SELECT merchant_id, toString(hour_bucket) AS hb, count() AS cnt, sum(amount_minor) AS amt "
        "FROM defactory.event_facts FINAL GROUP BY merchant_id, hour_bucket"
    ):
        iso_hb = hour_bucket_key(str(r["hb"]).replace(" ", "T") + "Z")
        ch_buckets[f"{r['merchant_id']}|{iso_hb}"] = {
            "event_count": int(r["cnt"]),
            "total_amount_minor": int(r["amt"]),
        }

    return ActualSnapshot(
        pg_event_ids=pg_ids,
        pg_total_rows=pg_total_rows,
        pg_buckets=pg_buckets,
        dlq_keys_or_ids=dlq_keys,
        ch_distinct_event_ids=ch_distinct,
        ch_total_rows_final=len(ch_rows),
        ch_buckets=ch_buckets,
        recovery_seconds=recovery_seconds,
    )


def run_scenario(spec: ScenarioSpec, repo_root: Path, run_id: str | None = None) -> tuple[bool, Path]:
    compose_file = repo_root / "infra" / "docker-compose.yml"
    artifacts_root = repo_root / "artifacts"
    git_sha = current_git_sha(repo_root)
    active_run_id = run_id or build_run_id(git_sha)
    env = ComposeEnv(compose_file)
    ch = ClickHouseClient()
    toxi = ToxiproxyClient()

    start_time = time.monotonic()
    logs: dict[str, str] | None = None
    ground_truth: dict[str, Any] | None = None
    metrics: dict[str, Any] = {}
    baseline_diff: dict[str, Any] | None = None

    if spec.id == "S00-env-bootstrap":
        env.down(volumes=True)
        bootstrap_s = env.up(build=True)
        healthy = env.check_all_healthy()
        snapshot = ActualSnapshot(
            pg_event_ids=set(),
            pg_total_rows=0,
            pg_buckets={},
            dlq_keys_or_ids=set(),
            ch_distinct_event_ids=set(),
            ch_total_rows_final=0,
            ch_buckets={},
            bootstrap_seconds=bootstrap_s,
            all_services_healthy=healthy,
        )
        metrics["bootstrap_seconds"] = round(bootstrap_s, 2)
        results = evaluate_invariants(
            invariants=spec.invariants,
            ground_truth={},
            snapshot=snapshot,
            expectations=spec.expectations,
        )
    elif spec.id == "S04-load-baseline-regression":
        _prepare_clean_scenario_state(env, ch)
        median_perf, _per_run = execute_load_scenario(env, workload_cfg=spec.workload)
        metrics = dict(median_perf)
        baseline_rel = str(spec.expectations.get("baseline_file", "baselines/S04-load-baseline-regression.json"))
        baseline_data = load_baseline(repo_root / baseline_rel)
        results, baseline_diff = evaluate_regression(
            invariants=spec.invariants,
            baseline=baseline_data,
            current_metrics=median_perf,
            expectations=spec.expectations,
        )
    else:
        workload_cfg = spec.workload
        bundle = generate_workload(
            seed=int(workload_cfg.get("seed", 20261226)),
            valid_events=int(workload_cfg.get("valid_events", 1000)),
            duplicate_ratio=float(workload_cfg.get("duplicate_ratio", 0.0)),
            poison_events=int(workload_cfg.get("poison_events", 0)),
            only_purchase=bool(workload_cfg.get("only_purchase", False)),
        )
        ground_truth = bundle.ground_truth

        # Reset Kafka consumer offset + DB tables cleanly for isolated scenario verification
        _prepare_clean_scenario_state(env, ch)
        expected_valid_count = int(bundle.ground_truth["valid_event_count"])
        max_recovery = float(spec.expectations.get("max_recovery_seconds", 90))

        active_toxics: list[tuple[str, str]] = []
        toxiproxy_faults = [f for f in spec.faults if f.get("type") == "toxiproxy_fault"]
        for fault in toxiproxy_faults:
            proxy = str(fault.get("proxy", "postgres"))
            toxic_name = f"{spec.id}-{proxy}"
            payload = build_toxic_payload(
                name=toxic_name,
                toxic_type=str(fault.get("toxic_type", "latency")),
                attributes=dict(fault.get("attributes", {"latency": 800, "jitter": 200})),
            )
            toxi.add_toxic(proxy, payload)
            active_toxics.append((proxy, toxic_name))

        try:
            env.publish_kafka_messages("events.raw", bundle.messages)

            recovery_s = 0.0
            for fault in spec.faults:
                ftype = fault.get("type")
                if ftype == "container_kill":
                    target = str(fault.get("target", "pipeline-worker"))
                    ratio = float(fault.get("trigger", {}).get("consumed_ratio_gte", 0.35))
                    expected_n = max(1, int(expected_valid_count * ratio))
                    deadline = time.monotonic() + 30.0
                    while time.monotonic() < deadline:
                        cnt_raw = env.psql_query("SELECT COUNT(*) FROM processed_events;")
                        if cnt_raw and int(cnt_raw[0]) >= expected_n:
                            break
                        time.sleep(0.25)
                    env.kill_service(target, str(fault.get("signal", "SIGKILL")))
                    time.sleep(float(fault.get("restart_after_seconds", 3)))
                    env.start_service(target)
                    recovery_s = _wait_for_drain(env, expected_valid=expected_valid_count, timeout_s=max_recovery)
                elif ftype == "offset_reset":
                    shift = int(fault.get("shift_by", -250))
                    _wait_for_drain(env, expected_valid=expected_valid_count, timeout_s=max_recovery)
                    env.kill_service("pipeline-worker", "SIGTERM")
                    time.sleep(2.0)
                    env.reset_consumer_offset("pipeline-worker", "events.raw", shift_by=shift)
                    env.start_service("pipeline-worker")
                    recovery_s = _wait_for_drain(env, expected_valid=expected_valid_count, timeout_s=max_recovery)
                elif ftype == "toxiproxy_fault":
                    time.sleep(float(fault.get("duration_seconds", 8)))
                    proxy = str(fault.get("proxy", "postgres"))
                    toxic_name = f"{spec.id}-{proxy}"
                    toxi.remove_toxic(proxy, toxic_name)
                    if (proxy, toxic_name) in active_toxics:
                        active_toxics.remove((proxy, toxic_name))
        finally:
            for proxy, toxic_name in active_toxics:
                toxi.remove_toxic(proxy, toxic_name)

        if toxiproxy_faults:
            recovery_s = _wait_for_drain(env, expected_valid=expected_valid_count, timeout_s=max_recovery)

        if recovery_s == 0.0:
            recovery_s = _wait_for_drain(env, expected_valid=expected_valid_count, timeout_s=max_recovery)

        snapshot = _collect_snapshot(
            env,
            ch,
            recovery_seconds=recovery_s,
            ch_wait_seconds=float(spec.expectations.get("ch_eventual_sync_seconds", 30)),
            expected_valid_count=int(bundle.ground_truth["valid_event_count"]),
        )
        metrics["recovery_seconds"] = round(recovery_s, 2)
        metrics["pg_total_rows"] = snapshot.pg_total_rows
        metrics["ch_distinct_rows"] = len(snapshot.ch_distinct_event_ids)
        results = evaluate_invariants(
            invariants=spec.invariants,
            ground_truth=bundle.ground_truth,
            snapshot=snapshot,
            expectations=spec.expectations,
        )

    passed = all(r["status"] == "PASS" for r in results)
    if not passed:
        logs = env.collect_logs(CORE_SERVICES)

    report_path = write_proof_bundle(
        artifacts_root=artifacts_root,
        run_id=active_run_id,
        git_sha=git_sha,
        scenario_id=spec.id,
        profile=spec.profile,
        duration_seconds=time.monotonic() - start_time,
        invariant_results=results,
        metrics=metrics,
        ground_truth=ground_truth,
        logs=logs,
        baseline_diff=baseline_diff,
    )
    return passed, report_path
