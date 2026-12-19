/* Interactive KRX Weekly/Monthly Supply-Demand Research Dashboard */

const state = {
  report: null,
  windowKey: "1w",
  market: "ALL",
  actor: "smart_money_eok",
  quadrantScope: "sectors",
  activeTab: "sectors",
  search: "",
  sort: "desc",
  twinOnly: false,
};

const ACTOR_LABELS = {
  smart_money_eok: "외인+기관",
  foreigner_eok: "외국인",
  institution_eok: "기관",
  individual_eok: "개인",
};

function fmtEok(v, signed = true) {
  if (v === null || v === undefined || Number.isNaN(v)) return "-";
  const abs = Math.abs(v);
  const sign = v > 0 ? (signed ? "+" : "") : v < 0 ? "-" : "";
  if (abs >= 10000) {
    return `${sign}${(abs / 10000).toFixed(2)}조`;
  }
  return `${sign}${Math.round(abs).toLocaleString("ko-KR")}억`;
}

function fmtPct(v) {
  if (v === null || v === undefined) return "-";
  const sign = v > 0 ? "+" : "";
  return `${sign}${Number(v).toFixed(2)}%`;
}

function clsVal(v) {
  if (v > 0.05) return "pos";
  if (v < -0.05) return "neg";
  return "neu";
}

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function currentWindow() {
  return state.report.windows[state.windowKey];
}

function currentMarketData() {
  return currentWindow().markets[state.market];
}

async function loadSnapshots() {
  const res = await fetch("/api/snapshots");
  const data = await res.json();
  const sel = document.getElementById("snapshotSelect");
  sel.innerHTML = "";
  const snaps = data.snapshots || [];
  if (!snaps.length) {
    sel.innerHTML = `<option value="">스냅샷 없음</option>`;
    return null;
  }
  for (const s of snaps) {
    const opt = document.createElement("option");
    opt.value = s.snapshot_date;
    opt.textContent = `${s.snapshot_date} (토) 스냅샷`;
    sel.appendChild(opt);
  }
  return snaps[0].snapshot_date;
}

