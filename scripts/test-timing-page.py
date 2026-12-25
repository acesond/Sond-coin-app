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
     · 📘 지금 이렇게 하면 돼요 실전 행동 가이드(2026-12-26) — short/long/wait 3방향 문구·가격 연동·확인 3줄·걸 주문·무효 조건·«판정 탭 열기»
  4) 실제 브라우저 390×844 (playwright 있으면) — 하단 바 9칸(겹침·잘림·두 줄 꺾임 0건) · 타이밍 페이지 4탭 전환 ·
     차트 캔버스·토글·기간·종목 전환·제거·티커 검색 추가(없는 티커 메시지) · 🚦 환경 신호등 펼침 · 📘 가이드 카드(3초 판단 바로 아래) 3방향·
     환경 상태 표시·«판정 탭 열기» → #analysisSec 이동 · 가로 넘침 0 · 페이지 오류 0.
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


def tp_fmt_price_py(v):
    """index.html tpFmtPrice 와 같은 규칙 — 방향 카드가 실제 가격 문자열을 쓰는지 비교합니다."""
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return "—"
    if v >= 10000:
        return "$" + format(v, ",.1f")
    if v >= 100:
        return "$" + format(v, ",.2f")
    if v >= 1:
        return "$" + ("%.4f" % v).rstrip("0").rstrip(".")
    if v >= 0.1:
        return "$" + ("%.4f" % v)
    if v >= 0.01:
        return "$" + ("%.5f" % v)
    return "$" + ("%.6f" % v)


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

# --- 방향 일치 (2026-12-26 수정) — 판정(cls)과 2×2 가격 박스·요약 문구·손익비가 항상 같은 방향이어야 합니다
v_up = jget("tpVerdictOf(%s)" % json.dumps(st_up))
ok("tpBiasOf — bull→long · bear→short · wait(기타)→wait",
   jcall("tpBiasOf({cls:'bull'})") == "long" and jcall("tpBiasOf({cls:'bear'})") == "short" and
   jcall("tpBiasOf({cls:'wait'})") == "wait" and jcall("tpBiasOf(null)") == "wait")
ok("tpComputeStats — 상승 시나리오는 롱 우위(bull) 판정 · bias='long'", v_up["cls"] == "bull" and st_up["bias"] == "long", (v_up, st_up["bias"]))
ok("롱 판정 — target > entry > stop · entry <= last(현재가 아래 지지)",
   st_up["target"] > st_up["entry"] > st_up["stop"] and st_up["entry"] <= st_up["last"],
   (st_up["last"], st_up["entry"], st_up["stop"], st_up["target"]))
ok("롱 판정 — 손익비 = (target − entry) / (entry − stop)",
   abs(st_up["rr"] - (st_up["target"] - st_up["entry"]) / (st_up["entry"] - st_up["stop"])) < 1e-9, st_up["rr"])
ok("tpComputeStats — 숏 유리 판정(«반등 저항 · 숏 유리»)이면 bias='short'", v_dn["cls"] == "bear" and st_dn["bias"] == "short", (v_dn, st_dn["bias"]))
ok("숏 판정 — sl > entry > target (롱 방향 값이 뒤집힘)",
   st_dn["stop"] > st_dn["entry"] > st_dn["target"],
   (st_dn["last"], st_dn["entry"], st_dn["stop"], st_dn["target"]))
ok("숏 판정 — entry >= last (현재가 위 저항/되짚음)", st_dn["entry"] >= st_dn["last"], (st_dn["entry"], st_dn["last"]))
ok("숏 판정 — 손익비 = (entry − target) / (sl − entry) · 2.0",
   abs(st_dn["rr"] - (st_dn["entry"] - st_dn["target"]) / (st_dn["stop"] - st_dn["entry"])) < 1e-9 and abs(st_dn["rr"] - 2.0) < 1e-9,
   st_dn["rr"])
ok("숏 판정 — 손절은 진입가 위 1.5ATR · 목표는 진입가 아래 3ATR",
   abs((st_dn["stop"] - st_dn["entry"]) - 1.5 * st_dn["atr"]) < 1e-6 and abs((st_dn["entry"] - st_dn["target"]) - 3.0 * st_dn["atr"]) < 1e-6,
   (st_dn["entry"], st_dn["stop"], st_dn["target"], st_dn["atr"]))

# 관망(방향 없음) 시나리오 — 횡보 횡단
wait_closes = [100 + math.sin(i / 3.0) * 1.5 for i in range(120)]
D_wait = mk_candles(wait_closes); W_wait = mk_weekly(wait_closes)
ctx.eval("var D_WAIT=%s; var W_WAIT=%s;" % (json.dumps(D_wait), json.dumps(W_wait)))
ctx.eval("var TK_WAIT={last:%s, chg:0.5};" % wait_closes[-1])
st_wait = jget("tpComputeStats(D_WAIT, W_WAIT, TK_WAIT, 50)")
ctx.eval("var D_WAIT_ST = %s;" % json.dumps(st_wait))
v_wait = jget("tpVerdictOf(D_WAIT_ST)")
ok("tpComputeStats — 신호 혼재(관망) 판정이면 bias='wait'", v_wait["cls"] == "wait" and st_wait["bias"] == "wait", (v_wait, st_wait["bias"]))
ok("관망 판정 — 진입·손절·목표·손익비는 제시하지 않음(None/NaN) · 저항·지지는 항상 계산",
   st_wait["entry"] is None and st_wait["stop"] is None and st_wait["target"] is None and st_wait["rr"] is None and
   st_wait["resistance"] > st_wait["last"] and st_wait["support"] < st_wait["last"],
   (st_wait["entry"], st_wait["stop"], st_wait["target"], st_wait["rr"], st_wait["resistance"], st_wait["support"]))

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
# 방향 일치 — 요약 문구(점수 설명·스코어 제목)가 판정 방향과 어긋나지 않아야 합니다
ok("tpScoreDesc — 숏 방향이면 총점이 높아도 매도 우위 문구만",
   jcall("tpScoreDesc(69, 'short')") == "매도 우위 · 반등 경계" and jcall("tpScoreDesc(20, 'short')") == "매도 우위 · 숏 관점" and
   "매수" not in jcall("tpScoreDesc(69, 'short')") and "롱" not in jcall("tpScoreDesc(69, 'short')"))
