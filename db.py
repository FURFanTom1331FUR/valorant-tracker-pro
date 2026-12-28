"""SQLite storage layer for Valorant Tracker Pro."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


DEFAULT_SETTINGS = {
    "riot_name": "",
    "riot_tag": "",
    "region": "eu",
    "api_key": "",
    "demo_mode": "1",
    "last_sync": "",
    "account_level": "0",
    "account_card": "",
    "puuid": "",
    "auth_method": "",
    "overlay_enabled": "1",
    "overlay_hotkey": "Shift+Tab",
    "overlay_mode": "loading",
    "overlay_opacity": "92",
    "overlay_auto_show": "1",
    "overlay_click_through": "0",
}


class TrackerDB:
    def __init__(self, db_path: str):
        self.db_path = db_path
        parent = os.path.dirname(os.path.abspath(db_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        self.init_db()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS mmr_current (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    is_demo INTEGER NOT NULL DEFAULT 0,
                    current_tier INTEGER NOT NULL DEFAULT 0,
                    current_tier_patched TEXT NOT NULL DEFAULT 'Без ранга',
                    ranking_in_tier INTEGER NOT NULL DEFAULT 0,
                    mmr_change_to_last_game INTEGER NOT NULL DEFAULT 0,
                    elo INTEGER NOT NULL DEFAULT 0,
                    peak_tier INTEGER NOT NULL DEFAULT 0,
                    peak_tier_patched TEXT NOT NULL DEFAULT '—',
                    peak_season TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS mmr_history (
                    match_id TEXT PRIMARY KEY,
                    is_demo INTEGER NOT NULL DEFAULT 0,
                    date_raw INTEGER NOT NULL DEFAULT 0,
                    date_iso TEXT NOT NULL DEFAULT '',
                    current_tier INTEGER NOT NULL DEFAULT 0,
                    current_tier_patched TEXT NOT NULL DEFAULT '',
                    ranking_in_tier INTEGER NOT NULL DEFAULT 0,
                    mmr_change_to_last_game INTEGER NOT NULL DEFAULT 0,
                    elo INTEGER NOT NULL DEFAULT 0,
                    map_name TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS matches (
                    match_id TEXT PRIMARY KEY,
                    is_demo INTEGER NOT NULL DEFAULT 0,
                    started_at INTEGER NOT NULL DEFAULT 0,
                    started_iso TEXT NOT NULL DEFAULT '',
                    mode TEXT NOT NULL DEFAULT 'Competitive',
                    map_name TEXT NOT NULL DEFAULT 'Unknown',
                    agent TEXT NOT NULL DEFAULT 'Unknown',
                    team TEXT NOT NULL DEFAULT 'Blue',
                    won INTEGER NOT NULL DEFAULT 0,
                    draw INTEGER NOT NULL DEFAULT 0,
                    score_ally INTEGER NOT NULL DEFAULT 0,
                    score_enemy INTEGER NOT NULL DEFAULT 0,
                    rounds_played INTEGER NOT NULL DEFAULT 0,
                    kills INTEGER NOT NULL DEFAULT 0,
                    deaths INTEGER NOT NULL DEFAULT 0,
                    assists INTEGER NOT NULL DEFAULT 0,
                    score INTEGER NOT NULL DEFAULT 0,
                    damage_made INTEGER NOT NULL DEFAULT 0,
                    damage_received INTEGER NOT NULL DEFAULT 0,
                    headshots INTEGER NOT NULL DEFAULT 0,
                    bodyshots INTEGER NOT NULL DEFAULT 0,
                    legshots INTEGER NOT NULL DEFAULT 0,
                    first_bloods INTEGER NOT NULL DEFAULT 0,
                    mvp_badge TEXT NOT NULL DEFAULT '',
                    rr_change INTEGER NOT NULL DEFAULT 0,
                    duration_sec INTEGER NOT NULL DEFAULT 0,
                    attack_rounds_won INTEGER NOT NULL DEFAULT 0,
                    attack_rounds_played INTEGER NOT NULL DEFAULT 0,
                    defense_rounds_won INTEGER NOT NULL DEFAULT 0,
                    defense_rounds_played INTEGER NOT NULL DEFAULT 0,
                    scoreboard_json TEXT NOT NULL DEFAULT '[]',
                    weapons_json TEXT NOT NULL DEFAULT '[]'
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at INTEGER NOT NULL,
                    ended_at INTEGER NOT NULL,
                    duration_sec INTEGER NOT NULL DEFAULT 0,
                    is_active INTEGER NOT NULL DEFAULT 0,
                    is_demo INTEGER NOT NULL DEFAULT 0
                );

                CREATE INDEX IF NOT EXISTS idx_matches_demo_time
                    ON matches (is_demo, started_at DESC);
                CREATE INDEX IF NOT EXISTS idx_mmr_history_demo_time
                    ON mmr_history (is_demo, date_raw ASC);
                CREATE INDEX IF NOT EXISTS idx_sessions_time
                    ON sessions (is_demo, started_at DESC);
                """
            )
            for k, v in DEFAULT_SETTINGS.items():
                conn.execute(
                    "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                    (k, v),
                )
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(matches)").fetchall()}
            if "rounds_json" not in cols:
                conn.execute("ALTER TABLE matches ADD COLUMN rounds_json TEXT NOT NULL DEFAULT '[]'")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS demo_notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_id TEXT NOT NULL,
                    timestamp_sec REAL NOT NULL DEFAULT 0,
                    tag TEXT NOT NULL DEFAULT 'moment',
                    text TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_demo_notes_match ON demo_notes(match_id, timestamp_sec)")

    # ---- Settings ----
    def get_settings(self) -> Dict[str, str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
        data = dict(DEFAULT_SETTINGS)
        for r in rows:
            data[r["key"]] = r["value"]
        return data

    def save_settings(self, updates: Dict[str, Any]) -> Dict[str, str]:
        allowed = set(DEFAULT_SETTINGS.keys())
        with self._connect() as conn:
            for k, v in updates.items():
                if k in allowed and v is not None:
                    conn.execute(
                        "INSERT INTO settings (key, value) VALUES (?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                        (k, str(v)),
                    )
        return self.get_settings()

    # ---- MMR ----
    def save_mmr(self, mmr: Dict[str, Any], is_demo: bool = False) -> None:
        demo_int = 1 if is_demo else 0
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            # Store real MMR at id=1; demo MMR is generated dynamically or stored if needed.
            # Actually, keep separate storage: id=1 for real, or store in settings/separate table?
            # Simplest: use key-value in settings for demo_mmr or allow id=1 (real) and id=2 (demo).
            pass

        # Use a clean dedicated table or row per mode:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS mmr_state (
                    is_demo INTEGER PRIMARY KEY,
                    current_tier INTEGER NOT NULL DEFAULT 0,
                    current_tier_patched TEXT NOT NULL DEFAULT 'Без ранга',
                    ranking_in_tier INTEGER NOT NULL DEFAULT 0,
                    mmr_change_to_last_game INTEGER NOT NULL DEFAULT 0,
                    elo INTEGER NOT NULL DEFAULT 0,
                    peak_tier INTEGER NOT NULL DEFAULT 0,
                    peak_tier_patched TEXT NOT NULL DEFAULT '—',
                    peak_season TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.execute(
                """
                INSERT INTO mmr_state (
                    is_demo, current_tier, current_tier_patched, ranking_in_tier,
                    mmr_change_to_last_game, elo, peak_tier, peak_tier_patched,
                    peak_season, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(is_demo) DO UPDATE SET
                    current_tier = excluded.current_tier,
                    current_tier_patched = excluded.current_tier_patched,
                    ranking_in_tier = excluded.ranking_in_tier,
                    mmr_change_to_last_game = excluded.mmr_change_to_last_game,
                    elo = excluded.elo,
                    peak_tier = excluded.peak_tier,
                    peak_tier_patched = excluded.peak_tier_patched,
                    peak_season = excluded.peak_season,
                    updated_at = excluded.updated_at
                """,
                (
                    demo_int,
                    int(mmr.get("current_tier", 0) or 0),
                    str(mmr.get("current_tier_patched", "Без ранга") or "Без ранга"),
                    int(mmr.get("ranking_in_tier", 0) or 0),
                    int(mmr.get("mmr_change_to_last_game", 0) or 0),
                    int(mmr.get("elo", 0) or 0),
                    int(mmr.get("peak_tier", 0) or 0),
                    str(mmr.get("peak_tier_patched", "—") or "—"),
                    str(mmr.get("peak_season", "") or ""),
                    str(mmr.get("updated_at") or now_iso),
                ),
            )

    def get_mmr(self, is_demo: bool = False) -> Dict[str, Any]:
        demo_int = 1 if is_demo else 0
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS mmr_state (
                    is_demo INTEGER PRIMARY KEY,
                    current_tier INTEGER NOT NULL DEFAULT 0,
                    current_tier_patched TEXT NOT NULL DEFAULT 'Без ранга',
                    ranking_in_tier INTEGER NOT NULL DEFAULT 0,
                    mmr_change_to_last_game INTEGER NOT NULL DEFAULT 0,
                    elo INTEGER NOT NULL DEFAULT 0,
                    peak_tier INTEGER NOT NULL DEFAULT 0,
                    peak_tier_patched TEXT NOT NULL DEFAULT '—',
                    peak_season TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT ''
                )
                """
            )
            row = conn.execute(
                "SELECT * FROM mmr_state WHERE is_demo = ?", (demo_int,)
            ).fetchone()
        if not row:
            return {
                "current_tier": 0,
                "current_tier_patched": "Без ранга",
                "ranking_in_tier": 0,
                "mmr_change_to_last_game": 0,
                "elo": 0,
                "peak_tier": 0,
                "peak_tier_patched": "—",
                "peak_season": "",
                "updated_at": "",
            }
        return dict(row)

    def upsert_mmr_history(self, items: List[Dict[str, Any]], is_demo: bool = False) -> int:
        demo_int = 1 if is_demo else 0
        count = 0
        with self._connect() as conn:
            for item in items:
                mid = str(item.get("match_id") or "")
                if not mid:
                    continue
                conn.execute(
                    """
                    INSERT INTO mmr_history (
                        match_id, is_demo, date_raw, date_iso, current_tier,
                        current_tier_patched, ranking_in_tier,
                        mmr_change_to_last_game, elo, map_name
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(match_id) DO UPDATE SET
                        date_raw = excluded.date_raw,
                        date_iso = excluded.date_iso,
                        current_tier = excluded.current_tier,
                        current_tier_patched = excluded.current_tier_patched,
                        ranking_in_tier = excluded.ranking_in_tier,
                        mmr_change_to_last_game = excluded.mmr_change_to_last_game,
                        elo = excluded.elo,
                        map_name = excluded.map_name
                    """,
                    (
                        mid,
                        demo_int,
                        int(item.get("date_raw", 0) or 0),
                        str(item.get("date_iso", "") or ""),
                        int(item.get("current_tier", 0) or 0),
                        str(item.get("current_tier_patched", "") or ""),
                        int(item.get("ranking_in_tier", 0) or 0),
                        int(item.get("mmr_change_to_last_game", 0) or 0),
                        int(item.get("elo", 0) or 0),
                        str(item.get("map_name", "") or ""),
                    ),
                )
                count += 1
        return count

    def get_mmr_history(self, is_demo: bool = False) -> List[Dict[str, Any]]:
        demo_int = 1 if is_demo else 0
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM mmr_history WHERE is_demo = ? ORDER BY date_raw ASC",
                (demo_int,),
            ).fetchall()
        return [dict(r) for r in rows]

    # ---- Matches ----
    def upsert_match(self, match: Dict[str, Any], is_demo: bool = False) -> bool:
        demo_int = 1 if is_demo else 0
        mid = str(match.get("match_id") or "")
        if not mid:
            return False
        scoreboard_json = (
            match["scoreboard_json"]
            if isinstance(match.get("scoreboard_json"), str)
            else json.dumps(match.get("scoreboard", []), ensure_ascii=False)
        )
        weapons_json = (
            match["weapons_json"]
            if isinstance(match.get("weapons_json"), str)
            else json.dumps(match.get("weapons", []), ensure_ascii=False)
        )
        rounds_json = (
            match["rounds_json"]
            if isinstance(match.get("rounds_json"), str)
            else json.dumps(match.get("rounds", []), ensure_ascii=False)
        )
        with self._connect() as conn:
            cur = conn.execute(
                "SELECT 1 FROM matches WHERE match_id = ?", (mid,)
            ).fetchone()
            existed = cur is not None
            conn.execute(
                """
                INSERT INTO matches (
                    match_id, is_demo, started_at, started_iso, mode, map_name,
                    agent, team, won, draw, score_ally, score_enemy, rounds_played,
                    kills, deaths, assists, score, damage_made, damage_received,
                    headshots, bodyshots, legshots, first_bloods, mvp_badge,
                    rr_change, duration_sec, attack_rounds_won, attack_rounds_played,
                    defense_rounds_won, defense_rounds_played,
                    scoreboard_json, weapons_json, rounds_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(match_id) DO UPDATE SET
                    started_at = excluded.started_at,
                    started_iso = excluded.started_iso,
                    mode = excluded.mode,
                    map_name = excluded.map_name,
                    agent = excluded.agent,
                    team = excluded.team,
                    won = excluded.won,
                    draw = excluded.draw,
                    score_ally = excluded.score_ally,
                    score_enemy = excluded.score_enemy,
                    rounds_played = excluded.rounds_played,
                    kills = excluded.kills,
                    deaths = excluded.deaths,
                    assists = excluded.assists,
                    score = excluded.score,
                    damage_made = excluded.damage_made,
                    damage_received = excluded.damage_received,
                    headshots = excluded.headshots,
                    bodyshots = excluded.bodyshots,
                    legshots = excluded.legshots,
                    first_bloods = excluded.first_bloods,
                    mvp_badge = excluded.mvp_badge,
                    rr_change = CASE WHEN excluded.rr_change != 0 THEN excluded.rr_change ELSE matches.rr_change END,
                    duration_sec = excluded.duration_sec,
                    attack_rounds_won = excluded.attack_rounds_won,
                    attack_rounds_played = excluded.attack_rounds_played,
                    defense_rounds_won = excluded.defense_rounds_won,
                    defense_rounds_played = excluded.defense_rounds_played,
                    scoreboard_json = excluded.scoreboard_json,
                    weapons_json = excluded.weapons_json,
                    rounds_json = CASE WHEN excluded.rounds_json != '[]' THEN excluded.rounds_json ELSE matches.rounds_json END
                """,
                (
                    mid,
                    demo_int,
                    int(match.get("started_at", 0) or 0),
                    str(match.get("started_iso", "") or ""),
                    str(match.get("mode", "Competitive") or "Competitive"),
                    str(match.get("map_name", "Unknown") or "Unknown"),
                    str(match.get("agent", "Unknown") or "Unknown"),
                    str(match.get("team", "Blue") or "Blue"),
                    1 if match.get("won") else 0,
                    1 if match.get("draw") else 0,
                    int(match.get("score_ally", 0) or 0),
                    int(match.get("score_enemy", 0) or 0),
                    int(match.get("rounds_played", 0) or 0),
                    int(match.get("kills", 0) or 0),
                    int(match.get("deaths", 0) or 0),
                    int(match.get("assists", 0) or 0),
                    int(match.get("score", 0) or 0),
                    int(match.get("damage_made", 0) or 0),
                    int(match.get("damage_received", 0) or 0),
                    int(match.get("headshots", 0) or 0),
                    int(match.get("bodyshots", 0) or 0),
                    int(match.get("legshots", 0) or 0),
                    int(match.get("first_bloods", 0) or 0),
                    str(match.get("mvp_badge", "") or ""),
                    int(match.get("rr_change", 0) or 0),
                    int(match.get("duration_sec", 0) or 0),
                    int(match.get("attack_rounds_won", 0) or 0),
                    int(match.get("attack_rounds_played", 0) or 0),
                    int(match.get("defense_rounds_won", 0) or 0),
                    int(match.get("defense_rounds_played", 0) or 0),
                    scoreboard_json,
                    weapons_json,
                    rounds_json,
                ),
            )
        return not existed

    def _hydrate_match(self, row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        d["won"] = bool(d["won"])
        d["draw"] = bool(d["draw"])
        try:
            d["scoreboard"] = json.loads(d.get("scoreboard_json") or "[]")
        except Exception:
            d["scoreboard"] = []
        try:
            d["weapons"] = json.loads(d.get("weapons_json") or "[]")
        except Exception:
            d["weapons"] = []
        try:
            d["rounds"] = json.loads(d.get("rounds_json") or "[]")
        except Exception:
            d["rounds"] = []
        return d

    def get_matches(
        self,
        is_demo: bool = False,
        mode: str = "",
        agent: str = "",
        map_name: str = "",
        query: str = "",
    ) -> List[Dict[str, Any]]:
        demo_int = 1 if is_demo else 0
        sql = "SELECT * FROM matches WHERE is_demo = ?"
        params: List[Any] = [demo_int]
        if mode and mode.lower() != "all" and mode != "Все":
            sql += " AND LOWER(mode) = LOWER(?)"
            params.append(mode)
        if agent and agent.lower() != "all" and agent != "Все":
            sql += " AND LOWER(agent) = LOWER(?)"
            params.append(agent)
        if map_name and map_name.lower() != "all" and map_name != "Все":
            sql += " AND LOWER(map_name) = LOWER(?)"
            params.append(map_name)
        sql += " ORDER BY started_at DESC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        items = [self._hydrate_match(r) for r in rows]
        if query:
            q = query.strip().lower()
            items = [
                m
                for m in items
                if q in m["map_name"].lower()
                or q in m["agent"].lower()
                or q in m["mode"].lower()
                or q in m["mvp_badge"].lower()
            ]
        return items

    def get_match_by_id(self, match_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM matches WHERE match_id = ?", (match_id,)
            ).fetchone()
        return self._hydrate_match(row) if row else None

    def apply_mmr_changes_to_matches(self, is_demo: bool = False) -> None:
        demo_int = 1 if is_demo else 0
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE matches
                SET rr_change = (
                    SELECT h.mmr_change_to_last_game
                    FROM mmr_history h
                    WHERE h.match_id = matches.match_id AND h.is_demo = matches.is_demo
                )
                WHERE is_demo = ?
                  AND EXISTS (
                    SELECT 1 FROM mmr_history h
                    WHERE h.match_id = matches.match_id AND h.is_demo = matches.is_demo
                  )
                """,
                (demo_int,),
            )

    def list_match_ids(self, is_demo: bool = False) -> List[str]:
        demo_int = 1 if is_demo else 0
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT match_id FROM matches WHERE is_demo = ?", (demo_int,)
            ).fetchall()
        return [str(r["match_id"]) for r in rows if r["match_id"]]

    # ---- Sessions ----
    def start_session(self, now_ts: Optional[int] = None) -> int:
        ts = int(now_ts if now_ts is not None else time.time())
        with self._connect() as conn:
            conn.execute(
                "UPDATE sessions SET is_active = 0 WHERE is_active = 1 AND is_demo = 0"
            )
            cur = conn.execute(
                "INSERT INTO sessions (started_at, ended_at, duration_sec, is_active, is_demo) "
                "VALUES (?, ?, 0, 1, 0)",
                (ts, ts),
            )
            return int(cur.lastrowid)

    def heartbeat_session(self, session_id: int, now_ts: Optional[int] = None) -> None:
        ts = int(now_ts if now_ts is not None else time.time())
        with self._connect() as conn:
            row = conn.execute(
                "SELECT started_at FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            if not row:
                return
            dur = max(0, ts - int(row["started_at"]))
            conn.execute(
                "UPDATE sessions SET ended_at = ?, duration_sec = ? WHERE id = ?",
                (ts, dur, session_id),
            )

    def end_active_sessions(self, now_ts: Optional[int] = None) -> None:
        ts = int(now_ts if now_ts is not None else time.time())
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, started_at FROM sessions WHERE is_active = 1 AND is_demo = 0"
            ).fetchall()
            for r in rows:
                dur = max(0, ts - int(r["started_at"]))
                conn.execute(
                    "UPDATE sessions SET ended_at = ?, duration_sec = ?, is_active = 0 WHERE id = ?",
                    (ts, dur, r["id"]),
                )

    def get_sessions(self, include_demo: bool = False) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if include_demo:
                rows = conn.execute(
                    "SELECT * FROM sessions WHERE is_demo = 1 ORDER BY started_at DESC LIMIT 100"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM sessions WHERE is_demo = 0 ORDER BY started_at DESC LIMIT 100"
                ).fetchall()
        return [dict(r) for r in rows]

    # ---- Export ----
    # ---- Demo notes ----
    def get_demo_notes(self, match_id: str) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, match_id, timestamp_sec, tag, text, created_at FROM demo_notes WHERE match_id = ? ORDER BY timestamp_sec ASC, id ASC",
                (str(match_id),),
            ).fetchall()
        return [dict(r) for r in rows]

    def add_demo_note(self, match_id: str, timestamp_sec: float, tag: str, text: str) -> Dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        ts = max(0.0, float(timestamp_sec or 0.0))
        clean_tag = str(tag or "moment").strip()[:24] or "moment"
        clean_text = str(text or "").strip()[:500]
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO demo_notes (match_id, timestamp_sec, tag, text, created_at) VALUES (?, ?, ?, ?, ?)",
                (str(match_id), ts, clean_tag, clean_text, now_iso),
            )
            nid = int(cur.lastrowid)
        return {
            "id": nid,
            "match_id": str(match_id),
            "timestamp_sec": ts,
            "tag": clean_tag,
            "text": clean_text,
            "created_at": now_iso,
        }

    def delete_demo_note(self, note_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM demo_notes WHERE id = ?", (int(note_id),))
            return cur.rowcount > 0

    def export_backup_json(self) -> Dict[str, Any]:
        settings = self.get_settings()
        safe_settings = dict(settings)
        if safe_settings.get("api_key"):
            safe_settings["api_key"] = "***HIDDEN***"
        return {
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "app": "Valorant Tracker Pro",
            "version": "1.0.0",
            "settings": safe_settings,
            "mmr_real": self.get_mmr(is_demo=False),
            "mmr_history_real": self.get_mmr_history(is_demo=False),
            "matches_real": self.get_matches(is_demo=False),
            "sessions_real": self.get_sessions(include_demo=False),
        }

    # ---- Demo Data Seeding ----
    def ensure_demo_data(self) -> None:
        with self._connect() as conn:
            cnt = conn.execute(
                "SELECT COUNT(*) AS c FROM matches WHERE is_demo = 1"
            ).fetchone()["c"]
        if cnt >= 12:
            return
        self._seed_demo_data()

    def _seed_demo_data(self) -> None:
        now = int(time.time())
        demo_matches_spec = [
            # (hours_ago, mode, map, agent, won, ally, enemy, k, d, a, score, dmg, hs, bs, ls, fb, mvp, rr, dur, aw, ap, dw, dp, weapons)
            (2, "Competitive", "Ascent", "Jett", True, 13, 8, 26, 13, 5, 7140, 4120, 19, 34, 4, 5, "Match MVP", 24, 2180, 7, 9, 6, 12,
             [("Vandal", 17, 13, 21, 2, 2680), ("Operator", 6, 3, 7, 0, 990), ("Sheriff", 3, 3, 6, 2, 450)]),
            (5, "Competitive", "Haven", "Iso", True, 13, 10, 24, 15, 6, 6580, 3910, 16, 36, 5, 4, "Match MVP", 22, 2340, 6, 11, 7, 12,
             [("Vandal", 16, 11, 22, 3, 2520), ("Phantom", 5, 3, 9, 1, 860), ("Ghost", 3, 2, 5, 1, 530)]),
            (26, "Competitive", "Bind", "Jett", False, 10, 13, 21, 17, 4, 5790, 3480, 14, 35, 5, 3, "Team MVP", -14, 2290, 4, 11, 6, 12,
             [("Vandal", 14, 10, 21, 3, 2190), ("Operator", 5, 2, 7, 1, 840), ("Classic", 2, 2, 7, 1, 450)]),
            (29, "Competitive", "Split", "Reyna", True, 13, 7, 23, 11, 4, 6220, 3650, 17, 29, 3, 4, "Match MVP", 23, 1980, 6, 8, 7, 12,
             [("Vandal", 16, 12, 18, 2, 2490), ("Sheriff", 4, 3, 6, 0, 680), ("Ghost", 3, 2, 5, 1, 480)]),
            (50, "Competitive", "Lotus", "Iso", True, 13, 11, 22, 16, 7, 6120, 3740, 15, 38, 6, 3, "Team MVP", 19, 2480, 7, 12, 6, 12,
             [("Phantom", 13, 9, 24, 3, 2150), ("Vandal", 6, 4, 9, 2, 1090), ("Sheriff", 3, 2, 5, 1, 500)]),
            (53, "Competitive", "Sunset", "Raze", False, 9, 13, 17, 18, 6, 4840, 3190, 11, 34, 6, 2, "", -17, 2120, 5, 10, 4, 12,
             [("Phantom", 10, 6, 20, 3, 1840), ("Vandal", 4, 3, 8, 2, 790), ("Spectre", 3, 2, 6, 1, 560)]),
            (74, "Competitive", "Ascent", "Jett", True, 13, 9, 25, 14, 3, 6610, 3890, 18, 31, 4, 5, "Match MVP", 21, 2210, 6, 10, 7, 12,
             [("Vandal", 16, 12, 19, 2, 2460), ("Operator", 7, 4, 7, 1, 1110), ("Ghost", 2, 2, 5, 1, 320)]),
            (78, "Unrated", "Haven", "Iso", True, 13, 6, 22, 9, 5, 5910, 3440, 16, 26, 3, 4, "Match MVP", 0, 1820, 7, 7, 6, 12,
             [("Vandal", 15, 11, 16, 2, 2310), ("Sheriff", 4, 3, 5, 0, 660), ("Ghost", 3, 2, 5, 1, 470)]),
            (98, "Competitive", "Bind", "Raze", True, 13, 11, 20, 15, 8, 5760, 3620, 13, 37, 5, 3, "", 18, 2420, 6, 12, 7, 12,
             [("Phantom", 12, 8, 23, 3, 2060), ("Vandal", 5, 3, 8, 1, 980), ("Judge", 3, 2, 6, 1, 580)]),
            (102, "Competitive", "Split", "Jett", False, 11, 13, 19, 17, 5, 5380, 3360, 13, 33, 5, 3, "Team MVP", -15, 2390, 5, 12, 6, 12,
             [("Vandal", 12, 8, 20, 3, 2040), ("Operator", 5, 3, 7, 1, 890), ("Sheriff", 2, 2, 6, 1, 430)]),
            (122, "Competitive", "Ascent", "Reyna", True, 13, 9, 24, 13, 4, 6390, 3780, 17, 30, 4, 4, "Match MVP", 22, 2190, 7, 10, 6, 12,
             [("Vandal", 18, 13, 20, 2, 2790), ("Sheriff", 4, 3, 6, 1, 670), ("Ghost", 2, 1, 4, 1, 320)]),
            (126, "Swiftplay", "Lotus", "Iso", True, 5, 2, 11, 4, 3, 2860, 1690, 8, 14, 2, 2, "Match MVP", 0, 760, 2, 2, 3, 5,
             [("Vandal", 8, 6, 10, 1, 1220), ("Ghost", 3, 2, 4, 1, 470)]),
            (146, "Competitive", "Haven", "Jett", False, 8, 13, 16, 17, 3, 4490, 2940, 10, 30, 6, 2, "", -18, 2040, 3, 9, 5, 12,
             [("Vandal", 11, 7, 19, 4, 1890), ("Operator", 3, 1, 6, 1, 640), ("Classic", 2, 2, 5, 1, 410)]),
            (150, "Competitive", "Sunset", "Iso", True, 13, 8, 21, 12, 6, 5880, 3510, 15, 31, 4, 3, "Team MVP", 20, 2110, 6, 9, 7, 12,
             [("Vandal", 14, 10, 20, 2, 2260), ("Phantom", 4, 3, 7, 1, 740), ("Sheriff", 3, 2, 4, 1, 510)]),
        ]

        ally_names = [
            ("DemoPlayer", "EUW"),
            ("Kirox", "777"),
            ("Mikael", "RU1"),
            ("Vexen", "404"),
            ("Sora", "1337"),
        ]
        enemy_names = [
            ("Drako", "EU1"),
            ("Nyx", "999"),
            ("Talen", "001"),
            ("Frey", "240"),
            ("Zedka", "888"),
        ]
        ally_agents_pool = ["Omen", "Sova", "Killjoy", "Skye", "Cypher", "Clove"]
        enemy_agents_pool = ["Jett", "Reyna", "Omen", "Cypher", "Sova", "Raze", "Iso"]

        base_elo = 1280  # Gold 3 -> Platinum 1 progression
        running_elo = base_elo
        mmr_hist: List[Dict[str, Any]] = []

        # Process chronologically (oldest first) for realistic Elo curve
        for idx, spec in enumerate(reversed(demo_matches_spec)):
            (
                hours_ago, mode, map_name, agent, won, ally, enemy,
                k, d, a, score, dmg, hs, bs, ls, fb, mvp, rr, dur,
                aw, ap, dw, dp, weapons_raw
            ) = spec
            started_at = now - hours_ago * 3600
            started_iso = datetime.fromtimestamp(started_at, tz=timezone.utc).isoformat()
            rounds = max(1, ally + enemy)
            mid = f"demo-match-{idx + 1:02d}"

            # Build 10-player scoreboard
            scoreboard = []
            my_acs = round(score / rounds)
            my_adr = round(dmg / rounds)
            my_hs = round((hs / max(1, hs + bs + ls)) * 100, 1)
            scoreboard.append({
                "name": "DemoPlayer",
                "tag": "EUW",
                "team": "Blue",
                "agent": agent,
                "kills": k,
                "deaths": d,
                "assists": a,
                "acs": my_acs,
                "adr": my_adr,
                "hs_pct": my_hs,
                "damage_made": dmg,
                "first_bloods": fb,
                "is_me": True,
                "mvp_badge": mvp,
            })
            for i in range(1, 5):
                tk = max(5, k - i * 3 + (idx % 3))
                td = max(6, d + (i - 1))
                ta = max(2, a + i)
                t_acs = max(110, my_acs - i * 28 + (idx % 15))
                t_dmg = t_acs * rounds // 2 + 600
                scoreboard.append({
                    "name": ally_names[i][0],
                    "tag": ally_names[i][1],
                    "team": "Blue",
                    "agent": ally_agents_pool[(idx + i) % len(ally_agents_pool)],
                    "kills": tk,
                    "deaths": td,
                    "assists": ta,
                    "acs": t_acs,
                    "adr": round(t_dmg / rounds),
                    "hs_pct": round(18.0 + ((idx + i * 3) % 14), 1),
                    "damage_made": t_dmg,
                    "first_bloods": max(0, 3 - i),
                    "is_me": False,
                    "mvp_badge": "",
                })
            for i in range(5):
                ek = max(6, (k - 1 if won else k + 2) - i * 3 + (idx % 2))
                ed = max(7, (d + 2 if won else d - 1) + (i % 3))
                ea = max(2, 4 + i)
                e_acs = max(115, (my_acs - 18 if won else my_acs + 15) - i * 24)
                e_dmg = e_acs * rounds // 2 + 550
                scoreboard.append({
                    "name": enemy_names[i][0],
                    "tag": enemy_names[i][1],
                    "team": "Red",
                    "agent": enemy_agents_pool[(idx + i) % len(enemy_agents_pool)],
                    "kills": ek,
                    "deaths": ed,
                    "assists": ea,
                    "acs": e_acs,
                    "adr": round(e_dmg / rounds),
                    "hs_pct": round(17.5 + ((idx * 2 + i * 4) % 15), 1),
                    "damage_made": e_dmg,
                    "first_bloods": max(0, 3 - i),
                    "is_me": False,
                    "mvp_badge": "Match MVP" if (not won and i == 0 and mvp != "Match MVP") else "",
                })

            weapons = [
                {
                    "name": w[0],
                    "kills": w[1],
                    "headshots": w[2],
                    "bodyshots": w[3],
                    "legshots": w[4],
                    "damage": w[5],
                }
                for w in weapons_raw
            ]

            self.upsert_match(
                {
                    "match_id": mid,
                    "started_at": started_at,
                    "started_iso": started_iso,
                    "mode": mode,
                    "map_name": map_name,
                    "agent": agent,
                    "team": "Blue",
                    "won": won,
                    "draw": False,
                    "score_ally": ally,
                    "score_enemy": enemy,
                    "rounds_played": rounds,
                    "kills": k,
                    "deaths": d,
                    "assists": a,
                    "score": score,
                    "damage_made": dmg,
                    "damage_received": max(1500, dmg - 420),
                    "headshots": hs,
                    "bodyshots": bs,
                    "legshots": ls,
                    "first_bloods": fb,
                    "mvp_badge": mvp,
                    "rr_change": rr,
                    "duration_sec": dur,
                    "attack_rounds_won": aw,
                    "attack_rounds_played": ap,
                    "defense_rounds_won": dw,
                    "defense_rounds_played": dp,
                    "scoreboard": scoreboard,
                    "weapons": weapons,
                },
                is_demo=True,
            )

            if mode == "Competitive":
                running_elo = max(100, running_elo + rr)
                tier = 15 if running_elo >= 1400 else 14
                tier_name = "Platinum 1" if tier == 15 else "Gold 3"
                rr_in_tier = running_elo % 100
                mmr_hist.append(
                    {
                        "match_id": mid,
                        "date_raw": started_at,
                        "date_iso": started_iso,
                        "current_tier": tier,
                        "current_tier_patched": tier_name,
                        "ranking_in_tier": rr_in_tier,
                        "mmr_change_to_last_game": rr,
                        "elo": running_elo,
                        "map_name": map_name,
                    }
                )

        self.upsert_mmr_history(mmr_hist, is_demo=True)
        last_m = mmr_hist[-1] if mmr_hist else {}
        self.save_mmr(
            {
                "current_tier": last_m.get("current_tier", 15),
                "current_tier_patched": last_m.get("current_tier_patched", "Platinum 1"),
                "ranking_in_tier": last_m.get("ranking_in_tier", 42),
                "mmr_change_to_last_game": last_m.get("mmr_change_to_last_game", 24),
                "elo": last_m.get("elo", 1442),
                "peak_tier": 16,
                "peak_tier_patched": "Platinum 2",
                "peak_season": "e9a3",
            },
            is_demo=True,
        )

        # Seed demo sessions
        with self._connect() as conn:
            sc = conn.execute("SELECT COUNT(*) AS c FROM sessions WHERE is_demo = 1").fetchone()["c"]
            if sc == 0:
                demo_sessions = [
                    (now - 2 * 3600 - 4600, now - 2 * 3600, 4600),
                    (now - 28 * 3600 - 5400, now - 28 * 3600, 5400),
                    (now - 52 * 3600 - 4900, now - 52 * 3600, 4900),
                    (now - 76 * 3600 - 6100, now - 76 * 3600, 6100),
                    (now - 100 * 3600 - 5100, now - 100 * 3600, 5100),
                    (now - 124 * 3600 - 4200, now - 124 * 3600, 4200),
                ]
                for st, en, du in demo_sessions:
                    conn.execute(
                        "INSERT INTO sessions (started_at, ended_at, duration_sec, is_active, is_demo) "
                        "VALUES (?, ?, ?, 0, 1)",
                        (st, en, du),
                    )
