#!/usr/bin/env python3
"""Mechanical validator for skills/<name>/SKILL.md frontmatter and required sections."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"
REQUIRED_SECTIONS = ("## When to use", "## Checklist", "## Required Verification")


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    match = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n(.*)$", text, flags=re.DOTALL)
    if not match:
        raise ValueError("missing valid YAML frontmatter block (--- ... ---)")
    raw_fm, body = match.group(1), match.group(2)
    meta: dict[str, str] = {}
    for line in raw_fm.splitlines():
        if not line.strip():
            continue
        if ":" not in line:
            raise ValueError(f"invalid frontmatter line: {line!r}")
        k, v = line.split(":", 1)
        meta[k.strip()] = v.strip()
    return meta, body


def validate_all_skills() -> list[str]:
    errors: list[str] = []
    if not SKILLS_DIR.exists():
        return [f"Missing {SKILLS_DIR}"]
    skill_files = sorted(SKILLS_DIR.glob("*/SKILL.md"))
    if not skill_files:
        return ["No skills found under skills/*/SKILL.md"]

    for path in skill_files:
        folder = path.parent.name
        text = path.read_text(encoding="utf-8")
        try:
            meta, body = parse_frontmatter(text)
        except ValueError as exc:
            errors.append(f"{path.relative_to(ROOT)}: {exc}")
            continue
        name = meta.get("name", "")
        desc = meta.get("description", "")
        if name != folder:
            errors.append(f"{path.relative_to(ROOT)}: frontmatter name '{name}' must match folder '{folder}'")
        if len(desc) < 20:
            errors.append(f"{path.relative_to(ROOT)}: description must be at least 20 characters")
        for section in REQUIRED_SECTIONS:
            if section not in body:
                errors.append(f"{path.relative_to(ROOT)}: missing required section '{section}'")
    return errors


def main() -> int:
    errs = validate_all_skills()
    if errs:
        for e in errs:
            print(f"[FAIL] {e}", file=sys.stderr)
        return 1
    count = len(list(SKILLS_DIR.glob("*/SKILL.md")))
    print(f"[PASS] Validated {count} skills under skills/*/SKILL.md.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
