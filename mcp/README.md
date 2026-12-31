# `defactory-mcp`

Thin, zero-dependency **MCP stdio server** exposing the Automated Verification Engine tools to AI coding agents:

* `list_scenarios` — discover all scenarios under `scenarios/*/scenario.yaml`
* `run_scenario` — run a scenario ID (or `all`) through `verifier/defactory.py`
* `get_report` — read `report.json` proof bundles from `artifacts/` (path-traversal safe)
* `diff_baseline` — compare candidate metrics against `baselines/<scenario>.json`

## Configuration (`mcp_config.json`)

For **Antigravity** (`~/.gemini/config/mcp_config.json`), **Cursor**, or **Claude Code**:

```json
{
  "mcpServers": {
    "defactory": {
      "command": "python",
      "args": [
        "/path/to/data-engineering-agent-factory/mcp/defactory_mcp.py"
      ]
    }
  }
}
```

On Windows, replace the path with `D:\\Users\\Public\\Documents\\project\\agentfactory\\mcp\\defactory_mcp.py`.

## Self-check

```bash
python -m unittest verifier/tests/test_mcp_server.py -v
```
