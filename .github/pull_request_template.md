## Summary
<!-- Briefly describe what changed and which issue(s) this PR closes or references. -->
- Closes #

## Type of Change
- [ ] Pipeline / Worker (`services/`)
- [ ] Infra / CI (`infra/`, `.github/`)
- [ ] Verifier / Scenarios (`verifier/`, `scenarios/`)
- [ ] Agent Skills / MCP (`skills/`, `mcp/`)
- [ ] Documentation / ADR (`docs/`)

## Required Verification Checklist
- [ ] `python scripts/validate_contracts.py` passed
- [ ] `python scripts/validate_skills.py` passed
- [ ] `python -m unittest discover -s verifier/tests -v` passed
- [ ] `mvn -f services/pipeline-worker/pom.xml -B test` passed (if Java code changed)
- [ ] No thresholds in `scenarios/` or `baselines/` were weakened without explicit approval

## Proof Bundle (`summary.md` / `report.json`)
<!-- Paste summary.md or link run_id/status for pipeline, infra, or performance changes. -->
```text
N/A (or paste verification summary here)
```
