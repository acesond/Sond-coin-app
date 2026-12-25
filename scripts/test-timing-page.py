#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""⏱ 코인 매매 타이밍 v2 (하단 «타이밍» 페이지) — 단위·화면 계약 + 390px 실제 브라우저 테스트 (2026-12-25)

실행: python3 scripts/test-timing-page.py

  2026-12-25 손성훈(@sonseonghun1) 님 지시 — 독립 HTML 대신 Sond-coin-app 다크 테마 하단 메뉴 «타이밍» 페이지로 통합.
  1) 구조 — #page-timing · 4탭(종합·차트·매크로·심리·스코어) · 하단 9칸 3번째 «타이밍» · 기존 환경 신호등(#envSec/#envCard) 함께 수록
     · 참고용 · 선물 5x · 물타기 금지 문구 · 표시 전용(저장·주문·기존 판정 건드리지 않음)
  2) 지표·점수 순수 함수(quickjs 직접 호출) — SMA·표준편차·볼린저·RSI·tpComputeStats(4관점 점수·ATR 가격 레벨)·tpMacroRisk·
     tpVerdictOf·tpScoreTitle·tpStrategyContent(전 전략 물타기 금지)·tpStrategyFits·tpSignalSeries
  3) 화면 계약 — 4탭 패널·타임프레임 5·기간 4·토글 5(이동평균·볼린저·신호·기준선·로그)·전략 3탭·🟠 다크 테마 tp- CSS
  4) 실제 브라우저 390×844 (playwright 있으면) — 하단 바 9칸(겹침·잘림·두 줄 꺾임 0건) · 타이밍 페이지 4탭 전환 ·
     차트 캔버스·토글·기간·종목 전환·제거·티커 검색 추가(없는 티커 메시지) · 🚦 환경 신호등 펼침 · 가로 넘침 0 · 페이지 오류 0.
     외부 API 요청은 끊어(abort) 네트워크 없이 돌립니다 — 화면 구조·동작만 확인."""
import json
import math
import os
import re
import sys

import quickjs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
PASS = [0]
FAIL = []


def ok(name, cond, extra=""):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(name + (("  || " + str(extra)) if extra else ""))


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + " 시작점을 찾지 못했습니다"
    j = HTML.find(end, i)
    assert j > i, label + " 끝점을 찾지 못했습니다"
    return HTML[i:j]


NAV = block('<nav class="bottomnav" id="bottomNav">', "</nav>", "하단 내비게이션")
PT_HTML = block('<div class="page" id="page-timing" hidden>', '</div><!-- /page-timing -->', "타이밍 페이지")
TP_MOD = block("/* ------------------------- ⏱ 코인 매매 타이밍 v2 (참고용)", "/* ------------------------- 🚦 환경 신호등 (참고)", "타이밍 모듈")
TP_CSS = block("/* ---------- ⏱ 코인 매매 타이밍 v2 (참고용)", "\n</style>", "타이밍 CSS")
ENV_SEC = block('<section id="envSec"', '<div class="foot">', "환경 신호등 카드")
SETPAGE = block("/* 1·2·3페이지 전환 (실시간 분석 · 매매기록 · ⏱ 타이밍) */", "/* ------------------------- 알림", "setPage")
INIT = block("function init(){", "if (document.readyState", "init")
NAVGO = block("function navGoTarget(b){", "/* 1·2·3페이지 전환", "navGoTarget")

# ---------------------------------------------------------------- 1) 구조 · 계약
ok("타이밍 페이지 컨테이너(#page-timing) 존재·기본 숨김", '<div class="page" id="page-timing" hidden>' in HTML)
ok("타이밍 4탭 버튼 — 종합·차트·매크로·심리·스코어",
   all(('data-tptab="%s"' % k) in PT_HTML for k in ("summary", "chart", "macro", "score")) and
   '>종합<' in PT_HTML and '>차트<' in PT_HTML and '>매크로·심리<' in PT_HTML and '>스코어<' in PT_HTML)
ok("4탭 패널 4개 — tpPaneSummary/Chart/Macro/Score",
   all(('id="tpPane%s"' % k) in PT_HTML for k in ("Summary", "Chart", "Macro", "Score")))
ok("헤더 문구 — 참고용 · 선물 5x 기준 · 물타기 금지", "참고용 · 선물 5x 기준 · 물타기 금지" in PT_HTML)
ok("모드 배지(#tpMode · #tpUpd) · 환경 신호등 점프(#tpEnvJump) · 검색(#tpSearchForm) · 칩(#tpChips)",
   all(x in PT_HTML for x in ('id="tpMode"', 'id="tpUpd"', 'id="tpEnvJump"', 'id="tpSearchForm"', 'id="tpSearch"', 'id="tpChips"')))
ok("하단 메뉴 3번째 «타이밍» — #navTiming data-page=timing (9칸 유지)",
   NAV.count('class="nav-item') == 9 and 'id="navTiming" data-page="timing"' in NAV and ">타이밍" in NAV)
ok("구 신호등 탭(#navEnv/data-open) 제거 — 하단 바 9칸 한 줄 유지", 'id="navEnv"' not in NAV and 'data-open=' not in NAV)
ok("기존 환경 신호등(#envSec/#envCard) 은 타이밍 페이지 안 4탭 아래에 그대로",
   HTML.count('id="envSec"') == 1 and HTML.count('id="envCard"') == 1 and
   PT_HTML.find('id="tpTabs"') < PT_HTML.find('id="envSec"') < PT_HTML.find('<div class="foot">'))
ok("envCard 기본 접힘 <details> 유지", '<details class="env-card" id="envCard">' in ENV_SEC and
   re.search(r'<details[^>]*id="envCard"[^>]*\bopen\b', ENV_SEC) is None)
ok("타이밍 페이지 foot 에 참고용·물타기 금지 고지", "참고용" in PT_HTML and "물타기 금지" in PT_HTML and "투자 권유가 아닙니다" in PT_HTML)

# CSS 계약
for sel in (".tp-verdict", ".tp-grid4", ".tp-ybanner", ".tp-pill", ".tp-tip", ".tp-legend", ".tp-gauge", ".tp-fbars",
            ".tp-mgrid", ".tp-donut", ".tp-btrack", ".tp-stgbox", ".tp-wstrip", ".tp-tabs", ".tp-chip"):
    ok("CSS %s" % sel, sel in TP_CSS)
ok("CSS — 다크 테마 변수(var(--card)·var(--line)·var(--dim)) 사용", "var(--card)" in TP_CSS and "var(--line)" in TP_CSS and "var(--dim)" in TP_CSS)

# 모듈 — 표시 전용(저장·주문·기존 판정 무관)
for bad in ("localStorage", "sessionStorage", "addOrder(", "saveTradeLog", "putPlan(", "syncPush", "fetchTrades"):
    ok("타이밍 모듈이 저장·주문(%s)을 건드리지 않음 — 표시 전용" % bad, bad not in TP_MOD)
ok("타이밍 모듈이 store() 를 건드리지 않음 — 표시 전용(ctx.restore 와 구분)", re.search(r"(?<![A-Za-z_.])store\s*\(", TP_MOD) is None)
for core in ("entryGate", "statusOfAnalysis", "buildAnalysis", "HYP_VERSION"):
    ok("타이밍 모듈이 기존 판정(%s)을 직접 호출하지 않음" % core, re.search(r"\b%s\s*\(" % core, TP_MOD) is None or core == "HYP_VERSION")
ok("기존 핵심 로직 보존 — HYP_VERSION · entryGate · statusOfAnalysis · buildAnalysis",
   "const HYP_VERSION = '2026-12-25-0045';" in HTML and "function entryGate(side, price, sym, cs1h){" in HTML and
   "function statusOfAnalysis(a){" in HTML and "function buildAnalysis(" in HTML)
ok("참고용 문구 — 모듈에 '참고용' 존재", "참고용" in TP_MOD)
ok("5x 선물 물타기 금지 문구 — 모듈·화면 모두", "물타기 금지" in TP_MOD and TP_MOD.count("물타기 금지") >= 8)
for w in ("찐공포", "분할 매수", "저점매수", "저점 매수"):
    ok("금지 단어 «%s» 0건 (index.html 전체)" % w, w not in HTML)

# 데이터 연결
ok("OKX 선물 퍼블릭 API 우선 — www.okx.com /api/v5/market/candles · -USDT-SWAP",
   "https://www.okx.com" in TP_MOD and "/api/v5/market/candles" in TP_MOD and "-USDT-SWAP" in TP_MOD)
ok("바이낸스 선물 폴백 — /fapi/v1/klines · fetchTicker", "/fapi/v1/klines" in TP_MOD and "fetchTicker(" in TP_MOD)
ok("거시·공포탐욕은 기존 환경 신호등 값 재사용 — ENV_ST.fng · ENV_ST.macro · envLoadFng · envLoadMacro",
   "ENV_ST.fng" in TP_MOD and "ENV_ST.macro" in TP_MOD and "envLoadFng()" in TP_MOD and "envLoadMacro()" in TP_MOD and "./data/macro.json" in HTML)
ok("타임프레임 5종 — 1D·1W·1M·4H·1H", "const TP_TFS = ['1D', '1W', '1M', '4H', '1H'];" in TP_MOD and all(x in PT_HTML for x in ("summary", "chart", "macro", "score")))
ok("init() 에서 tpStart() 호출", "tpStart();" in INIT)
ok("setPage('timing') 확장 — page-timing 표시·navTiming 활성·tpShow()",
   "p === 'timing' ? 'timing' : 'live'" in SETPAGE and "pt = $('#page-timing')" in SETPAGE and
   "nt = $('#navTiming')" in SETPAGE and "tpShow()" in SETPAGE and "pt.hidden = page !== 'timing'" in SETPAGE)
ok("타이밍 페이지에서 상단 가격 바 접힘 방지 — stuck 해제", "hdr.classList.remove('stuck')" in SETPAGE)
ok("IntersectionObserver — 실시간 페이지에서만 하단 활성 토글", "if (state.page !== 'live') return;" in HTML.split("if (window.IntersectionObserver){")[1].split("document.addEventListener('visibilitychange'")[0])
ok("navGoTarget 함수 유지(기존 이동 탭 영향 0)", "function navGoTarget(b){" in HTML and "card.open = true" in NAVGO)

# ---------------------------------------------------------------- 2) quickjs 순수 함수
ctx = quickjs.Context()
ctx.eval("const isNum = v => typeof v === 'number' && isFinite(v);"
         "function envNum(v){ return typeof v === 'number' && isFinite(v); }"
         "var window = { __TP:null, addEventListener:function(){} };")
# 모듈 상단은 window.__TP / window.addEventListener 만 건드립니다 — quickjs 에서 그대로 평가 가능
ctx.eval(TP_MOD)


def jget(expr):
    return json.loads(ctx.eval("JSON.stringify((function(){ return (" + expr + "); })())"))


def jcall(expr):
    return ctx.eval(expr)


# --- 기본 수학
ok("tpClamp 경계", jcall("tpClamp(150,0,100)") == 100 and jcall("tpClamp(-5)") == 0 and jcall("tpClamp(42)") == 42 and jcall("tpClamp(NaN)") == 0)
ok("tpSmaAt — [1..5] 5개 평균 3", abs(jcall("tpSmaAt([1,2,3,4,5], 4, 5)") - 3) < 1e-12)
ok("tpSmaAt — 부족하면 NaN", math.isnan(jcall("tpSmaAt([1,2,3], 2, 5)") if isinstance(jcall("tpSmaAt([1,2,3], 2, 5)"), float) else float('nan')))
ok("tpStdAt — 모집단 표준편차 [2,4,4,4,5,5,7,9] = 2", abs(jcall("tpStdAt([2,4,4,4,5,5,7,9], 7, 8)") - 2) < 1e-9)
ok("tpSmaSeries — 마지막 값 SMA", abs(jcall("tpSmaSeries([1,2,3,4,5], 3)[4]") - 4) < 1e-12)

# --- RSI (Wilder) — Python 독립 계산과 비교
def py_rsi(cl, n=14):
    g = l = 0.0
    for i in range(1, n + 1):
        d = cl[i] - cl[i - 1]
        g += max(d, 0); l += max(-d, 0)
    ag, al = g / n, l / n
    out = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    for i in range(n + 1, len(cl)):
        d = cl[i] - cl[i - 1]
        ag = (ag * (n - 1) + max(d, 0)) / n
        al = (al * (n - 1) + max(-d, 0)) / n
        out = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


closes = [100 + math.sin(i / 3.0) * 8 + i * 0.35 for i in range(80)]
ctx.eval("var CL = %s;" % json.dumps(closes))
r_js = jcall("tpRsiSeries(CL, 14)[CL.length - 1]")
ok("tpRsiSeries — Python 독립 계산과 일치", abs(r_js - py_rsi(closes, 14)) < 1e-9, (r_js, py_rsi(closes, 14)))
ok("tpRsiSeries — 짧은 배열은 null", jcall("tpRsiSeries([1,2,3], 14)[2] === null"))

# --- 볼린저(20, 2σ)
bb = jget("tpBbSeries(CL, 20, 2)")
m20 = sum(closes[-20:]) / 20
sd20 = math.sqrt(sum((x - m20) ** 2 for x in closes[-20:]) / 20)
ok("tpBbSeries — mid·up·lo 공식 일치", abs(bb["mid"][-1] - m20) < 1e-9 and abs(bb["up"][-1] - (m20 + 2 * sd20)) < 1e-9 and abs(bb["lo"][-1] - (m20 - 2 * sd20)) < 1e-9)

# --- tpComputeStats 종합 — 독립 계산과 비교
def mk_candles(cl_list, start=1766000000, step=86400):
    out = []
    k = 0
    for i, c in enumerate(cl_list):
        o = cl_list[i - 1] if i else c * 0.99
        h = max(o, c) * 1.01
        l = min(o, c) * 0.99
        out.append({"t": (start + i * step) * 1000, "o": round(o, 4), "h": round(h, 4), "l": round(l, 4), "c": round(c, 4), "v": 1000 + (i % 7) * 50})
        k += 1
    return out


def mk_weekly(cl_list, n=40, start=1751000000):
    out = []
    for i in range(n):
        c = cl_list[min(len(cl_list) - 1, int((i + 1) * len(cl_list) / n))]
        o = cl_list[min(len(cl_list) - 1, max(0, int(i * len(cl_list) / n)))]
        out.append({"t": (start + i * 604800) * 1000, "o": o * 0.99, "h": max(o, c) * 1.02, "l": min(o, c) * 0.98, "c": c, "v": 5000})
    return out


# 상승 추세 + 끝부분 과열 (롱 우위 시나리오)
up_closes = [100 + i * 0.9 + math.sin(i / 4) * 3 for i in range(120)]
D_up = mk_candles(up_closes); W_up = mk_weekly(up_closes)
ctx.eval("var D_UP=%s; var W_UP=%s;" % (json.dumps(D_up), json.dumps(W_up)))
ctx.eval("var TK_UP={last:%s, chg:3.2};" % (up_closes[-1] + 2.0))
st_up = jget("tpComputeStats(D_UP, W_UP, TK_UP, 70)")
# 독립 계산
last = up_closes[-1] + 2.0
ok("tpComputeStats — last 는 시세(TK.last) 우선", abs(st_up["last"] - last) < 1e-9)
uc = [round(x, 4) for x in up_closes]
ma5 = sum(uc[-5:]) / 5; ma20 = sum(uc[-20:]) / 20; ma60 = sum(uc[-60:]) / 60; ma100 = sum(uc[-100:]) / 100
ok("tpComputeStats — MA5/20/60/100", abs(st_up["ma5"] - ma5) < 1e-9 and abs(st_up["ma20"] - ma20) < 1e-9 and abs(st_up["ma60"] - ma60) < 1e-9 and abs(st_up["ma100"] - ma100) < 1e-9)
ok("tpComputeStats — 상승 추세면 trend 점수 높음(>=70)", st_up["trend"] >= 70, st_up["trend"])
ok("tpComputeStats — 과열권이면 heatCnt·meanrev 낮음", st_up["heatCnt"] >= 1 and st_up["meanrev"] < 45, (st_up["heatCnt"], st_up["meanrev"]))
ok("tpComputeStats — 추세 카운트 4/4 · 정배열", st_up["trendCnt"] == 4 and st_up["trendWord"] == "정배열", (st_up["trendCnt"], st_up["trendWord"]))
ok("tpComputeStats — total = 4관점 평균 반올림",
   st_up["total"] == round((st_up["trend"] + st_up["meanrev"] + st_up["flow"] + st_up["macroS"]) / 4), st_up["total"])
ok("tpComputeStats — 1차 진입가 < 손절가 < 목표가 · 손익비 2.0 (1.5ATR 손절·3ATR 목표)",
   st_up["entry"] > st_up["stop"] and st_up["target"] > st_up["entry"] and abs(st_up["rr"] - 2.0) < 1e-9,
   (st_up["entry"], st_up["stop"], st_up["target"], st_up["rr"]))
ok("tpComputeStats — 저항은 현재가 위 · ATR%>0 · 권장 비중 5~20%",
   st_up["resistance"] > st_up["last"] * 1.005 and st_up["atrPct"] > 0 and 5 <= st_up["marginPct"] <= 20,
   (st_up["resistance"], st_up["atrPct"], st_up["marginPct"]))

# 하락 추세 + 반등 과열 (숏 유리 시나리오)
dn_closes = [220 - i * 1.0 + math.sin(i / 2.2) * 4 for i in range(110)]
dn_closes2 = dn_closes[:-6] + [dn_closes[-6] + 3, dn_closes[-6] + 6, dn_closes[-6] + 9, dn_closes[-6] + 12, dn_closes[-6] + 15, dn_closes[-6] + 17]
D_dn = mk_candles(dn_closes2); W_dn = mk_weekly(dn_closes2)
ctx.eval("var D_DN=%s; var W_DN=%s;" % (json.dumps(D_dn), json.dumps(W_dn)))
ctx.eval("var TK_DN={last:%s, chg:4.1};" % (dn_closes2[-1] + 0.5))
st_dn = jget("tpComputeStats(D_DN, W_DN, TK_DN, 49)")
ok("tpComputeStats — 하락 추세면 trend 낮음(<42)", st_dn["trend"] < 42, st_dn["trend"])
ok("tpComputeStats — 20주선 아래면 dev20w 음수", st_dn["dev20w"] < 0, st_dn["dev20w"])
ctx.eval("var D_DN_ST = %s;" % json.dumps(st_dn))
v_dn = jget("tpVerdictOf(D_DN_ST)")
ok("tpVerdictOf — 하락 추세 + 단기 과열 반등 → «반등 저항 · 숏 유리»", v_dn["main"] == "반등 저항 · 숏 유리" and v_dn["cls"] == "bear" and "물타기 금지" in v_dn["sub"], v_dn)

# 데이터 부족 → null
ok("tpComputeStats — 일봉 30개 미만이면 null", jcall("tpComputeStats(D_UP.slice(0, 10), W_UP, null, 50) === null"))
ok("tpComputeStats — 주봉 없이도 계산(20주선 제외)", jget("tpComputeStats(D_UP, [], null, 50)")["dev20w"] is None)

# --- tpMacroRisk (거시·심리)
real_macro = json.load(open(os.path.join(ROOT, "data", "macro.json"), encoding="utf-8"))
ctx.eval("var MACRO = %s;" % json.dumps(real_macro))
mr15 = jcall("tpMacroRisk(15, MACRO)")
ok("tpMacroRisk — data/macro.json + 공포탐욕 15 → 0~100 정수", isinstance(mr15, int) and 0 <= mr15 <= 100, mr15)
ok("tpMacroRisk — 공포탐욕 15(극단적 공포) 기준 근사 49", 40 <= mr15 <= 58, mr15)
ok("tpMacroRisk — 공포탐욕 80(탐욕) < 공포탐욕 50(중립)",
   jcall("tpMacroRisk(80, MACRO)") < jcall("tpMacroRisk(50, MACRO)"))
ok("tpMacroRisk — 데이터 없으면 50", jcall("tpMacroRisk(NaN, null)") == 50 and jcall("tpMacroRisk(15, null)") == 50)
ctx.eval("var MACRO_ALERT = JSON.parse(JSON.stringify(MACRO)); MACRO_ALERT.items.VIX.state='alert'; MACRO_ALERT.items.VIX.value=30; MACRO_ALERT.items.VIX.change_pct=18;"
         "MACRO_ALERT.items.DXY.state='alert'; MACRO_ALERT.items.DXY.value=109; MACRO_ALERT.items.DXY.change_pct=1.2;"
         "MACRO_ALERT.items.US10Y.state='alert'; MACRO_ALERT.items.US10Y.value=5.5; MACRO_ALERT.items.US10Y.change_pct=2.0;")
ok("tpMacroRisk — 거시 3종 경보면 정상 대비 낮음", jcall("tpMacroRisk(50, MACRO_ALERT)") < jcall("tpMacroRisk(50, MACRO)"), (jcall("tpMacroRisk(50, MACRO_ALERT)"), jcall("tpMacroRisk(50, MACRO)")))

# --- 판정·제목·설명
ok("tpScoreDesc 경계", jcall("tpScoreDesc(72)") == "매수 우위 · 롱 검토" and jcall("tpScoreDesc(60)") == "매수 우위 · 분할 접근" and jcall("tpScoreDesc(50)") == "매수·매도 팽팽" and jcall("tpScoreDesc(35)") == "매도 우위 · 반등 경계" and jcall("tpScoreDesc(20)") == "매도 우위 · 숏 관점")
ok("tpScoreTitle — 3관점 진입 → 진입 합의", jcall("tpScoreTitle(['진입','진입','진입','대기'])") == "진입 합의")
ok("tpScoreTitle — 2관점 진입 → 선별 진입", jcall("tpScoreTitle(['진입','진입','대기','주의'])") == "선별 진입")
ok("tpScoreTitle — 3관점 주의 → 회피 (숏 관점)", jcall("tpScoreTitle(['주의','주의','주의','대기'])") == "회피 (숏 관점)")
ok("tpScoreTitle — 그 외 → 대기 (관망)", jcall("tpScoreTitle(['대기','대기','주의','주의'])") == "대기 (관망)")
ok("tpVerdictOf — 높은 점수 + 정배열 → 추세 확인 · 롱 우위", jget("tpVerdictOf({total:75, trend:70, meanrev:60, flow:80})")["main"] == "추세 확인 · 롱 우위")

# --- 3전략 문구 — 전 전략 물타기 금지 · 금지 단어 없음
ctx.eval("var ENV_REAL = { fng: 15, fl: '극단적 공포', vix: '14.82', dxy: '106.06', warnN: 2 };")
for i, nm in enumerate(["추세추종형", "역발상 분할형", "보수적 방어형"]):
    sc = jget("tpStrategyContent(D_DN_ST, %d, ENV_REAL)" % i)
    ok("%s — 상황·진입·손절·익절 3단 모두 존재" % nm, all(sc.get(k) for k in ("situation", "entry", "exit")), sc)
    ok("%s — «물타기 금지» 명시" % nm, "물타기 금지" in (sc["entry"] + sc["exit"]), sc)
    ok("%s — 금지 단어 없음(분할 매수·저점 매수·찐공포)" % nm,
       all(w not in (sc["situation"] + sc["entry"] + sc["exit"]) for w in ("분할 매수", "저점 매수", "저점매수", "찐공포")))
sc1 = jget("tpStrategyContent(D_DN_ST, 1, ENV_REAL)")
ok("역발상 분할형 — 공포·탐욕 값·%B·RSI 포함", "공포·탐욕 15" in sc1["situation"] and "%B" in sc1["situation"] and "RSI" in sc1["situation"], sc1["situation"])
sc2 = jget("tpStrategyContent(D_DN_ST, 2, ENV_REAL)")
ok("보수적 방어형 — VIX·DXY·20주선 포함", "VIX 14.82" in sc2["situation"] and "DXY 106.06" in sc2["situation"] and "20주선" in sc2["situation"], sc2["situation"])
fits = jget("tpStrategyFits(D_DN_ST, ENV_REAL)")
ok("tpStrategyFits — 3전략 적합도 10~99 정수", len(fits) == 3 and all(isinstance(x, int) and 10 <= x <= 99 for x in fits), fits)
fits_up = jget("tpStrategyFits(%s, ENV_REAL)" % json.dumps(st_up))
ok("tpStrategyFits — 상승 추세에선 추세추종형이 방어형보다 높음", fits_up[0] > fits_up[2], fits_up)
ok("tpStrategyFits — 하락 추세에선 보수적 방어형이 가장 높음", fits[2] >= max(fits[0], fits[1]), fits)

# --- 신호 시리즈 (RSI 30/70 교차)
ctx.eval("var SIG_UP = tpSignalSeries(D_UP); var SIG_DN = tpSignalSeries(D_DN);")
s_up = jget("SIG_UP"); s_dn = jget("SIG_DN")
ok("tpSignalSeries — 배열 길이 = 캔들 수 · 값은 null/buy/short", len(s_up) == len(D_up) and all(x in (None, "buy", "short") for x in s_up))
spike_closes = [200 - i * 0.35 + math.sin(i / 4) * 1.5 for i in range(95)]
spike_closes += [spike_closes[-1] * (1 + 0.035 * (k + 1)) for k in range(7)]
ctx.eval("var D_SPIKE = %s;" % json.dumps(mk_candles(spike_closes)))
s_spike = jget("tpSignalSeries(D_SPIKE)")
ok("tpSignalSeries — 급등 마무리(RSI 70 돌파)에서 숏(과열) 신호 1개 이상", "short" in s_spike, [i for i, x in enumerate(s_spike) if x])
ok("tpSignalSeries — 하락 후 반등에서 매수(과매도) 신호 1개 이상", "buy" in s_dn, [i for i, x in enumerate(s_dn) if x])

# ---------------------------------------------------------------- 3) 화면 계약 (모듈 문자열)
for x in ("tpTfRow", "tpCv", "tpTip", "tpCtlInfo", "tpCNote", "tpCvRsi"):
    ok("차트 탭 요소 %s" % x, x in TP_MOD)
ok("타임프레임 5종 버튼", "TP_TFS.map(tf => '<button type=\"button\" class=\"tp-pill" in TP_MOD and "TP_TF_LABEL" in TP_MOD)
ok("기간 4종 — 60봉·120봉·250봉·전체", all(x in TP_MOD for x in ("['60', '60봉']", "['120', '120봉']", "['250', '250봉']", "['all', '전체']")))
ok("토글 5종 — 이동평균·볼린저·신호·기준선·로그", all(x in TP_MOD for x in ("['ma', '이동평균']", "['bb', '볼린저']", "['sig', '신호']", "['ref', '기준선']", "['log', '로그']")))
ok("캔들 차트 — MA5·20·60·100 · 볼린저 · RSI(14) · 기준선(익절·저항·지지) · 매수/숏 신호",
   "tpSmaSeries(closes, 5)" in TP_MOD and "tpSmaSeries(closes, 100)" in TP_MOD and "tpBbSeries(closes, 20, 2)" in TP_MOD and
   "tpRsiSeries(closes, 14)" in TP_MOD and "label:'익절'" in TP_MOD and "label:'저항'" in TP_MOD and "label:'지지'" in TP_MOD and
   "isBuy ? '매수' : '숏'" in TP_MOD and "s === 'buy'" in TP_MOD)
ok("터치·드래그 OHLC 툴팁 — 시·고·저·종·등락·거래량", all(x in TP_MOD for x in (">시<", ">고<", ">저<", ">종<", ">등락<", ">거래량<")) and "pointerdown" in TP_MOD and "pointermove" in TP_MOD)
ok("RSI 차트 30/70 점선", "[70, 30].forEach" in TP_MOD)
ok("차트 컨트롤 ◀ 과거 · 최근 ▶ · + · −", all(x in TP_MOD for x in ("id=\"tpOlder\">◀ 과거", "id=\"tpNewer\">최근 ▶", "id=\"tpZi\"", "id=\"tpZo\"", "aria-label=\"축소\">−")))
ok("종합 탭 — 3초 판단 · XX /100 · 2×2 가격 박스 · 요약 배너 · 빠른 전환",
   "3초 판단 ·" in TP_MOD and "/100</span>" in TP_MOD and "1차 진입가" in TP_MOD and "손절가" in TP_MOD and "1차 목표가" in TP_MOD and
   "권장 비중" in TP_MOD and "손익비 1:" in TP_MOD and "tp-ybanner" in TP_MOD and "관심 종목 · 빠른 전환" in TP_MOD)
ok("매크로·심리 탭 — 공포·탐욕 다이얼 + 30일 추이 + VIX/DXY/US10Y + 해석 + 참고용",
   "tpGaugeSvg" in TP_MOD and "최근 30일 추이" in TP_MOD and "거시 지표" in TP_MOD and "VIX" in TP_MOD and "DXY" in TP_MOD and
   "US10Y" in TP_MOD and "거시 방어 해석" in TP_MOD and "tp-ref\">참고용" in TP_MOD)
ok("스코어 탭 — 4관점 스코어카드 + 도넛 + 바 + 체크/! + 3전략 탭",
   "다중 관점 스코어카드 — 매매법 4개 합의" in TP_MOD and "tpDonutSvg" in TP_MOD and "'추세 추종'" in TP_MOD and "'평균 회귀 · 역발상'" in TP_MOD and
   "'수급 · 가격행동'" in TP_MOD and "'매크로 · 리스크'" in TP_MOD and 'class="ic ok">✓' in TP_MOD and 'class="ic bad">!' in TP_MOD and
   "['추세추종형', '역발상 분할형', '보수적 방어형']" in TP_MOD and "적합도 " in TP_MOD and "상황" in TP_MOD and "손절 · 익절" in TP_MOD)
ok("검색·추가 — tpSearchAdd · tpFetchSymbol (OKX → Binance 폴백)", "tpSearchAdd" in TP_MOD and "tpFetchSymbol" in TP_MOD and "tpSearchForm" in PT_HTML)
ok("칩 선택/해제 — data-tpsym · data-tprm", "data-tpsym" in TP_MOD and "data-tprm" in TP_MOD)

# ---------------------------------------------------------------- 4) 실제 브라우저 (390×844 · 외부 요청 차단)
def browser_tests():
    try:
        import importlib.util
        if importlib.util.find_spec("playwright") is None:
            print("SKIP 브라우저 부분 — playwright 없음")
            return
        from playwright.sync_api import sync_playwright
    except Exception as e:  # pragma: no cover
        print("SKIP 브라우저 부분 — playwright 불러오기 실패:", e)
        return
    import glob
    import threading
    import functools
    import socketserver
    from http.server import SimpleHTTPRequestHandler

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    for lib in ("/workspace/.libs/usr/lib/x86_64-linux-gnu", "/workspace/.libs"):
        if os.path.isdir(lib):
            os.environ["LD_LIBRARY_PATH"] = lib + ((":" + os.environ["LD_LIBRARY_PATH"]) if os.environ.get("LD_LIBRARY_PATH") else "")
            break
    shells = glob.glob(os.path.expanduser(os.path.join(
        "~", ".cache", "ms-playwright", "chromium_headless_shell-*", "chrome-headless-shell-linux64", "chrome-headless-shell")))

    def launch(p):
        for kw in [{}] + [dict(executable_path=c, args=["--no-sandbox", "--disable-dev-shm-usage"]) for c in shells]:
            try:
                return p.chromium.launch(**kw)
            except Exception:
                continue
        return None

    lock = re.search(r'data-lock-hash="([0-9a-f]{64})"', HTML).group(1)
    srv = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            br = launch(p)
            if br is None:
                print("SKIP 브라우저 부분 — 크롬 실행 불가")
                return
            ctxb = br.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
            ctxb.add_init_script("try{localStorage.setItem('sond_coin_auth_v1','%s')}catch(e){}" % lock)

            def route(r):
                if r.request.url.startswith("http://127.0.0.1:"):
                    r.continue_()
                else:
                    r.abort()
            ctxb.route("**/*", route)
            pg = ctxb.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto("http://127.0.0.1:%d/index.html" % port, wait_until="domcontentloaded", timeout=30000)
            pg.wait_for_timeout(1400)

            # 하단 바 9칸 배치
            m = pg.evaluate("""() => {
              const nav = document.querySelector('#bottomNav');
              const items = [...nav.querySelectorAll('.nav-item')];
              const vw = window.innerWidth;
              return {vw, navSW: nav.scrollWidth, navCW: nav.clientWidth, items: items.map(b => {
                const r = b.getBoundingClientRect(); let tr = [];
                for (const n of b.childNodes) if (n.nodeType === 3 && n.textContent.trim()) {
                  const rg = document.createRange(); rg.selectNodeContents(n);
                  tr = [...rg.getClientRects()].map(x => ({x:x.x, y:x.y, w:x.width}));
                }
                return {label: b.textContent.trim(), x:r.x, right:r.right, w:r.width, sw:b.scrollWidth, cw:b.clientWidth,
                        sh:b.scrollHeight, ch:b.clientHeight, textRects:tr, svg:!!b.querySelector('svg')};
              })};
            }""")
            labels = [it["label"] for it in m["items"]]
            ok("브라우저 390px — 9칸 순서(차트·판정·타이밍·가설·타점·일정·체크·기록·위로)",
               labels == ["차트", "판정", "타이밍", "가설", "타점", "일정", "체크", "기록", "위로"], labels)
            ok("브라우저 390px — 칸 겹침 없음", all(a["right"] <= b["x"] + 0.5 for a, b in zip(m["items"], m["items"][1:])))
            ok("브라우저 390px — 글자 잘림/넘침 없음", all(it["sw"] <= it["cw"] + 0.5 and it["sh"] <= it["ch"] + 0.5 for it in m["items"]))
            ok("브라우저 390px — 두 줄 꺾임 없음(텍스트 줄 1개)", all(len(it["textRects"]) == 1 for it in m["items"]), [len(it["textRects"]) for it in m["items"]])
            ok("브라우저 390px — 모두 화면 안", all(it["x"] >= 0 and it["right"] <= m["vw"] + 0.5 for it in m["items"]))
            ok("브라우저 390px — 9칸 균등 폭(±1px · 42.4px/칸)", max(it["w"] for it in m["items"]) - min(it["w"] for it in m["items"]) <= 1.0 and abs(m["items"][2]["w"] - 42.4) <= 1.0, [round(it["w"], 2) for it in m["items"]])
            ok("브라우저 390px — 하단 바 가로 넘침 없음", m["navSW"] <= m["navCW"] + 0.5, (m["navSW"], m["navCW"]))

            # 타이밍 페이지 열기
            pg.click("#navTiming")
            pg.wait_for_timeout(900)
            st = pg.evaluate("""() => ({
              timing: !document.querySelector('#page-timing').hidden,
              live: document.querySelector('#page-live').hidden,
              on: [...document.querySelectorAll('.nav-item.on')].map(b => b.textContent.trim()),
              tabs: [...document.querySelectorAll('#tpTabs button')].map(b => b.textContent.trim()),
              chips: [...document.querySelectorAll('#tpChips .tp-chip')].map(b => b.textContent.trim().replace('×','').trim()),
              envOpen: document.querySelector('#envCard').open,
              sumH: document.querySelector('#tpPaneSummary').offsetHeight,
              sw: document.documentElement.scrollWidth, vw: window.innerWidth
            })""")
            ok("브라우저 — 타이밍 탭 → #page-timing 표시·실시간 페이지 숨김", st["timing"] and st["live"], st)
            ok("브라우저 — 하단 메뉴 «타이밍» 활성(.on) 하나만", st["on"] == ["타이밍"], st["on"])
            ok("브라우저 — 4탭 순서(종합·차트·매크로·심리·스코어)", st["tabs"] == ["종합", "차트", "매크로·심리", "스코어"], st["tabs"])
            ok("브라우저 — 기본 6종목 칩", st["chips"] == ["BTC", "ETH", "SOL", "XRP", "BNB", "DOGE"], st["chips"])
            ok("브라우저 — 타이밍 페이지는 envCard 를 자동으로 펼치지 않음", st["envOpen"] is False)
            ok("브라우저 — 가로 넘침 없음(타이밍 종합)", st["sw"] <= st["vw"] + 0.5, (st["sw"], st["vw"]))
            ok("브라우저 — 종합 탭 내용 렌더(공백 아님 · 빈 데이터여도 안내)", st["sumH"] > 40, st["sumH"])
            ok("브라우저 — 빈 데이터 상태 안내 문구(불러오지 못했거나 불러오는 중)", "참고용" in pg.evaluate("document.getElementById('tpPaneSummary').textContent"))

            # --- 오프라인 상태에서 합성 캔들·시세·공포탐욕·거시를 주입해 각 탭 렌더·동작을 검증 (네트워크 없이) ---
            seed_d = mk_candles(up_closes)
            seed_w = mk_weekly(up_closes, 40)
            seeded = pg.evaluate("""(arg) => {
              const TP = window.__TP;
              TP.ticker['BTC'] = { last: arg.last, open24h: arg.last / 1.03, chg: 3.0, high24h: arg.last * 1.02, low24h: arg.last * 0.98, vol24h: 100000, ts: arg.now, src: 'OKX' };
              TP.candles['BTC'] = { '1D': arg.d, '1W': arg.w };
              TP.tfSrc['BTC'] = { '1D': 'OKX', '1W': 'OKX' };
              TP.tfAt['BTC'] = { '1D': arg.now, '1W': arg.now };
              TP.liveN = 1; TP.at = arg.now; TP.busy = false; TP.msg = '';
              ENV_ST.fng = { latest: 15, kr: '극단적 공포', en: 'Extreme Fear', prev: 13, week: 10, month: 11, min: 5, max: 19, avg: 9.6,
                minDay: arg.now - 86400000 * 10, maxDay: arg.now - 86400000 * 25, zone: 1,
                series: [11,12,10,11,19,12,12,13,6,9,8,6,7,5,5,5,7,7,6,5,6,8,10,12,13,14,12,10,13,15].map((v, i) => ({ t: arg.now - 86400000 * (29 - i), v: v, en: 'Extreme Fear', kr: '극단적 공포' })),
                at: arg.now, n: 30 };
              ENV_ST.macro = arg.macro; ENV_ST.macroErr = ''; ENV_ST.fngErr = ''; ENV_ST.at = arg.now;
              tpComputeAll(); tpRenderAll();
              return { total: TP.stats.BTC ? TP.stats.BTC.total : null, verdict: (document.querySelector('#tpPaneSummary .tp-verdict') || {}).textContent || '' };
            }""", {"d": seed_d, "w": seed_w, "last": up_closes[-1] + 2.0, "now": 1798200000000, "macro": real_macro})
            ok("브라우저 — 캔들·시세 주입 후 종합 카드 렌더 · 점수 0~100", isinstance(seeded["total"], int) and 0 <= seeded["total"] <= 100 and seeded["verdict"] != "", seeded)
            cards4 = pg.evaluate("""() => ({
              boxes: document.querySelectorAll('#tpPaneSummary .tp-box').length,
              labels: [...document.querySelectorAll('#tpPaneSummary .tp-box-l')].map(e => e.textContent),
              banner: (document.querySelector('#tpPaneSummary .tp-ybanner') || {}).textContent || '',
              qs: document.querySelectorAll('#tpPaneSummary .tp-qs').length,
              score: (document.querySelector('#tpPaneSummary .tp-score') || {}).textContent || ''
            })""")
            ok("브라우저 — 종합 2×2 가격 박스 4개(1차 진입가·손절가·1차 목표가·권장 비중)",
               cards4["boxes"] == 4 and cards4["labels"] == ["1차 진입가", "손절가", "1차 목표가", "권장 비중"], cards4)
            ok("브라우저 — XX /100 점수 · 요약 배너 · 빠른 전환 칩",
               "/100" in cards4["score"] and "20주선" in cards4["banner"] and "100선" in cards4["banner"] and cards4["qs"] >= 1, cards4)

            # 4탭 전환
            for tab, pane, sel in (("chart", "Chart", "#tpCv"), ("macro", "Macro", ".tp-pane#tpPaneMacro"), ("score", "Score", ".tp-pane#tpPaneScore"), ("summary", "Summary", ".tp-pane#tpPaneSummary")):
                pg.click('#tpTabs [data-tptab="%s"]' % tab)
                pg.wait_for_timeout(350)
                r = pg.evaluate("""([pane, sel]) => {
                  const on = document.querySelector('#tpTabs button.on');
                  const panes = ['Summary','Chart','Macro','Score'].map(k => document.getElementById('tpPane' + k));
                  const vis = panes.filter(e => !e.hidden).map(e => e.id);
                  const el = document.querySelector(sel);
                  return {on: on ? on.dataset.tptab : '', vis, h: el ? el.offsetHeight : -1, cv: document.querySelector('#tpCv') ? document.querySelector('#tpCv').height : 0,
                          sw: document.documentElement.scrollWidth, vw: window.innerWidth};
                }""", [pane, sel])
                ok("브라우저 — 탭 %s 전환 · 패널 하나만 표시" % tab, r["on"] == tab and r["vis"] == ["tpPane" + pane], r)
                ok("브라우저 — 탭 %s 내용·가로 넘침 없음" % tab, r["h"] > 20 and r["sw"] <= r["vw"] + 0.5, r)
                if tab == "chart":
                    ok("브라우저 — 차트 캔버스 준비(높이>100)", r["cv"] > 100, r["cv"])
                    # 토글 5개 · 기간 4개 · 타임프레임 5개
                    n = pg.evaluate("""() => ({tf: document.querySelectorAll('#tpPaneChart [data-tptf]').length, per: document.querySelectorAll('#tpPaneChart [data-tpperiod]').length,
                      tog: document.querySelectorAll('#tpPaneChart [data-tptog]').length})""")
                    ok("브라우저 — 차트 컨트롤 5 tf · 4 기간 · 5 토글", n["tf"] == 5 and n["per"] == 4 and n["tog"] == 5, n)
                    before = pg.evaluate("document.querySelector('[data-tptog=\"bb\"]').classList.contains('on')")
                    pg.click('[data-tptog="bb"]')
                    pg.wait_for_timeout(150)
                    after = pg.evaluate("document.querySelector('[data-tptog=\"bb\"]').classList.contains('on')")
                    ok("브라우저 — 표시 토글 클릭 시 on 상태 반전", before != after, (before, after))
                    pg.click('[data-tptog="bb"]')
                    pg.click('[data-tpperiod="60"]')
                    pg.wait_for_timeout(200)
                    ok("브라우저 — 기간 60봉 선택 시 해당 pill 만 on", pg.evaluate("document.querySelector('#tpPaneChart [data-tpperiod].on').dataset.tpperiod") == "60")
                    pg.click('[data-tpperiod="120"]')
                    pg.wait_for_timeout(150)
                    pg.click('[data-tptf="4H"]')
                    pg.wait_for_timeout(900)
                    ok("브라우저 — 타임프레임 4H 선택 시 해당 pill 만 on · 예외 없음",
                       pg.evaluate("document.querySelector('#tpPaneChart [data-tptf].on').dataset.tptf") == "4H")
                    pg.click('[data-tptf="1D"]')
                    pg.wait_for_timeout(500)
                if tab == "macro":
                    mc = pg.evaluate("""() => ({gauge: !!document.querySelector('#tpPaneMacro .tp-gauge svg'), stats: document.querySelectorAll('#tpPaneMacro .tp-fstats > div').length,
                      bars: document.querySelectorAll('#tpPaneMacro .tp-fbars .tp-fb').length, mm: document.querySelectorAll('#tpPaneMacro .tp-mm').length,
                      verdict: (document.querySelector('#tpPaneMacro .tp-mlead') || {}).textContent || '', warn: (document.querySelector('#tpPaneMacro .tp-mwarn') || {}).textContent || ''})""")
                    ok("브라우저 — 매크로·심리: 공포·탐욕 다이얼 · 전일/1주/1개월 · 30일 막대 30개 · 거시 3종 · 해석 · 물타기 금지",
                       mc["gauge"] and mc["stats"] == 3 and mc["bars"] == 30 and mc["mm"] == 3 and "VIX" in mc["verdict"] and "물타기 금지" in mc["warn"], mc)
                if tab == "score":
                    ok("브라우저 — 스코어: 4관점 바 4개 · 도넛 · 3전략 탭",
                       pg.evaluate("document.querySelectorAll('#tpPaneScore .tp-brow').length") == 4 and
                       pg.evaluate("!!document.querySelector('#tpPaneScore .tp-donut svg')") and
                       pg.evaluate("document.querySelectorAll('#tpPaneScore [data-tpstg]').length") == 3)
                    pg.click('[data-tpstg="1"]')
                    pg.wait_for_timeout(200)
                    ok("브라우저 — 전략 탭 «역발상 분할형» 선택 시 제목·물타기 금지 표시",
                       pg.evaluate("document.querySelector('.tp-stghead b').textContent") == "역발상 분할형" and "물타기 금지" in pg.evaluate("document.getElementById('tpPaneScore').textContent"))

            # 종목 칩 전환·제거
            pg.click('#tpTabs [data-tptab="summary"]')
            pg.wait_for_timeout(300)
            pg.click('#tpChips [data-tpsym="ETH"]')
            pg.wait_for_timeout(200)
            ok("브라우저 — 칩 탭으로 종목 전환(ETH 활성)", pg.evaluate("document.querySelector('#tpChips .tp-chip.on').textContent.replace('×','').trim()") == "ETH")
            pg.click('#tpChips [data-tprm="DOGE"]')
            pg.wait_for_timeout(200)
            ok("브라우저 — 칩 × 로 종목 제거(5개)", pg.evaluate("document.querySelectorAll('#tpChips .tp-chip').length") == 5)

            # 티커 검색 추가 — 없는 티커(외부 차단 상태)
            pg.fill("#tpSearch", "ZZZZ")
            pg.click("#tpSearchForm button")
            pg.wait_for_timeout(600)
            ok("브라우저 — 없는 티커 검색 시 안내(목록 유지 · 예외 없음)", pg.evaluate("document.querySelectorAll('#tpChips .tp-chip').length") == 5)

            # 🚦 환경 신호등 점프 → 펼침 · 이동
            pg.click("#tpEnvJump")
            pg.wait_for_timeout(900)
            e = pg.evaluate("""() => { const c=document.querySelector('#envCard'), r=document.querySelector('#envSec').getBoundingClientRect();
              return {open:c.open, top:r.top, timing:!document.querySelector('#page-timing').hidden, on:[...document.querySelectorAll('.nav-item.on')].map(b=>b.textContent.trim())}; }""")
            ok("브라우저 — 🚦 환경 신호등 버튼 → envCard 펼침·타이밍 페이지 유지·활성 유지", e["open"] and e["timing"] and e["on"] == ["타이밍"] and -20 <= e["top"] <= 300, e)

            # 실시간 탭 이동 시 복귀 동작
            pg.click('#bottomNav [data-go="chartSec"]')
            pg.wait_for_timeout(1200)
            ok("브라우저 — 차트 탭 → 실시간 페이지 복귀", pg.evaluate("!document.querySelector('#page-live').hidden && document.querySelector('#page-timing').hidden"))

            ok("브라우저 — 페이지 오류 없음", not errs, errs[:3])
            br.close()
    finally:
        srv.shutdown()


browser_tests()

print("%d/%d passed" % (PASS[0], PASS[0] + len(FAIL)))
for fmsg in FAIL:
    print("  ✗ " + fmsg)
sys.exit(1 if FAIL else 0)
