#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""1H 봉 마감 진입 가능(✅ 지금 진입 가능) ntfy 알림 테스트 (2026-12-03)

   실행: python3 scripts/test-gonow-alert.py

   요청(성훈님): 코인 웹앱에서 1H 봉 마감이 확인되어 「✅ 지금 진입 가능」이 될 때도
   ntfy 푸시(scripts/ntfy_alert.py)가 오게 해 달라.

   확인하는 것
   A) 웹앱·알림 같은 판정 — index.html entryTiming()을 quickjs로 직접 돌려
      scripts/ntfy_alert.py 의 entry_timing() 과 상태(state)·분기(branch)·문구(label)를
      같은 시나리오 18개에서 비교한다
        · 숏 저항 확인봉(음봉·윗꼬리) → go / 확인봉 고가 위로 올라가면 무효 대기
        · 눌림 롱 지지 확인봉(양봉·아래꼬리) → go / 확인봉 저가 아래면 무효 대기
        · 돌파 롱 1H 종가 안착 → go / 미안착 → 대기
        · 정각 마감 전(진행봉만) → 대기 · 손익비 3:1 미달 → 대기
        · 진입가 미도달(근접) · 가설 무효 · 근거 2/3 · 관망 → 알림 없음
   B) 알림 본문 — 종목·방향·확인봉 시각/형태·현재가·진입/손절/1·2차 목표·손익비
   C) 쿨다운 독립 — 2027-01-01 기본은 «타점 도달»을 끄고 1H 마감만 발송 · --include-touch 로 타점까지
      (「타점 도달」과 1H 마감은 서로 다른 쿨다운 키 — 한쪽을 지워도 다른 쪽은 그대로 남음)

   네트워크·실제 거래소 호출 없음(가짜 시세·가짜 발송).
"""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile

import quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


TIMING_MOD = block('function nextHourInfo(){', '/* ------------------------- render: live / chips / legend',
                   'nextHourInfo+candleShape+entryTiming')
HYP_MOD = block('const HYP = {', '/* 구간 판정 기준', 'HYP')
ZONE_MOD = block('const ZONE_DEF = {', '/* 감시선', 'ZONE_DEF')
# 진입 구간(채널) 도우미 — 2026-12-22. 블록만 떼어 돌리는 테스트도 index.html 의 같은 함수를 씁니다
ZONE_FN = block('/* ── 진입 구간(채널) — 2026-12-22', '/* 같은 방향 가설 중', '진입 구간 도우미')
import re as _re2
TOL_LINE2 = _re2.search(r'^const ENTRY_HIT_TOL = [0-9.]+;', HTML, _re2.M).group(0)

# 계약(구조) 확인 — 웹앱의 goNow 세 문구가 그대로 남아 있는지
assert "goNow('✅ 지금 진입 가능 (직전 1H 저항 마감 확인)'" in HTML, '웹앱 숏 goNow 문구가 없습니다'
assert "goNow('✅ 지금 진입 가능 (직전 1H 지지 마감 확인)'" in HTML, '웹앱 롱 goNow 문구가 없습니다'
assert "goNow('✅ 지금 진입 가능 (1H 돌파 안착 확인 — 리테스트 진입)'" in HTML, '웹앱 돌파 goNow 문구가 없습니다'

# ---------------------------------------------------------------- 알림 스크립트 로드
spec = importlib.util.spec_from_file_location('ntfy_alert', 'scripts/ntfy_alert.py')
ntfy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ntfy)
SRC = open('scripts/ntfy_alert.py', encoding='utf-8').read()

DP = {s['id']: s['dp'] for s in ntfy.SYMS}
PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
const __MP = __DPMAP__;
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function symOf(id){ return { id:id, dp: (__MP[id] === undefined ? 2 : __MP[id]) }; }
function fmtN(n, d){
  if (!isNum(n)) return '—';
  const dd = (d === undefined) ? 2 : d;
  const s = Math.abs(n).toFixed(dd);
  const dot = s.indexOf('.');
  const ip = dot < 0 ? s : s.slice(0, dot);
  const fp = dot < 0 ? '' : s.slice(dot + 1);
  const grp = ip.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return (n < 0 ? '-' : '') + grp + (fp ? '.' + fp : '');
}
function fmtPct(n, d){
  if (!isNum(n)) return '—';
  return (n > 0 ? '+' : '') + n.toFixed(d === undefined ? 2 : d) + '%';
}
/* kst(ts) — quickjs에는 Intl이 없어 KST(UTC+9) 벽시계를 직접 만듭니다 */
function kst(ts){
  const d = new Date(ts + 9 * 3600 * 1000);
  const p = v => (v < 10 ? '0' : '') + v;
  return p(d.getUTCHours()) + ':' + p(d.getUTCMinutes());
}
""".replace('__DPMAP__', json.dumps(DP))

