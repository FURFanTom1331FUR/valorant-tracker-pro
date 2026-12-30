"""Read-only local Riot Client bridge for Valorant Tracker Pro.

Reads the Riot Client lockfile and talks to the local Riot Client HTTPS API
and official Riot PD endpoints. Tokens stay in memory only and are never
written to disk, the database, or logs. No game memory access and no Vanguard
interaction.
"""
from __future__ import annotations

import base64
import json
import time
import os
import re
import ssl
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple


NOT_RUNNING_MSG = (
    "Запусти Riot Client или Valorant, затем нажми «Подключить из Riot Client» — "
    "аккаунт подтянется автоматически без паролей и ключей."
)

CLIENT_PLATFORM = base64.b64encode(
    json.dumps(
        {
            "platformType": "PC",
            "platformOS": "Windows",
            "platformOSVersion": "10.0.19042.1.256.64bit",
            "platformChipset": "Unknown",
        },
        separators=(",", ":"),
    ).encode("utf-8")
).decode("ascii")

REGION_SHARD_MAP = {
    "eu": "eu",
    "na": "na",
    "ap": "ap",
    "kr": "kr",
    "latam": "na",
    "br": "na",
}

FALLBACK_CLIENT_VERSION = "release-13.11-shipping-8-6022148"

RANKS = {
    0: "Без ранга", 1: "Без ранга", 2: "Без ранга",
    3: "Iron 1", 4: "Iron 2", 5: "Iron 3",
    6: "Bronze 1", 7: "Bronze 2", 8: "Bronze 3",
    9: "Silver 1", 10: "Silver 2", 11: "Silver 3",
    12: "Gold 1", 13: "Gold 2", 14: "Gold 3",
    15: "Platinum 1", 16: "Platinum 2", 17: "Platinum 3",
    18: "Diamond 1", 19: "Diamond 2", 20: "Diamond 3",
    21: "Ascendant 1", 22: "Ascendant 2", 23: "Ascendant 3",
    24: "Immortal 1", 25: "Immortal 2", 26: "Immortal 3",
    27: "Radiant",
}

AGENTS = {
    "e370fa57-4757-3604-3648-499e1f642d3f": "Gekko",
    "dade69b4-4f5a-8528-247b-219e5a1facd6": "Fade",
    "5f8d3a7f-467b-97f3-062c-13acf203c006": "Breach",
    "cc8b64c8-4b25-4ff9-6e7f-37b4da43d235": "Deadlock",
    "b444168c-4e35-8076-db47-ef9bf368f384": "Tejo",
    "f94c3b30-42be-e959-889c-5aa313dba261": "Raze",
    "22697a3d-45bf-8dd7-4fec-84a9e28c69d7": "Chamber",
    "601dbbe7-43ce-be57-2a40-4abd24953621": "KAY/O",
    "6f2a04ca-43e0-be17-7f36-b3908627744d": "Skye",
    "117ed9e3-49f3-6512-3ccf-0cada7e3823b": "Cypher",
    "320b2a48-4d9b-a075-30f1-1f93a9b638fa": "Sova",
    "7c8a4701-4de6-9355-b254-e09bc2a34b72": "Miks",
    "1e58de9c-4950-5125-93e9-a0aee9f98746": "Killjoy",
    "95b78ed7-4637-86d9-7e41-71ba8c293152": "Harbor",
    "efba5359-4016-a1e5-7626-b1ae76895940": "Vyse",
    "707eab51-4836-f488-046a-cda6bf494859": "Viper",
    "ddd5a15c-4fbe-42fa-3789-11a55ca5ee04": "Hush",
    "eb93336a-449b-9c1b-0a54-a891f7921d69": "Phoenix",
    "92eeef5d-43b5-1d4a-8d03-b3927a09034b": "Veto",
    "41fb69c1-4189-7b37-f117-bcaf1e96f1bf": "Astra",
    "9f0d8ba9-4140-b941-57d3-a7ad57c6b417": "Brimstone",
    "0e38b510-41a8-5780-5e8f-568b2a4f2d6c": "Iso",
    "1dbf2edd-4729-0984-3115-daa5eed44993": "Clove",
    "bb2a4828-46eb-8cd1-e765-15848195d751": "Neon",
    "7f94d92c-4234-0a36-9646-3a87eb8b5c89": "Yoru",
    "df1cb487-4902-002e-5c17-d28e83e78588": "Waylay",
    "569fdd95-4d10-43ab-ca70-79becc718b46": "Sage",
    "a3bfb853-43b2-7238-a4f1-ad90e9e46bcc": "Reyna",
    "8e253930-4c05-31dd-1b6c-968525494517": "Omen",
    "add6443a-41bd-e414-f6ad-e58d267f4e95": "Jett",
}

MAPS = {
    "/game/maps/ascent/ascent": "Ascent",
    "/game/maps/bonsai/bonsai": "Split",
    "/game/maps/canyon/canyon": "Fracture",
    "/game/maps/duality/duality": "Bind",
    "/game/maps/foxtrot/foxtrot": "Breeze",
    "/game/maps/hurm/hurm_alley/hurm_alley": "District",
    "/game/maps/hurm/hurm_bowl/hurm_bowl": "Kasbah",
    "/game/maps/hurm/hurm_helix/hurm_helix": "Drift",
    "/game/maps/hurm/hurm_hightide/hurm_hightide": "Glitch",
    "/game/maps/hurm/hurm_yard/hurm_yard": "Piazza",
    "/game/maps/infinity/infinity": "Abyss",
    "/game/maps/jam/jam": "Lotus",
    "/game/maps/juliett/juliett": "Sunset",
    "/game/maps/pitt/pitt": "Pearl",
    "/game/maps/plummet/plummet": "Summit",
    "/game/maps/port/port": "Icebox",
    "/game/maps/rook/rook": "Corrode",
    "/game/maps/triad/triad": "Haven",
    "/game/maps/poveglia/range": "The Range",
    "/game/maps/npev2/npev2": "Basic Training",
}