async function loadReport(snapshotDate = null) {
  const qs = snapshotDate ? `?snapshot_date=${encodeURIComponent(snapshotDate)}` : "";
  const res = await fetch(`/api/report${qs}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "리포트를 불러올 수 없습니다." }));
    document.getElementById("metaSubtitle").textContent = err.detail;
    return;
  }
  state.report = await res.json();
  renderAll();
}

function renderAll() {
  if (!state.report) return;
  const meta = state.report.meta;
  const win = currentWindow();
  const mkt = currentMarketData();

  document.getElementById("metaSubtitle").textContent =
    `기준 스냅샷 ${meta.snapshot_date} (토) · 최종 거래일 ${meta.last_trading_date} · ` +
    `추적 ${meta.tracked_stocks.toLocaleString()}종목 · ${meta.sectors_total}개 섹터 · ${meta.themes_total}개 테마`;
  document.getElementById("periodBadge").textContent =
    `${win.period_label} · 대상: ${state.market === "ALL" ? "KOSPI + KOSDAQ 전체" : state.market}`;

  renderKPIs(win, mkt);
  renderInsights(mkt.insights);
  renderQuadrantChart(mkt);
  renderTrendChart(mkt.daily_series);
  renderTable(mkt);
}

function renderKPIs(win, mkt) {
  const t = mkt.totals;
  const kospi = win.indices?.KOSPI || {};
  const kosdaq = win.indices?.KOSDAQ || {};
  const topTwinSec = mkt.sectors.find((s) => s.is_twin_buy) || mkt.sectors[0];
  const topTwinThm =
    mkt.themes.find((s) => s.is_twin_buy && s.tracked_count >= 3) || mkt.themes[0];

  const cards = [
    {
      label: "KOSPI / KOSDAQ",
      val: kospi.close ? `${kospi.close.toLocaleString()} (${fmtPct(kospi.period_return_pct)})` : "-",
      valCls: clsVal(kospi.period_return_pct || 0),
      sub: kosdaq.close
        ? `KOSDAQ ${kosdaq.close.toLocaleString()} (${fmtPct(kosdaq.period_return_pct)})`
        : "",
    },
    {
      label: "외국인 누적 순매수",
      val: fmtEok(t.foreigner_eok),
      valCls: clsVal(t.foreigner_eok),
      sub: `${t.tracked_stocks.toLocaleString()}개 추적 종목 합계`,
    },
    {
      label: "기관 누적 순매수",
      val: fmtEok(t.institution_eok),
      valCls: clsVal(t.institution_eok),
      sub: `외인+기관 합산 ${fmtEok(t.smart_money_eok)}`,
    },
    {
      label: "개인 누적 순매수",
      val: fmtEok(t.individual_eok),
      valCls: clsVal(t.individual_eok),
      sub: t.individual_eok > 0 && t.smart_money_eok < 0 ? "외인·기관 매도 물량 소화" : "시장 수급 균형",
    },
    {
      label: "쌍끌이 1위 섹터",
      val: topTwinSec ? topTwinSec.name : "-",
      valCls: "neu",
      sub: topTwinSec
        ? `외+기 ${fmtEok(topTwinSec.smart_money_eok)} · 강도 +${topTwinSec.intensity_bp}bp`
        : "",
    },
    {
      label: "쌍끌이 1위 테마",
      val: topTwinThm ? topTwinThm.name : "-",
      valCls: "neu",
      sub: topTwinThm
        ? `외+기 ${fmtEok(topTwinThm.smart_money_eok)} · ${fmtPct(topTwinThm.weighted_return_pct)}`
        : "",
    },
  ];

  const grid = document.getElementById("kpiGrid");
  grid.innerHTML = cards
    .map(
      (c) => `
      <div class="kpi-card">
        <span class="kpi-label">${esc(c.label)}</span>
        <span class="kpi-val mono ${c.valCls}">${esc(c.val)}</span>
        <span class="kpi-sub">${esc(c.sub)}</span>
      </div>`
    )
    .join("");
}

function renderInsights(insights) {
  const el = document.getElementById("insightsList");
  el.innerHTML = (insights || [])
    .map(
      (item) => `
      <div class="insight-item">
        <span class="insight-tag">${esc(item.tag)}</span>
        <p class="insight-text">${esc(item.text)}</p>
      </div>`
    )
    .join("");
}

function renderQuadrantChart(mkt) {
  const box = document.getElementById("quadrantChart");
  const list = state.quadrantScope === "sectors" ? mkt.sectors : mkt.themes;
  // Take top 32 by absolute smart money so the chart stays crisp and readable
  const items = [...list]
    .sort((a, b) => Math.abs(b.smart_money_eok) - Math.abs(a.smart_money_eok))
    .slice(0, 32);

  if (!items.length) {
    box.innerHTML = `<p class="panel-sub">표시할 데이터가 없습니다.</p>`;
    return;
  }

  const W = 580, H = 320;
  const pad = { l: 54, r: 22, t: 24, b: 36 };
  const plotW = W - pad.l - pad.r;
  const plotH = H - pad.t - pad.b;

  const maxAbsX = Math.max(100, ...items.map((d) => Math.abs(d.foreigner_eok))) * 1.15;
  const maxAbsY = Math.max(100, ...items.map((d) => Math.abs(d.institution_eok))) * 1.15;
  const maxMcap = Math.max(1, ...items.map((d) => d.market_cap_eok));

  const sx = (x) => pad.l + ((x + maxAbsX) / (2 * maxAbsX)) * plotW;
  const sy = (y) => pad.t + ((maxAbsY - y) / (2 * maxAbsY)) * plotH;
  const midX = sx(0), midY = sy(0);

  const circles = items
    .map((d, idx) => {
      const cx = sx(d.foreigner_eok);
      const cy = sy(d.institution_eok);
      const r = Math.max(5.5, Math.min(18, 5 + Math.sqrt(d.market_cap_eok / maxMcap) * 14));
      let fill = "#98a2b3";
      if (d.is_twin_buy) fill = "#d92d20";
      else if (d.is_twin_sell) fill = "#155eef";
      else if (d.foreigner_eok > 0 && d.institution_eok <= 0) fill = "#e07a5f";
      else if (d.institution_eok > 0 && d.foreigner_eok <= 0) fill = "#0d7a5f";

      const showLabel = idx < 8;
      const labelEl = showLabel
        ? `<text x="${cx + r + 3}" y="${cy + 4}" font-size="10.5" fill="#141619" font-weight="600">${esc(
            d.name.length > 9 ? d.name.slice(0, 9) + "…" : d.name
          )}</text>`
        : "";

      return `
        <g class="q-node" data-idx="${idx}" style="cursor:pointer">
          <circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${r.toFixed(1)}"
            fill="${fill}" fill-opacity="0.72" stroke="#ffffff" stroke-width="1.3"></circle>
          ${labelEl}
        </g>`;
    })
    .join("");

  box.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="외국인 기관 수급 사분면">
      <rect x="${midX}" y="${pad.t}" width="${pad.l + plotW - midX}" height="${midY - pad.t}" fill="#fef3f2" fill-opacity="0.55" />
      <rect x="${pad.l}" y="${midY}" width="${midX - pad.l}" height="${pad.t + plotH - midY}" fill="#eff4ff" fill-opacity="0.55" />
      <rect x="${pad.l}" y="${pad.t}" width="${plotW}" height="${plotH}" fill="none" stroke="#e4e4de" />
      <line x1="${midX}" y1="${pad.t}" x2="${midX}" y2="${pad.t + plotH}" stroke="#b8b8ae" stroke-dasharray="3,3" />
      <line x1="${pad.l}" y1="${midY}" x2="${pad.l + plotW}" y2="${midY}" stroke="#b8b8ae" stroke-dasharray="3,3" />

      <text x="${pad.l + plotW - 6}" y="${pad.t + 15}" text-anchor="end" font-size="11" font-weight="700" fill="#b42318">쌍끌이 매집 (외인+기관)</text>
      <text x="${pad.l + 6}" y="${pad.t + 15}" text-anchor="start" font-size="11" font-weight="600" fill="#067647">기관 주도 매수</text>
      <text x="${pad.l + plotW - 6}" y="${pad.t + plotH - 7}" text-anchor="end" font-size="11" font-weight="600" fill="#b54708">외국인 주도 매수</text>
      <text x="${pad.l + 6}" y="${pad.t + plotH - 7}" text-anchor="start" font-size="11" font-weight="600" fill="#155eef">동반 매도 / 개인 역매수</text>

      <text x="${pad.l + plotW / 2}" y="${H - 6}" text-anchor="middle" font-size="11" fill="#5a606c">외국인 순매수 (억원) →</text>
      <text x="14" y="${pad.t + plotH / 2}" text-anchor="middle" font-size="11" fill="#5a606c" transform="rotate(-90 14 ${pad.t + plotH / 2})">기관 순매수 (억원) →</text>

      ${circles}
    </svg>`;

  const tip = document.getElementById("tooltip");
  box.querySelectorAll(".q-node").forEach((node) => {
    const d = items[Number(node.dataset.idx)];
    node.addEventListener("mouseenter", (e) => {
      tip.innerHTML = `
        <strong>${esc(d.name)}</strong> (${d.signal_label})<br/>
        외국인: ${fmtEok(d.foreigner_eok)} · 기관: ${fmtEok(d.institution_eok)}<br/>
        개인: ${fmtEok(d.individual_eok)} · 강도: ${d.intensity_bp > 0 ? "+" : ""}${d.intensity_bp}bp
      `;
      tip.classList.remove("hidden");
      moveTooltip(e);
    });
    node.addEventListener("mousemove", moveTooltip);
    node.addEventListener("mouseleave", () => tip.classList.add("hidden"));
    node.addEventListener("click", () => openDrawer(d, state.quadrantScope === "sectors" ? "섹터" : "테마"));
  });
}

function moveTooltip(e) {
  const tip = document.getElementById("tooltip");
  tip.style.left = `${Math.min(window.innerWidth - 270, e.clientX + 14)}px`;
  tip.style.top = `${Math.max(10, e.clientY - 12)}px`;
}

function renderTrendChart(series) {
  const box = document.getElementById("trendChart");
  if (!series || !series.length) {
    box.innerHTML = `<p class="panel-sub">일별 추이 데이터가 없습니다.</p>`;
    return;
  }

  const W = 580, H = 320;
  const pad = { l: 62, r: 22, t: 20, b: 36 };
  const plotW = W - pad.l - pad.r;
  const plotH = H - pad.t - pad.b;

  const allVals = series.flatMap((d) => [
    d.cum_foreigner_eok,
    d.cum_institution_eok,
    d.cum_individual_eok,
    0,
  ]);
  let minY = Math.min(...allVals);
  let maxY = Math.max(...allVals);
  if (minY === maxY) { minY -= 100; maxY += 100; }
  const margin = (maxY - minY) * 0.12;
  minY -= margin;
  maxY += margin;

  const sx = (i) =>
    series.length === 1 ? pad.l + plotW / 2 : pad.l + (i / (series.length - 1)) * plotW;
  const sy = (v) => pad.t + ((maxY - v) / (maxY - minY)) * plotH;

  const makePath = (key) =>
    series.map((d, i) => `${i === 0 ? "M" : "L"}${sx(i).toFixed(1)},${sy(d[key]).toFixed(1)}`).join(" ");

  const ticks = 5;
  const gridLines = Array.from({ length: ticks }, (_, k) => {
    const val = minY + ((maxY - minY) * k) / (ticks - 1);
    const y = sy(val);
    return `
      <line x1="${pad.l}" y1="${y.toFixed(1)}" x2="${pad.l + plotW}" y2="${y.toFixed(1)}" stroke="#ecece6" />
      <text x="${pad.l - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" font-size="10.5" fill="#848b98" class="mono">${fmtEok(val, false)}</text>
    `;
  }).join("");

  const zeroY = sy(0);
  const xStep = Math.max(1, Math.ceil(series.length / 6));
  const xLabels = series
    .map((d, i) => {
      if (i % xStep !== 0 && i !== series.length - 1) return "";
      return `<text x="${sx(i).toFixed(1)}" y="${H - 12}" text-anchor="middle" font-size="10.5" fill="#5a606c" class="mono">${d.date.slice(5)}</text>`;
    })
    .join("");

  const last = series[series.length - 1];
  const dots = series
    .map((d, i) => {
      const x = sx(i).toFixed(1);
      return `
        <g class="t-pt" data-idx="${i}" style="cursor:pointer">
          <rect x="${(sx(i) - plotW / Math.max(series.length, 4) / 2).toFixed(1)}" y="${pad.t}" width="${(plotW / Math.max(series.length, 2)).toFixed(1)}" height="${plotH}" fill="transparent" />
          <circle cx="${x}" cy="${sy(d.cum_foreigner_eok).toFixed(1)}" r="3" fill="#d92d20" />
          <circle cx="${x}" cy="${sy(d.cum_institution_eok).toFixed(1)}" r="3" fill="#0d7a5f" />
          <circle cx="${x}" cy="${sy(d.cum_individual_eok).toFixed(1)}" r="3" fill="#d97706" />
        </g>`;
    })
    .join("");

  box.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="기간 일별 누적 수급 추이">
      ${gridLines}
      <line x1="${pad.l}" y1="${zeroY.toFixed(1)}" x2="${pad.l + plotW}" y2="${zeroY.toFixed(1)}" stroke="#98a2b3" stroke-dasharray="3,3" />
      <path d="${makePath("cum_individual_eok")}" fill="none" stroke="#d97706" stroke-width="2" stroke-dasharray="4,2" />
      <path d="${makePath("cum_institution_eok")}" fill="none" stroke="#0d7a5f" stroke-width="2.4" />
      <path d="${makePath("cum_foreigner_eok")}" fill="none" stroke="#d92d20" stroke-width="2.6" />
      ${dots}
      ${xLabels}
      <text x="${pad.l + plotW}" y="${pad.t + 12}" text-anchor="end" font-size="11" fill="#5a606c" class="mono">
        최종 누적 외 ${fmtEok(last.cum_foreigner_eok)} · 기 ${fmtEok(last.cum_institution_eok)} · 개 ${fmtEok(last.cum_individual_eok)}
      </text>
    </svg>`;

  const tip = document.getElementById("tooltip");
  box.querySelectorAll(".t-pt").forEach((el) => {
    const d = series[Number(el.dataset.idx)];
    el.addEventListener("mouseenter", (e) => {
      tip.innerHTML = `
        <strong>${d.date}</strong>${d.kospi_close ? ` (KOSPI ${d.kospi_close.toLocaleString()})` : ""}<br/>
        일간: 외 ${fmtEok(d.foreigner_eok)} / 기 ${fmtEok(d.institution_eok)} / 개 ${fmtEok(d.individual_eok)}<br/>
        누적: 외 ${fmtEok(d.cum_foreigner_eok)} / 기 ${fmtEok(d.cum_institution_eok)} / 개 ${fmtEok(d.cum_individual_eok)}
      `;
      tip.classList.remove("hidden");
      moveTooltip(e);
    });
    el.addEventListener("mousemove", moveTooltip);
    el.addEventListener("mouseleave", () => tip.classList.add("hidden"));
  });
}

function renderTable(mkt) {
  const thead = document.getElementById("tableHead");
  const tbody = document.getElementById("tableBody");
  const twinWrap = document.getElementById("twinFilterWrap");

  if (state.activeTab === "stocks") {
    twinWrap.classList.add("hidden");
    renderStockTable(mkt, thead, tbody);
    return;
  }

  twinWrap.classList.remove("hidden");
  const raw = state.activeTab === "sectors" ? mkt.sectors : mkt.themes;
  const q = state.search.trim().toLowerCase();
  const metricKey = state.actor;

  let rows = raw.filter((item) => {
    if (state.twinOnly && !item.is_twin_buy) return false;
    if (!q) return true;
    if (item.name.toLowerCase().includes(q)) return true;
    return (item.top_stocks || []).some((s) => s.name.toLowerCase().includes(q));
  });

  if (state.sort === "desc") {
    rows.sort((a, b) => b[metricKey] - a[metricKey]);
  } else if (state.sort === "asc") {
    rows.sort((a, b) => a[metricKey] - b[metricKey]);
  } else if (state.sort === "intensity") {
    rows.sort((a, b) => b.intensity_bp - a.intensity_bp);
  } else if (state.sort === "breadth") {
    rows.sort((a, b) => b.breadth_pct - a.breadth_pct || b.smart_money_eok - a.smart_money_eok);
  }

  const maxAbs = Math.max(1, ...rows.map((r) => Math.abs(r[metricKey])));

  thead.innerHTML = `
    <tr>
      <th>#</th>
      <th>${state.activeTab === "sectors" ? "섹터(업종)" : "테마"}</th>
      <th>수급 시그널</th>
      <th>${ACTOR_LABELS[metricKey]} 추이</th>
      <th>외인+기관</th>
      <th>외국인</th>
      <th>기관</th>
      <th>개인</th>
      <th>시총대비 강도</th>
      <th>매수 확산도</th>
      <th>기간 수익률</th>
    </tr>`;

  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="11" style="text-align:center;padding:28px;color:#848b98">조건에 맞는 섹터·테마가 없습니다.</td></tr>`;
    return;
  }

  tbody.innerHTML = rows
    .slice(0, 100)
    .map((r, i) => {
      const val = r[metricKey];
      const pct = Math.min(100, (Math.abs(val) / maxAbs) * 100).toFixed(1);
      const barHtml = `
        <div class="div-bar">
          <div class="div-bar-left">${val < 0 ? `<div class="div-fill-neg" style="width:${pct}%"></div>` : ""}</div>
          <div class="div-bar-mid"></div>
          <div class="div-bar-right">${val > 0 ? `<div class="div-fill-pos" style="width:${pct}%"></div>` : ""}</div>
        </div>`;
      const leadNames = (r.top_stocks || []).slice(0, 2).map((s) => s.name).join(", ");
      return `
        <tr class="clickable" data-id="${r.id}">
          <td class="rank-num mono">${i + 1}</td>
          <td>
            <span class="group-name">${esc(r.name)}</span>
            <span class="group-meta">${r.tracked_count}종목${leadNames ? " · " + esc(leadNames) : ""}</span>
          </td>
          <td><span class="sig-badge sig-${esc(r.signal_tone)}">${esc(r.signal_label)}</span></td>
          <td class="bar-cell">${barHtml}</td>
          <td class="mono ${clsVal(r.smart_money_eok)}"><strong>${fmtEok(r.smart_money_eok)}</strong></td>
          <td class="mono ${clsVal(r.foreigner_eok)}">${fmtEok(r.foreigner_eok)}</td>
          <td class="mono ${clsVal(r.institution_eok)}">${fmtEok(r.institution_eok)}</td>
          <td class="mono ${clsVal(r.individual_eok)}">${fmtEok(r.individual_eok)}</td>
          <td class="mono ${clsVal(r.intensity_bp)}">${r.intensity_bp > 0 ? "+" : ""}${r.intensity_bp.toFixed(1)}bp</td>
          <td class="mono">${r.breadth_pct.toFixed(0)}%</td>
          <td class="mono ${clsVal(r.weighted_return_pct)}">${fmtPct(r.weighted_return_pct)}</td>
        </tr>`;
    })
    .join("");

  const byId = new Map(rows.map((r) => [String(r.id), r]));
  tbody.querySelectorAll("tr.clickable").forEach((tr) => {
    tr.addEventListener("click", () => {
      const item = byId.get(tr.dataset.id);
      if (item) openDrawer(item, state.activeTab === "sectors" ? "섹터" : "테마");
    });
  });
}

