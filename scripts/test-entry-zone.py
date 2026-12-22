#!/usr/bin/env python3
"""진입 구간(채널) 테스트 — 2026-12-22
   실행: python3 scripts/test-entry-zone.py

   성훈님 요청: 「진입가격을 딱 정해진 점이 아니라 어떤 가격과 가격 사이의 채널 같은 걸로 표현할 수 있을까?」
   고른 방식:
     · 구간은 가설마다 피클이 정한다 — HYP[종목][슬롯].zone = [아래 끝, 위 끝] (없으면 진입가 ±0.2% 띠)
     · 손익비 3:1 규칙은 구간의 «불리한 끝» (롱 = 위 끝, 숏 = 아래 끝)
     · 예약주문은 구간 양 끝에 2번 나눠 건다 (증거금 절반씩)

   A) 도우미 — entryZoneOf(검증) · entryGapPct(가까운 끝까지 거리) · entryBandOf
   B) entryGate — 구간 안 = 도달(여유 0) · 가까운 끝 밖 = 근접 · 먼 끝 밖 = 지남 · 손익비는 불리한 끝
   C) 구간이 없거나 잘못되면 지금과 똑같이 진입가 ±0.2%
   D) 돌파·이탈(br) — 구간 밖 돌파 쪽 1.0%까지 + 1H 종가 확인
   E) 알림(ntfy_alert.py) — 같은 가격에서 도달·거리·문구가 웹앱과 같다 · timing_rr 불리한 끝
   G) 진입 타이밍 박스 ↔ 1H 마감 알림 — 불리한 끝 3:1 로 «✅ 지금 진입»을 막는지 (구간 없으면 그대로)
   H) 자동 1 진입 구간 — 1H ATR 1/4 폭 · 구간 안이면 자리 유지 · 웹앱 autoHypotheses ↔ 알림 auto1_candidate 같음
   F) 화면 연결 — 가설 카드 · 칩 손익비 · 진입 설명 · 차트 띠 · 예약주문 2건 · 피클 안내
"""
import importlib.util
import json
import sys

import quickjs

HTML = open('index.html', encoding='utf-8').read()
README = open('README.md', encoding='utf-8').read()
out = []


def ok(name, cond, extra=''):
    out.append({'name': name, 'pass': bool(cond), 'extra': '' if cond else str(extra)})


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