WEAPONS = {
    "63e6c2b6-4a8e-869c-3d4c-e38355226584": "Odin",
    "55d8a0f4-4274-ca67-fe2c-06ab45efdf58": "Ares",
    "9c82e19d-4575-0200-1a81-3eacf00cf872": "Vandal",
    "8db0a1bf-4a50-832a-4566-faaaa6d250ca": "Warden",
    "ae3de142-4d85-2547-dd26-4e90bed35cf7": "Bulldog",
    "ee8e8d15-496b-07ac-e5f6-8fae5d4c7b1a": "Phantom",
    "ec845bf4-4f79-ddda-a3da-0db3774b2794": "Judge",
    "910be174-449b-c412-ab22-d0873436b21b": "Bucky",
    "44d4e95c-4157-0037-81b2-17841bf2e8e3": "Frenzy",
    "29a0cfab-485b-f5d5-779a-b59f85e204a8": "Classic",
    "410b2e0b-4ceb-1321-1727-20858f7f3477": "Bandit",
    "1baa85b4-4c70-1284-64bb-6481dfc3bb4e": "Ghost",
    "e336c6b8-418d-9340-d77f-7a9e4cfe0702": "Sheriff",
    "42da8ccc-40d5-affc-beec-15aa47b42eda": "Shorty",
    "a03b24d3-4319-996d-0f8c-94bbfba1dfc7": "Operator",
    "4ade7faa-4cf1-8376-95ef-39884480959b": "Guardian",
    "5f0aaf7a-4289-3998-d5ff-eb9a5cf7ef5c": "Outlaw",
    "c4883e50-4494-202c-3ec3-6b8a9284f00b": "Marshal",
    "462080d1-4035-2937-7c09-27aa2a5c27a7": "Spectre",
    "f7e1b454-4ad4-1063-ec0a-159e56b58941": "Stinger",
    "2f59173c-4bed-b6c3-2191-dea9b58be9c7": "Melee",
}

QUEUES = {
    "competitive": "Competitive",
    "unrated": "Unrated",
    "swiftplay": "Swiftplay",
    "deathmatch": "Deathmatch",
    "spikerush": "Spike Rush",
    "ggteam": "Escalation",
    "onefa": "Replication",
    "premier": "Premier",
    "hurm": "Team Deathmatch",
    "newmap": "New Map",
    "snowball": "Snowball Fight",
    "": "Custom",
}

_name_cache: Dict[str, Dict[str, str]] = {"agents": {}, "maps": {}, "weapons": {}}
_name_cache_loaded = False


class RiotLocalError(Exception):
    def __init__(self, message: str, status_code: int = 400, running: bool = False):
        super().__init__(message)
        self.status_code = status_code
        self.running = running


def rank_name(tier: Any) -> str:
    try:
        t = int(tier or 0)
    except (TypeError, ValueError):
        t = 0
    return RANKS.get(t, "Без ранга")


def agent_name(uuid: Any) -> str:
    key = str(uuid or "").strip().lower()
    if not key:
        return "Unknown"
    return _name_cache["agents"].get(key) or AGENTS.get(key) or "Unknown"


def weapon_name(uuid: Any) -> str:
    key = str(uuid or "").strip().lower()
    if not key:
        return ""
    return _name_cache["weapons"].get(key) or WEAPONS.get(key) or ""


def map_name(map_id: Any) -> str:
    raw = str(map_id or "").strip()
    if not raw:
        return "Unknown"
    key = raw.lower()
    if key in _name_cache["maps"]:
        return _name_cache["maps"][key]
    if key in MAPS:
        return MAPS[key]
    tail = raw.rstrip("/").split("/")[-1]
    return tail or "Unknown"


def queue_name(queue_id: Any) -> str:
    key = str(queue_id or "").strip().lower()
    return QUEUES.get(key, key.title() if key else "Custom")


def parse_lockfile(text: str) -> Dict[str, Any]:
    raw = (text or "").strip()
    parts = raw.split(":")
    if len(parts) < 5:
        raise RiotLocalError("Файл lockfile Riot Client повреждён или имеет неизвестный формат.", 400)
    name, pid, port, password, protocol = parts[0], parts[1], parts[2], parts[3], parts[4]
    if not port.isdigit() or not password:
        raise RiotLocalError("Файл lockfile Riot Client повреждён или имеет неизвестный формат.", 400)
    return {
        "name": name,
        "pid": int(pid) if str(pid).isdigit() else 0,
        "port": int(port),
        "password": password,
        "protocol": protocol or "https",
    }


def default_lockfile_path() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(base, "Riot Games", "Riot Client", "Config", "lockfile")


def default_shooter_log_path() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(base, "VALORANT", "Saved", "Logs", "ShooterGame.log")


def read_lockfile(path: Optional[str] = None) -> Dict[str, Any]:
    p = path or default_lockfile_path()
    if not os.path.isfile(p):
        raise RiotLocalError(NOT_RUNNING_MSG, 409, running=False)
    try:
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        raise RiotLocalError(NOT_RUNNING_MSG, 409, running=False)
    return parse_lockfile(text)


def detect_region_from_log(path: Optional[str] = None) -> str:
    p = path or default_shooter_log_path()
    if not os.path.isfile(p):
        return "eu"
    try:
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return "eu"
    m = re.search(r"https://pd\.([a-z]+)\.a\.pvp\.net", text, re.I)
    if not m:
        m = re.search(r"https://glz-[a-z0-9-]+\.([a-z]+)\.a\.pvp\.net", text, re.I)
    if m:
        shard = m.group(1).lower()
        if shard in ("eu", "na", "ap", "kr", "latam", "br"):
            return shard
    return "eu"


def detect_client_version_from_log(path: Optional[str] = None) -> str:
    p = path or default_shooter_log_path()
    if not os.path.isfile(p):
        return ""
    try:
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return ""
    m = re.search(r"CI server version:\s*(\S+)", text)
    if m:
        return m.group(1).strip()
    m = re.search(r"(release-\d+\.\d+-shipping-\d+-\d+)", text)
    return m.group(1) if m else ""


