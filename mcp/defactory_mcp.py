#!/usr/bin/env python3
"""Zero-dependency MCP stdio server (JSON-RPC 2.0) for Data Engineering Agent Factory.

Exposes:
  - list_scenarios
  - run_scenario
  - get_report
  - diff_baseline
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
VERIFIER_DIR = REPO_ROOT / "verifier"
sys.path.insert(0, str(VERIFIER_DIR))

from engine.discovery import discover_scenarios  # noqa: E402
from engine.regression import evaluate_regression, load_baseline  # noqa: E402

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "defactory-mcp", "version": "0.1.0"}

TOOLS = [
    {
        "name": "list_scenarios",
        "description": "Discover and list all verification scenarios under scenarios/*/scenario.yaml.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "run_scenario",
        "description": "Execute an Automated Verification Engine scenario by exact scenario ID (or 'all').",
        "inputSchema": {
            "type": "object",
            "required": ["scenario"],
            "properties": {"scenario": {"type": "string", "minLength": 1}},
            "additionalProperties": False,
        },
    },
    {
        "name": "get_report",
        "description": "Read a report.json proof bundle from artifacts/ (path-traversal safe).",
        "inputSchema": {
            "type": "object",
            "required": ["scenario"],
            "properties": {
                "scenario": {"type": "string", "minLength": 1},
                "run_id": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "diff_baseline",
        "description": "Compare supplied performance metrics against baselines/<scenario>.json for INV-04/INV-05.",
        "inputSchema": {
            "type": "object",
            "required": ["scenario", "metrics"],
            "properties": {
                "scenario": {"type": "string", "minLength": 1},
                "metrics": {"type": "object"},
            },
            "additionalProperties": False,
        },
    },
]


def _safe_child(base: Path, *parts: str) -> Path:
    resolved_base = base.resolve()
    target = (resolved_base.joinpath(*parts)).resolve()
    if resolved_base not in target.parents and target != resolved_base:
        raise ValueError("path traversal rejected")
    return target


def _text_result(payload: Any, is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, indent=2, ensure_ascii=False)}],
        "isError": is_error,
    }


def call_tool(name: str, args: dict[str, Any], repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    scenarios_dir = repo_root / "scenarios"
    specs = {s.id: s for s in discover_scenarios(scenarios_dir)}

    if name == "list_scenarios":
        return _text_result(
            [
                {"id": s.id, "name": s.name, "invariants": s.invariants, "profile": s.profile}
                for s in specs.values()
            ]
        )

    if name == "run_scenario":
        scenario_id = str(args.get("scenario", ""))
        if scenario_id != "all" and scenario_id not in specs:
            return _text_result({"error": f"Unknown scenario: {scenario_id}"}, is_error=True)
        proc = subprocess.run(
            [sys.executable, str(repo_root / "verifier" / "defactory.py"), "verify", "--scenario", scenario_id],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        return _text_result(
            {
                "exit_code": proc.returncode,
                "stdout": proc.stdout.strip(),
                "stderr": proc.stderr.strip(),
            },
            is_error=(proc.returncode != 0),
        )

    if name == "get_report":
        scenario_id = str(args.get("scenario", ""))
        run_id = args.get("run_id")
        artifacts_dir = repo_root / "artifacts"
        if not artifacts_dir.exists():
            return _text_result({"error": "No artifacts/ directory found"}, is_error=True)
        try:
            if run_id:
                report_path = _safe_child(artifacts_dir, str(run_id), scenario_id, "report.json")
            else:
                matches = sorted(artifacts_dir.glob(f"*/{scenario_id}/report.json"))
                if not matches:
                    return _text_result({"error": f"No report found for scenario: {scenario_id}"}, is_error=True)
                report_path = _safe_child(artifacts_dir, *matches[-1].relative_to(artifacts_dir).parts)
        except ValueError as exc:
            return _text_result({"error": str(exc)}, is_error=True)
        if not report_path.exists():
            return _text_result({"error": f"Report not found: {report_path}"}, is_error=True)
        return _text_result(json.loads(report_path.read_text(encoding="utf-8")))

    if name == "diff_baseline":
        scenario_id = str(args.get("scenario", ""))
        metrics = args.get("metrics")
        if scenario_id not in specs or not isinstance(metrics, dict):
            return _text_result({"error": "Valid scenario ID and metrics object are required"}, is_error=True)
        try:
            baseline_path = _safe_child(repo_root / "baselines", f"{scenario_id}.json")
            baseline = load_baseline(baseline_path)
        except (ValueError, FileNotFoundError) as exc:
            return _text_result({"error": str(exc)}, is_error=True)
        results, diff = evaluate_regression(
            invariants=specs[scenario_id].invariants,
            baseline=baseline,
            current_metrics=metrics,
            expectations=specs[scenario_id].expectations,
        )
        return _text_result({"invariants": results, "baseline_diff": diff})

    return _text_result({"error": f"Unknown tool: {name}"}, is_error=True)


def handle_request(req: dict[str, Any], repo_root: Path = REPO_ROOT) -> dict[str, Any] | None:
    method = req.get("method")
    req_id = req.get("id")
    params = req.get("params") or {}

    # Notifications have no id and expect no response
    if req_id is None:
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        result = call_tool(str(params.get("name", "")), dict(params.get("arguments") or {}), repo_root=repo_root)
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> int:
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            req = json.loads(raw)
        except json.JSONDecodeError as exc:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue
        resp = handle_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