DRIVER = r"""
globalThis.__timing = function(a, cs){
  const t = entryTiming(a, cs || []);
  return JSON.stringify({ state:t.state, branch:t.branch, label:t.label,
                          gonow: t.state === 'go', short:t.short });
};
"""

# ---------------------------------------------------------------- 시나리오
T0 = 1764745200000   # 2026-12-03 16:00 KST


def c(o, h, l, cc, conf=True, t=T0):
    return {"o": o, "h": h, "l": l, "c": cc, "conf": conf, "t": t, "v": 1.0}


def gate(stage, entry=None, gap=None, text='', label='', hit=False):
    return {"ok": True, "stage": stage, "hit": hit, "entry": entry,
            "absGap": None if gap is None else abs(gap), "gapPct": gap,
            "text": text, "label": label}


def an(sym, price, side, best, zone_code, gate_obj, zone_hit):
    return {"sym": sym, "price": price, "side": side, "nSide": best, "best": best,
            "nS": best if side == "short" else 0, "nL": best if side == "long" else 0,
            "zone": {"code": zone_code, "text": ""}, "zoneHit": zone_hit,
            "gate": gate_obj, "nwRef": None, "trendRef": None}


HIT = lambda entry, gap: gate("hit", entry, gap, "진입가 도달", "도달", hit=True)  # noqa: E731

SCEN = []


def add(name, a, cs, expect_state, expect_branch):
    SCEN.append({"name": name, "a": a, "cs": cs,
                 "state": expect_state, "branch": expect_branch})


# ---- 시세 기준은 항상 «지금 배포된 가설»에서 계산합니다 (가설은 점검마다 바뀝니다) ----
def _Z(sym):
    return ntfy.HYP_DATA["ZONE_DEF"][sym]


def _H(sym, slot):
    return ntfy.HYP_DATA["HYP"][sym][slot]


def short_go_price(sym):
    """숏 ‘지금 진입 가능’ — 2차 목표 기준 손익비 3:1을 넘는 가격(숏 존 안·손절 아래)."""
    z, h = _Z(sym), _H(sym, "h1")
    need = (h["t2"] + 3 * h["stop"]) / 4 * 1.002
    return min(z["shortTop"], max(need, z["short"] * 1.001))


def long_go_price(sym):
    """눌림 롱 ‘지금 진입 가능’ — 2차 목표 기준 손익비 3:1을 넘는 가격(롱 손절 위)."""
    z, h = _Z(sym), _H(sym, "h2")
    need = (h["t2"] + 3 * h["stop"]) / 4 * 0.998
    return max(z["warnL"] * 1.002, min(need, z["mid"]))


def bear_at_zone(sym, t=T0):
    """저항 존에서 밀린 음봉 — 시가가 존 안, 종가가 존 하단."""
    z = _Z(sym)
    w = z["shortTop"] - z["short"]
    return c(z["shortTop"] - w * 0.1, z["shortTop"] + w * 0.3, z["short"] - w * 0.3, z["short"] + w * 0.15, t=t)


