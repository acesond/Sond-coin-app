#!/usr/bin/env python3
"""화면 고저점 기준 피보나치 테스트 (2026-12-01 · 이슈 #98)
   실행: python3 scripts/test-fib-window.py

   · 요청(성훈님, 2026-12-01): "코인 차트 피보나치에 '화면 고저점 기준' 버튼 추가"
     — 기존 피보나치(스윙 3봉 확정) 외에, 지금 화면에 보이는 캔들 구간의 실제 최고·최저 기준
       되돌림(0.382 · 0.5 · 0.618 · 0.786)을 바로 볼 수 있게.

   · 확인하는 것
     A. 계산 (순수 함수 fibWindowLeg)
        1) 상승 레그 — 최저점이 최고점보다 먼저(왼쪽) → 고점에서 저점으로 되돌림 hi-(hi-lo)*r
        2) 하락 레그 — 최고점이 먼저 → 저점에서 고점으로 되돌림 lo+(hi-lo)*r
        3) 0.382 · 0.5 · 0.618 · 0.786 수치와 비율 목록·색이 기존 피보나치와 동일
        4) 한 봉에 고점·최저가 같이 있으면 그 봉 방향, 0폭(고점=저점)이면 그리지 않음
        5) 창 밖 고저점 무시 · 경계 clamp · 깨진/빈 입력 방어
        6) 줌/팬 — 창이 바뀌면 그 창의 고저점으로 다시 계산(즉시 갱신의 근거)
        7) 스윙 기준과의 차이 — 12봉 미만 창에서도 화면 기준은 계산되고, 두 모드는 서로 다른 규칙
     B. 화면 연결
        8) 차트 아래 토글 줄에 «화면 피보나치» 칩이 기존 «피보나치» 옆에 있음
        9) state.fibMode 기본 'swing' + 저장 키(FIB_MODE_KEY) + init 복원
       10) 두 칩은 같은 오버레이의 기준 선택 — 동시에 켜지지 않고, 켜진 칩을 다시 누르면 꺼짐
       11) drawChart 가 모드에 따라 fibWindowLeg / fibLeg 를 고르고, 창(start~end)으로 계산
       12) 범례에 «화면 피보나치 N봉 상승/하락 레그» 표기 · 안내 문구 전환
       13) 회귀 금지 — drawChart 안 저장소 접근 0, #86 잠금 경로는 피보나치 키 접근 0
"""
import sys, json, quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


FIB = block('/* 피보나치 되돌림', '/* 마지막 두 스윙 비교', '피보나치 순수 함수')
SWING = block('function swings(cs, lb, rb){', '/* 피보나치 되돌림', '스윙 피벗')
HILO = block('const HILO_BOX_H = 13;', 'function drawChart(){', '고저점·화면 피보나치 순수 함수')
DRAW = block('function drawChart(){', '/* ------------------------- data flow', 'drawChart')
TOGGLE = block('/* 피보나치 칩 2종', '/* ------------------- 세로 가격축 드래그 줌', '피보나치 토글 함수')
BIND = block('function bindMisc(){', '\nfunction migrateSymIds(){', 'bindMisc')
LEG = block('function fibLegendHtml(){', 'function renderLegend(hovIdx){', '피보나치 범례')
HINT = block('function updateChartHint(){', 'function renderLineLegend(){', '차트 안내 문구')
LOCK = block("const LOCK_KEY = 'sond_coin_auth_v1';", "\nfunction lockSetMsg(", '잠금 순수 함수')
TOOLS = block('<div class="chart-actions">', '<!-- ===== 멀티 타임프레임', '차트 컨트롤 HTML')
FOOT = block('<div class="chart-foot">', '<!-- ===== 멀티 타임프레임', '차트 아래 토글 줄')

# ---- A. 순수 함수가 있는 자리 ----
assert 'function fibWindowLeg(cs, start, end){' in HILO, '화면 고저점 피보나치 순수 함수가 없습니다'
assert 'const w = hiloOfWindow(cs, start, end);' in HILO, '화면 고저점 기준이 hiloOfWindow(보이는 창) 가 아닙니다'
assert '} else up = w.loIdx < w.hiIdx;' in HILO, '저점이 먼저면 상승 레그라는 방향 판단이 없습니다'
assert '!(w.span > 0)' in HILO, '0폭(고점=저점) 방어가 없습니다'
assert 'w.hiIdx === w.loIdx' in HILO, '한 봉에 고점·저점이 같이 있는 경우를 처리하지 않습니다'
assert 'const FIB_ON_KEY' not in HILO and 'store(' not in HILO, '화면 피보나치 계산이 저장소·상태를 건드립니다'