ok("tpScoreDesc — 롱 방향이면 매수 우위 문구",
   jcall("tpScoreDesc(70, 'long')") == "매수 우위 · 롱 검토" and jcall("tpScoreDesc(56, 'long')") == "매수 우위 · 분할 접근")
ok("tpScoreDesc — 관망 방향이면 관망 문구",
   jcall("tpScoreDesc(50, 'wait')") == "매수·매도 팽팽 · 관망" and jcall("tpScoreDesc(40, 'wait')") == "방향성 부족 · 관망")
ok("tpScoreTitle — 숏 방향이면 진입 합의·선별 진입을 쓰지 않음",
   jcall("tpScoreTitle(['진입','진입','진입','대기'], 'short')") == "대기 (관망)" and
   jcall("tpScoreTitle(['진입','진입','대기','대기'], 'short')") == "대기 (관망)" and
   jcall("tpScoreTitle(['주의','주의','대기','대기'], 'short')") == "회피 (숏 관점)",
   jcall("tpScoreTitle(['진입','진입','진입','대기'], 'short')"))
ok("tpScoreTitle — 롱 방향은 기존 규칙 유지",
   jcall("tpScoreTitle(['진입','진입','진입','대기'], 'long')") == "진입 합의" and
   jcall("tpScoreTitle(['진입','진입','대기','주의'], 'long')") == "선별 진입")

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
# 방향 일치 — 숏 판정 전략 카드는 숏 문구·숏 방향(손절=돌파, 목표=하락 시 익절)만 씁니다
# (quickjs 에는 Intl toLocaleString 이 없어 100 이상 가격이 다르게 찍히므로, 가격 문자열 비교는 100 미만으로 축소한 같은 시나리오를 씁니다)
dn_small = [round(x * 0.4, 4) for x in dn_closes2]
ctx.eval("var D_DN_S=%s; var W_DN_S=%s;" % (json.dumps(mk_candles(dn_small)), json.dumps(mk_weekly(dn_small))))
ctx.eval("var D_DN_S_ST = tpComputeStats(D_DN_S, W_DN_S, {last:%s, chg:4.1}, 49);" % (dn_small[-1] + 0.2))
st_dn_s = jget("D_DN_S_ST")
ok("숏 축소 시나리오 — bias='short' · sl > entry > target",
   st_dn_s["bias"] == "short" and st_dn_s["stop"] > st_dn_s["entry"] > st_dn_s["target"],
   (st_dn_s["last"], st_dn_s["entry"], st_dn_s["stop"], st_dn_s["target"]))
sc_s0 = jget("tpStrategyContent(D_DN_S_ST, 0, ENV_REAL)")
sc_s1 = jget("tpStrategyContent(D_DN_S_ST, 1, ENV_REAL)")
sc_s2 = jget("tpStrategyContent(D_DN_S_ST, 2, ENV_REAL)")
ok("숏 방향 전략 카드 — 추세추종형은 «분할 숏 진입»·«숏 손절 돌파»",
   "분할 숏 진입" in sc_s0["entry"] and "숏 손절" in sc_s0["exit"] and "돌파" in sc_s0["exit"] and "이탈" not in sc_s0["exit"], sc_s0)
ok("숏 방향 전략 카드 — 역발상 분할형은 «저항 … 1차 숏»·«하락 시 … 1차 익절»",
   "1차 숏" in sc_s1["entry"] and "저항" in sc_s1["entry"] and "지지" not in sc_s1["entry"] and "하락 시" in sc_s1["exit"] and "숏 손절" in sc_s1["exit"], sc_s1)
ok("숏 방향 전략 카드 — 보수적 방어형은 «이상 반등 시 소액 숏 확인»·«돌파 시 관망»",
   "숏 확인" in sc_s2["entry"] and "돌파" in sc_s2["exit"] and "이하" not in sc_s2["entry"], sc_s2)
ok("숏 방향 전략 카드 — 손절(3개 모두)·목표(추세추종·역발상) 숏 방향 가격을 그대로 씀",
   all(tp_fmt_price_py(st_dn_s["stop"]) in (s["entry"] + s["exit"]) for s in (sc_s0, sc_s1, sc_s2)) and
   all(tp_fmt_price_py(st_dn_s["target"]) in (s["entry"] + s["exit"]) for s in (sc_s0, sc_s1)),
   (tp_fmt_price_py(st_dn_s["stop"]), tp_fmt_price_py(st_dn_s["target"]), sc_s0, sc_s1, sc_s2))
# 롱 판정(st_up)은 기존 롱 문구 유지
sc_l1 = jget("tpStrategyContent(%s, 1, ENV_REAL)" % json.dumps(st_up))
ok("롱 방향 전략 카드 — 역발상 분할형은 기존 «지지 … 부근 소액 1차»·«손절 … 이탈»",
   "지지" in sc_l1["entry"] and "부근 소액 1차" in sc_l1["entry"] and "이탈" in sc_l1["exit"] and "숏 손절" not in sc_l1["exit"], sc_l1)
# 관망 판정 — 방향 우위 없음 · 진입·손절·목표 계획 없음
sc_w0 = jget("tpStrategyContent(D_WAIT_ST, 0, ENV_REAL)")
sc_w1 = jget("tpStrategyContent(D_WAIT_ST, 1, ENV_REAL)")
sc_w2 = jget("tpStrategyContent(D_WAIT_ST, 2, ENV_REAL)")
ok("관망 방향 전략 카드 — 방향 우위 없음 · 계획 없음(관망) · 물타기 금지",
   all("물타기 금지" in (s["entry"] + s["exit"]) and "계획 없음(관망)" in s["exit"] for s in (sc_w0, sc_w1, sc_w2)) and
   "방향 우위 없음" in sc_w0["entry"] and "방향 우위 없음" in sc_w1["entry"] and "방향 확인 전" in sc_w2["entry"], (sc_w0, sc_w1, sc_w2))