def wick_at_zone(sym, t=T0):
    """저항 존에서 밀린 긴 윗꼬리 — 고가가 존 안, 종가가 봉 하단 절반."""
    z = _Z(sym)
    w = z["shortTop"] - z["short"]
    return c(z["short"] + w * 0.25, z["shortTop"] - w * 0.05, z["short"] - w * 0.1, z["short"] + w * 0.1, t=t)


def bull_at_zone(sym, price, t=T0):
    """지지 존에서 받은 양봉 — 시가가 존 안, 종가가 존 상단, 저가는 현재가 아래."""
    z = _Z(sym)
    w = z["mid"] - z["long"]
    return c(z["long"] + w * 0.2, z["mid"] + w * 0.05, min(price - w * 0.15, z["long"] - w * 0.3),
             z["long"] + w * 0.6, t=t)


BZ, BH1, BH2 = _Z("BTCUSDT"), _H("BTCUSDT", "h1"), _H("BTCUSDT", "h2")
BGAP = BZ["shortTop"] - BZ["short"]

# 1) BTC 숏 — 저항에서 밀린 음봉 마감 → 지금 진입
add("BTC 숏 저항 음봉 마감", an("BTCUSDT", short_go_price("BTCUSDT"), "short", 3, "short",
                            HIT(BH1["entry"], 0.086), True),
    [bear_at_zone("BTCUSDT")], "go", "short")
# 2) BTC 숏 — 긴 윗꼬리 확인봉(종가가 봉 하단 절반)
add("BTC 숏 윗꼬리 마감", an("BTCUSDT", short_go_price("BTCUSDT"), "short", 3, "short",
                         HIT(BH1["entry"], 0.17), True),
    [wick_at_zone("BTCUSDT")], "go", "short")
# 3) BTC 숏 — 확인봉 고가 위로 올라감 → 확인 무효
add("BTC 숏 확인 무효(고가 돌파)", an("BTCUSDT", BZ["stop"] - BGAP * 0.2, "short", 3, "short",
                                HIT(BH1["entry"], 0.0), True),
    [c(BZ["short"] + BGAP * 0.2, BZ["short"] + BGAP * 0.6, BZ["short"] - BGAP * 0.2, BZ["short"] + BGAP * 0.05)],
    "wait", "short")
# 4) BTC 숏 — 확인봉이 양봉(밀림 없음) → 마감 대기
add("BTC 숏 확인봉 없음", an("BTCUSDT", short_go_price("BTCUSDT"), "short", 3, "short",
                        HIT(BH1["entry"], 0.034), True),
    [c(BZ["short"] + BGAP * 0.2, BZ["shortTop"], BZ["short"] + BGAP * 0.1, BZ["shortTop"] - BGAP * 0.1)], "wait", "short")
# 5) BTC 숏 — 정각 마감 전(진행봉만 존 안) → 대기
add("BTC 숏 마감 전 진행봉", an("BTCUSDT", short_go_price("BTCUSDT"), "short", 3, "short",
                           HIT(BH1["entry"], 0.086), True),
    [c(BZ["stop"] * 1.01, BZ["stop"] * 1.012, BZ["stop"] * 1.005, BZ["stop"] * 1.01, conf=True, t=T0 - 3600000),
     c(BZ["short"] + BGAP * 0.1, BZ["shortTop"], BZ["short"] - BGAP * 0.2, BZ["short"] + BGAP * 0.2,
       conf=False, t=T0)], "wait", "short")
# 6) BTC 롱 — 지지에서 받은 양봉 마감 → 지금 진입
add("BTC 롱 지지 양봉 마감", an("BTCUSDT", long_go_price("BTCUSDT"), "long", 3, "long",
                           HIT(BH2["entry"], 0.054), True),
    [bull_at_zone("BTCUSDT", long_go_price("BTCUSDT"))], "go", "long")
# 7) BTC 롱 — 확인봉 저가 아래로 내려감 → 확인 무효
add("BTC 롱 확인 무효(저가 이탈)", an("BTCUSDT", BZ["warnL"] * 1.002, "long", 3, "long",
                              HIT(BH2["entry"], 0.054), True),
    [c(BZ["long"] + 10, BZ["mid"] - 20, BZ["long"] - 20, BZ["long"] + 200)], "wait", "long")
