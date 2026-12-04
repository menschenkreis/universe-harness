"""Integration tests for universe_harness.server."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest

from universe_harness.config import DEFAULT_CONFIG, deep_merge
from universe_harness.server import create_server


class ServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.cfg_path = Path(self._tmp.name) / "universe.config.json"
        cfg = deep_merge(DEFAULT_CONFIG, {"host": "127.0.0.1", "port": 0})
        web_dir = Path(__file__).resolve().parent.parent / "web"
        self.server, self.state = create_server(
            cfg=cfg,
            web_dir=web_dir,
            config_path=self.cfg_path,
            quiet=True,
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self._tmp.cleanup()

    def _request(
        self,
        method: str,
        path: str,
        body: dict | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        req_headers = {"Connection": "close"}
        if headers:
            req_headers.update(headers)
        raw_body = None
        if body is not None:
            raw_body = json.dumps(body).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")
        try:
            conn.request(method, path, body=raw_body, headers=req_headers)
            resp = conn.getresponse()
            data = resp.read()
            resp_headers = {k.lower(): v for k, v in resp.getheaders()}
            return resp.status, resp_headers, data
        finally:
            conn.close()

    def _get(self, path: str) -> tuple[int, dict[str, str], bytes]:
        return self._request("GET", path)

    def test_static_assets_token_injection_and_traversal_block(self) -> None:
        status, headers, body = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("content-type", ""))
        self.assertIn(b"Universe Harness", body)
        self.assertNotIn(b"__UNIVERSE_TOKEN__", body)
        self.assertIn(self.state.write_token.encode("utf-8"), body)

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

    def test_onboarding_state_token_guard_and_completion(self) -> None:
        st_status, _, st_body = self._get("/api/onboarding/state")
        self.assertEqual(st_status, 200)
        st_data = json.loads(st_body.decode("utf-8"))
        self.assertFalse(st_data["completed"])
        self.assertIn("studio", st_data["presets"])
        self.assertIn("ONBOARDING.md", st_data["agent_prompt"])

        payload = {
            "universe": {
                "name": "Atelier North",
                "mission": "Calm craft with verified code.",
                "root": ".",
                "vault": "./vault",
                "create_vault": True,
            },
            "hierarchy": {
                "theme": "custom",
                "lead": {"title": "Founder", "subtitle": "Direction"},
                "roles": [
                    {
                        "id": "builder",
                        "name": "Builder",
                        "code": "BLD",
                        "tier": "specialist",
                        "vendor": "codex",
                        "responsibility": "Ship features",
                        "reports_to": "lead",
                    }
                ],
            },
            "preferences": {"theme": "day", "calm": True},
        }

        unauth_status, _, _ = self._request("POST", "/api/onboarding/complete", body=payload)
        self.assertEqual(unauth_status, 403)

        ok_status, _, ok_body = self._request(
            "POST",
            "/api/onboarding/complete",
            body=payload,
            headers={"X-Universe-Token": self.state.write_token},
        )
        self.assertEqual(ok_status, 200)
        ok_data = json.loads(ok_body.decode("utf-8"))
        self.assertTrue(ok_data["ok"])
        self.assertEqual(ok_data["snapshot"]["universe"]["name"], "Atelier North")

        snap_status, _, snap_body = self._get("/api/snapshot")
        self.assertEqual(snap_status, 200)
        snap = json.loads(snap_body.decode("utf-8"))
        by_id = {n["id"]: n for n in snap["nodes"]}
        self.assertEqual(by_id["lead"]["label"], "Founder")
        self.assertIn("builder", by_id)
        self.assertTrue(by_id["knowledge-vault"]["meta"]["obsidian"])
        self.assertGreaterEqual(by_id["knowledge-vault"]["meta"]["note_count"], 7)

        st_after_status, _, st_after_body = self._get("/api/onboarding/state")
        self.assertEqual(st_after_status, 200)
        self.assertTrue(json.loads(st_after_body.decode("utf-8"))["completed"])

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
