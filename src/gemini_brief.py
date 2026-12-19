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
  <title>국장 주간·월간 수급 리서치 보드</title>
  <link rel="manifest" href="./manifest.json" />
  <link rel="icon" type="image/svg+xml" href="./icon.svg" />
  <style>
    :root {
      --bg:#f6f6f3; --card:#ffffff; --sub:#fafaf8; --bd:#e4e4de; --bd2:#d2d2c8;
      --ink:#141619; --mut:#5a606c; --faint:#848b98;
      --buy:#d92d20; --buy-bg:#fef3f2; --sell:#155eef; --sell-bg:#eff4ff;
      --inst:#0d7a5f; --ret:#d97706;
      --shadow:0 1px 2px rgba(16,24,40,.04),0 4px 12px rgba(16,24,40,.03);
    }
    [data-theme="dark"] {
      --bg:#0f1115; --card:#171a21; --sub:#1e222b; --bd:#2a2f3a; --bd2:#3a4150;
      --ink:#f3f4f6; --mut:#9ca3af; --faint:#6b7280;
      --buy:#f97066; --buy-bg:rgba(249,112,102,.12); --sell:#60a5fa; --sell-bg:rgba(96,165,250,.12);
      --inst:#34d399; --ret:#fbbf24;
      --shadow:0 1px 3px rgba(0,0,0,.3);
    }
    *{box-sizing:border-box}
    body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",sans-serif;font-size:14px;line-height:1.5;-webkit-font-smoothing:antialiased}
    .topbar{position:sticky;top:0;z-index:30;background:var(--card);border-bottom:1px solid var(--bd)}
    .topbar-in{max-width:1380px;margin:0 auto;padding:12px 18px;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px}
    .brand{display:flex;align-items:center;gap:11px}
    .mark{width:36px;height:36px;border-radius:8px;background:var(--ink);color:var(--bg);display:grid;place-items:center;font-weight:700;font-size:12px;font-family:ui-monospace,monospace}
    h1{margin:0;font-size:16.5px;font-weight:700;letter-spacing:-.02em}
    h2{margin:0;font-size:14.5px;font-weight:700;letter-spacing:-.01em}
    .mut{color:var(--mut);font-size:12px}
    .num{font-variant-numeric:tabular-nums;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
    .pos{color:var(--buy)} .neg{color:var(--sell)}
    .wrap{max-width:1380px;margin:0 auto;padding:16px 18px 56px;display:flex;flex-direction:column;gap:14px}
    .card{background:var(--card);border:1px solid var(--bd);border-radius:11px;padding:15px 17px;box-shadow:var(--shadow)}
    .row{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center}
    .between{justify-content:space-between}
    .btn{height:32px;padding:0 11px;border-radius:7px;border:1px solid var(--bd2);background:var(--sub);color:var(--ink);font-size:12.5px;font-weight:600;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:5px}
    .btn:hover{border-color:var(--ink)}
    .seg{display:inline-flex;background:var(--sub);border:1px solid var(--bd);border-radius:8px;padding:2px;gap:2px}
    .seg button{border:none;background:transparent;color:var(--mut);font-size:12.5px;font-weight:600;padding:5px 10px;border-radius:6px;cursor:pointer;white-space:nowrap}
    .seg button.on{background:var(--ink);color:var(--bg)}
    .kpis{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
    @media(min-width:740px){.kpis{grid-template-columns:repeat(3,minmax(0,1fr))}}
    @media(min-width:1120px){.kpis{grid-template-columns:repeat(6,minmax(0,1fr))}}
    .kpi{background:var(--card);border:1px solid var(--bd);border-radius:11px;padding:13px 15px;box-shadow:var(--shadow)}
    .kpi .v{font-size:17.5px;font-weight:700;margin:3px 0 2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .ins-list{display:grid;grid-template-columns:1fr;gap:9px;margin-top:11px}
    @media(min-width:760px){.ins-list{grid-template-columns:repeat(2,1fr)}}
    @media(min-width:1120px){.ins-list{grid-template-columns:repeat(3,1fr)}}
    .ins{background:var(--sub);border:1px solid var(--bd);border-radius:8px;padding:10px 12px;font-size:13px}
    .tag{display:inline-block;font-size:11px;font-weight:700;padding:2px 7px;border-radius:4px;background:var(--bd);margin-bottom:5px}
    .charts{display:grid;grid-template-columns:1fr;gap:14px}
    @media(min-width:960px){.charts{grid-template-columns:repeat(2,minmax(0,1fr))}}
    .chart-box{width:100%;overflow-x:auto;margin-top:10px}
    .chart-box svg{width:100%;min-width:440px;height:auto;display:block}
    .leg{display:inline-flex;align-items:center;gap:5px;font-size:12px;color:var(--mut)}
    .dot{width:8px;height:8px;border-radius:50%;display:inline-block}
    .tbl-card{padding:0;overflow:hidden}
    .tbl-head{padding:13px 17px;border-bottom:1px solid var(--bd);display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px}
    .tbl-wrap{overflow-x:auto;-webkit-overflow-scrolling:touch}
    table{width:100%;border-collapse:collapse;font-size:13px}
    th,td{padding:10px 11px;border-bottom:1px solid var(--bd);text-align:right;white-space:nowrap}
    th:first-child,th:nth-child(2),td:first-child,td:nth-child(2){text-align:left}
    th{color:var(--mut);font-size:12px;background:var(--sub);font-weight:600}
    tbody tr.clk{cursor:pointer}
    tbody tr.clk:hover{background:var(--sub)}
    .badge{display:inline-block;padding:2px 8px;border-radius:5px;font-size:11.5px;font-weight:700;border:1px solid var(--bd)}
    .b-surge,.b-twin_buy{color:var(--buy);background:var(--buy-bg);border-color:transparent}
    .b-inst{color:var(--inst);border-color:var(--inst)}
    .b-sell_turn,.b-twin_sell{color:var(--sell);background:var(--sell-bg);border-color:transparent}
    .b-retail{color:var(--ret);border-color:var(--ret)}
    .dbar{display:grid;grid-template-columns:1fr 1px 1fr;align-items:center;height:9px;min-width:100px;background:var(--sub);border-radius:4px;overflow:hidden}
    .dbar-l{display:flex;justify-content:flex-end;height:100%}
    .dbar-r{display:flex;justify-content:flex-start;height:100%}
    input,select{height:33px;padding:0 10px;border:1px solid var(--bd2);border-radius:7px;background:var(--sub);color:var(--ink);font-size:13px}
    .drawer-bg{position:fixed;inset:0;background:rgba(0,0,0,.45);display:none;justify-content:flex-end;z-index:50}
    .drawer-bg.open{display:flex}
    .drawer{background:var(--card);border-left:1px solid var(--bd);width:min(540px,100vw);height:100vh;overflow-y:auto;padding:18px 20px;box-shadow:-8px 0 30px rgba(0,0,0,.18)}
    .dstats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:12px 0 16px}
    .dstat{background:var(--sub);border:1px solid var(--bd);border-radius:8px;padding:9px 11px}
    .tip{position:fixed;z-index:60;pointer-events:none;display:none;background:var(--ink);color:var(--bg);padding:8px 11px;border-radius:7px;font-size:12px;line-height:1.45;box-shadow:0 8px 20px rgba(0,0,0,.25);max-width:260px}
    .foot{padding:10px 17px;font-size:12px;color:var(--mut);background:var(--sub);border-top:1px solid var(--bd)}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-in">
      <div class="brand">
        <div class="mark">KRX</div>
        <div>
          <h1>국장 주간·월간 수급 리서치 보드</h1>
          <div id="metaSub" class="mut"></div>
        </div>
      </div>
      <div class="row">
        <a class="btn" href="./summary.md">제미나이 요약(.md) ↗</a>
        <button id="themeBtn" class="btn" type="button">다크 모드</button>
      </div>
    </div>
  </header>

  <main class="wrap">
    <section class="card row between">
      <div class="row">
        <span class="mut" style="font-weight:700">기간</span>
        <div id="wSeg" class="seg"><button data-v="1w" class="on">1주일 (5영업일)</button><button data-v="1m">1개월 (20영업일)</button></div>
        <span class="mut" style="font-weight:700">시장</span>
        <div id="mSeg" class="seg"><button data-v="ALL" class="on">국장 전체</button><button data-v="KOSPI">KOSPI</button><button data-v="KOSDAQ">KOSDAQ</button></div>
        <span class="mut" style="font-weight:700">주체</span>
        <div id="aSeg" class="seg"><button data-v="sm" class="on">외인+기관</button><button data-v="f">외국인</button><button data-v="o">기관</button><button data-v="i">개인</button></div>
      </div>
      <span class="mut">단위: 억원 · 빨강=순매수 / 파랑=순매도</span>
    </section>

    <section id="kpis" class="kpis"></section>

    <section class="card">
      <div class="row between">
        <h2>토요일 수급 핵심 브리핑</h2>
        <span id="pLbl" class="mut"></span>
      </div>
      <div id="insBox" class="ins-list"></div>
    </section>

    <section class="charts">
      <article class="card">
        <div class="row between">
          <div>
            <h2>외국인 × 기관 수급 사분면</h2>
            <div class="mut">우상단=쌍끌이 집중 유입 · 점 클릭 시 주도주 드릴다운</div>
          </div>
          <div id="qSeg" class="seg"><button data-v="s" class="on">섹터</button><button data-v="th">테마</button></div>
        </div>
        <div id="quadBox" class="chart-box"></div>
      </article>

      <article class="card">
        <div class="row between">
          <div>
            <h2>기간 일별 누적 수급 추이</h2>
            <div class="mut">외국인 · 기관 · 개인 누적 순매수 궤적 (억원)</div>
          </div>
          <div class="row" style="gap:10px">
            <span class="leg"><i class="dot" style="background:var(--buy)"></i>외국인</span>
            <span class="leg"><i class="dot" style="background:var(--inst)"></i>기관</span>
            <span class="leg"><i class="dot" style="background:var(--ret)"></i>개인</span>
          </div>
        </div>
        <div id="trendBox" class="chart-box"></div>
      </article>
    </section>

    <section class="card tbl-card">
      <div class="tbl-head">
        <div id="tSeg" class="seg"><button data-v="s" class="on">섹터(업종) 수급</button><button data-v="th">테마(Theme) 수급</button><button data-v="st">주도 종목 TOP</button></div>
        <div class="row">
          <input id="q" type="search" placeholder="섹터 · 테마 · 종목 검색..." style="width:180px" />
          <select id="srt"><option value="desc">순매수 상위순</option><option value="bp">시총대비 강도순 (bp)</option><option value="br">매수 확산도순 (%)</option><option value="asc">순매도 상위순</option></select>
          <label id="tbWrap" class="mut" style="display:inline-flex;align-items:center;gap:5px;cursor:pointer;font-weight:600"><input id="tb" type="checkbox"/>쌍끌이만</label>
        </div>
      </div>
      <div class="tbl-wrap">
        <table><thead id="th"></thead><tbody id="tbBody"></tbody></table>
      </div>
      <div class="foot">참고: KRX 수급은 외국인·기관·개인 외에 기타법인(자사주 매입·블록딜 등)이 포함되어 합계가 0을 이룹니다. 섹터·테마 행이나 사분면 점을 클릭하면 주도 종목 상세 수급을 확인할 수 있습니다.</div>
    </section>
  </main>

  <div id="mBg" class="drawer-bg">
    <aside class="drawer">
      <div class="row between" style="padding-bottom:12px;border-bottom:1px solid var(--bd)">
        <div><div id="mKind" class="mut"></div><h2 id="mTitle" style="font-size:18px;margin-top:2px"></h2></div>
        <button id="mX" class="btn" type="button">닫기 ✕</button>
      </div>
      <div id="mBody" style="margin-top:12px"></div>
    </aside>
  </div>

  <div id="tip" class="tip"></div>

<script>
const DATA = __PAYLOAD_JSON__;
const S={w:"1w",m:"ALL",a:"sm",qScope:"s",t:"s",q:"",srt:"desc",tb:false};
const AI={f:3,o:4,i:5,sm:6};
const AN={sm:"외인+기관",f:"외국인",o:"기관",i:"개인"};
const esc=s=>String(s??"").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
const fmt=(v,sg=true)=>{const a=Math.abs(v),s=v>0?(sg?"+":""):v<0?"-":"";return a>=10000?`${s}${(a/10000).toFixed(2)}조`:`${s}${Math.round(a).toLocaleString("ko-KR")}억`};
const pct=v=>`${v>0?"+":""}${Number(v).toFixed(1)}%`;
const cls=v=>v>0.05?"pos":v<-0.05?"neg":"";

function setTheme(dark){
  document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
  document.getElementById("themeBtn").textContent = dark ? "라이트 모드" : "다크 모드";
  try{localStorage.setItem("krx_theme", dark?"dark":"light")}catch{}
}
(function initTheme(){
  let saved=null; try{saved=localStorage.getItem("krx_theme")}catch{}
  const dark = saved ? saved==="dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
  setTheme(dark);
})();
document.getElementById("themeBtn").onclick=()=>setTheme(document.documentElement.getAttribute("data-theme")!=="dark");

function posTip(e){
  const t=document.getElementById("tip");
  t.style.left=Math.min(window.innerWidth-270,e.clientX+14)+"px";
  t.style.top=Math.max(10,e.clientY-12)+"px";
}

function draw(){
  const win=DATA.w[S.w], mkt=win.m[S.m], [f,o,i,sm,cnt]=mkt.t;
  document.getElementById("metaSub").textContent=`기준 스냅샷 ${DATA.meta.snap} (토) · 최종 거래일 ${DATA.meta.last} · 추적 ${DATA.meta.tracked.toLocaleString()}종목 · ${DATA.meta.secN}개 섹터 · ${DATA.meta.thmN}개 테마`;
  document.getElementById("pLbl").textContent=`${win.p} · ${S.m==="ALL"?"KOSPI + KOSDAQ 전체":S.m}`;

  const kp=win.idx.KOSPI||{}, kq=win.idx.KOSDAQ||{};
  const topS=mkt.s.find(x=>x[7]===1)||mkt.s[0], topT=mkt.th.find(x=>x[7]===1)||mkt.th[0];
  document.getElementById("kpis").innerHTML=[
    ["KOSPI / KOSDAQ",`${(kp.close||0).toLocaleString()} (${pct(kp.period_return_pct||0)})`,cls(kp.period_return_pct||0),`KOSDAQ ${(kq.close||0).toLocaleString()} (${pct(kq.period_return_pct||0)})`],
    ["외국인 누적 순매수",fmt(f),cls(f),`${cnt.toLocaleString()}종목 합산`],
    ["기관 누적 순매수",fmt(o),cls(o),`외인+기관 ${fmt(sm)}`],
    ["개인 누적 순매수",fmt(i),cls(i),i>0&&sm<0?"외인·기관 매도 소화":"시장 수급 균형"],
    ["쌍끌이 1위 섹터",topS?topS[0]:"-","",topS?`외+기 ${fmt(topS[6])} · ${topS[8]>0?"+":""}${topS[8]}bp`:""],
    ["쌍끌이 1위 테마",topT?topT[0]:"-","",topT?`외+기 ${fmt(topT[6])} · ${pct(topT[10])}`:""]
  ].map(([l,v,c,s])=>`<div class="kpi"><div class="mut">${esc(l)}</div><div class="v num ${c}">${esc(v)}</div><div class="mut">${esc(s)}</div></div>`).join("");

  document.getElementById("insBox").innerHTML=mkt.ins.map(([t,x])=>`<div class="ins"><span class="tag">${esc(t)}</span><div>${esc(x)}</div></div>`).join("");
  drawQuad(mkt);
  drawTrend(mkt.d);
  drawTable(mkt);
}

function drawQuad(mkt){
  const box=document.getElementById("quadBox");
  const items=[...(mkt[S.qScope]||[])].sort((a,b)=>Math.abs(b[6])-Math.abs(a[6])).slice(0,26);
  const W=580,H=315,p={l:54,r:20,t:24,b:36},pw=W-p.l-p.r,ph=H-p.t-p.b;
  const maxX=Math.max(100,...items.map(d=>Math.abs(d[3])))*1.18;
  const maxY=Math.max(100,...items.map(d=>Math.abs(d[4])))*1.18;
  const maxMc=Math.max(1,...items.map(d=>d[2]));
  const sx=x=>p.l+((x+maxX)/(2*maxX))*pw, sy=y=>p.t+((maxY-y)/(2*maxY))*ph;
  const mx=sx(0), my=sy(0);

  const nodes=items.map((d,idx)=>{
    const cx=sx(d[3]), cy=sy(d[4]), r=Math.max(6,Math.min(17,5.5+Math.sqrt(d[2]/maxMc)*13));
    const fill=d[7]===1?"var(--buy)":d[7]===-1?"var(--sell)":(d[4]>0?"var(--inst)":"var(--ret)");
    const lbl=idx<7?`<text x="${(cx+r+3).toFixed(1)}" y="${(cy+4).toFixed(1)}" font-size="11.5" font-weight="600" fill="var(--ink)">${esc(d[0].length>9?d[0].slice(0,9)+"…":d[0])}</text>`:"";
    return `<g class="qn" data-i="${idx}" style="cursor:pointer"><circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${r.toFixed(1)}" fill="${fill}" fill-opacity="0.72" stroke="var(--card)" stroke-width="1.5"/>${lbl}</g>`;
  }).join("");

  box.innerHTML=`<svg viewBox="0 0 ${W} ${H}">
    <rect x="${mx}" y="${p.t}" width="${p.l+pw-mx}" height="${my-p.t}" fill="var(--buy)" fill-opacity="0.06"/>
    <rect x="${p.l}" y="${my}" width="${mx-p.l}" height="${p.t+ph-my}" fill="var(--sell)" fill-opacity="0.06"/>
    <rect x="${p.l}" y="${p.t}" width="${pw}" height="${ph}" fill="none" stroke="var(--bd)"/>
    <line x1="${mx}" y1="${p.t}" x2="${mx}" y2="${p.t+ph}" stroke="var(--faint)" stroke-dasharray="3,3"/>
    <line x1="${p.l}" y1="${my}" x2="${p.l+pw}" y2="${my}" stroke="var(--faint)" stroke-dasharray="3,3"/>
    <text x="${p.l+pw-6}" y="${p.t+16}" text-anchor="end" font-size="11.5" font-weight="700" fill="var(--buy)">쌍끌이 매집 (외인+기관)</text>
    <text x="${p.l+6}" y="${p.t+16}" text-anchor="start" font-size="11.5" font-weight="600" fill="var(--inst)">기관 주도</text>
    <text x="${p.l+6}" y="${p.t+ph-8}" text-anchor="start" font-size="11.5" font-weight="600" fill="var(--sell)">동반 매도 / 개인 역매수</text>
    <text x="${p.l+pw/2}" y="${H-6}" text-anchor="middle" font-size="11.5" fill="var(--mut)">외국인 순매수 (억원) →</text>
    <text x="15" y="${p.t+ph/2}" text-anchor="middle" font-size="11.5" fill="var(--mut)" transform="rotate(-90 15 ${p.t+ph/2})">기관 순매수 (억원) →</text>
    ${nodes}
  </svg>`;

  const tip=document.getElementById("tip");
  box.querySelectorAll(".qn").forEach(el=>{
    const d=items[Number(el.dataset.i)];
    el.onmouseenter=e=>{tip.innerHTML=`<b>${esc(d[0])}</b> (${esc(d[11])})<br/>외국인 ${fmt(d[3])} · 기관 ${fmt(d[4])}<br/>개인 ${fmt(d[5])} · 강도 ${d[8]>0?"+":""}${d[8]}bp`;tip.style.display="block";posTip(e)};
    el.onmousemove=posTip;
    el.onmouseleave=()=>tip.style.display="none";
    el.onclick=()=>openM(d,S.qScope==="s"?"섹터":"테마");
  });
}

function drawTrend(series){
  const box=document.getElementById("trendBox");
  const W=580,H=315,p={l:64,r:18,t:22,b:34},pw=W-p.l-p.r,ph=H-p.t-p.b;
  const vals=series.flatMap(d=>[d[4],d[5],d[6],0]);
  let mn=Math.min(...vals), mx=Math.max(...vals);
  if(mn===mx){mn-=100;mx+=100}
  const py=(mx-mn)*0.12; mn-=py; mx+=py;
  const sx=i=>series.length===1?p.l+pw/2:p.l+(i/(series.length-1))*pw;
  const sy=v=>p.t+((mx-v)/(mx-mn))*ph;
  const path=c=>series.map((d,i)=>`${i?"L":"M"}${sx(i).toFixed(1)},${sy(d[c]).toFixed(1)}`).join(" ");

  const grid=Array.from({length:5},(_,k)=>{
    const v=mn+((mx-mn)*k)/4, y=sy(v);
    return `<line x1="${p.l}" y1="${y.toFixed(1)}" x2="${p.l+pw}" y2="${y.toFixed(1)}" stroke="var(--bd)"/><text x="${p.l-7}" y="${(y+4).toFixed(1)}" text-anchor="end" font-size="11" fill="var(--mut)" class="num">${fmt(v,false)}</text>`;
  }).join("");
  const step=Math.max(1,Math.ceil(series.length/6));
  const xl=series.map((d,i)=>(i%step===0||i===series.length-1)?`<text x="${sx(i).toFixed(1)}" y="${H-10}" text-anchor="middle" font-size="11" fill="var(--mut)" class="num">${d[0]}</text>`:"").join("");
  const pts=series.map((d,i)=>`<g class="tp" data-i="${i}" style="cursor:pointer">
    <rect x="${(sx(i)-pw/Math.max(series.length,4)/2).toFixed(1)}" y="${p.t}" width="${(pw/Math.max(series.length,2)).toFixed(1)}" height="${ph}" fill="transparent"/>
    <circle cx="${sx(i).toFixed(1)}" cy="${sy(d[4]).toFixed(1)}" r="3.2" fill="var(--buy)"/>
    <circle cx="${sx(i).toFixed(1)}" cy="${sy(d[5]).toFixed(1)}" r="3.2" fill="var(--inst)"/>
    <circle cx="${sx(i).toFixed(1)}" cy="${sy(d[6]).toFixed(1)}" r="3.2" fill="var(--ret)"/>
  </g>`).join("");

  box.innerHTML=`<svg viewBox="0 0 ${W} ${H}">
    ${grid}
    <line x1="${p.l}" y1="${sy(0).toFixed(1)}" x2="${p.l+pw}" y2="${sy(0).toFixed(1)}" stroke="var(--faint)" stroke-dasharray="3,3"/>
    <path d="${path(6)}" fill="none" stroke="var(--ret)" stroke-width="2" stroke-dasharray="4,2"/>
    <path d="${path(5)}" fill="none" stroke="var(--inst)" stroke-width="2.4"/>
    <path d="${path(4)}" fill="none" stroke="var(--buy)" stroke-width="2.6"/>
    ${pts}${xl}
  </svg>`;

  const tip=document.getElementById("tip");
  box.querySelectorAll(".tp").forEach(el=>{
    const d=series[Number(el.dataset.i)];
    el.onmouseenter=e=>{tip.innerHTML=`<b>${d[0]}</b><br/>일간: 외 ${fmt(d[1])} / 기 ${fmt(d[2])} / 개 ${fmt(d[3])}<br/>누적: 외 ${fmt(d[4])} / 기 ${fmt(d[5])} / 개 ${fmt(d[6])}`;tip.style.display="block";posTip(e)};
    el.onmousemove=posTip;
    el.onmouseleave=()=>tip.style.display="none";
  });
}

function drawTable(mkt){
  const th=document.getElementById("th"), tb=document.getElementById("tbBody"), q=S.q.trim().toLowerCase();
  const tbWrap=document.getElementById("tbWrap");
  if(S.t==="st"){
    tbWrap.style.display="none";
    const ci={sm:6,f:3,o:4,i:5}[S.a];
    let rows=mkt.st.filter(r=>!q||r[0].toLowerCase().includes(q)||r[2].toLowerCase().includes(q));
    rows.sort((a,b)=>S.srt==="asc"?a[ci]-b[ci]:b[ci]-a[ci]);
    th.innerHTML=`<tr><th>#</th><th>종목명</th><th>시장</th><th>소속 섹터</th><th>외인+기관</th><th>외국인</th><th>기관</th><th>개인</th><th>기간 수익률</th></tr>`;
    tb.innerHTML=rows.map((r,idx)=>`<tr><td class="num mut">${idx+1}</td><td><b>${esc(r[0])}</b></td><td class="mut">${esc(r[1])}</td><td>${esc(r[2])}</td><td class="num ${cls(r[6])}"><b>${fmt(r[6])}</b></td><td class="num ${cls(r[3])}">${fmt(r[3])}</td><td class="num ${cls(r[4])}">${fmt(r[4])}</td><td class="num ${cls(r[5])}">${fmt(r[5])}</td><td class="num ${cls(r[7])}">${pct(r[7])}</td></tr>`).join("");
    return;
  }
  tbWrap.style.display="inline-flex";
  const idx=AI[S.a];
  let rows=mkt[S.t].filter(r=>(!S.tb||r[7]===1)&&(!q||r[0].toLowerCase().includes(q)||r[13].some(s=>s[0].toLowerCase().includes(q))));
  if(S.srt==="desc") rows.sort((a,b)=>b[idx]-a[idx]);
  else if(S.srt==="asc") rows.sort((a,b)=>a[idx]-b[idx]);
  else if(S.srt==="bp") rows.sort((a,b)=>b[8]-a[8]);
  else rows.sort((a,b)=>b[9]-a[9]||b[6]-a[6]);

  const maxA=Math.max(1,...rows.map(r=>Math.abs(r[idx])));
  th.innerHTML=`<tr><th>#</th><th>${S.t==="s"?"섹터(업종)":"테마"}</th><th>수급 시그널</th><th>${AN[S.a]} 비중</th><th>외인+기관</th><th>외국인</th><th>기관</th><th>개인</th><th>강도(bp)</th><th>확산도</th><th>수익률</th></tr>`;
  if(!rows.length){tb.innerHTML=`<tr><td colspan="11" style="text-align:center;padding:28px" class="mut">조건에 맞는 항목이 없습니다.</td></tr>`;return}
  tb.innerHTML=rows.map((r,k)=>{
    const v=r[idx], w=Math.min(100,(Math.abs(v)/maxA)*100).toFixed(1);
    const leads=r[13].slice(0,2).map(s=>s[0]).join(", ");
    return `<tr class="clk" data-k="${k}"><td class="num mut">${k+1}</td><td><b>${esc(r[0])}</b> <span class="mut">${r[1]}종목 · ${esc(leads)}</span></td><td><span class="badge b-${esc(r[12])}">${esc(r[11])}</span></td><td><div class="dbar"><div class="dbar-l">${v<0?`<div style="width:${w}%;background:var(--sell);height:100%"></div>`:""}</div><div style="background:var(--bd2);height:100%"></div><div class="dbar-r">${v>0?`<div style="width:${w}%;background:var(--buy);height:100%"></div>`:""}</div></div></td><td class="num ${cls(r[6])}"><b>${fmt(r[6])}</b></td><td class="num ${cls(r[3])}">${fmt(r[3])}</td><td class="num ${cls(r[4])}">${fmt(r[4])}</td><td class="num ${cls(r[5])}">${fmt(r[5])}</td><td class="num ${cls(r[8])}">${r[8]>0?"+":""}${r[8]}</td><td class="num">${r[9]}%</td><td class="num ${cls(r[10])}">${pct(r[10])}</td></tr>`;
  }).join("");
  tb.querySelectorAll("tr.clk").forEach(tr=>tr.onclick=()=>openM(rows[Number(tr.dataset.k)],S.t==="s"?"섹터":"테마"));
}

function openM(d,kind){
  document.getElementById("mKind").textContent=`${kind} 상세 수급 · ${DATA.w[S.w].p}`;
  document.getElementById("mTitle").textContent=d[0];
  document.getElementById("mBody").innerHTML=`<div class="row" style="gap:8px"><span class="badge b-${esc(d[12])}">${esc(d[11])}</span><span class="mut">추적 ${d[1]}종목 · 시총 ${fmt(d[2],false)} · 기간 수익률 ${pct(d[10])}</span></div>
    <div class="dstats">
      <div class="dstat"><div class="mut">외국인</div><div class="num ${cls(d[3])}" style="font-size:15px;font-weight:700">${fmt(d[3])}</div></div>
      <div class="dstat"><div class="mut">기관</div><div class="num ${cls(d[4])}" style="font-size:15px;font-weight:700">${fmt(d[4])}</div></div>
      <div class="dstat"><div class="mut">개인</div><div class="num ${cls(d[5])}" style="font-size:15px;font-weight:700">${fmt(d[5])}</div></div>
      <div class="dstat"><div class="mut">외인+기관</div><div class="num ${cls(d[6])}" style="font-size:15px;font-weight:700">${fmt(d[6])}</div></div>
      <div class="dstat"><div class="mut">시총대비 강도</div><div class="num ${cls(d[8])}" style="font-size:15px;font-weight:700">${d[8]>0?"+":""}${d[8]}bp</div></div>
      <div class="dstat"><div class="mut">매수 확산도</div><div class="num" style="font-size:15px;font-weight:700">${d[9]}%</div></div>
    </div>
    <h2 style="margin-bottom:8px">핵심 수급 주도 종목</h2>
    <div class="tbl-wrap"><table><thead><tr><th>종목</th><th>외국인</th><th>기관</th><th>개인</th><th>수익률</th></tr></thead><tbody>
    ${d[13].map(s=>`<tr><td><b>${esc(s[0])}</b> <span class="mut">${esc(s[1])}</span></td><td class="num ${cls(s[2])}">${fmt(s[2])}</td><td class="num ${cls(s[3])}">${fmt(s[3])}</td><td class="num ${cls(s[4])}">${fmt(s[4])}</td><td class="num ${cls(s[5])}">${pct(s[5])}</td></tr>`).join("")}
    </tbody></table></div>`;
  document.getElementById("mBg").classList.add("open");
}

document.getElementById("mX").onclick=()=>document.getElementById("mBg").classList.remove("open");
document.getElementById("mBg").onclick=e=>{if(e.target.id==="mBg")e.target.classList.remove("open")};
document.addEventListener("keydown",e=>{if(e.key==="Escape")document.getElementById("mBg").classList.remove("open")});

[["wSeg","w"],["mSeg","m"],["aSeg","a"],["qSeg","qScope"],["tSeg","t"]].forEach(([id,k])=>{
  document.querySelectorAll(`#${id} button`).forEach(b=>b.onclick=()=>{
    S[k]=b.dataset.v;
    document.querySelectorAll(`#${id} button`).forEach(x=>x.classList.toggle("on",x===b));
    if(k==="qScope") drawQuad(DATA.w[S.w].m[S.m]);
    else if(k==="a"||k==="t") drawTable(DATA.w[S.w].m[S.m]);
    else draw();
  });
});
document.getElementById("q").oninput=e=>{S.q=e.target.value;drawTable(DATA.w[S.w].m[S.m])};
document.getElementById("srt").onchange=e=>{S.srt=e.target.value;drawTable(DATA.w[S.w].m[S.m])};
document.getElementById("tb").onchange=e=>{S.tb=e.target.checked;drawTable(DATA.w[S.w].m[S.m])};
draw();
</script>
</body>
</html>
"""

MANIFEST_JSON = """{
  "name": "국장 주간·월간 수급 리서치 보드",
  "short_name": "국장 수급보드",
  "description": "매주 토요일 KOSPI·KOSDAQ 외국인·기관·개인 1주일·1개월 누적 수급 섹터·테마 분석 대시보드",
  "start_url": "./",
  "display": "standalone",
  "background_color": "#f6f6f3",
  "theme_color": "#141619",
  "icons": [
    {
      "src": "icon.svg",
      "sizes": "any",
      "type": "image/svg+xml"
    }
  ]
}
"""

ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">
  <rect width="128" height="128" rx="26" fill="#141619"/>
  <rect x="20" y="72" width="18" height="34" rx="4" fill="#3b7bff"/>
  <rect x="46" y="48" width="18" height="58" rx="4" fill="#0d7a5f"/>
  <rect x="72" y="26" width="18" height="80" rx="4" fill="#d92d20"/>
  <circle cx="102" cy="34" r="9" fill="#f59e0b"/>
  <text x="64" y="121" text-anchor="middle" font-family="sans-serif" font-weight="700" font-size="13" fill="#e5e7eb">KRX</text>
</svg>
"""


def export_mobile_and_gemini_bundle(
    report: dict[str, Any],
    docs_dir: Path | str,
    dashboard_url: str = "",
) -> dict[str, str]:
    """Write docs/summary.md, docs/index.html (PC+mobile PWA dashboard), manifest, icon, and latest.json."""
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

    (out / "manifest.json").write_text(MANIFEST_JSON, encoding="utf-8")
    (out / "icon.svg").write_text(ICON_SVG, encoding="utf-8")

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
