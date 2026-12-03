#!/usr/bin/env python3
"""#107·#110 코인·거시 일정 대응 지침 — 메인 최상단 카드 테스트 (2026-12-03 · 이슈 #107·#110)
   실행: python3 scripts/test-macro-guide.py

   · 요청(성훈님, #107): "코인에 코인·거시 주요 일정 나오거나 발표되면 어떻게 진행해야하는지도 제일 상단에 넣어줘"
   · 요청(성훈님, #110): "제일 상단에 일정대응지침은 항상 접혀있고 누르면 펴지게 해줘 / 내용있으면 불만켜줘"
   · 확인하는 것
     1) 상태 계산 — 발표 60분 전 «발표 직전», 그 전은 «발표 예정», 발표 뒤 60분 «발표 직후»,
        6시간 «발표 완료», 그 뒤 «지난 일정» / 시각 미정
     2) 지금 단계 — 방금 발표(60분) > 곧 발표(60분) > 발표 완료(6시간) > 발표 전 > 일정 없음
     3) 일정 고르기 — 다음 일정·최근 발표, 목록은 «최근 발표 1건 + 다가오는 5건» 시간순
     4) 표기 — D-day(오늘/내일/D-n)·시각(MM.DD(요일) HH:MM)·남은 시간(분/시간/일) · 접힌 한 줄용 짧은 문구
     5) 지침 내용 — 4단계(발표 전·직전·직후·완료) 각 3줄 이상, 결과별 표는 카테고리(매크로·만기·언락·규제·업그레이드·휴장)
     6) 화면 — 최상단 카드가 #page-live 첫 섹션, 헤더 한 줄(불·배지·제목) + 본문(지금 할 일·3타일·단계·결과표·일정 상태)
     7) #110 — 기본은 항상 접힘(본문 hidden·collapsed), 헤더 클릭 시 토글, 펼친 채 새로고침해도 다시 접힘(저장 안 함)
     8) #110 — 불은 확인할 일정 내용이 있을 때만 켜짐(직전·직후 warn / 예정 pre / 완료 done / 일정 없음 꺼짐)
     9) 안전 — 표시 전용(저장·주문·매매기록을 건드리지 않음), 일정이 없어도 오류 없음
    10) 회귀 — #86 잠금 CSS·기존 일정 목록 함수 그대로, 1분마다 갱신 등록
"""
import sys, json, quickjs

HTML = open('index.html', encoding='utf-8').read()
PASS = [0]
FAIL = []


