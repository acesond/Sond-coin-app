#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""진입 타이밍 박스 — ‘필요 조건’·‘직전 마감’ 문구 구분 테스트 (2026-12-04 · 이슈 #111)

   실행: python3 scripts/test-entry-timing-label.py

   요청(성훈님): 코인 판정 화면 진입 타이밍 박스에서 «필요한 캔들 조건»과 «직전 확정봉 현황»이
   한 줄에 이어져, 직전 봉 모양(예: 음봉·윗꼬리)이 앞으로 필요한 조건처럼 헷갈린다.

   확인하는 것
   1) 구조 — 진입 타이밍 박스가 「필요 조건」·「직전 마감」 두 줄을 라벨과 함께 따로 그린다
      (예전처럼 detail 한 줄만 그리지 않는다)
   2) 판정값 — entryTiming()이 need·lastLine·lastOk를 함께 돌려준다
      · need 에는 «직전 …» 현황이 섞이지 않고, lastLine 에는 «필요» 조건이 섞이지 않는다
      · lastLine 은 «시각 봉 모양 (고가 … · 종가 … / 충족·미충족) · 현재 … 봉 … 진행 중» 형식
   3) ② 캔들·저항·지지 카드의 ‘필요한 모양’이 진입 타이밍 박스와 같은 함수(candleNeedLine)를 쓰고,
      직전 확정봉 현황도 같은 판정(candleConfirm)으로 붙는다 — 두 곳이 모순되지 않는다
   4) 판정 자체는 그대로 — go/wait/hold 상태·분기·goNow 문구가 시나리오대로다

   네트워크·거래소 호출 없음(가짜 시세·가짜 캔들).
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


TIMING_MOD = block('function nextHourInfo(){', '/* ------------------------- render: live / chips / legend',
                   'nextHourInfo+candleShape+entryTiming')
ZONE_MOD = block('const ZONE_DEF = {', '/* 감시선', 'ZONE_DEF')
# 진입 구간(채널) 도우미 — 2026-12-22. 블록만 떼어 돌리는 테스트도 index.html 의 같은 함수를 씁니다
ZONE_FN = block('/* ── 진입 구간(채널) — 2026-12-22', '/* 같은 방향 가설 중', '진입 구간 도우미')
import re as _re2
TOL_LINE2 = _re2.search(r'^const ENTRY_HIT_TOL = [0-9.]+;', HTML, _re2.M).group(0)
HYP_MOD = block('const HYP = {', '/* 구간 판정 기준', 'HYP')
BOX_MOD = block('function renderVTiming(tm, host){', '/* 완전 진입 조건', 'renderVTiming')
# 이 박스는 판정 카드(#vTiming)와 자동 1 카드(#a1Timing)가 같은 함수로 함께 그립니다(2026-12-14).
EVIZ_MOD = block('function renderEvViz(a){', '/* ------------------------- 🤖 자동 1', 'renderEvViz')

OUT = []


def ok(name, cond, extra=''):
    OUT.append((name, bool(cond), str(extra)))


# ---------------------------------------------------------------- 구조
ok('1-1 진입 타이밍 박스에 「필요 조건」 라벨이 있다',
   '<span class="vt-lbl">필요 조건</span>' in BOX_MOD)
ok('1-2 진입 타이밍 박스에 「직전 마감」 라벨이 있다',
   '<span class="vt-lbl">직전 마감</span>' in BOX_MOD)
ok('1-3 두 줄을 각각 vt-need · vt-last 로 그린다',
   'vt-line vt-need' in BOX_MOD and 'vt-line vt-last' in BOX_MOD,
   [l.strip() for l in BOX_MOD.split('\n') if 'vt-need' in l or 'vt-last' in l][:2])
ok('1-4 detail 한 줄만 그리던 옛 방식이 남아 있지 않다(폴백으로만)',
   "!tm.need && !tm.lastLine && tm.detail" in BOX_MOD)
ok('1-5 필요 조건·직전 마감 라벨 CSS 가 있다',
   '.vtiming .vt-need .vt-lbl' in HTML and '.vtiming .vt-last .vt-lbl' in HTML)
ok('1-6 충족·미충족에 따라 직전 마감 라벨 색이 갈린다',
   '.vt-line.vt-last.vt-ok .vt-lbl' in HTML and '.vt-line.vt-last.vt-pend .vt-lbl' in HTML)
ok('1-7 ② 카드의 ‘필요한 모양’이 공용 함수를 쓴다(옛 하드코딩 문구 없음)',
   'candleNeedLine(side)' in EVIZ_MOD and "isS ? '라인까지 올라와 1H 윗꼬리 음봉이어야 ② 성립'" not in HTML)
