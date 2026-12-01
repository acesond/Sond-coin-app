#!/usr/bin/env python3
"""차트 고저점(최고·최저) 표시 + 오른쪽 차트 새로고침 테스트 (2026-12-01 · 이슈 #91)
   실행: python3 scripts/test-chart-hilo-refresh.py

   · 요청(성훈님, 2026-12-01): "코인 차트에 최저점 최고점 표시해줘.
     오른쪽버튼 누르면 리프레시차트까지"
   · 확인하는 것
     A. 계산 (순수 함수)  1) hiloOfWindow — 그려진 캔들 구간(start~end) 기준 최고가·최저가 봉,
                            창 밖 고저점 무시, 경계 clamp, 같은 값이면 왼쪽 봉, 빈·깨진 입력 방어
                          2) hiloTagY — 캔들 꼬리 바깥 시작, taken(축 가격표·현재가 배지·다른 태그)과
                            12px 이내면 밀기, 패널 위/아래 clamp, 같은 봉·좁은 스케일에서도 안 붙음
                          3) hiloTagX — 태그가 캔들 영역 밖으로 잘리지 않게 clamp
     B. 화면 연결 4) state.hlOn 기본 켜짐 + 저장 키(HL_ON_KEY) + 토글 칩 #hlToggle
                  5) drawChart 가 start~end 로 계산하고, 점선·점 마커는 캔들 뒤 / 태그는 맨 위
                  6) 범례에 «표시 N봉 기준» 표기
     C. 리프레시 7) #chartRefresh 버튼 위치·아이콘·aria-label·터치 영역 32×32
                8) chartRefreshNow — viewEndT=null 복귀, refreshCore 직접 호출,
                   연타 가드(중복 호출 0), 실패 시 state.error, 스피너·버튼 대기 표시 정리
                9) document.hidden 과 무관 — 래퍼에 hidden 조건이 없고, 가려진 상태에서도 갱신을 부름
   10) 회귀 금지 — refreshTick 조기 반환 조건 그대로, #86 잠금 경로는 HL 키 접근 0,
       drawChart 안에서 localStorage 읽기/쓰기 0
"""
import sys, json, re, quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


HILO = block('const HILO_BOX_H = 13;', 'function drawChart(){', '고저점 순수 함수')
DRAW = block('function drawChart(){', '/* ------------------------- data flow', 'drawChart')
FLOW = block('/* ------------------------- data flow', '/* ------------------------- 진입 기록', 'data flow')
BIND = block('function bindMisc(){', '\nfunction migrateSymIds(){', 'bindMisc')
LEG = block('function hiloLegendHtml(){', 'function renderMiniChart', 'renderLegend') \
    if 'function renderMiniChart' in HTML else block('function hiloLegendHtml(){', '/* 가격축', 'renderLegend')
LOCK = block("const LOCK_KEY = 'sond_coin_auth_v1';", "\nfunction lockSetMsg(", '잠금 순수 함수')
TOOLS = block('<div class="chart-actions">', '<!-- ===== 멀티 타임프레임', '차트 컨트롤 HTML')

# ---- 구조(계약) 확인: 고친 자리가 실제로 그 자리에 있는지 ----
assert '<button class="mini xref" id="chartRefresh"' in TOOLS, '차트 새로고침 버튼이 차트 컨트롤에 없습니다'
assert TOOLS.find('id="yAutoBtn"') < TOOLS.find('id="chartRefresh"'), '새로고침 버튼이 «자동» 옆에 있지 않습니다'
assert 'aria-label="차트 새로고침"' in TOOLS and 'title="차트 새로고침' in TOOLS, '새로고침 버튼에 aria-label·title 이 없습니다'
assert 'aria-label="차트 새로고침"' in HTML and '.mini.xref{width:32px;height:32px;min-width:32px;min-height:32px;padding:0}' in HTML, \
    '터치 영역 32×32px 규칙이 없습니다'
