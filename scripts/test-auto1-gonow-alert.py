#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""자동 1 «✅ 지금 진입 조건 충족»(auto1gonow) ntfy 알림 테스트 — 2027-01-01

   실행: python3 scripts/test-auto1-gonow-alert.py

   성훈님 지시(2027-01-01 02:25 KST):
     「자동1, 멀티프레임판정 알림추가하는데 타점도달은 끄고 지금진입가능만 받자」

   확인하는 것
   A) 확인봉 — index.html auto1ConfirmCandle() ↔ ntfy_alert.py auto1_confirm_candle() 이 같은가
   B) 게이트 — index.html auto1Timing() 의 state 'go'(✅ 지금 진입 조건 충족 — 4H 자리 + 1H 확인봉)와
      ntfy_alert.py auto1_verdict() 의 go 가 같은 조합(자리·손익비·확인봉·무효/손절/만료)에서 같은가
   C) auto1_candidate() 가 웹앱과 같은 값(inZone·rrOk·rrRule2·beyondStop·pastT1)을 내는가
      — 구간이 있으면 불리한 끝 기준 2차 손익비, 없으면 현재가 기준 2차 · 구간 없으면 진입가 ±0.2%
   D) 발송 — 기본 실행은 «자동 1 타점 도달»을 끄고 auto1gonow 만, --include-touch 는 둘 다 ·
      쿨다운 키 auto1gonow:{종목}:{방향} 분리 · --json sentAutoGo · 제목/본문 내용

   네트워크·실제 거래소 호출 없음(가짜 시세·가짜 발송).
"""
import contextlib
import importlib.util
import io
import json
import os
import tempfile

import quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


SHAPE_MOD = block('function candleShape(c){', '/* ------------------------- 이슈 #111', 'candleShape')
CONFIRM_MOD = block('function auto1ConfirmCandle(shp, side){', 'function auto1LineRefs(', 'auto1ConfirmCandle')
TIMING_MOD = block('function auto1Timing(v){', '/* 자동 1 진입 게이트 4개', 'auto1Timing')
NEXT_HOUR = block('function nextHourInfo(){', 'function candleShape(c){', 'nextHourInfo')

# 계약(구조) 확인 — 웹앱의 «지금 진입 조건 충족» 문구·가지가 그대로 있는지
assert "} else if (v.confOk){" in TIMING_MOD, 'index.html auto1Timing 의 v.confOk 가지가 없습니다'
assert "✅ 지금 진입 조건 충족 — 4H 자리 + 1H 확인봉" in TIMING_MOD, '웹앱 자동 1 지금 진입 문구가 없습니다'

spec = importlib.util.spec_from_file_location('ntfy_alert', 'scripts/ntfy_alert.py')
ntfy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ntfy)

OUT = []


def ok(name, cond, extra=""):
    OUT.append((name, bool(cond), str(extra)))


# ---------------------------------------------------------------- quickjs (index.html 조각)
PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function symOf(id){ return { id:id, dp: 2 }; }
function fmtPx(n){ return isNum(n) ? (Math.round(n * 100) / 100).toFixed(2) : '—'; }
function fmtN(n, d){
  if (!isNum(n)) return '—';
  const dd = (d === undefined) ? 2 : d;
  return n.toFixed(dd);
}
function kst(ts){
  const d = new Date(ts + 9 * 3600 * 1000);
  const p = v => (v < 10 ? '0' : '') + v;
  return p(d.getUTCHours()) + ':' + p(d.getUTCMinutes());
}
"""

DRIVER = r"""
globalThis.__confirm = function(c, side){ return auto1ConfirmCandle(candleShape(c), side); };
globalThis.__timing = function(v){ const t = auto1Timing(v); return JSON.stringify({ state:t.state, label:t.label }); };
"""

ctx = quickjs.Context()
ctx.eval(PRELUDE)
ctx.eval(NEXT_HOUR)
ctx.eval(SHAPE_MOD)
ctx.eval(CONFIRM_MOD)
ctx.eval(TIMING_MOD)
ctx.eval(DRIVER)