function renderStockTable(mkt, thead, tbody) {
  const mapKey = {
    smart_money_eok: state.sort === "asc" ? "smart_sell" : "smart_buy",
    foreigner_eok: "foreign_buy",
    institution_eok: "inst_buy",
    individual_eok: "retail_buy",
  }[state.actor];

  const q = state.search.trim().toLowerCase();
  let list = [...(mkt.top_stocks[mapKey] || [])];
  if (q) {
    list = list.filter(
      (s) =>
        s.name.toLowerCase().includes(q) ||
        (s.sector_name || "").toLowerCase().includes(q) ||
        s.code.includes(q)
    );
  }

  thead.innerHTML = `
    <tr>
      <th>#</th>
      <th>종목명 (코드)</th>
      <th>시장</th>
      <th>소속 섹터</th>
      <th>현재가</th>
      <th>외인+기관</th>
      <th>외국인</th>
      <th>기관</th>
      <th>개인</th>
      <th>시가총액</th>
      <th>기간 수익률</th>
    </tr>`;

  tbody.innerHTML = list
    .map(
      (s, i) => `
      <tr>
        <td class="rank-num mono">${i + 1}</td>
        <td><span class="group-name">${esc(s.name)}</span><span class="group-meta mono">${esc(s.code)}</span></td>
        <td>${esc(s.market)}</td>
        <td>${esc(s.sector_name || "-")}</td>
        <td class="mono">${Number(s.close_price).toLocaleString()}원</td>
        <td class="mono ${clsVal(s.smart_money_eok)}"><strong>${fmtEok(s.smart_money_eok)}</strong></td>
        <td class="mono ${clsVal(s.foreigner_eok)}">${fmtEok(s.foreigner_eok)}</td>
        <td class="mono ${clsVal(s.institution_eok)}">${fmtEok(s.institution_eok)}</td>
        <td class="mono ${clsVal(s.individual_eok)}">${fmtEok(s.individual_eok)}</td>
        <td class="mono">${fmtEok(s.market_cap_eok, false)}</td>
        <td class="mono ${clsVal(s.return_pct)}">${fmtPct(s.return_pct)}</td>
      </tr>`
    )
    .join("");
}

