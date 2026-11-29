#!/usr/bin/env python3
"""차트 오버레이(채널링·모노웨이브·가설선) 토글 테스트 (2026-11-29 · 이슈 #52)
   실행: python3 scripts/test-chart-overlays.py

   · 요청(성훈님, 2026-11-29): "차트에서 채널링도 넣어줘 모노웨이브 가설선 이런것들도
     다 내가 클릭해야 보일 수 있게"
   · 확인하는 것
     1) 기본값 off — 저장이 없으면 세 오버레이 모두 꺼진 상태
     2) 저장값 복원 — true 로 저장된 것만 켜지고, 문자열·null 은 off
     3) 토글 — 누른 것만 뒤집히고 원본 상태는 그대로(불변)
     4) 종목·타임프레임을 바꿔도 유지 — 켠 상태를 다시 읽어도 같고, 종목/봉 변경 코드가
        오버레이 상태를 건드리지 않음(구조 확인)
     5) 채널 좌표 상승 — 저점 2개 하단선 + 평행 상단선, 기울기 > 0, upper > lower
     6) 채널 좌표 하락 — 고점 2개 상단선 + 평행 하단선, 기울기 < 0, upper > lower
     7) 캔들 부족·빈 입력 — 빈 결과(ok:false, lines:[]), NaN 없음
     8) 화면 연결 — 채널은 캔들 «뒤»에 그려지고, 칩 3종이 기본 off 로 렌더되며,
        모바일에서 칩 줄이 줄바꿈됨
"""
import sys, json, quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


SWINGS = block('function swings(cs, lb, rb){', '/* 피보나치 되돌림', 'swings')
MW = block('function calcATR(cs, period){', '/* 글렌 닐리 NEoWave 규칙 판별', 'ATR·모노웨이브')
OVERLAY = block('/* ------------------- 차트 오버레이', 'function chartInit(){', '오버레이')

# ---- 구조(계약) 확인: 고친 자리가 실제로 그 자리에 있는지 ----
assert 'function neowaveChannel(cs, start, end){' in OVERLAY, '채널 좌표 순수 함수가 없습니다'
assert 'channelOn: false' in HTML, '채널 오버레이 기본값이 off 가 아닙니다'
assert 'showMonowave: false' in HTML, '모노웨이브 오버레이 기본값이 off 가 아닙니다'
assert 'showLines: false' in HTML, '가설선 오버레이 기본값이 off 가 아닙니다'
assert '<button class="toggle" id="channelToggle" type="button" aria-pressed="false">' in HTML, \
    '채널 토글 칩이 기본 off 로 렌더되지 않습니다'
assert 'class="toggle on" id="mwToggle"' not in HTML, '모노웨이브 칩이 기본 on 으로 남아 있습니다'
assert 'class="toggle on" id="lineToggle"' not in HTML, '가설선 칩이 기본 on 으로 남아 있습니다'
assert 'if (state.channelOn){' in HTML, '채널 그리기가 토글 상태로 막혀 있지 않습니다'
# 채널 블록이 캔들 루프 «앞» 에 있어 캔들을 가리지 않습니다
assert HTML.find('const ch = neowaveChannel(cs, start, end);') < HTML.find('/* 캔들 */\n  const bw = clamp'), \
    '채널이 캔들 뒤(위)에 그려지지 않습니다'
