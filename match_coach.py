"""Skill Star (6-axis radar), player archetypes, round analysis, and varied post-match coach feedback."""
from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


def _clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> int:
    return int(round(max(lo, min(hi, v))))


def _safe_div(a: float, b: float) -> float:
    return a / b if b else 0.0


def _pick(pool: Sequence[str], seed: str, salt: str, avoid: Optional[Set[int]] = None) -> Tuple[str, int]:
    if not pool:
        return "", -1
    h = int(hashlib.sha256(f"{seed}:{salt}".encode("utf-8")).hexdigest()[:12], 16)
    idx = h % len(pool)
    if avoid and len(avoid) < len(pool):
        step = 0
        while idx in avoid and step < len(pool):
            idx = (idx + 1) % len(pool)
            step += 1
    return pool[idx], idx


# ---------------------------------------------------------------------------
# 6-Axis Skill Star (Radar Chart) + Archetype
# ---------------------------------------------------------------------------

def compute_skill_star(
    *,
    hs_pct: float = 0.0,
    adr: float = 0.0,
    kd: float = 1.0,
    acs: float = 200.0,
    winrate: float = 50.0,
    fb_per_match: float = 1.0,
    assists_per_match: float = 4.0,
    deaths_per_round: float = 0.72,
    kast_est: Optional[float] = None,
) -> Dict[str, Any]:
    """Compute 6-axis 0..100 Skill Star, player archetype, strengths and growth areas."""
    aim = _clamp((hs_pct / 32.0) * 85.0 + min(15.0, max(0.0, (kd - 0.8) * 12.0)))
    damage = _clamp(((adr - 75.0) / 155.0) * 100.0)
    if kast_est is not None:
        survival = _clamp(((kast_est - 45.0) / 45.0) * 100.0)
    else:
        # Lower deaths/round + higher K/D means stronger survival/clutch presence
        surv_raw = (1.0 - max(0.0, min(1.15, deaths_per_round))) * 110.0 + min(30.0, kd * 14.0)
        survival = _clamp(surv_raw)
    entry = _clamp((fb_per_match / 3.8) * 100.0)
    impact = _clamp(((acs - 120.0) / 210.0) * 65.0 + min(35.0, (kd / 1.8) * 35.0))
    team = _clamp((winrate / 100.0) * 58.0 + min(42.0, (assists_per_match / 8.0) * 42.0))

    axes = [
        {"key": "aim", "label": "Аим", "short": "АИМ", "score": aim, "hint": f"HS% {hs_pct:.1f}%"},
        {"key": "damage", "label": "Урон", "short": "УРОН", "score": damage, "hint": f"ADR {adr:.0f}"},
        {"key": "survival", "label": "Выжив. / Клатч", "short": "ВЫЖИВ.", "score": survival, "hint": f"Смертей/р {deaths_per_round:.2f}"},
        {"key": "entry", "label": "Энтри", "short": "ЭНТРИ", "score": entry, "hint": f"FB/матч {fb_per_match:.1f}"},
        {"key": "impact", "label": "Импакт", "short": "ИМПАКТ", "score": impact, "hint": f"ACS {acs:.0f} • K/D {kd:.2f}"},
        {"key": "team", "label": "Команда", "short": "КОМАНДА", "score": team, "hint": f"Винрейт {winrate:.0f}%"},
    ]

    ranked_desc = sorted(axes, key=lambda x: x["score"], reverse=True)
    ranked_asc = sorted(axes, key=lambda x: x["score"])
    top1, top2 = ranked_desc[0], ranked_desc[1]
    avg_score = round(sum(a["score"] for a in axes) / 6.0)

    # Archetype logic
    if entry >= 72 and impact >= 65:
        archetype = "Агрессивный энтри-фраггер"
        arch_desc = "Первым врывается на сайт, забирает открывающие дуэли и задаёт темп команде."
    elif aim >= 74 and damage >= 65:
        archetype = "Точный стрелок"
        arch_desc = "Высокий процент хедшотов и стабильный урон делают опасным в любой перестрелке."
    elif impact >= 72 and damage >= 70:
        archetype = "Стабильный керри"
        arch_desc = "Регулярно вытягивает раунды по урону и фрагам — главный источник давления."
    elif survival >= 72 and team >= 62:
        archetype = "Клатч-мастер"
        arch_desc = "Живёт до конца раунда, не отдаёт лишних смертей и решает концовки."
    elif team >= 70 and assists_per_match >= 5.5:
        archetype = "Тактический саппорт"
        arch_desc = "Играет на команду, создаёт размены и регулярно помогает тиммейтам ассистами."
    elif top1["key"] == "entry":
        archetype = "Давящий дуэлянт"
        arch_desc = "Любит инициативу и ранние контакты, часто открывает раунд первым киллом."
    elif top1["key"] == "aim":
        archetype = "Хладнокровный снайпер"
        arch_desc = "Делает ставку на чистую наводку и точные первые пули."
    elif avg_score >= 62:
        archetype = "Универсальный боец"
        arch_desc = "Сбалансированный профиль без слабых мест — полезен в любой роли."
    else:
        archetype = "Набирающий темп"
        arch_desc = "Формируется стиль игры: есть заметные всплески, осталось стабилизировать базу."

    strength_text = {
        "aim": f"Чистый аим ({hs_pct:.1f}% HS) — уверенно закрывает дуэли в голову",
        "damage": f"Высокий урон ({adr:.0f} ADR) — стабильно просаживает врагов каждый раунд",
        "survival": f"Хорошая выживаемость ({deaths_per_round:.2f} смертей/раунд) — редко отдаёт бесплатные фраги",
        "entry": f"Опасен на первых дуэлях ({fb_per_match:.1f} First Blood за матч)",
        "impact": f"Сильный импакт ({acs:.0f} ACS, {kd:.2f} K/D) — напрямую влияет на исход раундов",
        "team": f"Командная игра ({winrate:.0f}% побед, {assists_per_match:.1f} ассистов/матч)",
    }
    growth_text = {
        "aim": f"Подтянуть точность в голову ({hs_pct:.1f}% HS) — прицел чуть выше на уровне головы",
        "damage": f"Повысить средний урон ({adr:.0f} ADR) — активнее участвовать в разменах",
        "survival": f"Снизить лишние смерти ({deaths_per_round:.2f}/раунд) — не перепикивать в одиночку",
        "entry": f"Чаще искать первые дуэли или плотнее разменивать энтри ({fb_per_match:.1f} FB/матч)",
        "impact": f"Усилить влияние в ключевых раундах ({acs:.0f} ACS) — играть под утилиты команды",
        "team": f"Больше командного взаимодействия и ассистов ({assists_per_match:.1f}/матч)",
    }

    strengths = [strength_text[a["key"]] for a in ranked_desc[:3] if a["score"] >= 45]
    if len(strengths) < 2:
        strengths = [strength_text[a["key"]] for a in ranked_desc[:2]]
    growth = [growth_text[a["key"]] for a in ranked_asc[:2] if a["score"] < 75]
    if not growth:
        growth = [growth_text[ranked_asc[0]["key"]]]

    # Compact tags for Scout Card
    scout_tags = []
    if entry >= 65:
        scout_tags.append("Опасен на первых дуэлях")
    if aim >= 68:
        scout_tags.append("Высокий HS%")
    if damage >= 70:
        scout_tags.append("Жёсткий урон (ADR)")
    if survival >= 68:
        scout_tags.append("Тяжело выбить в клатче")
    if team >= 68:
        scout_tags.append("Командный игрок")
    if impact >= 72:
        scout_tags.append("Главный керри")
    if not scout_tags:
        scout_tags.append(f"Сильнее в: {top1['label']}")
        if top2["score"] >= 40:
            scout_tags.append(top2["label"])

    counter_tip = {
        "aim": "Не выходи на сухие 1v1 дуэли — сбивай прицел флешками и двойным пиком.",
        "damage": "Не стой в дефолтных позициях — он стабильно наказывает за предсказуемость.",
        "survival": "Не оставляй его последним на ретейке — дожимай разменом сразу.",
        "entry": "Встречай ранние выходы кроссфайром или замедляй смоком/моликом.",
        "impact": "Фокусируй утилиты на его зоне — без него команда теряет темп.",
        "team": "Разрезай его связки с тиммейтами смоками и ломай размены.",
    }.get(top1["key"], "Играй дисциплинированно через размены и утилиты.")

    synergy_tip = {
        "aim": "Дай ему инфу и флеш под выход — он уверенно закроет дуэль.",
        "damage": "Играй рядом на размен: после его урона враги легко добиваются.",
        "survival": "Оставляй ему пространство под клатч и давай чёткие коллы.",
        "entry": "Заходи вторым номером сразу за ним, чтобы гарантировать размен.",
        "impact": "Поддерживай его утилитами — он способен вытянуть ключевые раунды.",
        "team": "Комбинируй абилки с ним — он хорошо чувствует тайминги команды.",
    }.get(top1["key"], "Держите плотные размены и делитесь инфой по позициям.")

    return {
        "axes": axes,
        "overall": avg_score,
        "archetype": archetype,
        "archetype_desc": arch_desc,
        "strengths": strengths,
        "growth": growth,
        "scout_tags": scout_tags[:3],
        "counter_tip": counter_tip,
        "synergy_tip": synergy_tip,
    }