def C(o, h, l, c, conf=True, t=1764745200000):
    return {"o": o, "h": h, "l": l, "c": c, "conf": conf, "t": t}


BEAR_UPPER = C(100, 101, 99.5, 99.8)        # 음봉·윗꼬리
BULL_LOWER = C(100, 100.3, 99.5, 100.2)      # 양봉·아래꼬리
BEAR_LOWER = C(100.2, 100.3, 99, 100)        # 음봉·아래꼬리
BULL_UPPER = C(99.5, 101, 99.4, 100)         # 양봉·윗꼬리
BULL_BODY = C(99, 100.4, 98.9, 100)          # 양봉
BEAR_BODY = C(100, 100.1, 98.6, 99)          # 음봉
DOJI_LOWER = C(100, 100.1, 99, 100)          # 도지·아래꼬리
DOJI_UPPER = C(100, 101, 99.9, 100)          # 도지·윗꼬리
DOJI_EVEN = C(100, 100.6, 99.4, 100)         # 도지·양쪽 꼬리 같음
DOJI_UPTOP = C(100, 100.8, 99.6, 100)        # 도지·위꼬리 우세
DOJI_LOWTOP = C(100, 100.4, 99.2, 100)       # 도지·아래꼬리 우세

# ---------------------------------------------------------------- A) 확인봉 방향 일치
SHAPES = [("음봉·윗꼬리", BEAR_UPPER), ("양봉·아래꼬리", BULL_LOWER), ("음봉·아래꼬리", BEAR_LOWER),
          ("양봉·윗꼬리", BULL_UPPER), ("양봉", BULL_BODY), ("음봉", BEAR_BODY),
          ("도지·아래꼬리", DOJI_LOWER), ("도지·윗꼬리", DOJI_UPPER), ("도지·양쪽 같음", DOJI_EVEN),
          ("도지·위꼬리 우세", DOJI_UPTOP), ("도지·아래꼬리 우세", DOJI_LOWTOP)]
bad = []
for nm, cd in SHAPES:
    for side in ("long", "short"):
        js = bool(ctx.eval('__confirm(%s, %s)' % (json.dumps(cd), json.dumps(side))))
        py = ntfy.auto1_confirm_candle(ntfy.candle_shape(cd), side)
        if js != py:
            bad.append((nm, side, js, py))
ok("A-1 확인봉 — 웹앱 auto1ConfirmCandle ↔ 알림 auto1_confirm_candle 이 11개 모양 × 2방향 모두 같다", not bad, bad[:3])
ok("A-2 롱은 윗꼬리 음봉을 확인봉으로 세지 않는다",
   ntfy.auto1_confirm_candle(ntfy.candle_shape(BEAR_UPPER), "long") is False)
ok("A-3 숏은 아래꼬리 양봉을 확인봉으로 세지 않는다",
   ntfy.auto1_confirm_candle(ntfy.candle_shape(BULL_LOWER), "short") is False)
ok("A-4 봉이 없으면 확인봉 아님", ntfy.auto1_confirm_candle(None, "long") is False)

# ---------------------------------------------------------------- B) 게이트 조합 — auto1Timing ↔ auto1_verdict
def mk_au(side="long", inZone=True, rrOk=True, zone=True, voided=False, beyondStop=False, pastT1=False,
          ok_=True):
    long = side == "long"
    entry = 103.82 if long else 106.18
    stop = 99.0 if long else 112.0
    t1 = 110.0 if long else 100.0
    t2 = 120.0 if long else 88.0
    z = [round(entry - 0.2, 4), round(entry + 0.2, 4)] if zone else None
    worst = (z[1] if long else z[0]) if zone else None
    rr_rule = 4.2 if rrOk else 2.4
    return {
        "ok": ok_, "sym": "SOLUSDT", "side": side, "dir": 1 if long else -1, "r": 0.618,
        "entry": entry, "stop": stop, "t1": t1, "t2": t2, "zone": z, "worst": worst,
        "zoneW": 0.2 if zone else None, "inZone": inZone, "rrOk": rrOk, "rrRule2": rr_rule,
        "rrN1": 3.5, "rrN2": 4.5 if rrOk else 2.4, "rrW1": 3.2, "rrW2": rr_rule,
        "rr1": 3.1, "rr2": 4.0, "voided": voided, "beyondStop": beyondStop, "pastT1": pastT1,
        "weak": False, "gapPct": 0.0 if inZone else 1.5, "near": inZone, "price": entry,
        "atr": 1.0, "atr1h": 0.4,
        "m1": {"id": "m3", "len": 10.0, "bars": 5, "dir": 1 if long else -1,
               "startPrice": 100.0 if long else 120.0, "endPrice": 110.0 if long else 100.0},
    }