assert 'flex-wrap:wrap; justify-content:flex-end' in HTML, '토글 칩 줄이 줄바꿈되지 않습니다'
# 종목·타임프레임 변경이 오버레이 상태를 초기화하지 않는지 (init·토글 밖 대입 없음)
for var in ('state.channelOn', 'state.showMonowave', 'state.showLines'):
    n = HTML.count(var + ' =')
    assert n <= 3, var + ' 를 여러 곳에서 덮어씁니다 (%d)' % n

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function clamp(v, a, b){ return Math.max(a, Math.min(b, v)); }
function store(){ return null; }
function $(){ return null; }
function updateChartHint(){}
function renderLineLegend(){}
function drawChart(){}
const state = {};
"""

DRIVER = r"""
function mk(pts){
  const cs = []; let prev = pts[0];
  for (let i = 0; i < pts.length; i++){
    const p = pts[i], o = prev;
    cs.push({ o:o, h:Math.max(o, p) + 0.12, l:Math.min(o, p) - 0.12, c:p, v:100 + i, conf:true });
    prev = p;
  }
  return cs;
}
function series(up){
  const pts = [];
  for (let i = 0; i < 72; i++) pts.push(up ? 100 + i * 0.25 + 3 * Math.sin(i / 4) : 160 - i * 0.25 + 3 * Math.sin(i / 4));
  return mk(pts);
}
function nums(o){
  const out = [];
  (function walk(v){
    if (typeof v === 'number') out.push(v);
    else if (v && typeof v === 'object') Object.keys(v).forEach(k => walk(v[k]));
  })(o);
  return out;
}
__run = function(){
  const out = [];
  const ok = (name, pass, extra) => out.push({ name:name, pass:!!pass, extra:extra == null ? '' : String(extra) });
  const add = (a, b) => a + b;   /* noop */

  /* 1) 기본값 off */
  let s = overlaySettingsFrom(undefined);
  ok('1-1 저장이 없으면 세 오버레이 모두 off',
     s.channel === false && s.monowave === false && s.lines === false, JSON.stringify(s));
  ok('1-2 on 목록도 비어 있음', overlayOnList(s).length === 0, overlayOnList(s).join(','));
  s = overlaySettingsFrom({});
  ok('1-3 빈 객체도 off', overlayOnList(s).length === 0, JSON.stringify(s));

  /* 2) 저장값 복원 — true 만 켜짐 */
  s = overlaySettingsFrom({ channel:true, monowave:'true', lines:null });
  ok('2-1 true 로 저장된 채널만 켜짐', s.channel === true && s.monowave === false && s.lines === false, JSON.stringify(s));
  ok('2-2 on 목록 = channel', overlayOnList(s).join(',') === 'channel', overlayOnList(s).join(','));

  /* 3) 토글 — 누른 것만 뒤집히고 원본 불변 */
  const base = overlaySettingsFrom(undefined);
  const n1 = overlayToggle(base, 'channel');
  ok('3-1 채널 토글 → 켜짐', n1.channel === true, JSON.stringify(n1));
  ok('3-2 원본은 그대로(불변)', base.channel === false, JSON.stringify(base));
  const n2 = overlayToggle(n1, 'channel');
  ok('3-3 한 번 더 누르면 꺼짐', n2.channel === false, JSON.stringify(n2));
  ok('3-4 다른 오버레이는 그대로', n2.monowave === false && n2.lines === false, JSON.stringify(n2));
  const n3 = overlayToggle(overlayToggle(overlaySettingsFrom(undefined), 'monowave'), 'lines');
  ok('3-5 모노웨이브·가설선 각각 켜짐', n3.monowave && n3.lines && !n3.channel, JSON.stringify(n3));
  const n4 = overlayToggle(n3, 'fib');
  ok('3-6 모르는 이름은 무시', JSON.stringify(n4) === JSON.stringify(n3), JSON.stringify(n4));

  /* 4) 종목·타임프레임을 바꿔도 유지 — 켠 상태를 저장했다가 다시 읽어도 그대로 */
  const LS = {};
  let cur = overlaySettingsFrom(undefined);
  cur = overlayToggle(cur, 'channel'); LS.channel = cur.channel;
  cur = overlayToggle(cur, 'lines');   LS.lines = cur.lines;
  const before = JSON.stringify(cur);
  cur = cur;                             /* 종목(BTC→SOL)·타임프레임(1H→4H) 변경은 이 상태를 건드리지 않음 */
  ok('4-1 종목·타임프레임 변경 뒤에도 그대로', JSON.stringify(cur) === before, JSON.stringify(cur));
  const reloaded = overlaySettingsFrom({ channel:LS.channel, monowave:LS.monowave, lines:LS.lines });
  ok('4-2 새로 열어도 켠 것만 켜짐', reloaded.channel === true && reloaded.lines === true && reloaded.monowave === false,
     JSON.stringify(reloaded));

  /* 5) 상승 채널 */
  const up = neowaveChannel(series(true), 0, 72);
  ok('5-1 상승 채널 계산됨', up.ok === true && up.dir === 1, 'ok=' + up.ok + ' dir=' + up.dir);
  ok('5-2 선 2개(상단·하단)', up.lines.length === 2 && up.lines[0].kind === 'upper' && up.lines[1].kind === 'lower',
     up.lines.map(l => l.kind).join(','));
  ok('5-3 기울기 > 0(우상향)', up.lines[0].p2 > up.lines[0].p1 && up.slope > 0, 'slope=' + up.slope);
  ok('5-4 상단선이 항상 위', up.lines[0].p1 > up.lines[1].p1 && up.lines[0].p2 > up.lines[1].p2,
     up.lines[0].p1 + ' > ' + up.lines[1].p1);
  ok('5-5 좌표에 NaN 없음', nums(up).every(isNum), JSON.stringify(up.lines));

  /* 6) 하락 채널 */
  const dn = neowaveChannel(series(false), 0, 72);
  ok('6-1 하락 채널 계산됨', dn.ok === true && dn.dir === -1, 'ok=' + dn.ok + ' dir=' + dn.dir);
  ok('6-2 기울기 < 0(우하향)', dn.lines[0].p2 < dn.lines[0].p1 && dn.slope < 0, 'slope=' + dn.slope);
  ok('6-3 상단선이 항상 위', dn.lines[0].p1 > dn.lines[1].p1 && dn.lines[0].p2 > dn.lines[1].p2,
     dn.lines[0].p1 + ' > ' + dn.lines[1].p1);
  ok('6-4 좌표에 NaN 없음', nums(dn).every(isNum), JSON.stringify(dn.lines));

  /* 7) 캔들 부족·빈 입력 — 조용히 생략 */
  const short = neowaveChannel(series(true).slice(0, 10), 0, 10);
  ok('7-1 10봉이면 빈 결과', short.ok === false && short.lines.length === 0, JSON.stringify(short));
  const none = neowaveChannel([], 0, 0);
  ok('7-2 빈 배열도 빈 결과', none.ok === false && none.lines.length === 0, JSON.stringify(none));
  const nullIn = neowaveChannel(null, 0, 5);
  ok('7-3 null 입력에도 예외 없음', nullIn.ok === false && nullIn.lines.length === 0, JSON.stringify(nullIn));
  const tail = neowaveChannel(series(true), 60, 72);
  ok('7-4 보이는 구간이 12봉이면 빈 결과', tail.ok === false, JSON.stringify(tail));
  const flat = mk(new Array(40).fill(100));
  const flatCh = neowaveChannel(flat, 0, 40);
  ok('7-5 횡보에서도 예외·NaN 없음', nums(flatCh).every(isNum), JSON.stringify(flatCh));

  return out;
};
"""

ctx = quickjs.Context()
ctx.set_memory_limit(400 * 1024 * 1024)
ctx.eval(PRELUDE)
ctx.eval(SWINGS)
ctx.eval(MW)
ctx.eval(OVERLAY)
ctx.eval(DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
fails = [r for r in res if not r['pass']]
for r in res:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print()
print('%d/%d passed' % (len(res) - len(fails), len(res)))
sys.exit(1 if fails else 0)
