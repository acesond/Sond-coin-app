#!/usr/bin/env python3
"""차트 상하(가격축) 드래그 팬 테스트 (2026-12-17)
   실행: python3 scripts/test-chart-ypan.py

   · 요청(성훈님, 2026-12-17): "차트 드래그할 때 좌우만이 아니라 상하로도 움직이게 해줘
     (복기 차트까지). 더블클릭하면 원래대로."
   · 확인하는 것
     1) ypanFromDrag 순수 함수 — 아래로 끌면 창이 가격 ↑(그림은 손 따라 ↓), 위로 끌면 반대
     2) 죽은 구간(Y_PAN_DEAD) — 가로 팬 중 4px 안의 세로 흔들림은 움직임 0
     3) 자연스러운 범위 — 창 가운데가 자동 범위 밖으로 나가지 않게 막고, 그 안에서는 자유
     4) NaN·0폭·음수 높이 방지 — 잘못된 입력은 null(예외 없음)
     5) 화면 배선 — 마우스 세로 끌기도 팬(anyDir)·터치 세로 시작은 페이지 스크롤 양보,
        한 번의 drawChart 로 가로·세로 동시 반영, 더블클릭/더블탭/`자동` 복귀
     6) 복기 모달 차트 — rpl.y 로 따로 움직이고, 더블클릭·⤢ 전체에서 함께 초기화
"""
import sys, json, quickjs

HTML = open('index.html', encoding='utf-8').read()
OUT = []


def ok(name, cond, extra=''):
    OUT.append((name, bool(cond), str(extra)))


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


YZ = block('/* ------------------- 세로 가격축 드래그 줌', 'function chartInit(){', '가격축 줌·세로 팬')
INIT = block('function chartInit(){', 'function drawChart(){', 'chartInit')
RPLBIND = block('function rplBindCanvas(cv){', 'function rplDraw(){', '복기 포인터')
RPLDRAW = block('function rplDraw(){', '\nfunction setPage(', 'rplDraw')

# ---------------------------------------------------------------- 5·6) 화면 배선
ok('5-1 ypanFromDrag 가 세로 줌 모듈에 있다', 'function ypanFromDrag(' in YZ and 'const Y_PAN_DEAD' in YZ)
ok('5-2 결과 모양이 기존 수동 범위와 같다(state.yscale = { min, max })',
   'state.yscale = { min: r.min, max: r.max }' in INIT)
ok('5-3 마우스 세로 끌기도 팬(anyDir) — 터치는 켜지 않는다',
   'anyDir: !pdrag.touch' in INIT and 'if (o.anyDir) return \'pan\';' in YZ)
ok('5-4 끌기 시작 시점의 세로 창을 고정한다(누적 오차 없음)', 'ywin: ywinAt()' in INIT and 'const ywinAt = () => {' in INIT)
ok('5-5 가로 팬과 세로 팬이 한 번의 drawChart 로 함께 반영된다',
   INIT.find('state.yscale = { min: r.min, max: r.max }') < INIT.find('xsetWindow(xpanBy(w.start, w.vis, (state.candles || []).length, dx, w.step));'))
ok('5-6 창이 없어도(캔들 영역 밖) 세로만 그린다', 'else if (yk){\n          drawChart();' in INIT)
ok('5-7 더블클릭 — 가로(최신)와 세로(자동) 함께 복귀',
   'yzoomClear();\n    xtoLatest();' in INIT)
