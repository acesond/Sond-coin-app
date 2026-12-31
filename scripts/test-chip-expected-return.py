#!/usr/bin/env python3
"""종목 칩 «예상 수익률(%)» 표시 테스트 — 2026-12-14

   실행: python3 scripts/test-chip-expected-return.py

   요청: 「그럼 저기에 예상 수익율도 넣어줄 수 있어?」
   (칩의 «손익비 3.70:1» 아래에 «예상 +2.88%» 를 함께 — 손익비가 낮아도 변동폭이 큰 종목이
    수익이 더 크다는 것이 칩만 보고 읽히게)

   A) 계산 — 예상 수익률은 칩의 대표 손익비와 «같은 목표가» 에서 나온 진입가 대비 가격 변동률이다.
      · 대표 손익비 = 1차·2차 중 높은 값 → 예상 수익률도 그 목표가(1차/2차) 기준
      · 레버리지와 무관(1배 기준) — 계산기 레버리지를 바꿔도 값이 그대로
      · 내가 고친 목표가(state.plans)가 그대로 반영
      · 자동 1 판정만 있는 후보는 자동 1의 pctE1·pctE2
      · 손익비와 같은 손절폭으로 계산되므로 pct = 손익비 × 손절폭%
   B) 표기 — «손익비 3.45:1» / «예상 +2.88%» 두 줄, 값이 없거나 반대쪽이면 숨김, 길게 누르면 기준 안내
   C) 화면 — CSS(white-space:pre-line)·칩 높이 균일·범례 한 줄·자동 1 판정에 pctE1/pctE2
"""
import json
import re
import quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


HYP_MOD = block('const HYP = {', '/* 구간 판정 기준', '가설 데이터')
ORDER_MOD = block('function openTradesByRecency()', '/* 지금 그려진 탭 순서', '정렬·후보 손익비')
FEE_MOD = block('const FEE_RATES = { taker: 0.001, maker: 0.0004 };', '/* 가설 카드 미니 차트', '손익비 계산')
# EM_TOL = ENTRY_HIT_TOL (2026-12-22) — 도달 폭은 entryGate 한 곳에서만 정합니다. 그 줄을 index.html 에서 그대로 가져옵니다
import re as _re
TOL_LINE = _re.search(r'^const ENTRY_HIT_TOL = [0-9.]+;', HTML, _re.M).group(0)
HYP_HELP = TOL_LINE + '\n' + block("const HYP_ORDER = ['h1', 'h2', 'br'];", '/* 판정 카드 상단 진입 타이밍 박스', '가설 헬퍼')
# 진입 구간(채널) 도우미 — 2026-12-22. 블록만 떼어 돌리는 테스트도 index.html 의 같은 함수를 씁니다
ZONE_FN = block('/* ── 진입 구간(채널) — 2026-12-22', '/* 같은 방향 가설 중', '진입 구간 도우미')

PRELUDE = r"""
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function escHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function fmtPx(v){ return isNum(v) ? String(v) : '—'; }
function fmtPct(v){ return isNum(v) ? (v > 0 ? '+' : '') + (+v).toFixed(2) + '%' : '—'; }
function fmtN(v, d){ return isNum(v) ? v.toFixed(d || 0) : '—'; }
function kst(ts){ return '12/14 15:00'; }
function store(){ return null; }
function symOf(id){ return SYMBOLS.find(s => s.id === id) || SYMBOLS[0]; }
var SYMBOLS = [
  { id:'BTCUSDT', code:'BTC', name:'비트코인', rank:1, dp:1, vol:'12.3B' },
  { id:'ETHUSDT', code:'ETH', name:'이더리움', rank:2, dp:2, vol:'8.1B' },
  { id:'SOLUSDT', code:'SOL', name:'솔라나',  rank:3, dp:2, vol:'3.4B' },
  { id:'XRPUSDT', code:'XRP', name:'리플',    rank:4, dp:4, vol:'2.9B' },
  { id:'BNBUSDT', code:'BNB', name:'바이낸스코인', rank:5, dp:2, vol:'1.2B' },
  { id:'DOGEUSDT',code:'DOGE',name:'도지코인', rank:6, dp:5, vol:'0.9B' }
];
var tradeLog = [];
var state = { sym:'BTCUSDT', pos:{}, plans:{}, statusMap:null };
"""