def _ssl_local() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _ssl_remote() -> ssl.SSLContext:
    # Python on this Windows install may not see the Windows CA store.
    # certifi provides a public CA bundle and keeps TLS verification enabled.
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def http_json(
    url: str,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 12.0,
    local: bool = False,
    method: str = "GET",
    data: Optional[bytes] = None,
) -> Tuple[int, Any]:
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    ctx = _ssl_local() if local else _ssl_remote()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            if not raw:
                return int(resp.status), {}
            return int(resp.status), json.loads(raw)
    except urllib.error.HTTPError as e:
        body: Any = {}
        try:
            body = json.loads(e.read().decode("utf-8", errors="replace") or "{}")
        except Exception:
            body = {}
        return int(e.code), body
    except (urllib.error.URLError, TimeoutError, ssl.SSLError, OSError):
        raise RiotLocalError(
            "Нет связи с локальным Riot Client или серверами Riot. Проверьте, что клиент запущен и есть интернет.",
            503,
        )
    except json.JSONDecodeError:
        raise RiotLocalError("Сервер Riot вернул некорректный ответ.", 502)


def refresh_name_maps(fetcher: Optional[Callable[..., Tuple[int, Any]]] = None) -> None:
    global _name_cache_loaded
    if _name_cache_loaded:
        return
    _name_cache_loaded = True
    get = fetcher or http_json
    try:
        st, data = get("https://valorant-api.com/v1/agents?isPlayableCharacter=true", timeout=6)
        if st == 200 and isinstance(data, dict):
            for a in data.get("data") or []:
                if isinstance(a, dict) and a.get("uuid") and a.get("displayName"):
                    _name_cache["agents"][str(a["uuid"]).lower()] = str(a["displayName"])
        st, data = get("https://valorant-api.com/v1/maps", timeout=6)
        if st == 200 and isinstance(data, dict):
            for m in data.get("data") or []:
                if isinstance(m, dict) and m.get("mapUrl") and m.get("displayName"):
                    _name_cache["maps"][str(m["mapUrl"]).lower()] = str(m["displayName"])
        st, data = get("https://valorant-api.com/v1/weapons", timeout=6)
        if st == 200 and isinstance(data, dict):
            for w in data.get("data") or []:
                if isinstance(w, dict) and w.get("uuid") and w.get("displayName"):
                    _name_cache["weapons"][str(w["uuid"]).lower()] = str(w["displayName"])
    except Exception:
        return


def fetch_remote_version(fetcher: Optional[Callable[..., Tuple[int, Any]]] = None) -> str:
    get = fetcher or http_json
    try:
        st, data = get("https://valorant-api.com/v1/version", timeout=6)
        if st == 200 and isinstance(data, dict):
            ver = (data.get("data") or {}).get("riotClientVersion")
            if ver:
                return str(ver)
    except Exception:
        return ""
    return ""


def _basic_auth(password: str) -> str:
    token = base64.b64encode(("riot:" + password).encode("utf-8")).decode("ascii")
    return "Basic " + token


