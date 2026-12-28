(() => {
  "use strict";

  const state = {
    tab: "overview",
    chartMetric: "rr",
    dashboard: null,
    matchesData: null,
    matchFilters: { mode: "all", agent: "all", map: "all", q: "" },
    agentSort: { key: "matches", dir: "desc" },
    selectedBenchmark: "aspas",
    profileData: null,
    reviewMatchId: null,
    reviewData: null,
    selectedRound: 1,
    demoVideoUrl: null,
    demoVideoName: "",
    modalMatchId: null,
    liveRunning: false,
    liveBaseSec: 0,
    liveSyncedAt: Date.now(),
    mapSort: { key: "attack_winrate", dir: "desc" },
    mapSearch: "",
    overlayStatus: null,
  };

  const TAB_TITLES = {
    overview: "Обзор профиля",
    profile: "Мой профиль",
    matches: "История матчей",
    review: "Разбор и демки",
    agents: "Статистика по агентам",
    maps: "Статистика по картам",
    weapons: "Статистика по оружию",
    sessions: "Игровые сессии и Live-таймер",
    overlay: "Внутриигровой оверлей",
    pro: "Сравнение с ПРО и Конфиг",
    settings: "Настройки и подключение Riot ID",
  };

  const $ = (sel) => document.querySelector(sel);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");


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

  function fmtDuration(sec) {
    sec = Math.max(0, Math.floor(sec || 0));
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    const s = sec % 60;
    if (h > 0) return `${h} ч ${String(m).padStart(2, "0")} м`;
    if (m > 0) return `${m} м ${String(s).padStart(2, "0")} с`;
    return `${s} с`;
  }

  function fmtDate(isoOrTs) {
    if (!isoOrTs) return "—";
    const d = typeof isoOrTs === "number" ? new Date(isoOrTs * 1000) : new Date(isoOrTs);
    if (Number.isNaN(d.getTime())) return String(isoOrTs);
    return d.toLocaleString("ru-RU", {
      day: "2-digit",
      month: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  let toastTimer = null;
  function showToast(msg, isError = false) {
    const el = $("#toast");
    el.textContent = msg;
    el.style.borderColor = isError ? "var(--accent)" : "var(--teal)";
    el.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.add("hidden"), 3200);
  }

  async function apiGet(url) {
    const r = await fetch(url, { cache: "no-store" });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || `Ошибка HTTP ${r.status}`);
    return data;
  }

  async function apiPost(url, body) {
    const r = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || `Ошибка HTTP ${r.status}`);
    return data;
  }

  function switchTab(tab) {
    state.tab = tab;
    $("#page-title").textContent = TAB_TITLES[tab] || "Valorant Tracker Pro";
    document.querySelectorAll(".nav-item").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === tab);
    });
    document.querySelectorAll(".tab-view").forEach((sec) => {
      sec.classList.toggle("active", sec.id === `tab-${tab}`);
    });
    renderActiveTab();
  }

  async function loadDashboard() {
    const data = await apiGet("/api/dashboard");
    state.dashboard = data;
    const rr = (data.charts && data.charts.rr) || [];
    const hasNonZeroRr = rr.some((pt) => Number(pt.value || 0) > 0);
    if (state.chartMetric === "rr" && !hasNonZeroRr) {
      state.chartMetric = "kd";
    }
    syncLiveClock(data.live);
    updateGlobalChrome();
    renderActiveTab();
  }

  async function loadMatches() {
    const f = state.matchFilters;
    const params = new URLSearchParams();
    if (f.mode && f.mode !== "all") params.set("mode", f.mode);
    if (f.agent && f.agent !== "all") params.set("agent", f.agent);
    if (f.map && f.map !== "all") params.set("map", f.map);
    if (f.q) params.set("q", f.q);
    state.matchesData = await apiGet(`/api/matches?${params.toString()}`);
    renderMatches();
  }

  function syncLiveClock(live) {
    if (!live) return;
    state.liveRunning = !!live.running;
    state.liveBaseSec = Number(live.current_session_sec || 0);
    state.liveSyncedAt = Date.now();
    updateLivePill();
  }

  function updateLivePill() {
    const pill = $("#live-pill");
    const label = $("#live-label");
    if (state.liveRunning) {
      const elapsed = state.liveBaseSec + Math.floor((Date.now() - state.liveSyncedAt) / 1000);
      pill.classList.add("running");
      label.textContent = `Valorant запущен • ${fmtDuration(elapsed)}`;
      const liveTimerEl = $("#live-session-timer");
      if (liveTimerEl) liveTimerEl.textContent = fmtDuration(elapsed);
    } else {
      pill.classList.remove("running");
      label.textContent = "Valorant не запущен";
    }
  }

  function updateGlobalChrome() {
    const d = state.dashboard;
    if (!d) return;
    const banner = $("#demo-banner");
    banner.classList.toggle("hidden", !d.is_demo);
    const meta = $("#sync-meta");
    if (d.is_demo) {
      meta.textContent = "Режим: Демо-данные";
    } else if (d.settings?.last_sync) {
      meta.textContent = `Синхронизация: ${fmtDate(d.settings.last_sync)}`;
    } else {
      meta.textContent = "Режим: Реальный профиль";
    }
  }

  function renderActiveTab() {
    if (!state.dashboard) return;
    switch (state.tab) {
      case "overview": renderOverview(); break;
      case "profile": loadProfile(); break;
      case "review": loadReview(state.reviewMatchId); break;
      case "matches":
        if (!state.matchesData) loadMatches();
        else renderMatches();
        break;
      case "agents": renderAgents(); break;
      case "maps": renderMaps(); break;
      case "weapons": renderWeapons(); break;
      case "sessions": renderSessions(); break;
      case "overlay": renderOverlayTab(); break;
      case "pro": renderPro(); break;
      case "settings": renderSettings(); break;
    }
  }


  const RANK_RU = {
    IRON: "ЖЕЛЕЗО", BRONZE: "БРОНЗА", SILVER: "СЕРЕБРО", GOLD: "ЗОЛОТО",
    PLATINUM: "ПЛАТИНА", DIAMOND: "АЛМАЗ", ASCENDANT: "РАСЦВЕТ",
    IMMORTAL: "БЕССМЕРТНЫЙ", RADIANT: "РАДИАНТ", UNRANKED: "БЕЗ РАНГА",
  };

  function rankGroup(tier) {
    if (tier <= 2) return "unranked";
    if (tier <= 5) return "iron";
    if (tier <= 8) return "bronze";
    if (tier <= 11) return "silver";
    if (tier <= 14) return "gold";
    if (tier <= 17) return "platinum";
    if (tier <= 20) return "diamond";
    if (tier <= 23) return "ascendant";
    if (tier <= 26) return "immortal";
    return "radiant";
  }

  function rankLabelRu(name, tier) {
    if (tier <= 2) return "БЕЗ РАНГА";
    const raw = String(name || "").trim();
    if (!raw || /без ранга|unranked/i.test(raw)) return "БЕЗ РАНГА";
    const parts = raw.split(/\s+/);
    const head = parts[0].toUpperCase();
    const ru = RANK_RU[head];
    if (ru) return (ru + (parts[1] ? " " + parts[1] : "")).toUpperCase();
    return raw.toUpperCase();
  }

  function rankBadgeHtml(mmr, rrVal) {
    const tier = Number(mmr.current_tier || 0);
    const group = rankGroup(tier);
    const unranked = group === "unranked";
    const icon = unranked ? "/assets/ranks/unranked.svg" : (mmr.rank_icon || "/assets/ranks/unranked.svg");
    const label = rankLabelRu(mmr.current_tier_patched, tier);
    const pct = unranked ? 0 : Math.max(0, Math.min(100, Number(rrVal || 0)));
    const rrText = unranked ? "КАЛИБРОВКА" : `${pct} / 100 RR`;
    return `
      <div class="rank-badge rank-${group}" data-tier="${tier}">
        <div class="rank-badge-inner">
          <img class="rank-badge-icon" src="${esc(icon)}" alt="${esc(label)}"/>
          <div class="rank-badge-name">${esc(label)}</div>
          <div class="rank-rr-track" aria-hidden="true"><div class="rank-rr-fill" style="width:${pct}%"></div></div>
          <div class="rank-badge-rr">${esc(rrText)}</div>
        </div>
      </div>`;
  }

  function openMatchReview(matchId) {
    state.reviewMatchId = matchId || null;
    state.selectedRound = 1;
    $("#match-modal").classList.add("hidden");
    switchTab("review");
  }
  function openPlayerScout(key) {
    window.VTP_V6.openPlayerScout(key, { apiGet });
  }
  async function loadProfile() {
    try {
      state.profileData = await apiGet("/api/profile");
      window.VTP_V6.renderProfile($("#tab-profile"), state.profileData, { rankBadgeHtml });
    } catch (err) { showToast(err.message, true); }
  }
  async function loadReview(matchId) {
    try {
      if (!state.matchesData) state.matchesData = await apiGet("/api/matches");
      const list = (state.matchesData && state.matchesData.matches) || [];
      if (!list.length) {
        $("#tab-review").innerHTML = '<div class="card"><div class="empty-state">Нет сохранённых матчей для разбора.</div></div>';
        return;
      }
      const targetId = matchId && list.some((m) => m.match_id === matchId) ? matchId : list[0].match_id;
      state.reviewMatchId = targetId;
      state.reviewData = await apiGet("/api/matches/" + encodeURIComponent(targetId) + "/review");
      const rounds = state.reviewData.rounds || [];
      if (!rounds.some((r) => r.round_num === state.selectedRound)) state.selectedRound = rounds.length ? rounds[0].round_num : 1;
      window.VTP_V6.renderReview($("#tab-review"), state, { fmtDate, loadReview, openMatchModal, apiPost, showToast });
    } catch (err) { showToast(err.message, true); }
  }

  // ---- OVERVIEW ----
  function renderActPyramidSvg(act) {
    const tris = (act && act.triangles) || [];
    const tier = Number((act && act.tier) || 0);
    const fillMain = tier >= 21 ? "#d946ef" : (tier >= 18 ? "#a855f7" : (tier >= 15 ? "#2ee6c5" : "#38bdf8"));
    const slots = [
      "50,8 37,30 63,30",
      "37,32 24,54 50,54",
      "63,32 50,54 76,54",
      "50,54 37,32 63,32",
      "24,56 11,78 37,78",
      "50,56 37,78 63,78",
      "76,56 63,78 89,78",
      "37,78 24,56 50,56",
      "63,78 50,56 76,56",
    ];
    const polys = slots.map((pts, i) => {
      const active = i < tris.length;
      const fill = active ? fillMain : "rgba(255,255,255,0.06)";
      const op = active ? (0.65 + (i % 3) * 0.14) : 1;
      return '<polygon points="' + pts + '" fill="' + fill + '" fill-opacity="' + op + '" stroke="rgba(255,255,255,0.22)" stroke-width="1"/>';
    }).join("");
    return '<svg viewBox="0 0 100 86" width="110" height="95" aria-label="Act Rank">' + polys + "</svg>";
  }

  function renderBlitzMatchCard(m) {
    const isWin = Boolean(m.won);
    const cls = isWin ? "win" : "loss";
    const players = m.players_mini || [];
    const myTeam = String(m.team || "Blue").toLowerCase();
    const allies = players.filter((p) => String(p.team || "").toLowerCase() === myTeam).slice(0, 5);
    const enemies = players.filter((p) => String(p.team || "").toLowerCase() !== myTeam).slice(0, 5);
    const pRow = (p) => '<div class="bm-r-p' + (p.is_me ? " is-me" : "") + '">' + (p.agent_icon ? '<img src="' + esc(p.agent_icon) + '" alt=""/>' : "") + "<span>" + esc(p.name) + "</span></div>";
    const kda = ((Number(m.kills || 0) + Number(m.assists || 0) * 0.5) / Math.max(1, Number(m.deaths || 0))).toFixed(2);
    return '<div class="bm-card ' + cls + ' match-row-click" data-match-id="' + esc(m.match_id) + '">' +
      '<img class="bm-agent" src="' + esc(m.agent_icon || "") + '" alt="' + esc(m.agent) + '"/>' +
      '<div class="bm-main">' +
        '<div class="bm-head"><span class="bm-res ' + cls + '">' + (isWin ? "Victory" : "Defeat") + '</span><span class="bm-meta">• ' + esc(m.mode) + " • " + fmtDate(m.started_iso || m.started_at) + "</span></div>" +
        '<div class="bm-stats-row">' +
          '<div class="bm-stat"><strong>' + (m.score_ally != null ? m.score_ally : (m.rounds_won || 0)) + " - " + (m.score_enemy != null ? m.score_enemy : (m.rounds_lost || 0)) + "</strong><span>" + esc(m.map_name) + "</span></div>" +
          '<div class="bm-stat"><strong>' + m.kills + " / " + m.deaths + " / " + m.assists + "</strong><span>" + kda + " KDA</span></div>" +
          '<div class="bm-stat"><strong>' + (m.kpr != null ? Number(m.kpr).toFixed(2) : "—") + "</strong><span>KPR</span></div>" +
          '<div class="bm-stat"><strong>' + (m.dpr != null ? m.dpr : (m.adr || 0)) + "</strong><span>DPR</span></div>" +
          '<div class="bm-stat"><strong>' + m.hs_pct + "%</strong><span>HS%</span></div>" +
        "</div></div>" +
      '<div class="bm-roster"><div class="bm-r-col">' + allies.map(pRow).join("") + '</div><div class="bm-r-col">' + enemies.map(pRow).join("") + "</div></div></div>";
  }
  function renderOverview() {
    const d = state.dashboard;
    const ov = d.overview;
    const mmr = d.mmr || {};
    const ts = d.tracker_score || { total: 0, tier: "Нет данных", axes: {} };
    const s = d.settings || {};
    const displayName = d.is_demo
      ? "DemoPlayer#EUW"
      : (s.riot_id || "Профиль не подключён");

    const rrVal = Math.max(0, Math.min(100, Number(mmr.ranking_in_tier || 0)));
    const rrDelta = Number(mmr.mmr_change_to_last_game || 0);
    const deltaHtml = rrDelta !== 0
      ? `<span class="rr-delta ${rrDelta > 0 ? "pos" : "neg"}">${rrDelta > 0 ? "+" : ""}${rrDelta} RR</span>`
      : "";

    let streakHtml = "";
    if (ov.streak && ov.streak.count > 0) {
      const isW = ov.streak.type === "win";
      streakHtml = `<span class="streak-pill ${isW ? "streak-win" : "streak-loss"}">${isW ? "Серия побед" : "Серия поражений"}: ${ov.streak.count}</span>`;
    }

    const tierShort = (mmr.current_tier_patched || "—").split(" ").map((w) => w[0]).join("").slice(0, 3).toUpperCase() || "UR";
    const circ = 2 * Math.PI * 46;
    const offset = circ * (1 - Math.min(1000, ts.total) / 1000);

    const axesHtml = Object.values(ts.axes || {})
      .map((ax) => {
        const pct = Math.round((ax.score / Math.max(1, ax.max)) * 100);
        return `
          <div class="axis-row">
            <div class="axis-head">
              <span>${esc(ax.label)}</span>
              <strong>${ax.score} / ${ax.max}</strong>
            </div>
            <div class="axis-bar"><div class="axis-fill" style="width:${pct}%"></div></div>
          </div>`;
      })
      .join("");

    const recentHtml = (d.recent_matches || []).slice(0, 5).map(renderMatchRowHtml).join("")
      || '<div class="empty-state">Матчей пока нет. Синхронизируйте профиль в Настройках.</div>';

    $("#tab-overview").innerHTML = `
      <div class="hero-grid">
        <div class="card card-profile">
          <div class="profile-hero">
            ${rankBadgeHtml(mmr, rrVal)}
            <div class="profile-info">
              <div class="profile-name-row">
                <div class="profile-name">${esc(displayName)}</div>
                <span class="tag-pill">${esc((s.region || "eu").toUpperCase())}</span>
                ${streakHtml}
              </div>
              <div class="rank-row">
                <div class="rank-name">${esc(mmr.current_tier_patched || "Без ранга")}</div>
                <div class="rr-text"><strong>${rrVal} / 100 RR</strong> (Elo: ${mmr.elo || 0}) ${deltaHtml}</div>
              </div>
              <div class="progress-bar"><div class="progress-fill" style="width:${rrVal}%"></div></div>
              <div class="peak-row">
                <span>Пиковый ранг: <strong class="gold">${esc(mmr.peak_tier_patched || "—")}</strong></span>
                <span>Матчей в базе: <strong>${ov.total_matches}</strong></span>
                <span>Наиграно: <strong>${fmtPlaytime(ov.total_sec, ov.total_hours)}</strong></span>
              </div>
            </div>
          </div>
        </div>

        <div class="card card-score">
          <div class="card-header">
            <div>
              <div class="card-title">Рейтинг эффективности (Tracker Score)</div>
              <div class="card-sub">Оценка уровня игры: <strong class="pos">${esc(ts.tier)}</strong></div>
            </div>
          </div>
          <div class="score-wrap">
            <div class="score-ring-box">
              <svg width="112" height="112" viewBox="0 0 112 112">
                <circle cx="56" cy="56" r="46" fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="10"/>
                <circle cx="56" cy="56" r="46" fill="none" stroke="#FF4655" stroke-width="10"
                  stroke-dasharray="${circ.toFixed(1)}" stroke-dashoffset="${offset.toFixed(1)}"
                  stroke-linecap="round" transform="rotate(-90 56 56)" class="score-ring-progress" style="--circ:${circ.toFixed(1)};--off:${offset.toFixed(1)}"/>
              </svg>
              <div class="score-ring-center">
                <div class="score-val">${ts.total}</div>
                <div class="score-max">из 1000</div>
              </div>
            </div>
            <div class="score-axes">${axesHtml}</div>
          </div>
        </div>
      </div>

      <div class="grid-4">
        <div class="kpi-card kpi-kd">
          <div class="kpi-label">K/D соотношение</div>
          <div class="kpi-value ${ov.kd >= 1.1 ? "pos" : ""}">${ov.kd.toFixed(2)}</div>
          <div class="kpi-sub">KDA: ${ov.kda.toFixed(2)} • ${ov.kills} / ${ov.deaths} / ${ov.assists}</div>
        </div>
        <div class="kpi-card kpi-acs">
          <div class="kpi-label">Средний ACS</div>
          <div class="kpi-value">${ov.acs}</div>
          <div class="kpi-sub">ADR (урон/раунд): ${ov.adr}</div>
        </div>
        <div class="kpi-card kpi-hs">
          <div class="kpi-label">Процент хедшотов (HS%)</div>
          <div class="kpi-value ${ov.hs_pct >= 25 ? "pos" : ""}">${ov.hs_pct}%</div>
          <div class="kpi-sub">Точность стрельбы в голову</div>
        </div>
        <div class="kpi-card kpi-wr">
          <div class="kpi-label">Винрейт</div>
          <div class="kpi-value ${ov.winrate >= 52 ? "pos" : ""}">${ov.winrate}%</div>
          <div class="kpi-sub">Побед: ${ov.wins} • Поражений: ${ov.losses}</div>
        </div>
        <div class="kpi-card kpi-fb">
          <div class="kpi-label">First Bloods</div>
          <div class="kpi-value">${ov.first_bloods}</div>
          <div class="kpi-sub">Первых убийств в раунде</div>
        </div>
        <div class="kpi-card kpi-mvp">
          <div class="kpi-label">Награды MVP</div>
          <div class="kpi-value gold">${ov.mvp_count}</div>
          <div class="kpi-sub">Match MVP • Team MVP: ${ov.team_mvp_count}</div>
        </div>
        <div class="kpi-card kpi-hours">
          <div class="kpi-label">Наиграно в матчах</div>
          <div class="kpi-value">${fmtPlaytime(ov.match_sec, ov.hours_matches)}</div>
          <div class="kpi-sub">По сохранённым матчам</div>
        </div>
        <div class="kpi-card kpi-timer">
          <div class="kpi-label">Локальный таймер сессий</div>
          <div class="kpi-value">${fmtPlaytime(ov.session_sec, ov.hours_sessions)}</div>
          <div class="kpi-sub">Автоучёт запуска Valorant</div>
        </div>
      </div>

      <div class="card section-gap chart-card">
        <div class="card-header">
          <div>
            <div class="card-title">График прогресса (как на FACEIT)</div>
            <div class="card-sub">Наведите на область матча, чтобы увидеть время и изменение • клик — скорборд</div>
          </div>
          <div class="chart-head-right">
          <div class="chart-trend" id="chart-trend"></div>
          <div class="chart-tabs" id="chart-tabs">
            <button class="chart-tab ${state.chartMetric === "kd" ? "active" : ""}" data-metric="kd">K/D</button>
            <button class="chart-tab ${state.chartMetric === "acs" ? "active" : ""}" data-metric="acs">ACS</button>
            <button class="chart-tab ${state.chartMetric === "hs" ? "active" : ""}" data-metric="hs">HS%</button>
            <button class="chart-tab ${state.chartMetric === "rr" ? "active" : ""}" data-metric="rr">RR / Эло</button>
          </div>
          </div>
        </div>
        <div class="chart-box" id="progress-chart-box"></div>
      </div>

      ${d.last_match_feedback ? '<div class="section-gap">' + window.VTP_V6.renderCoachCard(d.last_match_feedback, (d.recent_matches && d.recent_matches[0] && d.recent_matches[0].match_id) || "", true) + '</div>' : ""}

      <div class="blitz-overview-grid section-gap">
        <div class="act-panel">
          <div class="act-rank-box">
            <div class="act-sub-title">Competitive • Текущий акт</div>
            <div class="act-comp-row">
              ${d.act_rank && d.act_rank.rank_icon ? '<img class="act-comp-ico" src="' + esc(d.act_rank.rank_icon) + '" alt=""/>' : ""}
              <div style="flex:1">
                <div class="act-comp-name">${esc((d.act_rank && d.act_rank.tier_name) || mmr.current_tier_patched || "Без ранга")}</div>
                <div class="progress-bar" style="margin-top:6px"><div class="progress-fill" style="width:${rrVal}%"></div></div>
                <div class="act-comp-meta"><span>${ov.winrate}% WR</span><span>${ov.wins}W-${ov.losses}L</span></div>
              </div>
            </div>
          </div>
          <div class="act-rank-box">
            <div class="act-sub-title">Act Rank</div>
            <div class="act-pyramid-wrap">${renderActPyramidSvg(d.act_rank)}</div>
          </div>
          <div class="act-rank-box">
            <div class="act-sub-title">Act Stats</div>
            <div class="act-stats-grid">
              <div class="act-stat-item"><span>Kills/Death</span><strong>${(d.act_stats && d.act_stats.kd) ?? ov.kd}</strong></div>
              <div class="act-stat-item"><span>Dmg/Round</span><strong>${(d.act_stats && d.act_stats.dmg_round) ?? ov.adr}</strong></div>
              <div class="act-stat-item"><span>HS%</span><strong>${(d.act_stats && d.act_stats.hs_pct) ?? ov.hs_pct}%</strong></div>
              <div class="act-stat-item"><span>Combat Score</span><strong>${(d.act_stats && d.act_stats.combat_score) ?? ov.acs}</strong></div>
              <div class="act-stat-item" style="grid-column:span 2"><span>Econ Score</span><strong>${(d.act_stats && d.act_stats.econ_score) ?? 0}</strong></div>
            </div>
          </div>
        </div>
        <div class="card">
          <div class="card-header">
            <div class="card-title">Последние матчи</div>
            <button class="btn btn-secondary btn-sm" id="btn-all-matches">Все матчи →</button>
          </div>
          <div class="blitz-feed">${(d.recent_matches || []).length ? (d.recent_matches || []).map(renderBlitzMatchCard).join("") : '<div class="empty-state">Нет сохранённых матчей.</div>'}</div>
        </div>
      </div>
    `;

    renderProgressChart();
    $("#chart-tabs").addEventListener("click", (e) => {
      const btn = e.target.closest(".chart-tab");
      if (!btn) return;
      state.chartMetric = btn.dataset.metric;
      document.querySelectorAll(".chart-tab").forEach((b) => b.classList.toggle("active", b === btn));
      renderProgressChart();
    });
    $("#btn-all-matches").addEventListener("click", () => switchTab("matches"));
    $("#tab-overview").querySelectorAll(".btn-open-review").forEach((b) => b.addEventListener("click", () => openMatchReview(b.dataset.reviewId)));
    bindMatchRowClicks($("#tab-overview"));
  }

  function chartFmtTime(item) {
    const src = item.started_at ? Number(item.started_at) * 1000 : (item.date_iso ? new Date(item.date_iso).getTime() : NaN);
    if (!src || Number.isNaN(src)) return { date: "", time: "" };
    const d = new Date(src);
    const p = (n) => String(n).padStart(2, "0");
    return { date: `${p(d.getDate())}.${p(d.getMonth() + 1)}`, time: `${p(d.getHours())}:${p(d.getMinutes())}` };
  }

  function chartMetricFormat(metric, v) {
    v = Number(v || 0);
    if (metric === "kd") return v.toFixed(2);
    if (metric === "hs") return v.toFixed(1) + "%";
    return String(Math.round(v));
  }

  function chartDeltaBadge(metric, cur, prev) {
    if (prev === undefined || prev === null) return '<span class="ct-delta ct-base">базовая точка</span>';
    const d = Number(cur || 0) - Number(prev || 0);
    const eps = metric === "kd" ? 0.005 : (metric === "hs" ? 0.05 : 0.5);
    if (Math.abs(d) < eps) return '<span class="ct-delta ct-flat">= 0</span>';
    const up = d > 0;
    let txt;
    if (metric === "kd") txt = Math.abs(d).toFixed(2);
    else if (metric === "hs") txt = Math.abs(d).toFixed(1) + "%";
    else txt = String(Math.round(Math.abs(d)));
    return `<span class="ct-delta ${up ? "ct-up" : "ct-down"}">${up ? "▲ +" : "▼ −"}${txt}</span>`;
  }

  function smoothPath(pts) {
    if (!pts.length) return "";
    if (pts.length < 3) return pts.map((p, i) => `${i ? "L" : "M"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
    let d = `M${pts[0].x.toFixed(1)},${pts[0].y.toFixed(1)}`;
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[i - 1] || pts[i];
      const p1 = pts[i];
      const p2 = pts[i + 1];
      const p3 = pts[i + 2] || p2;
      const t = 0.18;
      const c1x = p1.x + (p2.x - p0.x) * t;
      let c1y = p1.y + (p2.y - p0.y) * t;
      const c2x = p2.x - (p3.x - p1.x) * t;
      let c2y = p2.y - (p3.y - p1.y) * t;
      // keep control points within the segment's vertical range (no overshoot)
      const lo = Math.min(p1.y, p2.y), hi = Math.max(p1.y, p2.y);
      c1y = Math.max(lo, Math.min(hi, c1y));
      c2y = Math.max(lo, Math.min(hi, c2y));
      d += ` C${c1x.toFixed(1)},${c1y.toFixed(1)} ${c2x.toFixed(1)},${c2y.toFixed(1)} ${p2.x.toFixed(1)},${p2.y.toFixed(1)}`;
    }
    return d;
  }

  function renderProgressChart() {
    const box = $("#progress-chart-box");
    if (!box || !state.dashboard) return;
    const metric = state.chartMetric;
    const series = (state.dashboard.charts || {})[metric] || [];
    const trendEl = $("#chart-trend");
    if (!series.length) {
      box.innerHTML = '<div class="empty-state">Недостаточно данных для построения графика.</div>';
      if (trendEl) trendEl.innerHTML = "";
      return;
    }

    const W = 960;
    const H = 262;
    const padL = 52, padR = 74, padT = 22, padB = 50;
    const vals = series.map((p) => Number(p.value || 0));
    const avg = vals.reduce((a, b) => a + b, 0) / vals.length;
    let minV = Math.min(...vals, avg);
    let maxV = Math.max(...vals, avg);
    if (minV === maxV) {
      minV = Math.max(0, minV - 10);
      maxV = maxV + 10;
    } else {
      const pad = (maxV - minV) * 0.14;
      minV = Math.max(0, minV - pad);
      maxV = maxV + pad;
    }

    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const baseY = padT + plotH;
    const xAt = (i) => padL + (series.length === 1 ? plotW / 2 : (i / (series.length - 1)) * plotW);
    const yAt = (v) => padT + plotH - ((v - minV) / Math.max(0.0001, maxV - minV)) * plotH;

    const pts = series.map((p, i) => ({ x: xAt(i), y: yAt(Number(p.value || 0)), raw: p }));
    const lineD = smoothPath(pts);
    const areaD = `${lineD} L${pts[pts.length - 1].x.toFixed(1)},${baseY.toFixed(1)} L${pts[0].x.toFixed(1)},${baseY.toFixed(1)} Z`;

    const gridLines = [0, 0.25, 0.5, 0.75, 1].map((t) => {
      const y = padT + plotH * t;
      const v = maxV - (maxV - minV) * t;
      const lbl = metric === "kd" ? v.toFixed(2) : Math.round(v) + (metric === "hs" ? "%" : "");
      return `
        <line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="rgba(236,232,225,0.07)" stroke-dasharray="2 4" />
        <text x="${padL - 10}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="#7E8E9E" font-size="11" font-family="inherit">${lbl}</text>`;
    }).join("");

    const avgY = yAt(avg);
    const avgLine = `
      <line x1="${padL}" y1="${avgY.toFixed(1)}" x2="${W - padR}" y2="${avgY.toFixed(1)}" stroke="#ECE8E1" stroke-opacity="0.45" stroke-width="1" stroke-dasharray="6 5" />
      <g transform="translate(${W - padR + 6},${avgY.toFixed(1)})">
        <path d="M0,-9 L58,-9 L64,0 L58,9 L0,9 Z" fill="rgba(236,232,225,0.10)" stroke="rgba(236,232,225,0.35)" stroke-width="1"/>
        <text x="30" y="4" text-anchor="middle" fill="#ECE8E1" font-size="10.5" font-weight="700" letter-spacing="0.06em">СР ${chartMetricFormat(metric, avg)}</text>
      </g>`;

    const step = pts.length > 1 ? plotW / (pts.length - 1) : plotW;
    const labelEvery = pts.length > 16 ? 3 : (pts.length > 9 ? 2 : 1);
    const xLabels = pts.map((p, i) => {
      if (i % labelEvery !== 0 && i !== pts.length - 1) return "";
      const tm = chartFmtTime(p.raw);
      return `<text class="chart-xlabel" data-idx="${i}" x="${p.x.toFixed(1)}" y="${H - 26}" text-anchor="middle" fill="#C9D3DC" font-size="11" font-weight="600" letter-spacing="0.04em">${esc(p.raw.map || "#" + (i + 1))}</text>
        <text class="chart-xtime" data-idx="${i}" x="${p.x.toFixed(1)}" y="${H - 11}" text-anchor="middle" fill="#6F8090" font-size="9.5">${esc(tm.time)}</text>`;
    }).join("");

    const isWin = (raw) => metric === "rr" && raw.delta !== undefined && !raw.won && raw.draw === undefined
      ? Number(raw.delta || 0) >= 0
      : (metric === "rr" && raw.won === undefined ? Number(raw.delta || 0) >= 0 : !!raw.won);

    const dots = pts.map((p, i) => {
      const color = p.raw.draw ? "#ECE8E1" : (isWin(p.raw) ? "#17E6B0" : "#FF4655");
      const tone = p.raw.draw ? "draw" : (isWin(p.raw) ? "win" : "loss");
      return `<g class="chart-dot chart-dot-${tone}" data-idx="${i}" style="--i:${i}">
        <circle class="chart-pulse" cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="11" fill="none" stroke="${color}" stroke-width="1.4"/>
        <circle class="chart-ring" cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="10" fill="none" stroke="${color}" stroke-width="1.5" opacity="0"/>
        <circle class="chart-pt" cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="5" fill="${color}" stroke="#0F1923" stroke-width="2"/>
      </g>`;
    }).join("");

    const hits = pts.map((p, i) => {
      const x0 = i === 0 ? padL - 14 : p.x - step / 2;
      const x1 = i === pts.length - 1 ? W - padR + 14 : p.x + step / 2;
      return `<rect class="chart-hit" data-idx="${i}" x="${x0.toFixed(1)}" y="${padT - 10}" width="${(x1 - x0).toFixed(1)}" height="${(plotH + 20 + 30).toFixed(1)}" fill="transparent" style="cursor:pointer"/>`;
    }).join("");

    box.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" width="100%" preserveAspectRatio="xMidYMid meet" style="display:block;height:auto" class="chart-svg">
        <defs>
          <filter id="lineGlow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="2" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
          <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#FF4655" stop-opacity="0.30"/>
            <stop offset="70%" stop-color="#FF4655" stop-opacity="0.06"/>
            <stop offset="100%" stop-color="#FF4655" stop-opacity="0"/>
          </linearGradient>
        </defs>
        ${gridLines}
        <line x1="${padL}" y1="${baseY.toFixed(1)}" x2="${W - padR}" y2="${baseY.toFixed(1)}" stroke="rgba(236,232,225,0.18)" />
        <path class="chart-area" d="${areaD}" fill="url(#areaGrad)"/>
        <path d="${lineD}" fill="none" stroke="#FF4655" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round" class="chart-line" filter="url(#lineGlow)" pathLength="1"/>
        ${avgLine}
        ${xLabels}
        <line class="chart-guide" id="chart-guide" x1="0" y1="${padT - 6}" x2="0" y2="${baseY.toFixed(1)}" stroke="#ECE8E1" stroke-opacity="0.55" stroke-width="1" stroke-dasharray="4 4"/>
        ${dots}
        ${hits}
      </svg>
      <div class="chart-tooltip" id="chart-tooltip" aria-hidden="true"></div>
    `;

    // Trend summary in the header
    if (trendEl) {
      const last = vals[vals.length - 1];
      const prev = vals.length > 1 ? vals[vals.length - 2] : null;
      let lastHtml = '<span class="ct-delta ct-base">базовая точка</span>';
      if (prev !== null) lastHtml = chartDeltaBadge(metric, last, prev).replace('class="ct-delta', 'class="ct-delta');
      trendEl.innerHTML = `<span class="chart-trend-item">Ср: <b>${chartMetricFormat(metric, avg)}</b></span><span class="chart-trend-sep">•</span><span class="chart-trend-item">Последний: ${lastHtml}</span>`;
    }

    const tip = $("#chart-tooltip");
    const guide = $("#chart-guide");
    const svg = box.querySelector("svg");

    const buildTip = (idx) => {
      const item = series[idx];
      const prev = idx > 0 ? series[idx - 1] : null;
      const tm = chartFmtTime(item);
      const won = !!item.won;
      const draw = !!item.draw;
      const resCls = draw ? "ct-draw" : (won ? "ct-win" : "ct-loss");
      const resTxt = draw ? "НИЧЬЯ" : (won ? "ПОБЕДА" : "ПОРАЖЕНИЕ");
      const score = (item.score_ally !== undefined) ? ` ${item.score_ally}:${item.score_enemy}` : "";
      let main = "";
      let delta = "";
      if (metric === "rr") {
        const mode = String(item.mode || "");
        const ranked = /competitive|рейтинг/i.test(mode) && !item.unrated_fallback;
        const d = Number(item.delta !== undefined ? item.delta : item.rr_change || 0);
        if (!ranked && d === 0) {
          main = `<span class="ct-main">${esc(mode || "Unrated")}</span>`;
          delta = '<span class="ct-delta ct-flat">Unrated • 0 RR</span>';
        } else {
          main = `<span class="ct-main">${item.value}</span><span class="ct-unit">Эло${item.rank ? " • " + esc(item.rank) : ""}</span>`;
          delta = d === 0 ? '<span class="ct-delta ct-flat">0 RR</span>' : `<span class="ct-delta ${d > 0 ? "ct-up" : "ct-down"}">${d > 0 ? "▲ +" : "▼ −"}${Math.abs(d)} RR</span>`;
        }
      } else {
        const unit = metric === "kd" ? "K/D" : (metric === "acs" ? "ACS" : "HS");
        main = `<span class="ct-main">${chartMetricFormat(metric, item.value)}</span><span class="ct-unit">${unit}</span>`;
        delta = chartDeltaBadge(metric, item.value, prev ? prev.value : null);
      }
      const dur = item.duration_sec ? fmtDuration(item.duration_sec) : "";
      const kda = item.kills !== undefined ? `K/D/A: ${item.kills} / ${item.deaths} / ${item.assists}${item.adr !== undefined ? " • ADR " + item.adr : ""}` : "";
      return `
        <div class="ct-top">
          <span class="ct-title">${esc(item.map || "—")}${item.agent ? ' <span class="ct-dot">•</span> ' + esc(item.agent) : ""}</span>
          <span class="ct-result ${resCls}">${resTxt}${score}</span>
        </div>
        <div class="ct-time">${tm.date ? `${tm.date} <span class="ct-dot">•</span> ${tm.time}` : ""}${dur ? `<span class="ct-dur">${esc(dur)}</span>` : ""}</div>
        <div class="ct-value-row">${main}${delta}</div>
        <div class="ct-bottom"><span>${kda}</span><span class="ct-hint">Клик — открыть скорборд</span></div>`;
    };

    let tipShown = false;
    const activate = (idx) => {
      const p = pts[idx];
      box.querySelectorAll(".chart-dot").forEach((g) => g.classList.toggle("active", Number(g.dataset.idx) === idx));
      box.querySelectorAll(".chart-xlabel, .chart-xtime").forEach((t) => t.classList.toggle("active", Number(t.dataset.idx) === idx));
      const guideOn = guide.classList.contains("is-on");
      if (!guideOn) guide.style.transition = "none";
      guide.style.transform = "translateX(" + p.x.toFixed(1) + "px)";
      guide.classList.add("is-on");
      if (!guideOn) { void guide.getBoundingClientRect(); guide.style.transition = ""; }
      tip.innerHTML = buildTip(idx);
      tip.classList.add("is-on");
      tip.setAttribute("aria-hidden", "false");
      tip.classList.toggle("ct-win-top", !!p.raw.won && !p.raw.draw);
      tip.classList.toggle("ct-loss-top", !p.raw.won && !p.raw.draw);
      tip.classList.toggle("ct-draw-top", !!p.raw.draw);

      const boxRect = box.getBoundingClientRect();
      const svgRect = svg.getBoundingClientRect();
      const sx = svgRect.width / W;
      const sy = svgRect.height / H;
      const px = (svgRect.left - boxRect.left) + p.x * sx;
      const py = (svgRect.top - boxRect.top) + p.y * sy;
      const tw = tip.offsetWidth;
      const th = tip.offsetHeight;
      let left = px + 18;
      if (left + tw > boxRect.width - 6) left = px - tw - 18;
      left = Math.max(6, Math.min(left, boxRect.width - tw - 6));
      let top = py - th - 16;
      if (top < 4) top = py + 18;
      const axisTop = (svgRect.top - boxRect.top) + baseY * sy - th - 4;
      if (top + th > boxRect.height - 4) top = Math.max(4, boxRect.height - th - 4);
      if (top > axisTop && axisTop > 4) top = axisTop;
      if (!tipShown) tip.style.transition = "none";
      tip.style.transform = "translate(" + left.toFixed(1) + "px, " + top.toFixed(1) + "px)";
      if (!tipShown) { void tip.offsetWidth; tip.style.transition = ""; }
      tipShown = true;
    };

    const deactivate = () => {
      tip.classList.remove("is-on");
      tip.setAttribute("aria-hidden", "true");
      guide.classList.remove("is-on");
      tipShown = false;
      box.querySelectorAll(".chart-dot.active").forEach((g) => g.classList.remove("active"));
      box.querySelectorAll(".chart-xlabel.active, .chart-xtime.active").forEach((t) => t.classList.remove("active"));
    };

    box.querySelectorAll(".chart-hit").forEach((el) => {
      const idx = Number(el.dataset.idx);
      el.addEventListener("mouseenter", () => activate(idx));
      el.addEventListener("mousemove", () => { if (!tip.classList.contains("is-on")) activate(idx); });
      el.addEventListener("click", () => {
        const id = series[idx] && series[idx].match_id;
        if (id) openMatchModal(id);
      });
    });
    svg.addEventListener("mouseleave", deactivate);
  }


  // ---- MATCHES ----
  function renderMatchRowHtml(m) {
    const cls = m.draw ? "match-draw" : (m.won ? "match-win" : "match-loss");
    const outcome = m.draw ? "Ничья" : (m.won ? "Победа" : "Поражение");
    const outcomeCls = m.draw ? "" : (m.won ? "pos" : "neg");
    const kd = m.deaths > 0 ? (m.kills / m.deaths).toFixed(2) : Number(m.kills).toFixed(2);
    const mvpHtml = m.mvp_badge
      ? `<span class="mvp-badge ${m.mvp_badge === "Match MVP" ? "mvp-match" : "mvp-team"}">${esc(m.mvp_badge)}</span>`
      : "";
    const rr = Number(m.rr_change || 0);
    const rrHtml = rr !== 0
      ? `<span class="${rr > 0 ? "pos" : "neg"}">${rr > 0 ? "+" : ""}${rr} RR</span>`
      : `<span class="card-sub">${esc(m.mode)}</span>`;

    const bgStyle = m.map_splash ? `style="background-image:linear-gradient(90deg,rgba(10,17,24,0.94) 0%,rgba(14,24,34,0.80) 55%,rgba(10,17,24,0.94) 100%),url('${esc(m.map_splash)}')"` : "";
    const avatarHtml = m.agent_icon ? `<img class="match-agent-avatar" src="${esc(m.agent_icon)}" alt="${esc(m.agent)}"/>` : `<div class="match-agent-avatar" style="display:flex;align-items:center;justify-content:center;font-weight:800">${esc((m.agent || "?").slice(0,2).toUpperCase())}</div>`;
    return `
      <div class="match-row ${cls} ${m.map_splash ? "has-splash" : ""}" data-match-id="${esc(m.match_id)}" ${bgStyle}>
        <div class="match-stripe"></div>
        <div>${avatarHtml}</div>
        <div>
          <div class="match-score">${m.score_ally} : ${m.score_enemy}</div>
          <div class="match-outcome ${outcomeCls}">${outcome}</div>
        </div>
        <div>
          <div><strong>${esc(m.map_name)}</strong> • ${esc(m.agent)} ${mvpHtml}</div>
          <div class="card-sub">${esc(m.mode)} • ${fmtDate(m.started_iso || m.started_at)} • ${fmtDuration(m.duration_sec)}</div>
        </div>
        <div>
          <div><strong>${m.kills} / ${m.deaths} / ${m.assists}</strong></div>
          <div class="card-sub">K/D: ${kd}</div>
        </div>
        <div class="hide-sm">
          <div><strong>${m.acs}</strong> ACS</div>
          <div class="card-sub">ADR: ${m.adr}</div>
        </div>
        <div class="hide-sm">
          <div><strong>${m.hs_pct}%</strong> HS</div>
          <div class="card-sub">FB: ${m.first_bloods}</div>
        </div>
        <div class="rr-pill">${rrHtml}</div>
      </div>`;
  }

  function renderMatches() {
    const data = state.matchesData;
    if (!data) return;
    const f = state.matchFilters;
    const modeOpts = ["all", ...(data.filters?.modes || ["Competitive", "Unrated", "Swiftplay", "Deathmatch"])];
    const agentOpts = ["all", ...(data.filters?.agents || [])];
    const mapOpts = ["all", ...(data.filters?.maps || [])];

    const listHtml = (data.matches || []).map(renderMatchRowHtml).join("")
      || '<div class="empty-state">По выбранным фильтрам матчи не найдены.</div>';

    $("#tab-matches").innerHTML = `
      <div class="card scout-search-bar section-gap-sm">
        <div class="scout-search-head">
          <span class="lucide scout-search-ic" style="--ic:url('/icons/search.svg')"></span>
          <input class="input scout-search-input" id="player-scout-input" placeholder="Чекнуть тиммейта или врага по нику (из всех матчей)..." autocomplete="off"/>
          <span class="card-sub">Клик по игроку в скорборде тоже открывает его карточку</span>
        </div>
        <div class="scout-search-results hidden" id="player-scout-results"></div>
      </div>

      <div class="card">
        <div class="filters-bar">
          <select class="select" id="f-mode">
            ${modeOpts.map((v) => `<option value="${esc(v)}" ${f.mode === v ? "selected" : ""}>${v === "all" ? "Все режимы" : esc(v)}</option>`).join("")}
          </select>
          <select class="select" id="f-agent">
            ${agentOpts.map((v) => `<option value="${esc(v)}" ${f.agent === v ? "selected" : ""}>${v === "all" ? "Все агенты" : esc(v)}</option>`).join("")}
          </select>
          <select class="select" id="f-map">
            ${mapOpts.map((v) => `<option value="${esc(v)}" ${f.map === v ? "selected" : ""}>${v === "all" ? "Все карты" : esc(v)}</option>`).join("")}
          </select>
          <input class="input" id="f-q" type="text" placeholder="Поиск по карте, агенту, MVP..." value="${esc(f.q)}" style="flex:1;min-width:200px"/>
        </div>
        <div class="match-list">${listHtml}</div>
      </div>
    `;

    $("#f-mode").addEventListener("change", (e) => { state.matchFilters.mode = e.target.value; loadMatches(); });
    $("#f-agent").addEventListener("change", (e) => { state.matchFilters.agent = e.target.value; loadMatches(); });
    $("#f-map").addEventListener("change", (e) => { state.matchFilters.map = e.target.value; loadMatches(); });
    $("#f-q").addEventListener("input", (e) => { state.matchFilters.q = e.target.value; loadMatches(); });
    const sInp = $("#player-scout-input");
    const sRes = $("#player-scout-results");
    if (sInp && sRes) {
      let sTimer = null;
      const runSearch = async () => {
        const q = sInp.value.trim();
        if (!q) { sRes.classList.add("hidden"); sRes.innerHTML = ""; return; }
        try {
          const data = await apiGet("/api/players?q=" + encodeURIComponent(q));
          const list = data.players || [];
          if (!list.length) sRes.innerHTML = '<div class="scout-res-empty">Игрок с таким ником не найден.</div>';
          else {
            sRes.innerHTML = list.slice(0, 8).map((pl) =>
              '<button class="scout-res-item" data-scout-key="' + esc(pl.key) + '">' +
              (pl.agent_icon ? '<img src="' + esc(pl.agent_icon) + '" alt=""/>' : "") +
              '<span class="scout-res-name"><strong>' + esc(pl.name) + '</strong>' + (pl.tag ? '<span class="card-sub">#' + esc(pl.tag) + '</span>' : "") + '</span>' +
              '<span class="scout-rel-pill rel-' + (pl.relation === "Враг" ? "enemy" : (pl.relation === "Вы" ? "me" : "ally")) + '">' + esc(pl.relation) + '</span>' +
              '<span class="card-sub">' + pl.matches + ' м. • K/D ' + pl.kd + ' • ' + pl.acs + ' ACS</span></button>'
            ).join("");
            sRes.querySelectorAll(".scout-res-item").forEach((btn) => btn.addEventListener("click", () => { sRes.classList.add("hidden"); openPlayerScout(btn.dataset.scoutKey); }));
          }
          sRes.classList.remove("hidden");
        } catch {}
      };
      sInp.addEventListener("input", () => { clearTimeout(sTimer); sTimer = setTimeout(runSearch, 180); });
      sInp.addEventListener("focus", () => { if (sInp.value.trim()) runSearch(); });
    }
    bindMatchRowClicks($("#tab-matches"));
  }

  function bindMatchRowClicks(container) {
    container.querySelectorAll(".match-row").forEach((row) => {
      row.addEventListener("click", () => openMatchModal(row.dataset.matchId));
    });
  }

  async function openMatchModal(matchId) {
    try {
      const res = await apiGet(`/api/matches/${encodeURIComponent(matchId)}`);
      const m = res.match;
      $("#modal-title").textContent = `${m.map_name} — ${m.score_ally} : ${m.score_enemy} (${m.won ? "Победа" : (m.draw ? "Ничья" : "Поражение")})`;
      state.modalMatchId = m.match_id;
      $("#modal-sub").textContent = `${m.mode} • ${fmtDate(m.started_iso || m.started_at)} • Длительность: ${fmtDuration(m.duration_sec)} • Клик по игроку — скаут профиля`;
      const revBtn = $("#modal-open-review");
      if (revBtn) revBtn.classList.remove("hidden");

      const sb = (m.scoreboard || []).slice();
      const myTeam = (m.team || "Blue").toLowerCase();
      const allies = sb.filter((p) => (p.team || "").toLowerCase() === myTeam).sort((a, b) => b.acs - a.acs);
      const enemies = sb.filter((p) => (p.team || "").toLowerCase() !== myTeam).sort((a, b) => b.acs - a.acs);

      const renderTeamTable = (title, colorCls, players) => `
        <h3 style="margin:12px 0 8px;font-size:14px" class="${colorCls}">${title}</h3>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Игрок</th><th>Агент</th><th>ACS</th><th>K / D / A</th><th>ADR</th><th>HS%</th><th>Урон</th><th>FB</th>
              </tr>
            </thead>
            <tbody>
              ${players.map((p) => `
                <tr class="sb-player-row ${p.is_me ? "highlight-me" : ""}" data-scout-key="${esc(p.puuid || (p.tag ? p.name + "#" + p.tag : p.name))}" title="Нажмите, чтобы чекнуть игрока">
                  <td>
                    <div class="sb-player-cell">
                      ${p.agent_icon ? `<img class="sb-agent-icon" src="${esc(p.agent_icon)}" alt="${esc(p.agent)}"/>` : ""}
                      <div>
                        <strong>${esc(p.name)}</strong>${p.tag ? `<span class="card-sub">#${esc(p.tag)}</span>` : ""}
                        ${p.is_me ? '<span class="me-badge">ВЫ</span>' : ""}
                        ${p.mvp_badge ? `<span class="mvp-badge ${p.mvp_badge === "Match MVP" ? "mvp-match" : "mvp-team"}">${esc(p.mvp_badge)}</span>` : ""}<span class="sb-scout-hint">Скаут ↗</span>
                      </div>
                    </div>
                  </td>
                  <td><strong>${esc(p.agent)}</strong></td>
                  <td><strong>${p.acs}</strong></td>
                  <td>${p.kills} / ${p.deaths} / ${p.assists}</td>
                  <td>${p.adr}</td>
                  <td>${p.hs_pct}%</td>
                  <td>${p.damage_made}</td>
                  <td>${p.first_bloods}</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>`;

      $("#modal-body").innerHTML =
        (m.feedback ? window.VTP_V6.renderCoachCard(m.feedback, m.match_id, false) : "") +
        renderTeamTable("Ваша команда", "pos", allies) +
        renderTeamTable("Команда соперников", "neg", enemies);
      $("#modal-body").querySelectorAll(".sb-player-row").forEach((tr) => tr.addEventListener("click", () => openPlayerScout(tr.dataset.scoutKey)));
      $("#match-modal").classList.remove("hidden");
    } catch (err) {
      showToast(err.message, true);
    }
  }

  // ---- AGENTS ----
  function renderAgents() {
    const raw = (state.dashboard.agents || []).slice();
    const { key, dir } = state.agentSort;
    raw.sort((a, b) => {
      const av = a[key], bv = b[key];
      const cmp = typeof av === "string" ? av.localeCompare(bv) : (av - bv);
      return dir === "asc" ? cmp : -cmp;
    });

    const topCards = raw.slice(0, 6).map((a) => `
      <div class="card agent-showcase">
        ${a.portrait ? `<img class="agent-showcase-art" src="${esc(a.portrait)}" alt="${esc(a.agent)}"/>` : ""}
        <div class="agent-showcase-body">
          <div style="margin-bottom:10px">
            <div class="card-title" style="font-size:18px">${esc(a.agent)}</div>
            <span class="agent-role-badge">${esc(a.role || "Агент")}</span>
            <span class="tag-pill" style="margin-left:6px">${a.matches} матчей</span>
          </div>
          <div class="grid-2" style="gap:10px;margin-top:12px">
            <div><div class="kpi-label">Винрейт</div><strong class="${a.winrate >= 50 ? "pos" : "neg"}" style="font-size:17px">${a.winrate}%</strong></div>
            <div><div class="kpi-label">K/D</div><strong style="font-size:17px">${a.kd.toFixed(2)}</strong></div>
            <div><div class="kpi-label">ACS</div><strong style="font-size:17px">${a.acs}</strong></div>
            <div><div class="kpi-label">HS%</div><strong style="font-size:17px">${a.hs_pct}%</strong></div>
          </div>
        </div>
      </div>`).join("");

    const arrow = (k) => (key === k ? (dir === "asc" ? " ▲" : " ▼") : "");
    $("#tab-agents").innerHTML = `
      <div class="grid-3">${topCards || '<div class="empty-state">Нет данных по агентам</div>'}</div>
      <div class="card section-gap">
        <div class="card-header"><div class="card-title">Все агенты (нажмите на заголовок для сортировки)</div></div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th class="sortable" data-sort="agent">Агент${arrow("agent")}</th>
                <th class="sortable" data-sort="matches">Матчи${arrow("matches")}</th>
                <th class="sortable" data-sort="winrate">Винрейт${arrow("winrate")}</th>
                <th class="sortable" data-sort="kd">K/D${arrow("kd")}</th>
                <th class="sortable" data-sort="acs">ACS${arrow("acs")}</th>
                <th class="sortable" data-sort="adr">ADR${arrow("adr")}</th>
                <th class="sortable" data-sort="hs_pct">HS%${arrow("hs_pct")}</th>
                <th class="sortable" data-sort="hours">Часы${arrow("hours")}</th>
              </tr>
            </thead>
            <tbody>
              ${raw.map((a) => `
                <tr>
                  <td><div class="sb-player-cell">${a.icon ? `<img class="sb-agent-icon" src="${esc(a.icon)}" alt="${esc(a.agent)}"/>` : ""}<div><strong>${esc(a.agent)}</strong><div class="card-sub">${esc(a.role || "")}</div></div></div></td>
                  <td>${a.matches} (${a.wins}W-${a.losses}L)</td>
                  <td class="${a.winrate >= 50 ? "pos" : "neg"}"><strong>${a.winrate}%</strong></td>
                  <td>${a.kd.toFixed(2)}</td>
                  <td>${a.acs}</td>
                  <td>${a.adr}</td>
                  <td>${a.hs_pct}%</td>
                  <td>${a.hours} ч</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;

    $("#tab-agents").querySelectorAll("th.sortable").forEach((th) => {
      th.addEventListener("click", () => {
        const k = th.dataset.sort;
        if (state.agentSort.key === k) {
          state.agentSort.dir = state.agentSort.dir === "desc" ? "asc" : "desc";
        } else {
          state.agentSort = { key: k, dir: "desc" };
        }
        renderAgents();
      });
    });
  }

  // ---- MAPS ----
  function segBarHtml(pct, tone) {
    const filled = Math.max(1, Math.min(6, Math.round((Number(pct || 0) / 100) * 6)));
    return '<div class="seg-mini-bar ' + tone + '">' + [1,2,3,4,5,6].map((i) => '<span class="' + (i <= filled ? "on" : "") + '"></span>').join("") + "</div>";
  }

  function renderMaps() {
    const allMaps = (state.dashboard.maps || []).slice();
    if (!allMaps.length) {
      $("#tab-maps").innerHTML = '<div class="card empty-state">Нет данных по картам.</div>';
      return;
    }
    const q = (state.mapSearch || "").trim().toLowerCase();
    const list = allMaps.filter((mp) => !q || String(mp.map || "").toLowerCase().includes(q));
    const sk = state.mapSort.key;
    const sd = state.mapSort.dir === "asc" ? 1 : -1;
    list.sort((a, b) => (Number(a[sk] || 0) - Number(b[sk] || 0)) * sd);
    const arrow = (k) => (state.mapSort.key === k ? (state.mapSort.dir === "desc" ? " ▼" : " ▲") : "");
    const maxMatches = Math.max(1, ...allMaps.map((m) => Number(m.matches || 0)));
    const sumMatches = Math.max(1, allMaps.reduce((a, b) => a + Number(b.matches || 0), 0));

    const rowsHtml = list.map((mp, idx) => {
      const pr = mp.play_rate != null ? mp.play_rate : Math.round((Number(mp.matches || 0) / sumMatches) * 1000) / 10;
      const mPct = Math.round((Number(mp.matches || 0) / maxMatches) * 100);
      return "<tr>" +
        "<td><strong>" + (idx + 1) + "</strong></td>" +
        '<td><div class="map-cell">' + (mp.splash ? '<img class="map-thumb" src="' + esc(mp.splash) + '" alt="' + esc(mp.map) + '"/>' : "") + '<div><div class="map-name-txt">' + esc(mp.map) + '</div><div class="card-sub">' + mp.winrate + "% WR • " + mp.wins + "W-" + mp.losses + "L • K/D " + Number(mp.kd || 0).toFixed(2) + "</div></div></div></td>" +
        '<td><div class="map-metric-val">' + pr + "%</div>" + segBarHtml(Math.min(100, pr * 3), "lime") + "</td>" +
        '<td><div class="map-metric-val">' + mp.attack_winrate + "%</div>" + segBarHtml(mp.attack_winrate, "purple") + "</td>" +
        '<td><div class="map-metric-val">' + mp.defense_winrate + "%</div>" + segBarHtml(mp.defense_winrate, "cyan") + "</td>" +
        '<td><div class="map-metric-val">' + mp.matches + "</div>" + segBarHtml(mPct, "teal") + "</td>" +
        "</tr>";
    }).join("");

    $("#tab-maps").innerHTML = '<div class="card">' +
      '<div class="maps-toolbar">' +
        '<input class="maps-search" id="maps-search-input" type="text" placeholder="Поиск карты..." value="' + esc(state.mapSearch) + '"/>' +
        '<span class="tag-pill">Карт: ' + list.length + "</span>" +
        '<span class="card-sub">Клик по заголовку колонки для сортировки</span>' +
      "</div>" +
      '<div class="table-wrap"><table class="maps-table"><thead><tr>' +
        "<th>RANK</th><th>MAP</th>" +
        '<th data-msort="play_rate">PLAY RATE' + arrow("play_rate") + "</th>" +
        '<th data-msort="attack_winrate">ATTACKING ROUNDS WON' + arrow("attack_winrate") + "</th>" +
        '<th data-msort="defense_winrate">DEFENDING ROUNDS WON' + arrow("defense_winrate") + "</th>" +
        '<th data-msort="matches">MATCHES PLAYED' + arrow("matches") + "</th>" +
      "</tr></thead><tbody>" + rowsHtml + "</tbody></table></div></div>";

    const sInput = $("#maps-search-input");
    if (sInput) {
      sInput.addEventListener("input", () => {
        state.mapSearch = sInput.value;
        renderMaps();
        const el = $("#maps-search-input");
        if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); }
      });
    }
    $("#tab-maps").querySelectorAll("th[data-msort]").forEach((th) => {
      th.addEventListener("click", () => {
        const k = th.dataset.msort;
        if (state.mapSort.key === k) state.mapSort.dir = state.mapSort.dir === "desc" ? "asc" : "desc";
        else state.mapSort = { key: k, dir: "desc" };
        renderMaps();
      });
    });
  }

  // ---- OVERLAY TAB ----
  async function renderOverlayTab() {
    let st = state.overlayStatus;
    try {
      st = await apiGet("/api/overlay/status");
      state.overlayStatus = st;
    } catch (_e) {
      st = st || { running: false, visible: false, mode: "loading", hotkey: "Shift+Tab", opacity: 92 };
    }
    const s = (state.dashboard && state.dashboard.settings) || {};
    const curMode = st.mode || s.overlay_mode || "loading";
    const curHk = st.hotkey || s.overlay_hotkey || "Shift+Tab";
    const curOp = st.opacity || s.overlay_opacity || 92;
    const autoShow = s.overlay_auto_show !== false;
    const modes = [
      ["loading", "Загрузка карты / Состав"],
      ["agents", "Выбор агента"],
      ["postmatch", "Послематчевая сводка"],
      ["hud", "HUD в игре (click-through)"],
    ];
    const modeBtns = modes.map(([k, lbl]) => '<button class="ov-mode-pill' + (curMode === k ? " active" : "") + '" data-ovmode="' + k + '">' + lbl + "</button>").join("");
    const stLabel = st.visible ? "Показан" : (st.running ? "Скрыт" : "Остановлен");
    $("#tab-overlay").innerHTML =
      '<div class="overlay-hint-bar">💡 Для отображения оверлея поверх игры в настройках Valorant выберите режим экрана: <strong>Полноэкранный в окне (Windowed Fullscreen)</strong>. Безопасно для Vanguard — без внедрения в процесс игры.</div>' +
      '<div class="overlay-ctrl-grid">' +
        '<div class="card">' +
          '<div class="card-header"><div class="card-title">Управление оверлеем</div><span class="tag-pill" style="' + (st.visible ? "border-color:var(--teal);color:var(--teal)" : "") + '">' + stLabel + "</span></div>" +
          '<div class="grid-2" style="gap:8px;margin-bottom:14px">' +
            '<button class="btn btn-primary" id="ov-btn-toggle">' + (st.visible ? "Скрыть оверлей" : "Показать оверлей") + "</button>" +
            '<button class="btn btn-secondary" id="ov-btn-stop">' + (st.running ? "Остановить" : "Запустить") + "</button>" +
          "</div>" +
          '<div class="kpi-label" style="margin-top:8px">Режим виджета</div>' +
          '<div class="ov-mode-pills">' + modeBtns + "</div>" +
          '<div style="margin-top:16px"><label class="kpi-label" for="ov-hotkey-sel">Горячая клавиша (запасная: Alt+O)</label>' +
            '<select id="ov-hotkey-sel" class="maps-select" style="width:100%;margin-top:6px">' +
              '<option value="Shift+Tab"' + (curHk === "Shift+Tab" ? " selected" : "") + ">Shift + Tab</option>" +
              '<option value="Alt+O"' + (curHk === "Alt+O" ? " selected" : "") + ">Alt + O</option>" +
              '<option value="F8"' + (curHk === "F8" ? " selected" : "") + ">F8</option>" +
            "</select></div>" +
          '<div style="margin-top:16px"><div class="axis-head"><span class="kpi-label">Прозрачность</span><strong id="ov-op-val">' + curOp + "%</strong></div>" +
            '<input type="range" id="ov-op-range" min="60" max="100" value="' + curOp + '" style="width:100%;margin-top:6px"/></div>' +
          '<label style="display:flex;align-items:center;gap:8px;margin-top:14px;font-size:13px;cursor:pointer"><input type="checkbox" id="ov-auto-chk"' + (autoShow ? " checked" : "") + "/><span>Автоматически готовить оверлей при запуске Valorant</span></label>" +
        "</div>" +
        '<div class="card">' +
          '<div class="card-header"><div><div class="card-title">Живой предпросмотр оверлея</div><div class="card-sub">Переключай режимы прямо здесь или внутри окна предпросмотра</div></div><span class="tag-pill">' + esc(curHk) + "</span></div>" +
          '<div class="overlay-preview-wrap"><iframe id="ov-preview-iframe" src="/overlay?preview=1&mode=' + esc(curMode) + '"></iframe></div>' +
        "</div></div>";

    $("#ov-btn-toggle").addEventListener("click", async () => {
      try { const res = await apiPost("/api/overlay/control", { action: "toggle" }); state.overlayStatus = res.status; renderOverlayTab(); showToast(res.status.visible ? "Оверлей показан поверх экрана" : "Оверлей скрыт"); } catch (e) { showToast(e.message, true); }
    });
    $("#ov-btn-stop").addEventListener("click", async () => {
      try { const act = st.running ? "stop" : "start"; const res = await apiPost("/api/overlay/control", { action: act }); state.overlayStatus = res.status; renderOverlayTab(); showToast(act === "stop" ? "Оверлей остановлен" : "Оверлей запущен"); } catch (e) { showToast(e.message, true); }
    });
    $("#tab-overlay").querySelectorAll("[data-ovmode]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const m = btn.dataset.ovmode;
        try { const res = await apiPost("/api/overlay/settings", { overlay_mode: m }); state.overlayStatus = res.status; if (state.dashboard) state.dashboard.settings = res.settings; const ifr = $("#ov-preview-iframe"); if (ifr && ifr.contentWindow) ifr.contentWindow.postMessage({ type: "vtp-overlay-mode", mode: m }, "*"); $("#tab-overlay").querySelectorAll("[data-ovmode]").forEach((b) => b.classList.toggle("active", b.dataset.ovmode === m)); } catch (e) { showToast(e.message, true); }
      });
    });
    $("#ov-hotkey-sel").addEventListener("change", async (e) => {
      try { const res = await apiPost("/api/overlay/settings", { overlay_hotkey: e.target.value }); state.overlayStatus = res.status; if (state.dashboard) state.dashboard.settings = res.settings; showToast("Горячая клавиша сохранена: " + e.target.value); } catch (err) { showToast(err.message, true); }
    });
    const opRange = $("#ov-op-range");
    opRange.addEventListener("input", () => { $("#ov-op-val").textContent = opRange.value + "%"; });
    opRange.addEventListener("change", async () => {
      try { const res = await apiPost("/api/overlay/settings", { overlay_opacity: Number(opRange.value) }); state.overlayStatus = res.status; if (state.dashboard) state.dashboard.settings = res.settings; } catch (err) { showToast(err.message, true); }
    });
    $("#ov-auto-chk").addEventListener("change", async (e) => {
      try { const res = await apiPost("/api/overlay/settings", { overlay_auto_show: e.target.checked }); state.overlayStatus = res.status; if (state.dashboard) state.dashboard.settings = res.settings; } catch (err) { showToast(err.message, true); }
    });
  }
  // ---- WEAPONS ----
  function renderWeapons() {
    const weapons = state.dashboard.weapons || [];
    if (!weapons.length) {
      $("#tab-weapons").innerHTML = '<div class="card empty-state">Нет данных по оружию.</div>';
      return;
    }
    $("#tab-weapons").innerHTML = `
      <div class="grid-3">
        ${weapons.map((w) => `
          <div class="card weapon-card">
            <div class="card-header" style="margin-bottom:0">
              <div class="card-title">${esc(w.name)}</div>
              <span class="tag-pill">${w.kills} киллов</span>
            </div>
            ${w.icon ? `<div class="weapon-art-box"><img class="weapon-art" src="${esc(w.icon)}" alt="${esc(w.name)}"/></div>` : ""}
            <div class="grid-2" style="gap:8px">
              <div><div class="kpi-label">Хедшоты</div><strong class="pos">${w.hs_pct}%</strong></div>
              <div><div class="kpi-label">Ср. урон / килл</div><strong>${w.avg_damage}</strong></div>
            </div>
            <div class="card-sub">Попадания: Голова ${w.head_pct}% • Тело ${w.body_pct}% • Ноги ${w.leg_pct}%</div>
            <div class="split-bar">
              <div class="seg-head" style="width:${w.head_pct}%" title="Голова ${w.head_pct}%"></div>
              <div class="seg-body" style="width:${w.body_pct}%" title="Тело ${w.body_pct}%"></div>
              <div class="seg-leg" style="width:${w.leg_pct}%" title="Ноги ${w.leg_pct}%"></div>
            </div>
          </div>`).join("")}
      </div>
    `;
  }

  // ---- SESSIONS ----
  function renderSessions() {
    const live = state.dashboard.live || {};
    const daily = live.daily || [];
    const sessions = live.sessions || [];
    const maxSec = Math.max(1800, ...daily.map((x) => Number(x.seconds || 0)));

    const barsHtml = daily.length
      ? daily.map((d) => {
          const pct = Math.max(6, Math.round((d.seconds / maxSec) * 100));
          return `
            <div style="display:flex;flex-direction:column;align-items:center;flex:1;gap:6px">
              <div style="font-size:11px;color:var(--text-muted)">${d.hours}ч</div>
              <div style="width:100%;max-width:44px;height:130px;display:flex;align-items:flex-end;background:rgba(255,255,255,0.05);border-radius:6px;overflow:hidden">
                <div style="width:100%;height:${pct}%;background:linear-gradient(180deg,var(--teal),var(--accent));border-radius:6px 6px 0 0"></div>
              </div>
              <div style="font-size:11px;color:var(--text-muted)">${esc(d.day)}</div>
            </div>`;
        }).join("")
      : '<div class="empty-state">Сессий пока не зафиксировано. Запустите Valorant — таймер начнёт считать автоматически.</div>';

    $("#tab-sessions").innerHTML = `
      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">Live-статус процесса VALORANT-Win64-Shipping.exe</div>
            <div class="card-sub">Безопасная проверка списка процессов Windows раз в 10 секунд (без вмешательства в игру и Vanguard)</div>
          </div>
          <div class="kpi-value ${live.running ? "pos" : ""}" id="live-session-timer" style="font-size:20px">
            ${live.running ? fmtDuration(live.current_session_sec) : "Ожидание запуска"}
          </div>
        </div>
      </div>

      <div class="grid-3 section-gap">
        <div class="kpi-card">
          <div class="kpi-label">Наиграно сегодня</div>
          <div class="kpi-value">${fmtDuration(live.today_sec)}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">За последние 7 дней</div>
          <div class="kpi-value">${fmtDuration(live.week_sec)}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Всего по сессиям</div>
          <div class="kpi-value pos">${fmtDuration(live.total_sec)}</div>
        </div>
      </div>

      <div class="card section-gap">
        <div class="card-header"><div class="card-title">Активность по дням</div></div>
        <div style="display:flex;gap:12px;align-items:flex-end;padding-top:10px">${barsHtml}</div>
      </div>

      <div class="card section-gap">
        <div class="card-header"><div class="card-title">История игровых сессий</div></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Начало</th><th>Окончание</th><th>Длительность</th><th>Статус</th></tr></thead>
            <tbody>
              ${sessions.length ? sessions.map((s) => `
                <tr>
                  <td>${fmtDate(s.started_at)}</td>
                  <td>${s.is_active ? "В процессе" : fmtDate(s.ended_at)}</td>
                  <td><strong>${fmtDuration(s.duration_sec)}</strong></td>
                  <td>${s.is_active ? '<span class="pos">Активна</span>' : "Завершена"}</td>
                </tr>`).join("") : '<tr><td colspan="4" class="empty-state">Записей пока нет</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  // ---- PRO & CONFIG ----
  function renderCrosshairSvg(p) {
    if (p.dot) {
      return `<svg width="44" height="44" viewBox="0 0 44 44">
        ${p.outline ? '<circle cx="22" cy="22" r="4" fill="#000"/>' : ""}
        <circle cx="22" cy="22" r="2.6" fill="${p.color}"/>
      </svg>`;
    }
    const len = p.len * 2.2;
    const gap = p.gap * 1.8;
    const stroke = p.outline ? `stroke="#000" stroke-width="1"` : "";
    return `<svg width="44" height="44" viewBox="0 0 44 44">
      <rect x="${21}" y="${22 - gap - len}" width="2" height="${len}" fill="${p.color}" ${stroke}/>
      <rect x="${21}" y="${22 + gap}" width="2" height="${len}" fill="${p.color}" ${stroke}/>
      <rect x="${22 - gap - len}" y="${21}" width="${len}" height="2" fill="${p.color}" ${stroke}/>
      <rect x="${22 + gap}" y="${21}" width="${len}" height="2" fill="${p.color}" ${stroke}/>
    </svg>`;
  }

  function renderPro() {
    const ov = state.dashboard.overview;
    const benches = state.dashboard.benchmarks || [];
    const target = benches.find((b) => b.rank === state.selectedBenchmark) || benches[benches.length - 1] || {};

    const metrics = [
      { label: "K/D", mine: ov.kd, ref: target.kd || 1, fmt: (v) => v.toFixed(2) },
      { label: "HS%", mine: ov.hs_pct, ref: target.hs_pct || 20, fmt: (v) => v.toFixed(1) + "%" },
      { label: "ACS", mine: ov.acs, ref: target.acs || 200, fmt: (v) => Math.round(v) },
      { label: "ADR", mine: ov.adr, ref: target.adr || 130, fmt: (v) => Math.round(v) },
    ];

    const compHtml = metrics.map((m) => {
      const diff = m.mine - m.ref;
      const pct = Math.min(100, Math.round((m.mine / Math.max(0.01, m.ref * 1.25)) * 100));
      const refPct = Math.min(100, Math.round((m.ref / Math.max(0.01, m.ref * 1.25)) * 100));
      return `
        <div class="kpi-card">
          <div class="card-header" style="margin-bottom:6px">
            <span class="kpi-label" style="margin:0">${m.label}</span>
            <span class="${diff >= 0 ? "pos" : "neg"}" style="font-weight:700;font-size:12px">${diff >= 0 ? "+" : ""}${m.fmt(diff)}</span>
          </div>
          <div class="kpi-value" style="font-size:20px">${m.fmt(m.mine)} <span class="card-sub">/ цель ${m.fmt(m.ref)}</span></div>
          <div class="axis-bar" style="margin-top:8px;position:relative;height:8px">
            <div class="axis-fill" style="width:${pct}%;background:${diff >= 0 ? "var(--teal)" : "var(--accent)"}"></div>
            <div style="position:absolute;top:-2px;bottom:-2px;left:${refPct}%;width:2px;background:#fff" title="Цель"></div>
          </div>
        </div>`;
    }).join("");

    const xhairs = (state.dashboard.crosshairs || []).map((x) => `
      <div class="card">
        <div style="display:flex;gap:14px;align-items:center">
          <div class="xhair-preview">${renderCrosshairSvg(x.preview)}</div>
          <div style="flex:1;min-width:0">
            <div class="card-title">${esc(x.name)}</div>
            <div class="card-sub">${esc(x.desc)}</div>
          </div>
        </div>
        <div class="code-box">${esc(x.code)}</div>
        <button class="btn btn-teal btn-sm btn-copy-xhair" data-code="${esc(x.code)}">📋 Скопировать код прицела</button>
      </div>`).join("");

    $("#tab-pro").innerHTML = `
      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">Сравнение с бенчмарками рангов и ПРО (aspas)</div>
            <div class="card-sub">Выберите целевой ранг, чтобы увидеть, чего не хватает для апа</div>
          </div>
          <select class="select" id="bench-select">
            ${benches.map((b) => `<option value="${esc(b.rank)}" ${b.rank === state.selectedBenchmark ? "selected" : ""}>${esc(b.label)}</option>`).join("")}
          </select>
        </div>
        <div class="grid-4">${compHtml}</div>
      </div>

      <div class="card section-gap">
        <div class="card-header">
          <div>
            <div class="card-title">Готовые коды прицелов ПРО-игроков</div>
            <div class="card-sub">В Valorant: Настройки → Прицел → Импорт кода профиля</div>
          </div>
        </div>
        <div class="grid-2">${xhairs}</div>
      </div>
    `;

    $("#bench-select").addEventListener("change", (e) => {
      state.selectedBenchmark = e.target.value;
      renderPro();
    });
    $("#tab-pro").querySelectorAll(".btn-copy-xhair").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const code = btn.dataset.code;
        try {
          await navigator.clipboard.writeText(code);
          showToast("Код прицела скопирован в буфер обмена!");
        } catch {
          showToast("Выделите и скопируйте код вручную", true);
        }
      });
    });
  }

  // ---- SETTINGS ----
  async function connectRiotLocal(feedbackSel) {
    const res = await apiPost("/api/riot-local/sync", {});
    state.dashboard = res.dashboard;
    state.matchesData = null;
    updateGlobalChrome();
    if (state.tab === "settings") renderSettings();
    else renderActiveTab();
    const msg = "Аккаунт подключён" + (res.riot_id ? ": " + res.riot_id : "") + ". Матчей: " + res.synced_matches + " (новых: " + res.new_matches + ").";
    if (feedbackSel && $(feedbackSel)) {
      $(feedbackSel).innerHTML = '<div class="alert alert-ok">' + esc(msg) + "</div>";
    }
    showToast(msg);
    return res;
  }

  function renderSettings() {
    const s = state.dashboard.settings || {};
    $("#tab-settings").innerHTML = `
      <div class="grid-2">
        <div class="card card-riot-local">
          <div class="card-header">
            <div>
              <div class="card-title">Способ 1 — подключение через Riot Client</div>
              <div class="card-sub">Рекомендуется: 1 клик, без паролей и без API-ключей</div>
            </div>
          </div>
          <div class="riot-status" id="riot-local-status">Проверяю Riot Client…</div>
          <div class="peak-row" style="margin-top:10px">
            <span>Аккаунт: <strong id="riot-local-id">${esc(s.riot_id || "определится автоматически")}</strong></span>
            <span>Регион: <strong>${esc((s.region || "eu").toUpperCase())}</strong></span>
          </div>
          <div style="display:flex;gap:10px;margin-top:14px;flex-wrap:wrap">
            <button class="btn btn-primary" id="btn-riot-local-sync">Подключить и синхронизировать</button>
          </div>
          <div id="riot-local-feedback"></div>
        </div>

        <div class="card card-henrik">
          <div class="card-header">
            <div>
              <div class="card-title">Способ 2 — HenrikDev API</div>
              <div class="card-sub">Запасной способ, работает даже при закрытой игре</div>
            </div>
          </div>
          <div class="form-grid">
            <div class="field">
              <label>Riot ID (Имя#Тег)</label>
              <input class="input" id="set-riotid" type="text" placeholder="Например: DemoPlayer#EUW" value="${esc(s.riot_id || "")}"/>
            </div>
            <div class="field">
              <label>Регион</label>
              <select class="select" id="set-region">
                ${["eu", "na", "ap", "kr", "latam", "br"].map((r) => `<option value="${r}" ${(s.region || "eu") === r ? "selected" : ""}>${r.toUpperCase()}</option>`).join("")}
              </select>
            </div>
            <div class="field" style="grid-column:1 / -1">
              <label>API-ключ HenrikDev ${s.has_api_key ? `(сохранён: ${esc(s.api_key_masked)})` : "(не указан)"}</label>
              <input class="input" id="set-apikey" type="password" placeholder="${s.has_api_key ? "Оставьте пустым, чтобы не менять ключ" : "Вставьте ваш HDEV-... ключ"}"/>
            </div>
          </div>
          <div style="display:flex;align-items:center;gap:10px;margin-top:14px;flex-wrap:wrap">
            <button class="btn btn-secondary" id="btn-save-sync">Проверить и синхронизировать</button>
            <button class="btn btn-secondary" id="btn-save-only">Сохранить настройки</button>
            <label style="display:flex;align-items:center;gap:6px;margin-left:auto;cursor:pointer;font-size:13px">
              <input type="checkbox" id="set-demo" ${s.demo_mode ? "checked" : ""}/>
              Демо-режим
            </label>
          </div>
          <div id="settings-feedback"></div>
          <ol style="padding-left:18px;margin-top:14px;display:flex;flex-direction:column;gap:6px;color:var(--text-muted);font-size:12px">
            <li>Бесплатный ключ: <strong style="color:#fff">https://docs.henrikdev.xyz/</strong></li>
            <li>Нужен только если Riot Client закрыт и хочется обновить статистику.</li>
          </ol>
          <div style="margin-top:14px;padding-top:12px;border-top:1px solid var(--border);display:flex;gap:10px;flex-wrap:wrap">
            <a class="btn btn-secondary btn-sm" href="/api/export/json" download>Экспорт JSON</a>
            <a class="btn btn-secondary btn-sm" href="/api/export/sqlite" download>Скачать базу SQLite (.db)</a>
          </div>
        </div>
      </div>
    `;

    refreshRiotLocalStatus();

    $("#btn-riot-local-sync").addEventListener("click", async () => {
      const btn = $("#btn-riot-local-sync");
      btn.disabled = true;
      btn.textContent = "Подключение...";
      try {
        await connectRiotLocal("#riot-local-feedback");
      } catch (err) {
        $("#riot-local-feedback").innerHTML = `<div class="alert alert-err">${esc(err.message)}</div>`;
        showToast(err.message, true);
      } finally {
        if ($("#btn-riot-local-sync")) {
          $("#btn-riot-local-sync").disabled = false;
          $("#btn-riot-local-sync").textContent = "Подключить и синхронизировать";
        }
      }
    });

    const collectPayload = () => ({
      riot_id: $("#set-riotid").value.trim(),
      region: $("#set-region").value,
      api_key: $("#set-apikey").value.trim(),
      demo_mode: $("#set-demo").checked,
    });

    $("#btn-save-only").addEventListener("click", async () => {
      try {
        await apiPost("/api/settings", collectPayload());
        state.matchesData = null;
        await loadDashboard();
  if (_tabParam && document.getElementById("tab-" + _tabParam)) {
    const _b = document.querySelector('.nav-item[data-tab="' + _tabParam + '"]'); if (_b) _b.click();
  }
        $("#settings-feedback").innerHTML = '<div class="alert alert-ok">Настройки сохранены.</div>';
        showToast("Настройки сохранены");
      } catch (err) {
        $("#settings-feedback").innerHTML = `<div class="alert alert-err">${esc(err.message)}</div>`;
      }
    });

    $("#btn-save-sync").addEventListener("click", async () => {
      const btn = $("#btn-save-sync");
      btn.disabled = true;
      btn.textContent = "Синхронизация...";
      $("#settings-feedback").innerHTML = "";
      try {
        const payload = collectPayload();
        payload.demo_mode = false;
        await apiPost("/api/settings", payload);
        const res = await apiPost("/api/sync", { auth_method: "henrik" });
        state.dashboard = res.dashboard;
        state.matchesData = null;
        updateGlobalChrome();
        renderSettings();
        $("#settings-feedback").innerHTML = `<div class="alert alert-ok">Готово! Синхронизировано матчей: ${res.synced_matches} (новых: ${res.new_matches}).</div>`;
        showToast("Статистика успешно обновлена!");
      } catch (err) {
        $("#settings-feedback").innerHTML = `<div class="alert alert-err">${esc(err.message)}</div>`;
        showToast(err.message, true);
      } finally {
        if ($("#btn-save-sync")) {
          $("#btn-save-sync").disabled = false;
          $("#btn-save-sync").textContent = "Проверить и синхронизировать";
        }
      }
    });

    $("#set-demo").addEventListener("change", async (e) => {
      await apiPost("/api/settings", { demo_mode: e.target.checked });
      state.matchesData = null;
      await loadDashboard();
      showToast(e.target.checked ? "Включён демо-режим" : "Переключено на реальный профиль");
    });
  }

  async function refreshRiotLocalStatus() {
    const el = $("#riot-local-status");
    if (!el) return;
    try {
      const st = await apiGet("/api/riot-local/status");
      if (st.running && st.logged_in) {
        el.textContent = st.riot_id ? ("Riot Client обнаружен — " + st.riot_id) : "Riot Client обнаружен";
        el.className = "riot-status ok";
        const idEl = $("#riot-local-id");
        if (idEl && st.riot_id) idEl.textContent = st.riot_id;
      } else if (st.running) {
        el.textContent = st.message || "Riot Client запущен, но вход ещё не выполнен";
        el.className = "riot-status warn";
      } else {
        el.textContent = "Riot Client не запущен";
        el.className = "riot-status off";
      }
    } catch (err) {
      el.textContent = err.message;
      el.className = "riot-status off";
    }
  }

  // ---- Global Events & Bootstrap ----
  function init() {
    $("#nav-list").addEventListener("click", (e) => {
      const btn = e.target.closest(".nav-item");
      if (!btn) return;
      switchTab(btn.dataset.tab);
    });

    $("#btn-connect-profile").addEventListener("click", async () => {
      const btn = $("#btn-connect-profile");
      btn.disabled = true;
      btn.textContent = "Подключение...";
      try {
        await connectRiotLocal(null);
      } catch (err) {
        switchTab("settings");
        showToast(err.message, true);
      } finally {
        btn.disabled = false;
        btn.textContent = "Подключить аккаунт (1 клик)";
      }
    });

    $("#btn-sync").addEventListener("click", async () => {
      const btn = $("#btn-sync");
      btn.disabled = true;
      btn.textContent = "↻ Обновление...";
      try {
        const res = await apiPost("/api/sync", {});
        state.dashboard = res.dashboard;
        state.matchesData = null;
        updateGlobalChrome();
        renderActiveTab();
        showToast(`Обновлено! Матчей: ${res.synced_matches} (новых: ${res.new_matches})`);
      } catch (err) {
        showToast(err.message, true);
      } finally {
        btn.disabled = false;
        btn.textContent = "↻ Синхронизировать";
      }
    });

    const ovTopBtn = $("#btn-overlay-toggle");
    if (ovTopBtn) {
      ovTopBtn.addEventListener("click", async () => {
        try { const res = await apiPost("/api/overlay/control", { action: "toggle" }); state.overlayStatus = res.status; showToast(res.status.visible ? "Оверлей показан (Shift+Tab / Alt+O)" : "Оверлей скрыт"); } catch (err) { showToast(err.message, true); }
      });
    }
    window.addEventListener("message", (ev) => {
      if (ev.data && ev.data.type === "vtp-open-match" && ev.data.match_id) { openMatchModal(ev.data.match_id); }
    });
    setInterval(async () => {
      try { const pm = await apiGet("/api/overlay/pending-match"); if (pm && pm.match_id) openMatchModal(pm.match_id); } catch {}
    }, 3000);
    $("#modal-close").addEventListener("click", () => $("#match-modal").classList.add("hidden"));
    $("#modal-open-review").addEventListener("click", () => { if (state.modalMatchId) openMatchReview(state.modalMatchId); });
    $("#match-modal").addEventListener("click", (e) => {
      if (e.target.id === "match-modal") $("#match-modal").classList.add("hidden");
    });
    $("#scout-close").addEventListener("click", () => $("#scout-modal").classList.add("hidden"));
    $("#scout-modal").addEventListener("click", (e) => {
      if (e.target.id === "scout-modal") $("#scout-modal").classList.add("hidden");
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        if (!$("#scout-modal").classList.contains("hidden")) $("#scout-modal").classList.add("hidden");
        else $("#match-modal").classList.add("hidden");
      }
    });

    loadDashboard().then(() => {
      const tab = new URLSearchParams(window.location.search).get("tab");
      if (tab) {
        const b = document.querySelector('.nav-item[data-tab="' + tab + '"]');
        if (b) b.click();
      }
    }).catch((err) => showToast(err.message, true));

    // Tick live session clock every second & poll /api/sessions every 15s
    setInterval(updateLivePill, 1000);
    setInterval(async () => {
      try {
        const s = await apiGet("/api/sessions");
        syncLiveClock(s.live);
        if (state.dashboard) state.dashboard.live = s.live;
      } catch {
        // ignore transient poll errors
      }
    }, 15000);
  }

  document.addEventListener("DOMContentLoaded", init);
})();