GATE_MOD = block('const ENTRY_HIT_TOL = ', 'function buildAnalysis(c){', 'entryGate + 진입 구간 도우미')

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function fmtPx(v){ return isNum(v) ? String(Math.round(v * 100) / 100) : '—'; }
function fmtN(v, d){ return isNum(v) ? v.toFixed(d === undefined ? 2 : d) : '—'; }
function symOf(id){ return { id:id, dp:2 }; }
function candleShape(c){
  const bear = c.c < c.o, bull = c.c > c.o;
  return { bear:bear, bull:bull, longUpper:bear, longLower:bull, text: bear ? '음봉·윗꼬리' : bull ? '양봉·아래꼬리' : '도지' };
}
function auto1ConfirmCandle(shp, side){ return !!shp && (side === 'short' ? !!shp.bear : !!shp.bull); }
const state = { sym:'BTCUSDT', mtf:{ '1H':[] }, plans:{} };
const HYP = {};
let __hyps = [], __plans = {};
function hypByKind(kind, sym){ return __hyps.filter(h => h.kind === kind); }
function hypPlanForSym(sym, slot){ return __plans[slot]; }
"""

DRIVER = r"""
globalThis.__set = function(list){
  __hyps = []; __plans = {};
  list.forEach(h => {
    __hyps.push({ slot:h.slot, kind:h.kind, zone:h.zone });
    __plans[h.slot] = { entry:h.entry, stop:h.stop, t1:h.t1, t2:h.t2 };
  });
  return true;
};
globalThis.__gate = function(side, price, lastClose){
  const cs = isNum(lastClose) ? [{ o:lastClose * 1.001, h:lastClose * 1.002, l:lastClose * 0.998, c:lastClose, conf:true, t:1766400000000 }] : [];
  const g = entryGate(side, price, 'BTCUSDT', cs);
  return JSON.stringify({ stage:g.stage, hit:g.hit, arrived:g.arrived, gapPct:g.gapPct, absGap:g.absGap, text:g.text,
    detail:g.detail, place:g.place, zone:g.zone, band:g.band, hitRule:g.hitRule, rrOk:g.rrOk, rrBest:g.rrBest,
    rrWorst:g.rrWorst, rrRuleBest:g.rrRuleBest, rrBasis:g.rrBasis, rrBasisTxt:g.rrBasisTxt, slot:g.slot });
};
globalThis.__zone = function(def, plan){ return JSON.stringify(entryZoneOf(def, plan)); };
globalThis.__gap = function(price, entry, z){ return entryGapPct(price, entry, z); };
globalThis.__band = function(entry, z){ return JSON.stringify(entryBandOf(entry, z)); };
"""

ctx = quickjs.Context()
ctx.eval(PRELUDE)
ctx.eval(GATE_MOD)
ctx.eval(DRIVER)


def js_set(hyps):
    ctx.eval('__set(%s)' % json.dumps(hyps))


def gate(side, price, last=None):
    return json.loads(ctx.eval('__gate(%s, %s, %s)' % (json.dumps(side), json.dumps(price), json.dumps(last))))


def zone(defn, plan=None):
    return json.loads(ctx.eval('__zone(%s, %s)' % (json.dumps(defn), json.dumps(plan))))


# ================================================================== A) 도우미
S = {'kind': 'short', 'entry': 58000, 'zone': [57950, 58120], 'stop': 58650, 't1': 57036.4, 't2': 55250}
L = {'kind': 'long', 'entry': 55250, 'zone': [55100, 55400], 'stop': 54600, 't1': 57036.4, 't2': 58000}
zs = zone(S)
ok('A-1 숏 구간 — 가까운 끝(먼저 닿음)=아래 끝 · 먼 끝=위 끝 · 불리한 끝=아래 끝',
   zs and zs['lo'] == 57950 and zs['hi'] == 58120 and zs['near'] == 57950 and zs['far'] == 58120 and zs['worst'] == 57950, zs)
zl = zone(L)
ok('A-2 롱 구간 — 가까운 끝=위 끝 · 먼 끝=아래 끝 · 불리한 끝=위 끝',
   zl and zl['near'] == 55400 and zl['far'] == 55100 and zl['worst'] == 55400, zl)
ok('A-3 구간 폭(%) = (위−아래)/진입가', zl and abs(zl['widthPct'] - 300 / 55250 * 100) < 1e-9, zl)
ok('A-4 zone 없음 → null (진입가 ±0.2% 띠로)', zone(dict(L, zone=None)) is None)
ok('A-5 아래 끝 ≥ 위 끝 → 쓰지 않음', zone(dict(L, zone=[55400, 55100])) is None and zone(dict(L, zone=[55200, 55200])) is None)
ok('A-6 진입가가 구간 밖 → 쓰지 않음', zone(dict(L, zone=[55300, 55400])) is None)
ok('A-7 손절이 구간에 걸림 → 쓰지 않음 (롱 손절 54,600 이 구간 54,500~55,400 안)', zone(dict(L, zone=[54500, 55400])) is None)
ok('A-8 1차 목표가 구간에 걸림 → 쓰지 않음 (숏 1차 57,036 이 구간 57,000~58,100 안)', zone(dict(S, zone=[57000, 58100])) is None)
ok('A-9 숫자가 아닌 값·길이 틀림 → 쓰지 않음',
   zone(dict(L, zone=['55100', 55400])) is None and zone(dict(L, zone=[55100])) is None and zone(dict(L, zone=[0, 55400])) is None)
ok('A-10 내 수정값 진입가가 구간 밖이면 쓰지 않음 (계획값 기준)',
   zone(L, {'side': 'long', 'entry': 55500, 'stop': 54600, 't1': 57036.4}) is None
   and zone(L, {'side': 'long', 'entry': 55300, 'stop': 54600, 't1': 57036.4}) is not None)
g0 = ctx.eval('__gap(55000, 55250, %s)' % json.dumps(zl))
g1 = ctx.eval('__gap(55300, 55250, %s)' % json.dumps(zl))
g2 = ctx.eval('__gap(55500, 55250, %s)' % json.dumps(zl))
g3 = ctx.eval('__gap(55500, 55250, null)')
ok('A-11 거리 — 구간 아래는 아래 끝 기준(−) · 안은 0 · 위는 위 끝 기준(+) · 구간 없으면 진입가 기준',
   abs(g0 - (55000 - 55100) / 55100 * 100) < 1e-9 and g1 == 0 and abs(g2 - (55500 - 55400) / 55400 * 100) < 1e-9
   and abs(g3 - (55500 - 55250) / 55250 * 100) < 1e-9, (g0, g1, g2, g3))
bd = json.loads(ctx.eval('__band(55250, null)'))
ok('A-12 구간이 없으면 차트·카드 띠 = 진입가 ±0.2%',
   bd and abs(bd['lo'] - 55250 * 0.998) < 1e-6 and abs(bd['hi'] - 55250 * 1.002) < 1e-6 and bd['src'] == 'band', bd)

# ================================================================== B) entryGate — 숏 구간
js_set([dict(S, slot='h1')])
g = gate('short', 58000)
ok('B-1 숏 — 구간 안(진입가) → 도달 · 문구 «진입 구간 … 안 — 도달»',
   g['stage'] == 'hit' and g['hit'] and g['gapPct'] == 0 and '진입 구간 57950.00~58120.00 안 — 도달' in g['text'], g)
g = gate('short', 57960)
ok('B-2 숏 — 아래 끝 바로 위(57,960)도 구간 안이라 도달', g['stage'] == 'hit', g)
g = gate('short', 57890)
ok('B-3 숏 — 진입가 −0.19%(예전 ±0.2%면 도달)인데 아래 끝 밖 → 근접 (구간에는 여유를 더하지 않음)',
   g['stage'] == 'near' and not g['hit'] and abs(g['gapPct'] - (57890 - 57950) / 57950 * 100) < 1e-9, g)
g = gate('short', 58200)
ok('B-4 숏 — 위 끝(먼 끝)을 넘으면 지남 (지정가 금지)', g['stage'] == 'passed' and '진입 구간' in g['text'] and '지정가 금지' in g['text'], g)
g = gate('short', 57200)
ok('B-5 숏 — 아래 끝까지 1.29% → 접근중 · 거리도 구간 끝 기준', g['stage'] == 'approach' and abs(g['absGap'] - (57950 - 57200) / 57950 * 100) < 1e-9, g)
g = gate('short', 58050)
ok('B-6 숏 — 손익비 3:1 은 불리한 끝(아래 끝 57,950) 기준',
   g['rrBasis'] == 'worst' and abs(g['rrWorst'] - (57950 - 55250) / (58650 - 57950)) < 1e-9
   and g['rrRuleBest'] == g['rrWorst'] and g['rrOk'] and '구간 불리한 끝 57950.00 기준' in g['rrBasisTxt'], g)
ok('B-7 숏 — 현재가 기준 손익비(rrBest)는 따로 그대로 남김', abs(g['rrBest'] - (58050 - 55250) / (58650 - 58050)) < 1e-9, g)
ok('B-8 자세히 문구에 구간과 손익비 기준이 함께', '진입 구간 57950.00~58120.00' in g['detail'] and '구간 불리한 끝' in g['detail'], g['detail'])

# 현재가로는 3:1이 넘지만 구간의 불리한 끝에서는 못 넘는 경우 — 규칙은 불리한 끝
js_set([{'slot': 'h1', 'kind': 'short', 'entry': 58000, 'zone': [57700, 58100], 'stop': 58300, 't1': 57500, 't2': 56900}])
g = gate('short', 58050)
ok('B-9 현재가 기준 4.6:1이어도 불리한 끝(57,700) 1.33:1 → 3:1 미달(rrOk=false)',
   g['stage'] == 'hit' and g['rrBest'] > 3 and abs(g['rrWorst'] - 800 / 600) < 1e-9 and g['rrOk'] is False, g)

# ================================================================== B) entryGate — 롱 구간
js_set([dict(L, slot='h2')])
g = gate('long', 55300)
ok('B-10 롱 — 구간 안 → 도달', g['stage'] == 'hit' and g['slot'] == 'h2', g)
g = gate('long', 55500)
ok('B-11 롱 — 위 끝(가까운 끝) 위 → 근접 · 눌림 대기', g['stage'] == 'near' and '눌림 대기' in g['text'], g)
g = gate('long', 55000)
ok('B-12 롱 — 아래 끝(먼 끝) 밑 → 지남', g['stage'] == 'passed', g)
g = gate('long', 54500)
ok('B-13 롱 — 손절 밑 → 무효 (구간보다 손절 판정이 먼저)', g['stage'] == 'void', g)
g = gate('long', 55200)
ok('B-14 롱 — 손익비 불리한 끝 = 위 끝 55,400',
   abs(g['rrWorst'] - (58000 - 55400) / (55400 - 54600)) < 1e-9 and g['rrBasis'] == 'worst', g)

# ================================================================== C) 구간 없음·잘못된 구간 = 지금과 같음
js_set([dict(S, slot='h1', zone=None)])
g = gate('short', 57890)
ok('C-1 구간 없음 — 진입가 −0.19% → 도달 (±0.2% 띠)', g['stage'] == 'hit' and g['zone'] is None and '진입가 58000.00 도달' in g['text'], g)
g = gate('short', 57880)
ok('C-2 구간 없음 — 진입가 −0.21% → 근접', g['stage'] == 'near', g)
ok('C-3 구간 없음 — 손익비는 현재가 기준 그대로', g['rrBasis'] == 'now' and g['rrRuleBest'] == g['rrBest'] and g['rrBasisTxt'] == '현재가 기준', g)
ok('C-4 구간 없음 — 도달 기준 문구 «진입가 ±0.2% 안»', g['hitRule'] == '진입가 ±0.2% 안', g['hitRule'])
js_set([dict(L, slot='h2', zone=[55300, 55400])])        # 진입가 55,250 이 구간 밖 → 무시
g = gate('long', 55150)
ok('C-5 잘못된 구간(진입가 밖)은 무시 — 진입가 −0.18% 는 ±0.2% 띠로 도달', g['stage'] == 'hit' and g['zone'] is None, g)

# ================================================================== D) 돌파·이탈(br)
BR = {'slot': 'br', 'kind': 'short', 'entry': 42150, 'zone': [42050, 42150], 'stop': 42410, 't1': 41540, 't2': 40760}
js_set([BR])
g = gate('short', 41800, 41900)
ok('D-1 이탈 숏 — 아래 끝 밖 0.59%(1.0% 안) + 1H 종가가 진입선 아래 → 도달',
   g['stage'] == 'hit' and abs(g['gapPct'] - (41800 - 42050) / 42050 * 100) < 1e-9, g)
g = gate('short', 41800, 42200)
ok('D-2 이탈 숏 — 1H 종가가 아직 진입선 위 → 종가 확인 대기', g['stage'] == 'confirm' and '진입선 42150.00' in g['text'], g)
g = gate('short', 42100, 42000)
ok('D-3 이탈 숏 — 구간 안 + 종가 확인 → 도달', g['stage'] == 'hit', g)
g = gate('short', 41600, 41700)
ok('D-4 이탈 숏 — 아래 끝 밖 1.07%(1.0% 넘음) → 도달 아님', not g['arrived'] and g['stage'] != 'hit', g)

# ================================================================== E) 알림 스크립트 — 같은 규칙
spec = importlib.util.spec_from_file_location('ntfy_alert', 'scripts/ntfy_alert.py')
nt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nt)


def py_set(hyps):
    nt.HYP_DATA['HYP']['BTCUSDT'] = {h['slot']: dict(h, id=h['slot'], title='테스트 ' + h['slot'], tag='메인') for h in hyps}


def py_gate(side, price, last=None):
    cs = {'1H': [{'o': last * 1.001, 'h': last * 1.002, 'l': last * 0.998, 'c': last, 'conf': True, 't': 1766400000000}]} if last else {}
    return nt.entry_gate(side, price, 'BTCUSDT', cs)


ok('E-1 파이썬 entry_zone_of — 웹앱과 같은 검증',
   nt.entry_zone_of(S) is not None and nt.entry_zone_of(dict(S, zone=[58100, 58200])) is None
   and nt.entry_zone_of(dict(L, zone=[54500, 55400])) is None and nt.entry_zone_of(dict(L, zone=None)) is None
   and nt.entry_zone_of(L)['worst'] == 55400 and nt.entry_zone_of(S)['worst'] == 57950)
cases = [
    ([dict(S, slot='h1')], 'short', [58000, 57960, 57950, 57890, 58120, 58200, 57200, 56900, 55000], None),
    ([dict(L, slot='h2')], 'long', [55300, 55400, 55100, 55500, 55000, 57000, 54700], None),
    ([dict(S, slot='h1', zone=None)], 'short', [58000, 57890, 57880, 58100, 56500], None),
    ([BR], 'short', [41800, 42100, 41600, 42300], 41900),
    ([BR], 'short', [41800], 42200),
]
diff = []
for hyps, side, prices, last in cases:
    js_set(hyps)
    py_set(hyps)
    for pr in prices:
        a, b = gate(side, pr, last), py_gate(side, pr, last)
        same = (a['arrived'] == b['arrived'] and a['hit'] == b['hit']
                and abs((a['gapPct'] or 0) - (b['gapPct'] or 0)) < 1e-9
                and (a['stage'] == b['stage'] or (a['stage'] in ('passed', 'stretch') and b['stage'] in ('near', 'approach', 'far')))
                and (('진입 구간' in a['text']) == ('진입 구간' in b['text'])))
        if not same:
            diff.append('%s %s → JS %s/%s · PY %s/%s' % (side, pr, a['stage'], a['text'], b['stage'], b['text']))
ok('E-2 같은 가격 %d곳에서 도달·거리·구간 문구가 웹앱과 알림이 같다' % sum(len(c[2]) for c in cases), not diff, diff[:4])
py_set([dict(S, slot='h1')])
pg = py_gate('short', 58000)
ok('E-3 알림 문구 — «진입 구간 57,950.0~58,120.0 안 — 도달» 모양', pg['stage'] == 'hit' and '진입 구간' in pg['text'] and '안 — 도달' in pg['text'], pg)
py_set([{'slot': 'h1', 'kind': 'short', 'entry': 58000, 'zone': [57700, 58100], 'stop': 58300, 't1': 57500, 't2': 56900},
        dict(L, slot='h2')])
rr = nt.timing_rr('BTCUSDT', 'short', 'short', 58050)
ok('E-4 timing_rr — 구간이면 불리한 끝 손익비(wBest)를 따로 계산 (1차 0.83 · 2차 1.33)',
   rr and rr.get('zone') and abs(rr['w2'] - 800 / 600) < 1e-9 and abs(rr['wBest'] - 800 / 600) < 1e-9 and rr['best'] > 3, rr)
src = open('scripts/ntfy_alert.py', encoding='utf-8').read()
ok('E-5 1H 마감 «지금 진입» 알림도 구간이면 불리한 끝 3:1로 막는다',
   'rr_blocked = bool(rr and ((rr["wBest"] < 3) if rr_zone else (rr["best"] < 3)))' in src)
ok('E-6 3/3 알림 본문 — 진입 구간 줄 · 손익비(불리한 끝) · «구간 안에 들어와야 타점»',
   'f"진입 구간 {p(hz[\'lo\'])}~{p(hz[\'hi\'])}"' in src and '"구간 안에 들어와야 타점"' in src and '("(불리한 끝)" if hz else "")' in src)
ok('E-7 근접 판정(hyp_zone_match)도 구간 끝 기준', 'gap_pct = entry_gap_pct(price, entry, entry_zone_of(hy))' in src)
# 예약주문 2건(구간 양 끝) — «관점» 알림은 한 번으로 묶고, 지정가 도달은 주문마다
class _Feed:
    def __init__(self, price):
        self.price = price

    def ticker(self, sym):
        return {"last": self.price, "open24h": self.price, "high24h": self.price, "low24h": self.price, "chg": 0.0, "ts": 0}

    def candles(self, sym, bar, limit=200):
        cs = []
        for i in range(200):
            c = self.price * (1.06 - 0.06 * (i + 1) / 200)
            cs.append({"t": 1700000000000 + i * 3600000, "o": c, "h": c * 1.001, "l": c * 0.999, "c": c, "v": 1.0, "conf": True})
        return cs


legs = [{"id": "odz1", "sym": "NEARUSDT", "side": "long", "kind": "entry", "price": 2.92, "margin": 25, "lev": 5,
         "stop": 2.85, "status": "pending", "at": 1, "note": "진입 구간 1/2 가까운 끝"},
        {"id": "odz2", "sym": "NEARUSDT", "side": "long", "kind": "entry", "price": 2.90, "margin": 25, "lev": 5,
         "stop": 2.85, "status": "pending", "at": 1, "note": "진입 구간 2/2 먼 끝"}]
sr = nt.scan_orders(_Feed(2.856), verbose=False, orders=legs)
conds = [(a["orderId"], a["cond"]) for a in sr["alerts"]]
nonreach = [a for a in sr["alerts"] if a["cond"] != "reach"]
ok('E-8 구간 양 끝 예약주문 2건이 같이 손절선에 가까워지면 알림은 1번 (다른 주문은 본문에 한 줄)',
   len(nonreach) == 1 and nonreach[0].get("twins") == ["odz2"] and "2.90" in nonreach[0]["body"] and "알림 1회로 묶음" in nonreach[0]["body"], conds)
m = nt.merge_twin_order_alerts([
    {"sym": "X", "side": "short", "source": "manual", "kind": "entry", "cond": "reach", "orderId": "a", "limit": 1.0, "body": ""},
    {"sym": "X", "side": "short", "source": "manual", "kind": "entry", "cond": "reach", "orderId": "b", "limit": 1.1, "body": ""},
    {"sym": "X", "side": "short", "source": "manual", "kind": "add", "cond": "near", "orderId": "c", "limit": 1.2, "body": ""},
    {"sym": "X", "side": "short", "source": "manual", "kind": "entry", "cond": "near", "orderId": "d", "limit": 1.3, "body": ""}])
ok('E-9 지정가 도달은 주문마다 따로 · 종류(물타기/진입)가 다르면 묶지 않음', [a["orderId"] for a in m] == ["a", "b", "c", "d"], [a["orderId"] for a in m])

# ================================================================== G) 진입 타이밍(✅ 지금 진입) — 웹앱 ↔ 알림, 불리한 끝 3:1
# 가설은 점검마다 바뀌므로 실제 HYP 대신 고정된 가짜 가설로 두 쪽을 똑같이 돌립니다.
TIMING_MOD = block('function nextHourInfo(){', '/* ------------------------- render: live / chips / legend', 'entryTiming')
ZONE_FN = block('/* ── 진입 구간(채널) — 2026-12-22', '/* 같은 방향 가설 중', '진입 구간 도우미')
TOL_LINE = [l for l in HTML.split('\n') if l.startswith('const ENTRY_HIT_TOL = ')][0]
ZD = {'stop': 46150, 'brkup': 46150, 'brkupTop': 48730, 'ext': 50400, 'short': 45727, 'shortTop': 46000.0,
      'mid': 44639, 'long': 44385, 'warnL': 43470, 'brk1': 42150, 'shortLabel': '숏 구간', 'midLabel': '대기', 'longLabel': '롱 구간'}
H1 = {'id': 'h1', 'cls': 'short', 'kind': 'short', 'title': '가설 1 · 테스트 숏', 'tag': '메인',
      'entry': 45727, 'zone': [45400, 45800], 'stop': 46150, 't1': 44639, 't2': 43810, 'why': ''}
H2 = {'id': 'h2', 'cls': 'long', 'kind': 'long', 'title': '가설 2 · 테스트 롱', 'tag': '서브',
      'entry': 44385, 'stop': 43470, 't1': 44860, 't2': 47390, 'why': ''}
H3 = {'id': 'br', 'cls': 'short', 'kind': 'short', 'title': '가설 3 · 테스트 이탈', 'tag': '추세',
      'entry': 42150, 'stop': 42410, 't1': 41540, 't2': 40760, 'why': ''}
T_PRE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function symOf(id){ return { id:id, dp:1 }; }
function fmtN(n, d){
  if (!isNum(n)) return '—';
  const s = Math.abs(n).toFixed(d === undefined ? 2 : d), dot = s.indexOf('.');
  const ip = dot < 0 ? s : s.slice(0, dot), fp = dot < 0 ? '' : s.slice(dot + 1);
  return (n < 0 ? '-' : '') + ip.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (fp ? '.' + fp : '');
}
function fmtPct(n, d){ return isNum(n) ? (n > 0 ? '+' : '') + n.toFixed(d === undefined ? 2 : d) + '%' : '—'; }
function kst(ts){ const d = new Date(ts + 9 * 3600 * 1000); const p = v => (v < 10 ? '0' : '') + v; return p(d.getUTCHours()) + ':' + p(d.getUTCMinutes()); }
"""
tctx = quickjs.Context()
tctx.eval(T_PRE)
tctx.eval('const ZONE_DEF = %s; const HYP = %s;' % (json.dumps({'BTCUSDT': ZD}), json.dumps({'BTCUSDT': {'h1': H1, 'h2': H2, 'br': H3}})))
tctx.eval(TOL_LINE)
tctx.eval(ZONE_FN)
tctx.eval(TIMING_MOD)
tctx.eval(r"""globalThis.__timing = function(a, cs){ const t = entryTiming(a, cs || []);
  return JSON.stringify({ state:t.state, branch:t.branch, label:t.label, need:t.need, rrNow:t.rrNow || '', rrOk:t.rrOk }); };
globalThis.__noZone = function(){ delete HYP.BTCUSDT.h1.zone; return true; };""")
_saved = (nt.HYP_DATA['ZONE_DEF'].get('BTCUSDT'), nt.HYP_DATA['HYP'].get('BTCUSDT'))
nt.HYP_DATA['ZONE_DEF']['BTCUSDT'] = ZD
nt.HYP_DATA['HYP']['BTCUSDT'] = {'h1': dict(H1), 'h2': dict(H2), 'br': dict(H3)}
T0 = 1766386800000
a_short = {'sym': 'BTCUSDT', 'price': 45760, 'side': 'short', 'nSide': 3, 'best': 3, 'nS': 3, 'nL': 0,
           'zone': {'code': 'short', 'text': ''}, 'zoneHit': True,
           'gate': {'ok': True, 'stage': 'hit', 'hit': True, 'entry': 45727, 'absGap': 0, 'gapPct': 0, 'text': '', 'label': '도달'},
           'nwRef': None, 'trendRef': None}
