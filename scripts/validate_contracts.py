#!/usr/bin/env python3
"""Mechanical validator for ownership.yaml and contracts/event.schema.json.

Uses only the Python standard library so it runs anywhere with Python 3.10+.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OWNERSHIP_PATH = ROOT / "ownership.yaml"
SCHEMA_PATH = ROOT / "contracts" / "event.schema.json"
EXAMPLES_DIR = ROOT / "contracts" / "examples"


def parse_ownership_resources(text: str) -> list[dict[str, str]]:
    """Minimal parser for ownership.yaml resource blocks."""
    resources: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    in_readers = False
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        if re.match(r"^\s*-\s+name:\s*", line):
            if current is not None:
                resources.append(current)
            name = line.split(":", 1)[1].strip()
            current = {"name": name}
            in_readers = False
        elif current is not None:
            stripped = line.strip()
            if stripped.startswith("readers:"):
                in_readers = True
                continue
            if stripped.startswith("- ") and in_readers:
                current.setdefault("readers", "")
                continue
            in_readers = False
            if ":" in stripped:
                k, v = stripped.split(":", 1)
                current[k.strip()] = v.strip()
    if current is not None:
        resources.append(current)
    return resources


def validate_ownership() -> list[str]:
    errors: list[str] = []
    if not OWNERSHIP_PATH.exists():
        return [f"Missing {OWNERSHIP_PATH}"]
    resources = parse_ownership_resources(OWNERSHIP_PATH.read_text(encoding="utf-8"))
    if not resources:
        return ["ownership.yaml declares no resources"]
    seen: set[str] = set()
    for r in resources:
        name = r.get("name", "")
        if not name:
            errors.append("Resource entry missing name")
            continue
        if name in seen:
            errors.append(f"Duplicate resource name in ownership.yaml: {name}")
        seen.add(name)
        for field in ("type", "owner", "writer_module"):
            if not r.get(field):
                errors.append(f"Resource '{name}' missing required field '{field}'")
        writer = r.get("writer_module", "")
        if "," in writer or " " in writer:
            errors.append(f"Resource '{name}' must have a single writer_module, got '{writer}'")
    return errors


def validate_event_against_schema(event: object, schema: dict) -> list[str]:
    errors: list[str] = []
    if not isinstance(event, dict):
        return ["event must be a JSON object"]
    required = schema.get("required", [])
    props = schema.get("properties", {})
    for field in required:
        if field not in event:
            errors.append(f"missing required field '{field}'")
    if schema.get("additionalProperties") is False:
        extra = set(event.keys()) - set(props.keys())
        if extra:
            errors.append(f"unexpected fields: {sorted(extra)}")
    for key, rule in props.items():
        if key not in event:
            continue
        val = event[key]
        t = rule.get("type")
        if t == "string":
            if not isinstance(val, str):
                errors.append(f"'{key}' must be string")
                continue
            if "minLength" in rule and len(val) < rule["minLength"]:
                errors.append(f"'{key}' shorter than minLength {rule['minLength']}")
            if "maxLength" in rule and len(val) > rule["maxLength"]:
                errors.append(f"'{key}' longer than maxLength {rule['maxLength']}")
            if "enum" in rule and val not in rule["enum"]:
                errors.append(f"'{key}' value '{val}' not in {rule['enum']}")
            if "pattern" in rule and not re.match(rule["pattern"], val):
                errors.append(f"'{key}' value '{val}' does not match {rule['pattern']}")
            if rule.get("format") == "date-time":
                try:
                    datetime.fromisoformat(val.replace("Z", "+00:00"))
                except ValueError:
                    errors.append(f"'{key}' value '{val}' is not a valid ISO-8601 date-time")
        elif t == "integer":
            if not isinstance(val, int) or isinstance(val, bool):
                errors.append(f"'{key}' must be integer")
                continue
            if "minimum" in rule and val < rule["minimum"]:
                errors.append(f"'{key}' value {val} < minimum {rule['minimum']}")
    return errors


def validate_contracts() -> list[str]:
    errors: list[str] = []
    if not SCHEMA_PATH.exists():
        return [f"Missing {SCHEMA_PATH}"]
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    for ex in sorted(EXAMPLES_DIR.glob("*.json")):
        payload = json.loads(ex.read_text(encoding="utf-8"))
        issues = validate_event_against_schema(payload, schema)
        if ex.name.startswith("valid-") and issues:
            errors.append(f"{ex.name} should be VALID, got: {issues}")
        elif ex.name.startswith("invalid-") and not issues:
            errors.append(f"{ex.name} should be INVALID, but passed schema validation")
    return errors


def main() -> int:
    all_errors = validate_ownership() + validate_contracts()
    if all_errors:
        for err in all_errors:
            print(f"[FAIL] {err}", file=sys.stderr)
        return 1
    print("[PASS] ownership.yaml and contracts/event.schema.json validated successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
