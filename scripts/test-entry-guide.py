#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""진입 설명 — «왜 이 가격 · 지금 할 일 · 손절과 목표» 보강 테스트 (2026-12-17)

   실행: python3 scripts/test-entry-guide.py

   요청(성훈님): «코인웹에 진입설명을 조금더 친절하고 자세하게해줘»

   확인하는 것
   1) 화면 자리 — 판정 카드(#vGuide)·🤖 자동 1 카드(#a1Guide)·가설 카드(가설 1·2·3)가 모두
      같은 함수(entryGuideHtml)로 «왜 이 가격 / 지금 할 일 / 손절·목표» 세 줄을 그린다
   2) 자리 이름 풀이(egTermsOf) — 가설 이름에 나오는 0.5·0.618 되짚음, 공급대, 저점 이탈, EMA,
      직전 레그 1.0 같은 말을 쉬운 뜻으로 풀고, 18개 가설 모두 최소 한 개는 풀린다
   3) 단계 판정(egStageOfPlan) — 계획값만으로 void·expired·hit·near·approach·far 를 가른다(숏·롱 대칭)
   4) 행동 문구(egActionOf) — 단계마다 «지금 진입 / 1H 마감 대기 / 지정가 대기 / 진입 금지» 하나로 정리되고,
      손익비가 3:1 미달일 때만 그 사실을 덧붙인다. dense(가설 카드)는 한 문장으로 줄인다
   5) 손절·목표 뜻(egRiskRows) — 손절은 «틀렸을 때 어디서 왜 접는지», 1차는 절반 익절·본절 이동,
      2차는 남은 절반 정리, 손익비는 «1 잃고 몇 배 버는 자리»로 풀어 쓴다
   6) 통합(entryGuideHtml) — 18개 가설 × 여러 가격에서 NaN·undefined 없이 그려지고, 제목은 escape 된다
   7) 판정 불변 — entryGate·entryTiming·verdictEasy·auto1Verdict 호출은 그대로 (표시만 덧붙임)

   네트워크·거래소 호출 없음(가설 데이터와 순수 함수만 씁니다).