def js_timing(au, cs1):
    """같은 후보·캔들로 웹앱 auto1Timing(v) 을 돌린다."""
    side = au["side"]
    long = side == "long"
    v = {
        "ok": au["ok"], "sym": au["sym"], "side": side, "sideKr": "롱" if long else "숏",
        "inZone": au["inZone"], "rrOk": au["rrOk"], "confOk": ntfy.auto1_confirm_candle(
            ntfy.candle_shape([c for c in cs1 if c.get("conf")][-1] if [c for c in cs1 if c.get("conf")] else None), side),
        "reason": "void" if au["voided"] else ("stop" if au["beyondStop"] else ("past" if au["pastT1"] else "hit")),
        "h": {"entry": au["entry"], "stop": au["stop"], "t1": au["t1"], "t2": au["t2"]},
        "zone": ({"lo": au["zone"][0], "hi": au["zone"][1],
                  "worst": au["worst"]} if au["zone"] else None),
        "last1": ([c for c in cs1 if c.get("conf")][-1] if [c for c in cs1 if c.get("conf")] else None),
        "absGap": abs(au["gapPct"]), "gapPct": au["gapPct"],
        "rrN1": au["rrN1"], "rrN2": au["rrN2"], "rrW1": au["rrW1"], "rrW2": au["rrW2"],
        "divOk": False, "n": 3,
    }
    if not au["ok"]:
        v["h"] = None
    return json.loads(ctx.eval('__timing(%s)' % json.dumps(v)))


CASES = []
for side in ("long", "short"):
    conf_ok_c = BULL_BODY if side == "long" else BEAR_BODY
    conf_no_c = BEAR_UPPER if side == "long" else BULL_LOWER
    for inZone in (True, False):
        for rrOk in (True, False):
            for want_conf in (True, False):
                CASES.append(("%s inZone=%s rr=%s conf=%s" % (side, inZone, rrOk, want_conf),
                              mk_au(side, inZone=inZone, rrOk=rrOk), [conf_ok_c if want_conf else conf_no_c],
                              inZone and rrOk and want_conf))
for nm, kw in (("무효(voided)", {"voided": True}), ("손절 이탈(beyondStop)", {"beyondStop": True}),
               ("1차 목표 통과(pastT1)", {"pastT1": True})):
    for side in ("long", "short"):
        CASES.append(("%s %s" % (side, nm), mk_au(side, **kw), [BULL_BODY if side == "long" else BEAR_BODY], False))
CASES.append(("후보 없음(ok:false)", mk_au(ok_=False), [BULL_BODY], False))

mismatch = []
go_labels = set()
for nm, au, cs1, expect_go in CASES:
    jt = js_timing(au, cs1)
    pv = ntfy.auto1_verdict(au, cs1)
    js_go = jt["state"] == "go"
    if js_go != pv["go"] or js_go != expect_go:
        mismatch.append((nm, jt, pv["go"], expect_go))
    if js_go:
        go_labels.add((jt["label"], pv["label"]))
ok("B-1 자리·손익비·확인봉·무효/손절/만료 24개 조합 — 웹앱 auto1Timing state 'go' ↔ 알림 auto1_verdict go 같다",
   not mismatch, mismatch[:3])
ok("B-2 go 일 때 문구가 «✅ 지금 진입 조건 충족 — 4H 자리 + 1H 확인봉» 으로 같다",
   go_labels == {("✅ 지금 진입 조건 충족 — 4H 자리 + 1H 확인봉", "✅ 지금 진입 조건 충족 — 4H 자리 + 1H 확인봉")}, go_labels)
