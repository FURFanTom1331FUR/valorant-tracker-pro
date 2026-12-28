"""Tests for v7 overlay endpoints, OverlayManager, and Blitz-style dashboard fields."""
from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.request

from server import TrackerApp, create_server


class OverlayAndV7Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "test.db")
        static_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "static"))
        self.app = TrackerApp(self.db_path, static_dir, detector=lambda: False)
        self.srv, self.port = create_server(self.app, port=0)
        self.t = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.t.start()
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self):
        self.app.overlay.shutdown()
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def _get(self, path: str):
        with urllib.request.urlopen(self.base + path, timeout=5) as r:
            return r.status, r.read().decode("utf-8")

    def _post(self, path: str, body: dict):
        req = urllib.request.Request(
            self.base + path,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read().decode("utf-8"))

    def test_overlay_page_and_data_all_modes(self):
        st, html = self._get("/overlay")
        self.assertEqual(st, 200)
        self.assertIn("ValorantTrackerOverlay", html)

        st, raw = self._get("/api/overlay/data?live=0")
        self.assertEqual(st, 200)
        d = json.loads(raw)
        self.assertTrue(d["ok"])
        self.assertIn("loading", d)
        self.assertIn("agents", d)
        self.assertIn("postmatch", d)
        self.assertIn("hud", d)
        self.assertTrue(len(d["loading"]["allies"]) >= 1)
        p0 = d["loading"]["allies"][0]
        for key in ("name", "agent", "winrate", "hs_pct", "kda", "adr", "acs", "recent_wl"):
            self.assertIn(key, p0)
        self.assertTrue(len(d["postmatch"]["comparisons"]["damage"]) >= 2)
        self.assertTrue(len(d["hud"]["scoreboard"]) >= 1)

    def test_overlay_controls_settings_and_pending_match(self):
        st, res = self._post("/api/overlay/settings", {
            "overlay_mode": "agents",
            "overlay_hotkey": "F8",
            "overlay_opacity": 85,
            "overlay_auto_show": True,
        })
        self.assertEqual(st, 200)
        self.assertEqual(res["status"]["mode"], "agents")
        self.assertEqual(res["status"]["hotkey"], "F8")
        self.assertEqual(res["status"]["opacity"], 85)

        st, res = self._post("/api/overlay/control", {"action": "start"})
        self.assertEqual(st, 200)
        self.assertTrue(res["status"]["running"])
        self.assertTrue(res["status"]["visible"])

        st, res = self._post("/api/overlay/control", {"action": "open_match", "match_id": "m-test-123"})
        self.assertEqual(st, 200)
        self.assertFalse(res["status"]["visible"])

        st, raw = self._get("/api/overlay/pending-match")
        self.assertEqual(json.loads(raw)["match_id"], "m-test-123")
        # Cleared after pop
        st, raw = self._get("/api/overlay/pending-match")
        self.assertEqual(json.loads(raw)["match_id"], "")

        st, res = self._post("/api/overlay/control", {"action": "stop"})
        self.assertFalse(res["status"]["running"])

    def test_dashboard_v7_fields(self):
        st, raw = self._get("/api/dashboard")
        self.assertEqual(st, 200)
        d = json.loads(raw)
        self.assertIn("act_rank", d)
        self.assertIn("act_stats", d)
        self.assertIn("triangles", d["act_rank"])
        self.assertGreater(len(d["act_rank"]["triangles"]), 0)
        self.assertTrue(len(d["maps"]) > 0)
        self.assertIn("play_rate", d["maps"][0])
        self.assertTrue(len(d["recent_matches"]) > 0)
        self.assertIn("players_mini", d["recent_matches"][0])
        self.assertGreaterEqual(len(d["recent_matches"][0]["players_mini"]), 5)


if __name__ == "__main__":
    unittest.main()