ok('5-8 모바일 더블탭 — 가로·세로 함께 복귀', 'yzoomClear(); xtoLatest(); return;' in INIT)
ok('5-9 `자동` 버튼 복귀는 그대로(yzoomClear)', "if ($('#yAutoBtn')) $('#yAutoBtn').addEventListener('click', yzoomClear);" in HTML)
ok('5-10 죽은 구간을 넘어 돌아오면 시작 상태로 되돌린다', 'else if (pdrag.yManual){ state.yscale = pdrag.yBase; }' in INIT)
ok('5-11 복기 차트도 세로 팬을 쓴다', 'rpl.y = { min: r.min, max: r.max }' in RPLBIND and 'ypanFromDrag(yk, dy' in RPLBIND)
ok('5-12 복기 차트 더블클릭 — 전체 + 가격 자동', 'rpl.y = null; rplSetWin(null); });' in RPLBIND)
ok('5-13 복기 ⤢ 전체 — 전체 + 가격 자동', HTML.count('rpl.y = null; rplSetWin(null);') >= 2)
ok('5-14 복기 그리기가 자기 세로 범위를 쓴다', 'yzoomRange(autoMin, autoMax, rpl.y)' in RPLDRAW and 'rpl.geo = { min: min, max: max' in RPLDRAW)
ok('5-15 복기 새 기록·봉 전환·닫기에서도 세로 팬 초기화', HTML.count('rpl.y = null') >= 4)
ok('5-16 복기 안내 문구가 좌우·상하 끌기를 알린다', '끌기=좌우·상하' in HTML)
ok('5-18 힌트 문구도 끌기=좌우·상하·더블클릭 복귀를 알린다', '끌기=좌우·상하' in HTML and '더블클릭=원래대로' in HTML)
ok('5-19 팬 거리는 화면 좌표 — 레이아웃이 밀려도 튀지 않는다', 'const dx = ev.clientX - pdrag.x, dy = ev.clientY - pdrag.y;' in INIT)
ok('5-17 큰 차트 그리드는 min/max 로 눈금을 그린다(축도 함께 이동)',
   'for (let p = Math.ceil(min / gs) * gs; p <= max; p += gs){' in HTML and 'const Y = p => yP + (max - p) / (max - min) * hPrice;' in HTML)

