#!/usr/bin/env python3
"""차트 마우스 드래그 패닝 테스트 (2026-12-17)
   실행: python3 scripts/test-chart-dragpan.py

   · 요청(성훈님, 2026-12-17): "차트에서 마우스 클릭 후 좌우 드래그하면 차트가 좌우로 이동하게 해줘
     (복기 차트까지). 터치 드래그·줌·클릭·타점·피보나치·체크리스트는 그대로."
   · 확인하는 것
     1) 제스처 판정 — 마우스 세로 흔들림이 팬을 잡아먹지 않음(noHover), 터치·기본 동작 불변
     2) 복기 차트 창 계산 — «전체» 기본, 봉 수·끝 인덱스 clamp, 빈 캔들
     3) 복기 차트 창 적용 — vis/end 저장 규칙(끝까지 보면 end 비움, 전체면 vis 비움)
     4) 화면 계약 — 왼쪽 버튼만, grab/grabbing 커서, 끄는 동안 글자 선택 차단,
        복기 캔버스의 끌기·휠·핀치·더블클릭 배선, ⤢ 전체 버튼
     5) 큰 차트·복기 차트 상태 분리 — 복기 차트가 큰 차트 창(viewEndT·zoom)을 따라가지 않음
"""
import sys, json, quickjs

HTML = open('index.html', encoding='utf-8').read()
out = []


def ok(name, cond, extra=''):
    out.append({'name': name, 'pass': bool(cond), 'extra': '' if extra else ''})


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


XW = block('/* ------------------- 가로 창 · 과거 팬 · 앵커 줌', 'function chartInit(){', '가로 창')
INIT = block('function chartInit(){', 'function drawChart(){', 'chartInit')
RPLWIN = block('const RPL_MIN_BARS = 20;', '/* 복기 차트 포인터', '복기 창 계산')
RPLBIND = block('function rplBindCanvas(cv){', 'function rplDraw(){', '복기 포인터')
DRAW = block('function rplDraw(){', '\nfunction setPage(', 'rplDraw')
SHEET = block('function rplSheetHtml(e){', '/* 매매근거', 'rplSheetHtml')

# ---------------------------------------------------------------- 1) 제스처
assert 'noHover' in XW, 'xgestureMode 에 noHover 옵션이 없습니다'
assert 'noHover: !pdrag.touch' in INIT, '마우스에서 세로 흔들림을 팬에서 빼지 않습니다'
assert 'anyDir: !pdrag.touch' in INIT, '마우스 세로 끌기를 팬으로 잡지 않습니다(상하 이동, 2026-12-17)'
DOWN = INIT[INIT.find("canvas.addEventListener('pointerdown'"):INIT.find("canvas.addEventListener('pointermove'")]
assert "ev.pointerType === 'mouse' && ev.button !== 0" in DOWN, '마우스 오른쪽·가운데 버튼을 걸러내지 않습니다'
assert 'canvas.classList.add(\'panning\')' in INIT and "canvas.style.cursor = 'grabbing'" in INIT, \
    '끄는 동안 grabbing 커서가 없습니다'
assert "document.body.classList.add('chart-drag')" in INIT and "document.body.classList.remove('chart-drag')" in INIT, \
    '끄는 동안 글자 선택 차단(body.chart-drag)이 없습니다'
assert "canvas.addEventListener('wheel'" in INIT and 'xzoomWheel(' in INIT, '휠 줌이 사라졌습니다'
assert 'yStart(ev)' in INIT and "'ns-resize'" in INIT, '가격축 세로 드래그가 사라졌습니다'
assert 'pick(ev)' in INIT and 'lpTimer' in INIT, '클릭·길게 누르기가 사라졌습니다'

# ---------------------------------------------------------------- 4) 화면 계약
assert '#chart{display:block; width:100%; height:100%; cursor:grab;' in HTML, '#chart 기본 커서가 grab 이 아닙니다'
assert '#chart.panning{cursor:grabbing}' in HTML, '#chart 감싸는 동안 grabbing 커서가 없습니다'
assert 'body.chart-drag, body.chart-drag *{-webkit-user-select:none!important; user-select:none!important}' in HTML, \
    '끄는 동안 페이지 글자 선택을 막는 CSS 가 없습니다'
assert '.rc-wrap canvas{display:block; width:100%; height:100%; cursor:grab; touch-action:pan-y;' in HTML, \
    '복기 캔버스 커서·터치 설정이 없습니다'
assert '.rc-wrap canvas.panning{cursor:grabbing}' in HTML, '복기 캔버스 grabbing 커서가 없습니다'
assert '<canvas id="rplCanvas"' in HTML, '복기 캔버스가 없습니다'
assert 'rplBindCanvas(cv)' in DRAW, 'rplDraw 가 포인터를 붙이지 않습니다'
for ev in ("cv.addEventListener('pointerdown'", "cv.addEventListener('pointermove'", "cv.addEventListener('pointerup'",
           "cv.addEventListener('pointercancel'", "cv.addEventListener('wheel'", "cv.addEventListener('dblclick'"):
    assert ev in RPLBIND, '복기 차트에 %s 가 없습니다' % ev
