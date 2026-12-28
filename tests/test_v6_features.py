"""Tests for v6 features: My Profile, Skill Star, Player Scout, Match Review, Demo Notes, and varied Coach Feedback."""
from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request

import match_coach
from db import TrackerDB
from server import TrackerApp, create_server


class CoachAndStarTests(unittest.TestCase):
    def test_skill_star_six_axes_and_bounds(self):
        star = match_coach.compute_skill_star(
            hs_pct=24.5, adr=182, kd=1.45, acs=268, winrate=62,
            fb_per_match=2.6, assists_per_match=5.2, deaths_per_round=0.62,
        )
        self.assertEqual(len(star["axes"]), 6)
        for ax in star["axes"]:
            self.assertGreaterEqual(ax["score"], 0)
            self.assertLessEqual(ax["score"], 100)
        self.assertTrue(star["archetype"])
        self.assertGreaterEqual(len(star["strengths"]), 2)
        self.assertGreaterEqual(len(star["growth"]), 1)

    def test_feedback_pool_size_and_no_adjacent_repeats(self):
        total_intros = (
            len(match_coach._INTROS_STOMP_WIN)
            + len(match_coach._INTROS_CLOSE_WIN)
            + len(match_coach._INTROS_SOLID_WIN)
            + len(match_coach._INTROS_CARRY_LOSS)
            + len(match_coach._INTROS_CLOSE_LOSS)
            + len(match_coach._INTROS_TOUGH_LOSS)
            + len(match_coach._INTROS_DRAW)
        )
        self.assertGreaterEqual(total_intros, 35)

        used = set()
        verdicts = []
        for i in range(12):
            m = {
                "match_id": f"uniq-match-{i}",
                "map_name": "Icebox",
                "agent": "Iso",
                "won": i % 2 == 0,
                "draw": False,
                "score_ally": 13 if i % 2 == 0 else 10,
                "score_enemy": 9 if i % 2 == 0 else 13,
                "rounds_played": 22,
                "kills": 20 + (i % 5),
                "deaths": 14,
                "assists": 6,
                "score": 5200,
                "damage_made": 3600,
                "headshots": 14,
                "bodyshots": 50,
                "legshots": 6,
                "first_bloods": 2,
            }
            fb = match_coach.generate_match_feedback(m, used_intros=used)
            verdicts.append(fb["verdict"])
            self.assertGreaterEqual(len(fb["strengths"]), 2)
            self.assertGreaterEqual(len(fb["improvements"]), 2)

        for i in range(1, len(verdicts)):
            self.assertNotEqual(verdicts[i], verdicts[i - 1])
        self.assertGreaterEqual(len(set(verdicts)), 10)


class V6HttpIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "tracker.db")
        static_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
        self.app = TrackerApp(self.db_path, static_dir)
        self.srv, self.port = create_server(self.app, port=0)
        self.t = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.t.start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def _req(self, method: str, path: str, body=None):
        url = f"http://127.0.0.1:{self.port}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read().decode("utf-8"))

    def test_profile_scout_review_and_demo_notes(self):
        # 1. Profile
        st, prof = self._req("GET", "/api/profile")
        self.assertEqual(st, 200)
        self.assertTrue(prof["ok"])
        self.assertEqual(len(prof["skill_star"]["axes"]), 6)
        self.assertGreaterEqual(len(prof["top_agents"]), 1)

        # 2. Players list & Player Scout
        st, plist = self._req("GET", "/api/players")
        self.assertEqual(st, 200)
        self.assertGreater(len(plist["players"]), 0)
        sample = next((x for x in plist["players"] if not x["is_me"]), plist["players"][0])
        st, scout = self._req("GET", "/api/player/" + urllib.parse.quote(sample["key"], safe=""))
        self.assertEqual(st, 200)
        self.assertTrue(scout["ok"])
        self.assertEqual(len(scout["skill_star"]["axes"]), 6)
        self.assertGreaterEqual(len(scout["top_agents"]), 1)

        # 3. Match Review
        st, mlist = self._req("GET", "/api/matches")
        mid = mlist["matches"][0]["match_id"]
        st, rev = self._req("GET", f"/api/matches/{urllib.parse.quote(mid, safe='')}/review")
        self.assertEqual(st, 200)
        self.assertTrue(rev["ok"])
        self.assertGreater(len(rev["rounds"]), 0)
        self.assertTrue(rev["feedback"]["verdict"])

        # 4. Demo Notes CRUD
        st, created = self._req("POST", "/api/demo-notes", {
            "match_id": mid,
            "timestamp_sec": 125.5,
            "tag": "error",
            "text": "Перепикнул мид без флешки",
        })
        self.assertEqual(st, 201)
        nid = created["note"]["id"]
        st, notes_res = self._req("GET", f"/api/demo-notes?match_id={urllib.parse.quote(mid, safe='')}")
        self.assertEqual(st, 200)
        self.assertEqual(len(notes_res["notes"]), 1)
        self.assertEqual(notes_res["notes"][0]["text"], "Перепикнул мид без флешки")

        st, del_res = self._req("DELETE", f"/api/demo-notes/{nid}")
        self.assertEqual(st, 200)
        self.assertTrue(del_res["ok"])
        st, notes_after = self._req("GET", f"/api/demo-notes?match_id={urllib.parse.quote(mid, safe='')}")
        self.assertEqual(len(notes_after["notes"]), 0)


if __name__ == "__main__":
    unittest.main()