# 8) 눌림 롱 — 구간의 불리한 끝에서도 손익비 3:1이 안 나오면 대기 (2026-12-22 구간 규칙)
#    피클은 구간의 불리한 끝에서도 3:1이 나오도록 구간을 잡으므로(규칙), 그 판정을 확인하려고
#    이 시나리오에서만 롱 가설 2의 구간 위 끝을 3:1 밖으로 잠깐 넓혔다가 돌려놓습니다.
def low_rr_long():
    sym = "ETHUSDT"
    z, h = _Z(sym), _H(sym, "h2")
    if not h.get("zone"):
        return None
    hi = round((h["t2"] + 3 * h["stop"]) / 4 * 1.01, 2)   # 위 끝을 2차 3:1 경계 밖으로
    if (h["t2"] - hi) / (hi - h["stop"]) >= 3:
        return None
    return sym, z["mid"] * 0.999, [h["zone"][0], hi], list(h["zone"])


_LR = low_rr_long()
if _LR:
    add("눌림 롱 손익비 미달(%s)" % _LR[0], an(_LR[0], _LR[1], "long", 3, "long",
                                            HIT(_H(_LR[0], "h2")["entry"], -0.185), True),
        [bull_at_zone(_LR[0], _LR[1])], "wait", "long")
    SCEN[-1]["zone_override"] = (_LR[0], "h2", _LR[2], _LR[3])
# 9) BTC 3/3이지만 진입가 근접(미도달) → 대기
add("BTC 3/3 진입가 근접", an("BTCUSDT", BZ["short"] * 0.99, "short", 3, "mid",
                          gate("near", BH1["entry"], -1.0, "", "근접"), False),
    [c(BZ["short"] * 0.99, BZ["short"] * 0.995, BZ["short"] * 0.985, BZ["short"] * 0.99)], "wait", "none")
# 10) BTC 가설 무효 → 진입 대기(알림 없음)
add("BTC 가설 무효", an("BTCUSDT", BZ["stop"] * 1.01, "short", 3, "void",
                    gate("void", BH1["entry"], 1.14, "", "무효"), False),
    [c(BZ["stop"] * 1.01, BZ["stop"] * 1.015, BZ["stop"] * 1.005, BZ["stop"] * 1.01)], "hold", "none")
# 11) BTC 근거 2/3 → 대기
add("BTC 근거 2/3", an("BTCUSDT", BZ["short"] * 1.002, "short", 2, "short",
                   gate("near", BH1["entry"], -0.09, "", "근접"), False),
    [bear_at_zone("BTCUSDT")], "wait", "short")
# 12) BTC 관망(근거 1/3) → 홀드
add("BTC 관망", an("BTCUSDT", short_go_price("BTCUSDT"), "short", 1, "short",
                gate("far", BH1["entry"], -0.09, "", "대기"), False),
    [bear_at_zone("BTCUSDT")], "hold", "none")
# 13) BTC 돌파 롱 — 1H 종가가 돌파선 위 안착 → 지금 진입
add("BTC 돌파 롱 종가 안착", an("BTCUSDT", BZ["brkup"] * 1.003, "long", 3, "brkup",
                          HIT(BZ["brkupTop"], 0.085), True),
    [c(BZ["brkup"] * 0.999, BZ["brkup"] * 1.004, BZ["brkup"] * 0.997, BZ["brkup"] * 1.004)], "go", "br")
# 14) BTC 돌파 롱 — 종가 미안착 → 대기
add("BTC 돌파 롱 종가 미안착", an("BTCUSDT", BZ["brkup"] * 1.003, "long", 3, "brkup",
                           HIT(BZ["brkupTop"], 0.085), True),
    [c(BZ["brkup"] * 0.999, BZ["brkup"] * 1.004, BZ["brkup"] * 0.994, BZ["brkup"] * 0.996)], "wait", "br")