ok("B-3 확인봉 방향이 아니면 go 아님(대기)", not ntfy.auto1_verdict(mk_au("long"), [BEAR_UPPER])["go"]
   and ntfy.auto1_verdict(mk_au("long"), [BEAR_UPPER])["state"] == "wait")
ok("B-4 진행 중 봉(conf:false)은 확인봉으로 보지 않는다 — 확정봉이 없으면 go 아님",
   not ntfy.auto1_verdict(mk_au("long"), [C(99, 100.4, 98.9, 100, conf=False)])["go"])
ok("B-5 손익비 3:1 미달이면 go 아님", not ntfy.auto1_verdict(mk_au("long", rrOk=False), [BULL_BODY])["go"])

# ---------------------------------------------------------------- C) auto1_candidate — 웹앱과 같은 값
def _mk4h():
    """평평 → 하락(110→100) → 상승(100→120, m1) → 되돌림(120→112) — 4H 140봉"""
    path = [110.0] * 60
    path += [110 - 10 * (i + 1) / 16 for i in range(16)]
    path += [100 + 20 * (i + 1) / 24 for i in range(24)]
    path += [120 - 8 * (i + 1) / 40 for i in range(40)]
    cs, prev = [], path[0]
    for i, c in enumerate(path):
        o = prev
        cs.append({'t': 1765000000000 + i * 4 * 3600000, 'o': o, 'c': c,
                   'h': max(o, c) + 0.3, 'l': min(o, c) - 0.3, 'v': 1.0, 'conf': True})
        prev = c
    cs[-1]['conf'] = False
    return cs


def _mk1h(n=200, rng=0.8):
    cs = []
    for i in range(n):
        base = 112 + (0.2 if i % 2 else -0.2)
        cs.append({'t': 1765400000000 + i * 3600000, 'o': base, 'c': base + 0.1,
                   'h': base + rng / 2, 'l': base - rng / 2, 'v': 1.0, 'conf': i < n - 1})
    return cs


C4, C1 = _mk4h(), _mk1h()
probe = ntfy.auto1_candidate("BTCUSDT", 115.0, {"4H": C4, "1H": C1})
ok("C-0 가짜 4H·1H 캔들에서 자동 1 후보(롱 · m1 상승)와 진입 구간이 나온다",
   probe.get("ok") and probe["side"] == "long" and probe["m1"]["endPrice"] > probe["m1"]["startPrice"]
   and probe["zone"] and probe["atr1h"], {k: probe.get(k) for k in ("side", "entry", "zone", "atr1h")})

m_s, m_e = probe["m1"]["startPrice"], probe["m1"]["endPrice"]
lv = lambda r: m_e - (m_e - m_s) * r   # noqa: E731
L5 = lv(0.5)
W = 0.25 * probe["atr1h"]
au_in = ntfy.auto1_candidate("BTCUSDT", L5 + W * 0.3, {"4H": C4, "1H": C1})     # 0.5 구간 안
au_up = ntfy.auto1_candidate("BTCUSDT", L5 + W * 4.0, {"4H": C4, "1H": C1})     # 구간 위
ok("C-1 구간 안 — inZone True · r=0.5 자리 유지", au_in["inZone"] is True and au_in["r"] == 0.5,
   (au_in["inZone"], au_in["r"], au_in["gapPct"]))
ok("C-2 구간 밖 — inZone False (진입 구간이 있으면 구간 안이어야 도달)", au_up["inZone"] is False and abs(au_up["gapPct"]) > 0,
   (au_up["inZone"], au_up["gapPct"]))
# 손익비 — 웹앱 auto1Verdict 와 같은 식: 구간이면 불리한 끝(worst) 기준 2차, 없으면 현재가 기준 2차
long_ = au_in["side"] == "long"
we = au_in["worst"]
exp_rr_w2 = (au_in["t2"] - we) / (we - au_in["stop"]) if long_ else (we - au_in["t2"]) / (au_in["stop"] - we)
exp_rr_n2 = (au_in["t2"] - au_in["price"]) / (au_in["price"] - au_in["stop"]) if long_ else \
            (au_in["price"] - au_in["t2"]) / (au_in["stop"] - au_in["price"])
