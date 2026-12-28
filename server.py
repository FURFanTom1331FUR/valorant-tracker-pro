"""Local HTTP server for Valorant Tracker Pro."""
from __future__ import annotations

import json
import mimetypes
import os
import threading
import urllib.parse
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional, Tuple

from api_client import HenrikAPIError, HenrikClient
from riot_local_client import RiotLocalClient, RiotLocalError
from valorant_assets import ValorantAssetManager
from match_coach import (
    analyze_match_rounds,
    build_fallback_rounds,
    compute_skill_star,
    compute_star_from_matches,
    generate_match_feedback,
)
from db import TrackerDB
from process_monitor import ProcessMonitor
from overlay import OverlayManager, SUPPORTED_HOTKEYS, SUPPORTED_MODES
from stats import (
    compute_dashboard_stats,
    parse_henrik_account,
    parse_henrik_match,
    parse_henrik_mmr,
    parse_henrik_mmr_history,
)


APP_VERSION = "1.0.0"
DEFAULT_PORT = 18421


class TrackerApp:
    def __init__(self, db_path: str, static_dir: str, api_client_factory=None, detector=None):
        self.db = TrackerDB(db_path)
        self.db.ensure_demo_data()
        self.static_dir = os.path.abspath(static_dir)
        self.monitor = ProcessMonitor(self.db, poll_interval=10.0, detector=detector)
        self.api_client_factory = api_client_factory or (lambda key: HenrikClient(key))
        self.riot_local_factory = lambda: RiotLocalClient()
        self.assets = ValorantAssetManager(self.static_dir)
        base_dir = os.path.dirname(self.static_dir)
        self.overlay = OverlayManager(base_dir=base_dir, port=DEFAULT_PORT, get_settings=self.db.get_settings)
        self._pending_open_match_id = ""

    def is_demo_active(self) -> bool:
        s = self.db.get_settings()
        return s.get("demo_mode", "1") == "1"

    def get_public_settings(self) -> Dict[str, Any]:
        s = self.db.get_settings()
        has_key = bool(s.get("api_key", "").strip())
        masked = ""
        if has_key:
            raw = s["api_key"].strip()
            masked = (raw[:4] + "..." + raw[-4:]) if len(raw) > 8 else "****"
        return {
            "riot_name": s.get("riot_name", ""),
            "riot_tag": s.get("riot_tag", ""),
            "riot_id": f"{s['riot_name']}#{s['riot_tag']}" if s.get("riot_name") and s.get("riot_tag") else "",
            "region": s.get("region", "eu") or "eu",
            "has_api_key": has_key,
            "api_key_masked": masked,
            "demo_mode": s.get("demo_mode", "1") == "1",
            "last_sync": s.get("last_sync", ""),
            "account_level": int(s.get("account_level") or 0),
            "account_card": s.get("account_card", ""),
            "auth_method": s.get("auth_method", ""),
            "overlay_enabled": s.get("overlay_enabled", "1") == "1",
            "overlay_hotkey": s.get("overlay_hotkey", "Shift+Tab") or "Shift+Tab",
            "overlay_mode": s.get("overlay_mode", "loading") or "loading",
            "overlay_opacity": int(s.get("overlay_opacity") or 92),
            "overlay_auto_show": s.get("overlay_auto_show", "1") == "1",
            "overlay_click_through": s.get("overlay_click_through", "0") == "1",
        }

    def get_dashboard(self) -> Dict[str, Any]:
        is_demo = self.is_demo_active()
        matches = self.db.get_matches(is_demo=is_demo)
        mmr = self.db.get_mmr(is_demo=is_demo)
        mmr_hist = self.db.get_mmr_history(is_demo=is_demo)
        sessions = self.db.get_sessions(include_demo=is_demo)
        stats = compute_dashboard_stats(matches, mmr, mmr_hist, sessions, is_demo=is_demo)
        stats["settings"] = self.get_public_settings()
        stats["live"] = self.monitor.get_live_status(include_demo=is_demo)
        live = stats["live"] if isinstance(stats.get("live"), dict) else {}
        ov = stats.get("overview") if isinstance(stats.get("overview"), dict) else None
        if ov is not None and not is_demo:
            live_total = int(live.get("total_sec") or 0)
            stored = int(ov.get("session_sec") or 0)
            if live_total > stored:
                ov["session_sec"] = live_total
                ov["hours_sessions"] = round(live_total / 3600.0, 1)
            match_sec = int(ov.get("match_sec") or 0)
            sess = int(ov.get("session_sec") or 0)
            ov["total_sec"] = max(match_sec, sess)
            ov["total_hours"] = round(ov["total_sec"] / 3600.0, 1)
        # Summary list of recent matches (without giant scoreboard arrays to keep payload snappy)
        if isinstance(stats.get("mmr"), dict):
            stats["mmr"]["rank_icon"] = self.assets.get_rank_icon(stats["mmr"].get("current_tier"))
        for ag in stats.get("agents") or []:
            ag.update(self.assets.get_agent_assets(ag.get("agent", "")))
        for mp in stats.get("maps") or []:
            mp.update(self.assets.get_map_assets(mp.get("map", "")))
        for wp in stats.get("weapons") or []:
            wp.update(self.assets.get_weapon_assets(wp.get("name", "")))
        total_map_matches = sum(int(mp.get("matches") or 0) for mp in (stats.get("maps") or [])) or 1
        for mp in stats.get("maps") or []:
            mp["play_rate"] = round(int(mp.get("matches") or 0) * 100.0 / total_map_matches, 1)

        recent_out = []
        for m in matches[:10]:
            summ = self._enrich_match_summary(self._strip_match_summary(m))
            pmini = []
            for p in (m.get("scoreboard") or [])[:10]:
                if not isinstance(p, dict):
                    continue
                pmini.append({
                    "name": str(p.get("name") or "Player"),
                    "agent": str(p.get("agent") or ""),
                    "agent_icon": self.assets.get_agent_assets(str(p.get("agent") or "")).get("icon", ""),
                    "team": str(p.get("team") or "Blue"),
                    "is_me": bool(p.get("is_me")),
                })
            summ["players_mini"] = pmini
            rounds = max(1, int(m.get("rounds_played") or 1))
            summ["kpr"] = round(int(m.get("kills") or 0) / rounds, 2)
            summ["dpr"] = round(int(m.get("damage_made") or 0) / rounds, 1)
            recent_out.append(summ)
        stats["recent_matches"] = recent_out

        # Act Rank pyramid & Act Stats for Overview left column
        mmr_d = stats.get("mmr") if isinstance(stats.get("mmr"), dict) else {}
        ov_d = stats.get("overview") if isinstance(stats.get("overview"), dict) else {}
        cur_tier = int(mmr_d.get("current_tier") or 0)
        wins_cnt = int(ov_d.get("wins") or 0)
        losses_cnt = int(ov_d.get("losses") or 0)
        tri_tiers = []
        for m in matches:
            if bool(m.get("won")):
                tri_tiers.append(cur_tier if cur_tier > 0 else 12)
            if len(tri_tiers) >= 9:
                break
        stats["act_rank"] = {
            "tier": cur_tier,
            "tier_name": mmr_d.get("current_tier_patched") or "Без ранга",
            "rank_icon": mmr_d.get("rank_icon") or "",
            "wins": wins_cnt,
            "losses": losses_cnt,
            "winrate": ov_d.get("winrate", 0),
            "triangles": tri_tiers,
        }
        econ_est = int(round(float(ov_d.get("adr") or 0) * 2.1 + float(ov_d.get("acs") or 0) * 0.45)) if matches else 0
        stats["act_stats"] = {
            "kd": ov_d.get("kd", 0),
            "dmg_round": ov_d.get("adr", 0),
            "hs_pct": ov_d.get("hs_pct", 0),
            "combat_score": ov_d.get("acs", 0),
            "econ_score": econ_est,
        }
        stats["skill_star"] = compute_star_from_matches(matches)
        if matches:
            latest = matches[0]
            latest_rounds = latest.get("rounds") or build_fallback_rounds(latest)
            stats["last_match_feedback"] = generate_match_feedback(latest, latest_rounds)
        else:
            stats["last_match_feedback"] = None
        return stats

    def _build_player_history_index(self, matches) -> Dict[str, Dict[str, Any]]:
        idx: Dict[str, Dict[str, Any]] = {}
        for m in matches:
            m_won = bool(m.get("won"))
            my_team = str(m.get("team") or "Blue").lower()
            rounds = max(1, int(m.get("rounds_played") or 1))
            for p in m.get("scoreboard") or []:
                if not isinstance(p, dict):
                    continue
                key = self._player_key(p)
                if not key:
                    continue
                rec = idx.setdefault(key, {
                    "matches": 0, "wins": 0, "losses": 0, "kills": 0, "deaths": 0, "assists": 0,
                    "dmg": 0, "score": 0, "rounds": 0, "hs": 0, "bs": 0, "ls": 0, "wl": [],
                })
                same_team = str(p.get("team") or "").lower() == my_team
                p_win = (m_won and same_team) or ((not m_won) and (not same_team))
                rec["matches"] += 1
                if p_win:
                    rec["wins"] += 1
                    rec["wl"].append("W")
                else:
                    rec["losses"] += 1
                    rec["wl"].append("L")
                rec["kills"] += int(p.get("kills") or 0)
                rec["deaths"] += int(p.get("deaths") or 0)
                rec["assists"] += int(p.get("assists") or 0)
                rec["dmg"] += int(p.get("damage_made") or 0)
                rec["score"] += int(p.get("score") or (int(p.get("acs") or 0) * rounds))
                rec["rounds"] += rounds
                rec["hs"] += int(p.get("headshots") or 0)
                rec["bs"] += int(p.get("bodyshots") or 0)
                rec["ls"] += int(p.get("legshots") or 0)
        return idx

    def get_overlay_data(self, check_live: bool = True) -> Dict[str, Any]:
        is_demo = self.is_demo_active()
        dash = self.get_dashboard()
        matches = self.db.get_matches(is_demo=is_demo)
        mmr = dash.get("mmr") or {}
        settings = dash.get("settings") or {}
        ov = dash.get("overview") or {}
        agents = dash.get("agents") or []
        hist_idx = self._build_player_history_index(matches)

        live_info: Dict[str, Any] = {"in_match": False, "phase": "IDLE", "riot_running": False}
        if check_live and not is_demo:
            try:
                live_info = self.riot_local_factory().get_live_match()
            except Exception:
                live_info = {"in_match": False, "phase": "IDLE", "riot_running": False}

        def fmt_player_card(p: Dict[str, Any], my_team_l: str, fallback_rounds: int = 20) -> Dict[str, Any]:
            key = self._player_key(p)
            h = hist_idx.get(key)
            is_me = bool(p.get("is_me"))
            agent = str(p.get("agent") or "Jett")
            ag_assets = self.assets.get_agent_assets(agent)
            if h and h["matches"] > 0:
                wr = round(h["wins"] * 100.0 / h["matches"], 1)
                kda = round((h["kills"] + h["assists"] * 0.5) / max(1, h["deaths"]), 2)
                adr = round(h["dmg"] / max(1, h["rounds"]), 0)
                acs = round(h["score"] / max(1, h["rounds"]), 0)
                shots = h["hs"] + h["bs"] + h["ls"]
                hs_pct = round(h["hs"] * 100.0 / shots, 1) if shots > 0 else float(p.get("hs_pct") or 0)
                wl = h["wl"][:5]
            else:
                k = int(p.get("kills") or 0)
                d = int(p.get("deaths") or 0)
                a = int(p.get("assists") or 0)
                wr = float(ov.get("winrate") or 50.0) if is_me else 50.0
                kda = round((k + a * 0.5) / max(1, d), 2) if (k or d or a) else 1.0
                adr = round(int(p.get("damage_made") or 0) / max(1, fallback_rounds), 0) if p.get("damage_made") else 135
                acs = int(p.get("acs") or 0) or (round(int(p.get("score") or 0) / max(1, fallback_rounds), 0) if p.get("score") else 190)
                hs_pct = float(p.get("hs_pct") or 0)
                wl = []
            if is_me and matches:
                wl = [("W" if m.get("won") else "L") for m in matches[:5]]
            tier = int(p.get("rank_tier") or (mmr.get("current_tier") if is_me else 0) or 0)
            rname = str(p.get("rank_name") or (mmr.get("current_tier_patched") if is_me else "") or "Без ранга")
            lvl = int(p.get("account_level") or (settings.get("account_level") if is_me else 0) or 0)
            return {
                "puuid": str(p.get("puuid") or ""),
                "name": str(p.get("name") or "Player"),
                "tag": str(p.get("tag") or ""),
                "is_me": is_me,
                "team": str(p.get("team") or "Blue"),
                "is_ally": str(p.get("team") or "Blue").lower() == my_team_l,
                "agent": agent,
                "agent_icon": ag_assets.get("icon", ""),
                "role": ag_assets.get("role", ""),
                "rank_tier": tier,
                "rank_name": rname,
                "rank_icon": self.assets.get_rank_icon(tier),
                "winrate": round(wr, 1),
                "hs_pct": round(hs_pct, 1),
                "kda": round(kda, 2),
                "adr": int(round(adr)),
                "acs": int(round(acs)),
                "recent_wl": wl,
                "account_level": lvl,
            }

        is_live = bool(live_info.get("in_match"))
        phase = str(live_info.get("phase") or "PREVIEW")
        if is_live:
            my_team_l = str(live_info.get("my_team") or "Blue").lower()
            cards = [fmt_player_card(p, my_team_l) for p in (live_info.get("players") or [])]
            allies = [c for c in cards if c["is_ally"]]
            enemies = [c for c in cards if not c["is_ally"]]
            loading_data = {
                "is_live": True,
                "source_label": "LIVE • Загрузка карты" if phase == "PREGAME" else "LIVE • В матче",
                "map_name": live_info.get("map_name") or "Матч",
                "map_splash": self.assets.get_map_assets(live_info.get("map_name") or "").get("splash", ""),
                "mode": live_info.get("mode") or "Unrated",
                "side_label": "DEFENDING" if my_team_l == "blue" else "ATTACKING",
                "allies": allies,
                "enemies": enemies,
            }
        elif matches:
            latest = matches[0]
            my_team_l = str(latest.get("team") or "Blue").lower()
            rds = max(1, int(latest.get("rounds_played") or 20))
            cards = [fmt_player_card(p, my_team_l, rds) for p in (latest.get("scoreboard") or [])]
            allies = [c for c in cards if c["is_ally"]]
            enemies = [c for c in cards if not c["is_ally"]]
            loading_data = {
                "is_live": False,
                "source_label": "Последний матч (вне катки)",
                "map_name": latest.get("map_name") or "—",
                "map_splash": self.assets.get_map_assets(latest.get("map_name") or "").get("splash", ""),
                "mode": latest.get("mode") or "Unrated",
                "side_label": "DEFENDING" if my_team_l == "blue" else "ATTACKING",
                "allies": allies,
                "enemies": enemies,
            }
        else:
            loading_data = {
                "is_live": False,
                "source_label": "Нет матчей",
                "map_name": "—",
                "map_splash": "",
                "mode": "—",
                "side_label": "DEFENDING",
                "allies": [],
                "enemies": [],
            }

        top_ag = agents[0] if agents else {"agent": "Jett", "icon": "", "role": "Дуэлянт", "winrate": 0, "kd": 0, "acs": 0}
        my_wl = [("W" if m.get("won") else "L") for m in matches[:5]]
        agents_data = {
            "top_agent": top_ag,
            "recent_wl": my_wl,
            "winrate": ov.get("winrate", 0),
            "kda": ov.get("kda", 0),
            "avg_score": int(round(float(ov.get("acs") or 0))),
            "agents": [
                {
                    "agent": a.get("agent", ""),
                    "icon": a.get("icon", ""),
                    "role": a.get("role", ""),
                    "matches": int(a.get("matches") or 0),
                    "wins": int(a.get("wins") or 0),
                    "losses": int(a.get("losses") or 0),
                    "winrate": float(a.get("winrate") or 0),
                    "kd": float(a.get("kd") or 0),
                    "acs": int(round(float(a.get("acs") or 0))),
                }
                for a in agents[:8]
            ],
        }

        if matches:
            latest = matches[0]
            rds = max(1, int(latest.get("rounds_played") or 1))
            this_dmg = int(round(int(latest.get("damage_made") or 0) / rds))
            this_cs = int(round(int(latest.get("score") or 0) / rds))
            this_hs = round(float(latest.get("hs_pct") or 0), 1)
            recent_avg_dmg = round(float(ov.get("adr") or 0), 1)
            recent_avg_cs = round(float(ov.get("acs") or 0), 1)
            recent_avg_hs = round(float(ov.get("hs_pct") or 0), 1)

            def build_bars(metric: str, bench: list) -> list:
                rows = []
                for label, tier_id, val in bench:
                    rows.append({
                        "label": label,
                        "is_benchmark": True,
                        "is_me": False,
                        "icon": self.assets.get_rank_icon(tier_id),
                        "value": val,
                    })
                for p in (latest.get("scoreboard") or [])[:8]:
                    if not isinstance(p, dict):
                        continue
                    if metric == "damage":
                        v = int(round(int(p.get("damage_made") or 0) / rds))
                    elif metric == "cs":
                        v = int(p.get("acs") or 0) or int(round(int(p.get("score") or 0) / rds))
                    else:
                        v = round(float(p.get("hs_pct") or 0), 1)
                    rows.append({
                        "label": str(p.get("name") or "Player"),
                        "is_benchmark": False,
                        "is_me": bool(p.get("is_me")),
                        "icon": self.assets.get_agent_assets(str(p.get("agent") or "")).get("icon", ""),
                        "value": v,
                    })
                rows.sort(key=lambda x: x["value"], reverse=True)
                return rows[:7]

            postmatch_data = {
                "match_id": latest.get("match_id", ""),
                "agent": latest.get("agent", ""),
                "agent_icon": self.assets.get_agent_assets(latest.get("agent", "")).get("icon", ""),
                "result": "WIN" if latest.get("won") else "LOSS",
                "mode": latest.get("mode", "Unrated"),
                "map_name": latest.get("map_name", ""),
                "score_text": f"{latest.get('score_ally', 0)} - {latest.get('score_enemy', 0)}",
                "this_match": {"damage": this_dmg, "cs": this_cs, "hs": this_hs},
                "recent_avg": {"damage": recent_avg_dmg, "cs": recent_avg_cs, "hs": recent_avg_hs},
                "comparisons": {
                    "damage": build_bars("damage", [("Immortal", 24, 178), ("Diamond", 18, 152)]),
                    "cs": build_bars("cs", [("Immortal", 24, 245), ("Diamond", 18, 215)]),
                    "hs": build_bars("hs", [("Immortal", 24, 27.0), ("Diamond", 18, 21.5)]),
                },
            }
        else:
            postmatch_data = None

        latest_m = matches[0] if matches else None
        hud_sb = []
        if latest_m:
            rds = max(1, int(latest_m.get("rounds_played") or 1))
            for p in (latest_m.get("scoreboard") or [])[:10]:
                if not isinstance(p, dict):
                    continue
                hud_sb.append({
                    "agent": str(p.get("agent") or ""),
                    "agent_icon": self.assets.get_agent_assets(str(p.get("agent") or "")).get("icon", ""),
                    "name": str(p.get("name") or ""),
                    "is_me": bool(p.get("is_me")),
                    "cs": int(p.get("acs") or 0) or int(round(int(p.get("score") or 0) / rds)),
                })
            hud_sb.sort(key=lambda x: x["cs"], reverse=True)
        hud_data = {
            "cs": int(round(float(ov.get("acs") or 0))),
            "kill": round(float(ov.get("kd") or 0), 2),
            "hs": int(round(float(ov.get("hs_pct") or 0))),
            "dmg": int(round(float(ov.get("adr") or 0))),
            "benchmarks": {"cs": 230, "kill": 1.2, "hs": 22, "dmg": 150},
            "scoreboard": hud_sb,
        }

        return {
            "ok": True,
            "is_demo": is_demo,
            "is_live": is_live,
            "phase": phase,
            "riot_running": bool(live_info.get("riot_running")),
            "valorant_running": bool((dash.get("live") or {}).get("running")),
            "loading": loading_data,
            "agents": agents_data,
            "postmatch": postmatch_data,
            "hud": hud_data,
            "overlay_status": self.overlay.status(),
            "settings": {
                "hotkey": settings.get("overlay_hotkey", "Shift+Tab"),
                "mode": settings.get("overlay_mode", "loading"),
                "opacity": settings.get("overlay_opacity", 92),
                "auto_show": settings.get("overlay_auto_show", True),
            },
        }

    def save_overlay_settings(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        updates: Dict[str, str] = {}
        mode = str(payload.get("overlay_mode") or "").strip()
        if mode in SUPPORTED_MODES:
            updates["overlay_mode"] = mode
        hk = str(payload.get("overlay_hotkey") or "").strip()
        if hk in SUPPORTED_HOTKEYS:
            updates["overlay_hotkey"] = hk
        if "overlay_opacity" in payload:
            try:
                op = max(55, min(100, int(payload["overlay_opacity"])))
                updates["overlay_opacity"] = str(op)
            except (TypeError, ValueError):
                pass
        if "overlay_auto_show" in payload:
            updates["overlay_auto_show"] = "1" if payload["overlay_auto_show"] else "0"
        if "overlay_enabled" in payload:
            updates["overlay_enabled"] = "1" if payload["overlay_enabled"] else "0"
        if updates:
            self.db.save_settings(updates)
        st = self.overlay.apply_style(
            mode=updates.get("overlay_mode"),
            opacity=int(updates["overlay_opacity"]) if "overlay_opacity" in updates else None,
            hotkey=updates.get("overlay_hotkey"),
        )
        return {"ok": True, "status": st, "settings": self.get_public_settings()}

    def control_overlay(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        action = str(payload.get("action") or "").strip().lower()
        if action == "start":
            st = self.overlay.start(show=True)
        elif action == "stop":
            st = self.overlay.stop()
        elif action == "show":
            st = self.overlay.show()
        elif action == "hide":
            st = self.overlay.hide()
        elif action == "toggle":
            st = self.overlay.toggle()
        elif action == "mode":
            mode = str(payload.get("mode") or "loading")
            if mode in SUPPORTED_MODES:
                self.db.save_settings({"overlay_mode": mode})
            st = self.overlay.apply_style(mode=mode)
        elif action == "open_match":
            mid = str(payload.get("match_id") or "").strip()
            self._pending_open_match_id = mid
            self.overlay.hide()
            self.overlay.focus_main_window()
            st = self.overlay.status()
        else:
            st = self.overlay.status()
        return {"ok": True, "status": st}

    def pop_pending_match(self) -> str:
        mid = self._pending_open_match_id
        self._pending_open_match_id = ""
        return mid

    def _enrich_match_summary(self, summary: Dict[str, Any]) -> Dict[str, Any]:
        summary["agent_icon"] = self.assets.get_agent_assets(summary.get("agent", "")).get("icon", "")
        summary["map_splash"] = self.assets.get_map_assets(summary.get("map_name", "")).get("splash", "")
        return summary

    def enrich_match_detail(self, m: Dict[str, Any]) -> Dict[str, Any]:
        m["agent_icon"] = self.assets.get_agent_assets(m.get("agent", "")).get("icon", "")
        m["map_splash"] = self.assets.get_map_assets(m.get("map_name", "")).get("splash", "")
        for p in m.get("scoreboard") or []:
            if isinstance(p, dict):
                p["agent_icon"] = self.assets.get_agent_assets(p.get("agent", "")).get("icon", "")
                if p.get("tier"):
                    p["rank_icon"] = self.assets.get_rank_icon(p.get("tier"))
        rounds = m.get("rounds") or build_fallback_rounds(m)
        m["feedback"] = generate_match_feedback(m, rounds)
        m["rounds_count"] = len(rounds)
        return m

    @staticmethod
    def _strip_match_summary(m: Dict[str, Any]) -> Dict[str, Any]:
        out = {k: v for k, v in m.items() if k not in ("scoreboard_json", "weapons_json", "rounds_json", "scoreboard", "rounds")}
        rounds = max(1, int(m.get("rounds_played") or 1))
        out["acs"] = round(int(m.get("score") or 0) / rounds)
        out["adr"] = round(int(m.get("damage_made") or 0) / rounds)
        hs = int(m.get("headshots") or 0)
        bs = int(m.get("bodyshots") or 0)
        ls = int(m.get("legshots") or 0)
        tot = hs + bs + ls
        out["hs_pct"] = round((hs / tot) * 100.0, 1) if tot > 0 else 0.0
        return out

    def get_matches_list(self, mode: str = "", agent: str = "", map_name: str = "", q: str = "") -> Dict[str, Any]:
        is_demo = self.is_demo_active()
        all_m = self.db.get_matches(is_demo=is_demo)
        filtered = self.db.get_matches(is_demo=is_demo, mode=mode, agent=agent, map_name=map_name, query=q)
        return {
            "is_demo": is_demo,
            "matches": [self._enrich_match_summary(self._strip_match_summary(m)) for m in filtered],
            "filters": {
                "modes": sorted({m["mode"] for m in all_m if m.get("mode")}),
                "agents": sorted({m["agent"] for m in all_m if m.get("agent")}),
                "maps": sorted({m["map_name"] for m in all_m if m.get("map_name")}),
            },
        }

    def get_profile(self) -> Dict[str, Any]:
        dash = self.get_dashboard()
        return {
            "ok": True,
            "is_demo": dash.get("is_demo", False),
            "settings": dash.get("settings") or {},
            "mmr": dash.get("mmr") or {},
            "overview": dash.get("overview") or {},
            "tracker_score": dash.get("tracker_score") or {},
            "skill_star": dash.get("skill_star") or compute_star_from_matches([]),
            "top_agents": (dash.get("agents") or [])[:4],
            "top_weapons": (dash.get("weapons") or [])[:4],
            "top_maps": (dash.get("maps") or [])[:4],
            "last_match_feedback": dash.get("last_match_feedback"),
        }

    @staticmethod
    def _player_key(p: Dict[str, Any]) -> str:
        puuid = str(p.get("puuid") or "").strip().lower()
        if puuid:
            return puuid
        name = str(p.get("name") or "").strip()
        tag = str(p.get("tag") or "").strip()
        return f"{name}#{tag}".lower() if tag else name.lower()

    def list_players(self, query: str = "") -> Dict[str, Any]:
        is_demo = self.is_demo_active()
        matches = self.db.get_matches(is_demo=is_demo)
        q = (query or "").strip().lower()
        acc: Dict[str, Dict[str, Any]] = {}
        for m in matches:
            my_team = str(m.get("team") or "Blue").lower()
            for p in m.get("scoreboard") or []:
                if not isinstance(p, dict):
                    continue
                key = self._player_key(p)
                if not key:
                    continue
                name = str(p.get("name") or "Player")
                tag = str(p.get("tag") or "")
                full = f"{name}#{tag}" if tag else name
                if q and q not in full.lower() and q not in str(p.get("agent") or "").lower():
                    continue
                rec = acc.setdefault(key, {
                    "key": key,
                    "puuid": str(p.get("puuid") or ""),
                    "name": name,
                    "tag": tag,
                    "is_me": bool(p.get("is_me")),
                    "matches": 0,
                    "ally_matches": 0,
                    "enemy_matches": 0,
                    "kills": 0,
                    "deaths": 0,
                    "acs_sum": 0,
                    "agents": {},
                    "tier": int(p.get("tier") or 0),
                })
                rec["matches"] += 1
                if str(p.get("team") or "").lower() == my_team:
                    rec["ally_matches"] += 1
                else:
                    rec["enemy_matches"] += 1
                rec["kills"] += int(p.get("kills") or 0)
                rec["deaths"] += int(p.get("deaths") or 0)
                rec["acs_sum"] += int(p.get("acs") or 0)
                ag = str(p.get("agent") or "")
                if ag:
                    rec["agents"][ag] = rec["agents"].get(ag, 0) + 1
                if int(p.get("tier") or 0) > rec["tier"]:
                    rec["tier"] = int(p.get("tier") or 0)
        items = []
        for rec in acc.values():
            top_ag = max(rec["agents"].items(), key=lambda x: x[1])[0] if rec["agents"] else ""
            items.append({
                "key": rec["key"],
                "puuid": rec["puuid"],
                "name": rec["name"],
                "tag": rec["tag"],
                "is_me": rec["is_me"],
                "relation": "Вы" if rec["is_me"] else ("Тиммейт" if rec["ally_matches"] >= rec["enemy_matches"] else "Враг"),
                "matches": rec["matches"],
                "kd": round(rec["kills"] / max(1, rec["deaths"]), 2),
                "acs": round(rec["acs_sum"] / max(1, rec["matches"])),
                "top_agent": top_ag,
                "agent_icon": self.assets.get_agent_assets(top_ag).get("icon", "") if top_ag else "",
            })
        items.sort(key=lambda x: (not x["is_me"], -x["matches"], -x["acs"]))
        return {"ok": True, "players": items[:40]}

    def scout_player(self, key: str) -> Optional[Dict[str, Any]]:
        is_demo = self.is_demo_active()
        matches = self.db.get_matches(is_demo=is_demo)
        norm = urllib.parse.unquote(str(key or "")).strip().lower()
        if not norm:
            return None

        appearances: List[Dict[str, Any]] = []
        for m in matches:
            my_team = str(m.get("team") or "Blue").lower()
            rounds = max(1, int(m.get("rounds_played") or 1))
            for p in m.get("scoreboard") or []:
                if not isinstance(p, dict):
                    continue
                pk = self._player_key(p)
                pname = str(p.get("name") or "").strip().lower()
                ptag = str(p.get("tag") or "").strip().lower()
                full = f"{pname}#{ptag}" if ptag else pname
                ppuuid = str(p.get("puuid") or "").strip().lower()
                if norm in (pk, full, ppuuid) or (norm == pname and pname):
                    p_team = str(p.get("team") or "").lower()
                    same_team = p_team == my_team
                    p_won = bool(m.get("won")) if same_team else (not bool(m.get("won")) and not bool(m.get("draw")))
                    appearances.append({
                        "player": p,
                        "match_id": m.get("match_id", ""),
                        "map_name": m.get("map_name", ""),
                        "mode": m.get("mode", ""),
                        "rounds": rounds,
                        "same_team": same_team,
                        "won": p_won,
                        "started_iso": m.get("started_iso", ""),
                    })
                    break

        if not appearances:
            return None

        first_p = appearances[0]["player"]
        name = str(first_p.get("name") or "Player")
        tag = str(first_p.get("tag") or "")
        puuid = next((str(a["player"].get("puuid") or "") for a in appearances if a["player"].get("puuid")), "")
        is_me = any(bool(a["player"].get("is_me")) for a in appearances)
        ally_cnt = sum(1 for a in appearances if a["same_team"])
        enemy_cnt = len(appearances) - ally_cnt
        relation = "Вы" if is_me else ("Тиммейт" if ally_cnt >= enemy_cnt else "Враг")

        n = len(appearances)
        kills = sum(int(a["player"].get("kills") or 0) for a in appearances)
        deaths = sum(int(a["player"].get("deaths") or 0) for a in appearances)
        assists = sum(int(a["player"].get("assists") or 0) for a in appearances)
        rounds_tot = max(1, sum(int(a["rounds"] or 1) for a in appearances))
        acs = round(sum(int(a["player"].get("acs") or 0) for a in appearances) / n)
        adr = round(sum(int(a["player"].get("adr") or 0) for a in appearances) / n)
        hs_pct = round(sum(float(a["player"].get("hs_pct") or 0.0) for a in appearances) / n, 1)
        fb = sum(int(a["player"].get("first_bloods") or 0) for a in appearances)
        wins = sum(1 for a in appearances if a["won"])
        kd = round(kills / max(1, deaths), 2)
        winrate = round((wins * 100.0) / n, 1)

        # Tier from match data or optional fast local Riot Client scout
        tier = max((int(a["player"].get("tier") or 0) for a in appearances), default=0)
        tier_name = "Без ранга"
        if is_me:
            mmr = self.db.get_mmr(is_demo=is_demo)
            tier = int(mmr.get("current_tier") or tier)
            tier_name = str(mmr.get("current_tier_patched") or tier_name)
        elif puuid:
            live_mmr = self.riot_local_factory().scout_player(puuid)
            if live_mmr and int(live_mmr.get("current_tier") or 0) > 0:
                tier = int(live_mmr.get("current_tier") or 0)
                tier_name = str(live_mmr.get("current_tier_patched") or tier_name)
        if tier > 2 and tier_name == "Без ранга":
            from riot_local_client import tier_name as _tier_name
            tier_name = _tier_name(tier)

        # Favorite agents
        ag_acc: Dict[str, Dict[str, Any]] = {}
        for a in appearances:
            p = a["player"]
            ag = str(p.get("agent") or "Unknown")
            rec = ag_acc.setdefault(ag, {"agent": ag, "matches": 0, "wins": 0, "kills": 0, "deaths": 0, "acs_sum": 0})
            rec["matches"] += 1
            if a["won"]:
                rec["wins"] += 1
            rec["kills"] += int(p.get("kills") or 0)
            rec["deaths"] += int(p.get("deaths") or 0)
            rec["acs_sum"] += int(p.get("acs") or 0)

        top_agents = []
        for rec in sorted(ag_acc.values(), key=lambda x: (-x["matches"], -x["acs_sum"]))[:4]:
            assets = self.assets.get_agent_assets(rec["agent"])
            top_agents.append({
                "agent": rec["agent"],
                "matches": rec["matches"],
                "winrate": round((rec["wins"] * 100.0) / max(1, rec["matches"]), 1),
                "kd": round(rec["kills"] / max(1, rec["deaths"]), 2),
                "acs": round(rec["acs_sum"] / max(1, rec["matches"])),
                "icon": assets.get("icon", ""),
            })

        star = compute_skill_star(
            hs_pct=hs_pct,
            adr=adr,
            kd=kd,
            acs=acs,
            winrate=winrate,
            fb_per_match=round(fb / n, 2),
            assists_per_match=round(assists / n, 2),
            deaths_per_round=round(deaths / rounds_tot, 2),
        )

        return {
            "ok": True,
            "key": norm,
            "puuid": puuid,
            "name": name,
            "tag": tag,
            "is_me": is_me,
            "relation": relation,
            "ally_matches": ally_cnt,
            "enemy_matches": enemy_cnt,
            "tier": tier,
            "tier_patched": tier_name,
            "rank_icon": self.assets.get_rank_icon(tier) if tier > 2 else "/assets/ranks/unranked.svg",
            "summary": {
                "matches": n,
                "kd": kd,
                "acs": acs,
                "adr": adr,
                "hs_pct": hs_pct,
                "winrate": winrate,
                "fb_per_match": round(fb / n, 1),
            },
            "top_agents": top_agents,
            "skill_star": star,
            "tactical_tip": star["synergy_tip"] if relation != "Враг" else star["counter_tip"],
            "recent_maps": [
                {"match_id": a["match_id"], "map": a["map_name"], "agent": a["player"].get("agent", ""), "won": a["won"], "acs": int(a["player"].get("acs") or 0)}
                for a in appearances[:5]
            ],
        }

    def get_match_review(self, match_id: str) -> Optional[Dict[str, Any]]:
        m = self.db.get_match_by_id(match_id)
        if not m:
            return None
        is_demo = bool(m.get("is_demo"))
        all_m = self.db.get_matches(is_demo=is_demo)
        used_intros = set()
        # Generate deterministic non-repeating feedback across matches in order
        feedback = None
        for item in all_m:
            r_list = item.get("rounds") or build_fallback_rounds(item)
            fb = generate_match_feedback(item, r_list, used_intros=used_intros)
            if item.get("match_id") == match_id:
                feedback = fb
                break
        rounds = m.get("rounds") or build_fallback_rounds(m)
        if feedback is None:
            feedback = generate_match_feedback(m, rounds)
        analysis = analyze_match_rounds(m, rounds)
        detail = self.enrich_match_detail(dict(m))
        detail["feedback"] = feedback
        notes = self.db.get_demo_notes(match_id)
        return {
            "ok": True,
            "match": detail,
            "rounds": rounds,
            "analysis": analysis,
            "feedback": feedback,
            "demo_notes": notes,
        }

    def update_settings(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        updates: Dict[str, Any] = {}
        if "riot_id" in payload and isinstance(payload["riot_id"], str):
            rid = payload["riot_id"].strip()
            if "#" in rid:
                name_part, tag_part = rid.split("#", 1)
                updates["riot_name"] = name_part.strip()
                updates["riot_tag"] = tag_part.strip()
            elif rid == "":
                updates["riot_name"] = ""
                updates["riot_tag"] = ""
        if "riot_name" in payload and payload["riot_name"] is not None:
            updates["riot_name"] = str(payload["riot_name"]).strip()
        if "riot_tag" in payload and payload["riot_tag"] is not None:
            updates["riot_tag"] = str(payload["riot_tag"]).strip()
        if "region" in payload and payload["region"]:
            reg = str(payload["region"]).strip().lower()
            if reg in ("eu", "na", "ap", "kr", "latam", "br"):
                updates["region"] = reg
        if "api_key" in payload and payload["api_key"] is not None:
            key_val = str(payload["api_key"]).strip()
            if key_val != "":
                updates["api_key"] = key_val
            elif payload.get("clear_api_key"):
                updates["api_key"] = ""
        if "auth_method" in payload and str(payload.get("auth_method") or "") in ("riot_local", "henrik", ""):
            updates["auth_method"] = str(payload.get("auth_method") or "")
        if "demo_mode" in payload:
            updates["demo_mode"] = "1" if bool(payload["demo_mode"]) else "0"

        self.db.save_settings(updates)
        return self.get_public_settings()


    def sync_from_riot_local(self) -> Dict[str, Any]:
        client = self.riot_local_factory()
        known = []
        try:
            known = self.db.list_match_ids(is_demo=False)
        except Exception:
            known = []
        try:
            result = client.sync(known_match_ids=known)
        except TypeError:
            result = client.sync()
        updates = {
            "puuid": result.get("puuid", ""),
            "region": result.get("region") or "eu",
            "auth_method": "riot_local",
            "demo_mode": "0",
        }
        if result.get("riot_name"):
            updates["riot_name"] = result["riot_name"]
        if result.get("riot_tag"):
            updates["riot_tag"] = result["riot_tag"]
        if result.get("account_level"):
            updates["account_level"] = str(int(result.get("account_level") or 0))
        self.db.save_settings(updates)
        if result.get("mmr"):
            self.db.save_mmr(result["mmr"], is_demo=False)
        if result.get("mmr_history"):
            self.db.upsert_mmr_history(result["mmr_history"], is_demo=False)
        synced = 0
        added = 0
        for parsed in result.get("matches") or []:
            is_new = self.db.upsert_match(parsed, is_demo=False)
            synced += 1
            if is_new:
                added += 1
        self.db.apply_mmr_changes_to_matches(is_demo=False)
        now_iso = datetime.now(timezone.utc).isoformat()
        self.db.save_settings({"last_sync": now_iso, "demo_mode": "0", "auth_method": "riot_local"})
        riot_id = ""
        if result.get("riot_name") and result.get("riot_tag"):
            riot_id = str(result.get("riot_name")) + "#" + str(result.get("riot_tag"))
        return {
            "ok": True,
            "source": "riot_local",
            "riot_id": riot_id,
            "synced_matches": synced,
            "new_matches": added,
            "history_total": result.get("history_total"),
            "cached_matches": result.get("cached_matches"),
            "account_level": result.get("account_level"),
            "last_sync": now_iso,
            "dashboard": self.get_dashboard(),
        }

    def sync_active(self) -> Dict[str, Any]:
        s = self.db.get_settings()
        method = (s.get("auth_method") or "").strip()
        if method == "riot_local":
            return self.sync_from_riot_local()
        if (s.get("api_key") or "").strip() and (s.get("riot_name") or "").strip() and method != "riot_local":
            res = self.sync_from_api()
            res["source"] = "henrik"
            return res
        status = self.riot_local_factory().status()
        if status.get("running") and status.get("logged_in"):
            return self.sync_from_riot_local()
        if (s.get("api_key") or "").strip() and (s.get("riot_name") or "").strip():
            res = self.sync_from_api()
            res["source"] = "henrik"
            return res
        raise RiotLocalError(
            "Запусти Riot Client или Valorant, затем нажми «Подключить из Riot Client» — "
            "аккаунт подтянется автоматически без паролей и ключей.",
            409,
        )

    def sync_from_api(self) -> Dict[str, Any]:
        s = self.db.get_settings()
        name = (s.get("riot_name") or "").strip()
        tag = (s.get("riot_tag") or "").strip()
        region = (s.get("region") or "eu").strip().lower()
        api_key = (s.get("api_key") or "").strip()

        if not name or not tag:
            raise HenrikAPIError("Укажите свой RiotID#TAG (например, DemoPlayer#EUW) на вкладке «Настройки».", 400)
        if not api_key:
            raise HenrikAPIError("Укажите бесплатный API-ключ HenrikDev на вкладке «Настройки».", 400)

        client = self.api_client_factory(api_key)
        acc_raw = client.get_account(name, tag)
        acc = parse_henrik_account(acc_raw)
        if acc.get("region"):
            region = acc["region"]
        self.db.save_settings({
            "puuid": acc.get("puuid", ""),
            "region": region,
            "account_level": str(acc.get("account_level", 0)),
            "account_card": acc.get("account_card", ""),
            "riot_name": acc.get("riot_name") or name,
            "riot_tag": acc.get("riot_tag") or tag,
        })

        # MMR (may return 404 if player has no ranked games yet — handle gracefully!)
        try:
            mmr_raw = client.get_mmr(region, name, tag)
            mmr = parse_henrik_mmr(mmr_raw)
            self.db.save_mmr(mmr, is_demo=False)
        except HenrikAPIError as e:
            if e.status_code != 404:
                raise

        try:
            hist_raw = client.get_mmr_history(region, name, tag)
            hist = parse_henrik_mmr_history(hist_raw)
            self.db.upsert_mmr_history(hist, is_demo=False)
        except HenrikAPIError as e:
            if e.status_code != 404:
                raise

        matches_raw = client.get_matches(region, name, tag, size=10)
        raw_list = matches_raw.get("data") if isinstance(matches_raw, dict) else []
        synced = 0
        added = 0
        if isinstance(raw_list, list):
            for item in raw_list:
                parsed = parse_henrik_match(
                    item,
                    player_puuid=acc.get("puuid", ""),
                    player_name=acc.get("riot_name") or name,
                    player_tag=acc.get("riot_tag") or tag,
                )
                if parsed:
                    is_new = self.db.upsert_match(parsed, is_demo=False)
                    synced += 1
                    if is_new:
                        added += 1

        self.db.apply_mmr_changes_to_matches(is_demo=False)
        now_iso = datetime.now(timezone.utc).isoformat()
        self.db.save_settings({"last_sync": now_iso, "demo_mode": "0", "auth_method": "henrik"})
        return {
            "ok": True,
            "source": "henrik",
            "synced_matches": synced,
            "new_matches": added,
            "last_sync": now_iso,
            "dashboard": self.get_dashboard(),
        }


def make_handler(app: TrackerApp):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            # Silence noisy stdout logging in pythonw
            pass

        def _send_json(self, data: Any, status: int = 200) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_bytes(self, data: bytes, content_type: str, status: int = 200, filename: Optional[str] = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(data)

        def _read_json_body(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(min(length, 2 * 1024 * 1024))
            try:
                parsed = json.loads(raw.decode("utf-8"))
                return parsed if isinstance(parsed, dict) else {}
            except Exception:
                return {}

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            try:
                if path == "/api/health":
                    self._send_json({"ok": True, "app": "Valorant Tracker Pro", "version": APP_VERSION})
                    return
                if path == "/api/dashboard":
                    self._send_json(app.get_dashboard())
                    return
                if path == "/api/profile":
                    self._send_json(app.get_profile())
                    return
                if path == "/api/players":
                    self._send_json(app.list_players(query=(qs.get("q") or [""])[0]))
                    return
                if path.startswith("/api/player/"):
                    pkey = urllib.parse.unquote(path[len("/api/player/"):]).strip("/")
                    card = app.scout_player(pkey)
                    if not card:
                        self._send_json({"ok": False, "error": "Игрок не найден в базе"}, status=404)
                        return
                    self._send_json(card)
                    return
                if path == "/api/demo-notes":
                    mid = (qs.get("match_id") or [""])[0].strip()
                    self._send_json({"ok": True, "notes": app.db.get_demo_notes(mid) if mid else []})
                    return
                if path == "/api/matches":
                    res = app.get_matches_list(
                        mode=(qs.get("mode") or [""])[0],
                        agent=(qs.get("agent") or [""])[0],
                        map_name=(qs.get("map") or [""])[0],
                        q=(qs.get("q") or [""])[0],
                    )
                    self._send_json(res)
                    return
                if path.startswith("/api/matches/") and path.rstrip("/").endswith("/review"):
                    mid = urllib.parse.unquote(path[len("/api/matches/"):].rstrip("/")[:-len("/review")]).strip("/")
                    rev = app.get_match_review(mid)
                    if not rev:
                        self._send_json({"ok": False, "error": "Матч не найден"}, status=404)
                        return
                    self._send_json(rev)
                    return
                if path.startswith("/api/matches/"):
                    mid = urllib.parse.unquote(path[len("/api/matches/"):]).strip("/")
                    m = app.db.get_match_by_id(mid)
                    if not m:
                        self._send_json({"ok": False, "error": "Матч не найден"}, status=404)
                        return
                    self._send_json({"ok": True, "match": app.enrich_match_detail(m)})
                    return
                if path == "/api/sessions":
                    is_demo = app.is_demo_active()
                    self._send_json({
                        "is_demo": is_demo,
                        "live": app.monitor.get_live_status(include_demo=is_demo),
                    })
                    return
                if path == "/api/settings":
                    self._send_json(app.get_public_settings())
                    return
                if path == "/api/overlay/data":
                    live_q = qs.get("live", ["1"])[0] != "0"
                    self._send_json(app.get_overlay_data(check_live=live_q))
                    return
                if path == "/api/overlay/status":
                    self._send_json(app.overlay.status())
                    return
                if path == "/api/overlay/pending-match":
                    self._send_json({"ok": True, "match_id": app.pop_pending_match()})
                    return
                if path == "/api/riot-local/status":
                    self._send_json(app.riot_local_factory().status())
                    return
                if path == "/api/export/json":
                    backup = app.db.export_backup_json()
                    raw = json.dumps(backup, ensure_ascii=False, indent=2).encode("utf-8")
                    self._send_bytes(raw, "application/json; charset=utf-8", filename="valorant_tracker_backup.json")
                    return
                if path == "/api/export/sqlite":
                    with open(app.db.db_path, "rb") as f:
                        raw = f.read()
                    self._send_bytes(raw, "application/octet-stream", filename="valorant_tracker.db")
                    return

                # Static files
                rel = "index.html" if path in ("/", "") else ("overlay.html" if path == "/overlay" else path.lstrip("/"))
                safe_path = os.path.abspath(os.path.join(app.static_dir, rel))
                if not safe_path.startswith(app.static_dir) or not os.path.isfile(safe_path):
                    self._send_json({"ok": False, "error": "Не найдено"}, status=404)
                    return
                ctype, _ = mimetypes.guess_type(safe_path)
                if safe_path.endswith(".js"):
                    ctype = "application/javascript; charset=utf-8"
                elif safe_path.endswith(".css"):
                    ctype = "text/css; charset=utf-8"
                elif safe_path.endswith(".html"):
                    ctype = "text/html; charset=utf-8"
                elif safe_path.endswith(".svg"):
                    ctype = "image/svg+xml"
                elif safe_path.endswith(".ico"):
                    ctype = "image/x-icon"
                elif safe_path.endswith(".png"):
                    ctype = "image/png"
                else:
                    ctype = ctype or "application/octet-stream"
                with open(safe_path, "rb") as f:
                    self._send_bytes(f.read(), ctype)
            except Exception as exc:
                self._send_json({"ok": False, "error": f"Внутренняя ошибка: {exc}"}, status=500)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            try:
                if path == "/api/settings":
                    body = self._read_json_body()
                    updated = app.update_settings(body)
                    self._send_json({"ok": True, "settings": updated})
                    return
                if path == "/api/sync":
                    body = self._read_json_body()
                    if body:
                        app.update_settings(body)
                    res = app.sync_active()
                    self._send_json(res)
                    return
                if path == "/api/riot-local/sync":
                    res = app.sync_from_riot_local()
                    self._send_json(res)
                    return
                if path == "/api/demo-notes":
                    payload = self._read_json_body()
                    mid = str(payload.get("match_id") or "").strip()
                    txt = str(payload.get("text") or "").strip()
                    if not mid or not txt:
                        self._send_json({"ok": False, "error": "Укажите матч и текст заметки"}, status=400)
                        return
                    note = app.db.add_demo_note(
                        mid,
                        float(payload.get("timestamp_sec") or 0.0),
                        str(payload.get("tag") or "moment"),
                        txt,
                    )
                    self._send_json({"ok": True, "note": note}, status=201)
                    return
                if path == "/api/overlay/control":
                    body = self._read_json_body()
                    self._send_json(app.control_overlay(body))
                    return
                if path == "/api/overlay/settings":
                    body = self._read_json_body()
                    self._send_json(app.save_overlay_settings(body))
                    return
                if path == "/api/shutdown":
                    self._send_json({"ok": True})
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                    return
                self._send_json({"ok": False, "error": "Неизвестный маршрут"}, status=404)
            except HenrikAPIError as exc:
                code = exc.status_code if 400 <= exc.status_code < 600 else 502
                self._send_json({"ok": False, "error": str(exc)}, status=code)
            except RiotLocalError as exc:
                code = exc.status_code if 400 <= exc.status_code < 600 else 502
                self._send_json({"ok": False, "error": str(exc), "running": exc.running}, status=code)
            except Exception as exc:
                self._send_json({"ok": False, "error": f"Внутренняя ошибка: {exc}"}, status=500)

        def do_DELETE(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            try:
                if path.startswith("/api/demo-notes/"):
                    raw_id = path[len("/api/demo-notes/"):].strip("/")
                    try:
                        nid = int(raw_id)
                    except ValueError:
                        self._send_json({"ok": False, "error": "Некорректный ID"}, status=400)
                        return
                    ok = app.db.delete_demo_note(nid)
                    self._send_json({"ok": ok})
                    return
                self._send_json({"ok": False, "error": "Неизвестный маршрут"}, status=404)
            except Exception as exc:
                self._send_json({"ok": False, "error": f"Внутренняя ошибка: {exc}"}, status=500)

    return Handler


def create_server(
    app: TrackerApp,
    host: str = "127.0.0.1",
    port: int = DEFAULT_PORT,
) -> Tuple[ThreadingHTTPServer, int]:
    handler_cls = make_handler(app)
    try:
        srv = ThreadingHTTPServer((host, port), handler_cls)
    except OSError:
        srv = ThreadingHTTPServer((host, 0), handler_cls)
    actual_port = srv.server_address[1]
    return srv, actual_port


if __name__ == "__main__":
    base_dir = os.path.dirname(os.path.abspath(__file__))
    db_file = os.path.join(base_dir, "data", "tracker.db")
    static_folder = os.path.join(base_dir, "static")
    app_inst = TrackerApp(db_file, static_folder)
    app_inst.monitor.start()
    server, port = create_server(app_inst, port=DEFAULT_PORT)
    print(f"Valorant Tracker Pro running at http://127.0.0.1:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app_inst.monitor.stop()
        server.server_close()