# 15) ETH 숏 — 저항 음봉 마감(dp 2)
add("ETH 숏 저항 음봉 마감", an("ETHUSDT", short_go_price("ETHUSDT"), "short", 3, "short",
                          HIT(_H("ETHUSDT", "h1")["entry"], 0.062), True),
    [bear_at_zone("ETHUSDT")], "go", "short")
# 16) XRP 롱 — 지지 양봉 마감(dp 4)
add("XRP 롱 지지 양봉 마감", an("XRPUSDT", long_go_price("XRPUSDT"), "long", 3, "long",
                          HIT(_H("XRPUSDT", "h2")["entry"], -0.281), True),
    [bull_at_zone("XRPUSDT", long_go_price("XRPUSDT"))], "go", "long")
# 17) BNB 롱 — 지지 양봉 마감(dp 2)
add("BNB 롱 지지 양봉 마감", an("BNBUSDT", long_go_price("BNBUSDT"), "long", 3, "long",
                          HIT(_H("BNBUSDT", "h2")["entry"], -0.185), True),
    [bull_at_zone("BNBUSDT", long_go_price("BNBUSDT"))], "go", "long")
# 18) DOGE 숏 — 확인봉 없음 → 대기(dp 5)
add("DOGE 숏 확인봉 없음", an("DOGEUSDT", short_go_price("DOGEUSDT"), "short", 3, "short",
                        HIT(_H("DOGEUSDT", "h1")["entry"], 0.175), True),
    [c(_Z("DOGEUSDT")["short"] + (_Z("DOGEUSDT")["shortTop"] - _Z("DOGEUSDT")["short"]) * 0.2,
       _Z("DOGEUSDT")["shortTop"] - (_Z("DOGEUSDT")["shortTop"] - _Z("DOGEUSDT")["short"]) * 0.02,
       _Z("DOGEUSDT")["short"] + (_Z("DOGEUSDT")["shortTop"] - _Z("DOGEUSDT")["short"]) * 0.1,
       _Z("DOGEUSDT")["shortTop"] - (_Z("DOGEUSDT")["shortTop"] - _Z("DOGEUSDT")["short"]) * 0.1)],
    "wait", "short")

OUT = []


def ok(name, cond, extra=""):
    OUT.append((name, bool(cond), str(extra)))


# ---------------------------------------------------------------- A) 웹앱 ↔ 알림 판정 비교
ctx = quickjs.Context()
ctx.eval(PRELUDE)
ctx.eval(ZONE_MOD)
ctx.eval(HYP_MOD)
ctx.eval(TOL_LINE2)
ctx.eval(ZONE_FN)
ctx.eval(TIMING_MOD)
ctx.eval(DRIVER)
ok("A-1 웹앱 entryTiming · 알림 entry_timing 이 모두 있다",
   'function entryTiming(' in TIMING_MOD and 'def entry_timing(' in SRC)

for i, sc in enumerate(SCEN, 1):
    zo = sc.get("zone_override")
    if zo:
        ctx.eval("HYP[%s][%s].zone = %s" % (json.dumps(zo[0]), json.dumps(zo[1]), json.dumps(zo[2])))
        ntfy.HYP_DATA["HYP"][zo[0]][zo[1]]["zone"] = zo[2]
    js = json.loads(ctx.eval('__timing(%s, %s)' % (
        json.dumps(sc["a"], ensure_ascii=False), json.dumps(sc["cs"]))))
    py = ntfy.entry_timing(sc["a"], sc["cs"])
    if zo:
        ctx.eval("HYP[%s][%s].zone = %s" % (json.dumps(zo[0]), json.dumps(zo[1]), json.dumps(zo[3])))
        ntfy.HYP_DATA["HYP"][zo[0]][zo[1]]["zone"] = zo[3]
    same_state = js["state"] == py["state"]
    same_branch = js["branch"] == py["branch"]
    same_label = (js["label"] == py["label"]) if js["state"] == "go" else True
    ok("A-%d %s — %s" % (i + 1, sc["name"], sc["state"]),
       same_state and same_branch and same_label and (sc["state"] == py["state"])
       and (sc["branch"] == py["branch"]) and (py["gonow"] == (py["state"] == "go")),
       "웹앱 %s/%s ↔ 알림 %s/%s" % (js["state"], js["branch"], py["state"], py["branch"]))
    if js["state"] == "go":
        ok("A-%d-%s goNow 문구 동일" % (i + 1, sc["a"]["sym"]), js["label"] == py["label"],
           py["label"])