fits = jget("tpStrategyFits(D_DN_ST, ENV_REAL)")
ok("tpStrategyFits — 3전략 적합도 10~99 정수", len(fits) == 3 and all(isinstance(x, int) and 10 <= x <= 99 for x in fits), fits)
fits_up = jget("tpStrategyFits(%s, ENV_REAL)" % json.dumps(st_up))
ok("tpStrategyFits — 상승 추세에선 추세추종형이 방어형보다 높음", fits_up[0] > fits_up[2], fits_up)
ok("tpStrategyFits — 하락 추세에선 보수적 방어형이 가장 높음", fits[2] >= max(fits[0], fits[1]), fits)

# --- 📘 지금 이렇게 하면 돼요 — 실전 행동 가이드 (2026-12-26 추가 · 방향별 문구·실시간 가격 자동 연동)
ENV_OK = "{lvl:'green', ico:'🟢', label:'순풍'}"
g_short = jget("tpActionGuide(D_DN_S_ST, 'BTC', %s)" % ENV_OK)
ok("📘 가이드 — 제목 «📘 지금 이렇게 하면 돼요» · bias=short · 버튼·안내 문구",
   g_short["title"] == "📘 지금 이렇게 하면 돼요" and g_short["bias"] == "short" and
   g_short["btn"] == "판정 탭 열기" and g_short["note"] == "참고용 · 실제 매매는 매억남 기준 우선", g_short)
ok("📘 가이드 숏 — 1줄 결론(진입가 자동 연동)",
   g_short["conclusion"] == ("지금 시장가로 바로 들어가지 말고 대기! %s 부근 반등 저항 + 1H 확정봉이 뜰 때만 숏을 보세요." % tp_fmt_price_py(st_dn_s["entry"])),
   g_short["conclusion"])
ok("📘 가이드 — 들어가기 전 꼭 확인 3줄(① 판정 탭·다르면 패스 ② 환경 신호등 ▾ 실제 종목 상태 ③ 1H 확정봉 마감)",
   len(g_short["checks"]) == 3 and
   g_short["checks"][0]["b"] == "판정 탭" and "매억남 기본" in g_short["checks"][0]["t"] and "다르면 패스" in g_short["checks"][0]["t"] and
   g_short["checks"][1]["b"] == "환경 신호등 ▾" and "BTC 숏 환경 신호등 🟢 순풍 (참고)" in g_short["checks"][1]["t"] and "🔴 경고면 비중 축소·보류" in g_short["checks"][1]["t"] and
   g_short["checks"][2]["b"] == "1H 확정봉 마감" and "꼬리만 닿고 안 닫힌 봉에서는 진입 금지" in g_short["checks"][2]["t"], g_short["checks"])
rows_s = g_short["orderRows"]
ok("📘 가이드 숏 — 걸 주문 5줄(방향·진입가·손절가·1차 목표가·권장 비중)에 실시간 가격·손익비·비중 연동",
   [r["k"] for r in rows_s] == ["방향", "진입가", "손절가", "1차 목표", "권장 비중"] and
   "숏" in rows_s[0]["v"] and "5배" in rows_s[0]["v"] and
   tp_fmt_price_py(st_dn_s["entry"]) in rows_s[1]["v"] and "숏 지정가" in rows_s[1]["v"] and
   tp_fmt_price_py(st_dn_s["stop"]) in rows_s[2]["v"] and "위로" in rows_s[2]["v"] and
   tp_fmt_price_py(st_dn_s["target"]) in rows_s[3]["v"] and "1차 익절" in rows_s[3]["v"] and "손익비 1:2.0" in rows_s[3]["v"] and
   ("≤%d%%" % st_dn_s["marginPct"]) in rows_s[4]["v"] and "5배" in rows_s[4]["v"], rows_s)
ok("📘 가이드 숏 — 필수 경고 «진입과 동시에 손절 예약 주문 필수 · 물타기(추가 매수/매도) 절대 금지»",
   g_short["orderWarn"] == "진입과 동시에 손절 예약 주문 필수 · 물타기(추가 매수/매도) 절대 금지", g_short["orderWarn"])
ok("📘 가이드 숏 — 무효 조건(손절가 위 1H 마감 또는 판정 변경)",
   g_short["invalid"] == (tp_fmt_price_py(st_dn_s["stop"]) + " 위로 1H 봉이 마감되거나 매억남 판정이 바뀌면 이 시나리오는 취소"), g_short["invalid"])

ctx.eval("var ST_UP_J=%s; var ST_WAIT_J=%s;" % (json.dumps(st_up), json.dumps(st_wait)))
g_long = jget("tpActionGuide(ST_UP_J, 'ETH', null)")
g_long_entry = jget("tpFmtPrice(ST_UP_J.entry)"); g_long_stop = jget("tpFmtPrice(ST_UP_J.stop)")
ok("📘 가이드 롱 — 1줄 결론(눌림 지지 진입가) · 확인 ②는 환경 정보 없으면 숏 🟢 순풍 / 롱 🟡 주의 기준",
   g_long["bias"] == "long" and
   g_long["conclusion"] == ("급하게 추격 매수하지 말고 %s 눌림 지지 + 1H 확정봉 확인 후에만 롱을 보세요." % g_long_entry) and
   "숏은 🟢 순풍 / 롱은 🟡 주의" in g_long["checks"][1]["t"] and "🔴 경고면 비중 축소·보류" in g_long["checks"][1]["t"], g_long)