cs_bear = [{'o': 45900, 'h': 45950, 'l': 45700, 'c': 45750, 'conf': True, 't': T0, 'v': 1.0}]
js_t = json.loads(tctx.eval('__timing(%s, %s)' % (json.dumps(a_short), json.dumps(cs_bear))))
py_t = nt.entry_timing(a_short, cs_bear)
ok('G-1 구간 [45,400~45,800] — 현재가 45,760 기준 5:1 이어도 불리한 끝(45,400) 2.1:1 → 웹앱 «📉 손익비 미달»',
   js_t['state'] == 'wait' and js_t['label'].startswith('📉 손익비 미달 — 구간 불리한 끝 45,400.0 기준') and js_t['rrOk'] is False, js_t)
ok('G-2 알림도 같은 판정 (wait · 같은 문구)', py_t['state'] == 'wait' and py_t['label'] == js_t['label'], (py_t['label'], js_t['label']))
ok('G-3 웹앱 손익비 줄 — 불리한 끝 기준 + 현재가 기준 참고', '구간 불리한 끝 45,400.0 기준 손익비' in js_t['rrNow'] and '현재가 45,760.0에서는' in js_t['rrNow'], js_t['rrNow'])
ok('G-4 미달 안내 — «이 구간으로는 진입하지 않고 다음 가설»', '다음 가설' in js_t['need'], js_t['need'])
tctx.eval('__noZone()')
del nt.HYP_DATA['HYP']['BTCUSDT']['h1']['zone']
js_n = json.loads(tctx.eval('__timing(%s, %s)' % (json.dumps(a_short), json.dumps(cs_bear))))
py_n = nt.entry_timing(a_short, cs_bear)
ok('G-5 구간이 없으면 지금처럼 현재가 기준 5:1 → ✅ 지금 진입 (웹앱·알림 같음)',
   js_n['state'] == 'go' and py_n['state'] == 'go' and js_n['label'] == py_n['label'], (js_n, py_n['state']))