DRIVER = r"""
globalThis.__out = [];
const ok = (name, cond, extra) => __out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
const f2 = v => isNum(v) ? v.toFixed(2) : '—';
const reset = () => { state.plans = {}; state.pos = {}; tradeLog = []; state.statusMap = null; };
const st = (level, a1) => ({ level: level || 0, a1: !!a1, label: 'x' });
const ana = (sym, side) => ({ sym: sym, side: side, tfs: {} });
/* 가설 값으로 «진입가 대비 목표가 변동률» 을 직접 계산 (앱 계산과 비교할 기준)
   진입 구간(피클)이 있으면 앱과 같이 구간의 불리한 끝(롱 위 끝 · 숏 아래 끝) 기준 (2026-12-22) */
function expectPct(sym, slot, opt){
  opt = opt || {};
  const h = HYP[sym][slot];
  const sg = h.kind === 'short' ? -1 : 1;
  const z = entryZoneOf(h, hypPlanForSym(sym, slot));
  const e = opt.entry != null ? opt.entry : (z ? z.worst : h.entry);
  const t1 = opt.t1 != null ? opt.t1 : h.t1;
  const t2 = opt.t2 != null ? opt.t2 : h.t2;
  const s = h.stop;
  const risk = sg < 0 ? s - e : e - s;
  const r1 = (sg < 0 ? e - t1 : t1 - e) / risk;
  const r2 = (sg < 0 ? e - t2 : t2 - e) / risk;
  return { p1:(sg < 0 ? e - t1 : t1 - e) / e * 100, p2:(sg < 0 ? e - t2 : t2 - e) / e * 100,
           r1:r1, r2:r2, riskPct:risk / e * 100 };
}

/* ---------- A) 계산 ---------- */
reset();
const btcH1 = HYP['BTCUSDT'].h1;
let r = candRROf('BTCUSDT', st(3), ana('BTCUSDT', 'short'), null);
let e = expectPct('BTCUSDT', 'h1');
ok('A-1 3/3 후보 — 1차·2차 예상 수익률을 함께 담는다',
   r && Math.abs(r.pct1 - e.p1) < 1e-9 && Math.abs(r.pct2 - e.p2) < 1e-9,
   r && (f2(r.pct1) + '% / ' + f2(r.pct2) + '%'));
ok('A-2 대표 손익비가 2차에서 왔으면 예상도 2차 목표가 기준',
   r && e.r2 >= e.r1 && Math.abs(r.rr - e.r2) < 1e-9 && Math.abs(r.pct - e.p2) < 1e-9 && r.tgt === '2차',
   r && ('rr ' + f2(r.rr) + ' · pct ' + f2(r.pct) + ' · ' + r.tgt));
ok('A-3 손익비와 같은 손절폭으로 계산 — pct = 손익비 × 손절폭%',
   r && Math.abs(r.pct - r.rr * e.riskPct) < 1e-9 && Math.abs(r.pct1 - r.r1 * e.riskPct) < 1e-9,
   r && (f2(r.pct) + ' vs ' + f2(r.rr * e.riskPct)));

/* 대표 손익비가 1차에서 오면 예상 수익률도 1차 목표가 기준 — 1차 목표를 2차보다 멀리 두고 확인 */
reset();
state.plans = { BTCUSDT: { h1: { entry: btcH1.entry, stop: btcH1.stop,
                                t1: btcH1.entry - (btcH1.entry - btcH1.t2) * 1.5, t2: btcH1.t2 } } };
const far = state.plans.BTCUSDT.h1;
r = candRROf('BTCUSDT', st(2), ana('BTCUSDT', 'short'), null);
e = expectPct('BTCUSDT', 'h1', { t1: far.t1 });
ok('A-4 1차가 더 멀면 예상도 1차 목표가 기준', r && r.tgt === '1차' && Math.abs(r.pct - e.p1) < 1e-9 &&
   r.rr === Math.max(e.r1, e.r2), r && ('rr ' + f2(r.rr) + ' · pct ' + f2(r.pct) + ' · ' + r.tgt));
reset();

/* 내가 고친 목표가 반영 */
state.plans = { BTCUSDT: { h1: { entry: btcH1.entry, stop: btcH1.stop, t1: btcH1.t1, t2: btcH1.t2 * 0.99 } } };
const cut = state.plans.BTCUSDT.h1;
r = candRROf('BTCUSDT', st(3), ana('BTCUSDT', 'short'), null);
e = expectPct('BTCUSDT', 'h1', { t2: cut.t2 });
ok('A-5 내 수정 목표가가 예상 수익률에 반영', r && Math.abs(r.pct2 - e.p2) < 1e-9, r && f2(r.pct2));
reset();

/* 레버리지는 예상 수익률을 바꾸지 않는다 (1배 기준 · 종목 간 객관 비교) */
const base = candRROf('BTCUSDT', st(3), ana('BTCUSDT', 'short'), null);
state.plans = { BTCUSDT: { h1: { entry: btcH1.entry, stop: btcH1.stop, t1: btcH1.t1, t2: btcH1.t2, lev: 20, margin: 500 } } };
const levved = candRROf('BTCUSDT', st(3), ana('BTCUSDT', 'short'), null);
ok('A-6 레버리지 20배로 바꿔도 예상 수익률 그대로(1배 변동률)',
   levved && Math.abs(levved.pct - base.pct) < 1e-12 && Math.abs(levved.rr - base.rr) < 1e-12,
   levved && (f2(base.pct) + ' → ' + f2(levved.pct)));
reset();

/* 자동 1 판정만 있는 후보 — 자동 1의 pctE1·pctE2 */
let v = { ok:true, h:{ title:'자동 1 · 추세 재개 숏', entry:100, stop:102, t1:98, t2:94 }, rrE1:1.0, rrE2:3.0, pctE1:2.0, pctE2:6.0 };
r = candRROf('BNBUSDT', st(0, true), ana('BNBUSDT', 'short'), v);
ok('A-7 자동 1 후보 — 대표(2차) 기준 예상 수익률', r && r.src === '자동 1' && r.rr === 3.0 &&
   r.pct === 6.0 && r.tgt === '2차', r && ('pct ' + f2(r.pct) + ' · ' + r.tgt));
v = { ok:true, h:{ title:'자동 1 · 추세 재개 숏', entry:100, stop:102, t1:88, t2:99 }, rrE1:6.0, rrE2:0.5, pctE1:12.0, pctE2:1.0 };
r = candRROf('BNBUSDT', st(0, true), ana('BNBUSDT', 'short'), v);
ok('A-8 자동 1 도 1차가 대표면 1차 기준', r && r.rr === 6.0 && r.pct === 12.0 && r.tgt === '1차', r && f2(r.pct));

/* 예상 수익률이 없거나 반대쪽(<=0)이면 값은 담되 표기에서는 숨긴다 */
r = candRROf('XRPUSDT', st(0, true), ana('XRPUSDT', 'long'), { ok:true, h:{}, rrE1:0.5, rrE2:3.1, pctE1:1.0, pctE2:-2.0 });
ok('A-9 반대쪽 목표가(음수)면 예상% 칸은 — · 손익비 칸은 3.10:1', r && r.src === '자동 1' && !(r.pct > 0) &&
   candRrNum(r) === '3.10:1' && candRrPct(r) === '—', r && JSON.stringify([candRrNum(r), candRrPct(r)]));

/* 후보가 아니면 아무것도 그리지 않는다 */
ok('A-10 비후보는 null', candRROf('BTCUSDT', st(0), ana('BTCUSDT', 'long'), null) === null, '');

/* 종목 간 비교 — 손익비 순서와 예상 수익률 순서가 다르다(변동폭이 큰 종목이 손익비는 낮을 수 있음) */
reset();
/* 가설은 방향마다 후보가 따로 서므로 숏·롱 후보를 모두 모아 비교합니다
   (2026-12-16 08:45 가설 재편에서 서브 롱 손절폭이 1.1~1.4%로 고르게 잡혀 롱만 보면 두 순서가 같아졌습니다) */
const pairs = [];
for (const s of ['BTCUSDT','ETHUSDT','SOLUSDT','XRPUSDT','BNBUSDT','DOGEUSDT']){
  for (const side of ['short','long']){
    const q = candRROf(s, st(3), ana(s, side), null);
    if (q) pairs.push({ key:s + '/' + side, rr:q.rr, pct:q.pct });
  }
}
const rrOrder = pairs.slice().sort((a, b) => b.rr - a.rr).map(x => x.key).join(',');
const pctOrder = pairs.slice().sort((a, b) => b.pct - a.pct).map(x => x.key).join(',');
ok('A-11 손익비 순서 ≠ 예상 수익률 순서 (칩만으로 비교하는 이유)', rrOrder !== pctOrder,
   rrOrder + ' / ' + pctOrder);

/* ---------- B) 표기 ---------- */
ok('B-1 한 줄 칸 «3.45:1» / «+2.88%»',
   candRrNum({ rr:3.4521, r1:1.85, r2:3.4521, pct:2.88 }) === '3.45:1' &&
   candRrPct({ rr:3.4521, r1:1.85, r2:3.4521, pct:2.88 }) === '+2.88%',
   candRrNum({ rr:3.4521 }) + ' / ' + candRrPct({ rr:3.4521, pct:2.88 }));
ok('B-2 소수 둘째 자리 고정(작은 변동폭도 보이게)',
   candRrNum({ rr:3.0 }) === '3.00:1' && candRrPct({ rr:3.0, pct:2.1 }) === '+2.10%',
   candRrNum({ rr:3.0 }) + ' / ' + candRrPct({ rr:3.0, pct:2.1 }));
ok('B-3 예상 수익률이 없으면 예상% 칸은 —', candRrPct({ rr:3.45 }) === '—', candRrPct({ rr:3.45 }));
ok('B-4 값이 없으면(null·undefined) — 칸', candRrNum(null) === '—' && candRrNum(undefined) === '—' && candRrPct(null) === '—' && candRrPct(undefined) === '—', '');
ok('B-5 0%·음수는 — 칸', candRrPct({ rr:2.0, pct:0 }) === '—' && candRrPct({ rr:2.0, pct:-3 }) === '—', '');

/* 길게 누르면(title) 기준까지 안내 — 1배 변동률·어느 목표가인지 */
const tt = candRrTitle({ rr:3.70, r1:3.03, r2:3.70, pct:2.88, tgt:'2차', src:'가설' });
ok('B-6 title — 대표 손익비 + 예상 수익률', tt.indexOf('대표 3.70:1') >= 0 && tt.indexOf('예상 +2.88%') >= 0, tt);
ok('B-7 title — «2차 목표까지 1배 변동률 · 레버리지 미반영»',
   tt.indexOf('2차 목표까지 1배 변동률') >= 0 && tt.indexOf('레버리지 미반영') >= 0, tt);
ok('B-8 title — 예상 수익률이 없으면 기준 문구도 없음',
   candRrTitle({ rr:3.70, r1:3.03, r2:3.70 }).indexOf('예상') < 0, candRrTitle({ rr:3.70 }));
"""