# go 인 시나리오는 정확히 6개(1·2·6·13·15·16·17 중 7개)
go_names = [s["name"] for s in SCEN if s["state"] == "go"]
ok("A-99 ✅ 지금 진입 가능 시나리오 7개(숏2·롱3·돌파1·ETH1·XRP1·BNB1 중 7)",
   len(go_names) == 7, ", ".join(go_names))

# ---------------------------------------------------------------- B) 알림 본문·제목
sc = SCEN[0]
a_go = sc["a"]
tm_go = ntfy.entry_timing(a_go, sc["cs"])
meta = ntfy.SYM_BY_ID["BTCUSDT"]
body = ntfy.gonow_body(a_go, meta, tm_go, {"chg": -2.1})
title = ntfy.gonow_title(a_go, meta, tm_go)
ok("B-1 제목 — [1H 마감] 종목·방향", title == "[1H 마감] BTC 숏 지금 진입 가능", title)
ok("B-2 본문 — 확인봉 시각·형태", "확인봉" in body and "16:00" in body and "음봉" in body,
   [l for l in body.split("\n") if "확인봉" in l][0])
_dp = meta["dp"]
_lv = lambda v: ntfy.fmt_lv(v, _dp)   # noqa: E731
_px = lambda v: ntfy.fmt_px(v, _dp)   # noqa: E731
ok("B-3 본문 — 현재가·진입 구간·손절·1차·2차",
   all(k in body for k in ("현재가 " + _px(a_go["price"]),
                           "진입 구간 " + _lv(BH1["zone"][0]) + "~" + _lv(BH1["zone"][1]),
                           "손절 " + _lv(BH1["stop"]), "1차 " + _lv(BH1["t1"]), "2차 " + _lv(BH1["t2"]))))
ok("B-4 본문 — 손익비(현재가 기준)", "손익비 1차" in body and ":1" in body,
   [l for l in body.split("\n") if "손익비" in l][0])
ok("B-5 본문 — 주문 실행 안 함 안내", "주문은 실행하지 않습니다" in body)
br = ntfy.entry_timing(SCEN[12]["a"], SCEN[12]["cs"])     # 13) 돌파 롱
body_br = ntfy.gonow_body(SCEN[12]["a"], meta, br, None)
_bl1, _bl2 = ntfy.break_targets("BTCUSDT")
ok("B-6 돌파 롱 본문 — 돌파선 리테스트·목표",
   "돌파선 " + _lv(BZ["brkup"]) in body_br and "리테스트" in body_br
   and _lv(_bl1 if _bl1 is not None else BZ["ext"]) in body_br
   and (_bl2 is None or _lv(_bl2) in body_br))

# ---------------------------------------------------------------- C) 쿨다운 독립 (main 실행)
# 가짜 스캔 결과 — ① BTC 숏: 타점 도달 + 1H 마감 둘 다, ② XRP 롱: 1H 마감만
rA = {"sym": "BTCUSDT", "price": SCEN[0]["a"]["price"], "side": "short", "best": 3, "nS": 3, "nL": 0,
      "zoneHit": True, "zone": {"code": "short", "text": "가설 1 숏 진입 구간"},
      "gate": SCEN[0]["a"]["gate"], "label": "타점 도달", "alertable": True,
      "ticker": {"chg": -2.1}, "auto1": {"ok": False},
      "checks": {"short": {"wave": True, "line": True, "div": True, "fib": True,
                           "inZone": True, "dup": False},
                 "long": {"wave": False, "line": False, "div": False, "fib": False,
                          "inZone": False, "dup": False}},
      "nearShort": {"p": 58000, "label": "숏 진입", "role": "entry", "d": 0.09},
      "nearLong": {"p": 55250, "label": "눌림 롱 진입", "role": "entry", "d": -4.7},
      "zShort": [57700, 58330], "zLong": [55250, 57036.4], "leg4": None,
      "rsi": {"1D": 23.6, "4H": 25.0, "1H": 24.8}, "trendRef": None, "nwRef": None}