nt.HYP_DATA['ZONE_DEF']['BTCUSDT'], nt.HYP_DATA['HYP']['BTCUSDT'] = _saved

# ================================================================== H) 자동 1 진입 구간 — 웹앱 autoHypotheses ↔ 알림 auto1_candidate
# 같은 4H·1H 캔들, 같은 현재가에서 되돌림 자리·진입 구간·거리가 같아야 합니다 (가짜 캔들로 결정적으로).
CALC_MOD = block('function calcATR(cs, period){', '/* ------------------- 도달 예상 시간', 'calcATR')
MONO_MOD = block('function extractMonowaves(cs, atr){', '/* 현재 선택 종목·차트 타임프레임 기준 모노웨이브', 'extractMonowaves')
AUTO_MOD = block('/* 자동 1 진입 구간(채널) — 2026-12-22', '/* ------------------------- 자동 1 판정 — 수작업 판정 카드와 같은 3중 점검', 'autoHypotheses')


def _mk4h():
    """평평 → 하락(110→100) → 상승(100→120, m1) → 되돌림(120→112) — 4H 140봉"""
    path = [110.0] * 60
    path += [110 - 10 * (i + 1) / 16 for i in range(16)]
    path += [100 + 20 * (i + 1) / 24 for i in range(24)]
    path += [120 - 8 * (i + 1) / 40 for i in range(40)]
    cs, prev = [], path[0]
    for i, c in enumerate(path):
        o = prev
        cs.append({'t': 1765000000000 + i * 4 * 3600000, 'o': o, 'c': c, 'h': max(o, c) + 0.3, 'l': min(o, c) - 0.3, 'v': 1.0, 'conf': True})
        prev = c
    cs[-1]['conf'] = False
    return cs


