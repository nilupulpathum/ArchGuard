"""stdio transport tests for ``python -m archguard_mcp``.

Skipped when the optional MCP SDK is not installed. Supports both the
newline-delimited JSON framing used by mcp 2.x and the Content-Length framing
used by mcp 1.x.
"""

import importlib.metadata
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def _framing() -> str:
    try:
        major = int(importlib.metadata.version("mcp").split(".")[0])
    except importlib.metadata.PackageNotFoundError:
        return "lines"
    return "lines" if major >= 2 else "headers"


def _encode(payload: dict, framing: str) -> bytes:
    body = json.dumps(payload).encode("utf-8")
    if framing == "lines":
        return body + b"\n"
    return b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body


def _read_one(stream, framing: str):
    if framing == "lines":
        line = stream.readline()
        if not line:
            return None
        return json.loads(line)

    headers = {}
    while True:
        line = stream.readline()
        if line in (b"\r\n", b"\n", b""):
            break
        key, value = line.decode("ascii").split(":", 1)
        headers[key.strip().lower()] = value.strip()
    length = int(headers["content-length"])
    return json.loads(stream.read(length))


def _fixture(root: Path) -> None:
    (root / "src" / "domain").mkdir(parents=True)
    (root / "src" / "ui").mkdir(parents=True)
    (root / "src" / "domain" / "order.py").write_text("from src.ui import views\n")
    (root / "src" / "ui" / "views.py").write_text("x = 1\n")
    (root / "archguard.toml").write_text(
        '[project]\nname = "v"\n\n[architecture.layers]\n'
        'ui = ["src/ui"]\ndomain = ["src/domain"]\n'
    )


@unittest.skipIf(
    importlib.util.find_spec("mcp") is None, "optional MCP SDK is not installed"
)
class TransportTests(unittest.TestCase):
    def test_initialize_list_and_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _fixture(root)
            env = dict(os.environ)
            env["PYTHONPATH"] = str(REPO_ROOT / "src")
            env["ARCHGUARD_ALLOWED_ROOTS"] = tmp
            env["PYTHONIOENCODING"] = "utf-8"
            framing = _framing()

            process = subprocess.Popen(
                [sys.executable, "-m", "archguard_mcp"],
                cwd=str(REPO_ROOT),
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )

            messages: list[dict] = []
            failures: list[BaseException] = []

            def read_loop():
                try:
                    while True:
                        message = _read_one(process.stdout, framing)
                        if message is None:
                            return
                        messages.append(message)
                except BaseException as exc:  # pragma: no cover - surfaced below
                    failures.append(exc)

            reader = threading.Thread(target=read_loop, daemon=True)
            reader.start()

            def send(payload: dict) -> None:
                process.stdin.write(_encode(payload, framing))
                process.stdin.flush()

            def wait_for(count: int, timeout: float = 30.0) -> None:
                deadline = time.monotonic() + timeout
                while len(messages) < count:
                    if failures:
                        raise failures[0]
                    if time.monotonic() > deadline:
                        process.kill()
                        stderr = process.stderr.read().decode("utf-8", "replace")
                        self.fail(
                            f"timed out waiting for {count} messages; "
                            f"got {len(messages)}; stderr={stderr}"
                        )
                    time.sleep(0.05)

            send(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {},
                        "clientInfo": {"name": "test", "version": "1"},
                    },
                }
            )
            wait_for(1)

            send({"jsonrpc": "2.0", "method": "notifications/initialized"})
            send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
            wait_for(2)

            send(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "check_repository",
                        "arguments": {"root": tmp},
                    },
                }
            )
            wait_for(3)

            process.stdin.close()
            process.wait(timeout=30)
            stderr = process.stderr.read().decode("utf-8", "replace")
            process.stdout.close()
            process.stderr.close()

        self.assertEqual(process.returncode, 0, stderr)
        responses = {message["id"]: message for message in messages if "id" in message}
        self.assertEqual(set(responses), {1, 2, 3})

        tools = responses[2]["result"]["tools"]
        self.assertEqual(
            {tool["name"] for tool in tools},
            {
                "analyze_repository",
                "list_rules",
                "check_repository",
                "explain_finding",
            },
        )
        for tool in tools:
            annotations = tool.get("annotations") or {}
            self.assertTrue(annotations.get("readOnlyHint"), tool["name"])
            self.assertFalse(annotations.get("destructiveHint", False), tool["name"])

        result = responses[3]["result"]
        structured = result.get("structuredContent")
        if structured is None:
            structured = json.loads(result["content"][0]["text"])
        self.assertTrue(structured["ok"])
        self.assertEqual(structured["exit_code"], 1)


if __name__ == "__main__":
    unittest.main()