CTX = quickjs.Context()
CTX.set_memory_limit(256 * 1024 * 1024)
for src in (PRELUDE, HYP_MOD, HYP_HELP, ZONE_FN, FEE_MOD, ORDER_MOD):
    CTX.eval(src)
CTX.eval('globalThis.__run = function(){\n' + DRIVER + '\nreturn __out;\n};')
rows = json.loads(CTX.eval('JSON.stringify(__run())'))


def ctest(name, cond, extra=''):
    rows.append({'name': name, 'pass': bool(cond), 'extra': str(extra)})


def has(x):
    return x in HTML


def rule(sel):
    """CSS 규칙 본문 (예: .chip .crr{...})"""
    m = re.search(re.escape(sel) + r'\{([^}]*)\}', HTML)
    return m.group(1) if m else ''


# C) 화면 — 칩 알약 두 줄 · 칩 높이 균일 · 범례 · 자동 1 pctE
crr = rule('.chip .crr')
ctest('C-1 가설·자동 두 줄 미니 표 (2행 3열 그리드)',
      'grid-template-columns:auto 6.6ch 7ch' in crr and has('.chip .crr.on{display:grid}'), crr[:90])
ctest('C-2 표 글씨는 왼쪽 정렬', 'text-align:left' in crr, '')
ctest('C-3 칩 높이는 늘어나 균일 (.chips 에 align-items 지정 없음)',
      'align-items' not in rule('.chips') and 'display:flex' in rule('.chips'), rule('.chips')[:80])
