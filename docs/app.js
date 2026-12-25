/* Shannon Daemon Method — Dashboard Client Logic
   Read-only static dashboard. All timestamps pinned to UTC and MYT (UTC+8). */

(function () {
  "use strict";

  const STORAGE_KEY = "shannon_daemon_calc_v1";
  const DEFAULTS = { btc: 1, usdt: 46000, feePct: 0.15, mode: "live" };

  let latestData = null;
  let calcState = loadCalcState();

  function loadCalcState() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return { ...DEFAULTS };
      const parsed = JSON.parse(raw);
      return {
        btc: Number.isFinite(Number(parsed.btc)) && Number(parsed.btc) >= 0 ? Number(parsed.btc) : DEFAULTS.btc,
        usdt: Number.isFinite(Number(parsed.usdt)) && Number(parsed.usdt) >= 0 ? Number(parsed.usdt) : DEFAULTS.usdt,
        feePct: Number.isFinite(Number(parsed.feePct)) && Number(parsed.feePct) >= 0 ? Number(parsed.feePct) : DEFAULTS.feePct,
        mode: parsed.mode === "example" ? "example" : "live",
      };
    } catch {
      return { ...DEFAULTS };
    }
  }

  function saveCalcState() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(calcState));
    } catch {
      // ignore storage errors in private browsing
    }
  }

  function el(id) {
    return document.getElementById(id);
  }

  function setText(id, val) {
    const node = el(id);
    if (node) node.textContent = String(val);
  }

  function fmtUSD(n, decimals = 2) {
    if (n === null || n === undefined || !Number.isFinite(Number(n))) return "—";
    return "$" + Number(n).toLocaleString("en-US", {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    });
  }

  function fmtNum(n, decimals = 2) {
    if (n === null || n === undefined || !Number.isFinite(Number(n))) return "—";
    return Number(n).toLocaleString("en-US", {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    });
  }

  function fmtSignedPct(n, decimals = 2) {
    if (n === null || n === undefined || !Number.isFinite(Number(n))) return "—";
    const num = Number(n);
    const sign = num > 0 ? "+" : "";
    return sign + num.toFixed(decimals) + "%";
  }

  function makeCell(text, cls, isHeader = false) {
    const cell = document.createElement(isHeader ? "th" : "td");
    if (isHeader) cell.scope = "row";
    if (cls) cell.className = cls;
    cell.textContent = String(text);
    return cell;
  }

  function setBadge(node, text, kind) {
    if (!node) return;
    node.textContent = text;
    node.className = "badge badge-" + kind;
  }

  function statusBadgeKind(status) {
    if (status === "SETUP_READY" || status === "ROTATION_ACTIVE") return "ok";
    if (status === "WATCH" || status === "RETEST_WINDOW") return "warn";
    if (status === "PAUSED" || status === "BLOCKED_DISRUPTION") return "danger";
    return "info";
  }

  function computeSizing(btc, usdt, feePct, ref) {
    const fee = Math.max(0, Math.min(0.05, feePct / 100));
    const { A, M, R, S } = ref;
    const B = S * Math.pow(1 - fee, 2);
    const gainPerBtc = B - M;
    const riskPerBtc = R - B;
    const priceInBand = M < S && S < A;
    const rrRatio = riskPerBtc > 0 ? gainPerBtc / riskPerBtc : null;
    const rrOk = gainPerBtc > 0 && riskPerBtc > 0 && rrRatio !== null && rrRatio >= 2.0;

    const E = usdt + btc * S;
    const cap10pct = 0.10 * btc;
    const cap10k = S > 0 ? 10000 / S : 0;
    const capRisk = riskPerBtc > 0 ? (0.005 * E) / riskPerBtc : 0;

    let qtyRaw = 0;
    let bindingCap = "N/A (check levels)";
    if (gainPerBtc > 0 && riskPerBtc > 0 && S > 0) {
      qtyRaw = Math.min(cap10pct, cap10k, capRisk);
      if (cap10k <= cap10pct && cap10k <= capRisk) bindingCap = "10,000 USDT cap";
      else if (cap10pct <= cap10k && cap10pct <= capRisk) bindingCap = "10% free BTC cap";
      else bindingCap = "0.5% E / (R−B) cap";
    }
    const qtyBtc = Math.floor(qtyRaw * 1e5 + 1e-12) / 1e5;
    const netProceeds = qtyBtc * S * (1 - fee);

    return {
      A, M, R, S, fee, B, E, rrRatio, rrOk, priceInBand, qtyBtc, netProceeds, bindingCap,
    };
  }

  function getActiveSizingRef() {
    if (!latestData) return { A: 162000, M: 145000, R: 165000, S: 160000, label: "Spec Example" };
    if (calcState.mode === "example") {
      return { A: 162000, M: 145000, R: 165000, S: 160000, label: "Spec Example" };
    }
    const live = latestData.p22_1.live_sizing;
    if (live) {
      return { A: live.A, M: live.M, R: live.R, S: live.S, label: "Active Setup" };
    }
    const nextLv = latestData.p22_1.levels_next_day;
    const dClose = latestData.p22_1.latest_daily_candle.close;
    // When idle below ATH, show indicative reference using R = next_A and S = latest close
    return { A: nextLv.A, M: nextLv.M, R: nextLv.A, S: dClose, label: "Live Context (no setup)" };
  }

  function renderCalculator() {
    const inpBtc = el("inp-btc");
    const inpUsdt = el("inp-usdt");
    const inpFee = el("inp-fee");
    if (document.activeElement !== inpBtc) inpBtc.value = String(calcState.btc);
    if (document.activeElement !== inpUsdt) inpUsdt.value = String(calcState.usdt);
    if (document.activeElement !== inpFee) inpFee.value = String(calcState.feePct);

    el("mode-live-btn").classList.toggle("active", calcState.mode === "live");
    el("mode-example-btn").classList.toggle("active", calcState.mode === "example");

    const ref = getActiveSizingRef();
    const res = computeSizing(calcState.btc, calcState.usdt, calcState.feePct, ref);

    setText(
      "calc-ref-prices",
      `${ref.label}: A ${fmtUSD(ref.A, 0)} · M ${fmtUSD(ref.M, 0)} · R ${fmtUSD(ref.R, 0)} · S ${fmtUSD(ref.S, 0)}`
    );
    setText("out-E", fmtUSD(res.E));
    setText("out-B", fmtUSD(res.B));

    const rrEl = el("out-rr");
    if (res.rrRatio !== null && Number.isFinite(res.rrRatio)) {
      rrEl.textContent = `${res.rrRatio.toFixed(2)} : 1 (${res.rrOk && res.priceInBand ? "PASS" : "FAIL"})`;
      rrEl.className = "mono " + (res.rrOk && res.priceInBand ? "text-pos" : "text-neg");
    } else {
      rrEl.textContent = "N/A";
      rrEl.className = "mono";
    }

    setText("out-qty", `${res.qtyBtc.toFixed(5)} BTC`);
    setText("out-net", fmtUSD(res.netProceeds));
    setText("out-cap", res.bindingCap);

    updatePacketPreview();
  }

  function buildDataPacket() {
    if (!latestData) return "Data not loaded yet.";
    const d = latestData;
    const p1 = d.p22_1;
    const p2 = d.p22_2;
    const bt = d.backtest;
    const lc = p1.latest_daily_candle;
    const lv = p1.levels_next_day;
    const lvC = p1.levels_candidate_day;
    const ft = p2.flush_timer;
    const ath = p2.latest_ath;
    const br = p2.base_rates;
    const ref = getActiveSizingRef();
    const sz = computeSizing(calcState.btc, calcState.usdt, calcState.feePct, ref);

    const lastH4 = p1.recent_h4 && p1.recent_h4.length ? p1.recent_h4[p1.recent_h4.length - 1] : null;
    const h4Line = lastH4
      ? `${lastH4.close_utc} / ${lastH4.close_myt} | O ${fmtNum(lastH4.open)} H ${fmtNum(lastH4.high)} L ${fmtNum(lastH4.low)} C ${fmtNum(lastH4.close)} | Taker-Buy ${lastH4.taker_buy_share_pct ?? "N/A"}%`
      : "Unavailable";

    const lines = [
      `=== SHANNON DAEMON METHOD — AI DATA PACKET ===`,
      `Pack #: #${d.pack_number}`,
      `Generated (UTC): ${d.generated_at_utc}`,
      `Generated (MYT): ${d.generated_at_myt}`,
      `Strategy: Shannon Daemon Method (Codename for Asymmetric BTC Failed-Breakout Rotation v1.0 — NOT classic 50/50 Shannon's Demon rebalancing)`,
      `Venue / Pair / Mode: ${d.venue} | ${d.symbol} | ${d.mode}`,
      `Data Health: ${d.data_health.status}${d.data_health.issues.length ? " — " + d.data_health.issues.join("; ") : ""}`,
      ``,
      `[P22.1 — FAILED BREAKOUT STRATEGY v1.0]`,
      `Overall Status: ${p1.status}`,
      `Reason: ${p1.status_reason}`,
      `Latest Completed 1d (UTC): ${lc.date_utc} (closed ${lc.close_myt}) | O ${fmtNum(lc.open)} H ${fmtNum(lc.high)} L ${fmtNum(lc.low)} C ${fmtNum(lc.close)} | Taker-Buy ${lc.taker_buy_share_pct ?? "N/A"}%`,
      `Candidate-Day Levels (${lc.date_utc}): A ${fmtUSD(lvC.A)} | M ${fmtUSD(lvC.M)} | 1.10×M ${fmtUSD(lvC.ext_10_level)}`,
      `Next-Day Levels: A ${fmtUSD(lv.A)} (${fmtSignedPct(lv.dist_to_A_pct)}) | M ${fmtUSD(lv.M)} (${fmtSignedPct(lv.dist_to_M_pct)}) | 1.10×M ${fmtUSD(lv.ext_10_level)}`,
      `Latest Completed 4h: ${h4Line}`,
      `Gates: Breakout=${p1.gates.daily_breakout} | FailedClose=${p1.gates.daily_failed_close} | CrashClear=${p1.gates.crash_warning_clear} | DataOK=${p1.gates.data_health_ok} | NotPaused=${p1.gates.not_paused}`,
      `Calculator (${ref.label}): BTC=${calcState.btc} | USDT=${calcState.usdt} | Fee=${calcState.feePct}%/leg | E=${fmtUSD(sz.E)} | B=${fmtUSD(sz.B)} | R:R=${sz.rrRatio !== null ? sz.rrRatio.toFixed(2) : "N/A"} | MaxSell=${sz.qtyBtc.toFixed(5)} BTC (${sz.bindingCap})`,
      ``,
      `[P22.2 — ATH & CRASH EARLY-WARNING]`,
      `Crash Warning: ${ft.state} (Blocks P22.1 sales: ${ft.active})`,
      `Reason: ${ft.reason}`,
      `Latest Binance ATH: ${fmtUSD(ath.high)} on ${ath.date_utc} (${ath.days_since}d ago) | Current Drawdown: ${fmtSignedPct(ath.drawdown_pct)}`,
      `Lowest Since ATH: ${fmtUSD(ath.lowest_since_price)} on ${ath.lowest_since_date_utc} (${fmtSignedPct(ath.max_drawdown_since_ath_pct)} vs ATH | ${fmtSignedPct(ath.lowest_vs_69k_pct)} vs 2021 $69k high)`,
      `10-Day Flush Levels: -10% close ${fmtUSD(ft.close_minus_10_level)} (D3-8) | -17% wick ${fmtUSD(ft.wick_minus_17_level)} (D4-9) | -44% wick ${fmtUSD(ft.wick_minus_44_level)}`,
      `Historical Base Rates (${p2.total_record_days} ATH days): D3-8 -10% close ${br.first_10pct_close_d3_8.record.hits}/${br.first_10pct_close_d3_8.record.total} (${br.first_10pct_close_d3_8.record.pct}%) vs ${br.first_10pct_close_d3_8.other.pct}% ordinary | Both timing tests ${br.both_timing_tests.record.hits}/${br.both_timing_tests.record.total} (${br.both_timing_tests.record.pct}%) vs ${br.both_timing_tests.other.pct}% | Return < prior ATH in 21d: ${br.return_below_prior_ath.within_21d_all.hits}/${br.return_below_prior_ath.within_21d_all.total} (${br.return_below_prior_ath.within_21d_all.pct}%) | Eventually: ${br.return_below_prior_ath.eventually_all.hits}/${br.return_below_prior_ath.eventually_all.total}`,
      ``,
      `[EXACT v1.0 BACKTEST — CANDLE-OPEN SIMULATION (${bt.range_start_utc} to ${bt.range_end_utc} UTC)]`,
      `Base (0.15%/leg): ${bt.base.trades_executed} trades (${bt.base.distinct_rally_episodes} episodes) | W/L ${bt.base.wins}/${bt.base.losses} | End ${bt.base.end_btc.toFixed(6)} BTC (${fmtSignedPct(bt.base.net_btc_pct, 3)}) | Worst ${fmtSignedPct(bt.base.worst_trade_btc_pct, 3)} | ${bt.base.total_days_in_usdt}d in USDT`,
      `Doubled Cost (0.30%/leg): ${bt.doubled_cost.trades_executed} trades | End ${bt.doubled_cost.end_btc.toFixed(6)} BTC (${fmtSignedPct(bt.doubled_cost.net_btc_pct, 3)})`,
      `Delayed Fill (+1 bar): ${bt.delayed_fill.trades_executed} trades | End ${bt.delayed_fill.end_btc.toFixed(6)} BTC (${fmtSignedPct(bt.delayed_fill.net_btc_pct, 3)})`,
      ``,
      `[AI Q&A PROMPT]`,
      `Please review Pack #${d.pack_number} using UTC and MYT (UTC+8) timestamps only. Tell me: (1) whether any action is due right now under P22.1 v1.0, (2) what P22.2 crash risk says, (3) exact price levels to watch at the next 08:00 MYT (00:00 UTC) close, and (4) any risks or edge caveats.`,
      `=== END PACKET #${d.pack_number} ===`,
    ];
    return lines.join("\n");
  }

  function updatePacketPreview() {
    if (!latestData) return;
    setText("packet-preview-meta", `Pack #${latestData.pack_number} · ${latestData.generated_at_utc}`);
    setText("packet-preview-text", buildDataPacket());
  }

  async function copyPacket() {
    const text = buildDataPacket();
    const statusEl = el("copy-status");
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        const ta = document.createElement("textarea");
        ta.value = text;
        ta.setAttribute("readonly", "");
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        document.body.removeChild(ta);
      }
      statusEl.textContent = `Copied Pack #${latestData ? latestData.pack_number : ""} ✓`;
    } catch {
      statusEl.textContent = "Copy failed — open preview below to copy manually.";
    }
    setTimeout(() => {
      statusEl.textContent = "";
    }, 3500);
  }

  function renderDashboard(data) {
    latestData = data;
    const p1 = data.p22_1;
    const p2 = data.p22_2;
    const bt = data.backtest;

    // Top bar
    setBadge(el("top-status-badge"), p1.status.replaceAll("_", " "), statusBadgeKind(p1.status));
    const cwState = p2.flush_timer.state;
    setBadge(
      el("top-crash-badge"),
      cwState,
      cwState === "ACTIVE" ? "danger" : cwState === "WATCH" ? "warn" : "ok"
    );
    setBadge(
      el("top-health-badge"),
      data.data_health.status,
      data.data_health.ok ? "ok" : "warn"
    );
    setText("top-pack-num", `Pack #${data.pack_number}`);
    setText("top-updated-utc", data.generated_at_utc);
    setText("top-updated-myt", data.generated_at_myt);

    // P22.1 KPIs
    const lc = p1.latest_daily_candle;
    const lv = p1.levels_next_day;
    setText("p22-1-reason", p1.status_reason);
    setText("kpi-close", fmtUSD(lc.close));
    setText("kpi-close-meta", `${lc.date_utc} · closed ${lc.close_myt}`);
    setText("kpi-ath-a", fmtUSD(lv.A));
    setText("kpi-dist-a", `${fmtSignedPct(lv.dist_to_A_pct)} from A`);
    setText("kpi-sma-m", fmtUSD(lv.M));
    setText("kpi-dist-m", `${fmtSignedPct(lv.dist_to_M_pct)} from M`);
    setText("kpi-ext-10", fmtUSD(lv.ext_10_level));
    setText("kpi-ext-meta", lc.high >= lv.ext_10_level ? "High reached ≥ 1.10×M" : "High below 1.10×M");

    // Checklist
    const list = el("rule-checklist");
    list.replaceChildren();
    for (const item of p1.checklist) {
      const li = document.createElement("li");
      li.className = "check-item";
      const badge = document.createElement("span");
      const kind =
        item.state === "PASS" ? "ok" : item.state === "FAIL" ? "danger" : item.state === "WAIT" ? "warn" : "neutral";
      setBadge(badge, item.state, kind);
      badge.classList.add("check-state");

      const body = document.createElement("div");
      const title = document.createElement("span");
      title.className = "check-title";
      title.textContent = `${item.step}. ${item.name}`;
      const detail = document.createElement("span");
      detail.className = "check-detail";
      detail.textContent = item.detail;
      body.append(title, detail);

      li.append(badge, body);
      list.appendChild(li);
    }

    // Recent 4h table
    const h4Body = el("h4-tbody");
    h4Body.replaceChildren();
    const bars = [...(p1.recent_h4 || [])].reverse();
    for (const b of bars) {
      const tr = document.createElement("tr");
      const tbCls =
        b.taker_buy_share_pct === null
          ? "num mono"
          : b.taker_buy_share_pct < 50
          ? "num mono text-neg"
          : "num mono text-pos";
      tr.append(
        makeCell(b.close_utc, "mono", true),
        makeCell(b.close_myt, "mono"),
        makeCell(fmtNum(b.open), "num mono"),
        makeCell(fmtNum(b.high), "num mono"),
        makeCell(fmtNum(b.low), "num mono"),
        makeCell(fmtNum(b.close), "num mono"),
        makeCell(fmtNum(b.volume, 2), "num mono"),
        makeCell(b.taker_buy_share_pct !== null ? `${b.taker_buy_share_pct.toFixed(1)}%` : "—", tbCls)
      );
      h4Body.appendChild(tr);
    }

    // P22.2 KPIs
    const ath = p2.latest_ath;
    const ft = p2.flush_timer;
    setText("p22-2-reason", ft.reason);
    setText("p2-ath-price", fmtUSD(ath.high));
    setText("p2-ath-date", `${ath.date_utc} UTC (${p2.total_record_days} total record days)`);
    setText("p2-drawdown", fmtSignedPct(ath.drawdown_pct));
    setText("p2-days-since", `${ath.days_since} days since ATH`);
    setText("p2-low-since", fmtUSD(ath.lowest_since_price));
    setText(
      "p2-low-meta",
      `${ath.lowest_since_date_utc} · ${fmtSignedPct(ath.lowest_vs_69k_pct)} vs $69k`
    );
    setText("p2-flush-state", ft.state);
    setText(
      "p2-flush-levels",
      `-10% close ${fmtUSD(ft.close_minus_10_level, 0)} · -17% wick ${fmtUSD(ft.wick_minus_17_level, 0)}`
    );

    // P22.2 Base rates table
    const br = p2.base_rates;
    const rBody = el("rates-tbody");
    rBody.replaceChildren();
    const rateRows = [
      [
        "First −10% close on days 3–8",
        `${br.first_10pct_close_d3_8.record.hits}/${br.first_10pct_close_d3_8.record.total} (${br.first_10pct_close_d3_8.record.pct}%)`,
        `${br.first_10pct_close_d3_8.other.hits}/${br.first_10pct_close_d3_8.other.total} (${br.first_10pct_close_d3_8.other.pct}%)`,
        "Close ≤ 0.90 × Day-0 close",
      ],
      [
        "Deepest low ≤ −17% on days 4–9",
        `${br.deepest_17pct_low_d4_9.record.hits}/${br.deepest_17pct_low_d4_9.record.total} (${br.deepest_17pct_low_d4_9.record.pct}%)`,
        `${br.deepest_17pct_low_d4_9.other.hits}/${br.deepest_17pct_low_d4_9.other.total} (${br.deepest_17pct_low_d4_9.other.pct}%)`,
        "Deepest low in D1–10 ≤ 0.83 × Day-0 high",
      ],
      [
        "Both crash timing tests",
        `${br.both_timing_tests.record.hits}/${br.both_timing_tests.record.total} (${br.both_timing_tests.record.pct}%)`,
        `${br.both_timing_tests.other.hits}/${br.both_timing_tests.other.total} (${br.both_timing_tests.other.pct}%)`,
        "Too rare for standalone auto-sell",
      ],
      [
        "Returned < prior ATH in 21 days",
        `${br.return_below_prior_ath.within_21d_all.hits}/${br.return_below_prior_ath.within_21d_all.total} (${br.return_below_prior_ath.within_21d_all.pct}%)`,
        "—",
        `Failed close: ${br.return_below_prior_ath.failed_daily_close_21d.hits}/${br.return_below_prior_ath.failed_daily_close_21d.total} (${br.return_below_prior_ath.failed_daily_close_21d.pct}%)`,
      ],
      [
        "Eventually returned < prior ATH",
        `${br.return_below_prior_ath.eventually_all.hits}/${br.return_below_prior_ath.eventually_all.total} (${br.return_below_prior_ath.eventually_all.pct}%)`,
        "—",
        `${br.return_below_prior_ath.took_over_1y_count} took > 1 year`,
      ],
    ];
    for (const r of rateRows) {
      const tr = document.createElement("tr");
      tr.append(
        makeCell(r[0], "", true),
        makeCell(r[1], "num mono"),
        makeCell(r[2], "num mono"),
        makeCell(r[3], "")
      );
      rBody.appendChild(tr);
    }

    // Backtest section
    setText("bt-range", `${bt.range_start_utc} → ${bt.range_end_utc} UTC (${bt.cached_candidate_windows} candidate days)`);
    const scBody = el("bt-scenarios-tbody");
    scBody.replaceChildren();
    const scenarios = [
      ["Base (next 4h open)", bt.base],
      ["Doubled Cost (2× fee)", bt.doubled_cost],
      ["Delayed Fill (+1 bar)", bt.delayed_fill],
    ];
    for (const [label, sc] of scenarios) {
      const tr = document.createElement("tr");
      const netCls = sc.net_btc_pct > 0 ? "num mono text-pos" : sc.net_btc_pct < 0 ? "num mono text-neg" : "num mono";
      tr.append(
        makeCell(label, "", true),
        makeCell(`${(sc.fee_per_leg * 100).toFixed(2)}%`, "num mono"),
        makeCell(`${sc.trades_executed} (${sc.distinct_rally_episodes})`, "num mono"),
        makeCell(`${sc.wins} / ${sc.losses}`, "num mono"),
        makeCell(sc.end_btc.toFixed(6), "num mono"),
        makeCell(fmtSignedPct(sc.net_btc_pct, 3), netCls),
        makeCell(fmtSignedPct(sc.worst_trade_btc_pct, 3), "num mono"),
        makeCell(`${sc.total_days_in_usdt}`, "num mono")
      );
      scBody.appendChild(tr);
    }

    const trBody = el("bt-trades-tbody");
    trBody.replaceChildren();
    if (!bt.base.trades || bt.base.trades.length === 0) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 8;
      td.textContent = "No historical trades triggered under exact v1.0 rules in this dataset.";
      tr.appendChild(td);
      trBody.appendChild(tr);
    } else {
      for (const t of bt.base.trades) {
        const tr = document.createElement("tr");
        const deltaCls = t.btc_delta > 0 ? "num mono text-pos" : t.btc_delta < 0 ? "num mono text-neg" : "num mono";
        tr.append(
          makeCell(t.breakout_date_utc, "mono", true),
          makeCell(`${t.entry_utc} / ${t.entry_myt}`, "mono"),
          makeCell(fmtUSD(t.S), "num mono"),
          makeCell(fmtUSD(t.buyback_price), "num mono"),
          makeCell(`P${t.exit_priority} ${t.exit_reason}`, ""),
          makeCell(t.qty_sold_btc.toFixed(5), "num mono"),
          makeCell(fmtSignedPct(t.btc_delta_pct, 3), deltaCls),
          makeCell(t.end_btc.toFixed(6), "num mono")
        );
        trBody.appendChild(tr);
      }
    }

    const skips = Object.entries(bt.base.skipped_reasons || {})
      .map(([k, v]) => `${k}: ${v}`)
      .join(" | ");
    setText(
      "bt-skip-summary",
      `Base funnel: ${bt.base.candidate_breakout_days} failed daily breakouts → ${bt.base.valid_retests} valid 4h retests → ${bt.base.passed_risk_checks} passed risk check → ${bt.base.trades_executed} trades.` +
        (skips ? ` Skips: ${skips}` : "")
    );

    renderCalculator();
  }

  function wireEvents() {
    el("copy-packet-btn").addEventListener("click", copyPacket);

    const onCalcInput = () => {
      calcState.btc = Math.max(0, Number(el("inp-btc").value) || 0);
      calcState.usdt = Math.max(0, Number(el("inp-usdt").value) || 0);
      calcState.feePct = Math.max(0, Math.min(5, Number(el("inp-fee").value) || 0));
      saveCalcState();
      renderCalculator();
    };
    el("inp-btc").addEventListener("input", onCalcInput);
    el("inp-usdt").addEventListener("input", onCalcInput);
    el("inp-fee").addEventListener("input", onCalcInput);

    el("mode-live-btn").addEventListener("click", () => {
      calcState.mode = "live";
      saveCalcState();
      renderCalculator();
    });
    el("mode-example-btn").addEventListener("click", () => {
      calcState.mode = "example";
      saveCalcState();
      renderCalculator();
    });
    el("calc-reset-btn").addEventListener("click", () => {
      calcState = { ...DEFAULTS };
      saveCalcState();
      renderCalculator();
    });
  }

  async function init() {
    wireEvents();
    try {
      const resp = await fetch("./data/latest.json", { cache: "no-store" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status} loading ./data/latest.json`);
      const data = await resp.json();
      renderDashboard(data);
    } catch (err) {
      const errBox = el("load-error");
      errBox.hidden = false;
      errBox.textContent = `Could not load dashboard data: ${err.message}. Check that docs/data/latest.json exists.`;
    }
  }

  init();
})();