class RiotLocalClient:
    def __init__(
        self,
        lockfile_path: Optional[str] = None,
        log_path: Optional[str] = None,
        fetcher: Optional[Callable[..., Tuple[int, Any]]] = None,
    ):
        self.lockfile_path = lockfile_path
        self.log_path = log_path
        self.fetcher = fetcher or http_json

    def status(self) -> Dict[str, Any]:
        region = detect_region_from_log(self.log_path)
        try:
            lock = read_lockfile(self.lockfile_path)
        except RiotLocalError:
            return {
                "ok": True,
                "running": False,
                "logged_in": False,
                "riot_id": "",
                "region": region,
                "message": NOT_RUNNING_MSG,
            }
        try:
            session = self._local_session(lock)
        except RiotLocalError as e:
            if e.status_code == 503:
                return {
                    "ok": True,
                    "running": False,
                    "logged_in": False,
                    "riot_id": "",
                    "region": region,
                    "message": NOT_RUNNING_MSG,
                }
            return {
                "ok": True,
                "running": True,
                "logged_in": False,
                "riot_id": "",
                "region": region,
                "message": str(e),
            }
        name = session.get("game_name") or ""
        tag = session.get("tag_line") or ""
        riot_id = (name + "#" + tag) if name and tag else ""
        session["access_token"] = ""
        session["entitlements"] = ""
        return {
            "ok": True,
            "running": True,
            "logged_in": bool(session.get("puuid")),
            "riot_id": riot_id,
            "region": region,
            "message": "Riot Client обнаружен" + ((" — " + riot_id) if riot_id else ""),
        }

    def _local_get(self, lock: Dict[str, Any], path: str) -> Tuple[int, Any]:
        url = "https://127.0.0.1:%s%s" % (lock["port"], path)
        headers = {
            "Authorization": _basic_auth(lock["password"]),
            "Accept": "application/json",
        }
        return self.fetcher(url, headers=headers, timeout=8, local=True)

    def _local_session(self, lock: Dict[str, Any]) -> Dict[str, str]:
        st, ent = self._local_get(lock, "/entitlements/v1/token")
        if st != 200 or not isinstance(ent, dict) or not ent.get("accessToken"):
            raise RiotLocalError(
                "Riot Client запущен, но вход в аккаунт ещё не выполнен. Войди в Riot Client и попробуй снова.",
                401,
                running=True,
            )

        access = str(ent.get("accessToken") or "")
        entitlements = str(ent.get("token") or "")
        puuid = str(ent.get("subject") or "")
        game_name = ""
        tag_line = ""

        for path in ("/player-account/aliases/v1/active", "/chat/v1/session"):
            try:
                ast, alias = self._local_get(lock, path)
            except RiotLocalError:
                continue
            if ast != 200:
                continue
            if isinstance(alias, list) and alias and isinstance(alias[0], dict):
                alias = alias[0]
            if not isinstance(alias, dict):
                continue
            game_name = str(alias.get("game_name") or alias.get("gameName") or game_name)
            tag_line = str(alias.get("tag_line") or alias.get("tagLine") or tag_line)
            if not puuid:
                puuid = str(alias.get("puuid") or alias.get("subject") or "")
            if game_name and tag_line:
                break

        if not game_name or not tag_line:
            try:
                ust, info = self._local_get(lock, "/rso-auth/v1/authorization/userinfo")
                if ust == 200 and isinstance(info, dict):
                    acct = info.get("acct") if isinstance(info.get("acct"), dict) else info
                    game_name = str((acct or {}).get("game_name") or game_name)
                    tag_line = str((acct or {}).get("tag_line") or tag_line)
                    if not puuid:
                        puuid = str(info.get("sub") or "")
            except RiotLocalError:
                pass

        return {
            "access_token": access,
            "entitlements": entitlements,
            "puuid": puuid,
            "game_name": game_name,
            "tag_line": tag_line,
        }

    def _client_version(self) -> str:
        ver = detect_client_version_from_log(self.log_path)
        if ver:
            return ver
        ver = fetch_remote_version(self.fetcher)
        return ver or FALLBACK_CLIENT_VERSION

    def _pd_get(self, shard: str, path: str, session: Dict[str, str], version: str) -> Tuple[int, Any]:
        url = "https://pd.%s.a.pvp.net%s" % (shard, path)
        headers = {
            "Authorization": "Bearer " + session["access_token"],
            "X-Riot-Entitlements-JWT": session["entitlements"],
            "X-Riot-ClientPlatform": CLIENT_PLATFORM,
            "X-Riot-ClientVersion": version,
            "Accept": "application/json",
            "User-Agent": "RiotClient/92.0.0.1652 rso-auth (Windows;10;;Professional, x64)",
        }
        return self.fetcher(url, headers=headers, timeout=15, local=False)

    def _pd_put(self, shard: str, path: str, payload: Any, session: Dict[str, str], version: str) -> Tuple[int, Any]:
        url = "https://pd.%s.a.pvp.net%s" % (shard, path)
        headers = {
            "Authorization": "Bearer " + session["access_token"],
            "X-Riot-Entitlements-JWT": session["entitlements"],
            "X-Riot-ClientPlatform": CLIENT_PLATFORM,
            "X-Riot-ClientVersion": version,
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "RiotClient/92.0.0.1652 rso-auth (Windows;10;;Professional, x64)",
        }
        raw = json.dumps(payload).encode("utf-8")
        try:
            return self.fetcher(url, headers=headers, timeout=15, local=False, method="PUT", data=raw)
        except TypeError:
            return 0, []

    def _resolve_names(self, shard: str, puuids: List[str], session: Dict[str, str], version: str) -> Dict[str, Tuple[str, str]]:
        names_map: Dict[str, Tuple[str, str]] = {}
        uniq = list(dict.fromkeys(p for p in puuids if p))
        for i in range(0, len(uniq), 50):
            chunk = uniq[i:i + 50]
            try:
                st, data = self._pd_put(shard, "/name-service/v2/players", chunk, session, version)
            except RiotLocalError:
                continue
            if st == 200 and isinstance(data, list):
                for item in data:
                    if not isinstance(item, dict):
                        continue
                    subj = str(item.get("Subject") or "").lower()
                    gn = str(item.get("GameName") or "").strip()
                    tl = str(item.get("TagLine") or "").strip()
                    if subj and gn:
                        names_map[subj] = (gn, tl)
        return names_map

    def scout_player(self, puuid: str) -> Optional[Dict[str, Any]]:
        """Best-effort fast lookup of another player's current rank via local Riot PD API (cached 5 min)."""
        if not puuid or len(puuid) < 20 or puuid.startswith("demo-"):
            return None
        cache = getattr(self, "_scout_cache", None)
        if cache is None:
            cache = {}
            self._scout_cache = cache
        now = time.time()
        hit = cache.get(puuid)
        if hit and now - hit[0] < 300:
            return hit[1]
        try:
            lock = read_lockfile(self.lockfile_path)
            if not lock:
                return None
            session = self._local_session(lock)
            region = detect_region_from_log(self.log_path)
            shard = REGION_SHARD_MAP.get(region, "eu")
            version = self._client_version()
            status, mmr_raw = self._pd_get(shard, f"/mmr/v1/players/{puuid}", session, version)
            if status == 200 and isinstance(mmr_raw, dict):
                parsed = parse_pd_mmr(mmr_raw)
                cache[puuid] = (now, parsed)
                return parsed
        except Exception:
            pass
        cache[puuid] = (now, None)
        return None

    def _glz_get(
        self,
        region: str,
        shard: str,
        path: str,
        session: Dict[str, Any],
        version: str,
    ) -> Tuple[int, Any]:
        url = f"https://glz-{region}-1.{shard}.a.pvp.net{path}"
        headers = {
            "Authorization": "Bearer " + session["access_token"],
            "X-Riot-Entitlements-JWT": session["entitlements"],
            "X-Riot-ClientPlatform": CLIENT_PLATFORM,
            "X-Riot-ClientVersion": version,
        }
        return self.fetcher(url, headers=headers, timeout=8)

    def get_live_match(self) -> Dict[str, Any]:
        """Read-only check of current PREGAME or INGAME match via local Riot Client lockfile."""
        try:
            lock = read_lockfile(self.lockfile_path)
            session = self._local_session(lock)
        except Exception:
            return {"in_match": False, "phase": "IDLE", "riot_running": False}

        puuid = session.get("puuid") or ""
        if not puuid:
            return {"in_match": False, "phase": "IDLE", "riot_running": True}

        refresh_name_maps(self.fetcher)
        region = detect_region_from_log(self.log_path)
        shard = REGION_SHARD_MAP.get(region, "eu")
        version = self._client_version()

        phase = "MENUS"
        match_data = None
        match_id = ""
        try:
            st, pre_p = self._glz_get(region, shard, f"/pregame/v1/players/{puuid}", session, version)
            if st == 200 and isinstance(pre_p, dict) and pre_p.get("MatchID"):
                match_id = str(pre_p["MatchID"])
                mst, mdata = self._glz_get(region, shard, f"/pregame/v1/matches/{match_id}", session, version)
                if mst == 200 and isinstance(mdata, dict):
                    phase = "PREGAME"
                    match_data = mdata
        except Exception:
            pass

        if match_data is None:
            try:
                st, core_p = self._glz_get(region, shard, f"/core-game/v1/players/{puuid}", session, version)
                if st == 200 and isinstance(core_p, dict) and core_p.get("MatchID"):
                    match_id = str(core_p["MatchID"])
                    mst, mdata = self._glz_get(region, shard, f"/core-game/v1/matches/{match_id}", session, version)
                    if mst == 200 and isinstance(mdata, dict):
                        phase = "INGAME"
                        match_data = mdata
            except Exception:
                pass

        if not match_data:
            session["access_token"] = ""
            session["entitlements"] = ""
            return {"in_match": False, "phase": phase, "riot_running": True, "puuid": puuid}

        raw_players = []
        if phase == "PREGAME":
            ally_team = match_data.get("AllyTeam") if isinstance(match_data.get("AllyTeam"), dict) else {}
            team_id = str(ally_team.get("TeamID") or "Blue")
            for p in ally_team.get("Players") or []:
                if isinstance(p, dict):
                    p2 = dict(p)
                    p2["_team"] = team_id
                    raw_players.append(p2)
        else:
            for p in match_data.get("Players") or []:
                if isinstance(p, dict):
                    p2 = dict(p)
                    p2["_team"] = str(p.get("TeamID") or "Blue")
                    raw_players.append(p2)

        puuids = [str(p.get("Subject") or "") for p in raw_players if p.get("Subject")]
        names_map = self._resolve_names(shard, puuids, session, version) if puuids else {}
        if session.get("game_name"):
            names_map.setdefault(puuid.lower(), (session["game_name"], session.get("tag_line") or ""))

        players_out = []
        my_team = "Blue"
        for p in raw_players:
            subj = str(p.get("Subject") or "")
            is_me = subj.lower() == puuid.lower()
            team = str(p.get("_team") or "Blue")
            if is_me:
                my_team = team
            gn, tl = names_map.get(subj.lower(), ("Player", ""))
            ident = p.get("PlayerIdentity") if isinstance(p.get("PlayerIdentity"), dict) else {}
            incognito = bool(ident.get("Incognito"))
            level = int(ident.get("AccountLevel") or 0)
            char_id = str(p.get("CharacterID") or "").lower()
            agent = agent_name(char_id) if char_id else "Выбор агента"
            mmr = None
            try:
                mmr = self.scout_player(subj)
            except Exception:
                mmr = None
            players_out.append({
                "puuid": subj,
                "name": f"{agent}" if (incognito and not is_me) else gn,
                "tag": "" if (incognito and not is_me) else tl,
                "is_me": is_me,
                "team": team,
                "agent": agent,
                "account_level": level,
                "rank_tier": int((mmr or {}).get("current_tier") or 0),
                "rank_name": (mmr or {}).get("current_tier_patched") or "Без ранга",
            })

        map_id = str(match_data.get("MapID") or "")
        mode_id = str(match_data.get("QueueID") or match_data.get("ModeID") or "Unrated")
        session["access_token"] = ""
        session["entitlements"] = ""
        return {
            "in_match": True,
            "phase": phase,
            "riot_running": True,
            "match_id": match_id,
            "map_name": map_name(map_id) if map_id else "Неизвестно",
            "mode": mode_id.capitalize() if mode_id else "Unrated",
            "my_team": my_team,
            "players": players_out,
        }

    def sync(self, known_match_ids: Optional[List[str]] = None) -> Dict[str, Any]:
        lock = read_lockfile(self.lockfile_path)
        session = self._local_session(lock)
        if not session.get("puuid"):
            raise RiotLocalError(
                "Не удалось определить аккаунт в Riot Client. Войди в аккаунт и попробуй снова.",
                401,
                running=True,
            )

        refresh_name_maps(self.fetcher)
        shard = detect_region_from_log(self.log_path)
        version = self._client_version()
        puuid = session["puuid"]

        account_level = 0
        try:
            xst, xp_raw = self._pd_get(shard, "/account-xp/v1/players/" + puuid, session, version)
            if xst == 200 and isinstance(xp_raw, dict):
                prog = xp_raw.get("Progress") if isinstance(xp_raw.get("Progress"), dict) else {}
                account_level = int(prog.get("Level") or 0)
        except Exception:
            account_level = 0

        mmr = None
        st, mmr_raw = self._pd_get(shard, "/mmr/v1/players/" + puuid, session, version)
        if st == 200 and isinstance(mmr_raw, dict):
            mmr = parse_pd_mmr(mmr_raw)
        elif st in (401, 403):
            raise RiotLocalError(
                "Riot отклонил сессию. Перезапусти Riot Client, войди в аккаунт и попробуй снова.",
                st,
                running=True,
            )

        history_mmr: List[Dict[str, Any]] = []
        st, upd = self._pd_get(
            shard,
            "/mmr/v1/players/" + puuid + "/competitiveupdates?startIndex=0&endIndex=20",
            session,
            version,
        )
        if st == 200 and isinstance(upd, dict):
            history_mmr = parse_pd_competitive_updates(upd)

        match_ids: List[str] = []
        history_total = 0
        page = 20
        start = 0
        seen_ids = set()
        while start < 400:
            st, hist = self._pd_get(
                shard,
                "/match-history/v1/history/" + puuid + f"?startIndex={start}&endIndex={start + page}",
                session,
                version,
            )
            if st in (401, 403) and start == 0:
                raise RiotLocalError("Riot отклонил сессию при загрузке истории матчей.", st, running=True)
            if st == 429:
                time.sleep(1.5)
                st, hist = self._pd_get(
                    shard,
                    "/match-history/v1/history/" + puuid + f"?startIndex={start}&endIndex={start + page}",
                    session,
                    version,
                )
            if st != 200 or not isinstance(hist, dict):
                break
            try:
                history_total = max(history_total, int(hist.get("Total") or 0))
            except (TypeError, ValueError):
                pass
            items = hist.get("History") or []
            added_here = 0
            for item in items:
                if isinstance(item, dict) and item.get("MatchID"):
                    mid = str(item["MatchID"])
                    if mid not in seen_ids:
                        seen_ids.add(mid)
                        match_ids.append(mid)
                        added_here += 1
            if not items or added_here == 0:
                break
            start += page
            if history_total and start >= history_total:
                break
            time.sleep(0.25)

        known = set(str(x) for x in (known_match_ids or []))
        raw_details: List[Dict[str, Any]] = []
        missing_puuids: List[str] = []
        skipped_cached = 0
        for mid in match_ids:
            if mid in known:
                skipped_cached += 1
                continue
            dst, detail = self._pd_get(shard, "/match-details/v1/matches/" + mid, session, version)
            if dst == 429:
                time.sleep(1.5)
                dst, detail = self._pd_get(shard, "/match-details/v1/matches/" + mid, session, version)
            time.sleep(0.15)
            if dst != 200 or not isinstance(detail, dict):
                continue
            raw_details.append(detail)
            for p in detail.get("players") or []:
                if isinstance(p, dict) and p.get("subject") and not str(p.get("gameName") or "").strip():
                    missing_puuids.append(str(p["subject"]))

        names_map = self._resolve_names(shard, missing_puuids, session, version) if missing_puuids else {}
        if session.get("game_name"):
            names_map.setdefault(puuid.lower(), (session["game_name"], session.get("tag_line") or ""))

        matches: List[Dict[str, Any]] = []
        for detail in raw_details:
            parsed = parse_pd_match(detail, puuid, names_map=names_map)
            if parsed:
                matches.append(parsed)

        result = {
            "puuid": puuid,
            "riot_name": session.get("game_name") or "",
            "riot_tag": session.get("tag_line") or "",
            "region": shard,
            "mmr": mmr,
            "mmr_history": history_mmr,
            "matches": matches,
            "history_total": history_total or len(match_ids),
            "history_ids": len(match_ids),
            "cached_matches": skipped_cached,
            "account_level": account_level,
        }
        session["access_token"] = ""
        session["entitlements"] = ""
        return result