ok('1-8 ② 카드에 직전 확정봉 현황 줄이 붙는다',
   'evviz-need-sub' in EVIZ_MOD and 'candleConfirm(l1, s1, pos1' in EVIZ_MOD)
ok('1-9 미충족 시 대응 줄이 있다', '<span class="vt-lbl">미충족 시 대응</span>' in BOX_MOD)
ok('1-10 미충족 시 대응 라벨·색 CSS', '.vt-line.vt-fallback' in HTML and '.vt-fallback .vt-lbl' in HTML)
ok('1-11 대응 줄은 가설·존 값에서 동적 생성된다',
   'function timingFallback(' in TIMING_MOD and 'fallback: timingFallback(' in TIMING_MOD)

# ---------------------------------------------------------------- 판정 실행
PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
/* HYP 는 실제 가설값을 씁니다 — ‘미충족 시 대응’이 가설 이름·무효화선을 그대로 쓰는지 보려면 필요 */
const DP = { 'BTCUSDT': 2, 'XRPUSDT': 4 };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function symOf(id){ return { id:id, dp: (DP[id] === undefined ? 2 : DP[id]) }; }
function fmtN(n, d){
  if (!isNum(n)) return '—';
  const dd = (d === undefined) ? 2 : d;
  const s = Math.abs(n).toFixed(dd);
  const dot = s.indexOf('.');
  const ip = dot < 0 ? s : s.slice(0, dot);
  const fp = dot < 0 ? '' : s.slice(dot + 1);
  const grp = ip.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return (n < 0 ? '-' : '') + grp + (fp ? '.' + fp : '');
}
function fmtPct(n, d){
  if (!isNum(n)) return '—';
  return (n > 0 ? '+' : '') + n.toFixed(d === undefined ? 2 : d) + '%';
}
function kst(ts){
  const d = new Date(ts + 9 * 3600 * 1000);
  const p = v => (v < 10 ? '0' : '') + v;
  return p(d.getUTCHours()) + ':' + p(d.getUTCMinutes());
}
"""

DRIVER = r"""
globalThis.__timing = function(a, cs){
  const t = entryTiming(a, cs || []);
  return JSON.stringify({ state:t.state, branch:t.branch, label:t.label, need:t.need || '',
    lastLine:t.lastLine || '', lastOk: (t.lastOk === undefined ? null : t.lastOk),
    fallback:t.fallback || '',
    detail:t.detail || '', at:t.at, mins:t.mins });
};
globalThis.__needLine = function(side){ return candleNeedLine(side); };
"""

ctx = quickjs.Context()
ctx.eval(PRELUDE)
ctx.eval(ZONE_MOD)
ctx.eval(HYP_MOD)
ctx.eval(TOL_LINE2)
ctx.eval(ZONE_FN)
ctx.eval(TIMING_MOD)
ctx.eval(DRIVER)

T0 = 1764745200000        # 2026-12-03 16:00 KST
H = 3600000


def c(o, h, l, cc, conf=True, t=T0):
    return {"o": o, "h": h, "l": l, "c": cc, "conf": conf, "t": t, "v": 1.0}


def an(sym, price, side, best, zone_code='mid', zone_hit=True):
    return {"sym": sym, "price": price, "side": side, "nSide": best,
            "nS": best if side == "short" else 0, "nL": best if side == "long" else 0,
            "zone": {"code": zone_code, "text": ""}, "zoneHit": zone_hit,
            "gate": None, "nwRef": None, "trendRef": None}


def run(a, cs):
    return json.loads(ctx.eval('__timing(%s, %s)' % (json.dumps(a, ensure_ascii=False),
                                                     json.dumps(cs, ensure_ascii=False))))


# ---- 시세 기준은 항상 «지금 배포된 가설»에서 계산합니다 (가설은 점검마다 바뀝니다) ----
Z = json.loads(ctx.eval('JSON.stringify(ZONE_DEF)'))['BTCUSDT']
HY = json.loads(ctx.eval('JSON.stringify(HYP)'))['BTCUSDT']
LONG_E, SHORT_E = HY['h2']['entry'], HY['h1']['entry']      # 눌림 롱 진입 / 숏 진입
WARN_L, STOP_L, BRK1 = Z['warnL'], Z['stop'], Z['brk1']     # 롱 손절 / 숏 손절 / 이탈 경계
MID_L = Z['mid']


def fpx(x):
    return f"{x:,.2f}"


# 1) 롱 근거 2/3 · 직전 봉은 음봉·윗꼬리 → 대기 (이슈 예시 그 자리)
cs_two = [c(LONG_E + 15, LONG_E + 50, LONG_E - 20, LONG_E - 15, t=T0 - 6 * H),            # 10:00 봉 — 음봉·윗꼬리(아래꼬리 없음)
          c(LONG_E - 15, LONG_E + 20, LONG_E - 30, LONG_E, conf=False, t=T0 - 5 * H)]     # 11:00 진행 중
t1 = run(an('BTCUSDT', LONG_E, 'long', 2), cs_two)
ok('2-1 롱 2/3 → 대기(마감 확인)', t1['state'] == 'wait' and t1['branch'] == 'long',
   '%s/%s' % (t1['state'], t1['branch']))
ok('2-2 필요 조건 — 1H 아래꼬리 양봉(전환 캔들)·근거 1개 더·마감 대기',
   '1H 아래꼬리 양봉(전환 캔들)' in t1['need'] and '근거 1개 더 필요' in t1['need']
   and '마감 대기' in t1['need'] and '분 남음' in t1['need'], t1['need'])
ok('2-3 필요 조건에 직전 봉 현황이 섞이지 않는다',
   '직전' not in t1['need'] and '고가' not in t1['need'], t1['need'])
ok('2-4 직전 마감 — 시각·모양·고가·종가·미충족',
   '10:00 봉 음봉·윗꼬리' in t1['lastLine'] and '고가 ' + fpx(cs_two[0]['h']) in t1['lastLine']
   and '종가 ' + fpx(cs_two[0]['c']) in t1['lastLine'] and '/ 미충족' in t1['lastLine'], t1['lastLine'])
ok('2-5 직전 마감에 현재 진행봉이 이어진다',
   '현재 11:00 봉 ' + fpx(cs_two[1]['c']) in t1['lastLine'], t1['lastLine'])
ok('2-6 직전 마감에 필요 조건이 섞이지 않는다',
   '필요' not in t1['lastLine'] and '마감 대기' not in t1['lastLine'], t1['lastLine'])
ok('2-7 lastOk=false — 이 봉은 요구 모양이 아니다', t1['lastOk'] is False, str(t1['lastOk']))
ok('2-8 detail(옛 필드)에는 두 줄이 모두 남는다',
   t1['need'] in t1['detail'] and t1['lastLine'] in t1['detail'])
ok('2-9 미충족 시 대응 — 롱: 무효화선 아래로 1H 종가면 가설 2 폐기 → 가설 3 이탈 숏',
   '진입 보류' in t1['fallback'] and '무효화 ' + fpx(WARN_L) in t1['fallback']
   and '가설 2 폐기' in t1['fallback'] and '가설 3' in t1['fallback'] and '이탈 숏' in t1['fallback'],
   t1['fallback'])
ok('2-10 대응 줄에 기다리는 조건(마감 대기)이 섞이지 않는다',
   '마감 대기' not in t1['fallback'] and '전환 캔들' not in t1['fallback'], t1['fallback'])

# 2) 롱 3/3 · 지지 존에서 받은 양봉·아래꼬리 → 지금 진입
cs_long = [c(LONG_E - 12, LONG_E + 72, LONG_E - 40, LONG_E + 48, t=T0 - 6 * H),
           c(LONG_E + 50, LONG_E + 65, LONG_E + 25, LONG_E + 56, conf=False, t=T0 - 5 * H)]
t2 = run(an('BTCUSDT', LONG_E, 'long', 3), cs_long)
ok('3-1 롱 3/3 → ✅ 지금 진입 (직전 1H 지지 마감 확인)',
   t2['state'] == 'go' and t2['label'] == '✅ 지금 진입 가능 (직전 1H 지지 마감 확인)', t2['label'])
ok('3-2 직전 마감 — 충족 표시', '/ 충족' in t2['lastLine'], t2['lastLine'])
ok('3-3 lastOk=true', t2['lastOk'] is True, str(t2['lastOk']))
ok('3-4 필요 조건 — 추가 조건 없음', '추가 조건 없음' in t2['need'], t2['need'])
ok('3-5 지금 진입에서도 미충족 시 대응(폐기 기준)이 함께 보인다',
   '가설 2 폐기' in t2['fallback'] and '무효화 ' + fpx(WARN_L) in t2['fallback'], t2['fallback'])

# 3) 숏 3/3 · 저항 존에서 밀린 음봉·윗꼬리 → 지금 진입
cs_short = [c(SHORT_E, SHORT_E + 60, SHORT_E - 70, SHORT_E - 40, t=T0 - 6 * H),
            c(SHORT_E - 35, SHORT_E + 5, SHORT_E - 60, SHORT_E - 20, conf=False, t=T0 - 5 * H)]
t3 = run(an('BTCUSDT', SHORT_E, 'short', 3), cs_short)
ok('4-1 숏 3/3 → ✅ 지금 진입 (직전 1H 저항 마감 확인)',
   t3['state'] == 'go' and t3['label'] == '✅ 지금 진입 가능 (직전 1H 저항 마감 확인)', t3['label'])
ok('4-2 숏 lastOk=true · 직전 마감 충족', t3['lastOk'] is True and '/ 충족' in t3['lastLine'],
   t3['lastLine'])
ok('4-3 숏 미충족 시 대응 — 무효화선 위로 1H 종가면 가설 1 폐기 → 가설 2 지지 롱',
   '무효화 ' + fpx(STOP_L) in t3['fallback'] and '가설 1 폐기' in t3['fallback']
   and '가설 2' in t3['fallback'] and '지지 롱' in t3['fallback'], t3['fallback'])

# 4) 숏인데 직전 봉이 양봉·아래꼬리 → 확인 캔들 없음 · 필요 조건은 윗꼬리 음봉
cs_wrong = [c(SHORT_E + 10, SHORT_E + 35, SHORT_E - 50, SHORT_E + 25, t=T0 - 6 * H),
            c(SHORT_E + 35, SHORT_E + 55, SHORT_E + 25, SHORT_E + 45, conf=False, t=T0 - 5 * H)]
t4 = run(an('BTCUSDT', SHORT_E + 10, 'short', 3), cs_wrong)
ok('5-1 숏 확인봉 없음 → 마감 대기', t4['state'] == 'wait', t4['state'])
ok('5-2 필요 조건은 1H 윗꼬리 음봉(전환 캔들)', '1H 윗꼬리 음봉(전환 캔들)' in t4['need'], t4['need'])
ok('5-3 직전 마감은 양봉·아래꼬리 + 미충족',
   '양봉·아래꼬리' in t4['lastLine'] and '/ 미충족' in t4['lastLine'], t4['lastLine'])
ok('5-4 두 줄이 서로 다른 모양을 말한다(모순 없음)',
   '아래꼬리 양봉' not in t4['need'] and '윗꼬리 음봉' not in t4['lastLine'])

# 5) 근거 1/3 · 확정봉 없음(진행봉만) → 관망
cs_none = [c(SHORT_E + 10, SHORT_E + 40, SHORT_E - 20, SHORT_E + 20, conf=False, t=T0 - 5 * H)]
t5 = run(an('BTCUSDT', SHORT_E + 10, 'long', 1), cs_none)
ok('6-1 근거 1/3 → 관망', t5['state'] == 'hold' and t5['branch'] == 'none', t5['state'])
ok('6-2 필요 조건 — 근거 2개 이상', '근거 2개 이상' in t5['need'], t5['need'])
ok('6-3 확정봉 없음 → 직전 마감 줄이 그렇게 말한다',
   '직전 확정 1H 봉 없음' in t5['lastLine'] and '현재 11:00 봉 ' + fpx(cs_none[0]['c']) in t5['lastLine'],
   t5['lastLine'])
ok('6-4 판정 대상이 없으면 충족·미충족을 붙이지 않는다',
   '충족' not in t5['lastLine'] and t5['lastOk'] is None, t5['lastLine'])
ok('6-5 관망에서도 무효화·지지·이탈선을 먼저 보라고 안내한다',
   '진입 판정 전' in t5['fallback'] and '무효화 ' + fpx(STOP_L) in t5['fallback']
   and '지지 ' + fpx(WARN_L) in t5['fallback'] and '이탈 ' + fpx(BRK1) in t5['fallback'], t5['fallback'])

# 6) ② 카드와 같은 말 — 공용 함수 문구가 박스·카드에서 동일
need_short = ctx.eval("__needLine('short')")
need_long = ctx.eval("__needLine('long')")
ok('7-1 ② 숏 필요한 모양 문구', need_short == '라인까지 올라와 1H 윗꼬리 음봉이어야 ② 성립', need_short)
ok('7-2 ② 롱 필요한 모양 문구', need_long == '라인까지 눌려 1H 아래꼬리 양봉이어야 ② 성립', need_long)
ok('7-3 진입 타이밍 필요 조건과 ② 카드가 같은 모양 이름을 쓴다',
   '1H 윗꼬리 음봉' in need_short and '1H 윗꼬리 음봉(전환 캔들)' in t4['need']
   and '1H 아래꼬리 양봉' in need_long and '1H 아래꼬리 양봉(전환 캔들)' in t1['need'])
# ---------------------------------------------------------------- 출력
bad = 0
for name, cond, extra in OUT:
    if cond:
        print('PASS ' + name + ('  → ' + extra if extra else ''))
    else:
        bad += 1
        print('FAIL ' + name + ('  → ' + extra if extra else ''))
print()
print('%d/%d passed' % (len(OUT) - bad, len(OUT)))
raise SystemExit(1 if bad else 0)
