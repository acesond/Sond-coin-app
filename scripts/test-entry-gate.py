#!/usr/bin/env python3
"""완전 진입 자리 판정 — ‘타점 도달’이 너무 빨리 뜨던 문제 (2026-12-03 · 이슈 #108)

   실행: python3 scripts/test-entry-gate.py

   요청(성훈님): 「코인에 타점도달이 너무 빨리 뜨는 거 같아 — 완전히 들어갈 자리가 나왔을 때 나타내줘」

   기존(2026-11-26~12-03): 근거 3/3 + 진입가 ±1.0% → 진입가에서 1H ATR의 약 1배 떨어진
   곳에서도 ‘타점 도달’. 방향도 가리지 않아 롱 지지 1% 위, 숏 1% 아래에서도 떴습니다.

   확인하는 것
   A) entryGate — 진입가 ±0.2% 안에 실제로 닿았을 때만 hit (2026-12-22 0.35%→0.2% · 기존 ±1.0% 자리는 ‘근접’)
   B) 계획 유효 — 손절선 이탈(void) · 1차 목표 통과(expired)는 타점 아님
   C) 돌파·이탈 가설(br) — 진입선을 넘어선 쪽 1.0%까지 인정하되 1H 확정 종가가 선 밖에서
      마감해야 hit (아니면 confirm ‘종가 확인 대기’)
   D) 단계 — 근접(±1.0%) · 접근중(±3.0%) · 지나감 · 대기로 나뉘고 문구에 이유가 남는다
   E) 화면 연결 — buildAnalysis가 zoneHit을 entryGate로 정하고, 근거 3/3·미도달이면
      statusOfAnalysis가 주황(2)+‘근접’으로 남기며, 판정 카드에 완전 진입 조건 4줄(renderEvGate)이 붙는다
   F) 알림 스크립트 — scripts/ntfy_alert.py의 entry_gate가 같은 기준(웹앱·알림 동일)
"""
import importlib.util
import re

import quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


GATE_MOD = block('const ENTRY_HIT_TOL = 0.2;', 'function buildAnalysis(c){', 'entryGate')
STATUS_MOD = block('function statusOfAnalysis(a){', "/* 자동 1 판정이 «타점 도달»", 'statusOfAnalysis')

