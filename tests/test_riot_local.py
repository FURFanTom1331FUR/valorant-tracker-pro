"""Tests for local Riot Client account connection."""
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

from riot_local_client import (
    CLIENT_PLATFORM,
    NOT_RUNNING_MSG,
    REGION_SHARD_MAP,
    RiotLocalClient,
    RiotLocalError,
    agent_name,
    map_name,
    parse_lockfile,
    parse_pd_match,
    parse_pd_mmr,
    rank_name,
    read_lockfile,
    weapon_name,
)
from server import TrackerApp, create_server


PUUID = "puuid-me"


def sample_match():
    players = []
    for i in range(5):
        players.append({
            "subject": PUUID if i == 0 else f"ally-{i}",
            "gameName": "DemoPlayer" if i == 0 else f"Ally{i}",
            "tagLine": "EUW",
            "teamId": "Blue",
            "characterId": "add6443a-41bd-e414-f6ad-e58d267f4e95" if i == 0 else "8e253930-4c05-31dd-1b6c-968525494517",
            "stats": {"score": 5000 if i == 0 else 2500, "kills": 20 if i == 0 else 10, "deaths": 12, "assists": 4, "roundsPlayed": 2},
        })
    for i in range(5):
        players.append({
            "subject": f"enemy-{i}",
            "gameName": f"Enemy{i}",
            "tagLine": "RU1",
            "teamId": "Red",
            "characterId": "0e38b510-41a8-5780-5e8f-568b2a4f2d6c",
            "stats": {"score": 3000, "kills": 11, "deaths": 14, "assists": 2, "roundsPlayed": 2},
        })
    rounds = []
    for r in range(2):
        rounds.append({
            "winningTeam": "Blue",
            "playerStats": [{
                "subject": PUUID,
                "economy": {"weapon": "9c82e19d-4575-0200-1a81-3eacf00cf872"},
                "kills": [{
                    "timeSinceRoundStartMillis": 12000,
                    "killer": PUUID,
                    "finishingDamage": {"damageItem": "9c82e19d-4575-0200-1a81-3eacf00cf872"},
                }],
                "damage": [{"damage": 160, "headshots": 1, "bodyshots": 1, "legshots": 0}],
            }],
        })
    return {
        "matchInfo": {
            "matchId": "pd-match-1",
            "mapId": "/Game/Maps/Ascent/Ascent",
            "queueID": "competitive",
            "gameStartMillis": 1766600000000,
            "gameLengthMillis": 1800000,
        },
        "players": players,
        "teams": [
            {"teamId": "Blue", "won": True, "roundsWon": 13},
            {"teamId": "Red", "won": False, "roundsWon": 8},
        ],
        "roundResults": rounds,
    }


