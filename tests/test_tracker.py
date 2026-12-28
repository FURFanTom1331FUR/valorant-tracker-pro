"""Comprehensive unit & integration tests for Valorant Tracker Pro."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from api_client import HenrikAPIError
from db import TrackerDB
from process_monitor import ProcessMonitor
from server import TrackerApp, create_server
from stats import (
    calc_hs_pct,
    calc_kd,
    calc_kda,
    compute_dashboard_stats,
    compute_tracker_score,
    parse_henrik_account,
    parse_henrik_match,
    parse_henrik_mmr,
    parse_henrik_mmr_history,
)


def make_sample_henrik_match(match_id: str = "real-m-1", my_puuid: str = "puuid-me"):
    players = []
    # 5 Blue (including target), 5 Red
    for i in range(5):
        is_me = i == 0
        players.append({
            "puuid": my_puuid if is_me else f"puuid-b-{i}",
            "name": "DemoPlayer" if is_me else f"Ally{i}",
            "tag": "EUW",
            "team": "Blue",
            "character": "Jett" if is_me else "Omen",
            "damage_made": 3800 if is_me else 2100 - i * 100,
            "damage_received": 2500,
            "stats": {
                "score": 6400 if is_me else 4000 - i * 200,
                "kills": 24 if is_me else 12 - i,
                "deaths": 12 if is_me else 15,
                "assists": 5,
                "headshots": 18 if is_me else 8,
                "bodyshots": 32,
                "legshots": 4,
            },
        })
    for i in range(5):
        players.append({
            "puuid": f"puuid-r-{i}",
            "name": f"Enemy{i}",
            "tag": "RU1",
            "team": "Red",
            "character": "Iso" if i == 0 else "Reyna",
            "damage_made": 2800 - i * 150,
            "damage_received": 3000,
            "stats": {
                "score": 4800 - i * 250,
                "kills": 16 - i,
                "deaths": 16,
                "assists": 3,
                "headshots": 10,
                "bodyshots": 30,
                "legshots": 5,
            },
        })

    # 21 rounds: 13 Blue wins, 8 Red wins (Blue defends rounds 0..11, attacks 12..20)
    rounds = []
    for r in range(21):
        winner = "Blue" if (r < 7 or (12 <= r < 18)) else "Red"
        rounds.append({
            "winning_team": winner,
            "player_stats": [
                {
                    "player_puuid": my_puuid,
                    "economy": {"weapon": {"name": "Vandal"}},
                    "kill_events": [{"kill_time_in_round": 15000, "killer_puuid": my_puuid}] if r < 4 else [],
                    "damage_events": [{"headshots": 1, "bodyshots": 2, "legshots": 0, "damage": 160}],
                }
            ],
        })

    kills = [{"killer_puuid": my_puuid, "damage_weapon_name": "Vandal"} for _ in range(18)]
    kills += [{"killer_puuid": my_puuid, "damage_weapon_name": "Operator"} for _ in range(6)]

    return {
        "metadata": {
            "matchid": match_id,
            "map": "Ascent",
            "mode": "Competitive",
            "rounds_played": 21,
            "game_start": 1766600000,
            "game_length": 2100,
        },
        "teams": {
            "blue": {"has_won": True, "rounds_won": 13, "rounds_lost": 8},
            "red": {"has_won": False, "rounds_won": 8, "rounds_lost": 13},
        },
        "players": {"all_players": players},
        "rounds": rounds,
        "kills": kills,
    }


class FakeHenrikClient:
    def __init__(self, mode="ok"):
        self.mode = mode

    def get_account(self, name, tag):
        if self.mode == "401":
            raise HenrikAPIError("Неверный ключ", 401)
        if self.mode == "404":
            raise HenrikAPIError("Игрок не найден", 404)
        if self.mode == "429":
            raise HenrikAPIError("Лимит запросов", 429)
        return {
            "status": 200,
            "data": {
                "puuid": "puuid-me",
                "name": name,
                "tag": tag,
                "region": "eu",
                "account_level": 88,
                "card": {"small": "https://example.com/card.png"},
            },
        }

    def get_mmr(self, region, name, tag):
        return {
            "status": 200,
            "data": {
                "current_data": {
                    "currenttier": 16,
                    "currenttierpatched": "Platinum 2",
                    "ranking_in_tier": 67,
                    "mmr_change_to_last_game": 25,
                    "elo": 1567,
                },
                "highest_rank": {
                    "tier": 17,
                    "patched_tier": "Platinum 3",
                    "season": "e9a3",
                },
            },
        }

    def get_mmr_history(self, region, name, tag):
        return {
            "status": 200,
            "data": [
                {
                    "match_id": "real-m-1",
                    "date_raw": 1766600000,
                    "date": "2026-12-25T05:00:00Z",
                    "currenttier": 16,
                    "currenttierpatched": "Platinum 2",
                    "ranking_in_tier": 67,
                    "mmr_change_to_last_game": 25,
                    "elo": 1567,
                    "map": {"name": "Ascent"},
                }
            ],
        }

    def get_matches(self, region, name, tag, size=10):
        return {"status": 200, "data": [make_sample_henrik_match("real-m-1", "puuid-me")]}


class StatsTests(unittest.TestCase):
    def test_zero_division_safety(self):
        self.assertEqual(calc_kd(10, 0), 10.0)
        self.assertEqual(calc_kd(0, 0), 0.0)
        self.assertEqual(calc_kda(8, 0, 4), 12.0)
        self.assertEqual(calc_hs_pct(0, 0, 0), 0.0)
        self.assertEqual(calc_hs_pct(10, 30, 10), 20.0)

    def test_tracker_score_bounds(self):
        low = compute_tracker_score(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.2)
        self.assertEqual(low["total"], 0)
        high = compute_tracker_score(3.0, 60.0, 400.0, 250.0, 100.0, 10.0, 100.0, 0.2)
        self.assertEqual(high["total"], 1000)
        self.assertIn("S+", high["tier"])

    def test_parse_henrik_payloads(self):
        acc = parse_henrik_account({"data": {"puuid": "p1", "name": "DemoPlayer", "tag": "EUW", "region": "EU", "account_level": 42}})
        self.assertEqual(acc["region"], "eu")
        self.assertEqual(acc["account_level"], 42)

        mmr = parse_henrik_mmr({"data": {"current_data": {"currenttier": 15, "currenttierpatched": "Platinum 1", "ranking_in_tier": 50, "elo": 1450}}})
        self.assertEqual(mmr["current_tier_patched"], "Platinum 1")
        self.assertEqual(mmr["elo"], 1450)

        hist = parse_henrik_mmr_history({"data": [{"match_id": "m1", "date_raw": 100, "elo": 1450, "mmr_change_to_last_game": 20, "map": {"name": "Bind"}}]})
        self.assertEqual(len(hist), 1)
        self.assertEqual(hist[0]["map_name"], "Bind")

        m = parse_henrik_match(make_sample_henrik_match(), player_puuid="puuid-me")
        self.assertIsNotNone(m)
        self.assertTrue(m["won"])
        self.assertEqual(m["score_ally"], 13)
        self.assertEqual(m["score_enemy"], 8)
        self.assertEqual(m["mvp_badge"], "Match MVP")
        self.assertEqual(m["first_bloods"], 4)
        self.assertEqual(m["defense_rounds_won"], 7)
        self.assertEqual(m["defense_rounds_played"], 12)
        self.assertEqual(m["attack_rounds_won"], 6)
        self.assertEqual(m["attack_rounds_played"], 9)
        self.assertEqual(len(m["scoreboard"]), 10)
        self.assertEqual(m["weapons"][0]["name"], "Vandal")

    def test_empty_dashboard_stats(self):
        st = compute_dashboard_stats([], {}, [], [], is_demo=False)
        self.assertEqual(st["overview"]["total_matches"], 0)
        self.assertEqual(st["overview"]["kd"], 0.0)
        self.assertEqual(st["tracker_score"]["total"], 0)


class DBAndMonitorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "test.db")
        self.db = TrackerDB(self.db_path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_dedup_and_demo_isolation(self):
        self.db.ensure_demo_data()
        demo_matches = self.db.get_matches(is_demo=True)
        real_matches = self.db.get_matches(is_demo=False)
        self.assertGreaterEqual(len(demo_matches), 12)
        self.assertEqual(len(real_matches), 0)

        m = parse_henrik_match(make_sample_henrik_match("uniq-1"), player_puuid="puuid-me")
        self.assertTrue(self.db.upsert_match(m, is_demo=False))
        self.assertFalse(self.db.upsert_match(m, is_demo=False))
        self.assertEqual(len(self.db.get_matches(is_demo=False)), 1)

    def test_process_monitor_lifecycle(self):
        running_flag = {"val": False}
        mon = ProcessMonitor(self.db, poll_interval=60, detector=lambda: running_flag["val"])
        self.assertFalse(mon.poll_once(now_ts=1000))
        running_flag["val"] = True
        self.assertTrue(mon.poll_once(now_ts=1100))
        self.assertTrue(mon.poll_once(now_ts=1250))
        running_flag["val"] = False
        self.assertFalse(mon.poll_once(now_ts=1300))

        sessions = self.db.get_sessions(include_demo=False)
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0]["duration_sec"], 200)
        self.assertEqual(sessions[0]["is_active"], 0)


class HTTPIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "http_test.db")
        self.client_mode = {"mode": "ok"}
        self.app = TrackerApp(
            self.db_path,
            os.path.join(ROOT, "static"),
            api_client_factory=lambda _k: FakeHenrikClient(self.client_mode["mode"]),
            detector=lambda: False,
        )
        self.srv, self.port = create_server(self.app, port=0)
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def _get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=5) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()

    def _post(self, path, payload):
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.base + path,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_static_and_health(self):
        for p in ("/", "/styles.css", "/app.js", "/icon.svg", "/icon.ico"):
            st, _, body = self._get(p)
            self.assertEqual(st, 200, f"Failed {p}")
            self.assertGreater(len(body), 50)
        st, _, raw = self._get("/api/health")
        self.assertEqual(st, 200)
        self.assertTrue(json.loads(raw)["ok"])

    def test_dashboard_matches_and_modal(self):
        st, _, raw = self._get("/api/dashboard")
        self.assertEqual(st, 200)
        dash = json.loads(raw)
        self.assertTrue(dash["is_demo"])
        self.assertGreater(dash["overview"]["total_matches"], 0)
        self.assertGreater(dash["tracker_score"]["total"], 0)

        st, _, raw = self._get("/api/matches?mode=Competitive&agent=Jett")
        self.assertEqual(st, 200)
        mlist = json.loads(raw)["matches"]
        self.assertGreater(len(mlist), 0)
        self.assertTrue(all(m["agent"] == "Jett" for m in mlist))

        mid = mlist[0]["match_id"]
        st, _, raw = self._get(f"/api/matches/{mid}")
        self.assertEqual(st, 200)
        mdata = json.loads(raw)["match"]
        self.assertEqual(len(mdata["scoreboard"]), 10)

    def test_settings_sync_and_errors(self):
        st, res = self._post("/api/settings", {"riot_id": "DemoPlayer#EUW", "region": "eu", "api_key": "HDEV-1234567890"})
        self.assertEqual(st, 200)
        self.assertTrue(res["settings"]["has_api_key"])
        self.assertEqual(res["settings"]["riot_id"], "DemoPlayer#EUW")

        # Test error propagation (401, 404, 429)
        for code in ("401", "404", "429"):
            self.client_mode["mode"] = code
            st, err = self._post("/api/sync", {})
            self.assertEqual(st, int(code))
            self.assertFalse(err["ok"])
            self.assertTrue(len(err["error"]) > 5)

        # Test real sync + deduplication
        self.client_mode["mode"] = "ok"
        st, res = self._post("/api/sync", {})
        self.assertEqual(st, 200)
        self.assertTrue(res["ok"])
        self.assertEqual(res["synced_matches"], 1)
        self.assertEqual(res["new_matches"], 1)
        self.assertFalse(res["dashboard"]["is_demo"])
        self.assertEqual(res["dashboard"]["mmr"]["current_tier_patched"], "Platinum 2")

        # Second sync deduplicates
        st, res2 = self._post("/api/sync", {})
        self.assertEqual(st, 200)
        self.assertEqual(res2["new_matches"], 0)

        # Exports
        st, _, jbytes = self._get("/api/export/json")
        self.assertEqual(st, 200)
        jdata = json.loads(jbytes)
        self.assertEqual(jdata["settings"]["api_key"], "***HIDDEN***")
        st, _, dbbytes = self._get("/api/export/sqlite")
        self.assertEqual(st, 200)
        self.assertTrue(dbbytes.startswith(b"SQLite format 3"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