assert "ev.pointerType === 'mouse' && ev.button !== 0" in RPLBIND, '복기 차트가 오른쪽 버튼을 걸러내지 않습니다'
assert 'setPointerCapture' in RPLBIND, '복기 차트가 포인터를 붙잡지 않습니다(캔버스 밖으로 나가면 끊김)'
assert 'xpanBy(' in RPLBIND and 'xzoomWheel(' in RPLBIND and 'xzoomAt(' in RPLBIND, \
    '복기 차트가 팬·휠·앵커 줌 순수 함수를 쓰지 않습니다'
assert 'xgestureMode(' in RPLBIND and 'noHover: !drag.touch' in RPLBIND, '복기 차트 제스처 판정이 없습니다'
assert 'pinch' in RPLBIND and 'rplSetWin(' in RPLBIND, '복기 차트 핀치·창 적용이 없습니다'
data_fit = 'data-rplfit'
assert data_fit in SHEET, '복기 시트에 ⤢ 전체 버튼이 없습니다'
assert 'rpl.vis ? \'\' : \' hidden\'' in SHEET, '⤢ 전체 버튼이 확대 중에만 보이지 않습니다'
assert "t.hasAttribute('data-rplfit')" in HTML and 'rplSetWin(null)' in HTML, '⤢ 전체 버튼 핸들러가 없습니다'
assert '한 화면에 전 구간' in HTML and '휠·핀치=확대 후 끌어서 이동' in HTML, '복기 차트 안내 문구가 없습니다'
assert '끌기=좌우' in HTML and '더블클릭=전체' in HTML, '확대 중 안내 문구가 없습니다'
# 창 초기화 — 새 기록·봉 주기·닫기
assert HTML.count('rpl.vis = null; rpl.end = null;') >= 3, '새 기록·봉 전환·닫기에서 복기 창이 초기화되지 않습니다'
# 복기 차트가 큰 차트 상태를 따라가지 않음(분리 유지)
assert 'state.viewEndT' not in DRAW and 'state.zoom' not in DRAW, '복기 차트가 큰 차트 창 상태를 따라갑니다'
assert 'viewEndT' not in RPLWIN and 'state.zoom' not in RPLWIN, '복기 창 계산이 큰 차트 상태를 봅니다'

