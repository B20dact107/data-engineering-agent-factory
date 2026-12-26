"""Infrastructure adapters using Docker Compose CLI and stdlib HTTP.

Avoids heavy native client dependencies (psycopg2 / confluent-kafka) so the
verifier runs identically on Windows, macOS, and Linux with Python 3.10+.
"""
from __future__ import annotations

import json
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


def build_toxic_payload(
    *,
    name: str,
    toxic_type: str,
    stream: str = "downstream",
    toxicity: float = 1.0,
    attributes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "name": name,
        "type": toxic_type,
        "stream": stream,
        "toxicity": toxicity,
        "attributes": attributes or {},
    }


class ComposeEnv:
    def __init__(self, compose_file: Path, project_name: str = "defactory-core") -> None:
        self.compose_file = compose_file
        self.project_name = project_name

    def _cmd(self, *args: str) -> list[str]:
        return [
            "docker",
            "compose",
            "-p",
            self.project_name,
            "-f",
            str(self.compose_file),
            *args,
        ]

    def run(self, *args: str, input_text: str | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
        input_bytes = input_text.encode("utf-8") if input_text is not None else None
        proc = subprocess.run(
            self._cmd(*args),
            input=input_bytes,
            capture_output=True,
            check=False,
        )
        stdout = proc.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n")
        stderr = proc.stderr.decode("utf-8", errors="replace").replace("\r\n", "\n")
        result = subprocess.CompletedProcess(proc.args, proc.returncode, stdout, stderr)
        if check and proc.returncode != 0:
            raise subprocess.CalledProcessError(proc.returncode, proc.args, stdout, stderr)
        return result

    def up(self, build: bool = True) -> float:
        start = time.monotonic()
        args = ["up", "-d"]
        if build:
            args.append("--build")
        args.append("--wait")
        self.run(*args)
        return time.monotonic() - start

    def down(self, volumes: bool = True) -> None:
        args = ["down"]
        if volumes:
            args.append("-v")
        self.run(*args, check=False)

    def stop_service(self, service: str, timeout_s: int = 10) -> None:
        self.run("stop", "-t", str(timeout_s), service)

    def kill_service(self, service: str, sig: str = "SIGKILL") -> None:
        self.run("kill", "-s", sig, service)

    def start_service(self, service: str) -> None:
        self.run("start", service)

    def collect_logs(self, services: list[str], tail: int = 200) -> dict[str, str]:
        out: dict[str, str] = {}
        for svc in services:
            proc = self.run("logs", "--no-color", "--tail", str(tail), svc, check=False)
            out[svc] = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
        return out

    def check_all_healthy(self) -> bool:
        proc = self.run("ps", "--format", "json", check=False)
        if proc.returncode != 0 or not proc.stdout.strip():
            return False
        lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        if not lines:
            return False
        for ln in lines:
            item = json.loads(ln)
            health = (item.get("Health") or "").lower()
            state = (item.get("State") or "").lower()
            if state != "running" or (health and health != "healthy"):
                return False
        return True

    def publish_kafka_messages(self, topic: str, messages: list[tuple[str, str]]) -> None:
        lines = [f"{k}\t{v}" for k, v in messages]
        payload = "\n".join(lines) + "\n"
        self.run(
            "exec",
            "-T",
            "kafka",
            "/opt/kafka/bin/kafka-console-producer.sh",
            "--bootstrap-server",
            "127.0.0.1:29092",
            "--topic",
            topic,
            "--property",
            "parse.key=true",
            "--property",
            "key.separator=\t",
            input_text=payload,
        )

    def read_dlq_keys(self, topic: str = "events.dlq", timeout_ms: int = 3000) -> set[str]:
        proc = self.run(
            "exec",
            "-T",
            "kafka",
            "/opt/kafka/bin/kafka-console-consumer.sh",
            "--bootstrap-server",
            "127.0.0.1:29092",
            "--topic",
            topic,
            "--from-beginning",
            "--timeout-ms",
            str(timeout_ms),
            "--property",
            "print.key=true",
            "--property",
            "key.separator=\t",
            check=False,
        )
        keys: set[str] = set()
        for line in proc.stdout.splitlines():
            if "\t" not in line:
                continue
            key, val = line.split("\t", 1)
            if key and key != "null":
                keys.add(key)
            try:
                parsed = json.loads(val)
                if isinstance(parsed, dict) and parsed.get("event_id"):
                    keys.add(str(parsed["event_id"]))
            except Exception:
                pass
        return keys

    def consumer_lag(self, group: str = "pipeline-worker", topic: str = "events.raw") -> int:
        proc = self.run(
            "exec",
            "-T",
            "kafka",
            "/opt/kafka/bin/kafka-consumer-groups.sh",
            "--bootstrap-server",
            "127.0.0.1:29092",
            "--describe",
            "--group",
            group,
            check=False,
        )
        if proc.returncode != 0:
            return -1
        total_lag = 0
        found = False
        for line in proc.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 6 and parts[1] == topic and parts[5].isdigit():
                total_lag += int(parts[5])
                found = True
        return total_lag if found else -1

    def reset_consumer_offset(self, group: str, topic: str, shift_by: int | None = None, to_latest: bool = False) -> None:
        args = [
            "exec",
            "-T",
            "kafka",
            "/opt/kafka/bin/kafka-consumer-groups.sh",
            "--bootstrap-server",
            "127.0.0.1:29092",
            "--group",
            group,
            "--topic",
            topic,
            "--reset-offsets",
        ]
        if to_latest:
            args.append("--to-latest")
        else:
            args.extend(["--shift-by", str(shift_by if shift_by is not None else -100)])
        args.append("--execute")
        self.run(*args)

    def wait_for_http_health(self, url: str = "http://localhost:18080/actuator/health", timeout_s: float = 90.0) -> float:
        start = time.monotonic()
        while time.monotonic() - start < timeout_s:
            try:
                with urllib.request.urlopen(url, timeout=3) as resp:
                    body = resp.read().decode("utf-8", errors="ignore")
                    if resp.status == 200 and '"UP"' in body:
                        return time.monotonic() - start
            except Exception:
                pass
            time.sleep(1.0)
        return time.monotonic() - start

    def psql_query(self, sql: str) -> list[str]:
        proc = self.run(
            "exec",
            "-T",
            "postgres",
            "psql",
            "-U",
            "defactory",
            "-d",
            "defactory",
            "-t",
            "-A",
            "-F",
            ",",
            "-c",
            sql,
        )
        return [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]


class ClickHouseClient:
    def __init__(self, base_url: str = "http://localhost:18123", user: str = "defactory", password: str = "defactory_dev_password") -> None:
        self.base_url = base_url.rstrip("/")
        self.user = user
        self.password = password

    def execute(self, sql: str) -> None:
        url = f"{self.base_url}/?query={urllib.parse.quote(sql.strip())}"
        req = urllib.request.Request(
            url,
            method="POST",
            headers={
                "X-ClickHouse-User": self.user,
                "X-ClickHouse-Key": self.password,
            },
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            resp.read()

    def query_json(self, sql: str) -> list[dict[str, Any]]:
        query = f"{sql.strip()} FORMAT JSON"
        url = f"{self.base_url}/?query={urllib.parse.quote(query)}"
        req = urllib.request.Request(
            url,
            headers={
                "X-ClickHouse-User": self.user,
                "X-ClickHouse-Key": self.password,
            },
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        return list(body.get("data", []))


class ToxiproxyClient:
    def __init__(self, api_url: str = "http://localhost:18474") -> None:
        self.api_url = api_url.rstrip("/")

    def add_toxic(self, proxy: str, payload: dict[str, Any]) -> None:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.api_url}/proxies/{proxy}/toxics",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5):
            pass

    def remove_toxic(self, proxy: str, name: str) -> None:
        req = urllib.request.Request(
            f"{self.api_url}/proxies/{proxy}/toxics/{name}",
            method="DELETE",
        )
        try:
            with urllib.request.urlopen(req, timeout=5):
                pass
        except urllib.error.HTTPError as ex:
            if ex.code != 404:
                raise