ok("📘 가이드 롱 — 걸 주문은 롱 지정가·손절 아래·목표·손익비 1:2.0 · 무효 조건은 손절가 아래 1H 마감",
   "롱" in g_long["orderRows"][0]["v"] and "롱 지정가" in g_long["orderRows"][1]["v"] and g_long_entry in g_long["orderRows"][1]["v"] and
   "아래로" in g_long["orderRows"][2]["v"] and g_long_stop in g_long["orderRows"][2]["v"] and "손익비 1:2.0" in g_long["orderRows"][3]["v"] and
   g_long["invalid"] == (g_long_stop + " 아래로 1H 봉이 마감되거나 매억남 판정이 바뀌면 이 시나리오는 취소") and
   g_long["orderWarn"] == g_short["orderWarn"], g_long)

g_wait = jget("tpActionGuide(ST_WAIT_J, 'SOL', null)")
ok("📘 가이드 관망 — 1줄 결론 · 걸 주문 없음 안내 · 무효 조건(방향 재포착) · 가격 0개",
   g_wait["bias"] == "wait" and
   g_wait["conclusion"] == "지금은 방향 우위 없음 — 포지션 없이 현금 들고 대기하세요." and
   g_wait["orderRows"] == [] and g_wait["orderWarn"] == "" and
   g_wait["orderEmpty"] == "지금은 걸 주문이 없어요. 추세 방향이 잡힐 때까지 신규 진입을 멈추고 관망하세요." and
   g_wait["invalid"] == "방향이 다시 잡히면 그때 새 진입 기준이 열립니다." and
   "$" not in (g_wait["conclusion"] + g_wait["orderEmpty"] + g_wait["invalid"]) and
   g_wait["checks"][1]["b"] == "환경 신호등 ▾" and "참고만" in g_wait["checks"][1]["t"], g_wait)
ok("tpActionGuide — 통계 없으면 null", jcall("tpActionGuide(null, 'BTC', null) === null"))

h_short = jget("tpGuideHtml(tpActionGuide(D_DN_S_ST, 'BTC', %s), 'BTC')" % ENV_OK)
h_wait = jget("tpGuideHtml(tpActionGuide(ST_WAIT_J, 'SOL', null), 'SOL')")
ok("tpGuideHtml 숏 — 카드 제목·4단계 라벨·주문 5줄·경고·«판정 탭 열기» 버튼·매억남 기준 우선 안내",
   'id="tpGuide"' in h_short and 'data-bias="short"' in h_short and "📘 지금 이렇게 하면 돼요" in h_short and
   all(x in h_short for x in ("지금 당장 할 일", "들어가기 전 꼭 확인", "진입한다면 바로 걸 주문", "이럴 땐 바로 포기")) and
   h_short.count('class="tp-gor"') == 5 and 'class="tp-gwarn"' in h_short and 'class="tp-gwait"' not in h_short and
   'id="tpGoJudge"' in h_short and '>판정 탭 열기</button>' in h_short and "참고용 · 실제 매매는 매억남 기준 우선" in h_short and
   '<li><b>① 판정 탭</b>' in h_short and 'class="tp-gchk"' in h_short, h_short[:400])
ok("tpGuideHtml 관망 — 주문 줄·경고 없이 관망 안내만 · «판정 탭 열기» 버튼과 안내는 그대로",
   'data-bias="wait"' in h_wait and 'class="tp-gwait"' in h_wait and 'class="tp-gor"' not in h_wait and 'class="tp-gwarn"' not in h_wait and
   'id="tpGoJudge"' in h_wait and "📘 지금 이렇게 하면 돼요" in h_wait and "지금은 걸 주문이 없어요" in h_wait, h_wait[:400])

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
ok("캔들 차트 — MA5·20·60·100 · 볼린저 · RSI(14) · 기준선(롱 익절·저항·지지 / 숏 손절·진입·목표 / 관망 저항·지지) · 매수/숏 신호",
   "tpSmaSeries(closes, 5)" in TP_MOD and "tpSmaSeries(closes, 100)" in TP_MOD and "tpBbSeries(closes, 20, 2)" in TP_MOD and
   "tpRsiSeries(closes, 14)" in TP_MOD and "label:'익절'" in TP_MOD and "label:'저항'" in TP_MOD and "label:'지지'" in TP_MOD and
   "label:'숏 손절'" in TP_MOD and "label:'숏 진입'" in TP_MOD and "label:'숏 목표'" in TP_MOD and "st.bias === 'short'" in TP_MOD and
   "isBuy ? '매수' : '숏'" in TP_MOD and "s === 'buy'" in TP_MOD)
ok("터치·드래그 OHLC 툴팁 — 시·고·저·종·등락·거래량", all(x in TP_MOD for x in (">시<", ">고<", ">저<", ">종<", ">등락<", ">거래량<")) and "pointerdown" in TP_MOD and "pointermove" in TP_MOD)
ok("RSI 차트 30/70 점선", "[70, 30].forEach" in TP_MOD)
ok("차트 컨트롤 ◀ 과거 · 최근 ▶ · + · −", all(x in TP_MOD for x in ("id=\"tpOlder\">◀ 과거", "id=\"tpNewer\">최근 ▶", "id=\"tpZi\"", "id=\"tpZo\"", "aria-label=\"축소\">−")))
ok("종합 탭 — 3초 판단 · XX /100 · 2×2 방향 가격 박스(1차 롱/숏 진입가·손절가·1차 목표가) · 요약 배너 · 빠른 전환",
   "3초 판단 ·" in TP_MOD and "/100</span>" in TP_MOD and
   "1차 ' + dirKr + ' 진입가" in TP_MOD and "dirKr + ' 손절가" in TP_MOD and "1차 ' + dirKr + ' 목표가" in TP_MOD and
   "권장 비중" in TP_MOD and "손익비 1:" in TP_MOD and "tp-ybanner" in TP_MOD and "관심 종목 · 빠른 전환" in TP_MOD)