# ---------------------------------------------------------------- 1~4) 순수 함수
PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function clamp(v, a, b){ return Math.max(a, Math.min(b, v)); }
function store(){ return null; }
const state = {};
const chart = {};
let drawCalls = 0;
function drawChart(){ drawCalls++; }
function $(){ return null; }
function mkBtn(){ return { hidden:true, title:'', classList:{ toggle(){} }, setAttribute(){} }; }
"""

DRIVER = r"""
__run = function(){
  const out = [];
  const ok = (n, c, e) => out.push({ name:n, pass:!!c, extra: e == null ? '' : String(e) });
  const base = () => ({ min:900, max:1000, autoMin:890, autoMax:1010, hPrice:200, anchorY:106 });

  /* 1) 방향 — 아래로 끌면 그림이 내려가고 창은 가격 ↑ */
  let r = ypanFromDrag(base(), 0);
  ok('1-1 이동 0 — 그대로', r && r.moved === false && r.min === 900 && r.max === 1000, JSON.stringify(r));
  r = ypanFromDrag(base(), 34);                 /* (34-4)=30px → 30/200*100 = 15 */
  ok('1-2 아래로 34px — 창이 위(가격 ↑)로 15', r && Math.abs(r.shift - 15) < 1e-9 && r.moved === true,
     'shift=' + (r && r.shift));
  ok('1-3 창 폭은 그대로(확대·축소 아님)', r && Math.abs((r.max - r.min) - 100) < 1e-9);
  const up = ypanFromDrag(base(), -34);
  ok('1-4 위로 34px — 반대로 15', up && Math.abs(up.shift + 15) < 1e-9, 'shift=' + (up && up.shift));
  ok('1-5 위·아래 크기가 같다', Math.abs((r.shift || 0) + (up.shift || 0)) < 1e-9);

  /* 2) 죽은 구간 — 작은 흔들림은 0 */
  ok('2-1 +4px 는 움직이지 않음', ypanFromDrag(base(), 4).moved === false);
  ok('2-2 -4px 도 움직이지 않음', ypanFromDrag(base(), -4).moved === false);
  ok('2-3 +5px 는 1px 만큼만', Math.abs(ypanFromDrag(base(), 5).shift - 0.5) < 1e-9, ypanFromDrag(base(), 5).shift);
  ok('2-4 죽은 구간 값을 바꿀 수 있다', Math.abs(ypanFromDrag(base(), 20, { dead: 0 }).shift - 10) < 1e-9,
     ypanFromDrag(base(), 20, { dead: 0 }).shift);

  /* 3) 자연스러운 범위 — 가운데가 자동 범위 밖으로 나가지 않음 */
  const far = ypanFromDrag(base(), 1000);
  ok('3-1 아래로 아무리 끌어도 가운데 ≤ 자동 최고(1010)', (far.max + far.min) / 2 <= 1010 + 1e-9,
     ((far.max + far.min) / 2));
  ok('3-2 그때 창 폭은 그대로', Math.abs((far.max - far.min) - 100) < 1e-9);
  const farUp = ypanFromDrag(base(), -1000);
  ok('3-3 위로 아무리 끌어도 가운데 ≥ 자동 최저(890)', (farUp.max + farUp.min) / 2 >= 890 - 1e-9,
     ((farUp.max + farUp.min) / 2));
  const narrow = ypanFromDrag({ min:940, max:960, autoMin:890, autoMax:1010, hPrice:200 }, 4000);
  ok('3-4 좁게 확대한 상태 — 가운데까지만 가고 멈춘다', Math.abs((narrow.max + narrow.min) / 2 - 1010) < 1e-9,
     JSON.stringify(narrow));
  const noAuto = ypanFromDrag({ min:900, max:1000, hPrice:200 }, 34);
  ok('3-5 자동 범위가 없으면 막지 않는다', noAuto && Math.abs(noAuto.shift - 15) < 1e-9);

  /* 4) 잘못된 입력 */
  ok('4-1 drag 없음 → null', ypanFromDrag(null, 10) === null);
  ok('4-2 dy NaN → null', ypanFromDrag(base(), NaN) === null);
  ok('4-3 높이 0 → null', ypanFromDrag({ min:900, max:1000, hPrice:0 }, 10) === null);
  ok('4-4 뒤집힌 범위 → null', ypanFromDrag({ min:1000, max:900, hPrice:200 }, 10) === null);
  ok('4-5 NaN 범위 → null', ypanFromDrag({ min:NaN, max:1000, hPrice:200 }, 10) === null);
  const tiny = ypanFromDrag({ min:0.1, max:0.2, autoMin:0.1, autoMax:0.2, hPrice:1 }, -999);
  ok('4-6 소수 가격(DOGE)도 유한값', tiny && isFinite(tiny.min) && isFinite(tiny.max) && tiny.max > tiny.min,
     JSON.stringify(tiny));
  ok('4-7 어떤 입력에도 NaN 없음', [far, farUp, narrow, tiny].every(v => v && isNum(v.min) && isNum(v.max) && v.max > v.min));
  const huge = ypanFromDrag(base(), 1e9);
  ok('4-8 극단값에도 폭 유지·유한', huge && isFinite(huge.min) && Math.abs((huge.max - huge.min) - 100) < 1e-6,
     JSON.stringify(huge));

  /* ---- 실제 ETH 제보 상황 — 1,400~1,433.9 창을 24px 끌면 눈금이 따라 움직인다 */
  const eth = { min:1390, max:1450, autoMin:1390, autoMax:1450, hPrice:248 };
  const e1 = ypanFromDrag(eth, 24);
  ok('4-9 ETH 창(60폭/248px) 24px 끌기 — 가격 4.8 이동', Math.abs(e1.shift - (20 / 248) * 60) < 1e-9,
     e1.shift.toFixed(3));
  return out;
};
"""

ctx = quickjs.Context()
ctx.set_memory_limit(400 * 1024 * 1024)
ctx.eval(PRELUDE)
ctx.eval(YZ)
ctx.eval(DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
for r in res:
    ok(r['name'], r['pass'], r['extra'])

# ---------------------------------------------------------------- 1-5) 제스처 판정
G = r"""
function __g(){
  const out = [];
  const t = (n, c, e) => out.push({ name:n, pass:!!c, extra: e == null ? '' : String(e) });
  t('6-1 마우스 세로 10px — anyDir 면 팬', xgestureMode(2, 10, { touch:false, noHover:true, anyDir:true }) === 'pan');
  t('6-2 마우스 세로 10px — anyDir 없으면 예전대로 빈 값', xgestureMode(2, 10, { touch:false, noHover:true }) === '');
  t('6-3 터치 세로 10px — anyDir 여도 양보(페이지 스크롤)', xgestureMode(2, 10, { touch:true, anyDir:true }) === '');
  t('6-4 마우스 가로 우세 — 팬', xgestureMode(12, 3, { touch:false, anyDir:true }) === 'pan');
  t('6-5 마우스 대각 — 가로 우세가 아니면 여전히 팬(상하 포함)', xgestureMode(8, 9, { touch:false, anyDir:true }) === 'pan');
  t('6-6 임계값 전 — 없음', xgestureMode(3, 3, { touch:false, anyDir:true }) === '');
  return out;
}
"""
ctx.eval(G)
res2 = json.loads(ctx.eval('JSON.stringify(__g())'))
for r in res2:
    ok(r['name'], r['pass'], r['extra'])

bad = 0
for name, cond, extra in OUT:
    if cond:
        print('PASS ' + name + ('  → ' + extra if extra else ''))
    else:
        bad += 1
        print('FAIL ' + name + ('  → ' + extra if extra else ''))
print()
print('%d/%d passed' % (len(OUT) - bad, len(OUT)))
sys.exit(1 if bad else 0)