# ---- B. 화면 연결 (구조 계약) ----
assert '<button class="toggle" id="fibToggle" type="button" aria-pressed="false"' in FOOT, '기존 피보나치 칩이 없습니다'
assert '<button class="toggle" id="fibWinToggle" type="button" aria-pressed="false"' in FOOT, \
    '차트 아래 토글 줄에 «화면 피보나치» 칩이 없습니다'
assert FOOT.find('id="fibToggle"') < FOOT.find('id="fibWinToggle"') < FOOT.find('id="hlToggle"'), \
    '화면 피보나치 칩이 피보나치 옆(고저점 앞)에 있지 않습니다'
assert '<span class="sw"></span>화면 피보나치</button>' in FOOT, '칩 라벨이 «화면 피보나치» 가 아닙니다'
assert 'title="지금 화면에 보이는 봉 구간의 실제 최고·최저 기준 피보나치' in FOOT, '칩 툴팁이 기준을 설명하지 않습니다'
assert 'flex-wrap:wrap' in HTML.split('.cf-tg{')[1].split('}')[0], '차트 아래 토글 줄이 줄바꿈되지 않습니다(가로 넘침 위험)'
assert "  fibMode: 'swing'," in HTML, 'state.fibMode 기본값이 스윙이 아닙니다'
assert "const FIB_MODE_KEY = 'maeyo.fib.mode.v1';" in HTML, '피보나치 기준 모드 저장 키가 없습니다'
assert "state.fibMode = store(FIB_MODE_KEY) === 'window' ? 'window' : 'swing';" in HTML, \
    'init 에서 기준 모드를 복원하지 않습니다'
assert 'function applyFibUi(){' in TOGGLE and 'function setFibMode(mode, on){' in TOGGLE, \
    '칩 표시·기준 전환 함수가 없습니다'
assert 'store(FIB_ON_KEY, !!state.fibOn);' in TOGGLE and 'store(FIB_MODE_KEY, state.fibMode);' in TOGGLE, \
    '켜짐·기준을 저장하지 않습니다'
assert 'state.fibMode = mode === \'window\' ? \'window\' : \'swing\';' in TOGGLE, '기준 전환이 mode 인자를 쓰지 않습니다'
assert "const sameOn = state.fibOn && state.fibMode !== 'window';" in BIND and \
    "setFibMode('swing', !sameOn);" in BIND, '피보나치 칩 클릭이 켜기/끄기·기준 전환을 하지 않습니다'
assert "const sameOn = state.fibOn && state.fibMode === 'window';" in BIND and \
    "setFibMode('window', !sameOn);" in BIND, '화면 피보나치 칩 클릭이 켜기/끄기·기준 전환을 하지 않습니다'
assert "const fibWinLeg = (state.fibOn && state.fibMode === 'window') ? fibWindowLeg(cs, start, end) : null;" in DRAW, \
    'drawChart 가 화면 고저점 모드에서 창(start~end) 기준으로 계산하지 않습니다'
assert "const leg = (state.fibMode === 'window') ? fibWinLeg : fibLeg(cs, start, end);" in DRAW, \
    'drawChart 가 모드에 따라 기준을 고르지 않습니다'
assert 'chart.winFib = fibWinLeg;' in DRAW, '범례용 화면 피보나치 상태를 남기지 않습니다'
assert 'chart.winFib = null;' in DRAW, '캔들이 없을 때 화면 피보나치 상태를 비우지 않습니다'
assert "state.fibMode === 'window' ? '보라·금 점선 = 화면 고저점 피보나치' : '보라·금 점선 = 피보나치'" in HINT, \
    '안내 문구가 기준에 따라 바뀌지 않습니다'
assert 'const w = chart.winFib;' in LEG and 'w.bars' in LEG and '상승' in LEG and '하락' in LEG, \
    '범례에 봉 수·레그 방향 표기가 없습니다'
assert 'fibLegendHtml()' in HTML, '범례에 화면 피보나치 줄이 붙지 않습니다'
assert 'drawChart()' in TOGGLE and 'updateChartHint();' in TOGGLE, '칩 클릭이 다시 그리기·안내 갱신을 하지 않습니다'
import re
assert not re.search(r'(?<![.\w])store\(', DRAW), 'drawChart 안에서 저장소를 씁니다'
assert 'FIB_ON_KEY' not in LOCK and 'FIB_MODE_KEY' not in LOCK and 'fibOn' not in LOCK and 'fibMode' not in LOCK, \
    '#86 잠금/해제 경로가 피보나치 키를 건드립니다'