ok("종합 탭 — 방향 배지(롱 관점 · 숏 관점 · 관망 · 방향 없음)", all(x in TP_MOD for x in ("'롱 관점'", "'숏 관점'", "'관망 · 방향 없음'")))
ok("종합 탭 — 관망 구간 2×2 는 방향·저항선·지지선·진입 계획(없음) — 롱·숏 숫자를 보여 주지 않음",
   all(x in TP_MOD for x in (">방향<", ">저항선<", ">지지선<", ">진입 계획<", "롱·숏 우위 없음", "bias === 'wait'")))
ok("종합 탭 — 📘 지금 이렇게 하면 돼요 실전 가이드 카드(제목·4단계·«판정 탭 열기»·매억남 기준 우선 안내)",
   all(x in TP_MOD for x in ("📘 지금 이렇게 하면 돼요", "지금 당장 할 일", "들어가기 전 꼭 확인", "진입한다면 바로 걸 주문", "이럴 땐 바로 포기",
                             "판정 탭 열기", "참고용 · 실제 매매는 매억남 기준 우선", "function tpActionGuide(", "function tpGuideHtml(", "function tpGuideEnvFor(")) and
   "tpGuideHtml(tpActionGuide(st, code, tpGuideEnvFor(code, bias)), code)" in TP_MOD)
ok("가이드 카드는 3초 판단 카드 바로 아래 — tp-sum 다음 · 빠른 전환(tp-qs-card) 앞",
   TP_MOD.find('<div class="tp-card tp-sum">') < TP_MOD.find("html += tpGuideHtml(tpActionGuide(st, code") < TP_MOD.find('<div class="tp-card tp-qs-card">') and
   TP_MOD.count("html += tpGuideHtml(") == 1 and "tp-card tp-guide" in TP_MOD and 'id="tpGoJudge"' in TP_MOD)
ok("가이드 CSS — tp-guide·tp-gcon(bear/bull/wait)·tp-gchk·tp-gord·tp-gwarn·tp-gwait·tp-gbtn·tp-gnote",
   all(("." + c) in TP_CSS for c in ("tp-guide", "tp-guide-t", "tp-gcon", "tp-gchk", "tp-gord", "tp-gwarn", "tp-gwait", "tp-gbtn", "tp-gnote")) and
   ".tp-gcon.bear" in TP_CSS and ".tp-gcon.bull" in TP_CSS and ".tp-gcon.wait" in TP_CSS)