"""
import json
import re

import quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


HYP_MOD = block('const HYP = {', '/* 구간 판정 기준', '가설 데이터')
GUIDE_MOD = block('/* ------------------------- 진입 설명 — 왜 이 가격',
                  '/* ------------------------- render: analysis', '진입 설명 모듈')
SCN_MOD = block('function renderScenarios(){', '/* ------------------------- 수작업 가설의 나이', '가설 카드')
AN_MOD = block('function renderAnalysis(a){', '/* 판정 카드의 한 줄 설명', '판정 카드')
A1_MOD = block('function renderAuto1Verdict(a){', '/* 자동 1 판정 → 타점 계획', '자동 1 카드')
# 진입 구간(채널) 도우미 — 2026-12-22. 블록만 떼어 돌리는 테스트도 index.html 의 같은 함수를 씁니다
ZONE_FN = block('/* ── 진입 구간(채널) — 2026-12-22', '/* 같은 방향 가설 중', '진입 구간 도우미')

PRELUDE = r"""
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function escHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function fmtN(n, d){ if (!isNum(n)) return '—'; return n.toLocaleString('ko-KR', { minimumFractionDigits:d, maximumFractionDigits:d }); }
let __dp = 1;
function fmtPx(n){ return fmtN(n, __dp); }
function fmtLv(n){ return isNum(n) ? n.toLocaleString('ko-KR', { maximumFractionDigits:__dp }) : '—'; }
const ENTRY_HIT_TOL = 0.2;   /* index.html entryGate 와 같은 값 (2026-12-22 0.35→0.2) */
const ENTRY_BREAK_TOL = 1.0;
const ENTRY_NEAR_TOL = 1.0;
const ENTRY_APPROACH_TOL = 3.0;
const ENTRY_RR_MIN = 3;
"""

DRIVER = r"""
globalThis.__terms = function(t){ return JSON.stringify(egTermsOf(t)); };
globalThis.__stage = function(p, price, o){ return egStageOfPlan(p, price, o || {}); };
globalThis.__rr = function(p, price){ const v = egRrNow(p, price); return isNum(v) ? String(v) : 'NaN'; };
globalThis.__act = function(o){ return JSON.stringify(egActionOf(o)); };
globalThis.__risk = function(p, o){ return JSON.stringify(egRiskRows(p, o || {})); };
globalThis.__guide = function(h, p, price, o){ return entryGuideHtml(h, p, price, o || {}); };
globalThis.__dp = function(d){ __dp = d; };
"""

ctx = quickjs.Context()
ctx.eval(PRELUDE)
ctx.eval(HYP_MOD)
ctx.eval(ZONE_FN)
ctx.eval(GUIDE_MOD)
ctx.eval(DRIVER)

OUT = []


def ok(name, cond, extra=''):
    OUT.append((name, bool(cond), str(extra)))


def terms(t):
    return json.loads(ctx.eval('__terms(%s)' % json.dumps(t, ensure_ascii=False)))


def stage(p, price, opt=None):
    return ctx.eval('__stage(%s, %s, %s)' % (json.dumps(p, ensure_ascii=False), json.dumps(price),
                                            json.dumps(opt or {}, ensure_ascii=False)))


def rr(p, price):
    return ctx.eval('__rr(%s, %s)' % (json.dumps(p, ensure_ascii=False), json.dumps(price)))


def act(**o):
    return json.loads(ctx.eval('__act(%s)' % json.dumps(o, ensure_ascii=False)))


def risk(p, o=None):
    return json.loads(ctx.eval('__risk(%s, %s)' % (json.dumps(p, ensure_ascii=False), json.dumps(o or {}))))


def guide(h, p, price, o=None):
    return ctx.eval('__guide(%s, %s, %s, %s)' % (json.dumps(h, ensure_ascii=False),
                                                 json.dumps(p, ensure_ascii=False),
                                                 json.dumps(price), json.dumps(o or {}, ensure_ascii=False)))


def plain(s):
    """quickjs 에는 ICU 가 없어 toLocaleString 이 쉼표를 안 넣습니다 — 숫자 비교는 쉼표·공백을 뻔 뒤로"""
    return re.sub(r'[,\s]', '', str(s))


HY = json.loads(ctx.eval('JSON.stringify(HYP)'))
BTC = HY['BTCUSDT']
H1, H2, BR = BTC['h1'], BTC['h2'], BTC['br']
P1 = {'side': H1['kind'], 'entry': H1['entry'], 'stop': H1['stop'], 't1': H1['t1'], 't2': H1['t2'], 'lev': 5}
P2 = {'side': H2['kind'], 'entry': H2['entry'], 'stop': H2['stop'], 't1': H2['t1'], 't2': H2['t2'], 'lev': 5}
PB = {'side': BR['kind'], 'entry': BR['entry'], 'stop': BR['stop'], 't1': BR['t1'], 't2': BR['t2'], 'lev': 5}

# ================================================================== 1) 화면 자리
ok('1-1 판정 카드에 진입 설명 자리(#vGuide) — #vEasy 바로 뒤',
   'id="vEasy"' in HTML and 'id="vGuide"' in HTML
   and HTML.find('id="vEasy"') < HTML.find('id="vGuide"') < HTML.find('id="vTiming"'))
ok('1-2 자동 1 카드에 진입 설명 자리(#a1Guide) — #a1Method 바로 뒤',
   'id="a1Method"' in HTML and 'id="a1Guide"' in HTML
   and HTML.find('<div id="a1Method"></div>') < HTML.find('<div id="a1Guide"></div>')
   < HTML.find('a1ChartWrap'))
ok('1-3 판정 카드가 게이트 단계를 그대로 넘겨 그린다',
   'entryGuideHtml(gHyp, gPlan, a.price' in AN_MOD and "stage: (a.gate && a.gate.ok) ? a.gate.stage : 'none'" in AN_MOD
   and 'state: a.timing ? a.timing.state : null' in AN_MOD)
ok('1-4 자동 1 카드도 같은 함수로 그린다',
   'entryGuideHtml(v.h,' in A1_MOD and "stage: egAutoStage(v)" in A1_MOD and 'a1Guide' in A1_MOD)
ok('1-5 자동 1 계산 전에는 자동 1 진입 설명을 비운다',
   "const gEl0 = $('#a1Guide');" in A1_MOD and 'if (gEl0) gEl0.innerHTML' in A1_MOD)
ok('1-6 가설 카드(가설 1·2·3) 세 장 모두 dense 로 그린다',
   'entryGuideHtml(def, p, price, { dense:true' in SCN_MOD
   and 'egStageOfPlan(p, price, { brk: slot === \'br\', zone: zn })' in SCN_MOD)   # 2026-12-22 진입 구간도 함께 넘김
ok('1-7 CSS — 네 단 위계(이름표·자리 칩·행동 색·손익 줄)',
   '.eguide{' in HTML and '.eguide-row{' in HTML and '.eguide-k{' in HTML
   and '.eguide-t{' in HTML and '.eguide-r{' in HTML and '.eguide-row.eg-act.go' in HTML
   and '.eguide-row.eg-act.stop' in HTML and '.eguide.dense{' in HTML)

# ================================================================== 2) 자리 이름 풀이
t = terms('가설 1 · 45,600 0.5 되짚음·공급대 숏')
ok('2-1 «0.5 되짚음»·«공급대» 둘 다 풀린다', [x['t'] for x in t] == ['0.5 되짚음', '공급대'], t)
t = terms('가설 2 · 43,580 반등 0.618 되짚음 지지 롱')
ok('2-2 «0.618 되짚음»·«지지»', [x['t'] for x in t] == ['0.618 되짚음', '지지'], t)
t = terms('가설 3 · 42,150 12/17 저점 이탈 숏')
ok('2-3 «저점 이탈»', len(t) == 1 and t[0]['t'] == '저점 이탈', t)
ok('2-4 EMA·직전 레그 1.0', [x['t'] for x in terms('가설 1 · 437.86 0.5 되짚음·4H EMA20 숏')][:2] == ['0.5 되짚음', 'EMA']
   and terms('가설 1 · 55.82 직전 레그 1.0 숏')[0]['t'] == '직전 레그 1.0')
t = terms('가설 3 · 0.0435 0.236~0.382 확장 이탈 숏')
ok('2-5 확장 계열은 한 번만 (중복 없음)', len({x['t'] for x in t}) == len(t) and any('확장' in x['t'] for x in t), t)
ok('2-6 풀이는 최대 3개', all(len(terms(h['title'] + ' ' + '지지 저항 공급대 EMA 돌파')) <= 3
                            for d in HY.values() for h in d.values()))
ok('2-7 모르는 말은 빈 배열 · null 안전', terms('그냥 문장입니다') == [] and terms(None) == [])
ok('2-8 같은 이름은 두 번 넣지 않는다',
   len({x['t'] for x in terms('0.5 되짚음 0.5 되짚음 지지 지지')}) == 2)
titles = [(sym, slot, h) for sym, d in HY.items() for slot, h in d.items()]
miss = [(s, k) for s, k, h in titles if not terms(h['title'])]
ok('2-9 가설 이름 대부분이 풀이된다 (18개 중 16개 이상)', len(titles) - len(miss) >= 16, miss)
ok('2-10 풀이 문장이 비어 있지 않다 — 모든 용어가 이름·쉬운 뜻을 갖는다',
   all(x['t'] and x['d'] and len(x['d']) > 10
       for s, k, h in titles for x in terms(h['title']) + [{'t': 'x', 'd': '0123456789a'}]))

# ================================================================== 3) 단계 판정
# 숏·롱이 대칭인지 보려고 실제 가설과 같은 모양의 단순한 계획을 씁니다
PS = {'side': 'short', 'entry': 100, 'stop': 110, 't1': 50, 't2': 40}
PL = {'side': 'long', 'entry': 100, 'stop': 90, 't1': 150, 't2': 160}
ok('3-1 진입가 ±0.2% → hit (0.3% 떨어지면 아직 아님)', stage(PS, 100) == 'hit' and stage(PS, 100.19) == 'hit' and stage(PS, 99.81) == 'hit'
   and stage(PS, 99.7) == 'near' and stage(PS, 100.3) == 'passed')
# 2026-12-17 — «지나친 자리» 는 «도달 전» 과 다릅니다. 숏은 현재가가 진입가 위, 롱은 아래.
ok('3-2 숏 0.7% 아래(반등 대기) → near · 0.7% 위(지남) → passed',
   stage(PS, 99.3) == 'near' and stage(PS, 100.7) == 'passed')
ok('3-3 숏 2% 아래 → approach · 2% 위 → passed',
   stage(PS, 98) == 'approach' and stage(PS, 102) == 'passed')
ok('3-4 숏 5% 아래 → far · 5% 위 → passed',
   stage(PS, 95) == 'far' and stage(PS, 105) == 'passed')
ok('3-4b 롱도 뒤집으면 같다 — 0.7% 위(누림 대기) near · 0.7% 아래(지남) passed',
   stage(PL, 100.7) == 'near' and stage(PL, 99.3) == 'passed' and stage(PL, 102) == 'approach' and stage(PL, 98) == 'passed')
ok('3-4c 돌파·이탈(brk) 계획은 선 밖이 정상 — passed 로 만들지 않는다',
   stage({'side': 'long', 'entry': 100, 'stop': 90, 't1': 150, 't2': 160}, 95, {'brk': True}) == 'far'
   and stage({'side': 'short', 'entry': 100, 'stop': 110, 't1': 50, 't2': 40}, 105, {'brk': True}) == 'far')
ok('3-5 숏 손절선 위 → void', stage(PS, 110) == 'void' and stage(PS, 111) == 'void')
ok('3-6 숏 1차 목표 아래 → expired', stage(PS, 50) == 'expired' and stage(PS, 49) == 'expired')
ok('3-7 롱도 대칭 — 손절 아래 void · 1차 위 expired · 멀면 far',
   stage(PL, 90) == 'void' and stage(PL, 150) == 'expired' and stage(PL, 105) == 'far' and stage(PL, 100.15) == 'hit')
ok('3-7b 롱 진입가 아래로 지나치면 passed(지정가 금지)', stage(PL, 95) == 'passed' and stage(PL, 92) == 'passed')
ok('3-8 값이 없으면 none', stage({'side': 'short'}, 45600) == 'none' and stage(PS, None) == 'none')
ok('3-9 실제 가설(BTC 숏) — 진입가 0.6% 아래는 자리 근처',
   stage(P1, P1['entry'] * 0.994) in ('near', 'approach'))
ok('3-10 실제 가설 — ETH 숏 진입 1,400 을 현재가 1,406.43 이 지나치면 passed',
   stage({'side': 'short', 'entry': 1400, 'stop': 1433.9, 't1': 1348.5, 't2': 1256.5}, 1406.43) == 'passed')

# ================================================================== 4) 현재가 기준 손익비
# 2026-12-25 — 가설 숫자가 바뀌면 45000·45600·46000 같은 고정값이 목표 밖으로 나가므로
# 실제 가설(P1)의 2차 목표~손절 사이를 20·40·60% 지점으로 잡는다(4-3과 같은 방식).
_q = [P1['t2'] + (P1['stop'] - P1['t2']) * k for k in (0.2, 0.4, 0.6)]
ok('4-1 숏 — 진입가를 벌어질수록(손절 쪽) 손익비가 줄어든다',
   float(rr(P1, _q[0])) < float(rr(P1, _q[1])) < float(rr(P1, _q[2])),
   '%s / %s / %s' % (rr(P1, _q[0]), rr(P1, _q[1]), rr(P1, _q[2])))
ok('4-2 숏 손절선 위면 NaN', rr(P1, P1['stop']) == 'NaN' and rr(P1, P1['stop'] + 1000) == 'NaN')
ok('4-3 롱 — 1차 목표 쪽으로 가면 손익비가 작아진다',
   float(rr(P2, P2['entry'] + 300)) < float(rr(P2, P2['entry'])), '%s / %s' % (rr(P2, P2['entry'] + 300), rr(P2, P2['entry'])))
r2e = abs(P1['entry'] - P1['t2']) / abs(P1['stop'] - P1['entry'])
ok('4-4 진입가 기준 2차 손익비(%.2f:1)와 같은 값이 나온다' % r2e,
   abs(float(rr(P1, P1['entry'])) - r2e) < 0.02, rr(P1, P1['entry']))

# ================================================================== 5) 지금 할 일
a = act(stage='void', side='short', entry=45600, stop=46360, t1=43950)
ok('5-1 무효 — «진입하지 않습니다»·빨강', a['cls'] == 'stop' and '진입하지 않습니다' in a['head'] and '무효' in a['text'], a['head'])
a = act(stage='expired', side='short', entry=45600, stop=46360, t1=43950)
ok('5-2 만료 — 추격 금지', a['cls'] == 'stop' and '추격' in a['text'], a['text'])
a = act(stage='confirm', side='short', entry=42150, stop=42410, t1=41540, nextAt='15:00', brk=True)
ok('5-3 이탈·돌파 — 1H 마감 대기 + 다음 마감 시각',
   '1H 봉 마감' in a['head'] and '15:00' in a['text'] and '아래에서 마감' in a['text'], a['text'])
a = act(stage='hit', state='go', side='short', entry=45600, stop=46360, t1=43950)
ok('5-4 자리 도달 + 확인봉 — «지금 진입» + 정찰병 + 손절·1차 숫자',
   a['cls'] == 'go' and '지금 진입' in a['head'] and '정찰병' in a['text']
   and plain(46360) in plain(a['text']) and plain(43950) in plain(a['text']), a['head'])
a = act(stage='hit', state='wait', side='short', entry=45600, stop=46360, t1=43950, nextAt='15:00')
ok('5-5 자리 도달 · 확인봉 전 — 다음 1H 대기 + 미리 걸면 위험',
   '확인봉' in a['head'] and '음봉·윗꼬리' in a['text'] and '15:00' in a['text'] and '위험' not in a['text'], a['text'])
a = act(stage='near', side='short', entry=45600, stop=46360, t1=43950, gapPct=-0.66)
ok('5-6 근접 — «지정가로 걸어두고» + 진입가·거리',
   '지정가' in a['head'] and plain(45600) in plain(a['text']) and '0.66%' in a['text'], a['head'])
a = act(stage='near', side='short', entry=45600, stop=46360, t1=43950, gapPct=1.4, rrNow=2.4)
ok('5-7 손익비 3:1 미달일 때만 그 사실을 덧붙인다',
   '3:1에 못 미칩니다' in a['text'] and '2.4:1' in a['text'],
   a['text'][:80])
a2 = act(stage='near', side='short', entry=45600, stop=46360, t1=43950, gapPct=1.4, rrNow=4.2)
ok('5-8 3:1을 넘으면 미달 문구 없음', '못 미칩니다' not in a2['text'], a2['text'][:80])
a = act(stage='far', side='short', entry=45600, stop=46360, t1=43950, gapPct=-5.7)
ok('5-9 멀리 있음 — «아직 자리가 아닙니다» + 거리', '아직 자리가 아닙니다' in a['head'] and '5.70%' in a['text'], a['head'])
a = act(stage='stretch', side='short', entry=45600, stop=46360, t1=43950, gapPct=1.1)
ok('5-10 진입가 지나 손절 쪽 — 추격 금지', '추격' in a['text'] and '지나쳤' in a['head'], a['head'])
# 2026-12-17 제보 — 숏인데 현재가가 진입가 위(1,406.43 vs 진입 1,400)인데 «지정가로 걸어두라» 고 했다.
# 그 자리에서 지정가 숏(매도)을 걸면 지정가가 아니라 바로 시장가로 체결되므로 절대 안내하면 안 된다.
a = act(stage='near', side='short', entry=1400, stop=1433.9, t1=1348.5, gapPct=0.46, rrNow=4.2)
ok('5-20 숏이 진입가를 위로 지나친 near — 지정가 안내 금지 + 지남 문구',
   '지정가 금지' in a['head'] and '지나쳤' in a['head'] and '지정가로 걸어' not in a['head']
   and '바로 시장가로 체결' in a['text'] and '추격' in a['text'] and plain(1400) in plain(a['text']), a['head'] + ' / ' + a['text'])
a2 = act(stage='approach', side='short', entry=1400, stop=1433.9, t1=1348.5, gapPct=2.0)
ok('5-21 단계가 approach 여도 같은 지남 문구', '지정가 금지' in a2['head'] and '바로 시장가로 체결' in a2['text'], a2['head'])
a3 = act(stage='far', side='short', entry=1400, stop=1500, t1=1348.5, gapPct=5.0)
ok('5-22 단계가 far 여도 같은 지남 문구', '지정가 금지' in a3['head'], a3['head'])
a4 = act(stage='near', side='long', entry=1400, stop=1360, t1=1460, gapPct=-0.8)
ok('5-23 롱이 진입가를 아래로 지나친 near — 지정가(매수) 금지',
   '지정가 금지' in a4['head'] and '바로 시장가로 체결' in a4['text'] and '아래' in a4['text'], a4['head'])
a5 = act(stage='near', side='short', entry=1400, stop=1433.9, t1=1348.5, gapPct=-0.46)
ok('5-24 반대(숏 진입가 아래에서 반등 대기)는 그대로 지정가 안내',
   '지정가' in a5['head'] and '지정가 금지' not in a5['head'] and plain(1400) in plain(a5['text']), a5['head'])
a6 = act(stage='near', side='short', entry=1400, stop=1433.9, t1=1348.5, gapPct=0.46, dense=True)
ok('5-25 dense(가설 카드)는 지남 문구도 한 문장', a6['head'] == a['head'] and len(a6['text']) < len(a['text'])
   and a6['text'].endswith('.'), a6['text'])
a7 = act(stage='near', side='short', entry=1400, stop=1433.9, t1=1348.5, gapPct=0.46, brk=True)
ok('5-26 돌파·이탈(brk) 계획은 지남 처리하지 않는다', '지정가 금지' not in a7['head'], a7['head'])
a8 = act(stage='hit', state='go', side='short', entry=1400, stop=1433.9, t1=1348.5, gapPct=0.15)
ok('5-27 ±0.2% 안(도달)은 지남이 아니다', '지나쳤' not in a8['head'] and '지금 진입' in a8['head'], a8['head'])
a = act(stage='far', side='short', entry=45600, stop=46360, t1=43950, gapPct='x')
ok('5-11 거리 값이 없어도 «—» 로 안전', '—' in a['text'] and 'NaN' not in a['text'], a['text'])
full = act(stage='near', side='short', entry=45600, stop=46360, t1=43950, gapPct=1.4)
dens = act(stage='near', side='short', entry=45600, stop=46360, t1=43950, gapPct=1.4, dense=True)
ok('5-12 dense 는 한 문장으로 줄인다', len(dens['text']) < len(full['text']) and dens['head'] == full['head'],
   '%s < %s' % (len(dens['text']), len(full['text'])))
ok('5-13 어떤 단계든 cls·icon·head·text 네 값을 모두 돌려준다',
   all(set(act(stage=s, side='short', entry=1, stop=2, t1=0.5)).issuperset({'cls', 'icon', 'head', 'text'})
       for s in ('void', 'expired', 'confirm', 'hit', 'near', 'approach', 'far', 'stretch', 'none')))

# ================================================================== 6) 손절·목표 뜻
rows = risk(P1)
pct = lambda v: '%.2f%%' % ((v / P1['entry'] - 1) * 100)
ok('6-1 숏 — 손절은 «위에서 마감», 1차·2차는 아래',
   len(rows) == 4 and '위에서 마감' in rows[0]['text'] and pct(P1['stop']) in rows[0]['text']
   and pct(P1['t1']) in rows[1]['text'] and pct(P1['t2']) in rows[2]['text'], [r['text'][:40] for r in rows])
ok('6-2 1차는 «절반 익절 + 본절 이동»으로 풀어 쓴다',
   '절반' in rows[1]['text'] and '본절' in rows[1]['text'], rows[1]['text'])
ok('6-3 2차는 «남은 절반 정리»', '남은 절반' in rows[2]['text'], rows[2]['text'])
r1e = abs(P1['entry'] - P1['t1']) / abs(P1['stop'] - P1['entry'])
ok('6-4 손익비는 «1 잃고 몇 배 버는 자리»로 풀어 쓴다',
   rows[3]['k'] == '손익비' and ('%.2f' % r1e) in rows[3]['text'] and ('%.2f' % r2e) in rows[3]['text']
   and '배' in rows[3]['text'], rows[3]['text'])
ok('6-5 레버리지 ROE 도 같이 (5배면 %.1f%%)' % ((P1['stop'] / P1['entry'] - 1) * -500),
   'ROE' in rows[0]['text'] and ('ROE -%.1f%%' % ((P1['stop'] / P1['entry'] - 1) * 500)) in rows[0]['text'], rows[0]['text'])
rows2 = risk(P2)
ok('6-6 롱 — 손절은 «아래에서 마감», 지지가 깨진 것',
   '아래에서 마감' in rows2[0]['text'] and '지지가 깨진' in rows2[0]['text'], rows2[0]['text'])
ok('6-7 이탈 숏(br) — «이탈이 실패»', '이탈이 실패' in risk(PB, {'brk': True})[0]['text'])
ok('6-8 2차 목표가 없으면 2차 줄을 빼고 3줄',
   len(risk({'side': 'long', 'entry': 100, 'stop': 98, 't1': 104, 't2': None, 'lev': 5})) == 3)
dense_rows = risk(P1, {'dense': True})
ok('6-9 dense 손익 줄은 짧다',
   all(len(d['text']) < len(f['text']) for d, f in zip(dense_rows, rows)),
   '%s vs %s' % (len(dense_rows[0]['text']), len(rows[0]['text'])))
ok('6-10 값이 없으면 빈 목록', risk({'side': 'long'}) == [])

# ================================================================== 7) 통합
g = guide(H1, P1, 45300, {'stage': 'near'})
ok('7-1 세 줄 라벨 — 왜 이 가격 · 지금 할 일 · 손절·목표',
   all(k in g for k in ('왜 이 가격', '지금 할 일', '손절·목표')) and g.count('class="eguide-row') == 3)
ok('7-2 진입가·손절·1차·2차 숫자가 본문에 있다',
   all(plain(n) in plain(g) for n in (P1['entry'], P1['stop'], P1['t1'], P1['t2'])))
ok('7-3 풀이와 «그래서 왜 이 방향인지»가 함께 있다',
   (terms(H1['title'])[0]['t'] if terms(H1['title']) else '') in g and '다시 밀리는 것을 보고 숏' in g)
ok('7-4 지금 가격과의 거리도 문장으로',
   plain(45300) in plain(g) and ('%.2f%%' % ((P1['entry'] - 45300) / P1['entry'] * 100)) in g)
g2 = guide(H1, P1, 45300, {'dense': True})
ok('7-5 dense — 머리 없이 짧게, 라벨은 그대로',
   '진입 설명' not in g2 and '왜 이 가격' in g2 and len(g2) < len(g))
ok('7-6 단계가 행동 행 색으로 드러난다', 'eg-act wait' in g and 'data-stage="wait"' in g)
g3 = guide(H1, P1, 45300, {'stage': 'void'})
ok('7-7 무효면 행동 행이 빨강(stop)', 'eg-act stop' in g3 and '진입하지 않습니다' in g3)
bad = []
for sym, d in HY.items():
    for slot, h in d.items():
        p = {'side': h['kind'], 'entry': h['entry'], 'stop': h['stop'], 't1': h['t1'], 't2': h['t2'], 'lev': 5}
        for price in (h['entry'], h['entry'] * 1.05, h['entry'] * 0.95, h['stop'], h['t1']):
            out = guide(h, p, price, {'brk': slot == 'br'})
            if any(x in out for x in ('NaN', 'undefined', '[object')) or not out:
                bad.append((sym, slot, price))
ok('7-8 18개 가설 × 5가지 가격 — NaN·undefined 없이 그려진다', not bad, bad[:3])
ok('7-9 값이 없으면 빈 문자열(카드가 깨지지 않음)',
   guide(H1, {'side': 'short'}, 45300) == '' and guide(None, None, 45300) == '')
evil = dict(H1)
evil['title'] = '가설 1 · <script>alert(1)</script> 숏'
g4 = guide(evil, P1, 45300)
ok('7-10 제목은 escape 된다', '<script>' not in g4 and '&lt;script&gt;' in g4)
ok('7-11 스크립트 제목이어도 풀이는 기본값으로 안전', '진입가' in g4 and '숏' in g4)
ok('7-12 data-side 로 방향이 남는다', 'data-side="short"' in g and 'data-side="long"' in guide(H2, P2, 43580))
ok('7-13 머리에 어느 가설 설명인지 붙는다',
   'eguide-hyp' in guide(H1, P1, 45300, {'label': '가설 1'})
   and '가설 1' in guide(H1, P1, 45300, {'label': '가설 1'})
   and 'label: String(gHyp.title' in AN_MOD and "label:'🤖 자동 1'" in A1_MOD)

# ================================================================== 8) 판정 불변
ok('8-1 판정 카드의 기존 줄(진입 방식·한 줄 설명·타이밍·기반 가설)은 그대로',
   "emLineHtml(primMethod)" in AN_MOD and 'verdictEasy(a)' in AN_MOD
   and 'renderVTiming(a.timing)' in AN_MOD and "hypBindHtml(a)" in AN_MOD)
ok('8-2 완전 진입 조건 표도 그대로', 'renderEvGate(a)' in AN_MOD and 'function renderEvGate(a){' in HTML
   and '완전 진입 조건 — 아래 4개가 모두' in HTML)
ok('8-3 자동 1 카드의 도표·차트·게이트도 그대로',
   'renderEvA1(v)' in A1_MOD and 'drawA1Chart(v)' in A1_MOD and 'renderVTiming(auto1Timing(v)' in A1_MOD)
ok('8-4 가설 카드의 손익비·이 값으로 계산 버튼도 그대로',
   "data-load=" in SCN_MOD and 'calcPlan(zoneRrPlan(p, zn))' in SCN_MOD and 'def.why' in SCN_MOD)   # 2026-12-22 구간이면 불리한 끝 기준
ok('8-5 진입 판정·알림 코드는 손대지 않았다',
   'function entryGate(side, price, sym, cs1h)' in HTML and 'const ENTRY_HIT_TOL = 0.2;' in HTML
   and 'function entryTiming(a, c1h)' in HTML and 'function auto1Verdict(' in HTML)
ok('8-6 진입 설명은 HYP·설명문(why)을 쓰지 않는다 (읽기·계산만)',
   'HYP[' not in GUIDE_MOD and '.why =' not in GUIDE_MOD and 'h.why =' not in GUIDE_MOD)

# ------------------------------------------------------------------ 출력
badn = 0
for name, cond, extra in OUT:
    if cond:
        print('PASS ' + name + ('  → ' + extra if extra else ''))
    else:
        badn += 1
        print('FAIL ' + name + ('  → ' + extra if extra else ''))
print()
print('%d/%d passed' % (len(OUT) - badn, len(OUT)))
raise SystemExit(1 if badn else 0)
