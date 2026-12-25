#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🚦 환경 신호등(참고) — A안 1~3단계 + 2단계 필터 배지 단위·화면 계약 테스트 (2026-12-25)

실행: python3 scripts/test-env-traffic-light.py   (네트워크 없이)

  1) 지표 계산 — envSma · envStdev · envPctB(%B) · envStochK(%K) · envCci · envRsi · envCalcIndicators
     (확정 마감봉만 사용 · 주봉 20주선 이격률) — 파이썬 독립 계산과 대조
  2) 신호등 판정 envJudge 경계값 — 🟢 순풍 / 🟡 주의(역추세·단기 과열/과매도) / 🔴 경고(3조건 동시) /
     ⏸️ 1단계 대기 우선
  3) 1단계 진입 자격 envStage1Ok — 3중 점검 3/3 · 가설 zone · 손익비 3:1 · 1H 확정봉
  4) 거시 3종 envMacroAlert 임계값 · envMacroItems · 공포·탐욕 envFngOf
  5) 화면 계약 — 기본 접힘 <details> · 필수 문구 «매억남 기준이 기본 · 신호등은 참고용» ·
     임계값 규칙 표 · data/macro.json 읽기 · Alternative.me 30일 · fetchCandles 재사용 + OKX 폴백 ·
     표시 전용(저장·주문 없음) · 금지 단어 0건
