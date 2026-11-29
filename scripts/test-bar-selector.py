#!/usr/bin/env python3
"""표시할 봉 선택·체크 테스트 (2026-11-30 · 이슈 #55)
   실행: python3 scripts/test-bar-selector.py

   · 요청(성훈님, 2026-11-30): "코인에 일봉 주봉 등 내가 선택 할 수 있게 해줘
     그리고 어떤 봉 나와있을건지 체크하는 것도"
   · 확인하는 것
     1) 타임프레임 확장 — BARS 7개(5분·30분·15분·1시간·4시간·일봉·주봉)와
        BN_IV 바이낸스 interval 매핑(5m·30m·15m·1h·4h·1d·1w), 모르는 키의 1h fallback
     2) 판정 봉 보호 — MTF(1Dutc·4H·1H)·MTF_LABEL·RPL_BARS 는 그대로
     3) visibleBars — 숨김 제외·순서 유지·전부 숨겨도 최소 1개
     4) resolveBar — 보이면 유지, 숨겨지면 보이는 첫 봉
     5) setBarVisible — 켜기/끄기·원본 불변·마지막 하나는 끄지 않음·BARS 순서
     6) barSelFrom — 저장값 복원, 깨진 저장값(전부 숨김·모르는 봉) 정규화
     7) barAxisMode — 5m/30m/15m/1H 시:분, 4H/1Dutc 날짜, 1W 월/일
     8) 화면 연결 — ⚙️ 편집 버튼·체크박스 패널·localStorage 저장·새로고침 복원·
        봉을 끄면 loadBar 재호출·오버레이 상태 유지·모바일 줄바꿈·주봉 안내 문구
"""
import sys, json, quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


# ---- 순수 함수 구간: BARS · MTF · 표시 봉 선택 함수 ----
BARSELS = block('const BARS = [', '/* 가설선 — 2026-11-29 10:00 KST', 'BARS·표시 봉 선택')
BNIV = block('const BN_IV = {', '\nasync function fetchCandles', 'BN_IV')
TABS = block('function renderTabs(){', 'function renderLive(){', 'renderTabs 그룹')

# ---- 구조(계약) 확인 ----
assert 'function visibleBars(allBars, hiddenSet){' in BARSELS, 'visibleBars 순수 함수가 없습니다'
assert 'function resolveBar(current, visible){' in BARSELS, 'resolveBar 순수 함수가 없습니다'
assert 'function setBarVisible(hiddenSet, key, on){' in BARSELS, 'setBarVisible 순수 함수가 없습니다'
assert 'function barSelFrom(saved){' in BARSELS, '저장값 정규화 함수가 없습니다'
# 판정 봉은 한 줄도 바뀌지 않았는지
assert "const MTF = ['1Dutc','4H','1H'];" in HTML, '판정 봉 MTF 가 바뀌었습니다'
assert "const MTF_LABEL = { '1Dutc':'1D', '4H':'4H', '1H':'1H' };" in HTML, 'MTF_LABEL 이 바뀌었습니다'
assert "const RPL_BARS = [['15m', '15분'], ['1H', '1시간'], ['4H', '4시간']];" in HTML, 'rpl 리플레이 봉이 바뀌었습니다'
assert "const iv = BN_IV[bar] || '1h';" in HTML, '모르는 봉의 1h fallback 이 사라졌습니다'
# 표시 봉과 판정 봉 분리 — 판정 계산은 state.bar 를 읽지 않음
assert "const tfs = { '1Dutc': tfAnalysis('1Dutc', c), '4H': tfAnalysis('4H', c), '1H': tfAnalysis('1H', c) };" in HTML, \
    '판정 기준 봉이 고정이 아닙니다'
# 화면 연결
assert 'id="barEditBtn"' in HTML, '편집(⚙️) 버튼이 없습니다'
assert 'class="bar-head"' in HTML, '타임프레임 줄 + 편집 버튼 묶음이 없습니다'
assert 'id="barPick"' in HTML and 'id="barPickList"' in HTML, '체크박스 패널이 없습니다'
assert "data-barpick=" in HTML, '봉 체크박스가 없습니다'
assert 'flex-wrap:wrap' in HTML.split('.tabs{')[1].split('}')[0], '타임프레임 칩 줄이 줄바꿈되지 않습니다'
assert ".tab{" in HTML and 'white-space:nowrap' in HTML.split('.tab{')[1].split('}')[0], '칩 글자가 줄바꿈됩니다'
assert "const BAR_SEL_KEY = 'maeyo.barsel.v1';" in HTML, '표시 봉 저장 키가 없습니다'
assert "store(BAR_SEL_KEY, { bar: state.bar, hidden: (state.barsHidden || []).slice() });" in HTML, \
    '보고 있는 봉과 표시 봉 목록을 함께 저장하지 않습니다'
assert 'const savedBarSel = barSelFrom(store(BAR_SEL_KEY));' in HTML, '새로고침 시 저장 봉을 복원하지 않습니다'
assert HTML.find('barSelFrom(store(BAR_SEL_KEY))') < HTML.find('renderTabs();\n  renderChecklist();'), \
    '저장 봉 복원이 첫 렌더보다 늦습니다'
