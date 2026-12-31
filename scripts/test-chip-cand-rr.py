#!/usr/bin/env python3
"""종목 칩 «후보 손익비 표시 · 손익비 높은 순 정렬» 테스트 — 2026-12-02

   실행: python3 scripts/test-chip-cand-rr.py

   요청: 「후보일때 손익비를 종목 밑에 넣어서 바로 비교해볼 수 있게 해주고
          후보들을 앞으로 땡겨줘 손익비가 높은 순으로 배치해줘」
   추가 요청(배포 a2167cb 확인 뒤): 「그중에서 타점 순위가 젤 높은걸 앞으로 해줘」

   A) 손익비 계산 — 후보의 손익비는 그 점을 만든 기준(수작업 가설 / 자동 1)의 «진입가 기준»
      1차·2차에서 오고, 대표값은 그중 높은 값이다. 6종목 가설·자동 1 양쪽에서 확인한다.
   B) 정렬 — 진입 중 포지션 → 3/3 타점 도달(손익비 순) → 2/3 대기(손익비 순) →
      자동 1 도달(손익비 순) → 비후보(거래대금 순). 타점 등급이 먼저이고, 손익비는
      같은 등급 안에서만 비교한다(3/3 손익비 2.6 이 2/3 손익비 4.9 보다 앞).
   C) 화면 — 칩 이름 아래 .crr 한 줄, 후보가 아니면 비움, 3:1 충족은 초록(.ok).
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
function fmtPct(v){ return (isNum(v) ? v.toFixed(1) : '—') + '%'; }
function fmtN(v, d){ return isNum(v) ? v.toFixed(d || 0) : '—'; }
function kst(ts){ return '12/02 08:00'; }
function store(){ return null; }
function symOf(id){ return SYMBOLS.find(s => s.id === id) || SYMBOLS[0]; }
/* 바이낸스 거래대금 순위 그대로 (앱 SYMBOLS 배열 순서) */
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
/* 가설 값으로 손익비를 직접 계산 (테스트가 앱 계산과 같은지 비교하는 기준)
   진입 구간(피클)이 있으면 앱과 같이 구간의 불리한 끝(롱 위 끝 · 숏 아래 끝) 기준 (2026-12-22) */
function expectRR(sym, slot){
  const h = HYP[sym][slot];
  const sg = h.kind === 'short' ? -1 : 1;
  const z = entryZoneOf(h, hypPlanForSym(sym, slot));
  const e = z ? z.worst : h.entry;
  const risk = sg < 0 ? h.stop - e : e - h.stop;
  const r1 = (sg < 0 ? e - h.t1 : h.t1 - e) / risk;
  const r2 = (sg < 0 ? e - h.t2 : h.t2 - e) / risk;
  return { r1: r1, r2: r2, best: Math.max(r1, r2), slot: slot };
}

/* ---------- A) 손익비 계산 ---------- */
reset();
const SY = ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'XRPUSDT', 'BNBUSDT', 'DOGEUSDT'];
ok('A-1 6종목 가설 데이터', SY.every(s => HYP[s] && HYP[s].h1 && HYP[s].h2) && Object.keys(HYP).length === 6, Object.keys(HYP).join(','));

/* 가설 계획 — 방향은 가설이 정하고 진입·손절·1차·2차가 그대로 온다 */
const btcH1 = HYP['BTCUSDT'].h1;
const pl = hypPlanForSym('BTCUSDT', 'h1');
ok('A-2 hypPlanForSym 값·방향', pl && pl.side === btcH1.kind && pl.entry === btcH1.entry && pl.stop === btcH1.stop &&
   pl.t1 === btcH1.t1 && pl.t2 === btcH1.t2, JSON.stringify(pl && [pl.side, pl.entry, pl.stop, pl.t1, pl.t2]));

/* 내 수정값(이 기기 저장)이 손익비에 반영된다 */
state.plans = { BTCUSDT: { h1: { entry: btcH1.entry, stop: btcH1.stop, t1: btcH1.t1, t2: btcH1.t2 * 0.99 } } };
const plE = hypPlanForSym('BTCUSDT', 'h1');
ok('A-3 내 수정값 반영', plE.t2 === btcH1.t2 * 0.99 && plE.entry === btcH1.entry, f2(plE.t2));
reset();

/* 대표값 = 1차·2차 중 높은 값 */
let r = candRROf('BTCUSDT', st(3), ana('BTCUSDT', 'short'), null);
const e1 = expectRR('BTCUSDT', 'h1');
ok('A-4 3/3 후보 손익비 = 가설 1차·2차', r && Math.abs(r.r1 - e1.r1) < 1e-9 && Math.abs(r.r2 - e1.r2) < 1e-9, r && (f2(r.r1) + ' / ' + f2(r.r2)));
ok('A-5 대표값은 1차·2차 중 높은 값', r && Math.abs(r.rr - e1.best) < 1e-9 && r.rr === Math.max(e1.r1, e1.r2), r && f2(r.rr));
ok('A-6 1차보다 2차가 큰 가설(BTC h1 3.68)', e1.r2 > e1.r1 && Math.abs(r.rr - e1.r2) < 1e-9, f2(e1.r1) + ' / ' + f2(e1.r2));
ok('A-7 출처·슬롯 표기', r && r.src === '가설' && r.slot === 'h1', r && (r.src + '/' + r.slot));

/* 2/3 대기(주황 점)도 후보 — 같은 규칙 */
r = candRROf('ETHUSDT', st(2), ana('ETHUSDT', 'long'), null);
const e2 = expectRR('ETHUSDT', 'h2');
ok('A-8 2/3 대기 후보도 손익비', r && Math.abs(r.r1 - e2.r1) < 1e-9 && Math.abs(r.rr - e2.best) < 1e-9 && r.slot === 'h2', r && (r.slot + ' ' + f2(r.rr)));

/* 종목별 가설 — 다른 종목을 계산해도 그 종목 가설을 쓴다(state.sym=BTCUSDT 여도) */
r = candRROf('SOLUSDT', st(2), ana('SOLUSDT', 'short'), null);
const e3 = expectRR('SOLUSDT', 'h1');
ok('A-9 종목별 가설을 쓴다', r && Math.abs(r.rr - e3.best) < 1e-9 && r.slot === 'h1', r && f2(r.rr));

/* 자동 1 뿐인 후보 — 자동 1 판정의 진입가 기준 1차·2차 */
const v = { ok:true, h:{ title:'자동 1 · 추세 재개 숏' }, rrE1:1.2, rrE2:2.8 };
r = candRROf('BNBUSDT', st(0, true), ana('BNBUSDT', 'short'), v);
ok('A-10 자동 1만 있으면 자동 1 손익비', r && r.src === '자동 1' && r.rr === 2.8 && r.r1 === 1.2 && r.r2 === 2.8, r && (r.src + ' ' + f2(r.rr)));

/* 후보가 아니면 null — 비후보 칩은 비운다 */
ok('A-11 비후보는 null(기본)', candRROf('BTCUSDT', st(0, false), ana('BTCUSDT', 'short'), null) === null, '');
ok('A-12 상태 없음도 null', candRROf('BTCUSDT', null, null, null) === null, '');

/* 가설 손익비를 만들 수 없으면 자동 1 값으로 폴백 */
state.plans = { XRPUSDT: { h2: { entry: 1, stop: 1, t1: 1, t2: 1 } } };   /* 위험 0 → 손익비 없음 */
r = candRROf('XRPUSDT', st(2, true), ana('XRPUSDT', 'long'), { ok:true, h:{}, rrE1:0.5, rrE2:3.1 });
ok('A-13 가설 값 없으면 자동 1 폴백', r && r.src === '자동 1' && r.rr === 3.1, r && (r.src + ' ' + f2(r.rr)));
reset();

/* 표기 — 2027-01-01 «가설·자동 4개 수치» 2줄 미니 표: 손익비 칸 «3.45:1» · 예상% 칸 «+2.88%» */
ok('A-14 손익비 칸 «3.45:1»', candRrNum({ rr: 3.4521, r1: 1.85, r2: 3.4521 }) === '3.45:1', candRrNum({ rr: 3.4521 }));
ok('A-15 값이 없는 칸은 —', candRrNum(null) === '—' && candRrNum(undefined) === '—' && candRrPct(null) === '—', '');
ok('A-16 길게 누르면 1차·2차', (() => { const t = candRrTitle({ rr: 3.45, r1: 1.85, r2: 3.45, src: '가설' }); return t.indexOf('1차 1.85:1') >= 0 && t.indexOf('2차 3.45:1') >= 0 && t.indexOf('대표 3.45:1') >= 0; })(), '');

/* ---------- B) 정렬 ---------- */
const ids = o => o.map(s => s.id).join(',');
reset();
ok('B-1 상태가 없으면 거래대금 순', ids(getOrderedSymbols()) === 'BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT,BNBUSDT,DOGEUSDT', ids(getOrderedSymbols()));

/* 후보가 앞으로 — 타점 등급 먼저(3/3 → 2/3 → 자동 1), 같은 등급 안에서 손익비 높은 순 */
reset();
state.statusMap = {
  BTCUSDT: Object.assign(st(3), { cand:{ r1:1.85, r2:3.45, rr:3.45, src:'가설' } }),
  ETHUSDT: Object.assign(st(2), { cand:{ r1:2.0, r2:4.8, rr:4.8, src:'가설' } }),
  SOLUSDT: Object.assign(st(0, true), { cand:{ r1:1.0, r2:3.9, rr:3.9, src:'자동 1' } }),
  XRPUSDT: st(0), BNBUSDT: st(0), DOGEUSDT: st(0)
};
ok('B-2 타점 등급 순 — 3/3 → 2/3 → 자동 1', ids(getOrderedSymbols()) === 'BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT,BNBUSDT,DOGEUSDT', ids(getOrderedSymbols()));
ok('B-3 비후보는 거래대금 순 그대로', ids(getOrderedSymbols().slice(3)) === 'XRPUSDT,BNBUSDT,DOGEUSDT', ids(getOrderedSymbols().slice(3)));

/* 타점 순위가 손익비보다 먼저 — 3/3 손익비 2.6 이 2/3 손익비 4.9 보다 앞 */
reset();
state.statusMap = {
  BTCUSDT: Object.assign(st(3), { cand:{ rr:2.6 } }),
  ETHUSDT: Object.assign(st(2), { cand:{ rr:4.9 } }),
  SOLUSDT: st(0), XRPUSDT: st(0), BNBUSDT: st(0), DOGEUSDT: st(0)
};
ok('B-3a 3/3 손익비 2.6 이 2/3 손익비 4.9 보다 앞', ids(getOrderedSymbols().slice(0, 2)) === 'BTCUSDT,ETHUSDT', ids(getOrderedSymbols()));

/* 같은 등급 안에서 손익비 높은 순 (등급이 다르면 손익비가 역전돼도 등급 순) */
reset();
state.statusMap = {
  BTCUSDT: Object.assign(st(3), { cand:{ rr:2.0 } }),
  ETHUSDT: Object.assign(st(3), { cand:{ rr:5.0 } }),
  SOLUSDT: Object.assign(st(2), { cand:{ rr:9.0 } }),
  XRPUSDT: st(0), BNBUSDT: st(0), DOGEUSDT: st(0)
};
ok('B-3b 같은 3/3 안에서는 손익비 높은 순', ids(getOrderedSymbols().slice(0, 3)) === 'ETHUSDT,BTCUSDT,SOLUSDT', ids(getOrderedSymbols()));

/* 2/3 대기가 자동 1 보다 먼저 — 자동 1 손익비가 더 높아도 */
reset();
state.statusMap = {
  BTCUSDT: Object.assign(st(2), { cand:{ rr:1.0 } }),
  ETHUSDT: Object.assign(st(0, true), { cand:{ rr:9.0 } }),
  SOLUSDT: st(0), XRPUSDT: st(0), BNBUSDT: st(0), DOGEUSDT: st(0)
};
ok('B-3c 2/3 이 자동 1 보다 먼저(손익비 역전이어도)', ids(getOrderedSymbols().slice(0, 2)) === 'BTCUSDT,ETHUSDT', ids(getOrderedSymbols()));

/* 자동 1이 함께 붙어도 빨간 점(3/3)·주황 점(2/3)이 자기 등급을 지킨다 */
reset();
state.statusMap = {
  BTCUSDT: Object.assign(st(3, true), { cand:{ rr:1.0 } }),
  ETHUSDT: Object.assign(st(2, true), { cand:{ rr:2.0 } }),
  SOLUSDT: Object.assign(st(1, true), { cand:{ rr:9.0 } }),
  XRPUSDT: st(0), BNBUSDT: st(0), DOGEUSDT: st(0)
};
ok('B-3d 3/3+자동1 → 2/3+자동1 → 자동1만(level1)', ids(getOrderedSymbols().slice(0, 3)) === 'BTCUSDT,ETHUSDT,SOLUSDT', ids(getOrderedSymbols()));

/* 진입 중 포지션은 손익비와 무관하게 맨 앞 (최근 진입 순) */
reset();
state.pos = { DOGEUSDT: { entry: 0.057, at: 1000 }, SOLUSDT: { entry: 72, at: 2000 } };
state.statusMap = {
  ETHUSDT: Object.assign(st(3), { cand:{ r1:2, r2:5.2, rr:5.2 } }),
  BTCUSDT: st(0), XRPUSDT: st(0), BNBUSDT: st(0), DOGEUSDT: st(0), SOLUSDT: st(0)
};
ok('B-4 진입 중이 맨 앞(최근 진입 순) → 그다음 후보', ids(getOrderedSymbols()) === 'SOLUSDT,DOGEUSDT,ETHUSDT,BTCUSDT,XRPUSDT,BNBUSDT', ids(getOrderedSymbols()));

/* 같은 등급 안 손익비 동률 — 타점 점수가 높은 순, 그래도 같으면 거래대금 순 */
reset();
state.statusMap = {
  XRPUSDT: Object.assign(st(2), { cand:{ rr:3.0 } }),
  BNBUSDT: Object.assign(st(2), { cand:{ rr:3.0 } }),
  BTCUSDT: st(0), ETHUSDT: st(0), SOLUSDT: st(0), DOGEUSDT: st(0)
};
ok('B-5 동률이면 거래대금 순', ids(getOrderedSymbols().slice(0, 2)) === 'XRPUSDT,BNBUSDT', ids(getOrderedSymbols()));

/* 손익비 없는 후보는 후보 중 맨 뒤 */
reset();
state.statusMap = {
  BTCUSDT: Object.assign(st(2), { cand:null }),
  ETHUSDT: Object.assign(st(2), { cand:{ rr:1.4 } }),
  SOLUSDT: st(0), XRPUSDT: st(0), BNBUSDT: st(0), DOGEUSDT: st(0)
};
ok('B-6 손익비 없는 후보는 같은 등급 안 맨 뒤', ids(getOrderedSymbols().slice(0, 2)) === 'ETHUSDT,BTCUSDT', ids(getOrderedSymbols()));

/* 손익비 없는 3/3 이라도 2/3(손익비 있음)보다 앞 — 등급이 먼저 */
reset();
state.statusMap = {
  BTCUSDT: Object.assign(st(3), { cand:null }),
  ETHUSDT: Object.assign(st(2), { cand:{ rr:4.8 } }),
  SOLUSDT: st(0), XRPUSDT: st(0), BNBUSDT: st(0), DOGEUSDT: st(0)
};
ok('B-6a 손익비 없는 3/3 도 2/3 보다 앞', ids(getOrderedSymbols().slice(0, 2)) === 'BTCUSDT,ETHUSDT', ids(getOrderedSymbols()));

/* 후보 6종목 전부 같은 등급 — 전부 앞 (거래대금 순서는 손익비가 같을 때만) */
reset();
state.statusMap = {
  BTCUSDT: Object.assign(st(2), { cand:{ rr:1.0 } }),
  ETHUSDT: Object.assign(st(2), { cand:{ rr:6.0 } }),
  SOLUSDT: Object.assign(st(2), { cand:{ rr:2.0 } }),
  XRPUSDT: Object.assign(st(2), { cand:{ rr:5.0 } }),
  BNBUSDT: Object.assign(st(2), { cand:{ rr:3.0 } }),
  DOGEUSDT: Object.assign(st(2), { cand:{ rr:4.0 } })
};
ok('B-7 전부 후보면 손익비 순', ids(getOrderedSymbols()) === 'ETHUSDT,XRPUSDT,DOGEUSDT,BNBUSDT,SOLUSDT,BTCUSDT', ids(getOrderedSymbols()));

/* 정렬 키 도우미 */
reset();
state.statusMap = { BTCUSDT: Object.assign(st(3), { cand:{ rr:2.5 } }), ETHUSDT: st(0) };
ok('B-8 isCandSym / candRR', isCandSym('BTCUSDT') === true && isCandSym('ETHUSDT') === false && candRR('BTCUSDT') === 2.5 && candRR('ETHUSDT') === null, '');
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


# C) 화면 — 칩 아래 «가설·자동 4개 수치» 2줄 미니 표
ctest('C-1 칩에 가설·자동 4개 수치 표(.crr)를 그린다',
      has('<span class="crr" aria-hidden="true"><span class="k hyp">가설</span><span class="rr hyp">—</span><span class="pc hyp">—</span><span class="k auto">자동</span><span class="rr auto">—</span><span class="pc auto">—</span></span>'), '')
ctest('C-2 그린 뒤 상태 계산에서 채운다',
      has('const cr = b.querySelector(\'.crr\');') and has('const rows = chipRRsOf(st);') and
      has('rr.textContent = candRrNum(c);') and has('pc.textContent = candRrPct(c);'), '')
ctest('C-3 후보가 아니면 표를 숨긴다(.on 없음 — 자리 차지 안 함)',
      has("cr.classList.toggle('on', !!rows);") and has('.chip .crr{display:none;') and has('.chip .crr.on{display:grid}'), '')
ctest('C-4 3:1 충족은 손익비 칸 초록(.rr.ok)',
      has("rr.classList.toggle('ok', !!(c && isNum(c.rr) && c.rr >= 3));") and has('.chip .crr .rr.ok{color:#4ade80}'), '')
ctest('C-5 빈 칸(—)은 흐리게', has(".chip .crr .na{color:rgba(255,255,255,.4)") and
      has("rr.classList.toggle('na', !(c && isNum(c.rr)));") and has("pc.classList.toggle('na', !(c && isNum(c.pct) && c.pct > 0));"), '')
ctest('C-6 길게 누르면 가설·자동 각각 1차·2차(title)',
      has("const rrt = rows ? [rows.hyp, rows.auto].filter(Boolean).map(c => ' · ' + candRrTitle(c)).join('') : '';") and has("b.title = (trd[id] ?"), '')
ctest('C-7 작은 미니 탭(.psym)에는 넣지 않음',
      'class="crr"' in HTML and HTML.count('class="crr"') == 1, HTML.count('class="crr"'))
ctest('C-8 순서 설명 문구 갱신 — 진입 가능 먼저 · 가설/자동 두 줄 · 점 설명',
      has('<b>진입 가능 → 진입 중 포지션(최근 진입 순) → 3/3 타점 도달(손익비 순) → 2/3 대기(손익비 순) → 자동 1 도달(손익비 순) → 바이낸스 선물 24시간 거래대금 순(6종목)</b>') and
      has('<b>진입 가능</b>(멀티프레임 ✅ 지금 진입 가능 또는 자동 1 ✅ 지금 진입 조건 충족)인 종목이 항상 맨 앞에 서고') and
      has('<b>가설 4.82:1 +7.35%</b>') and has('<b>자동 3.10:1 +5.20%</b>') and
      has('🟢 초록 점 = <b>진입 가능</b>') and has('진입 가능한 종목은 맨 앞에 서고 초록 불은 깜빡임 없이 계속 켜져 있습니다'), '')
ctest('C-9 정렬 함수가 진입 가능 먼저 → 타점 등급 → 손익비 순으로',
      has('const goList = SYMBOLS.filter(s => isGoSym(s.id)).sort((a, b) =>') and
      has('return goList.concat(head, rest.slice().sort((a, b) =>') and
      has('(tier(a.id) - tier(b.id)) || (rr(b.id) - rr(a.id)) || (lvl(b.id) - lvl(a.id)) || (idx[a.id] - idx[b.id])') and
      has('if (st.level >= 3) return 0;') and has('if (st.level === 2) return 1;') and has('if (st.a1) return 2;'), '')
ctest('C-10 후보 판정은 점과 같은 기준(level>=2 || a1 || go)',
      has('function candRROf(sym, st, a, v){') and has('!(st.level >= 2 || st.a1 || st.go)'), '')
ctest('C-11 applySymStatus 가 후보 손익비·가설·자동·진입 가능을 상태에 담는다',
      has('sel.cand = candRROf(state.sym, sel, selAna, ai.v);') and has('map[s.id].cand = candRROf(s.id, map[s.id], aa, ai.v);') and
      has('sel.hyp = hypCandOf(state.sym, sel, selAna);') and has('sel.auto = autoCandOf(ai.v);') and
      has('map[s.id].hyp = hypCandOf(s.id, map[s.id], aa);') and has('map[s.id].auto = autoCandOf(ai.v);') and
      has('sel.go = !!(sel.mfGo || sel.autoGo);'), '')
ctest('C-12 자동 1 판정을 한 번만 계산(점·손익비 공용)',
      has('function auto1InfoOf(ctx, a){') and has('function auto1HitOf(ctx, a){\n  return auto1InfoOf(ctx, a).hit;'), '')

passed = sum(1 for r in rows if r['pass'])
for r in rows:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + (('  → ' + r['extra']) if r['extra'] else ''))
print()
print('%d/%d passed' % (passed, len(rows)))
raise SystemExit(0 if passed == len(rows) else 1)
