from __future__ import annotations

import argparse
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

from .feishu import handle_feishu_event
from .workflow import build_conversation_response


class GJarvisHTTPHandler(BaseHTTPRequestHandler):
    server_version = "GJarvisHTTP/0.1"

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        path = urlparse(self.path).path
        if path == "/health":
            self._send_json({"ok": True, "service": "gjarvis", "status": "healthy"})
            return
        self._send_json({"ok": False, "error": "not found"}, status=404)

    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        path = urlparse(self.path).path
        try:
            payload = self._read_json_body()
            if path == "/conversation":
                self._send_json(build_conversation_response(payload))
                return
            if path in {"/feishu/webhook", "/webhook/feishu"}:
                self._send_json(handle_feishu_event(payload))
                return
            self._send_json({"ok": False, "error": "not found"}, status=404)
        except PermissionError as exc:
            self._send_json({"ok": False, "error": str(exc)}, status=403)
        except ValueError as exc:
            self._send_json({"ok": False, "error": str(exc)}, status=400)
        except Exception as exc:  # pragma: no cover - defensive service boundary
            self._send_json({"ok": False, "error": f"internal error: {exc}"}, status=500)

    def log_message(self, format: str, *args: Any) -> None:
        if os.environ.get("GJARVIS_HTTP_ACCESS_LOG", "0") == "1":
            super().log_message(format, *args)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length).decode("utf-8") if length else "{}"
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON body: {exc}") from exc
        if not isinstance(payload, dict):
            raise ValueError("JSON body must be an object")
        return payload

    def _send_json(self, payload: dict[str, Any], status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(host: str = "0.0.0.0", port: int = 8080) -> None:
    httpd = ThreadingHTTPServer((host, port), GJarvisHTTPHandler)
    print(f"GJarvis HTTP service listening on {host}:{port}", flush=True)
    httpd.serve_forever()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the GJarvis HTTP service.")
    parser.add_argument("--host", default=os.environ.get("GJARVIS_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("GJARVIS_PORT", "8080")))
    args = parser.parse_args(argv)
    run(args.host, args.port)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
