#!/usr/bin/env python3
"""Data Engineering Agent Factory — Automated Verification Engine CLI."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

VERIFIER_DIR = Path(__file__).resolve().parent
REPO_ROOT = VERIFIER_DIR.parent
sys.path.insert(0, str(VERIFIER_DIR))

from engine.adapters import ComposeEnv  # noqa: E402
from engine.discovery import discover_scenarios  # noqa: E402
from engine.proof import build_run_id, current_git_sha  # noqa: E402
from engine.runner import run_scenario  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="defactory",
        description="Automated Verification Engine for Data Engineering Agent Factory",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="Discover and list all scenarios")

    env_p = sub.add_parser("env", help="Manage ephemeral distributed test environment")
    env_sub = env_p.add_subparsers(dest="env_cmd", required=True)
    up_p = env_sub.add_parser("up", help="Start Docker Compose environment")
    up_p.add_argument("--profile", default="core")
    up_p.add_argument("--no-build", action="store_true")
    down_p = env_sub.add_parser("down", help="Stop Docker Compose environment")
    down_p.add_argument("-v", "--volumes", action="store_true")

    verify_p = sub.add_parser("verify", help="Run verification scenarios")
    verify_p.add_argument("--scenario", required=True, help="Scenario ID or 'all'")

    args = parser.parse_args(argv)
    scenarios_dir = REPO_ROOT / "scenarios"
    compose_file = REPO_ROOT / "infra" / "docker-compose.yml"

    if args.command == "list":
        specs = discover_scenarios(scenarios_dir)
        if not specs:
            print("No scenarios found.")
            return 1
        for s in specs:
            print(f"{s.id}\t[{', '.join(s.invariants)}]\t{s.name}")
        return 0

    if args.command == "env":
        env = ComposeEnv(compose_file)
        if args.env_cmd == "up":
            elapsed = env.up(build=not args.no_build)
            print(f"[PASS] Environment '{args.profile}' healthy in {elapsed:.1f}s")
            return 0
        if args.env_cmd == "down":
            env.down(volumes=args.volumes)
            print("[PASS] Environment torn down.")
            return 0

    if args.command == "verify":
        specs = discover_scenarios(scenarios_dir)
        selected = specs if args.scenario == "all" else [s for s in specs if s.id == args.scenario]
        if not selected:
            print(f"[FAIL] Unknown scenario: {args.scenario}", file=sys.stderr)
            return 1
        run_id = build_run_id(current_git_sha(REPO_ROOT))
        all_passed = True
        for spec in selected:
            passed, report_path = run_scenario(spec, REPO_ROOT, run_id=run_id)
            tag = "PASS" if passed else "FAIL"
            print(f"[{tag}] {spec.id} -> {report_path}")
            if not passed:
                all_passed = False
        return 0 if all_passed else 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