function openDrawer(item, kindLabel) {
  document.getElementById("drawerType").textContent = `${kindLabel} 상세 · ${currentWindow().period_label}`;
  document.getElementById("drawerTitle").textContent = item.name;

  const stockRows = (item.top_stocks || [])
    .map(
      (s) => `
      <tr>
        <td><strong>${esc(s.name)}</strong><br/><span class="group-meta mono" style="margin:0">${esc(s.code)} · ${esc(s.market)}</span></td>
        <td class="mono ${clsVal(s.smart_money_eok)}"><strong>${fmtEok(s.smart_money_eok)}</strong></td>
        <td class="mono ${clsVal(s.foreigner_eok)}">${fmtEok(s.foreigner_eok)}</td>
        <td class="mono ${clsVal(s.institution_eok)}">${fmtEok(s.institution_eok)}</td>
        <td class="mono ${clsVal(s.individual_eok)}">${fmtEok(s.individual_eok)}</td>
        <td class="mono ${clsVal(s.return_pct)}">${fmtPct(s.return_pct)}</td>
      </tr>`
    )
    .join("");

  document.getElementById("drawerContent").innerHTML = `
    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
      <span class="sig-badge sig-${esc(item.signal_tone)}">${esc(item.signal_label)}</span>
      <span class="panel-sub">추적 ${item.tracked_count}종목 · 시총 합계 ${fmtEok(item.market_cap_eok, false)} · 기간 수익률 ${fmtPct(item.weighted_return_pct)}</span>
    </div>
    <div class="drawer-stats">
      <div class="dstat">
        <div class="dstat-k">외국인 순매수</div>
        <div class="dstat-v mono ${clsVal(item.foreigner_eok)}">${fmtEok(item.foreigner_eok)}</div>
      </div>
      <div class="dstat">
        <div class="dstat-k">기관 순매수</div>
        <div class="dstat-v mono ${clsVal(item.institution_eok)}">${fmtEok(item.institution_eok)}</div>
      </div>
      <div class="dstat">
        <div class="dstat-k">개인 순매수</div>
        <div class="dstat-v mono ${clsVal(item.individual_eok)}">${fmtEok(item.individual_eok)}</div>
      </div>
      <div class="dstat">
        <div class="dstat-k">외인+기관 합산</div>
        <div class="dstat-v mono ${clsVal(item.smart_money_eok)}">${fmtEok(item.smart_money_eok)}</div>
      </div>
      <div class="dstat">
        <div class="dstat-k">시총대비 강도</div>
        <div class="dstat-v mono ${clsVal(item.intensity_bp)}">${item.intensity_bp > 0 ? "+" : ""}${item.intensity_bp.toFixed(1)}bp</div>
      </div>
      <div class="dstat">
        <div class="dstat-k">매수 확산도</div>
        <div class="dstat-v mono">${item.breadth_pct.toFixed(0)}% (${item.twin_buy_stocks}쌍끌이)</div>
      </div>
    </div>
    <div>
      <h4>핵심 수급 주도 종목 TOP ${item.top_stocks.length}</h4>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>종목</th>
              <th>외+기</th>
              <th>외국인</th>
              <th>기관</th>
              <th>개인</th>
              <th>수익률</th>
            </tr>
          </thead>
          <tbody>${stockRows}</tbody>
        </table>
      </div>
    </div>`;

  document.getElementById("drawerBackdrop").classList.remove("hidden");
  document.getElementById("detailDrawer").classList.remove("hidden");
}

