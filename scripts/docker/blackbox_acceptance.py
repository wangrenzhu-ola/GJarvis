#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any
from urllib import request
from urllib.error import HTTPError, URLError


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REPORT = ROOT / "artifacts" / "docker-blackbox-report.json"


def main() -> int:
    parser = argparse.ArgumentParser(description="Black-box acceptance for the GJarvis Docker runtime.")
    parser.add_argument("--image", default="gjarvis:issue3-smoke")
    parser.add_argument("--port", type=int, default=18080)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--keep", action="store_true", help="Keep container after run for debugging.")
    args = parser.parse_args()

    container = f"gjarvis-issue3-smoke-{uuid.uuid4().hex[:8]}"
    base_url = f"http://127.0.0.1:{args.port}"
    report: dict[str, Any] = {"ok": False, "image": args.image, "container": container, "steps": []}

    try:
        run_step(report, "docker_build", ["docker", "build", "-t", args.image, "."], cwd=ROOT)
        run_step(
            report,
            "docker_run",
            [
                "docker",
                "run",
                "-d",
                "--rm",
                "--name",
                container,
                "-e",
                "GJARVIS_DEFAULT_REPO=wangrenzhu-ola/GJarvis",
                "-p",
                f"{args.port}:8080",
                args.image,
            ],
            cwd=ROOT,
        )
        health = wait_json(f"{base_url}/health", timeout=45)
        add_step(report, "health", True, health)

        conversation = post_json(
            f"{base_url}/conversation",
            {
                "text": "帮我做一个 Docker 可运行的飞书需求入口，需要生成结构化 Issue 草稿并给出 GCW handoff",
                "source": "blackbox",
                "priority": "high",
                "requester": "docker-smoke",
                "repo": "wangrenzhu-ola/GJarvis",
            },
        )
        assert_true(conversation.get("ok") is True, "conversation ok")
        assert_true(conversation["github"]["created"] is False, "dry-run issue create")
        assert_true("gh" in conversation["github"]["command"], "github command included")
        assert_true(conversation["gcw"]["command"] == "/gcw <issue-url>", "gcw command hint")
        add_step(report, "conversation_dry_run_issue_and_gcw", True, conversation)

        feishu = post_json(
            f"{base_url}/feishu/webhook",
            {
                "event": {
                    "sender": {"sender_id": {"open_id": "ou_blackbox"}},
                    "message": {"content": json.dumps({"text": "需要从飞书消息创建需求卡片和 dry-run GitHub Issue"}, ensure_ascii=False)},
                }
            },
        )
        assert_true(feishu.get("ok") is True, "feishu smoke ok")
        assert_true(feishu.get("adapter") == "feishu", "feishu adapter")
        assert_true(feishu["conversation"]["card"]["source"] == "feishu", "feishu source")
        add_step(report, "feishu_webhook_smoke", True, feishu)

        report["ok"] = True
        return 0
    except Exception as exc:
        add_step(report, "failure", False, {"error": str(exc)})
        return 1
    finally:
        if not args.keep:
            subprocess.run(["docker", "rm", "-f", container], capture_output=True, text=True, check=False)
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote black-box report to {args.report}")
        print(json.dumps({"ok": report["ok"], "report": str(args.report)}, ensure_ascii=False))


def run_step(report: dict[str, Any], name: str, cmd: list[str], cwd: Path) -> None:
    started = time.time()
    completed = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, check=False)
    payload = {
        "command": cmd,
        "exit_code": completed.returncode,
        "stdout_tail": completed.stdout[-4000:],
        "stderr_tail": completed.stderr[-4000:],
        "duration_seconds": round(time.time() - started, 3),
    }
    add_step(report, name, completed.returncode == 0, payload)
    if completed.returncode != 0:
        raise RuntimeError(f"{name} failed with exit {completed.returncode}")


def wait_json(url: str, timeout: int) -> dict[str, Any]:
    deadline = time.time() + timeout
    last_error = ""
    while time.time() < deadline:
        try:
            data = get_json(url)
            if data.get("ok"):
                return data
        except Exception as exc:  # retry readiness
            last_error = str(exc)
        time.sleep(1)
    raise RuntimeError(f"timeout waiting for {url}: {last_error}")


def get_json(url: str) -> dict[str, Any]:
    with request.urlopen(url, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def post_json(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with request.urlopen(req, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        details = exc.read().decode("utf-8")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {details}") from exc
    except URLError as exc:
        raise RuntimeError(f"failed to call {url}: {exc}") from exc


def add_step(report: dict[str, Any], name: str, ok: bool, payload: dict[str, Any]) -> None:
    report["steps"].append({"name": name, "ok": ok, "payload": payload})


def assert_true(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


if __name__ == "__main__":
    sys.exit(main())
