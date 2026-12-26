"""Auto-discovery and validation for scenarios/<id>/scenario.yaml."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

REQUIRED_FIELDS = ("id", "name", "invariants", "profile", "workload", "expectations")


@dataclass(frozen=True)
class ScenarioSpec:
    id: str
    name: str
    invariants: list[str]
    profile: str
    workload: dict[str, Any]
    faults: list[dict[str, Any]]
    expectations: dict[str, Any]
    path: Path


def validate_scenario_dict(data: Any, path: Path) -> ScenarioSpec:
    if not isinstance(data, dict):
        raise ValueError(f"{path}: scenario.yaml must be a mapping")
    for field in REQUIRED_FIELDS:
        if field not in data:
            raise ValueError(f"{path}: missing required field '{field}'")
    if not isinstance(data["invariants"], list) or not data["invariants"]:
        raise ValueError(f"{path}: 'invariants' must be a non-empty list")
    faults = data.get("faults", [])
    if not isinstance(faults, list):
        raise ValueError(f"{path}: 'faults' must be a list")
    folder_id = path.parent.name
    if data["id"] != folder_id:
        raise ValueError(f"{path}: id '{data['id']}' must match folder name '{folder_id}'")
    return ScenarioSpec(
        id=str(data["id"]),
        name=str(data["name"]),
        invariants=[str(x) for x in data["invariants"]],
        profile=str(data["profile"]),
        workload=dict(data["workload"]),
        faults=list(faults),
        expectations=dict(data["expectations"]),
        path=path,
    )


def discover_scenarios(scenarios_dir: Path) -> list[ScenarioSpec]:
    if not scenarios_dir.exists():
        return []
    specs: list[ScenarioSpec] = []
    for yaml_path in sorted(scenarios_dir.glob("*/scenario.yaml")):
        raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
        specs.append(validate_scenario_dict(raw, yaml_path))
    return specs