ctest('C-4 후보가 아니면 표가 자리를 차지하지 않음', crr.strip().startswith('display:none') and has("cr.classList.toggle('on', !!rows);"), '')
ctest('C-5 3:1 충족 초록은 그대로 (.rr.ok)', has('.chip .crr .rr.ok{color:#4ade80}') and has("rr.classList.toggle('ok', !!(c && isNum(c.rr) && c.rr >= 3));"), '')
ctest('C-6 candMetricOf 가 pct·tgt 를 돌려준다',
      has("pct:isNum(pct) ? pct : NaN") and has("tgt:useR2 ? '2차' : '1차'"), '')
ctest('C-7 가설 경로 — reward/entry 로 계산',
      has('if (isNum(c.rew1)) p1 = c.rew1 / pl.entry * 100;') and
      has('if (isNum(c.rew2)) p2 = c.rew2 / pl.entry * 100;'), '')
ctest('C-8 자동 1 경로 — 판정의 pctE1·pctE2 를 쓴다 (진입 구간이면 불리한 끝 pctW1·pctW2 · 2026-12-22)',
      has('p1 = zn ? v.pctW1 : v.pctE1; p2 = zn ? v.pctW2 : v.pctE2;'), '')
ctest('C-9 자동 1 판정이 pctE1·pctE2 를 계산해 돌려준다',
      has('const pctE1 = (isNum(h.entry) && h.entry > 0 && isNum(h.t1)) ? (side === \'long\' ? h.t1 - h.entry : h.entry - h.t1) / h.entry * 100 : NaN;') and
      has('rrE1, rrE2, pctE1, pctE2, rrN1'), '')
ctest('C-10 범례 — 가설·자동 줄과 «같은 대표 목표가까지의 가격 변동률»(1배 기준)',
      has('<b>가설 4.82:1 +7.35%</b>') and has('<b>자동 3.10:1 +5.20%</b>') and
      has('예상%는 손익비와 <b>같은 대표 목표가까지의 가격 변동률</b>') and
      has('(1배 기준 · 레버리지·증거금 미반영)') and
      has('손익비가 낮아도 변동폭이 큰 종목이 수익이 더 큽니다'), '')
ctest('C-11 칩 폭 — 표는 칩 안쪽 여백 안(패딩 유지)', 'padding:3px 5px' in crr, '')
ctest('C-12 aria-label·title 에 가설·자동 예상 수익률 포함(candRrTitle 경유)',
      has("const rrt = rows ? [rows.hyp, rows.auto].filter(Boolean).map(c => ' · ' + candRrTitle(c)).join('') : '';") and
      has("b.setAttribute('aria-label'"), '')

passed = sum(1 for r in rows if r['pass'])
for r in rows:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + (('  → ' + r['extra']) if r['extra'] else ''))
print()
print('%d/%d passed' % (passed, len(rows)))
raise SystemExit(0 if passed == len(rows) else 1)