def _mk1h(n=200, rng=0.8):
    cs = []
    for i in range(n):
        base = 112 + (0.2 if i % 2 else -0.2)
        cs.append({'t': 1765400000000 + i * 3600000, 'o': base, 'c': base + 0.1, 'h': base + rng / 2, 'l': base - rng / 2, 'v': 1.0, 'conf': i < n - 1})
    return cs


C4, C1 = _mk4h(), _mk1h()
actx = quickjs.Context()
actx.eval(T_PRE)
actx.eval("""function clamp(v, a, b){ return Math.max(a, Math.min(b, v)); }
function fmtPx(n){ return isNum(n) ? n.toFixed(2) : '—'; }
const state = { sym:'BTCUSDT', ana:null };""")
actx.eval(TOL_LINE)
actx.eval(ZONE_FN)
actx.eval(CALC_MOD)
actx.eval(MONO_MOD)
actx.eval('function currentPrice(c){ return c.ticker.last; }')
actx.eval(AUTO_MOD)
actx.eval(r"""globalThis.__a1 = function(c4, c1, price){
  const r = autoHypotheses({ sym:'BTCUSDT', mtf:{ '4H':c4, '1H':c1 }, ticker:{ last:price } });
  if (!r.ok) return JSON.stringify({ ok:false, why:r.why });
  const h = r.list[0];
  const z = entryZoneOf(h, null);
  return JSON.stringify({ ok:true, r:h.r, entry:h.entry, stop:h.stop, zone:h.zone, atr1h:h.atr1h, gap:entryGapPct(price, h.entry, z),
                          m1:{ s:r.m1.startPrice, e:r.m1.endPrice } });
};""")


