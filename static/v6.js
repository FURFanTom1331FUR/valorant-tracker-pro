(function () {
  "use strict";
  const esc = (s) => String(s ?? "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");

  function fmtPlaytime(sec, hoursFallback) {
    if (sec == null || sec === "") {
      const h = Number(hoursFallback || 0);
      if (h > 0 && h < 1) return Math.max(1, Math.round(h * 60)) + " м";
      return h + " ч";
    }
    sec = Math.max(0, Math.floor(Number(sec) || 0));
    if (sec < 3600) {
      const m = Math.floor(sec / 60);
      if (m <= 0) return sec > 0 ? sec + " с" : "0 м";
      return m + " м";
    }
    const h = Math.round((sec / 3600) * 10) / 10;
    return h + " ч";
  }

  function fmtTimecode(sec) {
    sec = Math.max(0, Math.floor(Number(sec || 0)));
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
  }
  async function apiDelete(url) {
    const r = await fetch(url, { method: "DELETE" });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || ("Ошибка HTTP " + r.status));
    return data;
  }

  // 1. 6-axis animated SVG Skill Star (Radar Chart)
  function renderSkillStar(star, opts) {
    opts = opts || {};
    if (!star || !Array.isArray(star.axes) || !star.axes.length) {
      return '<div class="empty-state">Нет данных для звезды сильных сторон.</div>';
    }
    const size = opts.size || 300;
    const cx = size / 2;
    const cy = size / 2;
    const rMax = size * (opts.compact ? 0.28 : 0.30);
    const labelR = rMax + (opts.compact ? 25 : 32);
    const axes = star.axes;
    const n = axes.length;
    const strokeCol = opts.tone === "teal" ? "#17E6B0" : "#FF4655";
    const fillId = "starGrad_" + Math.random().toString(36).slice(2, 8);
    const pt = (i, frac) => {
      const ang = -Math.PI / 2 + (i * 2 * Math.PI) / n;
      return [cx + Math.cos(ang) * rMax * frac, cy + Math.sin(ang) * rMax * frac];
    };
    const rings = [0.25, 0.5, 0.75, 1].map((f) => {
      const pts = axes.map((_, i) => pt(i, f).map((v) => v.toFixed(1)).join(",")).join(" ");
      return '<polygon class="star-grid" points="' + pts + '" fill="none" stroke="rgba(236,232,225,' + (f === 1 ? 0.24 : 0.10) + ')" stroke-width="1"/>';
    }).join("");
    const spokes = axes.map((_, i) => {
      const p = pt(i, 1);
      return '<line x1="' + cx + '" y1="' + cy + '" x2="' + p[0].toFixed(1) + '" y2="' + p[1].toFixed(1) + '" stroke="rgba(236,232,225,0.12)" stroke-width="1"/>';
    }).join("");
    const polyPts = axes.map((a, i) => pt(i, Math.max(0.12, Number(a.score || 0) / 100)).map((v) => v.toFixed(1)).join(",")).join(" ");
    const verts = axes.map((a, i) => {
      const p = pt(i, Math.max(0.12, Number(a.score || 0) / 100));
      return '<g class="star-vertex" style="--vi:' + i + '">' +
        '<title>' + esc(a.label) + ": " + a.score + "/100 (" + esc(a.hint || "") + ')</title>' +
        '<circle class="star-v-halo" cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="8" fill="' + strokeCol + '" opacity="0.22"/>' +
        '<circle class="star-v-dot" cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="4" fill="' + strokeCol + '" stroke="#0F1923" stroke-width="1.8"/>' +
        '</g>';
    }).join("");
    const labels = axes.map((a, i) => {
      const ang = -Math.PI / 2 + (i * 2 * Math.PI) / n;
      const lx = cx + Math.cos(ang) * labelR;
      const ly = cy + Math.sin(ang) * labelR;
      const anchor = Math.abs(Math.cos(ang)) < 0.25 ? "middle" : (Math.cos(ang) > 0 ? "start" : "end");
      return '<g class="star-lbl-g">' +
        '<text x="' + lx.toFixed(1) + '" y="' + (ly - 2).toFixed(1) + '" text-anchor="' + anchor + '" fill="#ECE8E1" font-size="' + (opts.compact ? 9.5 : 10.5) + '" font-weight="800" letter-spacing="0.06em">' + esc(a.short || a.label) + '</text>' +
        '<text x="' + lx.toFixed(1) + '" y="' + (ly + 11).toFixed(1) + '" text-anchor="' + anchor + '" fill="' + strokeCol + '" font-size="' + (opts.compact ? 10 : 11) + '" font-weight="800">' + a.score + '</text>' +
        '</g>';
    }).join("");
    return '<div class="skill-star-wrap ' + (opts.compact ? "is-compact" : "") + '">' +
      '<svg viewBox="0 0 ' + size + " " + size + '" width="' + size + '" height="' + size + '" class="skill-star-svg" role="img" aria-label="Звезда сильных сторон">' +
      '<defs><radialGradient id="' + fillId + '" cx="50%" cy="50%" r="55%"><stop offset="0%" stop-color="' + strokeCol + '" stop-opacity="0.48"/><stop offset="100%" stop-color="' + strokeCol + '" stop-opacity="0.14"/></radialGradient></defs>' +
      rings + spokes +
      '<polygon class="star-poly" points="' + polyPts + '" fill="url(#' + fillId + ')" stroke="' + strokeCol + '" stroke-width="2.2" stroke-linejoin="round"/>' +
      verts + labels + '</svg></div>';
  }

  // 2. Post-match Coach Feedback Card
  function renderCoachCard(fb, matchId, compact) {
    if (!fb || !fb.verdict) return "";
    const toneCls = fb.tone === "win" ? "coach-win" : (fb.tone === "mixed" ? "coach-mixed" : (fb.tone === "loss" ? "coach-loss" : "coach-neutral"));
    const strHtml = (fb.strengths || []).map((s) => '<li><span class="coach-dot pos">▲</span><span>' + esc(s) + '</span></li>').join("");
    const impHtml = (fb.improvements || []).map((s) => '<li><span class="coach-dot neg">◆</span><span>' + esc(s) + '</span></li>').join("");
    const btnHtml = (matchId && compact)
      ? '<button class="btn btn-secondary btn-sm btn-open-review" data-review-id="' + esc(matchId) + '">Разобрать матч →</button>'
      : "";
    return '<div class="coach-card ' + toneCls + (compact ? " coach-compact" : "") + '">' +
      '<div class="coach-head"><div class="coach-head-left"><span class="coach-badge">' + esc(fb.badge || "РАЗБОР") + '</span><span class="coach-title">Фидбек после катки</span></div>' + btnHtml + '</div>' +
      '<div class="coach-verdict">' + esc(fb.verdict) + '</div>' +
      '<div class="coach-cols">' +
        '<div class="coach-col"><div class="coach-col-title pos">Лучшие стороны</div><ul class="coach-list">' + strHtml + '</ul></div>' +
        '<div class="coach-col"><div class="coach-col-title neg">Над чем поработать</div><ul class="coach-list">' + impHtml + '</ul></div>' +
      '</div></div>';
  }

  // 3. My Profile Tab
  function renderProfile(root, p, helpers) {
    if (!root || !p) return;
    const ov = p.overview || {};
    const mmr = p.mmr || {};
    const s = p.settings || {};
    const star = p.skill_star || {};
    const ts = p.tracker_score || { total: 0, tier: "—" };
    const displayName = p.is_demo ? "DemoPlayer#EUW" : (s.riot_id || "Профиль не подключён");
    const rrVal = Math.max(0, Math.min(100, Number(mmr.ranking_in_tier || 0)));

    const agentsHtml = (p.top_agents || []).map((a) =>
      '<div class="prof-agent-card">' +
        (a.icon ? '<img class="prof-agent-img" src="' + esc(a.icon) + '" alt="' + esc(a.agent) + '"/>' : "") +
        '<div class="prof-agent-info">' +
          '<div class="prof-agent-name">' + esc(a.agent) + '</div>' +
          '<div class="card-sub">' + a.matches + ' матчей • ' + a.winrate + '% побед</div>' +
          '<div class="prof-agent-stats"><span>K/D <strong>' + a.kd + '</strong></span><span>ACS <strong>' + a.acs + '</strong></span><span>HS <strong>' + a.hs_pct + '%</strong></span></div>' +
        '</div></div>'
    ).join("") || '<div class="empty-state">Сыграйте матчи, чтобы увидеть мейн-агентов.</div>';

    const weaponsHtml = (p.top_weapons || []).map((w) =>
      '<div class="prof-weapon-card">' +
        '<div class="prof-weapon-art">' + (w.icon ? '<img src="' + esc(w.icon) + '" alt="' + esc(w.name) + '"/>' : "") + '</div>' +
        '<div class="prof-weapon-meta"><strong>' + esc(w.name) + '</strong><span class="card-sub">' + w.kills + ' киллов • ' + w.hs_pct + '% HS</span></div>' +
      '</div>'
    ).join("") || '<div class="empty-state">Нет данных по оружию.</div>';

    const mapsHtml = (p.top_maps || []).map((m) => {
      const bg = m.splash ? ' style="background-image:linear-gradient(90deg,rgba(11,19,27,0.92),rgba(11,19,27,0.58)),url(\'' + esc(m.splash) + '\')"' : "";
      return '<div class="prof-map-card"' + bg + '><div><div class="prof-map-name">' + esc(m.map) + '</div><div class="card-sub">' + m.matches + ' матчей • K/D ' + m.kd + '</div></div><div class="prof-map-wr ' + (m.winrate >= 50 ? "pos" : "neg") + '">' + m.winrate + '%</div></div>';
    }).join("") || '<div class="empty-state">Нет данных по картам.</div>';

    const strList = (star.strengths || []).map((x) => '<li><span class="coach-dot pos">▲</span><span>' + esc(x) + '</span></li>').join("");
    const groList = (star.growth || []).map((x) => '<li><span class="coach-dot neg">◆</span><span>' + esc(x) + '</span></li>').join("");
    const axesBars = (star.axes || []).map((a) =>
      '<div class="axis-row"><div class="axis-head"><span>' + esc(a.label) + ' <span class="card-sub">(' + esc(a.hint) + ')</span></span><strong>' + a.score + ' / 100</strong></div><div class="axis-bar"><div class="axis-fill" style="width:' + a.score + '%"></div></div></div>'
    ).join("");

    root.innerHTML =
      '<div class="card card-profile prof-hero-card"><div class="profile-hero">' +
        helpers.rankBadgeHtml(mmr, rrVal) +
        '<div class="profile-info">' +
          '<div class="profile-name-row"><div class="profile-name">' + esc(displayName) + '</div><span class="tag-pill">' + esc((s.region || "eu").toUpperCase()) + '</span><span class="arch-pill">' + esc(star.archetype || "Боец") + '</span></div>' +
          '<div class="prof-quick-grid">' +
            '<div class="prof-q-stat"><span>Ранг</span><strong>' + esc(mmr.current_tier_patched || "Без ранга") + '</strong></div>' +
            '<div class="prof-q-stat"><span>Пиковый ранг</span><strong class="gold">' + esc(mmr.peak_tier_patched || "—") + '</strong></div>' +
            '<div class="prof-q-stat"><span>Матчей</span><strong>' + (ov.total_matches || 0) + '</strong></div>' +
            '<div class="prof-q-stat"><span>Винрейт</span><strong class="' + ((ov.winrate || 0) >= 50 ? "pos" : "neg") + '">' + (ov.winrate || 0) + '%</strong></div>' +
            '<div class="prof-q-stat"><span>Часы в матчах</span><strong>' + fmtPlaytime(ov.match_sec, ov.hours_matches != null ? ov.hours_matches : ov.total_hours) + '</strong></div>' +
            '<div class="prof-q-stat"><span>Таймер сессий</span><strong>' + fmtPlaytime(ov.session_sec, ov.hours_sessions) + '</strong></div>' +
            '<div class="prof-q-stat"><span>K/D • ACS</span><strong>' + (ov.kd || 0) + ' • ' + (ov.acs || 0) + '</strong></div>' +
            '<div class="prof-q-stat"><span>Уровень аккаунта</span><strong>' + ((s && s.account_level) || 0) + '</strong></div>' +
            '<div class="prof-q-stat"><span>Tracker Score</span><strong class="pos">' + (ts.total || 0) + ' / 1000</strong></div>' +
          '</div></div></div></div>' +
      '<div class="prof-star-grid section-gap">' +
        '<div class="card prof-star-card"><div class="card-header"><div><div class="card-title">Звезда сильных сторон</div><div class="card-sub">6 ключевых осей твоей игры (0–100)</div></div><span class="tag-pill">Индекс: ' + (star.overall || 0) + '</span></div>' + renderSkillStar(star, { size: 320, tone: "red" }) + '</div>' +
        '<div class="card prof-arch-card"><div class="card-header"><div><div class="card-title">Твой стиль: ' + esc(star.archetype || "—") + '</div><div class="card-sub">' + esc(star.archetype_desc || "") + '</div></div></div>' +
          '<div class="prof-trait-block"><div class="coach-col-title pos">Главные сильные стороны</div><ul class="coach-list">' + strList + '</ul></div>' +
          '<div class="prof-trait-block"><div class="coach-col-title neg">Зоны роста</div><ul class="coach-list">' + groList + '</ul></div>' +
          '<div class="prof-axes-bars">' + axesBars + '</div></div>' +
      '</div>' +
      '<div class="card section-gap"><div class="card-header"><div><div class="card-title">На ком чаще всего играю</div><div class="card-sub">Топ любимых агентов по количеству матчей</div></div></div><div class="prof-agents-grid">' + agentsHtml + '</div></div>' +
      '<div class="prof-bottom-grid section-gap"><div class="card"><div class="card-header"><div class="card-title">Любимое оружие</div></div><div class="prof-weapons-list">' + weaponsHtml + '</div></div><div class="card"><div class="card-header"><div class="card-title">Лучшие карты</div></div><div class="prof-maps-list">' + mapsHtml + '</div></div></div>';
  }

  // 4. Compact Player Scout Popup
  async function openPlayerScout(key, helpers) {
    if (!key) return;
    const modal = document.querySelector("#scout-modal");
    const head = document.querySelector("#scout-head-left");
    const body = document.querySelector("#scout-body");
    head.innerHTML = '<div class="scout-name">Загрузка профиля игрока...</div>';
    body.innerHTML = '<div class="empty-state">Собираем статистику и звезду сильных сторон...</div>';
    modal.classList.remove("hidden");
    try {
      const p = await helpers.apiGet("/api/player/" + encodeURIComponent(key));
      const relCls = p.relation === "Враг" ? "rel-enemy" : (p.relation === "Вы" ? "rel-me" : "rel-ally");
      const star = p.skill_star || {};
      const sum = p.summary || {};
      const tone = p.relation === "Враг" ? "red" : "teal";
      head.innerHTML =
        '<img class="scout-rank-img" src="' + esc(p.rank_icon || "/assets/ranks/unranked.svg") + '" alt="' + esc(p.tier_patched || "") + '"/>' +
        '<div><div class="scout-name-row"><span class="scout-name">' + esc(p.name) + '</span>' +
        (p.tag ? '<span class="scout-tag">#' + esc(p.tag) + '</span>' : "") +
        '<span class="scout-rel-pill ' + relCls + '">' + esc(p.relation) + '</span></div>' +
        '<div class="scout-sub">' + esc(p.tier_patched || "Без ранга") + ' • <strong class="scout-arch">' + esc(star.archetype || "") + '</strong></div></div>';
      const tagsHtml = (star.scout_tags || []).map((t) => '<span class="scout-trait-tag">' + esc(t) + '</span>').join("");
      const agentsHtml = (p.top_agents || []).map((a) =>
        '<div class="scout-agent-pill">' + (a.icon ? '<img src="' + esc(a.icon) + '" alt="' + esc(a.agent) + '"/>' : "") +
        '<div><div class="scout-ag-name">' + esc(a.agent) + '</div><div class="scout-ag-meta">' + a.matches + ' м. • K/D ' + a.kd + ' • ' + a.acs + ' ACS</div></div></div>'
      ).join("") || '<span class="card-sub">Нет данных</span>';
      body.innerHTML =
        '<div class="scout-kpis">' +
          '<div class="scout-kpi"><span>K/D</span><strong>' + sum.kd + '</strong></div>' +
          '<div class="scout-kpi"><span>ACS</span><strong>' + sum.acs + '</strong></div>' +
          '<div class="scout-kpi"><span>ADR</span><strong>' + sum.adr + '</strong></div>' +
          '<div class="scout-kpi"><span>HS%</span><strong>' + sum.hs_pct + '%</strong></div>' +
          '<div class="scout-kpi"><span>Матчей</span><strong>' + sum.matches + '</strong></div>' +
        '</div>' +
        '<div class="scout-main-grid">' +
          '<div class="scout-star-box">' + renderSkillStar(star, { size: 224, compact: true, tone: tone }) + '</div>' +
          '<div class="scout-details"><div class="scout-sec-title">Сильные стороны</div><div class="scout-tags-wrap">' + tagsHtml + '</div>' +
          '<div class="scout-sec-title" style="margin-top:10px">' + (p.relation === "Враг" ? "Как играть против него" : "Чем полезен команде") + '</div>' +
          '<div class="scout-tip-box">' + esc(p.tactical_tip || "") + '</div></div>' +
        '</div>' +
        '<div class="scout-sec-title" style="margin-top:10px">На ком любит играть</div><div class="scout-agents-row">' + agentsHtml + '</div>';
    } catch (err) {
      body.innerHTML = '<div class="empty-state">' + esc(err.message) + '</div>';
    }
  }

  // 5. Match Review & Demos Tab
  function renderReview(root, state, helpers) {
    const rev = state.reviewData;
    const allMatches = (state.matchesData && state.matchesData.matches) || [];
    if (!root || !rev) return;
    const m = rev.match || {};
    const rounds = rev.rounds || [];
    const analysis = rev.analysis || {};
    const notes = rev.demo_notes || [];
    const selRound = rounds.find((r) => r.round_num === state.selectedRound) || rounds[0] || null;
    const optsHtml = allMatches.map((x) => {
      const res = x.draw ? "Ничья" : (x.won ? "Победа" : "Поражение");
      return '<option value="' + esc(x.match_id) + '"' + (x.match_id === m.match_id ? " selected" : "") + '>' + esc(x.map_name) + " • " + esc(x.agent) + " • " + x.score_ally + ":" + x.score_enemy + " (" + res + ") • " + helpers.fmtDate(x.started_iso || x.started_at) + '</option>';
    }).join("");
    const resIcon = { kills: "⚔", bomb: "✦", defuse: "◈", time: "⏱" };
    const stripHtml = rounds.map((r, idx) => {
      const halfDiv = idx === 12 ? '<div class="round-half-div" title="Смена сторон">12</div>' : "";
      const active = selRound && selRound.round_num === r.round_num ? " active" : "";
      const badges = [
        r.multi ? '<span class="rt-badge rt-multi">' + esc(r.multi) + '</span>' : "",
        r.fb ? '<span class="rt-badge rt-fb">FB</span>' : "",
        r.fd ? '<span class="rt-badge rt-fd">FD</span>' : "",
      ].filter(Boolean).join("");
      const pips = Array.from({ length: Math.min(5, Number(r.kills || 0)) }).map(() => '<i class="rt-pip"></i>').join("");
      return halfDiv + '<button class="round-tile ' + (r.won ? "rt-win" : "rt-loss") + active + '" data-rnum="' + r.round_num + '">' +
        '<span class="rt-num">' + r.round_num + '</span>' +
        '<span class="rt-ic">' + (resIcon[r.result_code] || "⚔") + '</span>' +
        '<span class="rt-pips">' + (pips || "&nbsp;") + '</span>' +
        '<span class="rt-badges">' + badges + '</span></button>';
    }).join("");
    let roundDetailHtml = "";
    if (selRound) {
      const evHtml = (selRound.events && selRound.events.length)
        ? '<div class="ri-events">' + selRound.events.map((ev) =>
            '<div class="ri-ev ' + (ev.type === "kill" ? "ev-kill" : "ev-death") + '"><span class="ri-ev-t">' + ev.time_sec + 's</span><span>' + (ev.type === "kill" ? "Убийство: " : "Смерть от: ") + '<strong>' + esc(ev.target) + '</strong> ' + (ev.agent ? "(" + esc(ev.agent) + ")" : "") + " • " + esc(ev.weapon || "") + '</span></div>'
          ).join("") + '</div>'
        : "";
      roundDetailHtml = '<div class="round-inspector">' +
        '<div class="ri-head"><div class="ri-title">Раунд ' + selRound.round_num + ' • <span class="' + (selRound.won ? "pos" : "neg") + '">' + (selRound.won ? "ПОБЕДА" : "ПОРАЖЕНИЕ") + '</span></div>' +
        '<div class="ri-meta">' + (selRound.side === "attack" ? "Атака" : "Защита") + ' • Оружие: <strong>' + esc(selRound.weapon || "—") + '</strong> • Экономика: <strong>' + (selRound.economy || 0) + ' ¤</strong></div></div>' +
        '<div class="ri-stats"><span>Киллы: <strong>' + selRound.kills + '</strong></span><span>Смерти: <strong>' + selRound.deaths + '</strong></span><span>Ассисты: <strong>' + (selRound.assists || 0) + '</strong></span><span>Урон: <strong>' + selRound.damage + '</strong></span>' +
        (selRound.fb ? '<span class="rt-badge rt-fb">First Blood</span>' : "") +
        (selRound.fd ? '<span class="rt-badge rt-fd">First Death</span>' : "") +
        (selRound.multi ? '<span class="rt-badge rt-multi">' + esc(selRound.multi) + '</span>' : "") +
        '</div>' + evHtml + '<div class="ri-tip">' + esc(selRound.tip || "") + '</div></div>';
    }
    const bestHtml = (analysis.best_rounds || []).map((b) =>
      '<button class="moment-item moment-good" data-jump-round="' + b.round_num + '"><span class="moment-tag pos">' + esc(b.tag) + '</span><span>' + esc(b.label) + '</span></button>'
    ).join("") || '<div class="card-sub">Ярких пиковых раундов пока не выделено.</div>';
    const mistHtml = (analysis.mistakes || []).map((b) =>
      '<button class="moment-item moment-bad" data-jump-round="' + b.round_num + '"><span class="moment-tag neg">' + esc(b.tag) + '</span><span>' + esc(b.label) + '</span></button>'
    ).join("") || '<div class="card-sub">Критических провалов по раундам не найдено — ровная катка!</div>';
    const tagLabels = { error: "Ошибка", highlight: "Хайлайт", position: "Позиция", timing: "Тайминг", utility: "Утилита", moment: "Момент" };
    const notesHtml = notes.map((nt) =>
      '<div class="demo-note-row"><button class="demo-note-ts" data-seek="' + nt.timestamp_sec + '" title="Перемотать видео к таймкоду">▶ ' + fmtTimecode(nt.timestamp_sec) + '</button>' +
      '<span class="demo-note-tag tag-' + esc(nt.tag) + '">' + esc(tagLabels[nt.tag] || nt.tag) + '</span>' +
      '<span class="demo-note-text">' + esc(nt.text) + '</span>' +
      '<button class="demo-note-del" data-del-note="' + nt.id + '" title="Удалить">✕</button></div>'
    ).join("") || '<div class="card-sub">Заметок к этому матчу пока нет. Выбери видео или введи таймкод и добавь заметку.</div>';

    const videoBlock = state.demoVideoUrl
      ? '<video id="demo-video-el" class="demo-video" controls src="' + state.demoVideoUrl + '"></video><div class="card-sub" style="margin-top:6px">Файл: ' + esc(state.demoVideoName) + '</div>'
      : '<div class="demo-video-placeholder"><div class="demo-ph-title">Локальный плеер демки</div><div class="card-sub">Нажмите «Выбрать видеофайл» выше, чтобы открыть запись OBS / GeForce Experience / Outplayed.<br/>Клик по любой заметке справа мгновенно перемотает видео на нужную секунду.</div></div>';

    root.innerHTML =
      '<div class="card review-top-bar"><div class="review-picker-row"><div class="review-picker-label">Матч для разбора:</div><select class="select review-select" id="review-match-select">' + optsHtml + '</select><button class="btn btn-secondary btn-sm" id="btn-review-scoreboard">Скорборд и скаут игроков</button></div></div>' +
      '<div class="section-gap">' + renderCoachCard(rev.feedback, m.match_id, false) + '</div>' +
      '<div class="card section-gap"><div class="card-header"><div><div class="card-title">Пораундовая лента (' + m.score_ally + ":" + m.score_enemy + " • " + esc(m.map_name) + ')</div><div class="card-sub">Кликните на любой раунд для разбора дуэлей и экономики' + (analysis.estimated ? " • При синхронизации с Riot Client подгрузится точная телеметрия дуэлей" : "") + '</div></div></div><div class="round-strip">' + stripHtml + '</div>' + roundDetailHtml + '</div>' +
      '<div class="review-moments-grid section-gap"><div class="card"><div class="card-header"><div class="card-title pos">Лучшие раунды и моменты</div></div><div class="moments-list">' + bestHtml + '</div></div><div class="card"><div class="card-header"><div class="card-title neg">Ошибки и просадки</div></div><div class="moments-list">' + mistHtml + '</div></div></div>' +
      '<div class="card section-gap"><div class="card-header"><div><div class="card-title">Плеер записи (демки) и заметки по таймкодам</div><div class="card-sub">Откройте локальную запись катки (.mp4 / .mkv / .webm) — воспроизводится локально без загрузки в сеть</div></div><label class="btn btn-primary btn-sm demo-file-btn"><span>Выбрать видеофайл</span><input type="file" id="demo-video-input" accept="video/*" style="display:none"/></label></div>' +
      '<div class="demo-player-grid"><div class="demo-video-box">' + videoBlock + '</div>' +
      '<div class="demo-notes-box"><div class="demo-note-form"><div class="demo-note-form-row"><input class="input demo-ts-input" id="demo-note-ts" placeholder="ММ:СС (авто)"/><select class="select" id="demo-note-tag"><option value="error">Ошибка</option><option value="highlight">Хайлайт</option><option value="position">Позиция</option><option value="timing">Тайминг</option><option value="utility">Утилита</option></select></div><div class="demo-note-form-row"><input class="input" id="demo-note-text" placeholder="Что произошло в этот момент? (напр. перепикнул мид без флешки)"/><button class="btn btn-primary btn-sm" id="btn-add-demo-note">+ Заметка</button></div></div><div class="demo-notes-list">' + notesHtml + '</div></div></div></div>';

    root.querySelector("#review-match-select").addEventListener("change", (e) => helpers.loadReview(e.target.value));
    root.querySelector("#btn-review-scoreboard").addEventListener("click", () => helpers.openMatchModal(m.match_id));
    root.querySelectorAll(".round-tile").forEach((b) => b.addEventListener("click", () => { state.selectedRound = Number(b.dataset.rnum); renderReview(root, state, helpers); }));
    root.querySelectorAll("[data-jump-round]").forEach((b) => b.addEventListener("click", () => { state.selectedRound = Number(b.dataset.jumpRound); renderReview(root, state, helpers); }));
    const fInp = root.querySelector("#demo-video-input");
    if (fInp) {
      fInp.addEventListener("change", (e) => {
        const file = e.target.files && e.target.files[0];
        if (!file) return;
        if (state.demoVideoUrl) URL.revokeObjectURL(state.demoVideoUrl);
        state.demoVideoUrl = URL.createObjectURL(file);
        state.demoVideoName = file.name;
        renderReview(root, state, helpers);
      });
    }
    const addBtn = root.querySelector("#btn-add-demo-note");
    if (addBtn) {
      addBtn.addEventListener("click", async () => {
        const txt = (root.querySelector("#demo-note-text").value || "").trim();
        if (!txt) { helpers.showToast("Введите текст заметки", true); return; }
        const vid = root.querySelector("#demo-video-el");
        const rawTs = (root.querySelector("#demo-note-ts").value || "").trim();
        let tsSec = vid ? (vid.currentTime || 0) : 0;
        if (rawTs) {
          if (rawTs.includes(":")) {
            const parts = rawTs.split(":").map(Number);
            if (!Number.isNaN(parts[0]) && !Number.isNaN(parts[1])) tsSec = parts[0] * 60 + parts[1];
          } else if (!Number.isNaN(Number(rawTs))) {
            tsSec = Number(rawTs);
          }
        }
        try {
          const res = await helpers.apiPost("/api/demo-notes", { match_id: m.match_id, timestamp_sec: tsSec, tag: root.querySelector("#demo-note-tag").value, text: txt });
          rev.demo_notes = [...(rev.demo_notes || []), res.note].sort((a, b) => a.timestamp_sec - b.timestamp_sec);
          renderReview(root, state, helpers);
          helpers.showToast("Заметка сохранена");
        } catch (err) { helpers.showToast(err.message, true); }
      });
    }
    root.querySelectorAll("[data-seek]").forEach((b) => b.addEventListener("click", () => {
      const sec = Number(b.dataset.seek || 0);
      const vid = root.querySelector("#demo-video-el");
      if (vid) { vid.currentTime = sec; vid.play().catch(() => {}); }
      else helpers.showToast("Таймкод " + fmtTimecode(sec) + " — выберите локальный видеофайл");
    }));
    root.querySelectorAll("[data-del-note]").forEach((b) => b.addEventListener("click", async () => {
      const nid = Number(b.dataset.delNote);
      try {
        await apiDelete("/api/demo-notes/" + nid);
        rev.demo_notes = (rev.demo_notes || []).filter((x) => x.id !== nid);
        renderReview(root, state, helpers);
      } catch (err) { helpers.showToast(err.message, true); }
    }));
  }

  window.VTP_V6 = { renderSkillStar, renderCoachCard, renderProfile, openPlayerScout, renderReview, fmtTimecode, apiDelete };
})();