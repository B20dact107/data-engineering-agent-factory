# Contributing to Data Engineering Agent Factory

Thank you for contributing! This repository follows **Dune-for-Data** boundaries and a **Verification-First** workflow.

## Workflow
1. Create a focused branch (`feat/...`, `fix/...`, `docs/...`, `skill/...`, `scenario/...`).
2. Keep commits small and atomic using Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
3. Follow isolated extensions:
   - New agent skill: `skills/<name>/SKILL.md` (validated by `scripts/validate_skills.py`).
   - New verification scenario: `scenarios/<id>/scenario.yaml` (auto-discovered by `verifier/defactory.py`).
   - Major architecture decision: `docs/adr/XXXX-title.md`.
4. **Never weaken gates:** Do not relax thresholds in `scenarios/` or overwrite `baselines/` just to make CI green without explicit technical justification.

## Required Checks Before Opening a PR
```bash
python scripts/validate_contracts.py
python scripts/validate_skills.py
python verifier/defactory.py list
python -m unittest discover -s verifier/tests -v
mvn -f services/pipeline-worker/pom.xml -B test
```

For changes affecting `services/`, `infra/`, or pipeline performance, attach `summary.md` / `report.json` output from the relevant Automated Verification Engine scenario(s).
