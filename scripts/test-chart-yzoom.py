#!/usr/bin/env python3
"""차트 오른쪽 가격축 세로 드래그 확대·축소 테스트 (2026-11-30 · 이슈 #56)
   실행: python3 scripts/test-chart-yzoom.py

   · 요청(성훈님, 2026-11-30): "코인 옆에 가격드래그하면 차트 늘렸다 줄였다 하게해줘"
   · 확인하는 것
     1) 가격축 히트 판정 — 축 영역(캔들 영역 오른쪽 · 가격 패널 높이 안)만 true
     2) 수동/자동 범위 선택 — 유효한 수동값만 쓰고, 깨진 값·null 은 자동
     3) 드래그 방향 — 위로 = 확대(가격 폭 ↓), 아래로 = 축소(가격 폭 ↑)
     4) 기준점 고정 — 드래그 시작 y 의 가격은 화면 제자리
     5) 배율 제한 — 자동 범위의 1/20 ~ 20배
     6) NaN·Infinity·0폭 방지 — 잘못된 입력은 null(예외 없음)
     7) `자동` 버튼 표시/복귀 — 수동일 때만 보이고, 리셋이 그리기를 부름
     8) 화면 연결 — 상태 초기화 지점·캔들 clip·현재가 배지 clamp·`−`/`+` 분리,
        더블클릭/더블탭·터치 스크롤 차단, 리플레이 미니 차트 무변경
"""
import sys, json, quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


YZ = block('/* ------------------- 세로 가격축 드래그 줌', 'function chartInit(){', '가격축 줌')
DRAW = block('function drawChart(){', '/* ------------------------- data flow', 'drawChart')
INIT = block('function chartInit(){', 'function drawChart(){', 'chartInit')

# ---- 구조(계약) 확인: 고친 자리가 실제로 그 자리에 있는지 ----
assert 'function yzoomAxisHit(' in YZ and 'function yzoomFromDrag(' in YZ and 'function yzoomRange(' in YZ, \
    '가격축 줌 순수 함수 3종이 없습니다'
assert 'state.yscale = null' in YZ, '`자동` 복귀가 state.yscale 을 비우지 않습니다'
assert '<button class="mini ylab" id="yAutoBtn"' in HTML, '`자동` 리셋 버튼이 없습니다'
assert 'id="yAutoBtn" type="button" aria-label="세로 가격 범위 자동" title="세로 가격 범위를 자동으로" hidden' in HTML, \
    '`자동` 버튼이 기본 숨김으로 렌더되지 않습니다'
assert '.mini.ylab[hidden]{display:none}' in HTML, '`자동` 버튼 hidden 이 display:grid 에 먹히지 않습니다'
assert HTML.count('state.yscale = null') >= 4, \
    '세로 배율 초기화 지점이 부족합니다(종목·봉·봉 숨김·리셋) — %d곳' % HTML.count('state.yscale = null')

# drawChart: 수동 범위 적용 + geo 필드 + 캔들 clip + 현재가 배지 clamp
assert 'const yr = yzoomRange(autoMin, autoMax, state.yscale);' in DRAW, 'drawChart 가 수동 세로 범위를 쓰지 않습니다'
assert 'chart.geo = { padL, padR, areaW, W, yP, hPrice,' in DRAW, 'chart.geo 에 포인터용 값(padR·W·yP·hPrice)이 없습니다'
assert 'autoMin, autoMax, yScale:' in DRAW, 'chart.geo 에 자동 범위·배율이 없습니다'
assert DRAW.count('ctx.rect(padL, yP, areaW, hPrice); ctx.clip();') >= 1, '캔들·채널이 가격 패널 밖으로 넘칩니다'
assert HTML.find('ctx.rect(padL, yP, areaW, hPrice); ctx.clip();') < HTML.find('/* 거래량 */'), \
    '캔들 clip 이 캔들보다 뒤에 있습니다'
assert 'const ly = clamp(Y(last.c), yP + 7, yP + hPrice - 7);' in DRAW, '현재가 배지가 패널 가장자리로 붙지 않습니다'
assert 'applyYScaleUi();' in DRAW, 'drawChart 가 `자동` 버튼 상태를 갱신하지 않습니다'

# chartInit: 축 드래그가 캔들 hover 보다 먼저 분기, 터치 스크롤 차단, 더블클릭/더블탭 복귀
assert 'const yStart = ev => {' in INIT and 'if (yStart(ev)){' in INIT, '가격축 드래그 분기가 없습니다'
assert INIT.find('if (yStart(ev)){') < INIT.find('pick(ev);', INIT.find('if (yStart(ev)){')), \
    '가격축 pointerdown 이 캔들 hover 선택을 먼저 실행합니다'