def check(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


# ---------------------------------------------------------------- 구조(계약)
MCG_MOD = block('/* ------------------------- #107·#110 일정 대응 지침', '/* ------------------------- planner', '일정 대응 지침 모듈')
SEC = block('<section id="macroSec"', '<div class="live" id="liveCard">', '최상단 카드 HTML')
PAGE = block('<div class="page" id="page-live">', '<!-- ===== 차트 ===== -->', 'page-live')
INIT = block('function init(){', 'if (document.readyState', 'init')
LOAD_EVT = block('async function loadEvents(){', '/* ------------------------- #107·#110 일정 대응 지침', 'loadEvents')

check('id="macroSec"' in PAGE, '#macroSec 가 #page-live 안에 없습니다')
check(PAGE.find('id="macroSec"') < PAGE.find('id="liveCard"'), '#macroSec 가 실시간 가격 카드보다 위에 있지 않습니다')
check(HTML.find('id="lockScreen"') < HTML.find('id="macroSec"'), '잠금 화면 뒤 본문에 카드가 있어야 합니다')
for _id in ('mcgCard', 'mcgHint', 'mcgToggle', 'mcgBody', 'mcgLamp', 'mcgAll'):
    check(_id in SEC, '#macroSec 안에 #%s 가 없습니다' % _id)
check('aria-expanded="false"' in SEC and 'aria-controls="mcgBody"' in SEC, '헤더 버튼에 aria-expanded·aria-controls 가 없습니다')
check('id="mcgBody" hidden' in SEC, '본문(#mcgBody)이 처음부터 펼쳐져 있습니다 — 기본은 접힘이어야 합니다')
check('mcg-card collapsed' in SEC, '카드가 처음부터 collapsed 상태가 아닙니다')
check('aria-labelledby="mcgTitleH2"' in SEC, '섹션에 aria-labelledby 가 없습니다')
check('⚡ 일정 대응 지침' in SEC, '카드 제목 «⚡ 일정 대응 지침» 이 없습니다')
check('지금 할 일 ·' in SEC, '«지금 할 일» 줄이 없습니다')
check('class="mcg-steps"' in SEC, '3타일 영역(.mcg-steps)이 없습니다')
check('mcg-badge-short' in SEC and 'mcg-badge-full' in SEC, '접힌 한 줄용 짧은 배지·펼친 긴 배지가 없습니다')
check('mcgMore' not in SEC, '예전 «전체 지침 보기» 버튼이 남아 있습니다 — 헤더 클릭으로 통일해야 합니다')

# CSS
for sel in ('.macro-sec{', '.mcg-card{', '.mcg-lamp{', '.mcg-lamp.pre{', '.mcg-lamp.done{', '.mcg-lamp.warn{',
            '.mcg-badge.warn{', '.mcg-step.on{', '.mcg-rtbl{', '.mcg-row-b.down{', '.mcg-now b{', '@media (min-width:720px){'):
    check(sel in HTML, 'CSS %s 가 없습니다' % sel)
check('.mcg-steps{grid-template-columns:repeat(3,1fr)}' in HTML, '데스크톱 3열 배치가 없습니다')
check('.mcg-card.collapsed .mcg-when{display:none}' in HTML, '접힌 상태에서 시각 줄을 숨기지 않습니다(한 줄 헤더여야 함)')
check('.mcg-card:not(.collapsed) .mcg-head .evt-car{transform:rotate(180deg)}' in HTML, '펼침 화살표 회전이 없습니다')
check('prefers-reduced-motion:reduce' in HTML, '깜빡임 최소화(prefers-reduced-motion) 대응이 없습니다')

# 표시 전용 계약 — 저장·주문·시트를 건드리지 않습니다
for bad in ('store(', 'localStorage', 'saveTradeLog', 'ensureOpenRecord', 'doOpenPosition', 'fetch(', 'Order'):
    check(bad not in MCG_MOD, '일정 지침 모듈이 %s 를 건드립니다(표시 전용이어야 함)' % bad)
check('renderMacroGuide();' in LOAD_EVT, 'loadEvents 가 지침 카드를 다시 그리지 않습니다')
check('startMacroGuideClock();' in INIT, 'init 에서 지침 시계를 시작하지 않습니다')
check("setInterval(() => { if (!document.hidden) renderMacroGuide(); }, 60000)" in MCG_MOD, '1분 갱신 타이머가 없습니다')
check('html.locked body > *:not(.lock):not(script){visibility:hidden!important}' in HTML, '#86 잠금 CSS 가 사라졌습니다')
check('function renderEvents(){' in HTML and 'function loadEvents(){' in HTML and 'async function loadEvents(){' in HTML, '기존 일정 목록 함수가 사라졌습니다')
check('function evtDetailHtml(' in HTML, '기존 일정 «자세히 보기» 가 사라졌습니다')

# ---------------------------------------------------------------- JS 순수 함수
PRELUDE = r"""
let EVENTS = [];
let EVT_UPDATED = '2026-11-22';
function kstDateKey(d){ const t = new Date((d || new Date()).getTime() + 9*3600*1000); return t.toISOString().slice(0,10); }
function evtDayDiff(fromKey, toKey){ return Math.round((Date.parse(toKey + 'T00:00:00Z') - Date.parse(fromKey + 'T00:00:00Z')) / 86400000); }
function evtDday(n){ if (n <= 0) return 'D-DAY'; if (n === 1) return '내일'; return 'D-' + n; }
function evtWd(key){ return ['일','월','화','수','목','금','토'][new Date(key + 'T00:00:00Z').getUTCDay()]; }
const CARD = { innerHTML: '', classList: {
  s: [],
  toggle(c, on){ const has = this.s.indexOf(c) >= 0; const want = (on === undefined) ? !has : !!on;
    if (want && !has) this.s.push(c); if (!want && has) this.s.splice(this.s.indexOf(c), 1); return want; },
  contains(c){ return this.s.indexOf(c) >= 0; } } };
const HINT = { textContent: '' };
function $(sel){
  if (sel === '#mcgCard') return CARD;
  if (sel === '#mcgHint') return HINT;
  return null;
}
"""
ctx = quickjs.Context()
ctx.eval(PRELUDE + MCG_MOD)


def js(expr):
    return ctx.eval(expr)


def ev(eid, dt, **kw):
    return {'id': eid, 'date': dt[:10], 'time_kst': dt[11:16], 'datetime_kst': dt,
            'title': kw.get('title') or eid, 'category': kw.get('category', 'macro'),
            'importance': kw.get('importance', 'high'), 'importance_kr': kw.get('importance_kr', '상'),
            'symbols': kw.get('symbols', ['ALL'])}


NOW = "Date.parse('2026-12-03T14:09:00+09:00')"

# 1) 일정 하나의 상태
cases = [
    ('2026-12-03T14:39:00+09:00', 'imminent', '발표 직전'),
    ('2026-12-03T15:40:00+09:00', 'pre', '발표 예정'),
    ('2026-12-03T13:59:00+09:00', 'post', '발표 직후'),
    ('2026-12-03T11:09:00+09:00', 'done', '발표 완료'),
    ('2026-12-01T09:00:00+09:00', 'past', '발표 완료'),
]
for dt, key, label in cases:
    ctx.eval('EVENTS = [' + json.dumps(ev('x', dt)) + ']')
    st = json.loads(js('JSON.stringify(mcgStateOf(EVENTS[0], %s))' % NOW))
    check(st['key'] == key and st['label'] == label, '%s 상태가 %s/%s 가 아니라 %s/%s' % (dt, key, label, st['key'], st['label']))
ctx.eval('EVENTS = [' + json.dumps(ev('nt', '2026-12-04T22:30:00+09:00')) + ']')
ctx.eval("EVENTS[0].datetime_kst = null; EVENTS[0].time_kst = null;")
st = json.loads(js('JSON.stringify(mcgStateOf(EVENTS[0], %s))' % NOW))
check(st['key'] == 'pre', '시각 미정(날짜만) 일정은 날짜 00:00 기준 «발표 예정» 이어야 합니다')
st = json.loads(js('JSON.stringify(mcgStateOf({date:""}, %s))' % NOW))
check(st['key'] == 'unknown', '날짜가 없는 일정은 unknown 이어야 합니다')

# 2) 지금 단계 — 우선순위
def phase(evs, now=NOW):
    ctx.eval('EVENTS = ' + json.dumps(evs))
    return json.loads(js('JSON.stringify((function(){ const p = mcgPhase(%s); return { key:p.key, id: p.ev ? p.ev.id : null }; })())' % now))

check(phase([ev('recent', '2026-12-03T13:59:00+09:00'), ev('next', '2026-12-03T14:49:00+09:00')]) == {'key': 'post', 'id': 'recent'},
      '방금 발표(10분 전)가 곧 발표(40분 후)보다 먼저 와야 합니다')
check(phase([ev('recent', '2026-12-03T12:00:00+09:00'), ev('next', '2026-12-03T14:49:00+09:00')]) == {'key': 'imminent', 'id': 'next'},
      '발표 완료보다 60분 안의 다음 일정이 우선이어야 합니다')
check(phase([ev('recent', '2026-12-03T12:00:00+09:00'), ev('next', '2026-12-04T22:30:00+09:00')]) == {'key': 'done', 'id': 'recent'},
      '최근 발표(3시간 전)는 «발표 완료» 단계여야 합니다')
check(phase([ev('next', '2026-12-04T22:30:00+09:00')]) == {'key': 'pre', 'id': 'next'}, '다음 일정만 있으면 «발표 전» 이어야 합니다')
check(phase([]) == {'key': 'none', 'id': None}, '일정이 없으면 none 이어야 합니다')

# 3) 다음 일정·최근 발표·목록
many = [ev('e%d' % i, '2026-12-%02dT22:30:00+09:00' % (5 + i)) for i in range(8)]
ctx.eval('EVENTS = ' + json.dumps([ev('old', '2026-12-01T09:00:00+09:00')] + many))
pk = json.loads(js('JSON.stringify(mcgPick(%s))' % NOW))
check(pk['next']['id'] == 'e0' and pk['recent']['id'] == 'old', 'mcgPick 의 next/recent 가 틀립니다')
rows = json.loads(js('JSON.stringify(mcgListRows(%s).map(e=>e.id))' % NOW))
check(rows == ['old', 'e0', 'e1', 'e2', 'e3', 'e4'], '목록은 «최근 발표 1건 + 다가오는 5건» 이어야 합니다: %s' % rows)
ctx.eval('EVENTS = ' + json.dumps([ev('b', '2026-12-10T04:00:00+09:00'), ev('a', '2026-12-04T22:30:00+09:00')]))
rows = json.loads(js('JSON.stringify(mcgSorted().map(e=>e.id))'))
check(rows == ['a', 'b'], '일정은 시간 오름차순으로 정렬해야 합니다: %s' % rows)

# 4) 표기
ctx.eval('EVENTS = [' + json.dumps(ev('nfp', '2026-12-04T22:30:00+09:00')) + ']')
check(js('mcgWhen(EVENTS[0])') == '12.04(금) 22:30', '일정 시각 표기가 다릅니다: %s' % js('mcgWhen(EVENTS[0])'))
check(js('mcgDday(EVENTS[0], %s)' % NOW) == '내일', '내일 일정은 «내일» 이어야 합니다')
check(js('mcgDday(EVENTS[0], Date.parse("2026-12-01T10:00:00+09:00"))') == 'D-3', '3일 뒤 일정은 D-3 이어야 합니다')
check(js('mcgDday(EVENTS[0], Date.parse("2026-12-04T10:00:00+09:00"))') == 'D-DAY', '당일 일정은 D-DAY 여야 합니다')
ctx.eval("EVENTS[0].time_kst = null;")
check('시각 미정' in js('mcgWhen(EVENTS[0])'), '시각이 없으면 «시각 미정» 이어야 합니다')
ctx.eval('EVENTS = [' + json.dumps(ev('nfp', '2026-12-04T22:30:00+09:00')) + ']')
for mins, want in ((30, '30분'), (90, '1시간 30분'), (120, '2시간'), (1500, '1일 1시간')):
    got = js('mcgMinTxt(%d)' % mins)
    check(got == want, '남은 시간 %d분 표기가 «%s» 가 아니라 «%s»' % (mins, want, got))

# 5) 지침 내용
steps = json.loads(js('JSON.stringify(Object.keys(MCG_STEPS).map(k=>[k, MCG_STEPS[k].length]))'))
check([k for k, _ in steps] == ['pre', 'imminent', 'post', 'done'], '단계는 발표 전·직전·직후·완료 4개여야 합니다: %s' % steps)
check(all(n >= 3 for _, n in steps), '단계마다 지침이 3줄 이상이어야 합니다: %s' % steps)
check('신규 진입' in js('MCG_STEPS.pre[0]'), '발표 전 지침에 «신규 진입» 기준이 없습니다')
check('첫 15분봉' in js('MCG_STEPS.post[0]'), '발표 직후 지침에 «첫 15분봉» 기준이 없습니다')
check('되돌려' in js('MCG_STEPS.done[0]'), '발표 완료 지침에 «되돌림» 확인이 없습니다')
macro_rows = json.loads(js('JSON.stringify(mcgRows("macro"))'))
check(len(macro_rows) == 3 and '상회' in macro_rows[0][0] and '부합' in macro_rows[1][0] and '하회' in macro_rows[2][0],
      '매크로 결과별 표는 상회·부합·하회 3행이어야 합니다: %s' % macro_rows)
check('롱 신규 진입 금지' in macro_rows[0][2] and '추격' in macro_rows[2][2], '매크로 결과별 대응 문구가 부족합니다')
check('상회' not in js('JSON.stringify(mcgRows("expiry"))'), '만기 일정에 매크로 상회/하회 기준이 들어가면 안 됩니다')
check('만기' in ' '.join(r[0] for r in json.loads(js('JSON.stringify(mcgRows("expiry"))'))), '만기 결과 표가 만기 기준이 아닙니다')
check(json.loads(js('JSON.stringify(mcgRows("nope"))')) == macro_rows, '모르는 카테고리는 매크로 기준으로 떨어져야 합니다')
for cat in ('unlock', 'regulatory', 'upgrade', 'holiday'):
    check(len(json.loads(js('JSON.stringify(mcgRows("%s"))' % cat))) == 3, '%s 결과별 대응이 3행이 아닙니다' % cat)
check('강경' in js('mcgRowShort("regulatory")'), '규제 타일 요약에 «강경» 기준이 없습니다')

# 6) 화면 — 실제 일정(crypto-events.json)으로 그리기
real = json.load(open('crypto-events.json', encoding='utf-8'))
ctx.eval('EVENTS = ' + json.dumps(real['events']) + '; EVT_UPDATED = ' + json.dumps(real['updated_at'][:10]))
js('mcgOpen = false; renderMacroGuide(%s)' % NOW)
out = js('CARD.innerHTML')
check('발표 예정 · 내일' in out, '다음 일정 배지가 «발표 예정 · 내일» 이 아닙니다')
check('미국 고용보고서' in out, '다음 일정(고용보고서)이 카드에 없습니다')
check('지금 할 일' in out and '신규 진입 자제' in out, '«지금 할 일» 지침이 없습니다')
tiles = out.count('class="mcg-step"') + out.count('class="mcg-step on"')
check(tiles == 3, '펼친 화면은 3타일이어야 합니다: %d' % tiles)
check('mcg-step on' in out, '지금 단계 타일이 강조되지 않습니다')
check('⚡ 시장 자극' in out, '일정의 시장 자극 요약이 없습니다')
check('단계별 대응 지침' in out, '펼친 화면에 단계별 지침이 없습니다')
check('매크로 지표 결과별 대응' in out, '펼친 화면에 결과별 표 제목이 없습니다')
blocks = out.count('class="mcg-block"') + out.count('class="mcg-block on"')
check(blocks == 4, '단계 블록은 4개여야 합니다: %d' % blocks)
check('일정 상태' in out, '펼친 화면에 일정 상태 목록이 없습니다')
check('발표 완료' in out and '발표 예정' in out, '일정 상태에 «발표 완료»·«발표 예정» 이 함께 있어야 합니다')
check('기준일 ' + real['updated_at'][:10] in out, '데이터 기준일이 표기되지 않습니다')
# #110 기본은 접힘 — 본문 hidden·collapsed·aria-expanded=false, 헤더 한 줄만 노출
check('id="mcgBody" hidden' in out, '기본 렌더는 본문이 접혀 있어야 합니다')
check('id="mcgToggle"' in out and 'aria-controls="mcgBody"' in out, '헤더 토글 버튼이 없습니다')
check('aria-expanded="false"' in out, '접힌 상태의 aria-expanded 가 false 가 아닙니다')
check(js('CARD.classList.contains("collapsed")'), '접힌 상태에서 카드에 collapsed 클래스가 없습니다 — CSS 한 줄 규칙이 안 먹습니다')
check('mcg-lamp pre' in out, '확인할 일정이 있는데 접힌 헤더의 불이 켜지지 않았습니다')
check('mcg-badge-short">예정 · 내일' in out, '접힌 한 줄의 짧은 상태 문구가 «예정 · 내일» 이 아닙니다')
# #110 펼침 — same data, mcgOpen=true 면 본문까지 보입니다
js('mcgOpen = true; renderMacroGuide(%s)' % NOW)
out2 = js('CARD.innerHTML')
check('id="mcgBody" hidden' not in out2, '펼친 상태에서는 본문이 보여야 합니다')
check(not js('CARD.classList.contains("collapsed")'), '펼친 상태에서 collapsed 클래스가 남아 있습니다')
check('aria-expanded="true"' in out2, '펼친 상태의 aria-expanded 가 true 가 아닙니다')
check('지금 할 일' in out2 and '단계별 대응 지침' in out2, '펼친 상태에 지금 할 일·단계 지침이 없습니다')
check('12.04(금) 22:30 KST' in out2, '펼친 헤더의 시각 줄이 없습니다')
js('mcgOpen = false')

# 발표 직후 — 지금 할 일이 «직후» 지침으로 바뀌는지 + 불 warn
ctx.eval('EVENTS = ' + json.dumps([ev('rel', '2026-12-03T13:59:00+09:00', title='미국 CPI(11월분)', category='macro',
                                       stimulus_summary='물가 둔하면 반등, 뜨거우면 급락')]))
js('mcgOpen = false; renderMacroGuide(%s)' % NOW)
out = js('CARD.innerHTML')
check('발표 직후 · 10분 경과' in out, '발표 직후 배지가 없습니다: %s' % out[:200])
check('첫 15분봉 마감까지 관망' in out, '발표 직후 «지금 할 일» 이 직후 지침이 아닙니다')
check('mcg-badge warn' in out, '발표 직후 배지는 주의 색이어야 합니다')
check('mcg-lamp warn' in out, '발표 직후에는 접힌 헤더의 불이 주황(warn)이어야 합니다')
check('mcg-badge-short">직후 10분' in out, '접힌 한 줄의 짧은 문구가 «직후 10분» 이 아닙니다')

# 발표 완료(3시간 전) + 다음 일정 먼 경우 — 불 done
ctx.eval('EVENTS = ' + json.dumps([ev('rel3', '2026-12-03T11:00:00+09:00', title='미국 PPI'), ev('nx', '2026-12-10T04:00:00+09:00', title='FOMC', category='macro')]))
js('renderMacroGuide(%s)' % NOW)
out = js('CARD.innerHTML')
check('발표 완료 · 3시간 9분 경과' in out, '발표 완료 경과 표기가 없습니다: %s' % out[:200])
check('첫 반응 되돌림 확인' in out, '발표 완료 «지금 할 일» 이 완료 지침이 아닙니다')
check('mcg-lamp done' in out, '발표 완료 구간에서는 불이 초록(done)이어야 합니다')

# 발표 직전 — 불 warn
ctx.eval('EVENTS = ' + json.dumps([ev('soon', '2026-12-03T14:49:00+09:00', title='미국 고용보고서')]))
js('renderMacroGuide(%s)' % NOW)
out = js('CARD.innerHTML')
check('발표 직전 · 40분 남음' in out, '발표 직전 배지 표기가 없습니다')
check('예약주문 보류' in out, '발표 직전 «지금 할 일» 에 예약주문 보류가 없습니다')
check('mcg-lamp warn' in out, '발표 직전에는 불이 주황(warn)이어야 합니다')
check('mcg-badge-short">직전 40분' in out, '접힌 한 줄의 짧은 문구가 «직전 40분» 이 아닙니다')

# 일정이 하나도 없을 때 — 불 꺼짐
ctx.eval('EVENTS = []')
js('renderMacroGuide(%s)' % NOW)
out = js('CARD.innerHTML')
check('등록된 예정 일정이 없습니다' in out, '일정이 없을 때 안내가 없습니다')
check('평소 규칙대로 대응' in out, '일정이 없을 때 기본 지침이 없습니다')
check('표시할 일정이 없습니다' in out, '일정이 없을 때 목록 안내가 없습니다')
check('mcg-lamp pre' not in out and 'mcg-lamp warn' not in out and 'mcg-lamp done' not in out,
      '일정 내용이 없는데 불이 켜져 있습니다')
check('<span class="mcg-lamp" id="mcgLamp"' in out, '불 자체(꺼진 상태)가 헤더에 없습니다')
check('mcg-badge-short">일정 없음' in out, '일정이 없을 때 짧은 문구가 «일정 없음» 이 아닙니다')

# 7) #110 펼침 상태는 화면 안에서만 유지 — 다시 그려도 그대로, 저장소에는 남기지 않음
ctx.eval('EVENTS = ' + json.dumps(real['events']) + '; mcgOpen = true; renderMacroGuide(%s)' % NOW)
out = js('CARD.innerHTML')
check('id="mcgBody" hidden' not in out, '펼친 뒤 다시 그리면 펼침이 유지되어야 합니다')
check(not js('CARD.classList.contains("collapsed")'), '펼친 뒤 다시 그려도 collapsed 가 아니어야 합니다')
ctx.eval('mcgOpen = false')
check('let mcgOpen = false' in MCG_MOD, '펼침 상태의 기본값이 «접힘» 이 아닙니다')
check('localStorage' not in MCG_MOD and 'sessionStorage' not in MCG_MOD,
      '펼침 상태를 저장소에 남깁니다 — 새로고침해도 접혀 있어야 합니다')

# 8) 토글 클릭 처리 — #mcgCard 에 위임 리스너, 상태는 mcgSetOpen 한 곳에서
bind = block('function bindMacroGuide(){', 'function startMacroGuideClock(){', 'bindMacroGuide')
check("closest('#mcgToggle')" in bind, '#mcgToggle 클릭 위임이 없습니다')
check('mcgSetOpen(!mcgOpen)' in bind, '클릭이 펼침 상태를 바꾸지 않습니다')
check('function mcgSetOpen(' in MCG_MOD, '펼침/접힘 함수(mcgSetOpen)가 없습니다')
setopen = block('function mcgSetOpen(', '/* 화면에 그리기', 'mcgSetOpen')
check('body.hidden = !mcgOpen' in setopen, '본문 표시를 갱신하지 않습니다')
check("classList.toggle('collapsed', !mcgOpen)" in setopen, 'collapsed 클래스를 갱신하지 않습니다')
check('aria-expanded' in setopen, 'aria-expanded 를 갱신하지 않습니다')
check('aria-label' in setopen, '버튼 설명(접기/펼치기)을 갱신하지 않습니다')
check(bind.count("addEventListener('click'") == 1, '헤더 클릭 리스너는 하나여야 합니다')

print('%d/%d passed' % (PASS[0], PASS[0] + len(FAIL)))
for f in FAIL:
    print('  ✗ ' + f)
sys.exit(1 if FAIL else 0)
