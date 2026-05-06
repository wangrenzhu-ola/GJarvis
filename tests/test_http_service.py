import json
import threading
from http.server import ThreadingHTTPServer
from urllib import request

from gjarvis.http_service import GJarvisHTTPHandler


def test_http_health_and_conversation():
    server = ThreadingHTTPServer(("127.0.0.1", 0), GJarvisHTTPHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        with request.urlopen(f"{base_url}/health", timeout=5) as response:
            health = json.loads(response.read().decode("utf-8"))
        assert health["ok"] is True

        payload = json.dumps(
            {"text": "需要 HTTP conversation endpoint", "repo": "wangrenzhu-ola/GJarvis"}
        ).encode("utf-8")
        req = request.Request(
            f"{base_url}/conversation",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with request.urlopen(req, timeout=5) as response:
            conversation = json.loads(response.read().decode("utf-8"))
        assert conversation["ok"] is True
        assert conversation["github"]["created"] is False
    finally:
        server.shutdown()
        server.server_close()
