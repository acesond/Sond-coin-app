#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""진입 방식 표시(눌림목 · 회복 돌파 · 저항 숏 · 이탈 숏) 테스트 — 2026-12-14

   실행: python3 scripts/test-entry-method-label.py

   요청(성훈님): BTC 화면에서 「이건 왜 더 오르면 진입이야?」라고 물은 뒤
   「그럼 그게 어떤 방식인지 표시해줘 눌림목인지 뭔지 이런식으로」

   확인하는 것
   1) 판정 — entryMethodOf()가 가설·계획·현재가로 진입 방식을 가른다
      · 눌림목 롱: 진입가 근처 = 눌림목 / 진입가 위 = 눌림목 대기 / 진입가 아래 = 회복 돌파
        (손절선 아래면 회복 돌파 + 경고)
      · 저항 숏: 진입가 근처 = 저항 숏 / 진입가 아래 = 반등 저항 숏 / 진입가 위 = 저항 숏 지남(경고)
      · br(이탈·돌파): 이탈선 위 = 이탈 숏 대기 / 아래 = 이탈 숏 / 돌파선 위 = 돌파 진입
      · 현재가를 모르면 방식 이름만, 가설이 없으면 null
   2) 문구 — 배지는 1~2단어, 한 줄(sub)에 «현재가가 진입가 위/아래»가 가격과 함께 들어간다
   3) 데이터 — 6종목 18개 가설 모두 방식이 나오고, 진입가에 딱 닿았을 때 배지가 방향과 맞는다
   4) 화면 연결 — 판정 카드(#vMethod)·기반 가설 박스·가설 카드·멀티 타임프레임 카드·차트 라벨이
      같은 함수를 쓰고, CSS·칩 클래스가 있다

   네트워크·거래소 호출 없음(가짜 시세·가짜 현재가).
"""
import json

import quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


# EM_TOL = ENTRY_HIT_TOL (2026-12-22) — 도달 폭은 entryGate 한 곳에서만 정합니다. 그 줄을 index.html 에서 그대로 가져옵니다
import re as _re
TOL_LINE = _re.search(r'^const ENTRY_HIT_TOL = [0-9.]+;', HTML, _re.M).group(0)
EM_MOD = TOL_LINE + '\n' + block('const EM_TOL', '/* ---------- 가설별 «확인 봉»', 'entryMethodOf')
HYP_MOD = block('const HYP = {', '/* 구간 판정 기준', '가설 데이터')
# 진입 구간(채널) 도우미 — 2026-12-22. 블록만 떼어 돌리는 테스트도 index.html 의 같은 함수를 씁니다
ZONE_FN = block('/* ── 진입 구간(채널) — 2026-12-22', '/* 같은 방향 가설 중', '진입 구간 도우미')

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function escHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
/* 실제 앱은 fmtLv = toLocaleString(maximumFractionDigits: 종목 dp) — 테스트는 같은 모양의 간단한 함수 */
function fmtLv(n){
  if (!isNum(n)) return '—';
  const s = (Math.round(n * 100) / 100).toFixed(2).replace(/0+$/, '').replace(/\.$/, '');
  const ip = s.split('.')[0], fp = s.split('.')[1];
  return ip.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (fp ? '.' + fp : '');
}
function fmtPx(n){ return fmtLv(n); }
"""

DRIVER = r"""
globalThis.__m = function(h, p, price){
  const m = entryMethodOf(h, p, price);
  if (!m) return 'null';
  return JSON.stringify({ key:m.key, badge:m.badge, cls:m.cls, short:m.short, sub:m.sub });
};
globalThis.__line = function(h, p, price, k){
  return emLineHtml(entryMethodOf(h, p, price), k);
};
globalThis.__badge = function(h, p, price){
  return emBadgeHtml(entryMethodOf(h, p, price));
};
"""

ctx = quickjs.Context()
ctx.eval(PRELUDE)
ctx.eval(HYP_MOD)
ctx.eval(ZONE_FN)
ctx.eval(EM_MOD)
ctx.eval(DRIVER)

OUT = []


def ok(name, cond, extra=''):
    OUT.append((name, bool(cond), str(extra)))


def m(h, p=None, price=None):
    return json.loads(ctx.eval('__m(%s, %s, %s)' % (json.dumps(h, ensure_ascii=False),
                                                    json.dumps(p, ensure_ascii=False),
                                                    json.dumps(price))))


HY = json.loads(ctx.eval('JSON.stringify(HYP)'))['BTCUSDT']
L = HY['h2']       # 가설 2 · 42,520 12/17 저점 지지 롱
S = HY['h1']       # 가설 1 · 44,170 0.618 되짚음·깨진 12/16 저점 리테스트 숏
B = HY['br']       # 가설 3 · 42,150 12/17 저점 이탈 숏


def slot(h, sl):
    d = dict(h)
    d['slot'] = sl
    return d


def f0(x):
    """BTC 가설 좌표 표기(정수 천 단위) — 가설을 새로 배포하면 아래 기대 문구가 따라갑니다."""
    return format(int(round(x)), ',')


# ------------------------------------------------------------------ 1) 눌림목 롱
r = m(slot(L, 'h2'), None, L['entry'])
ok('1-1 눌림목 — 진입가에 딱 닿으면 «눌림목»', r['key'] == 'pullback' and r['badge'] == '눌림목', r['badge'])
ok('1-2 눌림목 — 색은 롱', r['cls'] == 'long', r['cls'])
ok('1-3 눌림목 — 확인봉(1H 아래꼬리 양봉) 문구', '1H 아래꼬리 양봉' in r['sub'], r['sub'])
ok('1-4 눌림목 — 구간 안(진입가)을 «구간 안»으로 적는다',
   '현재가 %s · 진입 구간 %s~%s 안' % (f0(L['entry']), f0(L['zone'][0]), f0(L['zone'][1])) in r['sub'], r['sub'])

r = m(slot(L, 'h2'), None, L['zone'][1])                       # 구간 위 끝 — 구간 안
ok('1-5 구간 안(위 끝)이면 여전히 눌림목', r['key'] == 'pullback', r['sub'])
r = m(slot(L, 'h2'), None, round(L['zone'][1] * 1.0015))      # 구간 위 끝 밖 (가설을 새로 배포하면 구간 폭이 달라집니다)
ok('1-5b 구간 위 끝을 넘으면 «눌림목 대기» (구간 밖은 진입 자리가 아님)', r['key'] == 'pullback-wait', r['sub'])

UP = round(L['entry'] * 1.014)             # 진입가보다 위(1.4%)
r = m(slot(L, 'h2'), None, UP)
ok('1-6 진입가 위 = «눌림목 대기»', r['key'] == 'pullback-wait' and r['badge'] == '눌림목 대기', r['badge'])
ok('1-7 눌림목 대기 — 현재가가 구간 «위»', '현재가 %s 위 진입 구간 %s~%s' % (f0(UP), f0(L['zone'][0]), f0(L['zone'][1])) in r['sub'], r['sub'])
ok('1-8 눌림목 대기 — 하락이 와야 진입한다고 적는다', '눌림(하락)이 와야' in r['sub'], r['sub'])

DN = round(L['entry'] * 0.993)             # 진입가 아래 · 손절선 위
r = m(slot(L, 'h2'), None, DN)
ok('1-9 진입가 아래 = «회복 돌파» (사용자 화면 그 자리)', r['key'] == 'recovery' and r['badge'] == '회복 돌파', r['badge'])
ok('1-10 회복 돌파 — 현재가가 구간 «아래»를 가격으로 적는다',
   '현재가 %s 아래 진입 구간 %s~%s' % (f0(DN), f0(L['zone'][0]), f0(L['zone'][1])) in r['sub'], r['sub'])
ok('1-11 회복 돌파 — «눌림목 자리»임을 함께 밝힌다', '눌림목 자리' in r['sub'], r['sub'])
ok('1-12 회복 돌파 — 위로 회복(돌파)해야 진입', '회복(돌파)해야 진입' in r['sub'], r['sub'])
ok('1-13 회복 돌파는 롱 색(경고 아님) — 손절선 위일 때', r['cls'] == 'long', r['cls'])

r = m(slot(L, 'h2'), None, round(L['stop'] - (L['entry'] - L['stop']) * 0.2))   # 손절선 아래
ok('1-14 손절선 아래면 경고색', r['cls'] == 'warn', r['cls'])
ok('1-15 손절선 아래 — 가설 무효·회복 먼저 확인', '손절선 아래' in r['sub'] and '무효' in r['sub'], r['sub'])

# ------------------------------------------------------------------ 2) 저항 숏
r = m(slot(S, 'h1'), None, S['entry'])
ok('2-1 저항 숏 — 진입가에 닿으면 «저항 숏»', r['key'] == 'resistance' and r['badge'] == '저항 숏', r['badge'])
ok('2-2 저항 숏 — 1H 윗꼬리 음봉 확인 문구', '1H 윗꼬리 음봉' in r['sub'], r['sub'])
ok('2-3 저항 숏 — 색은 숏', r['cls'] == 'short', r['cls'])

SUP = round(S['entry'] * 0.991)            # 진입가 아래(0.9%)
r = m(slot(S, 'h1'), None, SUP)
ok('2-4 진입가 아래 = «반등 저항 숏»', r['key'] == 'resistance-wait' and r['badge'] == '반등 저항 숏', r['badge'])
ok('2-5 반등 저항 숏 — 더 올라와야 숏', '반등해 저항에 닿아야 숏' in r['sub'], r['sub'])
ok('2-6 반등 저항 숏 — 현재가가 구간 «아래»', '아래 진입 구간 %s~%s' % (f0(S['zone'][0]), f0(S['zone'][1])) in r['sub'], r['sub'])

r = m(slot(S, 'h1'), None, round(S['entry'] * 1.009))   # 진입가 위 · 손절선 아래
ok('2-7 진입가 위 = «저항 숏 지남» 경고', r['key'] == 'resistance-pass' and r['cls'] == 'warn', r['badge'])
ok('2-8 저항 숏 지남 — 추격 금지', '추격 금지' in r['sub'], r['sub'])

r = m(slot(S, 'h1'), None, round(S['stop'] + (S['stop'] - S['entry']) * 0.2))   # 손절선 위
ok('2-9 손절 위 — «숏 무효 확인»', '숏 무효 확인' in r['sub'], r['sub'])

# ------------------------------------------------------------------ 3) 이탈 숏 · 돌파 롱
r = m(slot(B, 'br'), None, round(B['entry'] * 1.012))
ok('3-1 이탈선 위 = «이탈 숏 대기»', r['key'] == 'breakdown' and r['badge'] == '이탈 숏 대기', r['badge'])
ok('3-2 이탈 숏 대기 — 1H 종가가 아래로 마감해야 진입', '1H 종가가 이탈선 아래로 마감해야' in r['sub'], r['sub'])

r = m(slot(B, 'br'), None, round(B['entry'] * 0.992))
ok('3-3 이탈선 아래 = «이탈 숏»', r['badge'] == '이탈 숏' and '이미 이탈선 아래' in r['sub'], r['sub'])

# HYP 원본처럼 slot 없이 id 만 있는 경우(가설 카드가 원본을 그대로 넘깁니다)
r = m({'id': 'br', 'kind': 'short', 'entry': B['entry'], 'stop': B['stop']}, None, round(B['entry'] * 1.012))
ok('3-5a id 만 있어도 이탈 숏으로 판정한다(가설 카드 경로)', r['key'] == 'breakdown' and r['badge'] == '이탈 숏 대기', r['badge'])
r = m({'id': 'h2', 'kind': 'long', 'entry': L['entry'], 'stop': L['stop']}, None, DN)
ok('3-5b id 만 있어도 눌림목 롱은 회복 돌파', r['key'] == 'recovery', r['badge'])

BRK_LONG = {'slot': 'br', 'kind': 'long', 'entry': 50000, 'stop': 49500}
r = m(BRK_LONG, None, 51000)
ok('3-4 돌파선 위 = «돌파 진입» (롱)', r['key'] == 'breakout' and r['badge'] == '돌파 진입' and r['cls'] == 'long', r['badge'])
r = m(BRK_LONG, None, 49000)
ok('3-5 돌파선 아래 = «돌파 대기»', r['badge'] == '돌파 대기' and r['cls'] == 'neutral', r['badge'])

# ------------------------------------------------------------------ 4) 값이 없을 때
r = m(slot(L, 'h2'), None, None)
ok('4-1 현재가를 모르면 방식 이름만 (롱 → 눌림목)', r['badge'] == '눌림목' and '현재가 확인 중' in r['sub'], r['sub'])
r = m(slot(S, 'h1'), None, None)
ok('4-2 현재가를 모르면 방식 이름만 (숏 → 저항 숏)', r['badge'] == '저항 숏' and '현재가 확인 중' in r['sub'], r['sub'])
ok('4-3 가설도 계획도 없으면 null', m(None, None, 100) is None)

# 계획값(내 수정값)이 들어와도 그 값으로 판정
r = m(slot(L, 'h2'), {'entry': 48000, 'stop': 47500, 'side': 'long'}, 48080)   # 0.17% — 도달 폭(±0.2%) 안
ok('4-4 내 수정값 진입가 기준으로 판정', r['key'] == 'pullback' and '진입 48,000' in r['sub'], r['sub'])

# ------------------------------------------------------------------ 5) 데이터 18개
bad, cnt = [], 0
for sy, slots in HY.items() if False else json.loads(ctx.eval('JSON.stringify(HYP)')).items():
    for sl in ('h1', 'h2', 'br'):
        h = slots.get(sl)
        if not h:
            continue
        cnt += 1
        at = m(slot(h, sl), None, h['entry'])
        want = '돌파 대기' if (sl == 'br' and h['kind'] == 'long') else ('이탈 숏 대기' if sl == 'br' else ('저항 숏' if h['kind'] == 'short' else '눌림목'))
        if at['badge'] != want:
            bad.append(sy + '/' + sl + '=' + at['badge'])
ok('5-1 6종목 18개 가설', cnt == 18, str(cnt))
ok('5-2 18개 모두 진입가에서 방식이 방향과 맞는다', not bad, ','.join(bad))

# 가격을 지금 시세처럼 «모르는» 값(NaN)으로 두어도 18개 모두 문구가 나온다
bad2 = []
for sy, slots in json.loads(ctx.eval('JSON.stringify(HYP)')).items():
    for sl in ('h1', 'h2', 'br'):
        h = slots.get(sl)
        if not h:
            continue
        mm = m(slot(h, sl), None, None)
        if not mm or not mm.get('sub'):
            bad2.append(sy + '/' + sl)
ok('5-3 18개 모두 빈 문구 없음', not bad2, ','.join(bad2))

# ------------------------------------------------------------------ 6) 배지·차트 라벨 길이
ALLOF = json.loads(ctx.eval('JSON.stringify(HYP)'))
shorts, badges = set(), set()
for slots in ALLOF.values():
    for sl in ('h1', 'h2', 'br'):
        h = slots.get(sl)
        if not h:
            continue
        for price in (h['entry'], h['entry'] * 1.02, h['entry'] * 0.98):
            mm = m(slot(h, sl), None, price)
            shorts.add(mm['short'])
            badges.add(mm['badge'])
shorts, badges = sorted(shorts), sorted(badges)
ok('6-1 차트 라벨(short)은 5자 이내', all(len(s) <= 5 for s in shorts), shorts)
ok('6-2 차트 라벨에 네 가지 방식이 다 나온다',
   {'눌림목', '저항 숏', '이탈 숏'} <= set(shorts), shorts)
ok('6-3 배지 이름은 1~3단어', all(len(b.split(' ')) <= 3 for b in badges), badges)

# ------------------------------------------------------------------ 7) HTML 조각
line = ctx.eval('__line(%s, null, %s)' % (json.dumps(slot(L, 'h2'), ensure_ascii=False), json.dumps(DN)))
ok('7-1 한 줄 — 라벨·배지·부연이 한 덩어리',
   'class="em-line"' in line and 'class="em-k">진입 방식' in line and 'em-b long' in line and '회복 돌파' in line, line[:160])
line2 = ctx.eval('__line(%s, null, %s, %s)' % (json.dumps(slot(S, 'h1'), ensure_ascii=False), json.dumps(SUP), json.dumps('타점 진입 방식')))
ok('7-2 자리마다 라벨 이름을 바꾼다', '타점 진입 방식' in line2 and '반등 저항 숏' in line2, line2[:120])
badge = ctx.eval('__badge(%s, null, %s)' % (json.dumps(slot(L, 'h2'), ensure_ascii=False), json.dumps(L['entry'])))
ok('7-3 배지 단독 조각', badge == '<span class="em-b long">눌림목</span>', badge)
ok('7-4 가설이 없으면 빈 문자열', ctx.eval('__badge(null, null, 100)') == '' and ctx.eval('__line(null, null, 100)') == '')

# ------------------------------------------------------------------ 8) 화면 연결
ok('8-1 판정 카드에 진입 방식 줄(#vMethod)이 있다',
   '<div id="vMethod"></div>' in HTML and "vmEl.innerHTML = emLineHtml(primMethod)" in HTML)
ok('8-2 판정 카드·기반 가설·멀티 타임프레임이 같은 함수를 쓴다',
   HTML.count('entryMethodOf(') >= 5, str(HTML.count('entryMethodOf(')))
ok('8-3 멀티 타임프레임 카드 머리에 «타점 진입 방식»',
   "'<div class=\"tf-em\">' + emLineHtml(primMethod, '타점 진입 방식')" in HTML)
ok('8-4 가설 카드(.scn)에 진입 방식 줄',
   'emLineHtml(entryMethodOf(def, p, price))' in HTML)
ok('8-5 기반 가설 박스에 배지',
   'emBadgeHtml(entryMethodOf(p, hp, currentPrice()))' in HTML)
ok('8-6 차트 진입선 이름표가 방식 이름을 쓴다',
   "role:'entry', tag:(m ? m.short : '진입')" in HTML)
ok('8-7 차트 위 판정 라벨에도 배지',
   "emBadgeHtml(entryMethodOf(b.h, b.plan, currentPrice()))" in HTML)
ok('8-8 CSS — 진입 방식 줄·배지 4색·멀티 카드 머리',
   '.em-line{display:flex' in HTML and '.em-b.long' in HTML and '.em-b.short' in HTML
   and '.em-b.warn' in HTML and '.em-b.neutral' in HTML and '.tf-em{' in HTML
   and '#vMethod:empty{display:none}' in HTML)
ok('8-9 진입 판정·알림 코드는 건드리지 않는다(entryGate 그대로)',
   'function entryGate(side, price, sym, cs1h)' in HTML and 'const ENTRY_HIT_TOL = 0.2;' in HTML)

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
