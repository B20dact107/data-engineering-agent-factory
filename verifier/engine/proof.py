"""Proof bundle writer (report.json, summary.md, logs)."""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def build_run_id(git_sha: str) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    short_sha = (git_sha or "local")[:7]
    return f"{ts}-{short_sha}"


def current_git_sha(repo_root: Path) -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=repo_root,
            text=True,
            stderr=subprocess.DEVNULL,
        )
        return out.strip()
    except Exception:
        return "unknown"


def render_summary_md(report: dict[str, Any]) -> str:
    lines = [
        f"# Verification Report — `{report['scenario_id']}`",
        "",
        f"- **Run ID:** `{report['run_id']}`",
        f"- **Git SHA:** `{report['git_sha']}`",
        f"- **Profile:** `{report['profile']}`",
        f"- **Status:** **{report['status']}**",
        f"- **Duration:** `{report['duration_seconds']}s`",
        "",
        "## Invariants",
        "",
        "| Invariant | Status | Expected | Actual |",
        "|---|---|---|---|",
    ]
    for inv in report.get("invariants", []):
        exp = json.dumps(inv["expected"], ensure_ascii=False)
        act = json.dumps(inv["actual"], ensure_ascii=False)
        lines.append(f"| `{inv['id']}` | **{inv['status']}** | `{exp}` | `{act}` |")

    metrics = report.get("metrics") or {}
    if metrics:
        lines.extend(["", "## Metrics", ""])
        for k, v in metrics.items():
            lines.append(f"- **{k}:** `{v}`")

    baseline_diff = report.get("baseline_diff")
    if baseline_diff and baseline_diff.get("checks"):
        lines.extend(
            [
                "",
                "## Baseline Diff",
                "",
                "| Metric | Baseline | Actual | Delta % | Limit | Status |",
                "|---|---|---|---|---|---|",
            ]
        )
        for chk in baseline_diff["checks"]:
            lines.append(
                f"| `{chk['metric']}` | `{chk['baseline']}` | `{chk['actual']}` | "
                f"`{chk['delta_pct']}%` | `{chk['allowed_limit']}` | **{chk['status']}** |"
            )
    lines.append("")
    return "\n".join(lines)


def write_proof_bundle(
    *,
    artifacts_root: Path,
    run_id: str,
    git_sha: str,
    scenario_id: str,
    profile: str,
    duration_seconds: float,
    invariant_results: list[dict[str, Any]],
    metrics: dict[str, Any],
    ground_truth: dict[str, Any] | None = None,
    logs: dict[str, str] | None = None,
    baseline_diff: dict[str, Any] | None = None,
) -> Path:
    run_dir = artifacts_root / run_id / scenario_id
    run_dir.mkdir(parents=True, exist_ok=True)

    status = "PASS" if invariant_results and all(r["status"] == "PASS" for r in invariant_results) else "FAIL"
    evidence_paths: dict[str, str] = {
        "summary_md": str((run_dir / "summary.md").as_posix()),
    }

    if ground_truth is not None:
        gt_path = run_dir / "ground_truth.json"
        gt_path.write_text(json.dumps(ground_truth, indent=2, ensure_ascii=False), encoding="utf-8")
        evidence_paths["ground_truth_json"] = str(gt_path.as_posix())

    if metrics:
        metrics_path = run_dir / "metrics.json"
        metrics_path.write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
        evidence_paths["metrics_json"] = str(metrics_path.as_posix())

    if logs:
        logs_dir = run_dir / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        for name, content in logs.items():
            log_file = logs_dir / f"{name}.log"
            log_file.write_text(content, encoding="utf-8")
            evidence_paths[f"{name}_log"] = str(log_file.as_posix())

    report = {
        "run_id": run_id,
        "git_sha": git_sha,
        "scenario_id": scenario_id,
        "profile": profile,
        "status": status,
        "duration_seconds": round(duration_seconds, 2),
        "invariants": invariant_results,
        "metrics": metrics,
        "baseline_diff": baseline_diff,
        "evidence_paths": evidence_paths,
    }

    (run_dir / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (run_dir / "summary.md").write_text(render_summary_md(report), encoding="utf-8")
    return run_dir / "report.json"