ok("가이드 «판정 탭 열기» — 기존 setPage('live') + navGoTarget 재사용 · 하단 판정 탭(data-go=\"analysisSec\") 대상",
   "t.closest('#tpGoJudge')" in TP_MOD and "setPage('live')" in TP_MOD and "navGoTarget(navBtn)" in TP_MOD and
   'data-go="analysisSec"' in TP_MOD and "document.getElementById('analysisSec')" in TP_MOD)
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
            # 이 합성 시나리오(상승 뒤 과열·거시 중립)는 «관망 · 현금 사수» 판정 → 2×2 도 방향 없음으로 표시됩니다
            ok("브라우저 — 관망 판정이면 큰 문구도 «관망 · 현금 사수»", seeded["verdict"] == "관망 · 현금 사수", seeded["verdict"])
            cards4 = pg.evaluate("""() => ({
              boxes: document.querySelectorAll('#tpPaneSummary .tp-box').length,
              labels: [...document.querySelectorAll('#tpPaneSummary .tp-box-l')].map(e => e.textContent),
              vals: [...document.querySelectorAll('#tpPaneSummary .tp-box-v')].map(e => e.textContent),
              subs: [...document.querySelectorAll('#tpPaneSummary .tp-box-s')].map(e => e.textContent),
              badge: [...document.querySelectorAll('#tpPaneSummary .tp-badges .tp-bd')].map(e => e.textContent),
              sdesc: (document.querySelector('#tpPaneSummary .tp-sdesc') || {}).textContent || '',
              banner: (document.querySelector('#tpPaneSummary .tp-ybanner') || {}).textContent || '',
              qs: document.querySelectorAll('#tpPaneSummary .tp-qs').length,
              score: (document.querySelector('#tpPaneSummary .tp-score') || {}).textContent || '',
              html: document.querySelector('#tpPaneSummary').innerHTML
            })""")
            ok("브라우저 — 관망 2×2 가격 박스 4개(방향·저항선·지지선·진입 계획) — 롱 진입가·손절가 숫자를 보여 주지 않음",
               cards4["boxes"] == 4 and cards4["labels"] == ["방향", "저항선", "지지선", "진입 계획"] and
               cards4["vals"][0] == "관망" and cards4["subs"][0] == "롱·숏 우위 없음" and cards4["vals"][3] == "없음" and
               "1차 롱 진입가" not in cards4["html"] and "1차 숏 진입가" not in cards4["html"], cards4)
            ok("브라우저 — 관망 배지 «관망 · 방향 없음» · 점수 설명도 관망 문구",
               "관망 · 방향 없음" in cards4["badge"] and "관망" in cards4["sdesc"] and "매수 우위" not in cards4["sdesc"] and "롱 검토" not in cards4["sdesc"], cards4)
            ok("브라우저 — XX /100 점수 · 요약 배너 · 빠른 전환 칩",
               "/100" in cards4["score"] and "20주선" in cards4["banner"] and "100선" in cards4["banner"] and cards4["qs"] >= 1, cards4)

            # 📘 지금 이렇게 하면 돼요 — 3초 판단 카드 바로 아래 · 관망 시나리오
            gw = pg.evaluate("""() => {
              const pane = document.querySelector('#tpPaneSummary');
              const kids = [...pane.children].map(e => e.id || e.className);
              const g = document.querySelector('#tpGuide');
              return { kids, present: !!g, bias: g ? g.dataset.bias : '', title: g ? (g.querySelector('.tp-guide-t') || {}).textContent : '',
                con: g ? (g.querySelector('.tp-gcon') || {}).textContent : '',
                checks: g ? [...g.querySelectorAll('.tp-gchk li')].map(e => e.textContent) : [],
                rows: g ? g.querySelectorAll('.tp-gor').length : -1, wait: g ? (g.querySelector('.tp-gwait') || {}).textContent : '',
                warn: g ? (g.querySelector('.tp-gwarn') || {}).textContent : '', inv: g ? (g.querySelector('.tp-ginv') || {}).textContent : '',
                btn: g ? (g.querySelector('#tpGoJudge') || {}).textContent : '', btnN: g ? g.querySelectorAll('button').length : -1,
                note: g ? (g.querySelector('.tp-gnote') || {}).textContent : '' };
            }""")
            ok("브라우저 — 📘 가이드 카드가 3초 판단 카드 바로 아래(2번째 카드) · 빠른 전환 앞",
               gw["present"] and gw["kids"][0].startswith("tp-card tp-sum") and gw["kids"][1] == "tpGuide" and "tp-qs-card" in gw["kids"][2], gw["kids"])
            ok("브라우저 — 관망 가이드: 제목·1줄 결론·걸 주문 없음·무효 조건·버튼 1개·매억남 기준 우선 안내",
               gw["title"] == "📘 지금 이렇게 하면 돼요" and gw["bias"] == "wait" and
               gw["con"] == "지금은 방향 우위 없음 — 포지션 없이 현금 들고 대기하세요." and
               gw["rows"] == 0 and not gw["warn"] and
               gw["wait"] == "지금은 걸 주문이 없어요. 추세 방향이 잡힐 때까지 신규 진입을 멈추고 관망하세요." and
               gw["inv"] == "방향이 다시 잡히면 그때 새 진입 기준이 열립니다." and
               gw["btn"] == "판정 탭 열기" and gw["btnN"] == 1 and gw["note"] == "참고용 · 실제 매매는 매억남 기준 우선", gw)
            ok("브라우저 — 가이드 확인 3줄(① 판정 탭·다르면 패스 ② 환경 신호등 ▾ ③ 1H 확정봉 마감)",
               len(gw["checks"]) == 3 and "판정 탭" in gw["checks"][0] and "다르면 패스" in gw["checks"][0] and
               "환경 신호등 ▾" in gw["checks"][1] and "1H 확정봉 마감" in gw["checks"][2] and "꼬리만 닿고 안 닫힌 봉" in gw["checks"][2], gw["checks"])

            # --- 숏 우위 판정 시나리오 — 큰 문구가 «반등 저항 · 숏 유리» 일 때 2×2 가격 박스도 숏 방향이어야 합니다 ---
            seed_dn = mk_candles(dn_closes2); seed_wdn = mk_weekly(dn_closes2)
            short_res = pg.evaluate("""(arg) => {
              const TP = window.__TP;
              TP.ticker['BTC'] = { last: arg.last, open24h: arg.last / 1.04, chg: 4.1, high24h: arg.last * 1.02, low24h: arg.last * 0.98, vol24h: 100000, ts: arg.now, src: 'OKX' };
              TP.candles['BTC'] = { '1D': arg.d, '1W': arg.w };
              TP.tfSrc['BTC'] = { '1D': 'OKX', '1W': 'OKX' };
              TP.tfAt['BTC'] = { '1D': arg.now, '1W': arg.now };
              TP.liveN = 1; TP.at = arg.now; TP.busy = false; TP.msg = '';
              ENV_ST.fng.latest = 15; ENV_ST.macro = arg.macro; ENV_ST.macroErr = ''; ENV_ST.fngErr = ''; ENV_ST.at = arg.now;
              tpComputeAll(); tpRenderAll();
              const st = TP.stats.BTC; const v = tpVerdictOf(st);
              const boxes = [...document.querySelectorAll('#tpPaneSummary .tp-box')].map(b => [b.querySelector('.tp-box-l').textContent, b.querySelector('.tp-box-v').textContent, (b.querySelector('.tp-box-s') || {}).textContent || '']);
              const gg = document.querySelector('#tpGuide');
              const guide = gg ? { bias: gg.dataset.bias, con: (gg.querySelector('.tp-gcon') || {}).textContent || '',
                checks: [...gg.querySelectorAll('.tp-gchk li')].map(e => e.textContent),
                rows: [...gg.querySelectorAll('.tp-gor')].map(e => [e.querySelector('.tp-gok').textContent, e.querySelector('.tp-gov').textContent]),
                warn: (gg.querySelector('.tp-gwarn') || {}).textContent || '', inv: (gg.querySelector('.tp-ginv') || {}).textContent || '' } : null;
              return { total: st.total, main: v.main, cls: v.cls, bias: st.bias, last: st.last, entry: st.entry, stop: st.stop, target: st.target, rr: st.rr, marginPct: st.marginPct,
                boxes, entryFmt: tpFmtPrice(st.entry), stopFmt: tpFmtPrice(st.stop), targetFmt: tpFmtPrice(st.target),
                badge: [...document.querySelectorAll('#tpPaneSummary .tp-badges .tp-bd')].map(e => e.textContent),
                sdesc: (document.querySelector('#tpPaneSummary .tp-sdesc') || {}).textContent || '', guide,
                sw: document.documentElement.scrollWidth, vw: window.innerWidth };
            }""", {"d": seed_dn, "w": seed_wdn, "last": dn_closes2[-1] + 0.5, "now": 1798200000000, "macro": real_macro})
            ok("브라우저 — 숏 시나리오 판정 «반등 저항 · 숏 유리» · bias='short'",
               "숏 유리" in short_res["main"] and short_res["cls"] == "bear" and short_res["bias"] == "short", short_res)
            ok("브라우저 — 숏 판정이면 2×2 라벨이 «1차 숏 진입가·숏 손절가·1차 숏 목표가·권장 비중»",
               [b[0] for b in short_res["boxes"]] == ["1차 숏 진입가", "숏 손절가", "1차 숏 목표가", "권장 비중"], short_res["boxes"])
            ok("브라우저 — 숏 판정 숫자 일치: sl > entry >= last > target · 손익비 1:2.0",
               short_res["stop"] > short_res["entry"] >= short_res["last"] > short_res["target"] and abs(short_res["rr"] - 2.0) < 1e-9,
               (short_res["last"], short_res["entry"], short_res["stop"], short_res["target"], short_res["rr"]))
            ok("브라우저 — 숏 2×2 박스에 실제 숏 숫자(entry·stop·target)가 그대로 적힘",
               short_res["boxes"][0][1] == short_res["entryFmt"] and short_res["boxes"][1][1] == short_res["stopFmt"] and
               short_res["boxes"][2][1] == short_res["targetFmt"] and "손익비 1:2.0" in short_res["boxes"][2][2], short_res)
            ok("브라우저 — 숏 판정 배지 «숏 관점» · 점수 설명에 매수·롱 문구 없음",
               "숏 관점" in short_res["badge"] and "매도 우위" in short_res["sdesc"] and "매수" not in short_res["sdesc"] and "롱" not in short_res["sdesc"], (short_res["badge"], short_res["sdesc"]))
            ok("브라우저 — 숏 시나리오 가로 넘침 없음", short_res["sw"] <= short_res["vw"] + 0.5, (short_res["sw"], short_res["vw"]))
            gs = short_res["guide"]
            ok("브라우저 — 숏 가이드: 결론·걸 주문 5줄·진입/손절/목표/손익비/비중 실시간 연동·경고·무효 조건",
               gs is not None and gs["bias"] == "short" and
               gs["con"] == ("지금 시장가로 바로 들어가지 말고 대기! %s 부근 반등 저항 + 1H 확정봉이 뜰 때만 숏을 보세요." % short_res["entryFmt"]) and
               [r[0] for r in gs["rows"]] == ["방향", "진입가", "손절가", "1차 목표", "권장 비중"] and
               short_res["entryFmt"] in gs["rows"][1][1] and short_res["stopFmt"] in gs["rows"][2][1] and
               short_res["targetFmt"] in gs["rows"][3][1] and "손익비 1:2.0" in gs["rows"][3][1] and
               ("≤%d%%" % int(short_res["marginPct"])) in gs["rows"][4][1] and "5배" in gs["rows"][4][1] and
               gs["warn"].endswith("진입과 동시에 손절 예약 주문 필수 · 물타기(추가 매수/매도) 절대 금지") and
               gs["inv"] == (short_res["stopFmt"] + " 위로 1H 봉이 마감되거나 매억남 판정이 바뀌면 이 시나리오는 취소"), gs)
            ok("브라우저 — 숏 가이드 확인 ②는 환경 정보 없으면 일반 기준(숏 🟢 순풍 / 롱 🟡 주의) 표시",
               gs is not None and any("숏은 🟢 순풍 / 롱은 🟡 주의" in c and "🔴 경고면 비중 축소·보류" in c for c in gs["checks"]), gs["checks"] if gs else None)

            # --- 롱 우위 판정 시나리오 — 2×2 가격 박스가 롱 방향(target > entry > sl)이어야 합니다 ---
            long_macro = json.loads(json.dumps(real_macro))
            for _k in ("VIX", "DXY", "US10Y"):
                long_macro["items"][_k]["state"] = "ok"
                long_macro["items"][_k]["change_pct"] = 0
            seed_d = mk_candles(up_closes); seed_w = mk_weekly(up_closes, 40)
            long_res = pg.evaluate("""(arg) => {
              const TP = window.__TP;
              TP.ticker['BTC'] = { last: arg.last, open24h: arg.last / 1.03, chg: 3.0, high24h: arg.last * 1.02, low24h: arg.last * 0.98, vol24h: 100000, ts: arg.now, src: 'OKX' };
              TP.candles['BTC'] = { '1D': arg.d, '1W': arg.w };
              TP.tfSrc['BTC'] = { '1D': 'OKX', '1W': 'OKX' };
              TP.tfAt['BTC'] = { '1D': arg.now, '1W': arg.now };
              TP.liveN = 1; TP.at = arg.now; TP.busy = false; TP.msg = '';
              ENV_ST.fng.latest = 50; ENV_ST.macro = arg.macro; ENV_ST.macroErr = ''; ENV_ST.fngErr = ''; ENV_ST.at = arg.now;
              tpComputeAll(); tpRenderAll();
              const st = TP.stats.BTC; const v = tpVerdictOf(st);
              const boxes = [...document.querySelectorAll('#tpPaneSummary .tp-box')].map(b => [b.querySelector('.tp-box-l').textContent, b.querySelector('.tp-box-v').textContent]);
              const gg = document.querySelector('#tpGuide');
              const guide = gg ? { bias: gg.dataset.bias, con: (gg.querySelector('.tp-gcon') || {}).textContent || '',
                checks: [...gg.querySelectorAll('.tp-gchk li')].map(e => e.textContent),
                rows: [...gg.querySelectorAll('.tp-gor')].map(e => [e.querySelector('.tp-gok').textContent, e.querySelector('.tp-gov').textContent]),
                warn: (gg.querySelector('.tp-gwarn') || {}).textContent || '', inv: (gg.querySelector('.tp-ginv') || {}).textContent || '' } : null;
              return { main: v.main, cls: v.cls, bias: st.bias, last: st.last, entry: st.entry, stop: st.stop, target: st.target, rr: st.rr,
                boxes, entryFmt: tpFmtPrice(st.entry), stopFmt: tpFmtPrice(st.stop), targetFmt: tpFmtPrice(st.target),
                badge: [...document.querySelectorAll('#tpPaneSummary .tp-badges .tp-bd')].map(e => e.textContent),
                sdesc: (document.querySelector('#tpPaneSummary .tp-sdesc') || {}).textContent || '', guide };
            }""", {"d": seed_d, "w": seed_w, "last": up_closes[-1] + 2.0, "now": 1798200000000, "macro": long_macro})
            ok("브라우저 — 롱 시나리오 판정 «눌림 대기 · 롱 우위» · bias='long'",
               "롱 우위" in long_res["main"] and long_res["cls"] == "bull" and long_res["bias"] == "long", long_res)
            ok("브라우저 — 롱 판정이면 2×2 라벨이 «1차 롱 진입가·롱 손절가·1차 롱 목표가·권장 비중» · target > entry >= last > stop",
               [b[0] for b in long_res["boxes"]] == ["1차 롱 진입가", "롱 손절가", "1차 롱 목표가", "권장 비중"] and
               long_res["target"] > long_res["entry"] and long_res["entry"] <= long_res["last"] and long_res["stop"] < long_res["entry"] and
               long_res["boxes"][0][1] == long_res["entryFmt"] and long_res["boxes"][1][1] == long_res["stopFmt"] and long_res["boxes"][2][1] == long_res["targetFmt"], long_res)
            ok("브라우저 — 롱 판정 배지 «롱 관점» · 점수 설명 매수 우위",
               "롱 관점" in long_res["badge"] and "매수 우위" in long_res["sdesc"] and "매도 우위" not in long_res["sdesc"], (long_res["badge"], long_res["sdesc"]))
            gl = long_res["guide"]
            ok("브라우저 — 롱 가이드: 추격 금지 결론·눌림 지지 진입가·손절/목표/손익비·아래로 무효 조건",
               gl is not None and gl["bias"] == "long" and
               gl["con"] == ("급하게 추격 매수하지 말고 %s 눌림 지지 + 1H 확정봉 확인 후에만 롱을 보세요." % long_res["entryFmt"]) and
               "롱 지정가" in gl["rows"][1][1] and long_res["entryFmt"] in gl["rows"][1][1] and
               long_res["stopFmt"] in gl["rows"][2][1] and "아래로" in gl["rows"][2][1] and
               long_res["targetFmt"] in gl["rows"][3][1] and "손익비 1:2.0" in gl["rows"][3][1] and
               gl["inv"] == (long_res["stopFmt"] + " 아래로 1H 봉이 마감되거나 매억남 판정이 바뀌면 이 시나리오는 취소"), gl)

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

            # 📘 가이드 확인 ② — 해당 종목의 실제 환경 신호등 상태가 있으면 표시 · «판정 탭 열기» 이동
            env_dom = pg.evaluate("""(arg) => {
              const TP = window.__TP;
              /* 20초 자동 새로고침이 로컬 data/macro.json(주의 포함)으로 덮어쓰지 않게 롱 시나리오를 다시 심고 at 을 현재로 */
              TP.ticker['BTC'] = { last: arg.last, open24h: arg.last / 1.03, chg: 3.0, high24h: arg.last * 1.02, low24h: arg.last * 0.98, vol24h: 100000, ts: Date.now(), src: 'OKX' };
              TP.candles['BTC'] = { '1D': arg.d, '1W': arg.w };
              TP.tfAt['BTC'] = { '1D': Date.now(), '1W': Date.now() };
              TP.liveN = 1; TP.at = Date.now(); TP.busy = false; TP.msg = '';
              ENV_ST.fng.latest = 50; ENV_ST.macro = arg.macro; ENV_ST.macroErr = ''; ENV_ST.fngErr = ''; ENV_ST.at = Date.now();
              tpComputeAll(); tpRenderAll();
              ENV_ST.coins['BTC'] = { ind: { sma20w: 70000, last: 300, up: 0, dn: 0, stochK: 50, pctB: 50, cci: 0, rsi: 50, dev20wPct: -20 }, src: 'OKX', wsrc: 'OKX', err: '', at: Date.now() };
              tpRenderSummary();
              const g = document.querySelector('#tpGuide');
              const withEnv = g ? [...g.querySelectorAll('.tp-gchk li')].map(e => e.textContent) : [];
              delete ENV_ST.coins['BTC'];
              tpRenderSummary();
              const g2 = document.querySelector('#tpGuide');
              const noEnv = g2 ? [...g2.querySelectorAll('.tp-gchk li')].map(e => e.textContent) : [];
              return { withEnv, noEnv, stBias: (window.__TP && __TP.stats && __TP.stats.BTC) ? __TP.stats.BTC.bias : null,
                active: __TP.active, tab: __TP.tab, guideBias: g2 ? g2.dataset.bias : null };
            }""", {"d": seed_d, "w": seed_w, "last": up_closes[-1] + 2.0, "macro": long_macro})
            ok("브라우저 — 가이드 확인 ②가 해당 종목 실제 신호등 상태 표시(하락장 속 롱 → 🟡 주의) · 없으면 일반 기준",
               env_dom["stBias"] == "long" and
               any(("BTC 롱 환경 신호등" in c and "주의" in c) for c in env_dom["withEnv"]) and
               any("숏은 🟢 순풍 / 롱은 🟡 주의" in c for c in env_dom["noEnv"]), env_dom)

            pg.click('#tpGoJudge')
            pg.wait_for_timeout(1500)
            jmp = pg.evaluate("""() => {
              const s = document.getElementById('analysisSec').getBoundingClientRect();
              return { live: !document.getElementById('page-live').hidden, timingHidden: document.getElementById('page-timing').hidden,
                top: Math.round(s.top), scrollY: Math.round(window.scrollY),
                on: [...document.querySelectorAll('.nav-item.on')].map(b => b.textContent.trim()) };
            }""")
            ok("브라우저 — «판정 탭 열기» → 실시간 페이지 표시·타이밍 숨김·#analysisSec(판정 섹션)로 이동·하단 «판정» 활성",
               jmp["live"] and jmp["timingHidden"] and 0 <= jmp["top"] <= 220 and jmp["scrollY"] > 50 and jmp["on"] == ["판정"], jmp)
            pg.click('#navTiming')
            pg.wait_for_timeout(800)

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
