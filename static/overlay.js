(function () {
  "use strict";
  const qs = new URLSearchParams(window.location.search);
  const isPreview = qs.get("preview") === "1";
  if (isPreview) document.body.classList.add("preview-mode");

  const esc = (s) => String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");

  const state = {
    mode: qs.get("mode") || "loading",
    agentMetric: "winrate",
    pmMetric: "damage",
    data: null,
  };

  function wlHtml(list) {
    const arr = (list || []).slice(0, 5);
    while (arr.length < 5) arr.push("");
    return '<div class="wl-row">' + arr.map((x) => {
      if (x === "W") return '<span class="wl-sq w">W</span>';
      if (x === "L") return '<span class="wl-sq l">L</span>';
      return '<span class="wl-sq n">-</span>';
    }).join("") + "</div>";
  }

  function hotkeyHtml(hk) {
    const parts = String(hk || "Shift+Tab").split("+");
    return parts.map((p) => "<kbd>" + esc(p.trim()) + "</kbd>").join("");
  }

  function renderLoading(d) {
    const ld = d.loading || {};
    const allies = ld.allies || [];
    const enemies = ld.enemies || [];
    if (!allies.length && !enemies.length) {
      return '<div class="ov-empty">Нет данных о составе катки. Сыграйте матч или синхронизируйте профиль.</div>';
    }
    const card = (p, isEnemy) => {
      const cls = "p-banner" + (p.is_me ? " is-me" : "") + (isEnemy ? " enemy" : "");
      const display = p.is_me ? ("Me (" + esc(p.agent) + ")") : esc(p.name);
      return '<div class="' + cls + '">' +
        '<div class="p-banner-top">' +
          '<div class="p-agent-box">' + (p.agent_icon ? '<img src="' + esc(p.agent_icon) + '" alt="' + esc(p.agent) + '"/>' : "") + '</div>' +
          '<div class="p-stats-box">' +
            (p.rank_icon ? '<img class="p-rank-ico" src="' + esc(p.rank_icon) + '" alt="' + esc(p.rank_name) + '" title="' + esc(p.rank_name) + '"/>' : '<div></div>') +
            '<div class="p-col">' +
              '<div class="p-big">' + p.winrate + '% Win Rate</div>' +
              '<div class="p-sub">' + p.hs_pct + '% HS</div>' +
              wlHtml(p.recent_wl) +
            '</div>' +
            '<div class="p-col">' +
              '<div class="p-big gold">' + Number(p.kda || 0).toFixed(2) + ' KDA</div>' +
              '<div class="p-sub">' + p.adr + ' ADR</div>' +
              '<div class="p-sub">' + p.acs + ' Avg. Score</div>' +
            '</div>' +
            '<div class="p-lvl-hex" title="Уровень аккаунта">' + (p.account_level || "—") + '</div>' +
          '</div>' +
        '</div>' +
        '<div class="p-banner-foot">' +
          '<span>' + display + '</span>' +
          '<span class="p-foot-right">' + esc(p.role || "") + (p.role ? " • " : "") + esc(p.agent) + '</span>' +
        '</div>' +
      '</div>';
    };

    const allyTitle = ld.side_label === "ATTACKING" ? "ATTACKING" : "DEFENDING";
    const enemyTitle = ld.side_label === "ATTACKING" ? "DEFENDING" : "ATTACKING";
    const single = !enemies.length;
    return '<div class="load-wrap' + (single ? " single-col" : "") + '">' +
      '<div class="side-col">' +
        '<div class="side-header"><div class="side-title">' + allyTitle + '</div><div class="side-divider"><span class="side-diamond"></span></div></div>' +
        allies.map((p) => card(p, false)).join("") +
      '</div>' +
      (enemies.length ? (
        '<div class="side-col">' +
          '<div class="side-header"><div class="side-title enemy">' + enemyTitle + '</div><div class="side-divider"><span class="side-diamond"></span></div></div>' +
          enemies.map((p) => card(p, true)).join("") +
        '</div>'
      ) : "") +
    '</div>';
  }

  function renderAgents(d) {
    const ag = d.agents || {};
    const top = ag.top_agent || {};
    const list = (ag.agents || []).slice();
    const m = state.agentMetric;
    list.sort((a, b) => Number(b[m] || 0) - Number(a[m] || 0));
    const hk = (d.settings && d.settings.hotkey) || "Shift+Tab";
    return '<div class="blitz-card">' +
      '<div class="blitz-head">' +
        '<div class="blitz-brand"><img src="/icon.svg" class="ov-logo" alt="V"/><span>VALORANT TRACKER</span></div>' +
        '<div class="ov-kbd-group">' + hotkeyHtml(hk) + '</div>' +
      '</div>' +
      '<div class="ag-hero">' +
        '<div class="ag-hero-top">' +
          (top.icon ? '<img class="ag-hero-ico" src="' + esc(top.icon) + '" alt="' + esc(top.agent) + '"/>' : "") +
          '<div><div class="ag-hero-name">' + esc(top.agent || "Агент") + '</div>' + wlHtml(ag.recent_wl) + '</div>' +
        '</div>' +
        '<div class="ag-metrics">' +
          '<div><div class="ag-m-val teal">' + ag.winrate + '%</div><div class="ag-m-lbl">Win Rate</div></div>' +
          '<div><div class="ag-m-val gold">' + Number(ag.kda || 0).toFixed(2) + '</div><div class="ag-m-lbl">KDA</div></div>' +
          '<div><div class="ag-m-val">' + ag.avg_score + '</div><div class="ag-m-lbl">Avg. Score</div></div>' +
        '</div>' +
      '</div>' +
      '<div class="seg-bar">' +
        '<button class="seg-btn' + (m === "winrate" ? " active" : "") + '" data-agm="winrate">Win %</button>' +
        '<button class="seg-btn' + (m === "kd" ? " active" : "") + '" data-agm="kd">KD</button>' +
        '<button class="seg-btn' + (m === "acs" ? " active" : "") + '" data-agm="acs">Avg. Score</button>' +
      '</div>' +
      '<div class="ag-list">' +
        (list.map((a) => {
          const val = m === "winrate" ? (a.winrate + "%") : (m === "kd" ? Number(a.kd).toFixed(2) : a.acs);
          return '<div class="ag-row">' +
            '<div class="ag-row-l">' +
              (a.icon ? '<img src="' + esc(a.icon) + '" alt="' + esc(a.agent) + '"/>' : "") +
              '<div><div class="ag-row-name">' + esc(a.agent) + '</div><div class="ag-row-sub">' + a.matches + ' MATCHES</div></div>' +
            '</div>' +
            '<div class="ag-row-r"><div class="ag-row-val">' + val + '</div><div class="ag-row-wl">' + a.wins + 'W-' + a.losses + 'L</div></div>' +
          '</div>';
        }).join("") || '<div class="ov-empty">Нет сыгранных агентов.</div>') +
      '</div>' +
    '</div>';
  }

  function renderPostmatch(d) {
    const pm = d.postmatch;
    if (!pm) return '<div class="ov-empty">Нет завершённых матчей для сводки.</div>';
    const m = state.pmMetric;
    const curVal = (pm.this_match && pm.this_match[m]) || 0;
    const avgVal = (pm.recent_avg && pm.recent_avg[m]) || 0;
    const suffix = m === "hs" ? "%" : "";
    const isUp = Number(curVal) >= Number(avgVal);
    const bars = (pm.comparisons && pm.comparisons[m]) || [];
    const maxV = Math.max(1, ...bars.map((b) => Number(b.value || 0)));
    const hk = (d.settings && d.settings.hotkey) || "Shift+Tab";
    const isWin = pm.result === "WIN";

    return '<div class="blitz-card pm-card">' +
      '<div class="blitz-head">' +
        '<div class="blitz-brand"><img src="/icon.svg" class="ov-logo" alt="V"/><span>VALORANT TRACKER</span></div>' +
        '<div class="ov-kbd-group">' + hotkeyHtml(hk) + '</div>' +
      '</div>' +
      '<div class="pm-top">' +
        '<div class="pm-agent">' +
          (pm.agent_icon ? '<img src="' + esc(pm.agent_icon) + '" alt="' + esc(pm.agent) + '"/>' : "") +
          '<div><div class="pm-res ' + (isWin ? "win" : "loss") + '">' + (isWin ? "Victory" : "Defeat") + '</div>' +
          '<div class="pm-mode">' + esc(pm.mode) + ' • ' + esc(pm.map_name) + '</div></div>' +
        '</div>' +
        '<button class="pm-btn" id="ov-open-match" data-mid="' + esc(pm.match_id) + '">View Post Match ↗</button>' +
      '</div>' +
      '<div class="seg-bar">' +
        '<button class="seg-btn' + (m === "damage" ? " active" : "") + '" data-pmm="damage">Damage</button>' +
        '<button class="seg-btn' + (m === "cs" ? " active" : "") + '" data-pmm="cs">Combat Score</button>' +
        '<button class="seg-btn' + (m === "hs" ? " active" : "") + '" data-pmm="hs">Headshot</button>' +
      '</div>' +
      '<div class="pm-vs-box">' +
        '<div><div class="pm-vs-num">' + curVal + suffix + '<span class="' + (isUp ? "pm-up" : "pm-down") + '">' + (isUp ? "▲" : "▼") + '</span></div><div class="pm-vs-lbl">THIS MATCH</div></div>' +
        '<div class="pm-vs-badge"><span>VS</span></div>' +
        '<div><div class="pm-vs-num">' + avgVal + suffix + '</div><div class="pm-vs-lbl">RECENT 20 AVG.</div></div>' +
      '</div>' +
      '<div class="pm-bars">' +
        bars.map((b) => {
          const pct = Math.max(8, Math.min(100, Math.round((Number(b.value || 0) / maxV) * 100)));
          return '<div class="pm-bar-row' + (b.is_me ? " is-me" : "") + '">' +
            (b.icon ? '<img src="' + esc(b.icon) + '" alt=""/>' : '<span></span>') +
            '<span class="pm-bar-name">' + esc(b.label) + '</span>' +
            '<div class="pm-track"><div class="pm-fill" style="width:' + pct + '%"></div></div>' +
            '<span class="pm-val">' + b.value + suffix + '</span>' +
          '</div>';
        }).join("") +
      '</div>' +
    '</div>';
  }

  function renderHud(d) {
    const h = d.hud || {};
    const bm = h.benchmarks || { cs: 230, kill: 1.2, hs: 22, dmg: 150 };
    const segs = (val, ref) => {
      const filled = Math.max(1, Math.min(4, Math.round((Number(val || 0) / Math.max(0.1, ref)) * 3)));
      return '<div class="hud-seg">' + [1, 2, 3, 4].map((i) => '<span class="' + (i <= filled ? "on" : "") + '"></span>').join("") + "</div>";
    };
    const sb = (h.scoreboard || []).slice(0, 10);
    return '<div class="hud-stage">' +
      '<div class="hud-box hud-stats">' +
        '<div class="hud-title">TRACKER PRO</div>' +
        '<div class="hud-stat-row"><span class="hud-stat-lbl">CS</span><span class="hud-stat-val">' + (h.cs || 0) + '</span>' + segs(h.cs, bm.cs) + '</div>' +
        '<div class="hud-stat-row"><span class="hud-stat-lbl">K/D</span><span class="hud-stat-val">' + (h.kill || 0) + '</span>' + segs(h.kill, bm.kill) + '</div>' +
        '<div class="hud-stat-row"><span class="hud-stat-lbl">HS</span><span class="hud-stat-val">' + (h.hs || 0) + '%</span>' + segs(h.hs, bm.hs) + '</div>' +
        '<div class="hud-stat-row"><span class="hud-stat-lbl">DMG</span><span class="hud-stat-val">' + (h.dmg || 0) + '</span>' + segs(h.dmg, bm.dmg) + '</div>' +
      '</div>' +
      '<div class="hud-box hud-sb">' +
        '<div class="hud-sb-head"><span>SCOREBOARD</span><span>CS</span></div>' +
        sb.map((p) => '<div class="hud-sb-row' + (p.is_me ? " is-me" : "") + '">' +
          (p.agent_icon ? '<img src="' + esc(p.agent_icon) + '" alt=""/>' : '<span></span>') +
          '<span>' + esc(p.agent || p.name) + '</span>' +
          '<span class="hud-sb-cs">' + p.cs + '</span>' +
        '</div>').join("") +
      '</div>' +
    '</div>';
  }

  function render() {
    const root = document.getElementById("ov-root");
    const stage = document.getElementById("ov-stage");
    const badge = document.getElementById("ov-live-badge");
    const kbd = document.getElementById("ov-kbd-group");
    const d = state.data;
    if (!d) return;

    root.className = "ov-root mode-" + state.mode;
    document.querySelectorAll(".ov-tab").forEach((b) => {
      b.classList.toggle("active", b.dataset.mode === state.mode);
    });
    const ld = d.loading || {};
    badge.textContent = ld.source_label || (d.is_live ? "LIVE" : "Предпросмотр");
    badge.className = "ov-live-badge" + (d.is_live ? " live" : "");
    kbd.innerHTML = hotkeyHtml((d.settings && d.settings.hotkey) || "Shift+Tab");

    if (state.mode === "loading") stage.innerHTML = renderLoading(d);
    else if (state.mode === "agents") stage.innerHTML = renderAgents(d);
    else if (state.mode === "postmatch") stage.innerHTML = renderPostmatch(d);
    else stage.innerHTML = renderHud(d);

    stage.querySelectorAll("[data-agm]").forEach((btn) => {
      btn.addEventListener("click", () => { state.agentMetric = btn.dataset.agm; render(); });
    });
    stage.querySelectorAll("[data-pmm]").forEach((btn) => {
      btn.addEventListener("click", () => { state.pmMetric = btn.dataset.pmm; render(); });
    });
    const openBtn = document.getElementById("ov-open-match");
    if (openBtn) {
      openBtn.addEventListener("click", () => {
        const mid = openBtn.dataset.mid;
        if (!mid) return;
        if (isPreview && window.parent && window.parent !== window) {
          window.parent.postMessage({ type: "vtp-open-match", match_id: mid }, "*");
          return;
        }
        fetch("/api/overlay/control", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "open_match", match_id: mid }),
        }).catch(() => {});
      });
    }
  }

  async function refresh() {
    try {
      const r = await fetch("/api/overlay/data?live=" + (isPreview ? "0" : "1"));
      const data = await r.json();
      if (data && data.ok) {
        state.data = data;
        // Auto-sync mode when changed from main app
        if (!isPreview && data.settings && data.settings.mode && !qs.get("lock")) {
          if (data.is_live && data.phase === "PREGAME") state.mode = "agents";
          else if (data.is_live && data.phase === "INGAME") state.mode = "loading";
        }
        render();
      }
    } catch (_e) {}
  }

  document.querySelectorAll(".ov-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.mode = btn.dataset.mode;
      render();
      if (!isPreview) {
        fetch("/api/overlay/control", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "mode", mode: state.mode }),
        }).catch(() => {});
      }
    });
  });

  const closeBtn = document.getElementById("ov-close");
  if (closeBtn) {
    if (isPreview) closeBtn.style.display = "none";
    closeBtn.addEventListener("click", () => {
      fetch("/api/overlay/control", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "hide" }),
      }).catch(() => {});
    });
  }

  window.addEventListener("message", (ev) => {
    if (ev.data && ev.data.type === "vtp-overlay-mode" && ev.data.mode) {
      state.mode = ev.data.mode;
      render();
    }
  });

  refresh();
  setInterval(refresh, isPreview ? 15000 : 5000);
})();
