"""Statistics engine and HenrikDev API parser for Valorant Tracker Pro."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


RANK_BENCHMARKS = [
    {"rank": "Silver", "label": "Серебро", "kd": 0.92, "hs_pct": 16.0, "acs": 185, "adr": 122},
    {"rank": "Gold", "label": "Золото", "kd": 1.00, "hs_pct": 19.0, "acs": 202, "adr": 132},
    {"rank": "Platinum", "label": "Платина", "kd": 1.06, "hs_pct": 21.5, "acs": 215, "adr": 140},
    {"rank": "Diamond", "label": "Алмаз", "kd": 1.12, "hs_pct": 24.0, "acs": 228, "adr": 148},
    {"rank": "Ascendant", "label": "Расцвет", "kd": 1.18, "hs_pct": 26.0, "acs": 238, "adr": 154},
    {"rank": "Immortal", "label": "Бессмертный", "kd": 1.24, "hs_pct": 28.0, "acs": 248, "adr": 160},
    {"rank": "Radiant", "label": "Радиант", "kd": 1.32, "hs_pct": 30.0, "acs": 258, "adr": 166},
    {"rank": "aspas", "label": "aspas (PRO)", "kd": 1.38, "hs_pct": 29.5, "acs": 262, "adr": 168},
]

PRO_CROSSHAIRS = [
    {
        "id": "aspas",
        "name": "aspas (PRO — чемпион мира)",
        "desc": "Компактный белый крест без контура, идеально для Vandal и Jett/Iso",
        "code": "0;P;h;0;0l;4;0o;0;0a;1;0f;0;1b;0",
        "preview": {"color": "#ffffff", "len": 4, "gap": 0, "outline": False, "dot": False},
    },
    {
        "id": "tenz",
        "name": "TenZ (голубой крест)",
        "desc": "Чёткий голубой крест с небольшим зазором для быстрых фликов",
        "code": "0;s;1;P;c;5;h;0;m;1;0l;4;0o;2;0a;1;0f;0;1b;0;S;c;4;o;1",
        "preview": {"color": "#00e5ff", "len": 4, "gap": 2, "outline": False, "dot": False},
    },
    {
        "id": "classic_green",
        "name": "Классический зелёный с контуром",
        "desc": "Отлично читается на любых светлых и тёмных картах",
        "code": "0;P;c;1;o;1;0l;3;0o;2;0a;1;0f;0;1b;0",
        "preview": {"color": "#22ff55", "len": 3, "gap": 2, "outline": True, "dot": False},
    },
    {
        "id": "cyan_dot",
        "name": "Голубая точка с контуром",
        "desc": "Максимальная точность на дальних дистанциях и для хедшотов",
        "code": "0;P;c;5;o;1;d;1;z;3;f;0;0b;0;1b;0",
        "preview": {"color": "#00e5ff", "len": 0, "gap": 0, "outline": True, "dot": True},
    },
]


def safe_div(num: float, den: float, default: float = 0.0) -> float:
    if den == 0 or den is None:
        return default
    return num / den


def clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def calc_kd(kills: int, deaths: int) -> float:
    if deaths <= 0:
        return round(float(kills), 2)
    return round(kills / deaths, 2)


def calc_kda(kills: int, deaths: int, assists: int) -> float:
    if deaths <= 0:
        return round(float(kills + assists), 2)
    return round((kills + assists) / deaths, 2)


def calc_hs_pct(headshots: int, bodyshots: int, legshots: int) -> float:
    total = headshots + bodyshots + legshots
    if total <= 0:
        return 0.0
    return round((headshots / total) * 100.0, 1)


def parse_henrik_account(payload: Dict[str, Any]) -> Dict[str, Any]:
    data = payload.get("data") if isinstance(payload, dict) else {}
    if not isinstance(data, dict):
        data = {}
    card = data.get("card") or {}
    return {
        "puuid": str(data.get("puuid") or ""),
        "riot_name": str(data.get("name") or ""),
        "riot_tag": str(data.get("tag") or ""),
        "region": str(data.get("region") or "eu").lower(),
        "account_level": int(data.get("account_level") or 0),
        "account_card": str(card.get("small") or card.get("wide") or ""),
    }


def parse_henrik_mmr(payload: Dict[str, Any]) -> Dict[str, Any]:
    data = payload.get("data") if isinstance(payload, dict) else {}
    if not isinstance(data, dict):
        data = {}
    cur = data.get("current_data") if isinstance(data.get("current_data"), dict) else data
    highest = data.get("highest_rank") if isinstance(data.get("highest_rank"), dict) else {}
    return {
        "current_tier": int(cur.get("currenttier") or 0),
        "current_tier_patched": str(cur.get("currenttierpatched") or "Без ранга"),
        "ranking_in_tier": int(cur.get("ranking_in_tier") or 0),
        "mmr_change_to_last_game": int(cur.get("mmr_change_to_last_game") or 0),
        "elo": int(cur.get("elo") or 0),
        "peak_tier": int(highest.get("tier") or cur.get("currenttier") or 0),
        "peak_tier_patched": str(highest.get("patched_tier") or cur.get("currenttierpatched") or "—"),
        "peak_season": str(highest.get("season") or ""),
    }


def parse_henrik_mmr_history(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    raw = payload.get("data") if isinstance(payload, dict) else []
    if not isinstance(raw, list):
        return []
    out: List[Dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        mid = str(item.get("match_id") or "")
        if not mid:
            continue
        map_info = item.get("map")
        map_name = map_info.get("name", "") if isinstance(map_info, dict) else str(map_info or "")
        out.append(
            {
                "match_id": mid,
                "date_raw": int(item.get("date_raw") or 0),
                "date_iso": str(item.get("date") or ""),
                "current_tier": int(item.get("currenttier") or 0),
                "current_tier_patched": str(item.get("currenttierpatched") or ""),
                "ranking_in_tier": int(item.get("ranking_in_tier") or 0),
                "mmr_change_to_last_game": int(item.get("mmr_change_to_last_game") or 0),
                "elo": int(item.get("elo") or 0),
                "map_name": map_name,
            }
        )
    return out


def parse_henrik_match(
    match_obj: Dict[str, Any],
    player_puuid: str = "",
    player_name: str = "",
    player_tag: str = "",
) -> Optional[Dict[str, Any]]:
    """Parse one HenrikDev v3 match object into our normalized match dict."""
    if not isinstance(match_obj, dict):
        return None
    meta = match_obj.get("metadata") or {}
    match_id = str(meta.get("matchid") or meta.get("match_id") or "")
    if not match_id:
        return None

    players_root = match_obj.get("players") or {}
    all_players = players_root.get("all_players") if isinstance(players_root, dict) else []
    if not isinstance(all_players, list) or not all_players:
        return None

    # Locate target player
    target = None
    puuid_l = (player_puuid or "").strip().lower()
    name_l = (player_name or "").strip().lower()
    tag_l = (player_tag or "").strip().lower()
    for p in all_players:
        if not isinstance(p, dict):
            continue
        if puuid_l and str(p.get("puuid") or "").lower() == puuid_l:
            target = p
            break
        if (
            name_l
            and tag_l
            and str(p.get("name") or "").lower() == name_l
            and str(p.get("tag") or "").lower() == tag_l
        ):
            target = p
            break
    if target is None:
        return None

    rounds_played = int(meta.get("rounds_played") or 0)
    teams = match_obj.get("teams") or {}
    my_team_raw = str(target.get("team") or "Blue")
    my_team_key = my_team_raw.lower()
    enemy_team_key = "red" if my_team_key == "blue" else "blue"

    my_team_obj = teams.get(my_team_key) or {}
    enemy_team_obj = teams.get(enemy_team_key) or {}
    score_ally = int(my_team_obj.get("rounds_won") or 0)
    score_enemy = int(enemy_team_obj.get("rounds_won") or my_team_obj.get("rounds_lost") or 0)
    if rounds_played <= 0:
        rounds_played = max(1, score_ally + score_enemy)
    won = bool(my_team_obj.get("has_won")) if "has_won" in my_team_obj else (score_ally > score_enemy)
    draw = (score_ally == score_enemy) and not won

    # First bloods & attack/defense splits & weapon kills from rounds/kills
    fb_by_puuid: Dict[str, int] = {}
    attack_won = 0
    attack_played = 0
    defense_won = 0
    defense_played = 0

    rounds_arr = match_obj.get("rounds") or []
    if isinstance(rounds_arr, list):
        for r_idx, rnd in enumerate(rounds_arr):
            if not isinstance(rnd, dict):
                continue
            # Side logic in standard Valorant:
            # Red starts Attacking (rounds 0..11), Blue starts Defending (rounds 0..11);
            # swap at round 12..23; overtime alternates every round starting at 24.
            if r_idx < 12:
                red_is_attack = True
            elif r_idx < 24:
                red_is_attack = False
            else:
                red_is_attack = (r_idx % 2 == 0)
            my_is_attack = red_is_attack if my_team_key == "red" else (not red_is_attack)
            winning_team = str(rnd.get("winning_team") or "").lower()
            if winning_team in ("red", "blue"):
                if my_is_attack:
                    attack_played += 1
                    if winning_team == my_team_key:
                        attack_won += 1
                else:
                    defense_played += 1
                    if winning_team == my_team_key:
                        defense_won += 1

            # Find earliest kill in round for First Blood
            earliest_t = None
            earliest_killer = None
            p_stats = rnd.get("player_stats") or []
            if isinstance(p_stats, list):
                for ps in p_stats:
                    if not isinstance(ps, dict):
                        continue
                    for ke in ps.get("kill_events") or []:
                        if not isinstance(ke, dict):
                            continue
                        kt = ke.get("kill_time_in_round")
                        killer = str(ke.get("killer_puuid") or "").lower()
                        if kt is not None and killer:
                            if earliest_t is None or int(kt) < earliest_t:
                                earliest_t = int(kt)
                                earliest_killer = killer
            if earliest_killer:
                fb_by_puuid[earliest_killer] = fb_by_puuid.get(earliest_killer, 0) + 1

    # Weapon breakdown for target player
    target_puuid_l = str(target.get("puuid") or "").lower()
    weapons_map: Dict[str, Dict[str, int]] = {}
    kills_arr = match_obj.get("kills") or []
    if isinstance(kills_arr, list):
        for ke in kills_arr:
            if not isinstance(ke, dict):
                continue
            if str(ke.get("killer_puuid") or "").lower() != target_puuid_l:
                continue
            wname = str(ke.get("damage_weapon_name") or "").strip()
            if not wname:
                continue
            entry = weapons_map.setdefault(
                wname,
                {"name": wname, "kills": 0, "headshots": 0, "bodyshots": 0, "legshots": 0, "damage": 0},
            )
            entry["kills"] += 1

    # Enrich weapon damage/shots from rounds -> player_stats -> damage_events if present
    if isinstance(rounds_arr, list) and weapons_map:
        for rnd in rounds_arr:
            if not isinstance(rnd, dict):
                continue
            for ps in rnd.get("player_stats") or []:
                if not isinstance(ps, dict):
                    continue
                if str(ps.get("player_puuid") or "").lower() != target_puuid_l:
                    continue
                econ = ps.get("economy") or {}
                w_obj = econ.get("weapon") or {}
                wname = str(w_obj.get("name") or "").strip()
                if not wname or wname not in weapons_map:
                    continue
                for de in ps.get("damage_events") or []:
                    if not isinstance(de, dict):
                        continue
                    weapons_map[wname]["headshots"] += int(de.get("headshots") or 0)
                    weapons_map[wname]["bodyshots"] += int(de.get("bodyshots") or 0)
                    weapons_map[wname]["legshots"] += int(de.get("legshots") or 0)
                    weapons_map[wname]["damage"] += int(de.get("damage") or 0)

    # Build 10-player scoreboard and compute Match MVP / Team MVP
    scoreboard: List[Dict[str, Any]] = []
    for p in all_players:
        if not isinstance(p, dict):
            continue
        st = p.get("stats") or {}
        pk = int(st.get("kills") or 0)
        pd = int(st.get("deaths") or 0)
        pa = int(st.get("assists") or 0)
        pscore = int(st.get("score") or 0)
        phs = int(st.get("headshots") or 0)
        pbs = int(st.get("bodyshots") or 0)
        pls = int(st.get("legshots") or 0)
        pdmg = int(p.get("damage_made") or 0)
        ppuuid = str(p.get("puuid") or "").lower()
        scoreboard.append(
            {
                "name": str(p.get("name") or "Player"),
                "tag": str(p.get("tag") or ""),
                "team": str(p.get("team") or "Blue"),
                "agent": str(p.get("character") or "Unknown"),
                "kills": pk,
                "deaths": pd,
                "assists": pa,
                "acs": round(safe_div(pscore, rounds_played)),
                "adr": round(safe_div(pdmg, rounds_played)),
                "hs_pct": calc_hs_pct(phs, pbs, pls),
                "damage_made": pdmg,
                "first_bloods": fb_by_puuid.get(ppuuid, 0),
                "is_me": ppuuid == target_puuid_l,
                "mvp_badge": "",
            }
        )

    if scoreboard:
        top_overall = max(scoreboard, key=lambda x: (x["acs"], x["kills"]))
        top_overall["mvp_badge"] = "Match MVP"
        for team_label in ("Blue", "Red"):
            team_players = [x for x in scoreboard if x["team"].lower() == team_label.lower()]
            if team_players:
                top_team = max(team_players, key=lambda x: (x["acs"], x["kills"]))
                if not top_team["mvp_badge"]:
                    top_team["mvp_badge"] = "Team MVP"

    my_entry = next((x for x in scoreboard if x["is_me"]), None)
    my_mvp = my_entry["mvp_badge"] if my_entry else ""

    t_stats = target.get("stats") or {}
    started_at = int(meta.get("game_start") or 0)
    started_iso = (
        datetime.fromtimestamp(started_at, tz=timezone.utc).isoformat()
        if started_at > 0
        else str(meta.get("game_start_patched") or "")
    )
    game_len = int(meta.get("game_length") or 0)
    # HenrikDev v3 returns game_length in seconds (sometimes ms if > 100000)
    duration_sec = game_len // 1000 if game_len > 100000 else game_len

    return {
        "match_id": match_id,
        "started_at": started_at,
        "started_iso": started_iso,
        "mode": str(meta.get("mode") or "Competitive"),
        "map_name": str(meta.get("map") or "Unknown"),
        "agent": str(target.get("character") or "Unknown"),
        "team": my_team_raw,
        "won": won,
        "draw": draw,
        "score_ally": score_ally,
        "score_enemy": score_enemy,
        "rounds_played": rounds_played,
        "kills": int(t_stats.get("kills") or 0),
        "deaths": int(t_stats.get("deaths") or 0),
        "assists": int(t_stats.get("assists") or 0),
        "score": int(t_stats.get("score") or 0),
        "damage_made": int(target.get("damage_made") or 0),
        "damage_received": int(target.get("damage_received") or 0),
        "headshots": int(t_stats.get("headshots") or 0),
        "bodyshots": int(t_stats.get("bodyshots") or 0),
        "legshots": int(t_stats.get("legshots") or 0),
        "first_bloods": fb_by_puuid.get(target_puuid_l, 0),
        "mvp_badge": my_mvp,
        "rr_change": 0,
        "duration_sec": duration_sec,
        "attack_rounds_won": attack_won,
        "attack_rounds_played": attack_played,
        "defense_rounds_won": defense_won,
        "defense_rounds_played": defense_played,
        "scoreboard": scoreboard,
        "weapons": sorted(weapons_map.values(), key=lambda x: x["kills"], reverse=True),
    }


def compute_tracker_score(
    kd: float,
    hs_pct: float,
    acs: float,
    adr: float,
    winrate: float,
    fb_per_match: float,
    mvp_rate: float,
    deaths_per_round: float,
) -> Dict[str, Any]:
    """Compute a 0-1000 performance score (analog of Tracker Score) across 4 axes."""
    # Each axis is 0..250
    aim_score = round(
        clamp((kd / 1.45) * 145.0, 0, 150) + clamp((hs_pct / 30.0) * 100.0, 0, 100)
    )
    damage_score = round(
        clamp((acs / 270.0) * 135.0, 0, 135) + clamp((adr / 170.0) * 115.0, 0, 115)
    )
    # Lower deaths/round is better (0.55 great, 0.95 poor)
    surv_dpr = clamp((1.05 - deaths_per_round) / 0.55, 0.0, 1.0)
    survival_score = round(
        clamp((kd / 1.40) * 130.0, 0, 130) + surv_dpr * 120.0
    )
    impact_score = round(
        clamp((winrate / 65.0) * 100.0, 0, 100)
        + clamp((fb_per_match / 4.5) * 80.0, 0, 80)
        + clamp((mvp_rate / 45.0) * 70.0, 0, 70)
    )
    total = int(clamp(aim_score + damage_score + survival_score + impact_score, 0, 1000))

    if total >= 850:
        tier = "S+ (Элита)"
    elif total >= 740:
        tier = "S (Отлично)"
    elif total >= 620:
        tier = "A (Сильно)"
    elif total >= 500:
        tier = "B (Выше среднего)"
    elif total >= 380:
        tier = "C (Средне)"
    else:
        tier = "D (Есть куда расти)"

    return {
        "total": total,
        "tier": tier,
        "axes": {
            "aim": {"label": "Стрельба", "score": int(aim_score), "max": 250},
            "damage": {"label": "Урон", "score": int(damage_score), "max": 250},
            "survival": {"label": "Выживаемость", "score": int(survival_score), "max": 250},
            "impact": {"label": "Импакт", "score": int(impact_score), "max": 250},
        },
    }


def compute_dashboard_stats(
    matches: List[Dict[str, Any]],
    mmr: Dict[str, Any],
    mmr_history: List[Dict[str, Any]],
    sessions: List[Dict[str, Any]],
    is_demo: bool = False,
) -> Dict[str, Any]:
    total_matches = len(matches)
    wins = sum(1 for m in matches if m.get("won"))
    draws = sum(1 for m in matches if m.get("draw"))
    losses = total_matches - wins - draws

    total_kills = sum(int(m.get("kills", 0)) for m in matches)
    total_deaths = sum(int(m.get("deaths", 0)) for m in matches)
    total_assists = sum(int(m.get("assists", 0)) for m in matches)
    total_score = sum(int(m.get("score", 0)) for m in matches)
    total_dmg = sum(int(m.get("damage_made", 0)) for m in matches)
    total_rounds = sum(int(m.get("rounds_played", 0)) for m in matches)
    total_hs = sum(int(m.get("headshots", 0)) for m in matches)
    total_bs = sum(int(m.get("bodyshots", 0)) for m in matches)
    total_ls = sum(int(m.get("legshots", 0)) for m in matches)
    total_fb = sum(int(m.get("first_bloods", 0)) for m in matches)
    match_mvp_cnt = sum(1 for m in matches if m.get("mvp_badge") == "Match MVP")
    team_mvp_cnt = sum(1 for m in matches if m.get("mvp_badge") == "Team MVP")
    match_sec = sum(int(m.get("duration_sec", 0)) for m in matches)
    session_sec = sum(int(s.get("duration_sec", 0)) for s in sessions)

    kd = calc_kd(total_kills, total_deaths)
    kda = calc_kda(total_kills, total_deaths, total_assists)
    acs = round(safe_div(total_score, total_rounds), 1)
    adr = round(safe_div(total_dmg, total_rounds), 1)
    hs_pct = calc_hs_pct(total_hs, total_bs, total_ls)
    winrate = round(safe_div(wins * 100.0, max(1, wins + losses)), 1) if (wins + losses) > 0 else 0.0
    deaths_per_round = safe_div(total_deaths, total_rounds, 0.75)
    fb_per_match = safe_div(total_fb, total_matches, 0.0)
    mvp_rate = safe_div((match_mvp_cnt + team_mvp_cnt) * 100.0, total_matches, 0.0)

    # Current streak (matches are sorted newest first)
    streak_type = "none"
    streak_count = 0
    for m in matches:
        if m.get("draw"):
            break
        cur_t = "win" if m.get("won") else "loss"
        if streak_count == 0:
            streak_type = cur_t
            streak_count = 1
        elif cur_t == streak_type:
            streak_count += 1
        else:
            break

    tracker_score = (
        compute_tracker_score(kd, hs_pct, acs, adr, winrate, fb_per_match, mvp_rate, deaths_per_round)
        if total_matches > 0
        else {
            "total": 0,
            "tier": "Нет данных",
            "axes": {
                "aim": {"label": "Стрельба", "score": 0, "max": 250},
                "damage": {"label": "Урон", "score": 0, "max": 250},
                "survival": {"label": "Выживаемость", "score": 0, "max": 250},
                "impact": {"label": "Импакт", "score": 0, "max": 250},
            },
        }
    )

    # Progress series (chronological)
    chrono_matches = list(reversed(matches))
    kd_series = []
    hs_series = []
    acs_series = []
    def _chart_meta(m: Dict[str, Any]) -> Dict[str, Any]:
        rounds = max(1, int(m.get("rounds_played") or 1))
        return {
            "match_id": m.get("match_id", ""),
            "mode": m.get("mode", ""),
            "score_ally": int(m.get("score_ally") or 0),
            "score_enemy": int(m.get("score_enemy") or 0),
            "draw": bool(m.get("draw")),
            "kills": int(m.get("kills") or 0),
            "deaths": int(m.get("deaths") or 0),
            "assists": int(m.get("assists") or 0),
            "adr": round(safe_div(int(m.get("damage_made") or 0), rounds)),
            "duration_sec": int(m.get("duration_sec") or 0),
            "rr_change": int(m.get("rr_change") or 0),
            "started_at": int(m.get("started_at") or 0),
        }

    for idx, m in enumerate(chrono_matches):
        label = f"#{idx + 1} {m.get('map_name', '')}"
        meta = _chart_meta(m)
        kd_series.append({
            **meta,
            "label": label,
            "map": m.get("map_name", ""),
            "agent": m.get("agent", ""),
            "value": calc_kd(int(m.get("kills", 0)), int(m.get("deaths", 0))),
            "won": bool(m.get("won")),
            "date_iso": m.get("started_iso", ""),
        })
        hs_series.append({
            **meta,
            "label": label,
            "map": m.get("map_name", ""),
            "agent": m.get("agent", ""),
            "value": calc_hs_pct(
                int(m.get("headshots", 0)),
                int(m.get("bodyshots", 0)),
                int(m.get("legshots", 0)),
            ),
            "won": bool(m.get("won")),
            "date_iso": m.get("started_iso", ""),
        })
        acs_series.append({
            **meta,
            "label": label,
            "map": m.get("map_name", ""),
            "agent": m.get("agent", ""),
            "value": round(safe_div(int(m.get("score", 0)), max(1, int(m.get("rounds_played", 1))))),
            "won": bool(m.get("won")),
            "date_iso": m.get("started_iso", ""),
        })

    rr_series = []
    match_by_id = {str(m.get("match_id")): m for m in matches}
    for idx, h in enumerate(mmr_history):
        hm = match_by_id.get(str(h.get("match_id")))
        # skip orphan mmr rows that have no stored match (no score, agent or result to show)
        if hm is None and match_by_id:
            continue
        rr_series.append({
            **(_chart_meta(hm) if hm else {"match_id": h.get("match_id", "")}),
            "agent": (hm or {}).get("agent", ""),
            "won": bool((hm or {}).get("won")),
            "label": f"#{idx + 1} {h.get('map_name', '')}".strip(),
            "map": h.get("map_name", ""),
            "rank": h.get("current_tier_patched", ""),
            "rr": int(h.get("ranking_in_tier", 0)),
            "delta": int(h.get("mmr_change_to_last_game", 0)),
            "value": int(h.get("elo", 0)),
            "date_iso": h.get("date_iso", ""),
        })

    if not rr_series:
        for idx, m in enumerate(chrono_matches):
            rr_series.append({
                **_chart_meta(m),
                "label": f"#{idx + 1} {m.get('map_name', '')}",
                "map": m.get("map_name", ""),
                "agent": m.get("agent", ""),
                "won": bool(m.get("won")),
                "rank": "",
                "rr": 0,
                "delta": int(m.get("rr_change") or 0),
                "value": int(m.get("rr_change") or 0),
                "date_iso": m.get("started_iso", ""),
                "unrated_fallback": True,
            })

    # Agents aggregation
    agents_acc: Dict[str, Dict[str, Any]] = {}
    for m in matches:
        ag = m.get("agent") or "Unknown"
        a = agents_acc.setdefault(
            ag,
            {
                "agent": ag, "matches": 0, "wins": 0, "losses": 0,
                "kills": 0, "deaths": 0, "assists": 0, "score": 0,
                "damage": 0, "rounds": 0, "hs": 0, "bs": 0, "ls": 0, "dur": 0,
            },
        )
        a["matches"] += 1
        if m.get("won"):
            a["wins"] += 1
        elif not m.get("draw"):
            a["losses"] += 1
        a["kills"] += int(m.get("kills", 0))
        a["deaths"] += int(m.get("deaths", 0))
        a["assists"] += int(m.get("assists", 0))
        a["score"] += int(m.get("score", 0))
        a["damage"] += int(m.get("damage_made", 0))
        a["rounds"] += int(m.get("rounds_played", 0))
        a["hs"] += int(m.get("headshots", 0))
        a["bs"] += int(m.get("bodyshots", 0))
        a["ls"] += int(m.get("legshots", 0))
        a["dur"] += int(m.get("duration_sec", 0))

    agents = []
    for a in agents_acc.values():
        decided = a["wins"] + a["losses"]
        agents.append({
            "agent": a["agent"],
            "matches": a["matches"],
            "wins": a["wins"],
            "losses": a["losses"],
            "winrate": round(safe_div(a["wins"] * 100.0, decided), 1) if decided else 0.0,
            "kd": calc_kd(a["kills"], a["deaths"]),
            "kda": calc_kda(a["kills"], a["deaths"], a["assists"]),
            "acs": round(safe_div(a["score"], a["rounds"]), 1),
            "adr": round(safe_div(a["damage"], a["rounds"]), 1),
            "hs_pct": calc_hs_pct(a["hs"], a["bs"], a["ls"]),
            "hours": round(a["dur"] / 3600.0, 1),
        })
    agents.sort(key=lambda x: (x["matches"], x["winrate"]), reverse=True)

    # Maps aggregation
    maps_acc: Dict[str, Dict[str, Any]] = {}
    for m in matches:
        mp = m.get("map_name") or "Unknown"
        b = maps_acc.setdefault(
            mp,
            {
                "map": mp, "matches": 0, "wins": 0, "losses": 0,
                "kills": 0, "deaths": 0, "score": 0, "rounds": 0,
                "aw": 0, "ap": 0, "dw": 0, "dp": 0,
            },
        )
        b["matches"] += 1
        if m.get("won"):
            b["wins"] += 1
        elif not m.get("draw"):
            b["losses"] += 1
        b["kills"] += int(m.get("kills", 0))
        b["deaths"] += int(m.get("deaths", 0))
        b["score"] += int(m.get("score", 0))
        b["rounds"] += int(m.get("rounds_played", 0))
        b["aw"] += int(m.get("attack_rounds_won", 0))
        b["ap"] += int(m.get("attack_rounds_played", 0))
        b["dw"] += int(m.get("defense_rounds_won", 0))
        b["dp"] += int(m.get("defense_rounds_played", 0))

    maps = []
    for b in maps_acc.values():
        decided = b["wins"] + b["losses"]
        maps.append({
            "map": b["map"],
            "matches": b["matches"],
            "wins": b["wins"],
            "losses": b["losses"],
            "winrate": round(safe_div(b["wins"] * 100.0, decided), 1) if decided else 0.0,
            "attack_winrate": round(safe_div(b["aw"] * 100.0, b["ap"]), 1) if b["ap"] else 0.0,
            "defense_winrate": round(safe_div(b["dw"] * 100.0, b["dp"]), 1) if b["dp"] else 0.0,
            "kd": calc_kd(b["kills"], b["deaths"]),
            "acs": round(safe_div(b["score"], b["rounds"]), 1),
        })
    maps.sort(key=lambda x: (x["matches"], x["winrate"]), reverse=True)

    # Weapons aggregation
    weap_acc: Dict[str, Dict[str, int]] = {}
    for m in matches:
        for w in m.get("weapons") or []:
            wn = str(w.get("name") or "").strip()
            if not wn:
                continue
            c = weap_acc.setdefault(
                wn, {"name": wn, "kills": 0, "hs": 0, "bs": 0, "ls": 0, "dmg": 0}
            )
            c["kills"] += int(w.get("kills", 0))
            c["hs"] += int(w.get("headshots", 0))
            c["bs"] += int(w.get("bodyshots", 0))
            c["ls"] += int(w.get("legshots", 0))
            c["dmg"] += int(w.get("damage", 0))

    weapons = []
    for c in weap_acc.values():
        shots = c["hs"] + c["bs"] + c["ls"]
        head_pct = round(safe_div(c["hs"] * 100.0, shots), 1) if shots else 0.0
        body_pct = round(safe_div(c["bs"] * 100.0, shots), 1) if shots else 0.0
        leg_pct = round(safe_div(c["ls"] * 100.0, shots), 1) if shots else 0.0
        weapons.append({
            "name": c["name"],
            "kills": c["kills"],
            "hs_pct": head_pct,
            "head_pct": head_pct,
            "body_pct": body_pct,
            "leg_pct": leg_pct,
            "avg_damage": round(safe_div(c["dmg"], max(1, c["kills"]))),
            "total_damage": c["dmg"],
        })
    weapons.sort(key=lambda x: x["kills"], reverse=True)

    return {
        "is_demo": is_demo,
        "mmr": mmr,
        "overview": {
            "total_matches": total_matches,
            "wins": wins,
            "losses": losses,
            "draws": draws,
            "winrate": winrate,
            "kd": kd,
            "kda": kda,
            "acs": acs,
            "adr": adr,
            "hs_pct": hs_pct,
            "kills": total_kills,
            "deaths": total_deaths,
            "assists": total_assists,
            "first_bloods": total_fb,
            "mvp_count": match_mvp_cnt,
            "team_mvp_count": team_mvp_cnt,
            "streak": {"type": streak_type, "count": streak_count},
            "hours_matches": round(match_sec / 3600.0, 1),
            "hours_sessions": round(session_sec / 3600.0, 1),
            "total_hours": round(max(match_sec, session_sec) / 3600.0, 1),
            "match_sec": int(match_sec),
            "session_sec": int(session_sec),
            "total_sec": int(max(match_sec, session_sec)),
        },
        "tracker_score": tracker_score,
        "charts": {
            "rr": rr_series,
            "kd": kd_series,
            "acs": acs_series,
            "hs": hs_series,
        },
        "agents": agents,
        "maps": maps,
        "weapons": weapons,
        "benchmarks": RANK_BENCHMARKS,
        "crosshairs": PRO_CROSSHAIRS,
    }