class LockfileAndMappingTests(unittest.TestCase):
    def test_parse_lockfile(self):
        parsed = parse_lockfile("Riot Client:1234:51487:secret-pass:https")
        self.assertEqual(parsed["port"], 51487)
        self.assertEqual(parsed["password"], "secret-pass")
        self.assertEqual(parsed["protocol"], "https")
        with self.assertRaises(RiotLocalError):
            parse_lockfile("broken")

    def test_missing_lockfile(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = os.path.join(tmp, "lockfile")
            with self.assertRaises(RiotLocalError) as ctx:
                read_lockfile(missing)
            self.assertIn("Riot Client", str(ctx.exception))
            status = RiotLocalClient(lockfile_path=missing).status()
            self.assertFalse(status["running"])
            self.assertIn("Запусти Riot Client", status["message"])
            self.assertNotIn("password", json.dumps(status))

    def test_mappings(self):
        self.assertEqual(rank_name(12), "Gold 1")
        self.assertEqual(rank_name(27), "Radiant")
        self.assertEqual(rank_name(0), "Без ранга")
        self.assertEqual(agent_name("add6443a-41bd-e414-f6ad-e58d267f4e95"), "Jett")
        self.assertEqual(agent_name("0e38b510-41a8-5780-5e8f-568b2a4f2d6c"), "Iso")
        self.assertEqual(agent_name("92eeef5d-43b5-1d4a-8d03-b3927a09034b"), "Veto")
        self.assertEqual(map_name("/Game/Maps/Bonsai/Bonsai"), "Split")
        self.assertEqual(map_name("/Game/Maps/Rook/Rook"), "Corrode")
        self.assertEqual(weapon_name("9c82e19d-4575-0200-1a81-3eacf00cf872"), "Vandal")
        self.assertEqual(weapon_name("a03b24d3-4319-996d-0f8c-94bbfba1dfc7"), "Operator")
        self.assertEqual(REGION_SHARD_MAP["latam"], "na")
        self.assertEqual(REGION_SHARD_MAP["br"], "na")

    def test_scout_uses_mapped_shard(self):
        from unittest.mock import patch

        puuid = "01234567-89ab-cdef-0123-456789abcdef"
        client = RiotLocalClient()
        client._local_session = lambda _lock: {"access_token": "access", "entitlements": "entitlements"}
        client._client_version = lambda: "version"
        pd_calls = []

        def pd_get(shard, path, _session, _version):
            pd_calls.append((shard, path))
            return 200, {"LatestCompetitiveUpdate": {"TierAfterUpdate": 14}}

        client._pd_get = pd_get
        with patch("riot_local_client.read_lockfile", return_value={"port": 1}), patch(
            "riot_local_client.detect_region_from_log", return_value="latam"
        ):
            result = client.scout_player(puuid)

        self.assertIsNotNone(result)
        self.assertEqual(pd_calls[0][0], "na")

    def test_live_match_uses_mapped_shard_and_platform(self):
        from unittest.mock import patch

        client = RiotLocalClient(fetcher=lambda *_a, **_k: (404, {}))
        client._local_session = lambda _lock: {
            "puuid": "01234567-89ab-cdef-0123-456789abcdef",
            "access_token": "access",
            "entitlements": "entitlements",
        }
        client._client_version = lambda: "version"
        glz_calls = []
        original_glz_get = client._glz_get

        def track_glz_get(region, shard, path, session, version):
            glz_calls.append((region, shard))
            return original_glz_get(region, shard, path, session, version)

        client._glz_get = track_glz_get
        with patch("riot_local_client.read_lockfile", return_value={"port": 1}), patch(
            "riot_local_client.detect_region_from_log", return_value="br"
        ), patch(
            "riot_local_client.refresh_name_maps"
        ):
            result = client.get_live_match()

        self.assertFalse(result["in_match"])
        self.assertEqual(glz_calls[0], ("br", "na"))
        captured = {}

        def capture_fetcher(_url, headers, **_kwargs):
            captured.update(headers)
            return 404, {}

        client.fetcher = capture_fetcher
        client._glz_get("br", "na", "/test", {"access_token": "a", "entitlements": "e"}, "v")
        self.assertEqual(captured["X-Riot-ClientPlatform"], CLIENT_PLATFORM)

    def test_parse_mmr_and_match(self):
        mmr = parse_pd_mmr({
            "LatestCompetitiveUpdate": {
                "TierAfterUpdate": 14,
                "RankedRatingAfterUpdate": 55,
                "RankedRatingEarned": 18,
                "SeasonID": "s1",
            },
            "QueueSkills": {
                "competitive": {
                    "SeasonalInfoBySeasonID": {
                        "s1": {"CompetitiveTier": 14, "RankedRating": 55, "NumberOfGames": 10},
                        "s0": {"CompetitiveTier": 16, "RankedRating": 20, "NumberOfGames": 8},
                    }
                }
            },
        })
        self.assertEqual(mmr["current_tier_patched"], "Gold 3")
        self.assertEqual(mmr["ranking_in_tier"], 55)
        self.assertEqual(mmr["peak_tier_patched"], "Platinum 2")

        m = parse_pd_match(sample_match(), PUUID)
        self.assertIsNotNone(m)
        self.assertEqual(m["map_name"], "Ascent")
        self.assertEqual(m["agent"], "Jett")
        self.assertEqual(m["mode"], "Competitive")
        self.assertTrue(m["won"])
        self.assertEqual(m["score_ally"], 13)
        self.assertEqual(m["score_enemy"], 8)
        self.assertEqual(len(m["scoreboard"]), 10)
        self.assertEqual(m["first_bloods"], 2)
        self.assertEqual(m["weapons"][0]["name"], "Vandal")
        self.assertEqual(m["mvp_badge"], "Match MVP")

    def test_network_error_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = os.path.join(tmp, "lockfile")
            with open(lock, "w", encoding="utf-8") as f:
                f.write("Riot Client:1:9:pw:https")

            def boom(*_a, **_k):
                raise RiotLocalError("Нет связи с локальным Riot Client или серверами Riot. Проверьте, что клиент запущен и есть интернет.", 503)

            status = RiotLocalClient(lockfile_path=lock, fetcher=boom).status()
            self.assertFalse(status["running"])
            self.assertEqual(status["message"], NOT_RUNNING_MSG)


class FakeLocal(RiotLocalClient):
    def status(self):
        return {"ok": True, "running": True, "logged_in": True, "riot_id": "DemoPlayer#EUW", "region": "eu", "message": "Riot Client обнаружен — DemoPlayer#EUW"}

    def sync(self):
        match = parse_pd_match(sample_match(), PUUID)
        return {
            "puuid": PUUID,
            "riot_name": "DemoPlayer",
            "riot_tag": "EUW",
            "region": "eu",
            "mmr": parse_pd_mmr({"LatestCompetitiveUpdate": {"TierAfterUpdate": 13, "RankedRatingAfterUpdate": 40, "RankedRatingEarned": 20}}),
            "mmr_history": [],
            "matches": [match],
        }


class LocalHttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = TrackerApp(os.path.join(self.tmp.name, "t.db"), os.path.join(ROOT, "static"), detector=lambda: False)
        self.app.riot_local_factory = lambda: FakeLocal()
        self.srv, self.port = create_server(self.app, port=0)
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def test_status_and_sync(self):
        with urllib.request.urlopen(self.base + "/api/riot-local/status", timeout=5) as r:
            data = json.loads(r.read().decode("utf-8"))
        self.assertTrue(data["running"])
        self.assertEqual(data["riot_id"], "DemoPlayer#EUW")
        req = urllib.request.Request(self.base + "/api/riot-local/sync", data=b"{}", method="POST")
        with urllib.request.urlopen(req, timeout=5) as r:
            res = json.loads(r.read().decode("utf-8"))
        self.assertTrue(res["ok"])
        self.assertEqual(res["source"], "riot_local")
        self.assertFalse(res["dashboard"]["is_demo"])
        self.assertEqual(res["dashboard"]["settings"]["riot_id"], "DemoPlayer#EUW")
        self.assertEqual(res["synced_matches"], 1)
        req2 = urllib.request.Request(self.base + "/api/riot-local/sync", data=b"{}", method="POST")
        with urllib.request.urlopen(req2, timeout=5) as r:
            res2 = json.loads(r.read().decode("utf-8"))
        self.assertEqual(res2["new_matches"], 0)


    def test_names_map_and_roundtime_fb(self):
        from valorant_assets import ValorantAssetManager
        m = sample_match()
        for p in m["players"]:
            p["gameName"] = ""
            p["tagLine"] = ""
        m["roundResults"][0]["firstBloodPlayer"] = PUUID
        m["roundResults"][1]["playerStats"][0]["kills"][0].pop("timeSinceRoundStartMillis", None)
        m["roundResults"][1]["playerStats"][0]["kills"][0]["roundTime"] = 9500
        names_map = {PUUID.lower(): ("Madara", "YG73"), "enemy-0": ("vixis", "ohio")}
        parsed = parse_pd_match(m, PUUID, names_map=names_map)
        self.assertEqual(parsed["first_bloods"], 2)
        me = next(x for x in parsed["scoreboard"] if x["is_me"])
        self.assertEqual(me["name"], "Madara")
        self.assertEqual(me["tag"], "YG73")
        en = next(x for x in parsed["scoreboard"] if x["name"] == "vixis")
        self.assertEqual(en["tag"], "ohio")

        am = ValorantAssetManager(os.path.join(ROOT, "static"))
        self.assertTrue(am.get_agent_assets("Jett")["icon"].endswith("/jett_icon.png"))
        self.assertTrue(am.get_agent_assets("Iso")["portrait"].endswith("/iso_portrait.png"))
        self.assertTrue(am.get_map_assets("Icebox")["splash"].endswith("/icebox_splash.png"))
        self.assertTrue(am.get_weapon_assets("Vandal")["icon"].endswith("/vandal.png"))


if __name__ == "__main__":
    unittest.main()
