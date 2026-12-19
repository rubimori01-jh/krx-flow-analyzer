"""Export Gemini Scheduled Actions friendly Markdown summary and mobile-ready static HTML dashboard."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _fmt_eok(v: float, signed: bool = True) -> str:
    abs_v = abs(v)
    sign = "+" if (v > 0 and signed) else ("-" if v < 0 else "")
    if abs_v >= 10000:
        return f"{sign}{abs_v / 10000:.2f}조원"
    return f"{sign}{round(abs_v):,}억원"


def _fmt_pct(v: float) -> str:
    sign = "+" if v > 0 else ""
    return f"{sign}{v:.2f}%"


def render_gemini_markdown(report: dict[str, Any], dashboard_url: str = "") -> str:
    """Render a compact, structured Markdown report optimized for Gemini Scheduled Actions."""
    meta = report["meta"]
    lines: list[str] = [
        f"# 국장 주간·월간 수급 종합 리포트 ({meta['snapshot_date']} 토요일 기준)",
        "",
        f"- **최종 반영 거래일**: {meta['last_trading_date']}",
        f"- **분석 대상**: KOSPI·KOSDAQ 핵심 {meta['tracked_stocks']:,}종목 / {meta['sectors_total']}개 업종 / {meta['themes_total']}개 테마",
        f"- **단위**: {meta['unit']}",
    ]
    if dashboard_url:
        lines.append(f"- **모바일 인터랙티브 대시보드**: {dashboard_url}")
    lines.append("")

    for key, title in (("1w", "1. 최근 1주간 누적 수급"), ("1m", "2. 최근 1개월 누적 수급")):
        win = report["windows"][key]
        all_m = win["markets"]["ALL"]
        kospi_m = win["markets"]["KOSPI"]
        kosdaq_m = win["markets"]["KOSDAQ"]
        kp = win["indices"].get("KOSPI", {})
        kq = win["indices"].get("KOSDAQ", {})
        tot = all_m["totals"]

        lines.extend(
            [
                f"## {title} — {win['period_label']}",
                "",
                f"- **지수**: KOSPI {kp.get('close', '-')} ({_fmt_pct(kp.get('period_return_pct', 0))}) / "
                f"KOSDAQ {kq.get('close', '-')} ({_fmt_pct(kq.get('period_return_pct', 0))})",
                f"- **국장 전체 누적 수급**: 외국인 {_fmt_eok(tot['foreigner_eok'])} | "
                f"기관 {_fmt_eok(tot['institution_eok'])} | 개인 {_fmt_eok(tot['individual_eok'])}",
                f"- **시장별 외인+기관 합산**: KOSPI {_fmt_eok(kospi_m['totals']['smart_money_eok'])} "
                f"(외 {_fmt_eok(kospi_m['totals']['foreigner_eok'])} / 기 {_fmt_eok(kospi_m['totals']['institution_eok'])}) · "
                f"KOSDAQ {_fmt_eok(kosdaq_m['totals']['smart_money_eok'])} "
                f"(외 {_fmt_eok(kosdaq_m['totals']['foreigner_eok'])} / 기 {_fmt_eok(kosdaq_m['totals']['institution_eok'])})",
                "",
                "### 핵심 인사이트",
            ]
        )
        for ins in all_m.get("insights", []):
            lines.append(f"- **[{ins['tag']}]** {ins['text']}")

        lines.extend(
            [
                "",
                "### 수급 유입 TOP 8 섹터 (외인+기관 기준)",
                "| 순위 | 섹터 | 시그널 | 외인+기관 | 외국인 | 기관 | 개인 | 강도(bp) | 확산도 | 수익률 | 주도주 |",
                "|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
            ]
        )
        for idx, s in enumerate(all_m["sectors"][:8], start=1):
            leads = ", ".join(st["name"] for st in s.get("top_stocks", [])[:2])
            lines.append(
                f"| {idx} | {s['name']} | {s['signal_label']} | {_fmt_eok(s['smart_money_eok'])} | "
                f"{_fmt_eok(s['foreigner_eok'])} | {_fmt_eok(s['institution_eok'])} | {_fmt_eok(s['individual_eok'])} | "
                f"{s['intensity_bp']:+.1f} | {s['breadth_pct']:.0f}% | {_fmt_pct(s['weighted_return_pct'])} | {leads} |"
            )

        lines.extend(
            [
                "",
                "### 수급 유입 TOP 8 테마 (외인+기관 기준)",
                "| 순위 | 테마 | 시그널 | 외인+기관 | 외국인 | 기관 | 개인 | 수익률 | 주도주 |",
                "|---:|---|---|---:|---:|---:|---:|---:|---|",
            ]
        )
        for idx, t in enumerate(all_m["themes"][:8], start=1):
            leads = ", ".join(st["name"] for st in t.get("top_stocks", [])[:2])
            lines.append(
                f"| {idx} | {t['name']} | {t['signal_label']} | {_fmt_eok(t['smart_money_eok'])} | "
                f"{_fmt_eok(t['foreigner_eok'])} | {_fmt_eok(t['institution_eok'])} | {_fmt_eok(t['individual_eok'])} | "
                f"{_fmt_pct(t['weighted_return_pct'])} | {leads} |"
            )

        lines.extend(
            [
                "",
                "### 외인·기관 순매도 상위 / 개인 역매수 섹터 TOP 5",
                "| 순위 | 섹터 | 시그널 | 외인+기관 | 외국인 | 기관 | 개인 | 수익률 |",
                "|---:|---|---|---:|---:|---:|---:|---:|",
            ]
        )
        outflows = list(reversed(all_m["sectors"][-5:]))
        for idx, s in enumerate(outflows, start=1):
            lines.append(
                f"| {idx} | {s['name']} | {s['signal_label']} | {_fmt_eok(s['smart_money_eok'])} | "
                f"{_fmt_eok(s['foreigner_eok'])} | {_fmt_eok(s['institution_eok'])} | {_fmt_eok(s['individual_eok'])} | "
                f"{_fmt_pct(s['weighted_return_pct'])} |"
            )
        lines.append("")

    lines.append(
        "> 참고: KRX 투자자별 수급은 외국인·기관·개인 외에 기타법인(자사주 매입·블록딜 등)이 포함되어 합계가 0이 됩니다."
    )
    return "\n".join(lines) + "\n"


def _build_compact_mobile_payload(report: dict[str, Any]) -> dict[str, Any]:
    def slim_group(g: dict[str, Any]) -> list[Any]:
        return [
            g["name"],
            g["tracked_count"],
            round(g["market_cap_eok"]),
            round(g["foreigner_eok"]),
            round(g["institution_eok"]),
            round(g["individual_eok"]),
            round(g["smart_money_eok"]),
            1 if g["is_twin_buy"] else (-1 if g["is_twin_sell"] else 0),
            round(g["intensity_bp"], 1),
            round(g["breadth_pct"]),
            round(g["weighted_return_pct"], 1),
            g["signal_label"],
            g["signal_tone"],
            [
                [
                    s["name"],
                    s["market"],
                    round(s["foreigner_eok"]),
                    round(s["institution_eok"]),
                    round(s["individual_eok"]),
                    round(s["return_pct"], 1),
                ]
                for s in g.get("top_stocks", [])[:5]
            ],
        ]

    def pick(lst: list[dict[str, Any]], top_n: int, bot_n: int) -> list[list[Any]]:
        seen: set[int] = set()
        out: list[list[Any]] = []
        for g in lst[:top_n] + lst[-bot_n:]:
            if g["id"] not in seen:
                seen.add(g["id"])
                out.append(slim_group(g))
        return out

    compact: dict[str, Any] = {
        "meta": {
            "snap": report["meta"]["snapshot_date"],
            "last": report["meta"]["last_trading_date"],
            "tracked": report["meta"]["tracked_stocks"],
            "secN": report["meta"]["sectors_total"],
            "thmN": report["meta"]["themes_total"],
        },
        "w": {},
    }
    for w in ("1w", "1m"):
        win = report["windows"][w]
        cw: dict[str, Any] = {"p": win["period_label"], "idx": win["indices"], "m": {}}
        for m in ("ALL", "KOSPI", "KOSDAQ"):
            md = win["markets"][m]
            cw["m"][m] = {
                "t": [
                    round(md["totals"]["foreigner_eok"]),
                    round(md["totals"]["institution_eok"]),
                    round(md["totals"]["individual_eok"]),
                    round(md["totals"]["smart_money_eok"]),
                    md["totals"]["tracked_stocks"],
                ],
                "d": [
                    [
                        x["date"][5:],
                        round(x["foreigner_eok"]),
                        round(x["institution_eok"]),
                        round(x["individual_eok"]),
                        round(x["cum_foreigner_eok"]),
                        round(x["cum_institution_eok"]),
                        round(x["cum_individual_eok"]),
                    ]
                    for x in md["daily_series"]
                ],
                "s": pick(md["sectors"], 25, 10),
                "th": pick(md["themes"], 25, 10),
                "ins": [[x["tag"], x["text"]] for x in md["insights"]],
                "st": [
                    [
                        s["name"],
                        s["market"],
                        s["sector_name"],
                        round(s["foreigner_eok"]),
                        round(s["institution_eok"]),
                        round(s["individual_eok"]),
                        round(s["smart_money_eok"]),
                        round(s["return_pct"], 1),
                    ]
                    for s in md["top_stocks"]["smart_buy"][:10] + md["top_stocks"]["smart_sell"][:6]
                ],
            }
        compact["w"][w] = cw
    return compact


MOBILE_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <meta name="theme-color" content="#141619" />
  <title>국장 주간·월간 수급 보드 (모바일)</title>
  <style>
    :root {
      --bg:#f6f6f3; --card:#fff; --sub:#fafaf8; --bd:#e4e4de; --ink:#141619; --mut:#5a606c;
      --buy:#d92d20; --sell:#155eef; --inst:#0d7a5f; --ret:#d97706;
    }
    @media (prefers-color-scheme: dark) {
      :root {
        --bg:#0f1115; --card:#171a21; --sub:#1e222b; --bd:#2a2f3a; --ink:#f3f4f6; --mut:#9ca3af;
        --buy:#f97066; --sell:#60a5fa; --inst:#34d399; --ret:#fbbf24;
      }
    }
    *{box-sizing:border-box}
    body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Noto Sans KR",sans-serif;font-size:14px;line-height:1.45}
    .wrap{max-width:1080px;margin:0 auto;padding:12px 12px 48px;display:flex;flex-direction:column;gap:12px}
    .card{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:14px}
    h1{margin:0;font-size:17px;letter-spacing:-.02em}
    h2{margin:0;font-size:14.5px;font-weight:700}
    .mut{color:var(--mut);font-size:12px}
    .num{font-variant-numeric:tabular-nums;font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
    .pos{color:var(--buy)} .neg{color:var(--sell)}
    .row{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
    .seg{display:inline-flex;background:var(--sub);border:1px solid var(--bd);border-radius:9px;padding:2px;gap:2px}
    .seg button{border:none;background:transparent;color:var(--mut);font-size:12.5px;font-weight:600;padding:6px 10px;border-radius:7px;cursor:pointer;white-space:nowrap}
    .seg button.on{background:var(--ink);color:var(--bg)}
    .kpis{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
    @media(min-width:720px){.kpis{grid-template-columns:repeat(3,minmax(0,1fr))}}
    @media(min-width:980px){.kpis{grid-template-columns:repeat(6,minmax(0,1fr))}}
    .kpi{background:var(--card);border:1px solid var(--bd);border-radius:11px;padding:11px 12px}
    .kpi .v{font-size:16px;font-weight:700;margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .ins-list{display:grid;grid-template-columns:1fr;gap:8px;margin-top:10px}
    @media(min-width:760px){.ins-list{grid-template-columns:repeat(2,1fr)}}
    .ins{background:var(--sub);border:1px solid var(--bd);border-radius:9px;padding:10px 11px;font-size:13px}
    .tag{display:inline-block;font-size:11px;font-weight:700;padding:2px 6px;border-radius:5px;background:var(--bd);margin-bottom:4px}
    .tbl-wrap{overflow-x:auto;-webkit-overflow-scrolling:touch;margin-top:10px}
    table{width:100%;border-collapse:collapse;font-size:12.5px}
    th,td{padding:9px 8px;border-bottom:1px solid var(--bd);text-align:right;white-space:nowrap}
    th:first-child,th:nth-child(2),td:first-child,td:nth-child(2){text-align:left}
    th{color:var(--mut);font-size:11.5px;background:var(--sub)}
    tbody tr.clk{cursor:pointer}
    tbody tr.clk:hover{background:var(--sub)}
    .badge{display:inline-block;padding:2px 7px;border-radius:5px;font-size:11px;font-weight:700;border:1px solid var(--bd)}
    .b-surge,.b-twin_buy{color:var(--buy);border-color:var(--buy)}
    .b-inst{color:var(--inst);border-color:var(--inst)}
    .b-sell_turn,.b-twin_sell{color:var(--sell);border-color:var(--sell)}
    .b-retail{color:var(--ret);border-color:var(--ret)}
    input,select{height:34px;padding:0 10px;border:1px solid var(--bd);border-radius:8px;background:var(--sub);color:var(--ink);font-size:13px}
    .modal-bg{position:fixed;inset:0;background:rgba(0,0,0,.55);display:none;align-items:flex-end;justify-content:center;z-index:50;padding:0}
    @media(min-width:640px){.modal-bg{align-items:center;padding:16px}}
    .modal-bg.open{display:flex}
    .modal{background:var(--card);border:1px solid var(--bd);border-radius:16px 16px 0 0;width:100%;max-width:560px;max-height:85vh;overflow-y:auto;padding:16px}
    @media(min-width:640px){.modal{border-radius:14px}}
    a.link{color:var(--sell);text-decoration:none;font-weight:600}
  </style>
</head>
<body>
  <div class="wrap">
    <header class="card">
      <div class="row" style="justify-content:space-between">
        <div>
          <h1>국장 주간·월간 수급 리서치 보드</h1>
          <div id="metaSub" class="mut" style="margin-top:3px"></div>
        </div>
        <a class="link" href="./summary.md" style="font-size:12.5px">제미나이 요약(.md) ↗</a>
      </div>
      <div class="row" style="margin-top:11px;padding-top:10px;border-top:1px solid var(--bd)">
        <div id="wSeg" class="seg"><button data-v="1w" class="on">1주일</button><button data-v="1m">1개월</button></div>
        <div id="mSeg" class="seg"><button data-v="ALL" class="on">전체</button><button data-v="KOSPI">KOSPI</button><button data-v="KOSDAQ">KOSDAQ</button></div>
        <div id="aSeg" class="seg"><button data-v="sm" class="on">외+기</button><button data-v="f">외국인</button><button data-v="o">기관</button><button data-v="i">개인</button></div>
      </div>
    </header>

    <section id="kpis" class="kpis"></section>

    <section class="card">
      <div class="row" style="justify-content:space-between">
        <h2>토요일 수급 핵심 브리핑</h2>
        <span id="pLbl" class="mut"></span>
      </div>
      <div id="insBox" class="ins-list"></div>
    </section>

    <section class="card">
      <div class="row" style="justify-content:space-between">
        <div id="tSeg" class="seg"><button data-v="s" class="on">섹터</button><button data-v="th">테마</button><button data-v="st">주도주</button></div>
        <div class="row">
          <input id="q" type="search" placeholder="검색..." style="width:120px" />
          <select id="srt"><option value="desc">순매수순</option><option value="bp">강도(bp)</option><option value="asc">순매도순</option></select>
          <label class="mut" style="display:inline-flex;align-items:center;gap:4px;cursor:pointer"><input id="tb" type="checkbox"/>쌍끌이</label>
        </div>
      </div>
      <div class="tbl-wrap">
        <table><thead id="th"></thead><tbody id="tbBody"></tbody></table>
      </div>
    </section>
  </div>

  <div id="mBg" class="modal-bg">
    <div class="modal">
      <div class="row" style="justify-content:space-between;margin-bottom:10px">
        <div><div id="mKind" class="mut"></div><h2 id="mTitle" style="font-size:17px"></h2></div>
        <button id="mX" style="border:1px solid var(--bd);background:var(--sub);color:var(--ink);border-radius:8px;padding:5px 10px;cursor:pointer">닫기</button>
      </div>
      <div id="mBody"></div>
    </div>
  </div>

<script>
const DATA = __PAYLOAD_JSON__;
const S={w:"1w",m:"ALL",a:"sm",t:"s",q:"",srt:"desc",tb:false};
const AI={f:3,o:4,i:5,sm:6};
const esc=s=>String(s??"").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
const fmt=(v,sg=true)=>{const a=Math.abs(v),s=v>0?(sg?"+":""):v<0?"-":"";return a>=10000?`${s}${(a/10000).toFixed(2)}조`:`${s}${Math.round(a).toLocaleString("ko-KR")}억`};
const pct=v=>`${v>0?"+":""}${Number(v).toFixed(1)}%`;
const cls=v=>v>0.05?"pos":v<-0.05?"neg":"";

function draw(){
  const win=DATA.w[S.w], mkt=win.m[S.m], [f,o,i,sm,cnt]=mkt.t;
  document.getElementById("metaSub").textContent=`${DATA.meta.snap} (토) 스냅샷 · 최종 거래일 ${DATA.meta.last} · ${DATA.meta.tracked}종목`;
  document.getElementById("pLbl").textContent=win.p;
  const kp=win.idx.KOSPI||{}, kq=win.idx.KOSDAQ||{};
  const topS=mkt.s.find(x=>x[7]===1)||mkt.s[0], topT=mkt.th.find(x=>x[7]===1)||mkt.th[0];
  document.getElementById("kpis").innerHTML=[
    ["KOSPI",`${(kp.close||0).toLocaleString()} (${pct(kp.period_return_pct||0)})`,cls(kp.period_return_pct||0),`KOSDAQ ${(kq.close||0).toLocaleString()} (${pct(kq.period_return_pct||0)})`],
    ["외국인 누적",fmt(f),cls(f),`${cnt}종목`],["기관 누적",fmt(o),cls(o),`외+기 ${fmt(sm)}`],
    ["개인 누적",fmt(i),cls(i),i>0&&sm<0?"물량 소화":"수급 균형"],
    ["쌍끌이 1위 섹터",topS?topS[0]:"-","",topS?`${fmt(topS[6])} · ${topS[8]>0?"+":""}${topS[8]}bp`:""],
    ["쌍끌이 1위 테마",topT?topT[0]:"-","",topT?`${fmt(topT[6])} · ${pct(topT[10])}`:""]
  ].map(([l,v,c,s])=>`<div class="kpi"><div class="mut">${esc(l)}</div><div class="v num ${c}">${esc(v)}</div><div class="mut">${esc(s)}</div></div>`).join("");

  document.getElementById("insBox").innerHTML=mkt.ins.map(([t,x])=>`<div class="ins"><span class="tag">${esc(t)}</span><div>${esc(x)}</div></div>`).join("");

  const th=document.getElementById("th"), tb=document.getElementById("tbBody"), q=S.q.trim().toLowerCase();
  if(S.t==="st"){
    const ci={sm:6,f:3,o:4,i:5}[S.a];
    let rows=mkt.st.filter(r=>!q||r[0].toLowerCase().includes(q)||r[2].toLowerCase().includes(q));
    rows.sort((a,b)=>S.srt==="asc"?a[ci]-b[ci]:b[ci]-a[ci]);
    th.innerHTML=`<tr><th>#</th><th>종목</th><th>외+기</th><th>외인</th><th>기관</th><th>개인</th><th>수익률</th></tr>`;
    tb.innerHTML=rows.map((r,idx)=>`<tr><td class="num mut">${idx+1}</td><td><b>${esc(r[0])}</b> <span class="mut">${esc(r[1])}</span></td><td class="num ${cls(r[6])}"><b>${fmt(r[6])}</b></td><td class="num ${cls(r[3])}">${fmt(r[3])}</td><td class="num ${cls(r[4])}">${fmt(r[4])}</td><td class="num ${cls(r[5])}">${fmt(r[5])}</td><td class="num ${cls(r[7])}">${pct(r[7])}</td></tr>`).join("");
    return;
  }
  const idx=AI[S.a];
  let rows=mkt[S.t].filter(r=>(!S.tb||r[7]===1)&&(!q||r[0].toLowerCase().includes(q)||r[13].some(s=>s[0].toLowerCase().includes(q))));
  if(S.srt==="desc") rows.sort((a,b)=>b[idx]-a[idx]);
  else if(S.srt==="asc") rows.sort((a,b)=>a[idx]-b[idx]);
  else rows.sort((a,b)=>b[8]-a[8]);
  th.innerHTML=`<tr><th>#</th><th>${S.t==="s"?"섹터":"테마"}</th><th>시그널</th><th>외+기</th><th>외인</th><th>기관</th><th>개인</th><th>강도</th><th>수익률</th></tr>`;
  tb.innerHTML=rows.map((r,k)=>`<tr class="clk" data-k="${k}"><td class="num mut">${k+1}</td><td><b>${esc(r[0])}</b> <span class="mut">${r[1]}종목</span></td><td><span class="badge b-${esc(r[12])}">${esc(r[11])}</span></td><td class="num ${cls(r[6])}"><b>${fmt(r[6])}</b></td><td class="num ${cls(r[3])}">${fmt(r[3])}</td><td class="num ${cls(r[4])}">${fmt(r[4])}</td><td class="num ${cls(r[5])}">${fmt(r[5])}</td><td class="num ${cls(r[8])}">${r[8]>0?"+":""}${r[8]}bp</td><td class="num ${cls(r[10])}">${pct(r[10])}</td></tr>`).join("");
  tb.querySelectorAll("tr.clk").forEach(tr=>tr.onclick=()=>openM(rows[Number(tr.dataset.k)]));
}

function openM(d){
  document.getElementById("mKind").textContent=`${S.t==="s"?"섹터":"테마"} 주도주 · ${DATA.w[S.w].p}`;
  document.getElementById("mTitle").textContent=d[0];
  document.getElementById("mBody").innerHTML=`<div class="mut" style="margin-bottom:10px">외인 ${fmt(d[3])} · 기관 ${fmt(d[4])} · 개인 ${fmt(d[5])} · 강도 ${d[8]>0?"+":""}${d[8]}bp · 확산도 ${d[9]}%</div>
    <div class="tbl-wrap"><table><thead><tr><th>종목</th><th>외인</th><th>기관</th><th>개인</th><th>수익률</th></tr></thead><tbody>
    ${d[13].map(s=>`<tr><td><b>${esc(s[0])}</b> <span class="mut">${esc(s[1])}</span></td><td class="num ${cls(s[2])}">${fmt(s[2])}</td><td class="num ${cls(s[3])}">${fmt(s[3])}</td><td class="num ${cls(s[4])}">${fmt(s[4])}</td><td class="num ${cls(s[5])}">${pct(s[5])}</td></tr>`).join("")}
    </tbody></table></div>`;
  document.getElementById("mBg").classList.add("open");
}

document.getElementById("mX").onclick=()=>document.getElementById("mBg").classList.remove("open");
document.getElementById("mBg").onclick=e=>{if(e.target.id==="mBg")e.target.classList.remove("open")};
[["wSeg","w"],["mSeg","m"],["aSeg","a"],["tSeg","t"]].forEach(([id,k])=>{
  document.querySelectorAll(`#${id} button`).forEach(b=>b.onclick=()=>{
    S[k]=b.dataset.v;
    document.querySelectorAll(`#${id} button`).forEach(x=>x.classList.toggle("on",x===b));
    draw();
  });
});
document.getElementById("q").oninput=e=>{S.q=e.target.value;draw()};
document.getElementById("srt").onchange=e=>{S.srt=e.target.value;draw()};
document.getElementById("tb").onchange=e=>{S.tb=e.target.checked;draw()};
draw();
</script>
</body>
</html>
"""


def export_mobile_and_gemini_bundle(
    report: dict[str, Any],
    docs_dir: Path | str,
    dashboard_url: str = "",
) -> dict[str, str]:
    """Write docs/summary.md, docs/index.html (mobile dashboard), and docs/latest.json."""
    out = Path(docs_dir)
    out.mkdir(parents=True, exist_ok=True)

    summary_md = render_gemini_markdown(report, dashboard_url=dashboard_url)
    summary_path = out / "summary.md"
    summary_path.write_text(summary_md, encoding="utf-8")

    compact = _build_compact_mobile_payload(report)
    payload_str = json.dumps(compact, ensure_ascii=False, separators=(",", ":"))
    index_html = MOBILE_HTML_TEMPLATE.replace("__PAYLOAD_JSON__", payload_str)
    html_path = out / "index.html"
    html_path.write_text(index_html, encoding="utf-8")

    json_path = out / "latest.json"
    json_path.write_text(
        json.dumps(compact, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {
        "summary_md": str(summary_path),
        "mobile_html": str(html_path),
        "latest_json": str(json_path),
    }