rA["timing"] = ntfy.entry_timing(rA, SCEN[0]["cs"])
rA["gonow"] = rA["timing"]["gonow"]
rB = {"sym": "XRPUSDT", "price": SCEN[15]["a"]["price"], "side": "long", "best": 3, "nS": 0, "nL": 3,
      "zoneHit": True, "zone": {"code": "long", "text": "가설 2 지지 롱 구간"},
      "gate": SCEN[15]["a"]["gate"], "label": "롱 근접", "alertable": False,
      "ticker": {"chg": -1.2}, "auto1": {"ok": False}}
rB["timing"] = ntfy.entry_timing(rB, SCEN[15]["cs"])
rB["gonow"] = rB["timing"]["gonow"]
rC = {"sym": "DOGEUSDT", "price": SCEN[17]["a"]["price"], "side": "short", "best": 3, "nS": 3, "nL": 0,
      "zoneHit": True, "zone": {"code": "short", "text": ""}, "gate": SCEN[17]["a"]["gate"],
      "label": "타점 도달", "alertable": False, "ticker": {"chg": 0.4},
      "auto1": {"ok": False}}
rC["timing"] = ntfy.entry_timing(rC, SCEN[17]["cs"])
rC["gonow"] = rC["timing"]["gonow"]
FAKE = [rA, rB, rC]

ok("C-0 가짜 결과 준비 — BTC 둘 다 · XRP 1H만 · DOGE 없음",
   rA["alertable"] and rA["gonow"] and (not rB["alertable"]) and rB["gonow"] and not rC["gonow"]
   and not rC["alertable"])

sent_log = []


def fake_send(title, body, **kw):
    sent_log.append(title)
    return {"status": 200, "body": "ok"}


def run_main(path, extra=None):
    """main() 콘솔 출력은 테스트 결과만 보이게 삼킵니다."""
    with contextlib.redirect_stdout(io.StringIO()):
        return ntfy.main(["--state", path, "--quiet"] + list(extra or []))


ntfy.scan = lambda feed, verbose=True: FAKE
ntfy.scan_orders = lambda feed, verbose=True: {"ok": False, "supported": False, "orders": [],
                                               "alerts": [], "errors": [], "why": "테스트"}
ntfy.send_ntfy = fake_send

# 2027-01-01 성훈님 지시: «타점도달은 끄고 지금진입가능만 받자»
#   기본 실행에서는 3/3 «타점 도달» 푸시를 보내지 않고, 1H 마감 «✅ 지금 진입 가능»만 보냅니다.
tmpdir = tempfile.mkdtemp()
state_path = os.path.join(tmpdir, "state.json")
code1 = run_main(state_path)
run1 = list(sent_log)
ok("C-1 첫 실행(기본) — 타점 도달은 끄고 1H 마감 2건만 발송",
   code1 == 0 and "[1H 마감] BTC 숏 지금 진입 가능" in run1
   and "[1H 마감] XRP 롱 지금 진입 가능" in run1 and len(run1) == 2
   and not any("3/3" in t for t in run1), run1)
_keys1 = json.load(open(state_path, encoding='utf-8'))["alerts"]
ok("C-2 첫 실행 — gonow 쿨다운 키만 저장(타점 도달 키 없음)",
   "gonow:BTCUSDT:short" in _keys1 and "gonow:XRPUSDT:long" in _keys1
   and "BTCUSDT:short" not in _keys1, sorted(_keys1))

sent_log.clear()
run_main(state_path)
ok("C-3 두 번째 실행(60분 쿨다운) — 아무것도 안 옴", sent_log == [], sent_log)

