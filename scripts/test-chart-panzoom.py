#!/usr/bin/env python3
"""차트 가로 줌(휠·핀치·버튼)·좌우 드래그 과거 팬 테스트 (2026-11-30 · 이슈 #57)
   실행: python3 scripts/test-chart-panzoom.py

   · 요청(성훈님, 2026-11-30): "코인 가로도 줄였다 늘렸다 하게 해주고 옆으로 드래그하면
     과거차트도 다 볼 수 있게해줘"
   · 확인하는 것
     1) 줌 상한 — 불러온 봉 수와 «봉 폭 1px» 중 작은 쪽, 최소 20봉
     2) 창 계산 — [0, n] clamp, 오른쪽 끝이 창 크기보다 작으면 왼쪽에 붙음
     3) open time 앵커 — viewEndT ↔ 인덱스 왕복, 없는 봉이면 최신
     4) 앵커 줌 — 커서 밑 봉이 줌 후에도 같은 화면 위치(±1봉), 최신에서는 오른쪽 끝 고정
     5) 휠 — 위로 굴리면 확대(봉 수 ↓), 아래로 굴리면 축소, 하한·상한·NaN
     6) 팬 — 오른쪽으로 끌면 과거, [0, n] clamp, step 0·NaN 은 무시
     7) 제스처 판정 — 가로 우세만 팬, 모바일 세로는 페이지 스크롤에 양보
     8) 병합 — t 기준 중복 제거·정렬·새 값 우선·보관 상한
     9) 과거 로딩 판정 — 왼쪽 20봉 이내에서만, 요청 중·같은 endTime 재요청 금지
    10) 화면 연결 — `최신` 버튼 표시, drawChart 의 lastIdx(최신가 vs 창 끝) 분리,
        과거를 볼 때 FUT=0·예상경로 숨김, 리플레이 미니 차트 무변경
"""
import sys, json, quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


XW = block('/* ------------------- 가로 창 · 과거 팬 · 앵커 줌',
           'function chartInit(){', '가로 창')
DRAW = block('function drawChart(){', '/* ------------------------- data flow', 'drawChart')
INIT = block('function chartInit(){', 'function drawChart(){', 'chartInit')
FLOW = block('/* ------------------------- data flow', '/* ------------------------- 진입 기록', 'data flow')

# ---- 구조(계약) 확인: 고친 자리가 실제로 그 자리에 있는지 ----
for fn in ('xzoomMaxBars', 'xwindow', 'xviewEndT', 'xviewEndIdx', 'xatLatest', 'xzoomAt', 'xzoomWindow',
           'xzoomWheel', 'xpanBy', 'xgestureMode', 'xmergeCandles', 'xloadPlan'):
    assert 'function ' + fn + '(' in XW, '순수 함수 %s 가 없습니다' % fn
assert 'function xsetWindow(' in XW and 'function applyPanUi(' in XW and 'function xtoLatest(' in XW, \
    '창 적용·`최신` 함수가 없습니다'
assert 'state.viewEndT = null' in XW and 'xviewEndT(cs, win.end)' in XW, \
    'viewEndT 갱신이 없습니다'
assert "const XCANDLE_CAP = 3000;" in XW, '보관 상한(3,000봉)이 없습니다'

# drawChart — 오른쪽 끝이 viewEndT, 최신가/창 끝 분리, 과거일 때 FUT=0
assert 'const endIdx = xviewEndIdx(cs, state.viewEndT);' in DRAW, 'drawChart 가 viewEndT 를 쓰지 않습니다'
assert 'const win = xwindow(cs.length, visBars, endIdx);' in DRAW, '창 계산이 xwindow 로 모이지 않았습니다'
assert 'const lastIdx = atLatest ? cs.length - 1 : end - 1;' in DRAW, \
    '최신가(cs.length-1)와 창 끝(end-1)이 분리되지 않았습니다'
# FUT 는 가설선뿐 아니라 «자동1선» 예상 경로에도 필요합니다(2026-12-14) — 과거를 볼 때는 둘 다 0.
assert 'atLatest) ? 28 : 0;' in DRAW and 'state.showLines' in DRAW and 'state.auto1On && a1Proj' in DRAW, \
    '과거를 볼 때 미래 예상 칸(FUT)이 남아 있습니다'  # 가설선·자동1선 둘 다 atLatest 에서만 FUT 를 씁니다