# ---------------------------------------------------------------- 2·3) 순수 로직
PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function clamp(v, a, b){ return Math.max(a, Math.min(b, v)); }
function store(){ return null; }
const state = {};
const chart = {};
function drawChart(){}
function fetchCandles(){ return Promise.resolve([]); }
function xwindow(n, vis, end){
  const cnt = isNum(n) && n > 0 ? Math.round(n) : 0;
  if (!cnt) return { start:0, end:0, vis:0 };
  const bars = clamp(Math.round(isNum(vis) && vis > 0 ? vis : 90), 1, cnt);
  let e = isNum(end) ? Math.round(end) : cnt;
  e = clamp(e, Math.min(bars, cnt), cnt);
  const s = clamp(e - bars, 0, Math.max(0, cnt - bars));
  return { start: s, end: s + bars, vis: bars };
}
const rpl = { e:null, candles:[], vis:null, end:null };
let drawCalls = 0, footCalls = 0;
function rplDraw(){ drawCalls++; }
function rplFoot(){ footCalls++; }
"""

DRIVER = r"""
function __run(){
  const out = [];
  const cs = []; for (let i = 0; i < 200; i++) cs.push({ t: 1000 + i * 60000, o:1, h:2, l:0.5, c:1.5, v:10 });
  const same = (w, a, b, v) => w.start === a && w.end === b && w.vis === v;

  /* 2) 창 계산 */
  out.push({ name:'2-1 vis 없음 — 전 구간', pass: same(rplWinOf(cs, null, null), 0, 200, 200), extra: JSON.stringify(rplWinOf(cs, null, null)) });
  out.push({ name:'2-2 vis 0/음수 — 전 구간', pass: same(rplWinOf(cs, 0, 5), 0, 200, 200) && same(rplWinOf(cs, -3, 5), 0, 200, 200) });
  out.push({ name:'2-3 vis > n — 전 구간', pass: same(rplWinOf(cs, 500, null), 0, 200, 200) });
  out.push({ name:'2-4 vis 50, end 없음 — 오른쪽 끝', pass: same(rplWinOf(cs, 50, null), 150, 200, 50), extra: JSON.stringify(rplWinOf(cs, 50, null)) });
  out.push({ name:'2-5 vis 50, end 120 — 그 창', pass: same(rplWinOf(cs, 50, 120), 70, 120, 50), extra: JSON.stringify(rplWinOf(cs, 50, 120)) });
  out.push({ name:'2-6 end 가 vis 보다 작으면 clamp', pass: (() => { const w = rplWinOf(cs, 50, 10); return w.start === 0 && w.end === 50; })(), extra: JSON.stringify(rplWinOf(cs, 50, 10)) });
  out.push({ name:'2-7 end 가 n 보다 크면 최신', pass: (() => { const w = rplWinOf(cs, 50, 9999); return w.end === 200; })() });
  out.push({ name:'2-8 소수 vis 는 반올림', pass: rplWinOf(cs, 50.6, null).vis === 51 });
  out.push({ name:'2-9 캔들 없음 — 빈 창', pass: same(rplWinOf([], 50, 10), 0, 0, 0) && same(rplWinOf(null, 50, 10), 0, 0, 0) });
  out.push({ name:'2-10 NaN 입력 안전', pass: same(rplWinOf(cs, NaN, NaN), 0, 200, 200) });

  /* 3) 창 적용 */
  rpl.candles = cs; rpl.vis = null; rpl.end = null; drawCalls = 0; footCalls = 0;
  rplSetWin({ start:150, end:200, vis:50 });
  out.push({ name:'3-1 끝까지 보는 창 — end 비움', pass: rpl.vis === 50 && rpl.end === null, extra: JSON.stringify([rpl.vis, rpl.end]) });
  out.push({ name:'3-2 다시 그리기·발치 갱신', pass: drawCalls === 1 && footCalls === 1, extra: drawCalls + '/' + footCalls });
  rplSetWin({ start:70, end:120, vis:50 });
  out.push({ name:'3-3 과거 창 — end 인덱스', pass: rpl.vis === 50 && rpl.end === 120, extra: JSON.stringify([rpl.vis, rpl.end]) });
  rplSetWin({ start:0, end:200, vis:200 });
  out.push({ name:'3-4 전체 창 — vis·end 비움', pass: rpl.vis === null && rpl.end === null, extra: JSON.stringify([rpl.vis, rpl.end]) });
  rplSetWin(null);
  out.push({ name:'3-5 null — 전체 복귀', pass: rpl.vis === null && rpl.end === null });
  rplSetWin({ start:0, end:0, vis:0 });
  out.push({ name:'3-6 빈 창 — 전체 유지', pass: rpl.vis === null && rpl.end === null });
  rpl.candles = [];
  rplSetWin({ start:0, end:10, vis:10 });
  out.push({ name:'3-7 캔들 없음 — vis 비움', pass: rpl.vis === null && rpl.end === null });
  return out;
}
"""

ctx = quickjs.Context()
ctx.set_memory_limit(400 * 1024 * 1024)
ctx.eval(PRELUDE)
ctx.eval(XW)
ctx.eval(RPLWIN)
ctx.eval(DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
fails = [r for r in res if not r['pass']]
for r in res:
    ex = r.get('extra') or ''
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + ex if ex else ''))

# ---------------------------------------------------------------- 1) quickjs 제스처
G = """
function __g(){
  const out = [];
  const t = (name, cond, extra) => out.push({ name:name, pass:!!cond, extra: extra == null ? '' : String(extra) });
  t('1-1 8px 가로 → 팬', xgestureMode(8, 2, { touch:false, noHover:true }) === 'pan');
  t('1-2 마우스 세로 8px — 팬을 잡지 않음(빈 값)', xgestureMode(2, 8, { touch:false, noHover:true }) === '');
  t('1-3 마우스 세로 뒤 가로 — 팬', xgestureMode(9, 8, { touch:false, noHover:true }) === 'pan');
  t('1-4 noHover 없으면 예전처럼 hover', xgestureMode(2, 8, { touch:false }) === 'hover');
  t('1-5 터치 세로 — 양보(빈 값)', xgestureMode(2, 8, { touch:true, noHover:false }) === '');
  t('1-6 6px 는 아직 없음', xgestureMode(6, 3, { touch:false, noHover:true }) === '');
  t('1-7 NaN 안전', xgestureMode(NaN, NaN, { touch:false, noHover:true }) === '');
  /* 2026-12-17 — 마우스는 세로로 끌어도 팬(상하 가격 이동). 터치는 세로 시작이면 페이지 스크롤에 양보 */
  t('1-8 마우스 세로 10px + anyDir → 팬(상하)', xgestureMode(2, 10, { touch:false, noHover:true, anyDir:true }) === 'pan');
  t('1-9 터치 세로 + anyDir → 양보', xgestureMode(2, 10, { touch:true, anyDir:true }) === '');
  t('1-10 anyDir 없으면 예전 그대로(빈 값)', xgestureMode(2, 10, { touch:false, noHover:true }) === '');
  return out;
}
"""
ctx.eval(G)
res2 = json.loads(ctx.eval('JSON.stringify(__g())'))
for r in res2:
    ex = r.get('extra') or ''
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + ex if ex else ''))
fails += [r for r in res2 if not r['pass']]

print()
print('%d/%d passed' % (len(res) + len(res2) - len(fails), len(res) + len(res2)))
sys.exit(1 if fails else 0)