"""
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


def check(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + " 시작점을 찾지 못했습니다"
    j = HTML.find(end, i)
    assert j > i, label + " 끝점을 찾지 못했습니다"
    return HTML[i:j]


ENV_MOD = block("/* ------------------------- 🚦 환경 신호등 (참고)", "function init(){\n  migrateSymIds();", "환경 신호등 모듈")
ENV_SEC = block('<section id="envSec"', '<div class="foot">', "환경 신호등 카드 HTML")
ENV_CSS = block("/* ---------- 🚦 환경 신호등 (참고)", "@media (prefers-reduced-motion:reduce)", "환경 신호등 CSS")
PURE = ENV_MOD[:ENV_MOD.find("/* ---------- 표시 도우미 ----------")]
INIT = block("function init(){", "if (document.readyState", "init")

# ---------------------------------------------------------------- 퀵JS 준비 (순수 함수만)
ctx = quickjs.Context()
ctx.eval("const isNum = v => typeof v === 'number' && isFinite(v);")
ctx.eval(PURE)


def js(expr):
    return ctx.eval(expr)


def jget(expr):
    return json.loads(js("JSON.stringify((function(){" + expr + "})())"))


# ---------------------------------------------------------------- 1) 지표 — 파이썬 독립 계산
def py_sma(a, n):
    return sum(a[-n:]) / n


def py_stdev(a, n):
    m = py_sma(a, n)
    return math.sqrt(sum((x - m) ** 2 for x in a[-n:]) / n)


def py_pctb(closes, n=20, k=2):
    mid = py_sma(closes, n)
    sd = py_stdev(closes, n)
    up = mid + k * sd
    lo = mid - k * sd
    return (closes[-1] - lo) / (up - lo) * 100


def py_rsi(closes, n=14):
    g = l = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        if d >= 0:
            g += d
        else:
            l -= d
    g /= n
    l /= n
    r = 100.0 if l == 0 else 100 - 100 / (1 + g / l)
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        g = (g * (n - 1) + max(d, 0)) / n
        l = (l * (n - 1) + max(-d, 0)) / n
        r = 100.0 if l == 0 else 100 - 100 / (1 + g / l)
    return r


def py_stoch(cs, n=14):
    seg = cs[-n:]
    hh = max(x["h"] for x in seg)
    ll = min(x["l"] for x in seg)
    if hh == ll:
        return 50.0
    return (cs[-1]["c"] - ll) / (hh - ll) * 100


def py_cci(cs, n=20):
    tp = [(x["h"] + x["l"] + x["c"]) / 3 for x in cs]
    s = py_sma(tp, n)
    md = sum(abs(x - s) for x in tp[-n:]) / n
    return 0.0 if md == 0 else (tp[-1] - s) / (0.015 * md)


def make_daily(n=60, base=100.0):
    out = []
    for i in range(n):
        c = base + i * 0.7 + math.sin(i / 3.0) * 3.0 + (i % 5) * 0.4
        out.append({"t": 1760000000000 + i * 86400000, "o": c - 0.5,
                    "h": c + 1.1 + (i % 3) * 0.25, "l": c - 1.2 - (i % 4) * 0.2,
                    "c": round(c, 4), "v": 100.0 + i, "conf": True})
    return out


def make_weekly(n=25, base=80.0):
    out = []
    for i in range(n):
        c = base + i * 1.3 + math.cos(i / 2.0) * 4.0
        out.append({"t": 1755000000000 + i * 7 * 86400000, "o": c - 1.0,
                    "h": c + 2.0, "l": c - 2.0, "c": round(c, 4), "v": 50.0, "conf": True})
    return out


D = make_daily()
W = make_weekly()
closes = [x["c"] for x in D]
wcloses = [x["c"] for x in W]
LAST = round(closes[-1] * 1.02, 4)          # 최신 체결가(마지막 확정봉보다 2% 위)

# 진행 중(미확정) 봉을 섞어 넣어도 계산은 확정봉만 써야 합니다
D_LIVE = D + [{"t": D[-1]["t"] + 86400000, "o": 1.0, "h": 9999.0, "l": 0.01, "c": 9999.0, "v": 1.0, "conf": False}]
W_LIVE = W + [{"t": W[-1]["t"] + 7 * 86400000, "o": 1.0, "h": 9999.0, "l": 0.01, "c": 1.0, "v": 1.0, "conf": False}]
ctx.eval("var D=%s; var W=%s; var DL=%s; var WL=%s; var LAST=%s;" % (
    json.dumps(D), json.dumps(W), json.dumps(D_LIVE), json.dumps(W_LIVE), json.dumps(LAST)))

ind = jget("return envCalcIndicators(D, W, LAST)")
ind_live = jget("return envCalcIndicators(DL, WL, LAST)")

exp_pctb = py_pctb(closes)
exp_rsi = py_rsi(closes)
exp_k = py_stoch(D)
exp_cci = py_cci(D)
exp_sma20w = py_sma(wcloses, 20)
exp_dev = (LAST / exp_sma20w - 1) * 100

for key, exp in [("pctB", exp_pctb), ("rsi", exp_rsi), ("stochK", exp_k), ("cci", exp_cci),
                 ("sma20w", exp_sma20w), ("dev20wPct", exp_dev)]:
    check(abs(ind[key] - exp) < 1e-6, "%s 계산이 다릅니다: %s ≠ %s" % (key, ind[key], exp))

check(ind["days"] == 60 and ind["weeks"] == 25, "확정봉 개수가 60/25 가 아닙니다: %s/%s" % (ind["days"], ind["weeks"]))
check(abs(ind["last"] - LAST) < 1e-9, "최신 체결가가 마지막 confirmed 종가로 바뀌었습니다")
check(abs(ind["lastClose"] - closes[-1]) < 1e-9, "마지막 확정 종가가 틀립니다")
# 미확정 봉은 빼고 계산 — 진행봉의 9999 가 섞이면 값이 달라집니다
for key in ("pctB", "rsi", "stochK", "cci", "sma20w"):
    check(abs(ind_live[key] - ind[key]) < 1e-9, "미확정 봉(conf=false)이 %s 계산에 섞였습니다" % key)
check(ind_live["days"] == 60 and ind_live["weeks"] == 25, "미확정 봉이 확정봉 수에 들어갔습니다")

# 과열/과매도 개수 (N/4)
up_exp = sum([exp_pctb >= 96, exp_k >= 85, exp_cci >= 140, exp_rsi >= 73])
dn_exp = sum([exp_pctb <= 2, exp_k <= 15, exp_cci <= -130, exp_rsi <= 28])
check(ind["up"] == up_exp and ind["dn"] == dn_exp, "과열/과매도 개수가 다릅니다: up %s/%s dn %s/%s" % (ind["up"], up_exp, ind["dn"], dn_exp))

# 개별 지표 함수 경계
ctx.eval("var CL=[%s];" % ",".join(str(c) for c in closes))
check(abs(js("envSma(CL,20)") - py_sma(closes, 20)) < 1e-9, "envSma 불일치")
check(abs(js("envStdev(CL,20)") - py_stdev(closes, 20)) < 1e-9, "envStdev(모집단) 불일치")
check(math.isnan(js("envSma([1,2,3], 5)")), "데이터가 부족한데 NaN 이 아닙니다")
check(math.isnan(js("envRsi([1,2,3], 14)")), "RSI 데이터 부족 시 NaN 이 아닙니다")
# %B 밴드 밖(상단 돌파)은 100 초과, 하단 이탈은 0 미만
up_seq = list(range(1, 21)) + [200]
lo_seq = list(range(100, 80, -1)) + [1]
ctx.eval("var UPSEQ=%s; var LOSEQ=%s;" % (json.dumps(up_seq), json.dumps(lo_seq)))
check(js("envPctB(UPSEQ,20,2).pctB") > 100, "상단 돌파 %B 가 100 을 넘어야 합니다")
check(js("envPctB(LOSEQ,20,2).pctB") < 0, "하단 이탈 %B 가 0 미만이어야 합니다")
# 상승만 15일 → RSI 100
ctx.eval("var UP15=[%s];" % ",".join(str(100 + i) for i in range(16)))
check(abs(js("envRsi(UP15,14)") - 100) < 1e-9, "상승만 있으면 RSI 100 이어야 합니다")
# 확정봉이 20개 미만이면 null
check(jget("return envCalcIndicators(D.slice(0,19), W, LAST)") is None, "확정봉 20개 미만은 null 이어야 합니다")

# ---------------------------------------------------------------- 2) envJudge 경계값
def J(st, side, macro, s1):
    ctx.eval("var ST=%s;" % json.dumps(st))
    return jget('return envJudge(ST, %s, %s, %s)' % (json.dumps(side), "true" if macro else "false", "true" if s1 else "false"))


BASE_DOWN = {"last": 100.0, "sma20w": 120.0, "up": 0, "dn": 0, "stochK": 50.0}
BASE_UP = {"last": 130.0, "sma20w": 120.0, "up": 0, "dn": 0, "stochK": 50.0}

# 🟢 순풍 — 하락장 속 숏 (추세 일치 + 경고·주의 없음)
r = J(dict(BASE_DOWN), "short", False, True)
check(r["lvl"] == "green" and r["label"] == "순풍" and r["ico"] == "🟢", "하락장 숏 = 🟢 순풍 이어야 합니다: %s" % r)
# 🟢 하락장 숏 + 반등 과열 1/4↑ = 되짚음 저항 유리 → 🟢 유지
r = J(dict(BASE_DOWN, up=1), "short", False, True)
check(r["lvl"] == "green" and any("되짚음 저항 유리" in c for c in r["chips"]), "하락장 숏 + 반등 과열 1/4↑ 이 🟢 유지가 아닙니다: %s" % r)
# 🟢 상승장 속 롱
r = J(dict(BASE_UP), "long", False, True)
check(r["lvl"] == "green" and r["aligned"], "상승장 롱 = 🟢 순풍 이어야 합니다")
# 🟡 역추세 — 하락장 속 롱 / 상승장 속 숏
r = J(dict(BASE_DOWN), "long", False, True)
check(r["lvl"] == "yellow" and any("역추세" in c for c in r["chips"]), "하락장 속 롱 = 🟡 주의(역추세) 여야 합니다")
r = J(dict(BASE_UP), "short", False, True)
check(r["lvl"] == "yellow", "상승장 속 숏 = 🟡 주의(역추세) 여야 합니다")
# 🟡 단기 과열/과매도 추격 위험 — 롱 2/4↑ · 롱 %K≥85 · 숏 2/4↓ · 숏 %K≤15
r = J(dict(BASE_UP, up=2), "long", False, True)
check(r["lvl"] == "yellow", "상승장 롱 + 과열 2/4↑ = 🟡 주의 여야 합니다")
r = J(dict(BASE_UP, up=0, stochK=85.0), "long", False, True)
check(r["lvl"] == "yellow" and any("%K" in c and "85" in c for c in r["chips"]), "롱 %K 85 = 🟡 주의 여야 합니다")
r = J(dict(BASE_UP, up=0, stochK=84.9), "long", False, True)
check(r["lvl"] == "green", "롱 %K 84.9 · 과열 0/4 는 🟢 여야 합니다")
r = J(dict(BASE_DOWN, dn=2), "short", False, True)
check(r["lvl"] == "yellow", "하락장 숏 + 과매도 2/4↓ = 🟡 주의 여야 합니다")
r = J(dict(BASE_DOWN, dn=0, stochK=15.0), "short", False, True)
check(r["lvl"] == "yellow", "숏 %K 15 = 🟡 주의 여야 합니다")
r = J(dict(BASE_DOWN, dn=0, stochK=15.1), "short", False, True)
check(r["lvl"] == "green", "숏 %K 15.1 · 과매도 0/4 는 🟢 여야 합니다")
# 🔴 경고 — 거시 경보 + 20주선 역방향 + 극단 3/4 동시 (롱=과열 3/4↑ / 숏=과매도 3/4↓)
r = J(dict(BASE_DOWN, up=3), "long", True, True)
check(r["lvl"] == "red" and r["label"] == "경고" and r["ico"] == "🔴", "거시 경보 + 하락장 롱 + 과열 3/4↑ = 🔴 경고 여야 합니다")
r = J(dict(BASE_UP, dn=3), "short", True, True)
check(r["lvl"] == "red", "거시 경보 + 상승장 숏 + 과매도 3/4↓ = 🔴 경고 여야 합니다")
# 3조건 중 하나라도 빠지면 🔴 아님
check(J(dict(BASE_DOWN, up=3), "long", False, True)["lvl"] == "yellow", "거시 경보 없으면 🔴 가 아니어야 합니다")
check(J(dict(BASE_UP, up=3), "long", True, True)["lvl"] == "yellow", "추세 일치(역방향 아님)면 🔴 가 아니어야 합니다")
check(J(dict(BASE_DOWN, up=2), "long", True, True)["lvl"] == "yellow", "과열 2/4(3/4 미만)면 🔴 가 아니어야 합니다")
# ⏸️ 1단계 대기 우선 — 환경이 🟢여도 1단계 미충족이면 대기
r = J(dict(BASE_DOWN), "short", False, False)
check(r["lvl"] == "wait" and r["label"] == "대기" and r["ico"] == "⏸️", "1단계 미충족은 ⏸️ 대기 우선이어야 합니다: %s" % r)
check(any("1단계 미충족" in c for c in r["chips"]), "대기 사유 칩(1단계 미충족)이 없습니다")
check(any("환경 🟢" in c for c in r["chips"]), "대기 배지에 환경 참고(🟢) 칩이 없습니다")
check(r["envLvl"] == "green", "대기여도 원래 환경 레벨(green)은 보존해야 합니다")
# macroAlert 칩
r = J(dict(BASE_UP, up=2), "long", True, True)
check(any("거시 경보" == c for c in r["chips"]), "거시 경보 칩이 없습니다")

# ---------------------------------------------------------------- 3) envStage1Ok
def A(**kw):
    a = {"nS": 3, "nL": 0, "price": 100.0, "sym": "BTCUSDT",
         "zoneMatch": {"short": {"inZone": True}, "long": {"inZone": False}},
         "gate": {"side": "short", "stage": "hit", "rrOk": True, "confirmOk": True},
         "tfs": {"1H": {"cs": []}}}
    a.update(kw)
    return a


check(jget("var A=%s; return envStage1Ok(A, 'short', null)" % json.dumps(A())) is True, "1단계 기본(통과)이 True 가 아닙니다")
for name, kw in [("3중 점검 2/3", {"nS": 2}), ("가설 zone 밖", {"zoneMatch": {"short": {"inZone": False}, "long": {"inZone": False}}}),
                 ("진입 자리 미도달", {"gate": {"side": "short", "stage": "near", "rrOk": True, "confirmOk": True}}),
                 ("손익비 3:1 미달", {"gate": {"side": "short", "stage": "hit", "rrOk": False, "confirmOk": True}}),
                 ("1H 확정봉 미확인", {"gate": {"side": "short", "stage": "hit", "rrOk": True, "confirmOk": False}})]:
    check(jget("var A=%s; return envStage1Ok(A, 'short', null)" % json.dumps(A(**kw))) is False, "1단계 — %s 인데 통과했습니다" % name)

# 다른 방향은 gateFn 으로 그 방향 게이트를 다시 계산
ctx.eval("""
var A2 = %s;
function gateFn(side, price, sym, cs){ return { side: side, stage: 'hit', rrOk: true, confirmOk: true }; }
""" % json.dumps(A(nL=3, zoneMatch={"short": {"inZone": False}, "long": {"inZone": True}}, gate={"side": "short", "stage": "near", "rrOk": False, "confirmOk": False})))
check(jget("return envStage1Ok(A2, 'long', gateFn)") is True, "반대 방향 게이트를 gateFn 으로 계산해야 합니다")
ctx.eval("function gateFnNo(side, price, sym, cs){ return { side: side, stage: 'hit', rrOk: true, confirmOk: false }; }")
check(jget("return envStage1Ok(A2, 'long', gateFnNo)") is False, "gateFn 이 1H 확정봉 미확인이면 대기여야 합니다")
check(jget("return envStage1Ok(null, 'short', null)") is False, "분석 결과가 없으면 대기여야 합니다")

# ---------------------------------------------------------------- 4) 거시 3종 · 공포·탐욕
def M(**kw):
    m = {"items": {"VIX": {"value": 20.0, "change_pct": 1.0, "bp": 10.0},
                   "DXY": {"value": 104.0, "change_pct": 0.1, "bp": 10.0},
                   "US10Y": {"value": 4.9, "change_pct": 1.0, "bp": 2.0}}}
    for k, v in kw.items():
        m["items"][k].update(v)
    return m


def alert_of(m):
    return jget("return envMacroAlertKeys(%s)" % json.dumps(m))


check(alert_of(M()) == [], "기본 거시 경보가 없어야 합니다")
check(alert_of(M(VIX={"value": 25.0})) == ["VIX"], "VIX 25 = 경보")
check(alert_of(M(VIX={"value": 24.9, "change_pct": 15.0})) == ["VIX"], "VIX +15% = 경보")
check(alert_of(M(VIX={"value": 24.9, "change_pct": 14.9})) == [], "VIX 24.9 · +14.9% 는 경보 아님")
check(alert_of(M(DXY={"value": 107.0})) == ["DXY"], "DXY 107 = 경보")
check(alert_of(M(DXY={"value": 106.9, "change_pct": 0.8})) == ["DXY"], "DXY +0.8% = 경보")
check(alert_of(M(DXY={"value": 106.9, "change_pct": 0.79})) == [], "DXY 106.9 · +0.79% 는 경보 아님")
check(alert_of(M(US10Y={"value": 5.2})) == ["US10Y"], "US10Y 5.2% = 경보")
check(alert_of(M(US10Y={"value": 5.19, "bp": 10.0})) == ["US10Y"], "US10Y +10bp = 경보")
check(alert_of(M(US10Y={"value": 5.19, "bp": 9.9})) == [], "US10Y 5.19% · +9.9bp 는 경보 아님")
check(alert_of(M(VIX={"value": 26.0}, DXY={"value": 108.0})) == ["VIX", "DXY"], "여러 거시 경보 키")
check(jget("return envMacroAlert(%s)" % json.dumps(M(VIX={"value": 26.0}))) is True, "envMacroAlert true")
check(jget("return envMacroAlert(null)") is False, "거시 데이터가 없으면 경보 아님(앱 무중단)")

real_macro = json.load(open(os.path.join(ROOT, "data", "macro.json"), encoding="utf-8"))
items = jget("return envMacroItems(%s)" % json.dumps(real_macro))
check([i["key"] for i in items] == ["VIX", "DXY", "US10Y"], "data/macro.json 에서 VIX·DXY·US10Y 를 읽지 못했습니다: %s" % items)
check(all(i["state"] in ("ok", "warn", "alert") for i in items), "거시 상태가 정상/주의/경보 가 아닙니다")
check(all(i["stateKr"] in ("정상", "주의", "경보") for i in items), "거시 상태 한글이 틀립니다")
check(all(abs(i["value"]) > 0 and i["rule"] for i in items), "거시 값·규칙이 비어 있습니다")
check(jget("return envMacroItems(null).length") == 0, "거시 데이터가 없으면 빈 배열")

# 공포·탐욕 — 30일(최신이 앞) 응답
def fng_list(vals, start_ts=1766000000):
    cls = lambda v: "Extreme Fear" if v < 25 else "Fear" if v < 45 else "Neutral" if v <= 55 else "Greed" if v < 75 else "Extreme Greed"
    return [{"value": str(v), "value_classification": cls(v), "timestamp": str(start_ts - i * 86400)} for i, v in enumerate(vals)]


vals = [12, 15, 20] + list(range(30, 57)) + [60, 66, 70, 78, 81, 90, 88, 72, 64, 55, 41, 33, 22]
vals = (vals + vals[::-1])[:30]
ctx.eval("var FNG=%s;" % json.dumps(fng_list(vals)))
f = jget("return envFngOf(FNG)")
check(f["latest"] == vals[0] and f["prev"] == vals[1] and f["week"] == vals[7] and f["month"] == vals[29], "공포·탐욕 현재/전일/1주/1개월 값이 틀립니다")
check(f["min"] == min(vals) and f["max"] == max(vals), "공포·탐욕 30일 최소/최대가 틀립니다")
check(abs(f["avg"] - sum(vals) / 30) < 1e-9, "공포·탐욕 30일 평균이 틀립니다")
check(len(f["series"]) == 30 and f["series"][0]["v"] == vals[-1] and f["series"][-1]["v"] == vals[0], "30일 스파크라인 시계열(오래된→최신)이 틀립니다")
check(f["kr"] in ("극단적 공포", "공포", "중립", "탐욕", "극단적 탐욕"), "공포·탐욕 한글 분류가 없습니다")
check(f["zone"] == (1 if f["latest"] < 25 else 2 if f["latest"] < 45 else 3 if f["latest"] <= 55 else 4 if f["latest"] < 75 else 5), "공포·탐욕 구간이 틀립니다")
check(jget("return envFngOf([])") is None, "공포·탐욕 빈 응답은 null")
check(jget("return envFngOf({data:[]})") is None, "공포·탐욕 형식 오류는 null")

# ---------------------------------------------------------------- 5) 화면 계약
check('<details class="env-card" id="envCard">' in ENV_SEC, "카드가 <details class=\"env-card\" id=\"envCard\"> 가 아닙니다")
check(re.search(r'<details[^>]*id="envCard"[^>]*\bopen\b', ENV_SEC) is None, "카드가 처음부터 펼쳐져 있습니다 — 기본 접힘이어야 합니다")
check("open" not in ENV_SEC[ENV_SEC.find("<details"):ENV_SEC.find(">", ENV_SEC.find("<details"))], "details 에 open 속성이 있습니다")
check(ENV_SEC.startswith('<section id="envSec"') and ENV_SEC.rstrip().endswith('</section>'), "카드가 <section id=\"envSec\"> … </section> 이 아닙니다")
# 2026-12-25 — 하단 «타이밍» 페이지(page-timing)로 승격: 종합|차트|매크로·심리|스코어 4탭 아래 · 타이밍 페이지 foot 위에 그대로 수록
_pT = HTML.find('id="page-timing"')
check(_pT > 0 and _pT < HTML.find('id="envSec"') < HTML.find('<div class="foot">', HTML.find('id="envSec"')), "타이밍 페이지 안(4탭 아래·foot 위) 자리가 아닙니다 — 하단 «타이밍» 페이지 수록")
check(HTML.count('id="envSec"') == 1 and HTML.count('id="envCard"') == 1, "환경 신호등 카드(#envSec/#envCard)가 중복되거나 사라졌습니다")
check('<span class="env-ref">참고</span>' in ENV_SEC, "'참고' 배지가 없습니다")
check("매억남 기준이 기본 · 신호등은 참고용" in ENV_SEC, "필수 문구 «매억남 기준이 기본 · 신호등은 참고용» 이 없습니다")
check("3중 점검 · 가설 zone · 손익비 3:1 · 1H 확정봉" in ENV_SEC, "1단계 진입 자격 문구가 없습니다")
for txt in ("%B ≥ 96", "%K ≥ 85", "CCI ≥ 140", "RSI ≥ 73", "%B ≤ 2", "%K ≤ 15", "CCI ≤ −130", "RSI ≤ 28",
            "VIX ≥ 25", "+15%↑", "DXY ≥ 107", "+0.8%↑", "US10Y ≥ 5.2%", "+10bp↑",
            "거시 경보 + 20주선 역방향", "3/4", "2/4↑", "%K ≥ 85", "%K ≤ 15", "🟢 순풍", "🟡 주의", "🔴 경고", "⏸️ 대기",
            "1단계 진입 자격 미충족", "비중 절반", "계획 비중"):
    check(txt in ENV_SEC, "규칙 표에 «%s» 가 없습니다" % txt)
check("env-rtable" in ENV_SEC and "env-bs" in ENV_SEC, "임계값 규칙 표·기준값 카드가 없습니다")
for el in ('id="envMatrix"', 'id="envMacro"', 'id="envFng"', 'id="envFine"', 'id="envMacroVerdict"', 'id="envSumTxt"', 'id="envNote"'):
    check(el in ENV_SEC, "카드에 %s 가 없습니다" % el)
check("env-card2" in ENV_CSS and ".env-badge" in ENV_CSS and ".env-rtable" in ENV_CSS, "환경 신호등 CSS 가 없습니다")

# 데이터 연결
check("https://api.alternative.me/fng/?limit=30" in ENV_MOD, "Alternative.me 30일 API 주소가 없습니다")
check("'./data/macro.json'" in ENV_MOD, "data/macro.json 상대 경로 fetch 가 없습니다")
check("fetchCandles(" in ENV_MOD, "기존 앱 캔들 조회(fetchCandles)를 재사용하지 않습니다")
check("https://www.okx.com" in ENV_MOD and "/api/v5/market/candles" in ENV_MOD and "-USDT-SWAP" in ENV_MOD, "OKX 폴백이 없습니다")
check("'1Dutc', 100" in ENV_MOD and "'1W', 60" in ENV_MOD, "일봉·주봉 캔들 조회가 없습니다")
check("envStage1For" in ENV_MOD and "entryGate" in ENV_MOD, "1단계(진입 자격) 연결이 없습니다")
check("envStart();" in INIT, "init() 에서 envStart() 를 부르지 않습니다")
check("ENV_EVERY_MS" in ENV_MOD and "setInterval" in ENV_MOD, "주기 갱신이 없습니다")

# 표시 전용 — 저장·주문·매매기록을 건드리지 않음
for bad in ("localStorage", "sessionStorage", "addOrder(", "saveTradeLog", "putPlan(", "store(", "syncPush", "fetch(", ):
    if bad == "fetch(":
        continue
    check(bad not in ENV_MOD, "환경 신호등이 저장·주문(%s)을 건드립니다 — 표시 전용이어야 합니다" % bad)
check("신호등은 참고 배지로, 매매를 강제하지 않습니다" in ENV_SEC, "참고용 고지 문구가 없습니다")

# 금지 단어/역추세 권고 0건 — 새 카드·모듈 전체
for w in ("찐공포", "분할 매수", "물타기", "저점매수", "저점 매수"):
    check(w not in ENV_MOD, "환경 신호등 모듈에 금지 단어 «%s» 가 있습니다" % w)
    check(w not in ENV_SEC, "환경 신호등 카드에 금지 단어 «%s» 가 있습니다" % w)
for w in ("찐공포", "분할 매수", "저점매수", "저점 매수"):
    check(w not in HTML, "index.html 전체에 금지 단어 «%s» 가 있습니다" % w)

# 기존 앱 보존 — HYP_VERSION·매억남 기본 로직·ntfy 사본 손대지 않음
check("const HYP_VERSION = '2026-12-25-0045';" in HTML, "HYP_VERSION 이 바뀌었습니다")
check("function entryGate(side, price, sym, cs1h){" in HTML, "entryGate 가 그대로가 아닙니다")
check("function statusOfAnalysis(a){" in HTML, "기존 판정 로직이 그대로가 아닙니다")
check(ENV_MOD.find("statusOfAnalysis") < 0 and ENV_MOD.find("HYP_VERSION") < 0, "환경 신호등이 기존 판정·가설을 직접 건드립니다")

print("%d/%d passed" % (PASS[0], PASS[0] + len(FAIL)))
for fmsg in FAIL:
    print("  ✗ " + fmsg)
sys.exit(1 if FAIL else 0)