def compute_star_from_matches(matches: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not matches:
        return compute_skill_star(
            hs_pct=0, adr=0, kd=0, acs=0, winrate=0,
            fb_per_match=0, assists_per_match=0, deaths_per_round=1.0,
        )
    n = len(matches)
    kills = sum(int(m.get("kills") or 0) for m in matches)
    deaths = sum(int(m.get("deaths") or 0) for m in matches)
    assists = sum(int(m.get("assists") or 0) for m in matches)
    rounds = max(1, sum(int(m.get("rounds_played") or 0) for m in matches))
    score = sum(int(m.get("score") or 0) for m in matches)
    dmg = sum(int(m.get("damage_made") or 0) for m in matches)
    hs = sum(int(m.get("headshots") or 0) for m in matches)
    bs = sum(int(m.get("bodyshots") or 0) for m in matches)
    ls = sum(int(m.get("legshots") or 0) for m in matches)
    shots = hs + bs + ls
    fb = sum(int(m.get("first_bloods") or 0) for m in matches)
    wins = sum(1 for m in matches if m.get("won"))
    return compute_skill_star(
        hs_pct=round(_safe_div(hs * 100.0, shots), 1) if shots else 0.0,
        adr=round(_safe_div(dmg, rounds), 1),
        kd=round(_safe_div(kills, max(1, deaths)), 2),
        acs=round(_safe_div(score, rounds), 1),
        winrate=round(_safe_div(wins * 100.0, n), 1),
        fb_per_match=round(_safe_div(fb, n), 2),
        assists_per_match=round(_safe_div(assists, n), 2),
        deaths_per_round=round(_safe_div(deaths, rounds), 2),
    )


# ---------------------------------------------------------------------------
# Varied, Non-Repeating Post-Match Coach Feedback (35+ intro templates)
# ---------------------------------------------------------------------------

_INTROS_STOMP_WIN = [
    "Полный контроль на {map} ({score}) — на {agent} ты буквально не оставил соперникам пространства.",
    "Разгромная победа на {map}! С {acs} ACS и {kd:.2f} K/D ты диктовал темп с первых раундов.",
    "Чистейшая катка на {map} ({score}): соперник не успевал подстраиваться под твою игру на {agent}.",
    "Уверенный вынос на {map} — {kills} киллов и полный порядок по цифрам. Так держать!",
    "На {map} всё сложилось идеально ({score}): ты держал инициативу и спокойно довёл матч до победы.",
    "Отличный темп на {map}! На {agent} ты закрыл игру за {rounds} раундов без шансов для врага.",
]

_INTROS_CLOSE_WIN = [
    "Нервная, но заслуженная победа на {map} ({score}) — ты выдержал давление в концовке.",
    "Плотная рубка на {map} закончилась в вашу пользу ({score}), и твой вклад на {agent} был решающим.",
    "Вытащили тяжёлую катку на {map}! В таких матчах решают детали — разберём, что сработало лучше всего.",
    "Камбэк-характер на {map} ({score}): даже в равных раундах ты находил нужные фраги ({kills}/{deaths}).",
    "Боевая победа на {map} — счёт {score} говорит сам за себя, но пару ошибок всё же стоит подправить.",
    "Дожали соперника на {map} ({score})! Хорошая выдержка на {agent}, особенно в напряжённых раундах.",
]

_INTROS_SOLID_WIN = [
    "Уверенная победа на {map} ({score}) — грамотная игра на {agent} и достойные {acs} ACS.",
    "Добротная катка на {map}: без лишней суеты, {kills} киллов и закономерный плюс в копилку.",
    "Хорошо отыграл на {map} ({score}) — ты держал стабильный уровень всю дистанцию матча.",
    "Крепкая победа на {map}! На {agent} получилось навязать свой ритм и закрыть матч со счётом {score}.",
    "Продуктивный матч на {map}: {kd:.2f} K/D и {adr} ADR — есть чем гордиться, и есть что шлифовать.",
    "Приятная победа на {map} ({score}). База сработала отлично — глянем сильные моменты и мелкие огрехи.",
]

_INTROS_CARRY_LOSS = [
    "Матч на {map} ({score}) ушёл сопернику, но ты реально тащил ({acs} ACS, {kd:.2f} K/D) — команда чуть не дожала.",
    "Обидное поражение на {map}: по цифрам ты отыграл сильно на {agent}, но нескольких раундов не хватило.",
    "Неплохая личная игра на {map} ({kills}/{deaths}, {adr} ADR), хоть счёт {score} и не в вашу пользу.",
    "Поражение на {map} ({score}) точно не из-за тебя — ты держал высокий темп, но пара ключевых раундов ускользнула.",
    "Ты сделал больше, чем обычно требуется для победы ({acs} ACS на {agent}), однако {map} осталась за врагом.",
    "Тяжёлый исход на {map} ({score}), но форму ты держишь отличную — посмотрим, где можно было переломить ход игры.",
]

_INTROS_CLOSE_LOSS = [
    "Совсем чуть-чуть не хватило на {map} ({score}) — пара раундов в концовке перевернула бы итог.",
    "Очень близкая игра на {map}: вы шли ноздря в ноздрю, и сейчас отличный момент разобрать решающие детали.",
    "Плотный матч на {map} ({score}) — ты бился достойно на {agent}, но соперник чуть чище закрыл концовку.",
    "До победы на {map} не хватило пары разменов ({score}). Посмотрим, что сработало круто, а где потеряли темп.",
    "Боевой матч на {map} завершился {score} — обидно, но такие катки дают больше всего материала для роста.",
    "На {map} всё решили 2–3 раунда ({score}). Не расстраивайся: база на {agent} уже видна, подправим мелочи.",
]

_INTROS_TOUGH_LOSS = [
    "Непростая катка на {map} ({score}) — соперник перехватил инициативу, но именно такие матчи лучше всего учат.",
    "На {map} игра не пошла по плану ({score}): разберём без лишнего негатива, что просело и как быстро вернуться в ритм.",
    "Тяжёлый матч на {map} на {agent} ({kills}/{deaths}) — бывает у каждого. Выделим 2 конкретных пункта на следующую игру.",
    "Соперник плотно закрыл {map} ({score}), но даже тут есть полезные моменты и понятные точки роста.",
    "Не самая удачная серия на {map} ({score}) — сбрасываем тильт, фиксируем пару ошибок и идём дальше сильнее.",
    "На {map} пришлось тяжело ({score}), зато цифры чётко показывают, над чем поработать в следующей катке.",
]

_INTROS_DRAW = [
    "Боевая ничья на {map} ({score}) — вы до последнего держали темп на {agent}.",
    "Никто не уступил на {map} ({score}): равная игра, где каждая мелочь имела вес.",
]

_STRENGTH_POOLS = {
    "kd": [
        "Отличный размен по фрагам: {kd:.2f} K/D ({kills} киллов на {deaths} смертей).",
        "Уверенно перестреливал оппонентов — {kd:.2f} K/D по итогам матча.",
        "Сильная дуэльная форма: закончил карту с показателем {kd:.2f} K/D.",
    ],
    "adr": [
        "Высокий средний урон — {adr} ADR, стабильно просаживал врагов каждый раунд.",
        "Отличное давление по урону ({adr} ADR) — даже без килла ты облегчал размены команде.",
        "Мощный вклад в перестрелки: {adr} урона за раунд.",
    ],
    "acs": [
        "Высокий боевой счёт {acs} ACS — ты был среди главных двигателей матча.",
        "Стабильный импакт по всей карте: {acs} ACS на {agent}.",
        "Сильная результативность — {acs} ACS держали соперника в напряжении.",
    ],
    "hs": [
        "Чистая стрельба в голову: {hs:.1f}% HS — прицел держался на нужном уровне.",
        "Точная наводка ({hs:.1f}% хедшотов) помогала закрывать дуэли первыми пулями.",
        "Хороший контроль прицела — {hs:.1f}% попаданий в голову.",
    ],
    "fb": [
        "Классно открывал раунды: {fb} First Blood — давал команде численное преимущество.",
        "Смелая игра на первых контактах ({fb} первых убийств за матч).",
        "Задавал темп с первых секунд раунда — {fb} открывающих фрагов.",
    ],
    "assists": [
        "Полезная командная работа: {assists} ассистов помогли тиммейтам закрывать раунды.",
        "Отличная синергия с командой — {assists} результативных передач и разменов.",
    ],
    "side": [
        "Особенно сильно отыграл в {best_side} ({best_side_wr}% выигранных раундов).",
        "Твоя лучшая половина — {best_side}: там удалось забрать {best_side_wr}% раундов.",
    ],
    "multi": [
        "Яркие пиковые раунды: {multi_count} раунд(а) с мультикиллами — умеешь забирать серии.",
    ],
}

_IMPROVE_POOLS = {
    "hs": [
        "Процент хедшотов просел до {hs:.1f}% — перед выходом на угол держи прицел чуть выше (на линии головы).",
        "Точность в голову {hs:.1f}%: попробуй чаще стрелять короткими очередями по 2–3 пули вместо спрея.",
        "HS% составил {hs:.1f}% — 5 минут в полигоне на микрофликах заметно поднимут процент закрытых дуэлей.",
    ],
    "deaths": [
        "Многовато смертей ({deaths} за {rounds} р., {dpr:.2f}/раунд) — не перепикивай после первого фрага, уходи под размен.",
        "Частые размены не в твою пользу ({deaths} смертей) — старайся чаще менять позицию после контакта.",
        "Смертей больше комфортного ({dpr:.2f} за раунд): проверяй углы под утилиты, а не всухую.",
    ],
    "adr": [
        "Средний урон {adr} ADR — старайся активнее участвовать в командных выходах и дожимать раненых врагов.",
        "Урон за раунд ({adr} ADR) можно подтянуть за счёт более раннего подключения к разменам тиммейтов.",
    ],
    "fd": [
        "Было {fd} ранних смертей (First Death) — меняй тайминг пика и не выходи в один и тот же угол два раунда подряд.",
        "{fd} раза отдавал первый фраг в раунде — в таких моментах лучше собрать инфу или дождаться флешки от команды.",
    ],
    "side": [
        "Просадка в {weak_side} ({weak_side_wr}% побед) — попробуй замедлять темп и чаще играть через фейки/утилиты.",
        "В {weak_side} было сложнее ({weak_side_wr}% раундов) — пересмотри пару стартовых расстановок на {map}.",
    ],
    "fb": [
        "Ноль открывающих фрагов (0 FB) — если играешь на {agent}, ищи более выгодный тайминг на первый контакт или размен.",
    ],
    "consistency": [
        "Цифры уже ровные — следующая ступень: стабилизировать экономику и не отдавать раунды в большинстве.",
        "Грубых провалов нет — сфокусируйся на сохранении темпа в середине половины и коммуникации по ротациям.",
    ],
}


def generate_match_feedback(
    match: Dict[str, Any],
    rounds: Optional[List[Dict[str, Any]]] = None,
    used_intros: Optional[Set[Tuple[str, int]]] = None,
) -> Dict[str, Any]:
    """Generate vivid, varied, non-repeating Russian post-match verdict with strengths and tips."""
    mid = str(match.get("match_id") or "m0")
    map_name = str(match.get("map_name") or "карте")
    agent = str(match.get("agent") or "агенте")
    won = bool(match.get("won"))
    draw = bool(match.get("draw"))
    sa = int(match.get("score_ally") or 0)
    se = int(match.get("score_enemy") or 0)
    rounds_n = max(1, int(match.get("rounds_played") or (sa + se) or 1))
    kills = int(match.get("kills") or 0)
    deaths = int(match.get("deaths") or 0)
    assists = int(match.get("assists") or 0)
    kd = round(_safe_div(kills, max(1, deaths)), 2)
    acs = round(_safe_div(int(match.get("score") or 0), rounds_n))
    adr = round(_safe_div(int(match.get("damage_made") or 0), rounds_n))
    hs = int(match.get("headshots") or 0)
    shots = hs + int(match.get("bodyshots") or 0) + int(match.get("legshots") or 0)
    hs_pct = round(_safe_div(hs * 100.0, shots), 1) if shots else 0.0
    fb = int(match.get("first_bloods") or 0)
    dpr = round(_safe_div(deaths, rounds_n), 2)

    atk_w = int(match.get("attack_rounds_won") or 0)
    atk_p = int(match.get("attack_rounds_played") or 0)
    def_w = int(match.get("defense_rounds_won") or 0)
    def_p = int(match.get("defense_rounds_played") or 0)
    atk_wr = round(_safe_div(atk_w * 100.0, atk_p)) if atk_p >= 3 else None
    def_wr = round(_safe_div(def_w * 100.0, def_p)) if def_p >= 3 else None

    fd_count = 0
    multi_count = 0
    if rounds:
        fd_count = sum(1 for r in rounds if r.get("fd"))
        multi_count = sum(1 for r in rounds if int(r.get("kills") or 0) >= 2)

    diff = abs(sa - se)
    if draw:
        bucket, pool, tone = "draw", _INTROS_DRAW, "neutral"
    elif won and diff >= 6:
        bucket, pool, tone = "stomp_win", _INTROS_STOMP_WIN, "win"
    elif won and diff <= 3:
        bucket, pool, tone = "close_win", _INTROS_CLOSE_WIN, "win"
    elif won:
        bucket, pool, tone = "solid_win", _INTROS_SOLID_WIN, "win"
    elif kd >= 1.15 or acs >= 225:
        bucket, pool, tone = "carry_loss", _INTROS_CARRY_LOSS, "mixed"
    elif diff <= 3:
        bucket, pool, tone = "close_loss", _INTROS_CLOSE_LOSS, "loss"
    else:
        bucket, pool, tone = "tough_loss", _INTROS_TOUGH_LOSS, "loss"

    avoid_idx = {idx for b, idx in (used_intros or set()) if b == bucket}
    intro_tpl, picked_idx = _pick(pool, mid, f"intro:{bucket}", avoid=avoid_idx)
    if used_intros is not None and picked_idx >= 0:
        used_intros.add((bucket, picked_idx))

    fmt = {
        "map": map_name,
        "agent": agent,
        "score": f"{sa}:{se}",
        "kills": kills,
        "deaths": deaths,
        "assists": assists,
        "kd": kd,
        "acs": acs,
        "adr": adr,
        "hs": hs_pct,
        "fb": fb,
        "fd": fd_count,
        "rounds": rounds_n,
        "dpr": dpr,
        "multi_count": multi_count,
    }

    best_side = weak_side = ""
    best_side_wr = weak_side_wr = 0
    if atk_wr is not None and def_wr is not None:
        if atk_wr >= def_wr:
            best_side, best_side_wr = "атаке", atk_wr
            weak_side, weak_side_wr = "защите", def_wr
        else:
            best_side, best_side_wr = "защите", def_wr
            weak_side, weak_side_wr = "атаке", atk_wr
    fmt.update({
        "best_side": best_side, "best_side_wr": best_side_wr,
        "weak_side": weak_side, "weak_side_wr": weak_side_wr,
    })

    verdict = intro_tpl.format(**fmt)

    # Strengths (2-3 concrete points)
    strengths: List[str] = []
    if kd >= 1.25:
        strengths.append(_pick(_STRENGTH_POOLS["kd"], mid, "s_kd")[0].format(**fmt))
    if adr >= 155:
        strengths.append(_pick(_STRENGTH_POOLS["adr"], mid, "s_adr")[0].format(**fmt))
    if acs >= 225:
        strengths.append(_pick(_STRENGTH_POOLS["acs"], mid, "s_acs")[0].format(**fmt))
    if hs_pct >= 18.0:
        strengths.append(_pick(_STRENGTH_POOLS["hs"], mid, "s_hs")[0].format(**fmt))
    if fb >= 2:
        strengths.append(_pick(_STRENGTH_POOLS["fb"], mid, "s_fb")[0].format(**fmt))
    if assists >= 6:
        strengths.append(_pick(_STRENGTH_POOLS["assists"], mid, "s_ast")[0].format(**fmt))
    if multi_count >= 2:
        strengths.append(_pick(_STRENGTH_POOLS["multi"], mid, "s_multi")[0].format(**fmt))
    if best_side and best_side_wr >= 58:
        strengths.append(_pick(_STRENGTH_POOLS["side"], mid, "s_side")[0].format(**fmt))

    if len(strengths) < 2:
        # Always highlight something real from the match
        if kd >= 0.95 and not any("K/D" in s for s in strengths):
            strengths.append(f"Держал ровный размен ({kills}/{deaths}, {kd:.2f} K/D) на {agent}.")
        if adr >= 115 and len(strengths) < 2:
            strengths.append(f"Стабильно наносил урон по ходу карты ({adr} ADR).")
        if assists >= 3 and len(strengths) < 2:
            strengths.append(f"Подключался к командным разменам ({assists} ассистов).")
        if len(strengths) < 2:
            strengths.append(f"Доиграл полную дистанцию ({rounds_n} раундов) с {acs} ACS — полезная практика на {map_name}.")

    # Improvements / mistakes (2-3 concrete points)
    improvements: List[str] = []
    if fd_count >= 3:
        improvements.append(_pick(_IMPROVE_POOLS["fd"], mid, "i_fd")[0].format(**fmt))
    if hs_pct < 16.0 and shots >= 15:
        improvements.append(_pick(_IMPROVE_POOLS["hs"], mid, "i_hs")[0].format(**fmt))
    if dpr >= 0.78:
        improvements.append(_pick(_IMPROVE_POOLS["deaths"], mid, "i_deaths")[0].format(**fmt))
    if adr < 135:
        improvements.append(_pick(_IMPROVE_POOLS["adr"], mid, "i_adr")[0].format(**fmt))
    if weak_side and weak_side_wr <= 42:
        improvements.append(_pick(_IMPROVE_POOLS["side"], mid, "i_side")[0].format(**fmt))
    if fb == 0 and rounds_n >= 12:
        improvements.append(_pick(_IMPROVE_POOLS["fb"], mid, "i_fb")[0].format(**fmt))

    if len(improvements) < 2:
        improvements.append(_pick(_IMPROVE_POOLS["consistency"], mid, "i_cons")[0].format(**fmt))
        if len(improvements) < 2 and hs_pct < 24.0:
            improvements.append(_pick(_IMPROVE_POOLS["hs"], mid, "i_hs2")[0].format(**fmt))

    badge_map = {
        "stomp_win": "ДОМИНАЦИЯ",
        "close_win": "ВОЛЕВАЯ ПОБЕДА",
        "solid_win": "УВЕРЕННАЯ ИГРА",
        "carry_loss": "СИЛЬНАЯ ЛИЧНАЯ ИГРА",
        "close_loss": "ПЛОТНАЯ КОНЦОВКА",
        "tough_loss": "РАЗБОР ОШИБОК",
        "draw": "РАВНАЯ БИТВА",
    }

    return {
        "match_id": mid,
        "tone": tone,
        "bucket": bucket,
        "badge": badge_map.get(bucket, "РАЗБОР"),
        "verdict": verdict,
        "strengths": strengths[:3],
        "improvements": improvements[:3],
    }


# ---------------------------------------------------------------------------
# Round-by-Round Review & Highlights
# ---------------------------------------------------------------------------

def build_fallback_rounds(match: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Build a clean, deterministic round strip for pre-migration matches without raw roundResults."""
    sa = int(match.get("score_ally") or 0)
    se = int(match.get("score_enemy") or 0)
    total = max(1, int(match.get("rounds_played") or (sa + se) or 1))
    atk_p = int(match.get("attack_rounds_played") or min(12, total))
    atk_w = int(match.get("attack_rounds_won") or min(sa, atk_p))
    def_p = max(0, total - atk_p)
    def_w = max(0, sa - atk_w)

    kills_left = int(match.get("kills") or 0)
    deaths_left = int(match.get("deaths") or 0)
    fb_left = int(match.get("first_bloods") or 0)
    avg_dmg = round(_safe_div(int(match.get("damage_made") or 0), total))
    weapons = match.get("weapons") if isinstance(match.get("weapons"), list) else []
    main_weapon = str(weapons[0].get("name")) if weapons and isinstance(weapons[0], dict) else "Vandal"

    h = int(hashlib.sha256(str(match.get("match_id") or "r").encode("utf-8")).hexdigest()[:8], 16)
    rounds: List[Dict[str, Any]] = []
    for i in range(total):
        in_first = i < atk_p
        side = "attack" if in_first else "defense"
        half_i = i if in_first else (i - atk_p)
        half_len = max(1, atk_p if in_first else def_p)
        half_wins = atk_w if in_first else def_w
        # Distribute wins smoothly across the half
        won_r = ((half_i * half_wins) // half_len) < (((half_i + 1) * half_wins) // half_len) if half_wins > 0 else False
        rk = 0
        if kills_left > 0:
            rem = total - i
            want = 2 if (won_r and kills_left > rem and (h + i) % 3 == 0) else (1 if kills_left >= rem or (won_r and (h + i) % 2 == 0) else 0)
            rk = min(kills_left, want)
            kills_left -= rk
        rd = 0
        if deaths_left > 0:
            rem = total - i
            if (not won_r) or deaths_left >= rem:
                rd = 1
                deaths_left -= 1
        rfb = False
        if fb_left > 0 and rk > 0 and (won_r or fb_left >= (total - i)):
            rfb = True
            fb_left -= 1
        multi = {2: "2K", 3: "3K", 4: "4K"}.get(rk, "ACE" if rk >= 5 else "")
        res_code = "kills" if (i + h) % 3 != 0 else ("bomb" if side == "attack" else "defuse")
        rounds.append({
            "round_num": i + 1,
            "won": won_r,
            "side": side,
            "result_code": res_code,
            "kills": rk,
            "deaths": rd,
            "assists": 0,
            "damage": max(0, avg_dmg + (rk * 65 - 50)),
            "weapon": "Classic" if i in (0, 12) else main_weapon,
            "fb": rfb,
            "fd": (rd == 1 and not won_r and rk == 0 and (i + h) % 4 == 0),
            "multi": multi,
            "economy": 800 if i in (0, 12) else (3900 if won_r else 2600),
            "events": [],
            "estimated": True,
        })
    return rounds


def analyze_match_rounds(match: Dict[str, Any], rounds: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Extract highlights, mistakes, loss streaks, and per-round tactical tips."""
    best_rounds: List[Dict[str, Any]] = []
    mistakes: List[Dict[str, Any]] = []
    loss_streaks: List[Tuple[int, int]] = []
    cur_start: Optional[int] = None
    cur_len = 0

    for r in rounds:
        rnum = int(r.get("round_num") or 0)
        rk = int(r.get("kills") or 0)
        rd = int(r.get("deaths") or 0)
        dmg = int(r.get("damage") or 0)
        won = bool(r.get("won"))
        fb = bool(r.get("fb"))
        fd = bool(r.get("fd"))
        multi = str(r.get("multi") or "")

        # Per-round short tip
        if rk >= 3:
            r["tip"] = f"Топ-раунд ({multi}): отлично наказал выходы и переломил экономику."
        elif fb and won:
            r["tip"] = "Удачный First Blood — команда получила преимущество 5v4 и забрала раунд."
        elif fd and not won:
            r["tip"] = "Ранняя смерть (First Death) оставила команду 4v5 — в таких раундах лучше играть пассивнее или просить флеш."
        elif rd == 1 and rk == 0 and dmg < 50 and not won:
            r["tip"] = "Сухая смерть почти без урона — стоит проверить угол через утилиту или сменить тайминг."
        elif won and rk >= 2:
            r["tip"] = "Сильный мультикилл — уверенный контроль позиции."
        elif won:
            r["tip"] = "Грамотный раунд в копилку команды."
        else:
            r["tip"] = "Проигранный раунд — проверь размены и контроль фланга на этом отрезке."

        if rk >= 2 or (fb and won and dmg >= 140):
            best_rounds.append({
                "round_num": rnum,
                "label": f"Раунд {rnum}: {multi or ('FB' if fb else f'{rk}K')} • {dmg} урона ({r.get('weapon') or '—'})",
                "tag": multi or ("FB" if fb else "IMPACT"),
            })
        if fd and not won:
            mistakes.append({
                "round_num": rnum,
                "label": f"Раунд {rnum}: ранняя смерть (First Death) без размена",
                "tag": "FD",
            })
        elif rd == 1 and rk == 0 and dmg < 45 and not won:
            mistakes.append({
                "round_num": rnum,
                "label": f"Раунд {rnum}: потеря без урона ({dmg} dmg) — проверь позиционку",
                "tag": "NO DMG",
            })

        if not won:
            if cur_start is None:
                cur_start = rnum
            cur_len += 1
        else:
            if cur_len >= 3 and cur_start is not None:
                loss_streaks.append((cur_start, rnum - 1))
            cur_start = None
            cur_len = 0
    if cur_len >= 3 and cur_start is not None and rounds:
        loss_streaks.append((cur_start, int(rounds[-1].get("round_num") or cur_start)))

    for s0, s1 in loss_streaks:
        mistakes.append({
            "round_num": s0,
            "label": f"Раунды {s0}–{s1}: серия из {s1 - s0 + 1} поражений подряд — стоит взять тайм-аут или сменить темп",
            "tag": "СЕРИЯ",
        })

    return {
        "best_rounds": best_rounds[:5],
        "mistakes": mistakes[:5],
        "loss_streaks": [{"from": a, "to": b, "length": b - a + 1} for a, b in loss_streaks],
        "estimated": bool(rounds and rounds[0].get("estimated")),
    }