assert 'const FUT = (((proj && state.showLines) || (state.auto1On && a1Proj)) && atLatest) ? 28 : 0;' in DRAW, \
    'FUT 조건이 가설선·자동1선을 함께 보지 않습니다'
assert 'const last = cs[lastIdx];' in DRAW, '현재가 배지가 창 끝 봉을 씁니다'
assert 'const priceY = Y(cs[lastIdx].c);' in DRAW, '가설선 이름표 회피가 최신가를 쓰지 않습니다'
assert 'if (proj && state.showLines && atLatest){' in DRAW, '과거를 볼 때 예상경로가 그려집니다'
assert 'const lastC = cs[lastIdx].c;' in DRAW, '예상경로 시작가가 최신가가 아닙니다'
assert 'applyPanUi();' in DRAW, 'drawChart 가 `최신` 버튼 상태를 갱신하지 않습니다'
assert '과거 불러오는 중' in DRAW, '과거 로딩 표시가 없습니다'

# chartInit — 임계값 전 pick 금지, 팬·휠·핀치·더블클릭 최신 복귀
DOWN = INIT[INIT.find("canvas.addEventListener('pointerdown'"):INIT.find("canvas.addEventListener('pointermove'")]
assert 'pick(' not in DOWN, 'pointerdown 에서 곧바로 pick 을 부릅니다(짧은 탭·팬 구분 없음)'
assert "canvas.addEventListener('wheel'" in INIT and "{ passive: false }" in INIT, '휠 핸들러가 없습니다'
assert 'xzoomWheel(' in INIT and 'xzoomWindow(' in INIT and 'xpanBy(' in INIT, '휠이 줌·팬 순수 함수를 쓰지 않습니다'
assert 'xgestureMode(' in INIT and 'XPAN_THRESHOLD' in INIT, '팬 임계값 판정이 없습니다'
assert 'pinch' in INIT and 'pinchInfo' in INIT, '두 손가락 핀치가 없습니다'
assert "ev.pointerType !== 'mouse'" in INIT, '터치/마우스 구분이 없습니다'
assert 'xtoLatest()' in INIT, '더블클릭·더블탭 최신 복귀가 없습니다'
assert 'xsetWindow(xpanBy(' in INIT, '드래그 팬이 창을 옮기지 않습니다'
assert 'if (yzoomAxisHit(g, p.x, p.y)) return;' in INIT, '가격축 휠이 세로 배율 자리를 침범합니다'

# HTML — `최신` 버튼·힌트·가로 스크롤 양보
assert '<button class="mini xlab" id="toLatest" type="button" aria-label="최신 봉으로" title="최신 봉으로" hidden>▶|</button>' in HTML, \
    '`최신` 버튼이 기본 숨김으로 렌더되지 않습니다'
assert '.mini.xlab[hidden]{display:none}' in HTML, '`최신` 버튼 hidden 이 display:grid 에 먹히지 않습니다'
assert "if ($('#toLatest')) $('#toLatest').addEventListener('click', xtoLatest);" in HTML, \
    '`최신` 버튼 핸들러가 없습니다'
assert '휠=가로 확대' in HTML and '끌기=좌우·상하' in HTML, '차트 힌트에 가로 줌·팬 안내가 없습니다'
assert 'touch-action:pan-y' in HTML, '모바일 세로 스크롤 양보(touch-action:pan-y)가 사라졌습니다'

# 데이터 흐름 — endTime 지원·15초 갱신 병합·종목/봉 전환 초기화
assert 'async function fetchCandles(inst, bar, limit, endTime){' in HTML, 'fetchCandles 에 endTime 인자가 없습니다'
assert "'&endTime=' + Math.floor(endTime)" in HTML, 'klines endTime 파라미터가 없습니다'
assert 'state.candles = xmergeCandles(state.candles || [], r[1].value, XCANDLE_CAP);' in FLOW, \
    '15초 갱신(refreshTick)이 과거 봉을 병합하지 않습니다'
assert FLOW.count('state.viewEndT = null') >= 2, '종목·봉 전환에서 창이 최신으로 돌아가지 않습니다'
assert 'fetchCandles(sym, bar, XLOAD_LIMIT, plan.endTime)' in XW, '과거 봉 요청에 endTime 이 없습니다'

