"""Unit tests for the zero-dependency defactory-mcp stdio server."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
MCP_DIR = REPO_ROOT / "mcp"
sys.path.insert(0, str(MCP_DIR))

from defactory_mcp import handle_request  # noqa: E402


class DefactoryMcpServerTest(unittest.TestCase):
    def test_initialize_and_list_tools(self) -> None:
        init = handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(init["result"]["serverInfo"]["name"], "defactory-mcp")

        tools_resp = handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [t["name"] for t in tools_resp["result"]["tools"]]
        self.assertEqual(names, ["list_scenarios", "run_scenario", "get_report", "diff_baseline"])

    def test_list_scenarios_tool(self) -> None:
        resp = handle_request(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "list_scenarios", "arguments": {}},
            }
        )
        self.assertFalse(resp["result"]["isError"])
        items = json.loads(resp["result"]["content"][0]["text"])
        ids = {i["id"] for i in items}
        self.assertIn("S01-worker-crash-mid-batch", ids)
        self.assertIn("S04-load-baseline-regression", ids)
        self.assertIn("S06-qdrant-upsert-idempotency", ids)

    def test_diff_baseline_tool(self) -> None:
        resp = handle_request(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "diff_baseline",
                    "arguments": {
                        "scenario": "S04-load-baseline-regression",
                        "metrics": {
                            "throughput_msg_per_sec": 100.0,
                            "e2e_latency_p50_ms": 25.0,
                            "e2e_latency_p95_ms": 60.0,
                            "e2e_latency_p99_ms": 110.0,
                            "cpu_p95_percent": 65.0,
                            "memory_peak_mb": 420.0,
                            "error_rate_percent": 0.0,
                        },
                    },
                },
            }
        )
        self.assertFalse(resp["result"]["isError"])
        data = json.loads(resp["result"]["content"][0]["text"])
        by_id = {i["id"]: i["status"] for i in data["invariants"]}
        self.assertEqual(by_id["INV-04"], "FAIL")
        self.assertEqual(by_id["INV-05"], "PASS")

    def test_rejects_unknown_scenario_and_path_traversal(self) -> None:
        bad_run = handle_request(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {"name": "run_scenario", "arguments": {"scenario": "S99;rm -rf /"}},
            }
        )
        self.assertTrue(bad_run["result"]["isError"])

        traversal = handle_request(
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {
                    "name": "get_report",
                    "arguments": {"scenario": "S01-worker-crash-mid-batch", "run_id": "../../.."},
                },
            }
        )
        self.assertTrue(traversal["result"]["isError"])

    def test_notification_returns_none_and_unknown_method_errors(self) -> None:
        self.assertIsNone(handle_request({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        err = handle_request({"jsonrpc": "2.0", "id": 7, "method": "nope"})
        self.assertEqual(err["error"]["code"], -32601)


if __name__ == "__main__":
    unittest.main()