# 기존 피보나치 레벨·색·비율은 그대로
assert 'const FIB_RATIOS = [0.5, 0.618, 0.382, 0.786];' in FIB, '피보나치 비율 목록이 바뀌었습니다'
assert "const FIB_COLOR = { 0.382:'#b9a0ff', 0.5:'#cbb6ff', 0.618:'#f0c674', 0.786:'#dfa94a' };" in FIB, \
    '피보나치 레벨 색이 바뀌었습니다'

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function clamp(v, a, b){ return Math.max(a, Math.min(b, v)); }
const FIB_ON_KEY = 'maeyo.fib.on.v1';
const FIB_MODE_KEY = 'maeyo.fib.mode.v1';
"""

DRIVER = r"""
__run = function(){
  const out = [];
  const ok = (name, pass, extra) => out.push({ name:name, pass:!!pass, extra:extra === undefined || extra === null ? '' : String(extra) });
  const near = (a, b) => isNum(a) && Math.abs(a - b) < 1e-9;
  const C = (o, h, l, c) => ({ o:o, h:h, l:l, c:c });
  const mk = hl => hl.map(p => C(p[0], p[1], p[2], p[0]));

  /* ---------- 데이터 ---------- */
  /* A: 내려갔다 올라오는 V — 최저점(9번)이 최고점(20번)보다 먼저 → 상승 레그 */
  const A = [];
  for (let i = 0; i < 10; i++) A.push(C(100 - i, 105 - i, 100 - i, 99 - i));
  A[9] = C(92, 96, 91, 92);
  for (let i = 10; i <= 20; i++) A.push(C(96 + (i - 9) * 3, 96 + (i - 9) * 3, 95 + (i - 9) * 3, 96 + (i - 9) * 3));
  A[20] = C(129, 129, 128, 129);
  /* B: 올라갔다 내려오는 Λ — 최고점(9번)이 최저점(20번)보다 먼저 → 하락 레그 */
  const B = [];
  for (let i = 0; i <= 9; i++) B.push(C(100 + i, 101 + i, 100 + i, 101 + i));
  B[9] = C(110, 110, 109, 109);
  for (let i = 10; i <= 20; i++) B.push(C(109 - (i - 9) * 3, 109 - (i - 9) * 3, 108 - (i - 9) * 3, 108 - (i - 9) * 3));
  B[20] = C(76, 76, 75, 75);

  /* ---------- 1) 상승 레그 ---------- */
  const la = fibWindowLeg(A, 0, A.length);
  ok('1-1 상승 레그 방향', la && la.ok === true && la.up === true, la && (la.ok + ' ' + la.up));
  ok('1-1b 고점·저점 봉 위치를 함께 돌려줌', la && la.hiIdx === 20 && la.loIdx === 9, la && (la.hiIdx + '/' + la.loIdx));
  ok('1-2 상승 레그 고·저', la && near(la.hi, 129) && near(la.lo, 91), la && (la.hi + '/' + la.lo));
  ok('1-3 상승 레그 시작·끝 봉', la && la.fromI === 9 && la.toI === 20, la && (la.fromI + '→' + la.toI));
  ok('1-4 상승 레그 봉 수', la && la.bars === 21, la && la.bars);
  const lvA = fibLevels(la);
  const levA = {}; lvA.forEach(o => { levA[o.r] = o.p; });
  ok('1-5 상승 0.382', near(levA[0.382], 129 - 38 * 0.382), levA[0.382]);
  ok('1-6 상승 0.5', near(levA[0.5], 110), levA[0.5]);
  ok('1-7 상승 0.618', near(levA[0.618], 129 - 38 * 0.618), levA[0.618]);
  ok('1-8 상승 0.786', near(levA[0.786], 129 - 38 * 0.786), levA[0.786]);
  ok('1-9 상승 레벨은 0.382 가 0.786 보다 위(고점 쪽)', levA[0.382] > levA[0.786], levA[0.382] + ' > ' + levA[0.786]);

  /* ---------- 2) 하락 레그 ---------- */
  const lb = fibWindowLeg(B, 0, B.length);
  ok('2-1 하락 레그 방향', lb && lb.up === false, lb && lb.up);
  ok('2-2 하락 레그 고·저', lb && near(lb.hi, 110) && near(lb.lo, 75), lb && (lb.hi + '/' + lb.lo));
  ok('2-2b 하락 레그 고점·저점 봉', lb && lb.hiIdx === 9 && lb.loIdx === 20, lb && (lb.hiIdx + '/' + lb.loIdx));
  ok('2-3 하락 레그 시작·끝 봉', lb && lb.fromI === 9 && lb.toI === 20, lb && (lb.fromI + '→' + lb.toI));
  const levB = {}; fibLevels(lb).forEach(o => { levB[o.r] = o.p; });
  ok('2-4 하락 0.382', near(levB[0.382], 75 + 35 * 0.382), levB[0.382]);
  ok('2-5 하락 0.5', near(levB[0.5], 92.5), levB[0.5]);
  ok('2-6 하락 0.618', near(levB[0.618], 75 + 35 * 0.618), levB[0.618]);
  ok('2-7 하락 0.786', near(levB[0.786], 75 + 35 * 0.786), levB[0.786]);
  ok('2-8 하락 레벨은 0.786 이 0.382 보다 위(고점 쪽)', levB[0.786] > levB[0.382], levB[0.786] + ' > ' + levB[0.382]);

  /* ---------- 3) 비율 목록·색은 기존 피보나치와 동일 ---------- */
  const ratios = fibLevels(la).map(o => o.r).sort((a, b) => a - b);
  ok('3-1 비율 4종(0.382·0.5·0.618·0.786)', JSON.stringify(ratios) === JSON.stringify([0.382, 0.5, 0.618, 0.786]), JSON.stringify(ratios));
  ok('3-2 네 비율 모두 색 지정', fibLevels(la).every(o => typeof FIB_COLOR[o.r] === 'string'), '');
  ok('3-3 모든 레벨이 저점~고점 안', fibLevels(la).concat(fibLevels(lb)).every(o => o.p >= Math.min(la.lo, lb.lo) - 1e-9 && o.p <= Math.max(la.hi, lb.hi) + 1e-9), '');

  /* ---------- 4) 한 봉 극단 · 0폭 ---------- */
  const one = [C(10, 15, 8, 12)];
  const l1 = fibWindowLeg(one, 0, 1);
  ok('4-1 한 봉(양봉) 고저 모두 그 봉 → 상승 처리', l1 && l1.up === true && near(l1.hi, 15) && near(l1.lo, 8), l1 && (l1.up + ' ' + l1.hi + '/' + l1.lo));
  const l2 = fibWindowLeg([C(12, 15, 8, 10)], 0, 1);
  ok('4-2 한 봉(음봉) → 하락 처리', l2 && l2.up === false, l2 && l2.up);
  ok('4-3 0폭(고점=저점)은 그리지 않음', fibWindowLeg([C(100, 100, 100, 100), C(100, 100, 100, 100)], 0, 2) === null, '');
  ok('4-4 고점=저점 한 봉도 null', fibWindowLeg([C(100, 100, 100, 100)], 0, 1) === null, '');

  /* ---------- 5) 창 밖 무시 · 경계 · 깨진 입력 ---------- */
  const Cw = A.concat([C(0, 999, 1, 0)]);
  const lw = fibWindowLeg(Cw, 0, A.length);
  ok('5-1 창 밖 고점(999) 무시', lw && near(lw.hi, 129), lw && lw.hi);
  const lz = fibWindowLeg(A, 10, 21);
  ok('5-2 좁은 창(10~20) 그 창의 고저', lz && near(lz.hi, 129) && near(lz.lo, 98), lz && (lz.hi + '/' + lz.lo));
  ok('5-3 빈 배열 → null', fibWindowLeg([], 0, 10) === null, '');
  ok('5-4 start>end → null', fibWindowLeg(A, 10, 5) === null, '');
  ok('5-5 범위 밖 index clamp', fibWindowLeg(A, -5, 999) !== null, '');
  ok('5-6 깨진 캔들만 → null', fibWindowLeg([null, { h:NaN, l:5 }, { h:5, l:NaN }], 0, 3) === null, '');
  ok('5-7 음수·비숫자 start/end 방어', fibWindowLeg(A, null, undefined) && near(fibWindowLeg(A, null, undefined).hi, 129), '');
  ok('5-8 NaN 없음', (() => { const l = fibWindowLeg(A, 0, A.length); return fibLevels(l).every(o => isNum(o.p)); })(), '');

  /* ---------- 6) 줌/팬 — 창이 바뀌면 다시 계산 ---------- */
  const w0 = fibWindowLeg(A, 0, 10), w1 = fibWindowLeg(A, 0, 21), w2 = fibWindowLeg(A, 10, 21);
  ok('6-1 앞 창(0~9): 최고가 먼저 → 하락', w0 && w0.up === false && near(w0.hi, 105) && near(w0.lo, 91), w0 && (w0.up + ' ' + w0.hi + '/' + w0.lo));
  ok('6-2 전체 창(0~20): 상승', w1 && w1.up === true, w1 && w1.up);
  ok('6-3 뒤 창(10~20): 고저·방향이 창마다 다름', w2 && near(w2.lo, 98) && near(w2.hi, 129) && w2.up === true, w2 && (w2.hi + '/' + w2.lo));
  ok('6-4 창마다 레벨 값도 달라짐', !near(fibLevels(w0)[0].p, fibLevels(w2)[0].p), fibLevels(w0)[0].p + ' vs ' + fibLevels(w2)[0].p);

  /* ---------- 7) 스윙 기준과의 차이 ---------- */
  ok('7-1 12봉 미만 창은 스윙 기준이 못 그림', fibLeg(A, 0, 10) === null, '');
  ok('7-2 같은 창을 화면 기준은 그림', fibWindowLeg(A, 0, 10) !== null, '');
  const sA = fibLeg(A, 0, 21);
  ok('7-3 스윙 기준은 따로 계산(값이 다르거나 재료 부족)', sA === null || !(near(sA.hi, la.hi) && near(sA.lo, la.lo)),
     sA ? (sA.hi + '/' + sA.lo) : 'null');
  const piv = swings(A, 3, 3);
  ok('7-4 스윙 기준은 3봉 확정 피벗을 씀', Array.isArray(piv.highs) && Array.isArray(piv.lows), '');

  /* ---------- 8) 두 칩의 켜짐/꺼짐 (상태 모델) ---------- */
  const saved = {};
  const els = {};
  const mkEl = key => {
    const o = { _on:false, attrs:{} };
    o.classList = { toggle:(n, v) => { o._on = !!v; } };
    o.setAttribute = (k, v) => { o.attrs[k] = v; };
    els[key] = o;
    return o;
  };
  mkEl('#fibToggle'); mkEl('#fibWinToggle');
  const S = { fibOn:false, fibMode:'swing' };
  const gstate = S;
  globalThis.state = gstate;
  globalThis.chart = { legendKey:'x' };
  globalThis.store = (k, v) => { saved[k] = v; };
  globalThis.$ = sel => els[sel] || null;
  globalThis.updateChartHint = () => {};
  globalThis.drawChart = () => { globalThis.__drawn = (globalThis.__drawn || 0) + 1; };
  const press = which => {
    if (which === 'swing'){
      const sameOn = state.fibOn && state.fibMode !== 'window';
      setFibMode('swing', !sameOn);
    } else {
      const sameOn = state.fibOn && state.fibMode === 'window';
      setFibMode('window', !sameOn);
    }
  };
  const lit = () => [els['#fibToggle']._on, els['#fibWinToggle']._on];
  press('swing');
  ok('8-1 피보나치 켜짐', state.fibOn === true && state.fibMode === 'swing', state.fibMode);
  ok('8-2 스윙 칩만 켜짐', JSON.stringify(lit()) === JSON.stringify([true, false]), JSON.stringify(lit()));
  press('window');
  ok('8-3 화면 칩 → 피보나치는 켜진 채 기준만 전환', state.fibOn === true && state.fibMode === 'window', state.fibMode);
  ok('8-4 두 칩이 동시에 켜지지 않음', JSON.stringify(lit()) === JSON.stringify([false, true]), JSON.stringify(lit()));
  ok('8-5 전환도 저장됨', saved['maeyo.fib.on.v1'] === true && saved['maeyo.fib.mode.v1'] === 'window', JSON.stringify(saved));
  press('window');
  ok('8-6 켜진 칩을 다시 누르면 꺼짐', state.fibOn === false && JSON.stringify(lit()) === JSON.stringify([false, false]), state.fibOn);
  press('window');
  ok('8-7 꺼진 뒤 누르면 그 기준으로 켜짐', state.fibOn === true && state.fibMode === 'window', state.fibMode);
  press('swing');
  ok('8-8 스윙 칩 → 기준 전환(동시 켜짐 없음)', state.fibMode === 'swing' && JSON.stringify(lit()) === JSON.stringify([true, false]), JSON.stringify(lit()));
  ok('8-9 누를 때마다 다시 그림·안내 갱신', globalThis.__drawn === 5 && chart.legendKey === '', globalThis.__drawn);

  return out;
};
"""

ctx = quickjs.Context()
ctx.eval(PRELUDE)
for name, src in (('SWING', SWING), ('FIB', FIB), ('HILO', HILO), ('TOGGLE', TOGGLE)):
    ctx.eval(src)
ctx.eval(DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
fails = [r for r in res if not r['pass']]
for r in res:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print()
print('%d/%d passed' % (len(res) - len(fails), len(res)))
sys.exit(1 if fails else 0)