# 손대면 안 되는 곳 — 리플레이 미니 차트·SVG 미니 차트
rpl = block('function rplDraw(){', '\nfunction setPage(', 'rplDraw')
assert 'viewEndT' not in rpl and 'xzoom' not in rpl and 'xpanBy' not in rpl, '리플레이 미니 차트를 건드렸습니다'
assert 'viewEndT' not in block('function vizSvg(', '\nfunction renderEvents', 'viz')

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function clamp(v, a, b){ return Math.max(a, Math.min(b, v)); }
function store(){ return null; }
function kst(ts, withDate){ return '11/20 03:00'; }
const state = {};
const chart = {};
let drawCalls = 0;
function drawChart(){ drawCalls++; }
function fetchCandles(){ return Promise.resolve([]); }
function safeMsg(e){ return String(e && e.message ? e.message : e); }
function mkBtn(){
  return { hidden:true, title:'', attrs:{}, classes:{},
           classList:{ toggle(k, on){ this.owner.classes[k] = !!on; }, owner:null },
           setAttribute(k, v){ this[k] = v; } };
}
const BTN = mkBtn(); BTN.classList.owner = BTN;
function $(){ return BTN; }
"""

DRIVER = r"""
__run = function(){
  const out = [];
  const ok = (name, pass, extra) => out.push({ name:name, pass:!!pass, extra:extra == null ? '' : String(extra) });
  const mk = (n, t0, step) => {
    const cs = [];
    for (let i = 0; i < n; i++) cs.push({ t:(t0 == null ? 1000 : t0) + (step == null ? 1 : step) * i, o:100 + i, h:101 + i, l:99 + i, c:100.5 + i, v:10, conf:true });
    return cs;
  };
  const CS = mk(200, 1000, 1);            /* t = 1000 … 1199 */
  const same = (w, s, e, v) => w && w.start === s && w.end === e && (v == null || w.vis === v);

  /* 1) 줌 상한 — 봉 폭 1px 보장 상한과 불러온 봉 수 중 작은 쪽 */
  ok('1-1 200봉·300px → 185봉(1px 상한)', xzoomMaxBars(200, 300, 0) === 185, xzoomMaxBars(200, 300, 0));
  ok('1-2 50봉은 전체까지', xzoomMaxBars(50, 300, 0) === 50, xzoomMaxBars(50, 300, 0));
  ok('1-3 3000봉·320px', xzoomMaxBars(3000, 320, 0) === 197, xzoomMaxBars(3000, 320, 0));
  ok('1-4 미래 28칸을 빼고', xzoomMaxBars(3000, 320, 28) === 169, xzoomMaxBars(3000, 320, 28));
  ok('1-5 areaW 없음 → 320 기준', xzoomMaxBars(200, 0, 0) === 197, xzoomMaxBars(200, 0, 0));
  ok('1-6 5봉은 5', xzoomMaxBars(5, 300, 0) === 5);
  ok('1-7 0봉은 1(0으로 나누지 않음)', xzoomMaxBars(0, 300, 0) === 1);
  ok('1-8 NaN 은 1', xzoomMaxBars(NaN, 300, 0) === 1);
  ok('1-9 좁은 화면도 최소 20봉', xzoomMaxBars(200, 10, 0) === 20, xzoomMaxBars(200, 10, 0));

  /* 2) 창 계산 */
  ok('2-1 최신 — 오른쪽 끝에 붙음', same(xwindow(200, 90, 200), 110, 200, 90));
  ok('2-2 과거 — end 기준 왼쪽으로', same(xwindow(200, 90, 100), 10, 100, 90));
  ok('2-3 창보다 작은 end 는 왼쪽에 붙음', same(xwindow(200, 90, 50), 0, 90, 90));
  ok('2-4 창이 전체보다 크면 전체', same(xwindow(200, 500, 200), 0, 200, 200));
  ok('2-5 end 0 → 왼쪽', same(xwindow(200, 90, 0), 0, 90, 90));
  ok('2-6 end NaN → 최신', same(xwindow(200, 90, NaN), 110, 200, 90));
  ok('2-7 봉 없음 → 빈 창', same(xwindow(0, 90, 200), 0, 0, 0));
  ok('2-8 vis 0·음수 → 기본 90', same(xwindow(200, 0, 200), 110, 200, 90) && same(xwindow(200, -5, 200), 110, 200, 90));
  ok('2-9 음수 end → 왼쪽', same(xwindow(200, 90, -50), 0, 90, 90));
  ok('2-10 n 초과 end → 최신', same(xwindow(200, 90, 250), 110, 200, 90));
  ok('2-11 항상 start >= 0 && end <= n', [[3,2,3],[200,90,10],[200,90,200],[1,90,1]].every(a => {
      const w = xwindow(a[0], a[1], a[2]); return w.start >= 0 && w.end <= a[0] && w.end - w.start === w.vis;
    }));

  /* 3) open time 앵커 */
  ok('3-1 창 끝 봉의 open time', xviewEndT(CS, 120) === 1119, xviewEndT(CS, 120));
  ok('3-2 최신이면 null', xviewEndT(CS, 200) === null);
  ok('3-3 end 0 은 null', xviewEndT(CS, 0) === null && xviewEndT(CS, -3) === null);
  ok('3-4 빈 배열·NaN 은 null', xviewEndT([], 5) === null && xviewEndT(CS, NaN) === null);
  ok('3-5 open time → 인덱스', xviewEndIdx(CS, 1119) === 120, xviewEndIdx(CS, 1119));
  ok('3-6 null 이면 최신 인덱스', xviewEndIdx(CS, null) === 200 && xviewEndIdx(CS, undefined) === 200);
  ok('3-7 없는 봉이면 최신', xviewEndIdx(CS, 999999) === 200 && xviewEndIdx(CS, 100) === 200);
  ok('3-8 빈 배열 → 0', xviewEndIdx([], 5) === 0);
  ok('3-9 왕복 보존', xviewEndT(CS, xviewEndIdx(CS, 1150)) === 1150, xviewEndT(CS, xviewEndIdx(CS, 1150)));
  ok('3-10 atLatest', xatLatest(200, 200) === true && xatLatest(199, 200) === false && xatLatest(NaN, 200) === false);

  /* 4) 앵커 줌 — 커서 밑 봉이 제자리 */
  const z1 = xzoomAt(110, 90, 150, 45, 200);
  const frac0 = (150 - 110 + 0.5) / 90, frac1 = (150 - z1.start + 0.5) / z1.vis;
  ok('4-1 줌인 — 봉 수 절반', z1.vis === 45, JSON.stringify(z1));
  ok('4-2 줌인 — 앵커 봉이 같은 위치(±1봉)', Math.abs(frac0 - frac1) <= 1 / (2 * 45) + 1e-9,
     'before=' + frac0.toFixed(4) + ' after=' + frac1.toFixed(4));
  ok('4-3 줌인 — 앵커가 창 안에 남음', z1.start <= 150 && z1.end > 150, JSON.stringify(z1));
  const z2 = xzoomAt(10, 90, 50, 180, 200);
  ok('4-4 줌아웃 — 창이 데이터 밖으로 안 나감', z2.start === 0 && z2.vis === 180, JSON.stringify(z2));
  ok('4-5 줌아웃 — 앵커 포함', z2.start <= 50 && z2.end > 50);
  const z3 = xzoomAt(110, 90, 199, 180, 200);
  ok('4-6 최신에서 줌아웃 — 오른쪽 끝이 최신에 붙음', z3.end === 200, JSON.stringify(z3));
  const z4 = xzoomAt(110, 90, 150, 999, 200);
  ok('4-7 봉 수 초과 요청 — 전체', z4.vis === 200 && z4.start === 0 && z4.end === 200, JSON.stringify(z4));
  const z5 = xzoomAt(110, 90, NaN, 90, 200);
  ok('4-8 앵커 NaN — 창 가운데 기준·변화 없음', z5.start === 110 && z5.end === 200, JSON.stringify(z5));
  ok('4-9 봉 없음 → 빈 창', same(xzoomAt(0, 90, 0, 45, 0), 0, 0, 0));
  ok('4-10 newVis 0 은 무시', xzoomAt(110, 90, 150, 0, 200).vis === 90);
  ok('4-11 앵커가 창 밖이면 창 안으로 clamp', (() => { const w = xzoomAt(110, 90, 5, 45, 200); return w.start <= 110 && w.end >= 111; })(), JSON.stringify(xzoomAt(110, 90, 5, 45, 200)));

  /* 4b) 줌 결과 창 — 최신이면 오른쪽 끝 고정, 과거면 앵커 */
  const zw1 = xzoomWindow(110, 90, 150, 45, 200);
  ok('4b-1 최신에서 줌인 — 오른쪽 끝 유지', zw1.end === 200 && zw1.vis === 45, JSON.stringify(zw1));
  const zw2 = xzoomWindow(110, 90, 150, 180, 200);
  ok('4b-2 최신에서 줌아웃 — 오른쪽 끝 유지', zw2.end === 200 && zw2.vis === 180 && zw2.start === 20, JSON.stringify(zw2));
  const zw3 = xzoomWindow(20, 90, 60, 45, 200);       /* 창 20~110 = 과거 */
  const fr0 = (60 - 20 + 0.5) / 90;
  ok('4b-3 과거에서 줌인 — 앵커 봉 제자리', Math.abs((60 - zw3.start + 0.5) / zw3.vis - fr0) <= 1 / (2 * 45) + 1e-9,
     JSON.stringify(zw3) + ' frac=' + fr0.toFixed(4));
  ok('4b-4 과거에서 줌인 — 최신으로 안 튀어오름', zw3.end < 200, zw3.end);
  ok('4b-5 봉 없음', same(xzoomWindow(0, 90, 0, 45, 0), 0, 0, 0));
  ok('4b-6 start NaN 이면 최신 기준', xzoomWindow(NaN, 90, 150, 45, 200).end === 200);

  /* 5) 휠 */
  ok('5-1 위로 굴리면 확대(봉 수 ↓)', xzoomWheel(90, -100, 20, 185) === 72, xzoomWheel(90, -100, 20, 185));
  ok('5-2 아래로 굴리면 축소(봉 수 ↑)', xzoomWheel(90, 100, 20, 185) === 112, xzoomWheel(90, 100, 20, 185));
  ok('5-3 deltaY 0 은 그대로', xzoomWheel(90, 0, 20, 185) === 90);
  ok('5-4 하한 20봉', xzoomWheel(24, -100, 20, 185) === 20, xzoomWheel(24, -100, 20, 185));
  ok('5-5 상한 185봉', xzoomWheel(180, 100, 20, 185) === 185, xzoomWheel(180, 100, 20, 185));
  ok('5-6 NaN 은 그대로', xzoomWheel(90, NaN, 20, 185) === 90);
  ok('5-7 큰 delta 는 ±240 으로 제한', xzoomWheel(90, -1000, 20, 185) === 53, xzoomWheel(90, -1000, 20, 185));
  ok('5-8 아주 작은 delta 는 변화 없음', xzoomWheel(90, -1, 20, 185) === 90);
  ok('5-9 위/아래 대칭', Math.abs(xzoomWheel(90, -100, 20, 185) * xzoomWheel(90, 100, 20, 185) - 90 * 90) <= 90, xzoomWheel(90, -100, 20, 185) + '/' + xzoomWheel(90, 100, 20, 185));
  ok('5-10 vis 0 이면 기본 90', xzoomWheel(0, -100, 20, 185) === 72);
  ok('5-11 minV>maxV 여도 안 터짐', isNum(xzoomWheel(90, -100, 300, 20)));

  /* 6) 팬 */
  const p1 = xpanBy(110, 90, 200, 40, 2);
  ok('6-1 오른쪽으로 끌면 과거(20봉)', p1.start === 90 && p1.end === 180, JSON.stringify(p1));
  ok('6-2 왼쪽으로 끌면 최신 쪽', xpanBy(110, 90, 200, -40, 2).start === 110);
  ok('6-3 최신에서 더 끌어도 최신 유지', (() => { const w = xpanBy(110, 90, 200, -1000, 2); return w.end === 200 && w.start === 110; })());
  ok('6-4 과거 끝에서 더 끌어도 0 유지', (() => { const w = xpanBy(10, 90, 200, 10000, 2); return w.start === 0 && w.end === 90; })());
  ok('6-5 step 0 이면 이동 없음', xpanBy(110, 90, 200, 40, 0).start === 110);
  ok('6-6 NaN dx 는 이동 없음', xpanBy(110, 90, 200, NaN, 2).start === 110);
  ok('6-7 1px 미만은 이동 없음', xpanBy(110, 90, 200, 0.9, 2).start === 110);
  ok('6-8 작은 step — 한 번에 많이', xpanBy(110, 90, 200, -40, 0.5).start === 110);
  ok('6-9 봉 없음 → 빈 창', same(xpanBy(0, 90, 0, 40, 2), 0, 0, 0));
  ok('6-10 항상 [0, n] clamp', [[10,90,200,9999,1],[110,90,200,-9999,1],[0,200,200,50,3]].every(a => {
      const w = xpanBy(a[0], a[1], a[2], a[3], a[4]); return w.start >= 0 && w.end <= a[2] && w.end - w.start === w.vis;
    }));

  /* 7) 제스처 판정 */
  ok('7-1 3px 는 아직 없음', xgestureMode(3, 2) === '');
  ok('7-2 8px 가로 → 팬', xgestureMode(8, 2) === 'pan');
  ok('7-3 왼쪽으로도 팬', xgestureMode(-9, 3) === 'pan');
  ok('7-4 모바일 세로 → 양보(빈 값)', xgestureMode(2, 8, { touch:true }) === '');
  ok('7-5 마우스 세로 → hover', xgestureMode(2, 8, { touch:false }) === 'hover');
  ok('7-6 가로=세로면 팬', xgestureMode(7, 7) === 'pan');
  ok('7-7 6px 는 임계값 미만', xgestureMode(6, 3) === '');
  ok('7-8 임계값 조절', xgestureMode(4, 1, { thresh:3 }) === 'pan');
  ok('7-9 NaN 은 빈 값', xgestureMode(NaN, NaN) === '');
  ok('7-10 undefined 도 안 터짐', xgestureMode(undefined, undefined) === '');

  /* 8) t 기준 병합 */
  const A = [{t:1, c:1}, {t:2, c:2}, {t:3, c:3}];
  const B = [{t:3, c:99}, {t:4, c:4}];
  const M = xmergeCandles(A, B, 3000);
  ok('8-1 겹치는 봉 하나로', M.length === 4, M.length);
  ok('8-2 새 값이 이김', M.filter(c => c.t === 3)[0].c === 99);
  ok('8-3 오름차순 정렬', M.every((c, i) => i === 0 || M[i - 1].t < c.t));
  ok('8-4 원본 불변', A.length === 3 && A[2].c === 3);
  const M2 = xmergeCandles(M, [], 3000);
  ok('8-5 빈 추가는 그대로', M2.length === 4);
  const M3 = xmergeCandles(null, B, 3000);
  ok('8-6 null·undefined 입력', M3.length === 2);
  const M4 = xmergeCandles([{t:1,c:1},{t:2,c:2},{t:3,c:3}], [{t:9,c:9}], 3);
  ok('8-7 보관 상한 — 오래된 쪽부터 버림', M4.length === 3 && M4[0].t === 2 && M4[2].t === 9, JSON.stringify(M4.map(c => c.t)));
  const M5 = xmergeCandles([{t:NaN,c:1}, null, {t:5,c:5}], [{t:6,c:6}, {}], 3000);
  ok('8-8 이상한 항목은 건너뜀', M5.length === 2 && M5[0].t === 5, JSON.stringify(M5.map(c => c.t)));
  const M6 = xmergeCandles([{t:1000,c:1}], [{t:1000,c:2}], 0);
  ok('8-9 cap 0 이면 기본 상한', M6.length === 1 && M6[0].c === 2);
  ok('8-10 새 봉이 오면 길이 증가', xmergeCandles(mk(200, 1000, 1), mk(200, 1100, 1), 3000).length === 300);

  /* 9) 과거 로딩 판정 */
  ok('9-1 왼쪽에서 멀면 요청 없음', xloadPlan(CS, 100, null).need === false && xloadPlan(CS, 100, null).reason === 'far');
  ok('9-2 왼쪽 끝 20봉 이내 → 요청', xloadPlan(CS, 20, null).need === true && xloadPlan(CS, 20, null).endTime === 999,
     JSON.stringify(xloadPlan(CS, 20, null)));
  ok('9-3 endTime = 첫 봉 - 1', xloadPlan(CS, 0, null).endTime === CS[0].t - 1);
  ok('9-4 21봉은 아직 멀다', xloadPlan(CS, 21, null).need === false);
  ok('9-5 요청 중에는 안 보냄', xloadPlan(CS, 0, { loading:true }).need === false && xloadPlan(CS, 0, { loading:true }).reason === 'loading');
  ok('9-6 과거 없음(done) 이면 안 보냄', xloadPlan(CS, 0, { done:true }).need === false);
  ok('9-7 같은 endTime 재요청 금지', xloadPlan(CS, 0, { endTime:999 }).need === false && xloadPlan(CS, 0, { endTime:999 }).reason === 'tried');
  ok('9-8 더 과거 endTime 이면 다시 요청', xloadPlan(CS, 0, { endTime:900 }).need === true);
  /* 과거를 500봉 더 받으면 첫 봉이 더 과거로 가고 endTime 은 작아집니다 — 앞선(큰) endTime 기록이 다음 로딩을 막으면 안 됩니다 */
  const CS2 = mk(200, 500, 1);                 /* t = 500…699 → endTime 499 */
  ok('9-8b 앞선 성공 기록(큰 endTime)은 다음 로딩을 막지 않음', xloadPlan(CS2, 0, { endTime:999 }).need === true,
     JSON.stringify(xloadPlan(CS2, 0, { endTime:999 })));
  ok('9-9 실패 후 endTime 비우면 재시도', xloadPlan(CS, 0, { endTime:null, loading:false }).need === true);
  ok('9-10 봉 없음', xloadPlan([], 0, null).need === false && xloadPlan([], 0, null).reason === 'empty');
  ok('9-11 시간 없는 봉', xloadPlan([{t:NaN}], 0, null).need === false && xloadPlan([{t:NaN}], 0, null).reason === 'notime');
  ok('9-12 start NaN 은 요청 없음', xloadPlan(CS, NaN, null).need === false);

  /* 10) 화면 연결 — 창 적용·`최신` 버튼 */
  state.candles = CS; state.zoom = 90; state.viewEndT = null; state.pastLoad = null;
  chart.geo = null;
  xsetWindow(xwindow(200, 60, 120));
  ok('10-1 창 적용 — state.zoom', state.zoom === 60, state.zoom);
  ok('10-2 창 적용 — viewEndT 가 창 끝 봉', state.viewEndT === 1119, state.viewEndT);
  ok('10-3 과거면 `최신` 버튼 보임', BTN.hidden === false && BTN.classes.on === true);
  ok('10-4 버튼 안내에 과거·창 끝', /과거/.test(BTN.title) && /창 끝/.test(BTN.title), BTN.title);
  xsetWindow(xwindow(200, 60, 200));
  ok('10-5 최신이면 viewEndT null', state.viewEndT === null);
  ok('10-6 최신이면 `최신` 버튼 숨김', BTN.hidden === true && BTN.classes.on === false);
  chart.geo = { start:10, end:60 };
  applyPanUi();
  ok('10-7 geo 기준으로도 판정', BTN.hidden === false && /과거/.test(BTN.title));
  chart.geo = { start:140, end:200 };
  applyPanUi();
  ok('10-8 geo 최신이면 숨김', BTN.hidden === true);
  chart.geo = null; state.viewEndT = 1119;
  xtoLatest();
  ok('10-9 `최신` — viewEndT 비움', state.viewEndT === null && BTN.hidden === true);
  ok('10-10 `최신` — 다시 그리기', drawCalls > 0, drawCalls);
  chart.geo = { start:110, end:200, step:2, areaW:300 };
  ok('10-11 지금 창 읽기', (() => { const w = xwinNow(); return w.start === 110 && w.end === 200 && w.vis === 90; })());
  chart.geo = null; state.zoom = 45; state.viewEndT = null;
  ok('10-12 geo 없으면 최신·state.zoom', (() => { const w = xwinNow(); return w.start === 155 && w.end === 200 && w.vis === 45; })(), JSON.stringify(xwinNow()));

  return out;
};
"""

ctx = quickjs.Context()
ctx.set_memory_limit(400 * 1024 * 1024)
ctx.eval(PRELUDE)
ctx.eval(XW)
ctx.eval(DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
fails = [r for r in res if not r['pass']]
for r in res:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print()
print('%d/%d passed' % (len(res) - len(fails), len(res)))
sys.exit(1 if fails else 0)