# 계약(구조) 확인 — 고친 자리가 실제로 그 자리에 있는지
assert 'const zoneHit = best >= 3 && !!gate.hit;' in HTML, 'buildAnalysis가 entryGate 결과로 zoneHit을 정하지 않습니다'
assert "const gate = entryGate(side, price, sym, tfs['1H'].cs);" in HTML, 'buildAnalysis가 1H 캔들까지 넘겨 entryGate를 부르지 않습니다'
assert 'zSideM.inZone' not in HTML.split('const zoneHit')[1][:120], 'zoneHit이 아직 ±1.0% 판정(zSideM.inZone)을 씁니다'
assert 'const AUTO1_TOL = ENTRY_HIT_TOL;' in HTML, '자동 1 「자리」 폭이 수작업 도달 폭과 다릅니다'
assert 'function renderEvGate(a){' in HTML and 'id="evGate"' in HTML, '판정 카드에 완전 진입 조건 줄(renderEvGate)이 없습니다'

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
const state = { sym:'BTCUSDT', mtf:{ '1H':[] } };
let __hyps = [], __plans = {};
function hypByKind(kind, sym){ return __hyps.filter(h => h.kind === kind); }
function hypPlanForSym(sym, slot){ return __plans[slot]; }
"""

DRIVER = r"""
globalThis.__run = function(){
  const out = [];
  const ok = (name, cond, extra) => out.push({ name:name, pass:!!cond, extra: extra === undefined ? '' : String(extra) });
  const candle = (c, conf) => ({ o:c[0], h:c[1], l:c[2], c:c[3], conf: conf !== false, t:1764735600000 });
  /* 가설·계획 세팅 — slot 방향과 진입·손절·1차·2차 */
  const setup = (side, slot, entry, stop, t1, t2) => {
    __hyps = [{ slot:slot, kind:side }];
    __plans = {}; __plans[slot] = { entry:entry, stop:stop, t1:t1, t2:t2 };
  };
  const run = (side, price, cs) => entryGate(side, price, 'BTCUSDT', cs || []);

  /* ---------------- A) 숏 리테스트 — 진입가 58,000 · 손절 58,650 · 1차 57,036.4 ---------------- */
  setup('short', 'h1', 58000, 58650, 57036.4, 55250);
  let g = run('short', 58000);
  ok('A-1 진입가에 닿으면 타점 도달', g.stage === 'hit' && g.hit === true, g.stage + ' · ' + g.text);
  g = run('short', 57880);
  ok('A-2 진입가 아래 0.21% — 아직 근접(타점 아님)', g.stage === 'near' && g.hit === false, g.stage + ' · ' + g.text);
  g = run('short', 57890);
  ok('A-3 진입가 아래 0.2% 안(57,890)은 도달', g.stage === 'hit' && g.hit === true, g.stage + ' · ' + g.text);
  g = run('short', 57798);
  ok('A-3b 예전 기준 0.35% 안(57,798)은 이제 근접 — 0.2% 밖', g.stage === 'near' && g.hit === false, g.stage + ' · ' + g.text);
  g = run('short', 57420);
  ok('A-4 기존 ±1.0% 자리(57,420)는 이제 근접 — 너무 빨리 뜨지 않음', g.stage === 'near' && g.hit === false, g.stage);
  g = run('short', 58600);
  /* 2026-12-17 — 숏 진입가(58,000)를 위로 1.03% 지나친 자리. 여기서 지정가 숏을 걸면 바로 체결됩니다 */
  ok('A-5 숏 진입가를 위로 지나치면 지남(passed)', g.stage === 'passed' && g.hit === false, g.stage + ' · ' + g.text);
  setup('short', 'h1', 58000, 58650, 55000, 54000);
  g = run('short', 56960);
  ok('A-5b 숏 진입가 아래 1.79% (반등 대기)는 아직 접근중', g.stage === 'approach', g.stage + ' · ' + g.text);
  setup('long', 'h2', 55250, 54600, 57036.4, 58000);
  g = run('long', 54800);
  ok('A-5c 롱 진입가를 아래로 0.81% 지나치면 지남(passed)', g.stage === 'passed', g.stage + ' · ' + g.text);
  setup('short', 'h1', 58000, 58650, 57036.4, 55250);
  setup('long', 'h2', 100, 90, 130, 150);
  g = run('long', 104);
  ok('A-6 4% 떨어지면 대기', g.stage === 'far', g.stage);
  setup('short', 'h1', 58000, 58650, 57036.4, 55250);
  g = run('short', 58660);
  ok('A-7 숏 손절선 위는 무효', g.stage === 'void' && g.hit === false, g.stage + ' · ' + g.text);
  g = run('short', 57020);
  ok('A-8 1차 목표(57,036.4) 아래면 만료', g.stage === 'expired' && g.hit === false, g.stage + ' · ' + g.text);

  /* ---------------- B) 롱 지지 — 진입가 55,250 · 손절 54,600 ---------------- */
  setup('long', 'h2', 55250, 54600, 57036.4, 58000);
  g = run('long', 55250);
  ok('B-1 롱도 진입가에 닿으면 타점 도달', g.stage === 'hit', g.stage);
  g = run('long', 55800);
  ok('B-2 롱 지지 1% 위(55,800)는 근접 — 예전엔 타점', g.stage === 'near' && g.hit === false, g.stage);
  g = run('long', 54500);
  ok('B-3 롱 손절선 아래는 무효', g.stage === 'void', g.stage);
  g = run('long', 57100);
  ok('B-4 1차 목표 위는 만료', g.stage === 'expired', g.stage);

  /* ---------------- C) 돌파·이탈 가설(br) — 1H 확정 종가 확인 ---------------- */
  setup('short', 'br', 54300, 54850, 52950, 51500);
  g = run('short', 54300, [candle([54400, 54450, 54380, 54420, true])]);   /* 종가가 선 위 */
  ok('C-1 이탈 가설은 진입선에 닿아도 종가 확인 전이면 타점 아님', g.stage === 'confirm' && g.hit === false, g.stage);
  g = run('short', 54300, [candle([54380, 54400, 54250, 54280, true])]);    /* 종가가 선 아래 */
  ok('C-2 1H 종가가 이탈선 아래에서 마감하면 타점', g.stage === 'hit' && g.brkConfirmed === true, g.stage);
  g = run('short', 53900, [candle([54380, 54400, 54250, 54280, true])]);
  ok('C-3 이탈 확인 뒤 0.74% 지나도 종가 확인이면 타점(추격 1%까지)', g.stage === 'hit', g.stage + ' · ' + g.text);
  g = run('short', 53200, [candle([54380, 54400, 54250, 54280, true])]);
  ok('C-4 2% 넘게 지나면 대기', g.stage !== 'hit', g.stage);
  /* 같은 방향에 살아 있는 가설이 있으면 무효 가설 대신 그쪽을 본다 */
  __hyps = [{ slot:'h1', kind:'short' }, { slot:'br', kind:'short' }];
  __plans = { h1:{ entry:58000, stop:58650, t1:57036.4, t2:55250 },
              br:{ entry:54300, stop:54850, t1:52950, t2:51500 } };
  g = run('short', 58000, [candle([57600, 57700, 57400, 57510, true])]);
  ok('C-5 가까운 가설이 무효여도 살아 있는 가설을 쓴다', g.slot === 'h1' && g.stage === 'hit', g.slot + ' · ' + g.stage);

  /* ---------------- D) 문구·단계 ---------------- */
  setup('short', 'h1', 58000, 58650, 57036.4, 55250);
  g = run('short', 57520, [candle([57600, 57700, 57400, 57510, true])]);
  ok('D-1 근접 문구에 이유(거리·대기)가 남는다', g.stage === 'near' && /남|대기|근접/.test(g.text) && /%/.test(g.text), g.text);
  ok('D-2 손익비가 상태에 담긴다(현재가 기준 1·2차)', isNum(g.rr1) || isNum(g.rr2), String(g.rr1) + '/' + String(g.rr2));
  g = run('short', 58000, [candle([57600, 57700, 57400, 57510, true])]);
  ok('D-3 1H 확인봉 방향이 상태에 담긴다', g.confirmOk === true, String(g.confirmOk));
  ok('D-4 무효 문구에 손절선 숫자가 들어간다', /58,?650/.test(run('short', 58660).text), run('short', 58660).text);
  ok('D-5 만료 문구에 1차 목표 숫자가 들어간다', /57,?036/.test(run('short', 57020).text), run('short', 57020).text);

  /* ---------------- E) 칩 상태 — 근거 3/3·미도달은 주황(2) ---------------- */
  const st = (a) => statusOfAnalysis(a);
  const aNear = { nSide:3, nS:3, nL:0, side:'short', price:57520, zoneHit:false, zoneGap:-0.83, zoneEntry:58000,
    zone:{ code:'mid', cls:'neutral' }, gate:{ stage:'near', label:'근접', gapPct:-0.83, entry:58000 } };
  const aHit = { nSide:3, nS:3, nL:0, side:'short', price:58000, zoneHit:true, zoneGap:0, zoneEntry:58000,
    zone:{ code:'short', cls:'short' }, gate:{ stage:'hit', label:'도달', gapPct:0, entry:58000 } };
  const sN = st(aNear), sH = st(aHit);
  ok('E-1 3/3 근접은 주황(2)', sN.level === 2 && /근접/.test(sN.label), sN.label);
  ok('E-2 3/3 도달만 빨강(3)', sH.level === 3 && /타점 도달 3\/3/.test(sH.label), sH.label);
  return out;
};
"""

out = []
ctx = quickjs.Context()
ctx.eval(PRELUDE)
ctx.eval(GATE_MOD)
ctx.eval(STATUS_MOD)
ctx.eval(DRIVER)
res = ctx.eval('JSON.stringify(__run())')
import json
out = json.loads(res)

# ---------------- F) 알림 스크립트(ntfy_alert.py) 같은 기준 ----------------
spec = importlib.util.spec_from_file_location('ntfy_alert', 'scripts/ntfy_alert.py')
ntfy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ntfy)

src = open('scripts/ntfy_alert.py', encoding='utf-8').read()
out.append({'name': 'F-1 ntfy에 entry_gate가 있다', 'pass': 'def entry_gate(' in src, 'extra': ''})
out.append({'name': 'F-2 ntfy가 gate 결과로 zone_hit을 정한다',
            'pass': 'zone_hit = bool(best >= 3 and gate.get("hit"))' in src, 'extra': ''})

# 시세는 배포된 가설에서 계산합니다 (가설은 점검마다 바뀝니다)
_BH = ntfy.HYP_DATA["HYP"]["BTCUSDT"]
_S, _L = _BH["h1"], _BH["h2"]
g1 = ntfy.entry_gate('short', _S["entry"], 'BTCUSDT')
g2 = ntfy.entry_gate('short', _S["entry"] * 0.995, 'BTCUSDT')   # 1% 경계는 부동소수 오차가 있어 0.5% 안쪽으로
g3 = ntfy.entry_gate('long', _L["entry"] * 1.005, 'BTCUSDT')
g4 = ntfy.entry_gate('short', _S["stop"] * 1.002, 'BTCUSDT')
g5 = ntfy.entry_gate('long', _L["t1"] * 1.001, 'BTCUSDT')
out.append({'name': 'F-3 ntfy — 진입가 도달만 hit', 'pass': g1['stage'] == 'hit' and g1['hit'] is True, 'extra': g1['stage']})
out.append({'name': 'F-4 ntfy — 1% 안쪽(0.5%) 떨어진 자리는 근접(예전 타점)', 'pass': g2['stage'] == 'near' and g2['hit'] is False, 'extra': g2['stage']})
out.append({'name': 'F-5 ntfy — 롱 1% 위는 근접', 'pass': g3['stage'] == 'near', 'extra': g3['stage']})
out.append({'name': 'F-6 ntfy — 손절 이탈은 무효', 'pass': g4['stage'] == 'void', 'extra': g4['stage']})
out.append({'name': 'F-7 ntfy — 1차 목표 통과는 만료', 'pass': g5['stage'] == 'expired', 'extra': g5['stage']})

# 예전 ±1.0% ‘타점’ 문구가 판정에 남아 있지 않은지 (자동 1 카드 설명은 자체 문구)
out.append({'name': 'F-8 판정 문구에 «3/3 대기 — 구간 밖»이 남아 있지 않다',
            'pass': '3/3 대기 — 구간 밖' not in HTML, 'extra': ''})

passed = sum(1 for r in out if r['pass'])
for r in out:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print('\n%d/%d passed' % (passed, len(out)))
raise SystemExit(0 if passed == len(out) else 1)