function closeDrawer() {
  document.getElementById("drawerBackdrop").classList.add("hidden");
  document.getElementById("detailDrawer").classList.add("hidden");
}

function bindEvents() {
  document.querySelectorAll("#windowToggle .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#windowToggle .seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.windowKey = btn.dataset.window;
      renderAll();
    });
  });

  document.querySelectorAll("#marketToggle .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#marketToggle .seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.market = btn.dataset.market;
      renderAll();
    });
  });

  document.querySelectorAll("#actorToggle .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#actorToggle .seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.actor = btn.dataset.actor;
      renderTable(currentMarketData());
    });
  });

  document.querySelectorAll("#quadrantScope .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#quadrantScope .seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.quadrantScope = btn.dataset.scope;
      renderQuadrantChart(currentMarketData());
    });
  });

  document.querySelectorAll("#viewTabs .view-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#viewTabs .view-tab").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.activeTab = btn.dataset.tab;
      renderTable(currentMarketData());
    });
  });

  document.getElementById("searchInput").addEventListener("input", (e) => {
    state.search = e.target.value;
    renderTable(currentMarketData());
  });

  document.getElementById("sortSelect").addEventListener("change", (e) => {
    state.sort = e.target.value;
    renderTable(currentMarketData());
  });

  document.getElementById("twinOnlyCheck").addEventListener("change", (e) => {
    state.twinOnly = e.target.checked;
    renderTable(currentMarketData());
  });

  document.getElementById("snapshotSelect").addEventListener("change", (e) => {
    if (e.target.value) loadReport(e.target.value);
  });

  document.getElementById("drawerClose").addEventListener("click", closeDrawer);
  document.getElementById("drawerBackdrop").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeDrawer();
  });

  const refreshBtn = document.getElementById("refreshBtn");
  refreshBtn.addEventListener("click", async () => {
    refreshBtn.disabled = true;
    refreshBtn.textContent = "수집 중...";
    try {
      await fetch("/api/refresh", { method: "POST" });
      const poll = setInterval(async () => {
        const s = await (await fetch("/api/refresh/status")).json();
        if (!s.running) {
          clearInterval(poll);
          refreshBtn.disabled = false;
          refreshBtn.textContent = "수급 즉시 갱신";
          const latest = await loadSnapshots();
          await loadReport(latest);
        }
      }, 2500);
    } catch {
      refreshBtn.disabled = false;
      refreshBtn.textContent = "수급 즉시 갱신";
    }
  });
}

(async function init() {
  bindEvents();
  const latest = await loadSnapshots();
  await loadReport(latest);
})();