def parse_pd_mmr(payload: Dict[str, Any]) -> Dict[str, Any]:
    latest = payload.get("LatestCompetitiveUpdate") if isinstance(payload.get("LatestCompetitiveUpdate"), dict) else {}
    tier = int(latest.get("TierAfterUpdate") or 0)
    rr = int(latest.get("RankedRatingAfterUpdate") or 0)
    delta = int(latest.get("RankedRatingEarned") or 0)

    peak_tier = tier
    queues = payload.get("QueueSkills") if isinstance(payload.get("QueueSkills"), dict) else {}
    comp = queues.get("competitive") if isinstance(queues.get("competitive"), dict) else {}
    seasons = comp.get("SeasonalInfoBySeasonID") if isinstance(comp.get("SeasonalInfoBySeasonID"), dict) else {}
    peak_season = ""
    current_season = str(latest.get("SeasonID") or "")
    if current_season and isinstance(seasons.get(current_season), dict):
        info = seasons[current_season]
        if not tier:
            tier = int(info.get("CompetitiveTier") or 0)
        if not rr:
            rr = int(info.get("RankedRating") or 0)
    for sid, info in seasons.items():
        if not isinstance(info, dict):
            continue
        stier = int(info.get("CompetitiveTier") or 0)
        wins = int(info.get("NumberOfWins") or 0)
        games = int(info.get("NumberOfGames") or 0)
        if stier > peak_tier and (wins > 0 or games > 0 or stier > 0):
            peak_tier = stier
            peak_season = str(sid)
    if not peak_season:
        peak_season = current_season

    return {
        "current_tier": tier,
        "current_tier_patched": rank_name(tier),
        "ranking_in_tier": rr,
        "mmr_change_to_last_game": delta,
        "elo": tier * 100 + rr,
        "peak_tier": peak_tier,
        "peak_tier_patched": rank_name(peak_tier) if peak_tier else "—",
        "peak_season": peak_season,
    }