def js_a1(price, c1=None):
    return json.loads(actx.eval('__a1(%s, %s, %s)' % (json.dumps(C4), json.dumps(C1 if c1 is None else c1), json.dumps(price))))


base = js_a1(115.0)
ok('H-0 가짜 캔들에서 자동 1 후보가 나온다 (m1 상승 · 롱)', base.get('ok') and base['m1']['e'] > base['m1']['s'], base)
m_s, m_e = base['m1']['s'], base['m1']['e']
lv = lambda r: m_e - (m_e - m_s) * r
L5, L6 = lv(0.5), lv(0.618)
W = 0.25 * base['atr1h']
prices = {'0.5 위(접근)': L5 + 1.0, '0.5 구간 안': L5 + W * 0.3, '0.5 구간 아래(지남)': L5 - W * 1.5, '0.618 구간 안': L6 - W * 0.2}
bad = []
for nm, pr in prices.items():
    a, b = js_a1(pr), nt.auto1_candidate('BTCUSDT', pr, {'4H': C4, '1H': C1})
    same = (a['r'] == b['r'] and abs(a['entry'] - b['entry']) < 1e-9 and (a['zone'] is None) == (b['zone'] is None)
            and (a['zone'] is None or (abs(a['zone'][0] - b['zone'][0]) < 1e-9 and abs(a['zone'][1] - b['zone'][1]) < 1e-9))
            and abs((a['gap'] or 0) - (b['gapPct'] or 0)) < 1e-9)
    if not same:
        bad.append((nm, a, {k: b.get(k) for k in ('r', 'entry', 'zone', 'gapPct')}))