ok("C-3 구간이 있으면 rrRule2 = 불리한 끝 기준 2차 손익비 · rrW2", abs(au_in["rrW2"] - exp_rr_w2) < 1e-9
   and abs(au_in["rrRule2"] - exp_rr_w2) < 1e-9 and au_in["rrOk"] is (exp_rr_w2 >= 3),
   (au_in["rrW2"], exp_rr_w2, au_in["rrOk"]))
ok("C-4 현재가 기준 2차 손익비(rrN2)도 함께 계산", abs(au_in["rrN2"] - exp_rr_n2) < 1e-9, (au_in["rrN2"], exp_rr_n2))
ok("C-5 후보 생존 — 구간 안 가격이면 voided·beyondStop·pastT1 모두 False",
   au_in["voided"] is False and au_in["beyondStop"] is False and au_in["pastT1"] is False)

# 1H 확정봉이 모자라 구간이 없는 경우 → 진입가 ±0.2% 가 도달 폭 (이때 자리는 78.6% 되돌림)
few = [dict(c, conf=False) for c in C1]
L786 = lv(0.786)
au_noz_in2 = ntfy.auto1_candidate("BTCUSDT", L786, {"4H": C4, "1H": few})              # 0.0% → 도달
au_noz_in = ntfy.auto1_candidate("BTCUSDT", L786 * 1.001, {"4H": C4, "1H": few})      # +0.1% → ±0.2% 안
au_noz_out = ntfy.auto1_candidate("BTCUSDT", L786 * 1.01, {"4H": C4, "1H": few})       # +1.0% → 밖
ok("C-6 구간이 없으면 진입가 ±0.2% 안이 도달 (0.0%·+0.1% True · +1.0% False)",
   au_noz_in2["zone"] is None and au_noz_in2["inZone"] is True
   and au_noz_in["inZone"] is True and au_noz_out["inZone"] is False,
   (au_noz_in2["zone"], au_noz_in["inZone"], au_noz_out["inZone"], au_noz_in["gapPct"]))
exp_noz_n2 = (au_noz_in2["t2"] - au_noz_in2["price"]) / (au_noz_in2["price"] - au_noz_in2["stop"]) \
             if au_noz_in2["side"] == "long" else \
             (au_noz_in2["price"] - au_noz_in2["t2"]) / (au_noz_in2["stop"] - au_noz_in2["price"])
ok("C-7 구간이 없으면 rrRule2 = 현재가 기준 2차 손익비 · rrOk = 3:1",
   abs(au_noz_in2["rrRule2"] - exp_noz_n2) < 1e-9 and au_noz_in2["rrOk"] is (exp_noz_n2 >= 3),
   (au_noz_in2["rrRule2"], exp_noz_n2, au_noz_in2["rrOk"]))

# 실제 캔들 결과 — 확인봉(양봉)이면 go, 반대 모양이면 대기
vd_in = ntfy.auto1_verdict(au_in, C1)
ok("C-8 가짜 캔들 — 구간 안 + 3:1 + 직전 확정 1H 양봉 → ✅ 지금 진입 조건 충족",
   vd_in["go"] is True and vd_in["confOk"] is True and vd_in["label"].startswith("✅ 지금 진입 조건 충족"),
   (vd_in["go"], vd_in["label"], vd_in["confOk"], au_in["rrOk"]))
vd_up = ntfy.auto1_verdict(au_up, C1)
ok("C-9 구간 밖이면 go 아님(진입가 대기)", vd_up["go"] is False and vd_up["reason"] == "gap", vd_up["label"])

# ---------------------------------------------------------------- D) 발송 (main 실행)
au_go = dict(au_in)
au_go["verdict"] = vd_in
au_go["gonow"] = vd_in["go"]
au_go["alertable"] = bool(au_go.get("near") and not au_go.get("voided"))     # scan() 이 붙이는 값
au_wait = dict(au_up)
au_wait["verdict"] = vd_up
au_wait["gonow"] = vd_up["go"]
au_wait["alertable"] = False
meta = ntfy.SYM_BY_ID["BTCUSDT"]