def parse_pd_competitive_updates(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    matches = payload.get("Matches") if isinstance(payload, dict) else []
    if not isinstance(matches, list):
        return out
    for item in matches:
        if not isinstance(item, dict):
            continue
        mid = str(item.get("MatchID") or "")
        if not mid:
            continue
        started_ms = int(item.get("MatchStartTime") or 0)
        started = started_ms // 1000 if started_ms > 10_000_000_000 else started_ms
        tier = int(item.get("TierAfterUpdate") or 0)
        rr = int(item.get("RankedRatingAfterUpdate") or 0)
        out.append(
            {
                "match_id": mid,
                "date_raw": started,
                "date_iso": datetime.fromtimestamp(started, tz=timezone.utc).isoformat() if started else "",
                "current_tier": tier,
                "current_tier_patched": rank_name(tier),
                "ranking_in_tier": rr,
                "mmr_change_to_last_game": int(item.get("RankedRatingEarned") or 0),
                "elo": tier * 100 + rr,
                "map_name": map_name(item.get("MapID")),
            }
        )
    out.sort(key=lambda x: x["date_raw"])
    return out


def _side_is_attack(team: str, round_idx: int) -> bool:
    if round_idx < 12:
        red_attacks = True
    elif round_idx < 24:
        red_attacks = False
    else:
        red_attacks = round_idx % 2 == 0
    if team.lower() == "red":
        return red_attacks
    return not red_attacks


def parse_pd_match(
    detail: Dict[str, Any],
    puuid: str,
    names_map: Optional[Dict[str, Tuple[str, str]]] = None,
) -> Optional[Dict[str, Any]]:
    if not isinstance(detail, dict):
        return None
    info = detail.get("matchInfo") if isinstance(detail.get("matchInfo"), dict) else {}
    match_id = str(info.get("matchId") or detail.get("matchId") or "")
    if not match_id:
        return None
    players = detail.get("players") if isinstance(detail.get("players"), list) else []
    if not players:
        return None

    target = None
    puuid_l = (puuid or "").lower()
    for p in players:
        if isinstance(p, dict) and str(p.get("subject") or "").lower() == puuid_l:
            target = p
            break
    if target is None:
        return None

    my_team = str(target.get("teamId") or "Blue")
    teams = detail.get("teams") if isinstance(detail.get("teams"), list) else []
    score_ally = 0
    score_enemy = 0
    won = False
    enemy_won = False
    for t in teams:
        if not isinstance(t, dict):
            continue
        tid = str(t.get("teamId") or "")
        rounds_won = int(t.get("roundsWon") or 0)
        if tid.lower() == my_team.lower():
            score_ally = rounds_won
            won = bool(t.get("won"))
        elif tid.lower() in ("blue", "red"):
            score_enemy = rounds_won
            enemy_won = bool(t.get("won"))
    draw = (not won) and (not enemy_won) and score_ally == score_enemy

    rounds = detail.get("roundResults") if isinstance(detail.get("roundResults"), list) else []
    rounds_played = len(rounds) or int((target.get("stats") or {}).get("roundsPlayed") or 0) or max(1, score_ally + score_enemy)

    fb_by: Dict[str, int] = {}
    attack_won = attack_played = defense_won = defense_played = 0
    dmg_by: Dict[str, int] = {}
    hs_by: Dict[str, int] = {}
    bs_by: Dict[str, int] = {}
    ls_by: Dict[str, int] = {}
    weapons_map: Dict[str, Dict[str, int]] = {}

    # Pre-group top-level kills by round as fallback for First Blood
    top_fb_by_round: Dict[int, str] = {}
    top_fb_time_by_round: Dict[int, int] = {}
    for tk in detail.get("kills") or []:
        if not isinstance(tk, dict):
            continue
        rnum = tk.get("round")
        rt = tk.get("roundTime")
        if rt is None:
            rt = tk.get("timeSinceRoundStartMillis")
        killer = str(tk.get("killer") or "").lower()
        if rnum is not None and rt is not None and killer:
            r_int = int(rnum)
            rt_int = int(rt)
            if r_int not in top_fb_time_by_round or rt_int < top_fb_time_by_round[r_int]:
                top_fb_time_by_round[r_int] = rt_int
                top_fb_by_round[r_int] = killer

    for idx, rnd in enumerate(rounds):
        if not isinstance(rnd, dict):
            continue
        winning = str(rnd.get("winningTeam") or "")
        win_role = str(rnd.get("winningTeamRole") or "").lower()
        if winning:
            if win_role in ("attacker", "defender"):
                my_won_round = winning.lower() == my_team.lower()
                my_is_attack = (win_role == "attacker") if my_won_round else (win_role == "defender")
            else:
                my_is_attack = _side_is_attack(my_team, idx)
            if my_is_attack:
                attack_played += 1
                if winning.lower() == my_team.lower():
                    attack_won += 1
            else:
                defense_played += 1
                if winning.lower() == my_team.lower():
                    defense_won += 1

        fb_direct = str(rnd.get("firstBloodPlayer") or "").strip().lower()
        earliest_t = None
        earliest_killer = fb_direct if fb_direct else None
        for ps in rnd.get("playerStats") or []:
            if not isinstance(ps, dict):
                continue
            subject = str(ps.get("subject") or "").lower()
            econ = ps.get("economy") if isinstance(ps.get("economy"), dict) else {}
            round_weapon = weapon_name(econ.get("weapon"))
            for kill in ps.get("kills") or []:
                if not isinstance(kill, dict):
                    continue
                kt = kill.get("roundTime")
                if kt is None:
                    kt = kill.get("timeSinceRoundStartMillis")
                killer = str(kill.get("killer") or subject).lower()
                if not fb_direct and kt is not None and killer:
                    if earliest_t is None or int(kt) < earliest_t:
                        earliest_t = int(kt)
                        earliest_killer = killer
                if killer == puuid_l:
                    fin = kill.get("finishingDamage") if isinstance(kill.get("finishingDamage"), dict) else {}
                    wname = weapon_name(fin.get("damageItem")) or round_weapon
                    if wname:
                        entry = weapons_map.setdefault(
                            wname,
                            {"name": wname, "kills": 0, "headshots": 0, "bodyshots": 0, "legshots": 0, "damage": 0},
                        )
                        entry["kills"] += 1
            for dmg in ps.get("damage") or []:
                if not isinstance(dmg, dict):
                    continue
                dmg_by[subject] = dmg_by.get(subject, 0) + int(dmg.get("damage") or 0)
                hs_by[subject] = hs_by.get(subject, 0) + int(dmg.get("headshots") or 0)
                bs_by[subject] = bs_by.get(subject, 0) + int(dmg.get("bodyshots") or 0)
                ls_by[subject] = ls_by.get(subject, 0) + int(dmg.get("legshots") or 0)
                if subject == puuid_l and round_weapon:
                    entry = weapons_map.setdefault(
                        round_weapon,
                        {"name": round_weapon, "kills": 0, "headshots": 0, "bodyshots": 0, "legshots": 0, "damage": 0},
                    )
                    entry["headshots"] += int(dmg.get("headshots") or 0)
                    entry["bodyshots"] += int(dmg.get("bodyshots") or 0)
                    entry["legshots"] += int(dmg.get("legshots") or 0)
                    entry["damage"] += int(dmg.get("damage") or 0)
        if not earliest_killer:
            rnum = rnd.get("roundNum")
            earliest_killer = top_fb_by_round.get(int(rnum) if rnum is not None else idx)
        if earliest_killer:
            fb_by[earliest_killer] = fb_by.get(earliest_killer, 0) + 1

    scoreboard: List[Dict[str, Any]] = []
    for p in players:
        if not isinstance(p, dict):
            continue
        if str(p.get("teamId") or "").lower() not in ("blue", "red"):
            continue
        st = p.get("stats") if isinstance(p.get("stats"), dict) else {}
        sid = str(p.get("subject") or "").lower()
        pscore = int(st.get("score") or 0)
        pdmg = dmg_by.get(sid, 0)
        hs = hs_by.get(sid, 0)
        bs = bs_by.get(sid, 0)
        ls = ls_by.get(sid, 0)
        shots = hs + bs + ls
        raw_name = str(p.get("gameName") or "").strip()
        raw_tag = str(p.get("tagLine") or "").strip()
        if not raw_name and names_map and sid in names_map:
            raw_name, raw_tag = names_map[sid]
        scoreboard.append(
            {
                "puuid": sid,
                "tier": int(p.get("competitiveTier") or 0),
                "name": raw_name or "Player",
                "tag": raw_tag,
                "team": str(p.get("teamId") or "Blue"),
                "agent": agent_name(p.get("characterId")),
                "kills": int(st.get("kills") or 0),
                "deaths": int(st.get("deaths") or 0),
                "assists": int(st.get("assists") or 0),
                "acs": round(pscore / rounds_played) if rounds_played else 0,
                "adr": round(pdmg / rounds_played) if rounds_played else 0,
                "hs_pct": round(hs * 100.0 / shots, 1) if shots else 0.0,
                "damage_made": pdmg,
                "first_bloods": fb_by.get(sid, 0),
                "is_me": sid == puuid_l,
                "mvp_badge": "",
            }
        )

    if scoreboard:
        top = max(scoreboard, key=lambda x: (x["acs"], x["kills"]))
        top["mvp_badge"] = "Match MVP"
        for team_label in ("Blue", "Red"):
            team_players = [x for x in scoreboard if x["team"].lower() == team_label.lower()]
            if team_players:
                top_team = max(team_players, key=lambda x: (x["acs"], x["kills"]))
                if not top_team["mvp_badge"]:
                    top_team["mvp_badge"] = "Team MVP"

    me = next((x for x in scoreboard if x["is_me"]), None)
    tstats = target.get("stats") if isinstance(target.get("stats"), dict) else {}
    started_ms = int(info.get("gameStartMillis") or 0)
    started = started_ms // 1000 if started_ms > 10_000_000_000 else started_ms
    length_ms = int(info.get("gameLengthMillis") or 0)
    duration = length_ms // 1000 if length_ms > 10000 else length_ms

    # Build compact per-round telemetry for Match Review
    p_label_by_id = {
        str(p.get("subject") or "").lower(): (
            (str(p.get("gameName") or "").strip() or (names_map.get(str(p.get("subject") or "").lower(), ("Player", ""))[0] if names_map else "Player")),
            agent_name(p.get("characterId")),
        )
        for p in players if isinstance(p, dict)
    }
    rounds_summary: List[Dict[str, Any]] = []
    for idx, rnd in enumerate(rounds):
        if not isinstance(rnd, dict):
            continue
        rnum = int(rnd.get("roundNum") if rnd.get("roundNum") is not None else idx) + 1
        win_team = str(rnd.get("winningTeam") or "").lower()
        won_r = bool(win_team and win_team == my_team.lower())
        side = "attack" if _side_is_attack(my_team, idx) else "defense"
        raw_rc = str(rnd.get("roundResultCode") or rnd.get("roundResult") or "").lower()
        if "defus" in raw_rc:
            res_code = "defuse"
        elif "detonat" in raw_rc or "bomb" in raw_rc:
            res_code = "bomb"
        elif "time" in raw_rc:
            res_code = "time"
        else:
            res_code = "kills"
        rk = 0
        rd = 0
        ra = 0
        rdmg = 0
        rweapon = ""
        reconomy = 0
        revents: List[Dict[str, Any]] = []
        earliest_t = None
        earliest_k = ""
        earliest_v = ""
        for ps in rnd.get("playerStats") or []:
            if not isinstance(ps, dict):
                continue
            ps_id = str(ps.get("subject") or "").lower()
            if ps_id == puuid_l:
                econ = ps.get("economy") if isinstance(ps.get("economy"), dict) else {}
                reconomy = int(econ.get("loadoutValue") or 0)
                if econ.get("weapon"):
                    rweapon = weapon_name(econ.get("weapon"))
                for d_item in ps.get("damage") or []:
                    if isinstance(d_item, dict):
                        rdmg += int(d_item.get("damage") or 0)
            for k_item in ps.get("kills") or []:
                if not isinstance(k_item, dict):
                    continue
                killer = str(k_item.get("killer") or ps_id).lower()
                victim = str(k_item.get("victim") or "").lower()
                t_ms = int(k_item.get("timeSinceRoundStartMillis") or k_item.get("roundTime") or 0)
                if earliest_t is None or t_ms < earliest_t:
                    earliest_t = t_ms
                    earliest_k = killer
                    earliest_v = victim
                fin = k_item.get("finishingDamage") if isinstance(k_item.get("finishingDamage"), dict) else {}
                w_nm = weapon_name(fin.get("damageItem")) if fin.get("damageItem") else rweapon
                if killer == puuid_l:
                    rk += 1
                    if w_nm:
                        rweapon = w_nm
                    vn, va = p_label_by_id.get(victim, ("Соперник", ""))
                    revents.append({"type": "kill", "time_sec": round(t_ms / 1000.0, 1), "target": vn, "agent": va, "weapon": w_nm})
                if victim == puuid_l:
                    rd += 1
                    kn, ka = p_label_by_id.get(killer, ("Соперник", ""))
                    revents.append({"type": "death", "time_sec": round(t_ms / 1000.0, 1), "target": kn, "agent": ka, "weapon": w_nm})
                if puuid_l in [str(x).lower() for x in (k_item.get("assistants") or [])]:
                    ra += 1
        revents.sort(key=lambda x: x["time_sec"])
        multi = {2: "2K", 3: "3K", 4: "4K"}.get(rk, "ACE" if rk >= 5 else "")
        rounds_summary.append({
            "round_num": rnum,
            "won": won_r,
            "side": side,
            "result_code": res_code,
            "kills": rk,
            "deaths": rd,
            "assists": ra,
            "damage": rdmg,
            "weapon": rweapon or "—",
            "fb": bool(earliest_k and earliest_k == puuid_l),
            "fd": bool(earliest_v and earliest_v == puuid_l),
            "multi": multi,
            "economy": reconomy,
            "events": revents[:8],
        })

    return {
        "match_id": match_id,
        "started_at": started,
        "started_iso": datetime.fromtimestamp(started, tz=timezone.utc).isoformat() if started else "",
        "mode": queue_name(info.get("queueID") or info.get("queueId")),
        "map_name": map_name(info.get("mapId")),
        "agent": agent_name(target.get("characterId")),
        "team": my_team,
        "won": won,
        "draw": draw,
        "score_ally": score_ally,
        "score_enemy": score_enemy,
        "rounds_played": rounds_played,
        "kills": int(tstats.get("kills") or 0),
        "deaths": int(tstats.get("deaths") or 0),
        "assists": int(tstats.get("assists") or 0),
        "score": int(tstats.get("score") or 0),
        "damage_made": dmg_by.get(puuid_l, 0),
        "damage_received": 0,
        "headshots": hs_by.get(puuid_l, 0),
        "bodyshots": bs_by.get(puuid_l, 0),
        "legshots": ls_by.get(puuid_l, 0),
        "first_bloods": fb_by.get(puuid_l, 0),
        "mvp_badge": me["mvp_badge"] if me else "",
        "rr_change": 0,
        "duration_sec": duration,
        "attack_rounds_won": attack_won,
        "attack_rounds_played": attack_played,
        "defense_rounds_won": defense_won,
        "defense_rounds_played": defense_played,
        "scoreboard": scoreboard,
        "weapons": sorted(weapons_map.values(), key=lambda x: x["kills"], reverse=True),
    }
