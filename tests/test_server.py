"""Integration tests for universe_harness.server."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import threading
import unittest

from universe_harness.config import deep_merge, DEFAULT_CONFIG
from universe_harness.server import create_server


class ServerTests(unittest.TestCase):
    def setUp(self) -> None:
        cfg = deep_merge(DEFAULT_CONFIG, {"host": "127.0.0.1", "port": 0})
        web_dir = Path(__file__).resolve().parent.parent / "web"
        self.server, self.state = create_server(cfg=cfg, web_dir=web_dir, quiet=True)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

    def _get(self, path: str) -> tuple[int, dict[str, str], bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("GET", path, headers={"Connection": "close"})
            resp = conn.getresponse()
            body = resp.read()
            headers = {k.lower(): v for k, v in resp.getheaders()}
            return resp.status, headers, body
        finally:
            conn.close()

    def test_static_assets_and_traversal_block(self) -> None:
        status, headers, body = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("content-type", ""))
        self.assertIn(b"Universe Harness", body)

        status_js, headers_js, body_js = self._get("/app.js")
        self.assertEqual(status_js, 200)
        self.assertIn("javascript", headers_js.get("content-type", ""))
        self.assertIn(b"/api/snapshot", body_js)

        status_css, headers_css, _ = self._get("/style.css")
        self.assertEqual(status_css, 200)
        self.assertIn("text/css", headers_css.get("content-type", ""))

        status_trav, _, _ = self._get("/../server.py")
        self.assertEqual(status_trav, 403)

        status_missing, _, _ = self._get("/does-not-exist.txt")
        self.assertEqual(status_missing, 404)

    def test_api_health_and_snapshot(self) -> None:
        status, _, body = self._get("/api/health")
        self.assertEqual(status, 200)
        health = json.loads(body.decode("utf-8"))
        self.assertTrue(health["ok"])
        self.assertEqual(health["universe"], "Starter Universe")

        status_snap, _, body_snap = self._get("/api/snapshot")
        self.assertEqual(status_snap, 200)
        snap = json.loads(body_snap.decode("utf-8"))
        self.assertGreaterEqual(len(snap["nodes"]), 6)
        self.assertGreaterEqual(len(snap["edges"]), 6)
        self.assertEqual(snap["adapters"][0]["name"], "starter")

    def test_sse_initial_snapshot_event(self) -> None:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("GET", "/events")
            resp = conn.getresponse()
            self.assertEqual(resp.status, 200)
            self.assertIn("text/event-stream", resp.getheader("Content-Type", ""))
            lines: list[str] = []
            while True:
                line = resp.fp.readline().decode("utf-8")
                if not line or line == "\n":
                    break
                lines.append(line.strip())
            self.assertTrue(any(line == "event: snapshot" for line in lines))
            data_line = next(line for line in lines if line.startswith("data: "))
            payload = json.loads(data_line[len("data: "):])
            self.assertIn("nodes", payload)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