ok('H-1 같은 캔들·가격 4곳에서 되돌림 자리·진입 구간·거리가 웹앱과 알림이 같다', not bad, bad[:2])
a_in = js_a1(prices['0.5 구간 안'])
ok('H-2 0.5 자리 구간 안 → 그 자리를 유지(r=0.5) · 거리 0 (예전엔 0.15ATR 앞에서 0.618로 바뀜)',
   a_in['r'] == 0.5 and a_in['gap'] == 0 and a_in['zone'] and abs((a_in['zone'][1] - a_in['zone'][0]) / 2 - W) < 1e-9, a_in)
a_pass = js_a1(prices['0.5 구간 아래(지남)'])
ok('H-3 0.5 구간의 먼 끝을 지나면 다음 되돌림(0.618)으로', a_pass['r'] == 0.618, a_pass)
ok('H-4 구간 반폭 = 1H ATR × 0.25 (진입가 0.1~0.4% 안)', 0.001 * L5 <= W <= 0.004 * L5 and abs(a_in['atr1h'] - base['atr1h']) < 1e-12, (W, base['atr1h']))
few = [dict(c, conf=False) for c in C1]                    # 1H 확정봉 0개 → 구간 없이 예전 방식
a_old, b_old = js_a1(prices['0.5 구간 안'], few), nt.auto1_candidate('BTCUSDT', prices['0.5 구간 안'], {'4H': C4, '1H': few})
ok('H-5 1H 확정봉이 모자라면 구간 없이 예전처럼(0.15ATR 앞에서 0.618) — 웹앱·알림 같음',
   a_old['zone'] is None and b_old['zone'] is None and a_old['r'] == b_old['r'] == 0.618, (a_old['r'], b_old['r']))