assert 'M20 11a8 8 0 10-2.3 5.7M20 5v6h-6' in TOOLS, '상단 #refreshBtn 과 같은 아이콘이 아닙니다'
assert '<button class="toggle" id="hlToggle" type="button" aria-pressed="true"><span class="sw"></span>고저점</button>' in TOOLS, \
    '고저점 토글 칩이 .cf-tg 에 기본 켜짐으로 없습니다'
assert '  hlOn: true,' in HTML, 'state.hlOn 기본값이 켜짐이 아닙니다'
assert "const HL_ON_KEY = 'maeyo.hilo.on.v1';" in HTML, '고저점 저장 키가 없습니다'
assert 'state.hlOn = store(HL_ON_KEY) !== false;' in HTML, 'init 에서 고저점 저장값을 복원하지 않습니다'
assert "if ($('#chartRefresh')) $('#chartRefresh').addEventListener('click', chartRefreshNow);" in BIND, \
    '새로고침 버튼 핸들러가 없습니다'
assert "hlb.addEventListener('click', () => {" in BIND and 'store(HL_ON_KEY, !!state.hlOn);' in BIND, \
    '고저점 토글 핸들러·저장이 없습니다'
# 회귀 금지 — 자동 틱 조기 반환 조건은 그대로, 래퍼에는 hidden 조건이 없음
assert 'if (state.loading || document.hidden) return;' in FLOW, '자동 틱(refreshTick)의 조기 반환 조건이 바뀌었습니다'
WRAP = block('let chartRefreshBusy = false;', '/* ------------------------- 진입 기록', 'chartRefreshNow')
assert 'document.hidden' not in WRAP, '새로고침 래퍼가 document.hidden 을 봅니다(가려진 탭에서 무반응)'
assert 'state.viewEndT = null;' in WRAP and 'await refreshCore(true);' in WRAP, \
    '새로고침이 최신 뷰 복귀·즉시 갱신을 하지 않습니다'
assert 'state.yscale' not in WRAP.replace('state.yscale)은 사용자가', ''), '새로고침이 세로 배율을 건드립니다'
assert 'state.hover' not in WRAP and 'chart.etaMemo' not in WRAP and 'chart.geo =' not in WRAP, \
    '새로고침이 차트 상태(hover·ETA 메모·geo)를 초기화합니다'
# 고저점 — 창 기준 계산, 캔들 뒤 배경 + 맨 위 태그, 상태 초기화 없음
assert 'const hlw = state.hlOn ? hiloOfWindow(cs, start, end) : null;' in DRAW, \
    'drawChart 가 그려진 캔들 구간(start~end)으로 고저점을 계산하지 않습니다'
assert DRAW.find('const hlw = state.hlOn') > DRAW.find('const csMin = min, csMax = max;'), \
    '고저점 계산이 캔들 범위 확정 뒤에 있지 않습니다'
assert DRAW.find('ctx.arc(X(o.i), o.y, 1.8') < DRAW.find('/* 캔들 */\n  const bw = clamp'), \
    '고저점 점선·마커가 캔들 뒤에 그려지지 않습니다'
TAGS = DRAW.find("(t.hi ? '최고 ' : '최저 ')")
assert TAGS > DRAW.find('크로스헤어 + 툴팁'), '고저점 태그가 십자선 위(맨 위)에 그려지지 않습니다'
assert TAGS < DRAW.find('renderLegend(hvIdx >= 0 ? hvIdx : null)'), '태그가 범례 갱신 전에 그려집니다'
assert 'levelTagYs.concat(textYs, [nowY])' in DRAW, '축 가격표·현재가 배지·차트 안 글자와 겹침 회피를 하지 않습니다'
assert 'const textYs = [];' in DRAW, '차트 안 글자 높이(textYs)를 모으지 않습니다'
assert DRAW.count('textYs.push(') >= 5, '역할 라벨·화면 밖 줄·ETA 배지·피보나치 라벨을 textYs 에 넣지 않습니다'
assert 'taken.push(y);' in DRAW, '최고·최저 태그끼리의 겹침을 피하지 않습니다'
assert not re.search(r'(?<![.\w])store\(', DRAW) and 'localStorage' not in DRAW, 'drawChart 안에서 저장소를 읽거나 씁니다'
TAGBLK = DRAW[DRAW.find('/* 최고점·최저점 가격 태그'):]
assert 'state.hover' not in TAGBLK and 'state.yscale' not in TAGBLK and 'state.viewEndT' not in TAGBLK, \
    '고저점 그리기가 hover·세로 배율·창 상태를 건드립니다'