# 「1H 마감」 BTC 쿨다운만 지운다 — BTC 1H 마감만다시 오고 XRP 는 그대로 대기
st = json.load(open(state_path, encoding='utf-8'))
del st["alerts"]["gonow:BTCUSDT:short"]
json.dump(st, open(state_path, "w", encoding="utf-8"), ensure_ascii=False)
sent_log.clear()
run_main(state_path)
ok("C-4 1H 마감 BTC 쿨다운만 해제 — BTC 1H 마감 1건만 다시 옴(타점 도달·XRP 없음)",
   sent_log == ["[1H 마감] BTC 숏 지금 진입 가능"], sent_log)

# 이번엔 XRP 쿨다운만 지운다
st = json.load(open(state_path, encoding='utf-8'))
del st["alerts"]["gonow:XRPUSDT:long"]
json.dump(st, open(state_path, "w", encoding="utf-8"), ensure_ascii=False)
sent_log.clear()
run_main(state_path)
ok("C-5 1H 마감 XRP 쿨다운만 해제 — XRP 1H 마감 1건만", sent_log == ["[1H 마감] XRP 롱 지금 진입 가능"], sent_log)

# --include-touch — 예전처럼 «타점 도달»까지 함께 (타점 · 1H 마감 쿨다운 키 분리)
state_touch = os.path.join(tmpdir, "state_touch.json")
sent_log.clear()
code6 = run_main(state_touch, ["--include-touch"])
run6 = list(sent_log)
ok("C-6 --include-touch 첫 실행 — 타점 도달 + 1H 마감이 각각 발송(3건)",
   code6 == 0 and any(t.startswith("BTC") and "3/3" in t for t in run6)
   and "[1H 마감] BTC 숏 지금 진입 가능" in run6
   and "[1H 마감] XRP 롱 지금 진입 가능" in run6 and len(run6) == 3, run6)
ok("C-7 --include-touch — 쿨다운 키가 분리돼 저장됨(타점 · gonow)",
   all(k in json.load(open(state_touch, encoding='utf-8'))["alerts"]
       for k in ("BTCUSDT:short", "gonow:BTCUSDT:short", "gonow:XRPUSDT:long")))

sent_log.clear()
run_main(state_touch, ["--include-touch"])
ok("C-8 --include-touch 두 번째 실행(60분 쿨다운) — 아무것도 안 옴", sent_log == [], sent_log)

# 「타점 도달」 쿨다운만 지운다 — 타점만 다시 오고 1H 마감은 여전히 쿨다운
st = json.load(open(state_touch, encoding='utf-8'))
del st["alerts"]["BTCUSDT:short"]
json.dump(st, open(state_touch, "w", encoding="utf-8"), ensure_ascii=False)
sent_log.clear()
run_main(state_touch, ["--include-touch"])
ok("C-9 타점 쿨다운만 해제 — 타점만 다시 오고 1H 마감은 그대로 대기",
   len(sent_log) == 1 and "3/3" in sent_log[0] and "[1H 마감]" not in sent_log[0], sent_log)

# 이번엔 「1H 마감」 쿨다운만 지운다 — 타점은 다시 쿨다운
st = json.load(open(state_touch, encoding='utf-8'))
del st["alerts"]["gonow:BTCUSDT:short"]
del st["alerts"]["gonow:XRPUSDT:long"]
json.dump(st, open(state_touch, "w", encoding="utf-8"), ensure_ascii=False)
sent_log.clear()
run_main(state_touch, ["--include-touch"])
ok("C-10 1H 마감 쿨다운만 해제 — 1H 마감만 다시 오고 타점은 그대로 대기",
   len(sent_log) == 2 and all(t.startswith("[1H 마감]") for t in sent_log), sent_log)

# ---------------------------------------------------------------- 출력
passed = sum(1 for _n, p, _e in OUT if p)
for n, p, e in OUT:
    print(("PASS " if p else "FAIL ") + n + ("  → " + e if e else ""))
print("\n%d/%d passed" % (passed, len(OUT)))
raise SystemExit(0 if passed == len(OUT) else 1)