title = ntfy.auto1_gonow_title(au_go, meta)
body = ntfy.auto1_gonow_body(au_go, meta, vd_in, {"chg": 1.25}, au_go.get("refs"))
dp = meta["dp"]
px = lambda v: ntfy.fmt_px(v, dp)   # noqa: E731
lvf = lambda v: ntfy.fmt_lv(v, dp)  # noqa: E731
ok("D-1 제목 — [자동 1 · 1H 마감] BTC 롱 지금 진입 가능", title == "[자동 1 · 1H 마감] BTC 롱 지금 진입 가능", title)
ok("D-2 본문 — 확인봉 시각·형태", "확인봉 —" in body and "확정 1H 양봉" in body and ":" in body,
   [ln for ln in body.split("\n") if ln.startswith("확인봉")][:1])
ok("D-3 본문 — 현재가·진입 구간·손절·1차·2차 목표",
   all(k in body for k in ("현재가 " + px(au_go["price"]),
                           "진입 구간 " + lvf(au_go["zone"][0]) + "~" + lvf(au_go["zone"][1]),
                           "손절 " + lvf(au_go["stop"]), "1차 목표 " + lvf(au_go["t1"]), "2차 " + lvf(au_go["t2"]))))
ok("D-4 본문 — 손익비(불리한 끝 기준 3:1)", "구간 불리한 끝" in body and "손익비 1차" in body and ":1" in body
   and "3:1 이상 확인" in body, [ln for ln in body.split("\n") if ln.startswith("구간 불리한 끝")][:1])
ok("D-5 본문 — 주문 실행 안 함 안내", "주문은 실행하지 않습니다" in body)

FAKE = [
    {"sym": "BTCUSDT", "price": au_go["price"], "side": "long", "best": 3, "nS": 0, "nL": 3,
     "zoneHit": True, "zone": {"code": "long", "text": ""}, "label": "타점 도달", "alertable": True,
     "ticker": {"chg": 1.25},
     "timing": {"gonow": False, "state": "hold", "label": "", "branch": "none", "detail": "", "last": None,
                "rr": None, "gate": {}},
     "gonow": False, "auto1": au_go},
    {"sym": "ETHUSDT", "price": 3000.0, "side": "short", "best": 1, "nS": 1, "nL": 0, "zoneHit": False,
     "zone": {"code": "mid", "text": ""}, "label": "관망", "alertable": False, "ticker": {"chg": -0.4},
     "timing": {"gonow": False, "state": "hold", "label": "", "branch": "none", "detail": "", "last": None,
                "rr": None, "gate": {}},
     "gonow": False, "auto1": au_wait},
]
sent_log = []


def fake_send(t, b, **kw):
    sent_log.append((t, b))
    return {"status": 200, "body": "ok"}


ntfy.scan = lambda feed, verbose=True: FAKE
FAKE_T = [dict(FAKE[0], alertable=False), FAKE[1]]   # 수작업 타점 도달 본문 없이 자동 1 타점만 보는 용도
ntfy.scan_orders = lambda feed, verbose=True: {"ok": False, "supported": False, "orders": [],
                                               "alerts": [], "errors": [], "why": "테스트"}
ntfy.send_ntfy = fake_send


def run_main(path, extra=None):
    with contextlib.redirect_stdout(io.StringIO()):
        return ntfy.main(["--state", path, "--quiet"] + list(extra or []))


tmpdir = tempfile.mkdtemp()
state_path = os.path.join(tmpdir, "state.json")
json_path = os.path.join(tmpdir, "out.json")
code1 = run_main(state_path, ["--json", json_path])
run1 = [t for t, _b in sent_log]
ok("D-6 첫 실행(기본) — 자동 1 «타점 도달»은 끄고 auto1gonow 1건만 발송",
   code1 == 0 and run1 == ["[자동 1 · 1H 마감] BTC 롱 지금 진입 가능"], run1)