assert "state.bar = resolveBar(state.bar, visibleBars(BARS, next));" in HTML, '봉을 끄면 남은 첫 봉으로 바꾸지 않습니다'
assert 'loadBar();\n  } else {\n    renderLegend();' in TABS, '봉 전환 시 loadBar 로 캔들을 다시 받지 않습니다'
assert '월요일 00:00 UTC' in HTML, '주봉 시작(월요일 00:00 UTC) 안내가 없습니다'
assert '월요일 00:00 UTC(한국 시간 월요일 09:00)에 시작합니다.</b>' in HTML, '주봉 캡션이 없습니다'
# 봉 선택 코드가 오버레이 상태를 건드리지 않는지
for var in ('channelOn', 'showMonowave', 'showLines', 'fibOn'):
    assert ('state.' + var + ' =') not in TABS and ('store(' + var) not in TABS, \
        '봉 선택 코드가 오버레이 상태(' + var + ')를 건드립니다'

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
var __out = [];
function ok(name, pass, extra){ __out.push({ name: name, pass: !!pass, extra: extra == null ? '' : String(extra) }); }
function eq(name, got, want){ ok(name, JSON.stringify(got) === JSON.stringify(want), JSON.stringify(got) + ' vs ' + JSON.stringify(want)); }
"""

DRIVER = r"""
function __run(){
  /* 1) 타임프레임 확장 */
  eq('1-1 BARS 7개', BARS.map(function(b){ return b.k; }),
     ['5m','30m','15m','1H','4H','1Dutc','1W']);
  eq('1-2 한국어 라벨', BARS.map(function(b){ return b.label; }),
     ['5분','30분','15분','1시간','4시간','일봉','주봉']);
  eq('1-3 일봉 화면 표기 1D 유지', (BARS.filter(function(b){ return b.k === '1Dutc'; })[0] || {}).dp, '1D');
  eq('1-4 BN_IV 7개 매핑', ['5m','30m','15m','1H','4H','1Dutc','1W'].map(function(k){ return BN_IV[k]; }),
     ['5m','30m','15m','1h','4h','1d','1w']);
  ok('1-5 모르는 키는 1h 로 떨어짐', (BN_IV['7m'] || '1h') === '1h', BN_IV['7m']);
  eq('1-6 MTF 판정 봉 고정', MTF, ['1Dutc','4H','1H']);
  eq('1-7 MTF_LABEL 고정', [MTF_LABEL['1Dutc'], MTF_LABEL['4H'], MTF_LABEL['1H']], ['1D','4H','1H']);
  ok('1-8 1Dutc 키 이름 유지', BAR_KEYS.indexOf('1Dutc') >= 0 && BAR_KEYS.indexOf('1D') < 0, BAR_KEYS.join(','));

  /* 2) visibleBars */
  eq('2-1 숨김 없으면 전부', visibleBars(BARS, []).map(function(b){ return b.k; }), BAR_KEYS);
  eq('2-2 배열 숨김 제외', visibleBars(BARS, ['5m','1W']).map(function(b){ return b.k; }),
     ['30m','15m','1H','4H','1Dutc']);
  eq('2-3 객체 숨김 제외', visibleBars(BARS, { '30m': true }).map(function(b){ return b.k; }),
     ['5m','15m','1H','4H','1Dutc','1W']);
  eq('2-4 전부 숨겨도 첫 봉 하나', visibleBars(BARS, BAR_KEYS.slice()).map(function(b){ return b.k; }), ['5m']);
  eq('2-5 모르는 숨김 키 무시', visibleBars(BARS, ['9h']).map(function(b){ return b.k; }), BAR_KEYS);
  eq('2-6 빈 배열 입력', visibleBars([], []), []);
  eq('2-7 원본 불변', (function(){ var h = ['5m']; visibleBars(BARS, h); return h; })(), ['5m']);

  /* 3) resolveBar */
  eq('3-1 보이는 봉은 유지', resolveBar('4H', visibleBars(BARS, [])), '4H');
  eq('3-2 숨긴 봉이면 첫 봉', resolveBar('4H', visibleBars(BARS, ['5m','30m','15m','1H','4H'])), '1Dutc');
  eq('3-3 첫 봉이 보이면 그 봉', resolveBar('5m', visibleBars(BARS, ['1W'])), '5m');
  eq('3-4 보이는 목록 없으면 현재 유지', resolveBar('1H', []), '1H');
  eq('3-5 문자열 목록도 허용', resolveBar('1H', ['4H','1H']), '1H');
  eq('3-6 모르는 현재 봉이면 첫 봉', resolveBar('9h', visibleBars(BARS, ['5m'])), '30m');
  eq('3-7 끈 봉 → 남은 첫 봉(주봉만 남김)', resolveBar('1H', visibleBars(BARS, ['5m','30m','15m','1H','4H','1Dutc'])), '1W');

  /* 4) setBarVisible */
  eq('4-1 끄기', setBarVisible([], '15m', false), ['15m']);
  eq('4-2 켜기', setBarVisible(['15m','4H'], '15m', true), ['4H']);
  eq('4-3 원본 불변', (function(){ var h = ['15m']; setBarVisible(h, '1H', false); return h; })(), ['15m']);
  eq('4-4 마지막 하나는 끄지 않음', setBarVisible(['30m','15m','1H','4H','1Dutc','1W'], '5m', false),
     ['30m','15m','1H','4H','1Dutc','1W']);
  eq('4-5 이미 끈 것을 또 끄기', setBarVisible(['15m'], '15m', false), ['15m']);
  eq('4-6 이미 켠 것을 또 켜기', setBarVisible([], '15m', true), []);
  eq('4-7 모르는 키는 무시', setBarVisible(['15m'], '9h', false), ['15m']);
  eq('4-8 결과는 BARS 순서', setBarVisible([], '1W', false), ['1W']);
  eq('4-9 여러 번 켜고 끄기', (function(){
      var h = []; h = setBarVisible(h, '5m', false); h = setBarVisible(h, '1W', false); h = setBarVisible(h, '5m', true);
      return h;
     })(), ['1W']);
  eq('4-10 켜면 보이는 목록에 다시 들어옴', visibleBars(BARS, setBarVisible(['15m'], '15m', true))
     .map(function(b){ return b.k; }).indexOf('15m') >= 0, true);

  /* 5) barSelFrom */
  eq('5-1 저장 없으면 전부 표시 + 1시간', barSelFrom(null), { hidden: [], bar: '1H' });
  eq('5-2 undefined 도 같음', barSelFrom(undefined), { hidden: [], bar: '1H' });
  eq('5-3 저장한 봉 복원', barSelFrom({ bar: '1W', hidden: ['5m','30m'] }), { hidden: ['5m','30m'], bar: '1W' });
  eq('5-4 숨긴 봉이 저장 봉이면 첫 봉', barSelFrom({ bar: '5m', hidden: ['5m','30m'] }),
     { hidden: ['5m','30m'], bar: '15m' });
  eq('5-5 모르는 봉은 1시간', barSelFrom({ bar: '9h', hidden: [] }), { hidden: [], bar: '1H' });
  eq('5-6 전부 숨긴 저장값은 첫 봉만 숨김으로 고침', barSelFrom({ bar: '1W', hidden: BAR_KEYS.slice() }),
     { hidden: ['5m'], bar: '1W' });
  eq('5-7 객체 숨김도 읽음', barSelFrom({ bar: '4H', hidden: { '1W': true } }), { hidden: ['1W'], bar: '4H' });
  eq('5-8 깨진 문자열 저장값', barSelFrom('nope'), { hidden: [], bar: '1H' });
  eq('5-9 주봉 하나만 남긴 저장값', barSelFrom({ bar: '1W', hidden: ['5m','30m','15m','1H','4H','1Dutc'] }),
     { hidden: ['5m','30m','15m','1H','4H','1Dutc'], bar: '1W' });

  /* 6) x축 표기 규칙 */
  eq('6-1 5분·30분·15분·1시간은 시:분', BAR_KEYS.slice(0,4).map(barAxisMode), ['time','time','time','time']);
  eq('6-2 4시간·일봉은 날짜', [barAxisMode('4H'), barAxisMode('1Dutc')], ['date','date']);
  eq('6-3 주봉은 월/일', barAxisMode('1W'), 'week');
  eq('6-4 모르는 봉은 날짜', barAxisMode('9h'), 'date');
  eq('6-5 분봉 기본 줌 100', ['5m','30m','15m'].map(defaultZoomFor), [100,100,100]);
  eq('6-6 나머지 기본 줌 90', [defaultZoomFor('1H'), defaultZoomFor('4H'), defaultZoomFor('1Dutc'), defaultZoomFor('1W')], [90,90,90,90]);

  /* 7) 사용자 시나리오 — 주봉만 남기고 보기 */
  var hidden = [];
  ['5m','30m','15m','1H','4H','1Dutc'].forEach(function(k){ hidden = setBarVisible(hidden, k, false); });
  var vis = visibleBars(BARS, hidden);
  eq('7-1 주봉만 남김', vis.map(function(b){ return b.k; }), ['1W']);
  eq('7-2 보고 있던 1시간 → 주봉으로 전환', resolveBar('1H', vis), '1W');
  eq('7-3 주봉은 끌 수 없음', setBarVisible(hidden, '1W', false), hidden);
  eq('7-4 다시 15분 켜기', visibleBars(BARS, setBarVisible(hidden, '15m', true)).map(function(b){ return b.k; }), ['15m','1W']);
  eq('7-5 현재 봉이 살아 있으면 그대로', resolveBar('1W', visibleBars(BARS, setBarVisible(hidden, '15m', true))), '1W');

  return __out;
}
"""

ctx = quickjs.Context()
ctx.set_memory_limit(400 * 1024 * 1024)
ctx.eval(PRELUDE)
ctx.eval(BARSELS)
ctx.eval(BNIV)
ctx.eval(DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
fails = [r for r in res if not r['pass']]
for r in res:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print()
print('%d/%d passed' % (len(res) - len(fails), len(res)))
sys.exit(1 if fails else 0)