assert 'chart.hilo = null;' in DRAW, '캔들이 없을 때 고저점 상태를 비우지 않습니다'
assert '표시 <b class="num">' in LEG and 'chart.hilo.bars' in HTML, '범례에 «표시 N봉 기준» 표기가 없습니다'
# #86 잠금 경로는 고저점 키를 건드리지 않음
assert 'HL_ON_KEY' not in LOCK and 'hlOn' not in LOCK, '#86 잠금/해제 경로가 고저점 키를 건드립니다'

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function clamp(v, a, b){ return Math.max(a, Math.min(b, v)); }
"""

DRIVER = r"""
__run = function(){
  const out = [];
  const ok = (name, pass, extra) => out.push({ name:name, pass:!!pass, extra:extra === undefined || extra === null ? '' : String(extra) });

  /* ================= 1) hiloOfWindow ================= */
  const cs1 = [
    { h:110, l: 90 }, { h:130, l:100 }, { h:120, l: 80 },
    { h:125, l: 95 }, { h:105, l: 85 }, { h:100, l: 70 }   /* 5번 봉(창 밖)이 전체 최저 */
  ];
  let r = hiloOfWindow(cs1, 1, 5);
  ok('1-1 창 안 최고가·최저가 봉', r.ok && r.hi === 130 && r.hiIdx === 1 && r.lo === 80 && r.loIdx === 2,
     JSON.stringify(r));
  ok('1-2 창 밖 고저점은 무시', r.lo !== 70 && r.loIdx !== 5, JSON.stringify(r));
  ok('1-3 봉 수 = end-start', r.bars === 4 && r.start === 1 && r.end === 5, JSON.stringify(r));
  ok('1-4 span = 고-저', r.span === 50, r.span);

  const tie = [{ h:100, l:90 }, { h:120, l:80 }, { h:120, l:80 }, { h:110, l:95 }];
  r = hiloOfWindow(tie, 0, 4);
  ok('1-5 같은 값이면 먼저 나온 봉(왼쪽)', r.hiIdx === 1 && r.loIdx === 1, r.hiIdx + '/' + r.loIdx);

  r = hiloOfWindow([], 0, 0);
  ok('1-6 빈 배열 → ok:false', r.ok === false && r.bars === 0 && r.hi === null, JSON.stringify(r));
  r = hiloOfWindow(null, 0, 3);
  ok('1-7 null 입력도 예외 없음', r.ok === false && r.bars === 0, JSON.stringify(r));
  r = hiloOfWindow(cs1, 4, 2);
  ok('1-8 start>end → ok:false', r.ok === false && r.bars === 0, JSON.stringify(r));
  r = hiloOfWindow(cs1, -5, 99);
  ok('1-9 범위 밖 인덱스는 0~n 으로 clamp', r.ok && r.start === 0 && r.end === 6 && r.bars === 6, JSON.stringify(r));
  r = hiloOfWindow(cs1);
  ok('1-10 인자 없으면 전체 창', r.ok && r.bars === 6, JSON.stringify(r));
  r = hiloOfWindow([{ h:'x', l:null }, { h:1, l:2 }], 0, 2);
  ok('1-11 숫자가 아닌 봉은 건너뜀', r.ok && r.hi === 1 && r.lo === 2 && r.bars === 2, JSON.stringify(r));
  r = hiloOfWindow([{ h:'x', l:null }], 0, 1);
  ok('1-12 쓸 수 있는 봉이 없으면 ok:false', r.ok === false && r.hi === null, JSON.stringify(r));

  /* 무작위 대조 — 순서대로 최고/최저(같으면 왼쪽) */
  let seed = 7, rs = [];
  const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
  for (let i = 0; i < 240; i++){ const c = 100 + rnd() * 40; rs.push({ h:c + rnd() * 3, l:c - rnd() * 3 }); }
  r = hiloOfWindow(rs, 60, 180);
  let bHi = -Infinity, bLo = Infinity, bHiI = -1, bLoI = -1;
  for (let i = 60; i < 180; i++){
    if (rs[i].h > bHi){ bHi = rs[i].h; bHiI = i; }
    if (rs[i].l < bLo){ bLo = rs[i].l; bLoI = i; }
  }
  ok('1-13 240봉 대조(60~180 창)', r.hiIdx === bHiI && r.loIdx === bLoI && r.hi === bHi && r.lo === bLo,
     r.hiIdx + ',' + r.loIdx + ' vs ' + bHiI + ',' + bLoI);

  /* ================= 2) hiloTagY — clamp·겹침 회피 ================= */
  const Y0 = 6, HP = 200, BH = 13, G = 12;
  let y = hiloTagY(60, -1, [], Y0, HP, BH, G);
  ok('2-1 겹침 없음 → 꼬리 바깥(위)으로', Math.abs(y - (60 - (BH / 2 + 2))) < 0.001, y);
  y = hiloTagY(60, 1, [], Y0, HP, BH, G);
  ok('2-2 최저 태그는 아래쪽으로', Math.abs(y - (60 + (BH / 2 + 2))) < 0.001, y);

  y = hiloTagY(60, -1, [55], Y0, HP, BH, G);
  ok('2-3 12px 이내 겹치면 위로 밀기', Math.abs(y - 55) >= G - 0.001, y);
  y = hiloTagY(60, -1, [60], Y0, HP, BH, G);
  ok('2-4 같은 자리면 12px 이상 벌어짐', Math.abs(y - 60) >= G - 0.001, y);

  const dense = [];
  for (let v = Y0; v <= 60; v += 4) dense.push(v);
  y = hiloTagY(60, -1, dense, Y0, HP, BH, G);
  ok('2-5 위가 꽉 차면 패널 위끝 clamp 안', y >= Y0 + BH / 2 + 0.999 && y <= Y0 + HP - BH / 2, y);

  const yHi = hiloTagY(40, -1, [], Y0, HP, BH, G);
  const yLo = hiloTagY(40, 1, [yHi], Y0, HP, BH, G);
  ok('2-6 min≈max(같은 봉) — 두 태그가 12px 이상', Math.abs(yHi - yLo) >= G - 0.001, yHi + '/' + yLo);

  const bottom = hiloTagY(Y0 + HP, 1, [], Y0, HP, BH, G);
  ok('2-7 아래끝 넘김 clamp', bottom <= Y0 + HP - BH / 2 + 0.001 && bottom > Y0 + HP - 30, bottom);
  const top = hiloTagY(Y0, -1, [], Y0, HP, BH, G);
  ok('2-8 위끝 넘김 clamp', top >= Y0 + BH / 2 - 0.001 && top < Y0 + 20, top);
  const nan = hiloTagY(NaN, -1, [NaN, 'x'], Y0, HP, BH, G);
  ok('2-9 NaN 입력에도 패널 안', isNum(nan) && nan >= Y0 && nan <= Y0 + HP, nan);

  /* ================= 3) hiloTagX — 캔들 영역 clamp ================= */
  ok('3-1 가운데는 그대로', hiloTagX(300, 40, 4, 600) === 300, hiloTagX(300, 40, 4, 600));
  ok('3-2 왼쪽 끝 잘림 방지', hiloTagX(4, 40, 4, 600) === 4 + 1 + 20, hiloTagX(4, 40, 4, 600));
  ok('3-3 오른쪽 끝 잘림 방지', hiloTagX(999, 40, 4, 600) === 4 + 600 - 1 - 20, hiloTagX(999, 40, 4, 600));
  ok('3-4 NaN 은 왼쪽 기준', hiloTagX(NaN, 40, 4, 600) === 4 + 1 + 20, hiloTagX(NaN, 40, 4, 600));
  const x1 = hiloTagX(10, 60, 4, 600), x2 = hiloTagX(590, 60, 4, 600);
  ok('3-5 양끝 모두 영역 안', x1 - 30 >= 4 && x2 + 30 <= 604, x1 + '/' + x2);
  return out;
};
"""

RDRIVER = r"""
__run2 = function(){
  const out = [];
  const ok = (name, pass, extra) => out.push({ name:name, pass:!!pass, extra:extra === undefined || extra === null ? '' : String(extra) });

  /* 위 run 이 끝난 뒤 재설정 */
  __calls = 0; __busyLog = []; __pending = [];
  refreshCore = function(force){ __calls++; __busyLog.push(force); return new Promise(function(res){ __pending.push(res); }); };
  state.viewEndT = 1700000000000; state.pastLoad = { loading:true }; state.error = ''; state.countdown = 3;
  chartRefreshBusy = false;

  /* 7) 첫 클릭 — 화면이 가려져 있어도(document.hidden = true) 갱신을 부름 */
  document.hidden = true;
  const p1 = chartRefreshNow();
  ok('7-1 document.hidden=true 인데도 갱신 호출', __calls === 1, __calls);
  ok('7-2 강제 갱신(force=true)으로 부름', __busyLog[0] === true, JSON.stringify(__busyLog));
  ok('7-3 viewEndT 를 null 로(최신 우측 끝 복귀)', state.viewEndT === null, state.viewEndT);
  ok('7-4 과거 로딩 상태도 정리', state.pastLoad === null, JSON.stringify(state.pastLoad));
  ok('7-5 버튼에 회전·대기 표시', RBTN.classList.has('spin') && RBTN.disabled === true && RBTN.attrs['aria-busy'] === 'true',
     JSON.stringify(RBTN.attrs) + ' disabled=' + RBTN.disabled);
  ok('7-6 상단 새로고침 스피너 켜짐', TBTN.classList.has('spin') === true, JSON.stringify(TBTN._cls));
  ok('7-7 자동 갱신 카운트다운 초기화', state.countdown === 15, state.countdown);

  /* 8) 연타 — 진행 중에는 무시(중복 요청 0) */
  const p2 = chartRefreshNow();
  chartRefreshNow();
  ok('8-1 연타 3회 중 실제 요청 1회', __calls === 1, __calls);

  /* 첫 요청 완료 → 표시 정리 */
  __pending.shift()();
  return { out:out, p1:p1 };
};
"""

RDRIVER2 = r"""
__run3 = function(){
  const out = [];
  const ok = (name, pass, extra) => out.push({ name:name, pass:!!pass, extra:extra === undefined || extra === null ? '' : String(extra) });
  ok('8-2 끝나면 연타 가드 해제', chartRefreshBusy === false, chartRefreshBusy);
  ok('8-3 버튼 회전·비활성 해제', !RBTN.classList.has('spin') && RBTN.disabled === false, JSON.stringify(RBTN.attrs));
  ok('8-4 상단 스피너 꺼짐', TBTN.classList.has('spin') === false, JSON.stringify(TBTN._cls));
  return out;
};
"""

RDRIVER3 = r"""
__run4 = function(){
  const out = [];
  const ok = (name, pass, extra) => out.push({ name:name, pass:!!pass, extra:extra === undefined || extra === null ? '' : String(extra) });

  /* 9) 성공 뒤 다시 누르면 또 갱신 */
  __calls = 0; __pending = [];
  refreshCore = function(){ __calls++; return Promise.resolve(); };
  let pr = chartRefreshNow();
  ok('9-1 성공 경로에서도 갱신 호출', __calls === 1, __calls);
  return { out:out, pr:pr };
};
"""

RDRIVER4 = r"""
__run5 = function(){
  const out = [];
  const ok = (name, pass, extra) => out.push({ name:name, pass:!!pass, extra:extra === undefined || extra === null ? '' : String(extra) });

  /* 10) 실패 — state.error 로 알리고 표시는 정리 */
  chartRefreshBusy = false; state.error = '';
  refreshCore = function(){ return Promise.reject(new Error('네트워크 실패입니다')); };
  let pr = chartRefreshNow();
  return { out:out, pr:pr };
};
"""

RDRIVER5 = r"""
__run6 = function(){
  const out = [];
  const ok = (name, pass, extra) => out.push({ name:name, pass:!!pass, extra:extra === undefined || extra === null ? '' : String(extra) });
  ok('10-1 실패가 state.error 에 남음', /네트워크 실패/.test(state.error), state.error);
  ok('10-2 실패 뒤에도 연타 가드 해제', chartRefreshBusy === false, chartRefreshBusy);
  ok('10-3 실패 뒤 버튼 원상복구', RBTN.disabled === false && !RBTN.classList.has('spin'), JSON.stringify(RBTN.attrs));
  ok('10-4 상단 스피너 꺼짐', TBTN.classList.has('spin') === false, JSON.stringify(TBTN._cls));
  return out;
};
"""

PRELUDE2 = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function clamp(v, a, b){ return Math.max(a, Math.min(b, v)); }
function safeMsg(e){ return (e && e.message ? e.message : String(e)).slice(0, 60); }
var document = { hidden: false };
var state = { viewEndT: null, pastLoad: null, error: '', loading: false, countdown: 15, tick: 0 };
var UI = { pan:0, draw:0 };
function applyPanUi(){ UI.pan++; }
function drawChart(){ UI.draw++; }
function btnObj(b){
  b._cls = b._cls || {};
  b.classList = {
    add:function(c){ b._cls[c] = 1; }, remove:function(c){ delete b._cls[c]; },
    has:function(c){ return !!b._cls[c]; },
    toggle:function(c, on){ if (on === undefined ? !b._cls[c] : on) b._cls[c] = 1; else delete b._cls[c]; }
  };
  b.setAttribute = function(k, v){ b.attrs[k] = String(v); };
  return b;
}
var RBTN = btnObj({ disabled:false, attrs:{} });
var TBTN = btnObj({ disabled:false, attrs:{} });
function $(sel){
  if (sel === '#chartRefresh') return RBTN;
  if (sel === '#refreshBtn') return TBTN;
  return null;
}
function fetchTicker(){ return Promise.resolve(null); }
function fetchCandles(){ return Promise.resolve([]); }
function renderAll(){}
function refreshAltStatus(){}
function fillPlanForm(){}
function planFor(){ return null; }
function updatePlanLabel(){}
function xmergeCandles(a){ return a || []; }
var XCANDLE_CAP = 3000;
var MTF = [];
"""