st1 = json.load(open(state_path, encoding="utf-8"))["alerts"]
ok("D-7 쿨다운 키 auto1gonow:BTCUSDT:long 저장 · auto1:BTCUSDT:long(타점) 키 없음",
   "auto1gonow:BTCUSDT:long" in st1 and "auto1:BTCUSDT:long" not in st1, sorted(st1))
pl = json.load(open(json_path, encoding="utf-8"))
ok("D-8 --json — sentAutoGo 필드에 키가 들어가고 sent/sentAuto 는 빈 배열",
   pl.get("sentAutoGo") == ["auto1gonow:BTCUSDT:long"] and pl.get("sentAuto") == [] and pl.get("sent") == [],
   {k: pl.get(k) for k in ("sent", "sentAuto", "sentGonow", "sentAutoGo")})

sent_log.clear()
run_main(state_path)
ok("D-9 두 번째 실행(60분 쿨다운) — 아무것도 안 옴", sent_log == [], [t for t, _b in sent_log])

# --include-touch — 자동 1 «타점 도달»까지 예전처럼
ntfy.scan = lambda feed, verbose=True: FAKE_T
state_touch = os.path.join(tmpdir, "state_touch.json")
sent_log.clear()
run_main(state_touch, ["--include-touch"])
run_t = [t for t, _b in sent_log]
ok("D-10 --include-touch — 자동 1 타점 도달 + auto1gonow 둘 다 발송(2건)",
   "[자동 1] BTC LONG 타점 도달" in run_t and "[자동 1 · 1H 마감] BTC 롱 지금 진입 가능" in run_t
   and len(run_t) == 2, run_t)
stt = json.load(open(state_touch, encoding="utf-8"))["alerts"]
ok("D-11 --include-touch — 쿨다운 키 분리(auto1:BTCUSDT:long · auto1gonow:BTCUSDT:long)",
   "auto1:BTCUSDT:long" in stt and "auto1gonow:BTCUSDT:long" in stt, sorted(stt))

# GITHUB_STEP_SUMMARY — sentAutoGo 줄
class _Feed:
    binance_why = ""


summ = os.path.join(tmpdir, "summary.md")
os.environ["GITHUB_STEP_SUMMARY"] = summ
try:
    ntfy.write_summary(FAKE, [], "okx", _Feed(), sent_auto=[], sent_ord=[],
                       order_watch={"ok": True, "supported": True, "orders": [], "alerts": []},
                       sent_gonow=[], sent_autogo=[{"key": "auto1gonow:BTCUSDT:long"}])
finally:
    os.environ.pop("GITHUB_STEP_SUMMARY", None)
_txt = open(summ, encoding="utf-8").read()
ok("D-12 GITHUB_STEP_SUMMARY — «발송(자동 1 · 1H 마감 진입)» 줄에 sentAutoGo 키",
   "발송(자동 1 · 1H 마감 진입): auto1gonow:BTCUSDT:long" in _txt, _txt[-400:])

# ---------------------------------------------------------------- E) 구조
ok("E-1 ntfy_alert.py — --include-touch 플래그와 NOTIFY_TOUCH 환경변수 · 기본 OFF",
   '"--include-touch"' in open('scripts/ntfy_alert.py', encoding='utf-8').read()
   and 'NOTIFY_TOUCH' in open('scripts/ntfy_alert.py', encoding='utf-8').read())
ok("E-2 웹앱 문구와 알림 라벨이 같은 «✅ 지금 진입 조건 충족 — 4H 자리 + 1H 확인봉»",
   "✅ 지금 진입 조건 충족 — 4H 자리 + 1H 확인봉" in ntfy.auto1_verdict(mk_au("long"), [BULL_BODY])["label"])

passed = sum(1 for _n, p, _e in OUT if p)
for n, p, e in OUT:
    print(("PASS " if p else "FAIL ") + n + ("  → " + e if e and not p else ""))
print("\n%d/%d passed" % (passed, len(OUT)))
raise SystemExit(0 if passed == len(OUT) else 1)