assert 'setPointerCapture' in INIT and 'preventDefault()' in INIT, '축 드래그에 preventDefault·setPointerCapture 가 없습니다'
assert "canvas.addEventListener('touchmove'" in INIT and 'passive: false' in INIT, '터치 스크롤 차단(touchmove)이 없습니다'
assert "canvas.addEventListener('dblclick'" in INIT, '데스크톱 더블클릭 복귀가 없습니다'
assert 'lastTap' in INIT, '모바일 더블탭 판정이 없습니다'
assert "'ns-resize'" in INIT, '가격축 커서(ns-resize) 토글이 없습니다'

# `−`/`+`(가로 봉 개수)와 세로 배율은 분리 — 줌 버튼 핸들러가 yscale 을 건드리지 않음
for line in HTML.splitlines():
    if "$('#zoomIn')" in line or "$('#zoomOut')" in line:
        assert 'yscale' not in line, '`−`/`+` 버튼이 세로 배율까지 바꿉니다'
assert "$('#yAutoBtn').addEventListener('click', yzoomClear)" in HTML, '`자동` 버튼 핸들러가 없습니다'

# 순수 함수 밖(리플레이 미니 차트)은 손대지 않았는지
rpl = block('function rplDraw(){', '\nfunction setPage(', 'rplDraw')
assert 'state.yscale' not in rpl and 'state.viewEndT' not in rpl, '리플레이 미니 차트가 큰 차트의 세로·가로 상태를 따라갑니다'
assert 'yzoomRange(autoMin, autoMax, rpl.y)' in rpl, '복기 차트가 자기 세로 범위(rpl.y)를 쓰지 않습니다(2026-12-17)'
assert 'state.yscale' not in block('function vizSvg(', '\nfunction renderEvents', 'viz')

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
function mkBtn(){
  return { hidden:true, title:'', classes:{},
           classList:{ toggle(k, on){ this.owner.classes[k] = !!on; }, owner:null },
           setAttribute(k, v){ this[k] = v; } };
}
const BTN = mkBtn(); BTN.classList.owner = BTN;
function $(){ return BTN; }
"""

DRIVER = r"""
function nums(o){
  const out = [];
  (function walk(v){
    if (typeof v === 'number') out.push(v);
    else if (v && typeof v === 'object') Object.keys(v).forEach(k => walk(v[k]));
  })(o);
  return out;
}
function baseDrag(){
  return { min:900, max:1000, autoMin:890, autoMax:1010, yP:6, hPrice:200, anchorY:106 };
}
function drawCallsNow(){ return typeof drawCalls === 'number' ? drawCalls : 0; }
__run = function(){
  const out = [];
  const ok = (name, pass, extra) => out.push({ name:name, pass:!!pass, extra:extra == null ? '' : String(extra) });
  const GEO = { padL:4, areaW:300, padR:58, W:362, yP:6, hPrice:200 };

  /* 1) 히트 판정 — 축 영역만 */
  ok('1-1 축 안쪽(오른쪽 58px, 세로 가운데) → true', yzoomAxisHit(GEO, 304, 100) === true);
  ok('1-2 축 경계 3px 안쪽 여유 → true', yzoomAxisHit(GEO, 302, 100) === true);
  ok('1-3 캔들 영역(가운데) → false', yzoomAxisHit(GEO, 200, 100) === false);
  ok('1-4 캔버스 오른쪽 끝 → true', yzoomAxisHit(GEO, 362, 100) === true);
  ok('1-5 가격 패널 위(상단 여백) → false', yzoomAxisHit(GEO, 320, 5) === false);
  ok('1-6 가격 패널 아래(거래량 자리) → false', yzoomAxisHit(GEO, 320, 210) === false);
  ok('1-7 geo 없음 → false', yzoomAxisHit(null, 320, 100) === false);
  ok('1-8 NaN 좌표 → false', yzoomAxisHit(GEO, NaN, 100) === false && yzoomAxisHit(GEO, 320, NaN) === false);
  ok('1-9 hPrice 0 → false', yzoomAxisHit({ padL:4, areaW:300, yP:6, hPrice:0 }, 320, 100) === false);
  /* 터치 좌표는 CSS px — dpr 과 무관하게 geo 와 같은 좌표계 */
  ok('1-10 좁은 화면(390px) 축 판정', yzoomAxisHit({ padL:4, areaW:320, padR:58, W:382, yP:6, hPrice:206 }, 360, 120) === true);

  /* 2) 자동/수동 선택 */
  let r = yzoomRange(90, 110, { min:95, max:105 });
  ok('2-1 유효한 수동 범위 → 그대로', r.min === 95 && r.max === 105 && r.manual === true, JSON.stringify(r));
  r = yzoomRange(90, 110, null);
  ok('2-2 null → 자동', r.min === 90 && r.max === 110 && r.manual === false, JSON.stringify(r));
  r = yzoomRange(90, 110, { min:105, max:95 });
  ok('2-3 뒤집힌 범위 → 자동', r.manual === false && r.min === 90, JSON.stringify(r));
  r = yzoomRange(90, 110, { min:100, max:100 });
  ok('2-4 폭 0 수동 → 자동', r.manual === false, JSON.stringify(r));
  r = yzoomRange(90, 110, { min:NaN, max:110 });
  ok('2-5 NaN 수동 → 자동', r.manual === false, JSON.stringify(r));
  r = yzoomRange(90, 110, { min:Infinity, max:110 });
  ok('2-6 Infinity 수동 → 자동', r.manual === false, JSON.stringify(r));
  r = yzoomRange(110, 90, { min:95, max:105 });
  ok('2-7 자동 범위가 뒤집혀도 수동 쓰지 않음', r.manual === false, JSON.stringify(r));

  /* 3) 드래그 방향 — 위로 확대, 아래로 축소 */
  const d0 = baseDrag();
  const r0 = yzoomFromDrag(d0, 0);
  ok('3-1 이동 0 → 범위 그대로', Math.abs(r0.max - r0.min - 100) < 1e-9 && r0.min === 900, JSON.stringify(r0));
  const up = yzoomFromDrag(d0, -50);
  ok('3-2 위로 50px → 가격 폭 줄어듦(확대)', up.max - up.min < 100 - 1e-6 && up.scale < 1,
     'range=' + (up.max - up.min).toFixed(3) + ' scale=' + up.scale.toFixed(3));
  const dn = yzoomFromDrag(d0, 50);
  ok('3-3 아래로 50px → 가격 폭 늘어남(축소)', dn.max - dn.min > 100 + 1e-6 && dn.scale > 1,
     'range=' + (dn.max - dn.min).toFixed(3) + ' scale=' + dn.scale.toFixed(3));
  ok('3-4 위/아래 폭이 대칭(지수 감도)', Math.abs((up.max - up.min) * (dn.max - dn.min) - 100 * 100) < 1e-6,
     (up.max - up.min) + ' · ' + (dn.max - dn.min));
  ok('3-5 조금 끌면 조금만 바뀜', Math.abs((yzoomFromDrag(d0, -5).max - yzoomFromDrag(d0, -5).min) - 100) < 6,
     'range=' + (yzoomFromDrag(d0, -5).max - yzoomFromDrag(d0, -5).min).toFixed(3));

  /* 4) 기준점 고정 — 시작 y 의 가격이 화면 제자리 */
  /*   t = (106-6)/200 = 0.5 → 기준가 = max - 0.5*range = 950 */
  const anchorUp = yzoomFromDrag(d0, -60);
  const t = 0.5;
  ok('4-1 가운데 기준 — 기준가 950 그대로',
     Math.abs((anchorUp.max - t * (anchorUp.max - anchorUp.min)) - 950) < 1e-9,
     'anchorP=' + (anchorUp.max - t * (anchorUp.max - anchorUp.min)));
  /*   위쪽 기준(t=0) → max 고정, 아래쪽 기준(t=1) → min 고정 */
  const top = yzoomFromDrag({ min:900, max:1000, autoMin:890, autoMax:1010, yP:6, hPrice:200, anchorY:6 }, -60);
  ok('4-2 위쪽 기준 — max(1000) 가 제자리', Math.abs(top.max - 1000) < 1e-9, 'max=' + top.max);
  const bot = yzoomFromDrag({ min:900, max:1000, autoMin:890, autoMax:1010, yP:6, hPrice:200, anchorY:206 }, -60);
  ok('4-3 아래쪽 기준 — min(900) 가 제자리', Math.abs(bot.min - 900) < 1e-9, 'min=' + bot.min);
  ok('4-4 확대해도 위<아래 유지', up.max > up.min && up.min > 0, JSON.stringify(up));

  /* 5) 배율 제한 — 자동 범위(120)의 1/20(6) ~ 20배(2400) */
  const farUp = yzoomFromDrag(d0, -4000);
  ok('5-1 아무리 위로 끌어도 1/20 아래로 안 감', Math.abs((farUp.max - farUp.min) - 6) < 1e-6,
     'range=' + (farUp.max - farUp.min).toFixed(6));
  const farDn = yzoomFromDrag(d0, 4000);
  ok('5-2 아무리 아래로 끌어도 20배 위로 안 감', Math.abs((farDn.max - farDn.min) - 2400) < 1e-6,
     'range=' + (farDn.max - farDn.min).toFixed(6));
  const custom = yzoomFromDrag(d0, 4000, { maxScale: 4 });   /* 자동 범위(120)의 4배 = 480 */
  ok('5-3 제한값을 바꿀 수 있음', Math.abs((custom.max - custom.min) - 480) < 1e-6,
     'range=' + (custom.max - custom.min).toFixed(6));
  const custom2 = yzoomFromDrag(d0, -4000, { minScale: 1 / 4 });  /* 자동 범위의 1/4 = 30 */
  ok('5-4 축소 하한값도 바꿀 수 있음', Math.abs((custom2.max - custom2.min) - 30) < 1e-6,
     'range=' + (custom2.max - custom2.min).toFixed(6));
  const odd = yzoomFromDrag({ min:800, max:1000, autoMin:890, autoMax:1010, yP:6, hPrice:200, anchorY:106 }, 10);
  ok('5-5 이미 자동보다 넓게 잡힌 상태도 동작', odd !== null && odd.max - odd.min > 200, JSON.stringify(odd));

  /* 6) NaN·Infinity·0폭 방지 */
  ok('6-1 drag 없음 → null', yzoomFromDrag(null, -10) === null);
  ok('6-2 dy NaN → null', yzoomFromDrag(d0, NaN) === null);
  ok('6-3 폭 0 → null', yzoomFromDrag({ min:100, max:100, autoMin:90, autoMax:110, yP:6, hPrice:200, anchorY:106 }, -10) === null);
  ok('6-4 hPrice 0 → null', yzoomFromDrag({ min:900, max:1000, autoMin:890, autoMax:1010, yP:6, hPrice:0, anchorY:106 }, -10) === null);
  ok('6-5 자동 범위 0 → null', yzoomFromDrag({ min:100, max:100.0001, autoMin:100, autoMax:100, yP:6, hPrice:200, anchorY:106 }, -10) === null);
  ok('6-6 NaN min → null', yzoomFromDrag({ min:NaN, max:1000, autoMin:890, autoMax:1010, yP:6, hPrice:200, anchorY:106 }, -10) === null);
  const weird = [
    yzoomFromDrag({ min:1e-9, max:2e-9, autoMin:1e-9, autoMax:2e-9, yP:6, hPrice:200, anchorY:106 }, -3),
    yzoomFromDrag({ min:0.1, max:0.2, autoMin:0.1, autoMax:0.2, yP:0, hPrice:1, anchorY:0 }, 999),
    yzoomFromDrag(d0, -1e9),
    yzoomFromDrag(d0, 1e9)
  ];
  ok('6-7 극단값에도 NaN·Infinity 없음',
     weird.every(w => w === null || (nums(w).every(isNum) && w.max > w.min)), JSON.stringify(weird));

  /* 7) `자동` 버튼 표시/복귀 */
  state.yscale = { min:950, max:980 };
  chart.geo = { yScale: 0.25 };
  applyYScaleUi();
  ok('7-1 수동이면 버튼 보임', BTN.hidden === false && BTN.classes.on === true, 'hidden=' + BTN.hidden);
  ok('7-2 안내 문구에 배율', /확대|축소/.test(BTN.title) && /자동/.test(BTN.title), BTN.title);
  const before = drawCallsNow();
  yzoomClear();
  ok('7-3 `자동` → state.yscale null', state.yscale === null);
  ok('7-4 `자동` → 버튼 숨김', BTN.hidden === true && BTN.classes.on === false);
  ok('7-5 `자동` → 다시 그리기 호출', drawCallsNow() === before + 1, drawCallsNow() - before);
  const before2 = drawCallsNow();
  yzoomClear();
  ok('7-6 이미 자동이면 그리기 생략', drawCallsNow() === before2, drawCallsNow() - before2);
  state.yscale = { min:10, max:20 }; chart.geo = null;
  applyYScaleUi();
  ok('7-7 geo 없이도 예외 없음', BTN.hidden === false, BTN.title);

  return out;
};
"""

ctx = quickjs.Context()
ctx.set_memory_limit(400 * 1024 * 1024)
ctx.eval(PRELUDE)
ctx.eval(YZ)
ctx.eval(DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
fails = [r for r in res if not r['pass']]
for r in res:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print()
print('%d/%d passed' % (len(res) - len(fails), len(res)))
sys.exit(1 if fails else 0)