ctx = quickjs.Context()
ctx.set_memory_limit(400 * 1024 * 1024)
ctx.eval(PRELUDE)
ctx.eval(HILO)
ctx.eval(DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__run())'))

# ---- 리프레시 래퍼 — 가짜 DOM 으로 실제 함수 실행 ----
ctx2 = quickjs.Context()
ctx2.set_memory_limit(400 * 1024 * 1024)
ctx2.eval(PRELUDE2)
ctx2.eval(FLOW)


def flush(c):
    n = 0
    while c.execute_pending_job():
        n += 1
        if n > 5000:
            break


ctx2.eval(RDRIVER)
first = json.loads(ctx2.eval('JSON.stringify(__run2().out)'))
flush(ctx2)
ctx2.eval(RDRIVER2)
third = json.loads(ctx2.eval('JSON.stringify(__run3())'))
ctx2.eval(RDRIVER3)
flush(ctx2)
fourth = json.loads(ctx2.eval('JSON.stringify(__run4().out)'))
ctx2.eval(RDRIVER4)
flush(ctx2)
fifth = json.loads(ctx2.eval('JSON.stringify(__run5().out)'))
flush(ctx2)
ctx2.eval(RDRIVER5)
sixth = json.loads(ctx2.eval('JSON.stringify(__run6())'))

for part in (first, third, fourth, fifth, sixth):
    res.extend(part)

fails = [r for r in res if not r['pass']]
for r in res:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print()
print('%d/%d passed' % (len(res) - len(fails), len(res)))
sys.exit(1 if fails else 0)