wide = _mk1h(rng=40.0)                                   # ATR 이 아주 크면 상한 0.4%
ok('H-6 반폭 상한 0.4% · 하한 0.1%',
   abs((js_a1(prices['0.5 구간 안'], wide)['zone'][1] - js_a1(prices['0.5 구간 안'], wide)['zone'][0]) / 2 - 0.004 * L5) < 1e-6
   and abs(nt.auto1_zone_half(100.0, 0.01) - 0.1) < 1e-12, '')
pb = nt.auto1_candidate('BTCUSDT', prices['0.5 구간 안'], {'4H': C4, '1H': C1})
body = nt.auto1_body(dict(pb, refs={}), {'code': 'BTC', 'name': '비트코인', 'dp': 1}, None, {})
ok('H-7 자동 1 알림 본문 — «진입 구간 … — 구간 안» · 손익비 불리한 끝 기준',
   '진입 구간 ' in body and '— 구간 안' in body and '불리한 끝' in body, body.split('\n')[3:5])

# ================================================================== F) 화면 연결 (index.html 정적 확인)
ok('F-1 가설 카드 — 진입 구간 칸(구간·기준가·폭) · «구간까지/구간 안» · 손익비 불리한 끝 기준',
   "'<div class=\"scn-cell\"><label>진입 구간</label><b>'" in HTML and "'구간까지'" in HTML and '구간 안</b>' in HTML
   and 'calcPlan(zoneRrPlan(p, zn))' in HTML and "'<span class=\"zn-rr\">불리한 끝 '" in HTML)
ok('F-2 가설 카드 — 구간이 없으면 «도달 ±0.2% · 띠» 한 줄', "'<div class=\"zn-sub\">도달 ±' + ENTRY_HIT_TOL + '% · '" in HTML)
ok('F-3 칩 손익비(후보) — 구간이면 불리한 끝 기준', 'zn = pl0 ? hypZoneFor(sym, p.slot, pl0) : null;' in HTML and 'const pl = zoneRrPlan(pl0, zn);' in HTML)
ok('F-4 진입 설명 — 카드·판정 카드 모두 zone 을 넘김',
   'entryGuideHtml(def, p, price, { dense:true, brk: slot === \'br\', zone: zn,' in HTML
   and 'zone: entryZoneOf(gHyp, gPlan),' in HTML and 'egRiskRows(p, { brk: !!opt.brk, dense: dense, zone: zn })' in HTML)
ok('F-5 진입 설명 — 지정가 안내가 «구간 양 끝 … 절반씩 나눠»',
   "'지정가를 구간 양 끝 ' + f(zn.near) + '·' + f(zn.far) + '에 절반씩 나눠 걸어 두면'" in HTML)
ok('F-6 진입 방식 배지 — 구간 안 = 진입 자리', "const zn = (h && isNum(entry)) ? entryZoneOf(h, { side:kind, entry:entry, stop:pl.stop, t1:pl.t1 }) : null;" in HTML)
ok('F-7 차트 — 가설선 켜면 구간(없으면 ±0.2% 띠)을 칠함 · 미니 차트도',
   'const bb = entryBandOf(bound.plan.entry, bz);' in HTML and 'class="mini-zone"' in HTML)
ok('F-8 타이밍 박스 — 3:1 미달 판정이 불리한 끝(wBest) 기준',
   'const rrBlocked = () => !!(rr && (rr.zone ? rr.wBest < 3 : rr.best < 3));' in HTML)
ok('F-9 예약주문 — 구간이면 «양 끝 2번 나눠 걸기»(기본 켬) · 증거금 절반씩 · br 은 나누지 않음',
   'id="shSplit" checked' in HTML and "const half = Math.round(mg / 2 * 100) / 100;" in HTML
   and "const defNow = (slotNow === 'h1' || slotNow === 'h2') ? hypOf(slotNow) : null;" in HTML
   and "'진입 구간 ' + L.n + '/2 ' + L.kr" in HTML)
ok('F-10 판정 제목·쉬운 설명·완전 진입 조건 줄이 gate.place / 구간 문구를 씀',
   "+ gate.place + '까지 ' + gTxt" in HTML and "name:'진입 구간 도달'" in HTML and "g.rrBasisTxt + ' 1차 ' + rrOne" in HTML)
ok('F-11 README — 피클용 진입 구간 안내(zone 형식·규칙)', '## 진입 구간(채널)' in README and 'zone:[' in README)

# ------------------------------------------------------------------ 출력
bad = [r for r in out if not r['pass']]
for r in out:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('' if r['pass'] else '  → ' + r['extra'][:400]))
print('\n%d/%d passed' % (len(out) - len(bad), len(out)))
sys.exit(1 if bad else 0)
