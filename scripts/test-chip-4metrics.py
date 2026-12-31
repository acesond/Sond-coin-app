#!/usr/bin/env python3
"""종목 칩 «가설·자동 4개 수치» + «진입 가능» 정렬·불 표시 테스트 — 2027-01-01

   실행: python3 scripts/test-chip-4metrics.py

   요청(손성훈 님 → 대장 @sonseonghun1 전달):
     · 「저기 종목네모칸안에 가설손익비 자동손익비 가설예상% 자동예상% 표시되게」
     · 「그리고 2/3대기에 주황색불 없어도돼 타점도달이랑 진입가능불만 보여줘.
        그리고 진입가능이면 코인 젤 앞으로 정렬해주고 불 계속 켜져있기해」

   A) 가설 후보 지표(hypCandOf) — 수작업 3중 점검 후보(st.level >= 2)일 때만, 기반 가설의
      진입가 기준 1차·2차 손익비와 그 목표가까지의 예상%(1배 변동률). 관망·무효·비후보는 null.
   B) 자동 1 후보 지표(autoCandOf) — 판정이 살아 있으면(무효·손절 이탈·1차 목표 통과가 아님)
      관망·대기·손익비 미달이어도 계획 값은 담는다. 무효/손절/만료/판정 없음이면 null.
   C) 칩 4개 수치 표(chipRRsOf · candRrNum · candRrPct) — 둘 다 / 가설만 / 자동만 / 둘 다 없음,
      비후보 비움, 0%·음수·NaN → —, 3:1 경계.
   D) 진입 가능(auto1GoOf · statusOfAnalysis.mfGo) — 멀티프레임 «지금 진입 가능»과
      자동 1 «지금 진입 조건 충족»을 한 불(go)로 모은다.
   E) 정렬 — 진입 가능(go) 종목이 항상 맨 앞. 그 안에서는 손익비 순.
      진입 중 포지션·타점 등급·거래대금 순서는 그대로.
   F) 화면 — 2/3 대기 주황 불 제거, 타점 도달(빨강·파랑)·진입 가능(초록) 불만,
      진입 가능 불 상시 점등(깜빡임 애니메이션 없음), 범례·설명 문구 갱신.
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
TOL_LINE = re.search(r'^const ENTRY_HIT_TOL = [0-9.]+;', HTML, re.M).group(0)
HYP_HELP = TOL_LINE + '\n' + block("const HYP_ORDER = ['h1', 'h2', 'br'];", '/* 판정 카드 상단 진입 타이밍 박스', '가설 헬퍼')
ZONE_FN = block('/* ── 진입 구간(채널) — 2026-12-22', '/* 같은 방향 가설 중', '진입 구간 도우미')
STATUS_MOD = block('function statusOfAnalysis(a){', '/* 자동 1 판정이 «타점 도달»', 'statusOfAnalysis')

PRELUDE = r"""
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function escHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function fmtPx(v){ return isNum(v) ? String(v) : '—'; }
function fmtPct(v){ return isNum(v) ? (v > 0 ? '+' : '') + (+v).toFixed(2) + '%' : '—'; }
function fmtN(v, d){ return isNum(v) ? v.toFixed(d || 0) : '—'; }
function kst(ts){ return '01/01 03:00'; }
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
const st = (level, a1, go) => ({ level: level || 0, a1: !!a1, go: !!go, label: 'x' });
const ana = (sym, side) => ({ sym: sym, side: side, tfs: {} });

/* 가설 값으로 손익비·예상% 직접 계산 (앱 계산과 비교할 기준) */
function expectHyp(sym, slot){
  const h = HYP[sym][slot];
  const pl = hypPlanForSym(sym, slot);        /* 내 수정값 포함 */
  const sg = h.kind === 'short' ? -1 : 1;
  const z = entryZoneOf(h, pl);
  const e = z ? z.worst : pl.entry;
  const risk = sg < 0 ? pl.stop - e : e - pl.stop;
  const r1 = (sg < 0 ? e - pl.t1 : pl.t1 - e) / risk;
  const r2 = (sg < 0 ? e - pl.t2 : pl.t2 - e) / risk;
  const p1 = (sg < 0 ? e - pl.t1 : pl.t1 - e) / e * 100;
  const p2 = (sg < 0 ? e - pl.t2 : pl.t2 - e) / e * 100;
  const useR2 = r2 >= r1;
  return { r1: r1, r2: r2, rr: Math.max(r1, r2), pct: useR2 ? p2 : p1, tgt: useR2 ? '2차' : '1차' };
}

/* ---------- A) 가설 후보 지표 ---------- */
reset();
const SY = ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'XRPUSDT', 'BNBUSDT', 'DOGEUSDT'];
let allOk = true, detail = [];
for (const sym of SY){
  for (const side of ['short', 'long']){
    const a = ana(sym, side);
    const p = hypPrimaryFor(a, sym);
    if (!p) continue;
    const h = hypCandOf(sym, st(2), a);
    const e = expectHyp(sym, p.slot);
    const good = h && Math.abs(h.rr - e.rr) < 1e-9 && Math.abs(h.pct - e.pct) < 1e-9 &&
                 Math.abs(h.r1 - e.r1) < 1e-9 && Math.abs(h.r2 - e.r2) < 1e-9 && h.tgt === e.tgt && h.src === '가설' && h.slot === p.slot;
    if (!good){ allOk = false; detail.push(sym + '/' + side + ' ' + (h ? f2(h.rr) + ' ' + f2(h.pct) : 'null')); }
  }
}
ok('A-1 6종목 가설 후보 — 대표 손익비·예상%·1·2차·tgt 가 직접 계산과 일치', allOk, detail.join(' | '));

let h = hypCandOf('BTCUSDT', st(3), ana('BTCUSDT', 'short'));
ok('A-2 3/3 타점 도달(level 3)도 가설 후보 — 값·src·slot', h && h.src === '가설' && h.slot === 'h1' && isNum(h.rr) && isNum(h.pct), h && h.slot);
h = hypCandOf('ETHUSDT', st(2), ana('ETHUSDT', 'long'));
ok('A-3 2/3 대기(level 2)도 가설 후보 — 주황 불은 없어도 값은 유지', h && h.src === '가설' && isNum(h.rr) && isNum(h.pct), h && f2(h.rr));
ok('A-4 관망(level 0·1)은 가설 후보 아님(null)', hypCandOf('BTCUSDT', st(0), ana('BTCUSDT', 'short')) === null &&
   hypCandOf('BTCUSDT', st(1), ana('BTCUSDT', 'short')) === null, '');
ok('A-5 분석이 없으면 null', hypCandOf('BTCUSDT', st(2), null) === null, '');

/* 내 수정값이 가설 후보 지표에도 반영 */
const bH1 = HYP['BTCUSDT'].h1;
state.plans = { BTCUSDT: { h1: { entry:bH1.entry, stop:bH1.stop, t1:bH1.t1, t2:bH1.t2 * 0.99 } } };
h = hypCandOf('BTCUSDT', st(2), ana('BTCUSDT', 'short'));
const ec = expectHyp('BTCUSDT', 'h1');
ok('A-6 내 수정 목표가가 가설 지표에 반영', h && Math.abs(h.pct - ec.pct) < 1e-9 && Math.abs(h.rr - ec.rr) < 1e-9, h && f2(h.pct));
reset();

/* 위험 0 → 손익비 없음 → null */
state.plans = { XRPUSDT: { h2: { entry:1, stop:1, t1:1, t2:1 } } };
ok('A-7 계획이 무효(위험 0)면 가설 지표 null', hypCandOf('XRPUSDT', st(2), ana('XRPUSDT', 'long')) === null, '');
reset();

/* ---------- B) 자동 1 후보 지표 ---------- */
const V = o => Object.assign({ ok:true, reason:'hit', rrE1:1.2, rrE2:3.1, pctE1:1.5, pctE2:4.2, h:{ title:'자동 1 · 추세 재개 숏' } }, o || {});
let c = autoCandOf(V());
ok('B-1 살아 있는 후보 — 1차·2차·대표·예상%·tgt', c && c.src === '자동 1' && c.r2 === 3.1 && c.rr === 3.1 &&
   c.pct === 4.2 && c.tgt === '2차' && c.title === '자동 1 · 추세 재개 숏', c && (f2(c.rr) + ' ' + f2(c.pct)));
c = autoCandOf(V({ reason:'two', rrE1:5.0, rrE2:2.0, pctE1:6.0, pctE2:2.4 }));
ok('B-2 대기(two)여도 계획 값은 담는다 — 대표가 1차면 pct 도 1차 기준', c && c.rr === 5.0 && c.pct === 6.0 && c.tgt === '1차', c && c.tgt);
ok('B-3 관망(none)·손익비 미달(rr)도 후보가 살아 있으면 값 있음',
   !!autoCandOf(V({ reason:'none' })) && !!autoCandOf(V({ reason:'rr' })), '');
ok('B-4 무효(void)·손절 이탈(stop)·1차 목표 통과(past)는 null → —',
   autoCandOf(V({ reason:'void' })) === null && autoCandOf(V({ reason:'stop' })) === null && autoCandOf(V({ reason:'past' })) === null, '');
ok('B-5 판정 없음·ok:false 는 null', autoCandOf(null) === null && autoCandOf(undefined) === null && autoCandOf({ ok:false }) === null, '');
c = autoCandOf(V({ zone:{ worst:99.5, lo:99, hi:100 }, rrE1:9, rrE2:9, pctE1:9, pctE2:9, rrW1:1.1, rrW2:3.4, pctW1:1.3, pctW2:4.8 }));
ok('B-6 진입 구간이 있으면 불리한 끝(rrW·pctW) 기준', c && c.rr === 3.4 && c.pct === 4.8, c && (f2(c.rr) + ' ' + f2(c.pct)));
c = autoCandOf(V({ reason:'void' }), { anyReason:true });
ok('B-7 anyReason(예전 candRROf 폴백)이면 상태와 무관하게 값', c && c.rr === 3.1, c && f2(c.rr));

/* candRROf 폴백 — 가설 값이 없으면 자동 1 값 */
state.plans = { XRPUSDT: { h2: { entry:1, stop:1, t1:1, t2:1 } } };
c = candRROf('XRPUSDT', st(2, true), ana('XRPUSDT', 'long'), { ok:true, h:{}, rrE1:0.5, rrE2:3.1 });
ok('B-8 candRROf — 가설 값 없으면 자동 1 폴백(기존 동작 유지)', c && c.src === '자동 1' && c.rr === 3.1, c && c.src);
reset();

/* ---------- C) 칩 4개 수치 표 ---------- */
function rowsOf(o){ return chipRRsOf(o); }
let R = rowsOf({ level:2, a1:false, go:false, hyp:{ rr:4.82, pct:7.35 }, auto:{ rr:3.1, pct:5.2 } });
ok('C-1 둘 다 있음 — 가설·자동 두 줄', R && R.hyp.rr === 4.82 && R.auto.rr === 3.1 && candRrNum(R.hyp) === '4.82:1' &&
   candRrPct(R.hyp) === '+7.35%' && candRrNum(R.auto) === '3.10:1' && candRrPct(R.auto) === '+5.20%', '');
R = rowsOf({ level:2, a1:false, go:false, hyp:{ rr:4.82, pct:7.35 }, auto:null });
ok('C-2 가설만 있음 — 자동 줄은 —', R && R.hyp && R.auto === null && candRrNum(R.auto) === '—' && candRrPct(R.auto) === '—', '');
R = rowsOf({ level:0, a1:true, go:false, hyp:null, auto:{ rr:2.5, pct:3.0 } });
ok('C-3 자동만 있음(파란 불만) — 가설 줄은 —, 자동 값 표시', R && R.hyp === null && R.auto && candRrNum(R.hyp) === '—' && candRrNum(R.auto) === '2.50:1', '');
R = rowsOf({ level:0, a1:false, go:false, hyp:null, auto:{ rr:2.5, pct:3.0 } });
ok('C-4 비후보 — 자동 후보가 살아 있어도 표를 그리지 않음(null)', R === null, '');
ok('C-5 둘 다 없음 → null', rowsOf({ level:2, a1:false, go:false, hyp:null, auto:null }) === null &&
   rowsOf(null) === null, '');
R = rowsOf({ level:0, a1:false, go:true, hyp:null, auto:{ rr:3.0, pct:6.0 } });
ok('C-6 진입 가능(go)만으로도 후보 — 표 표시(자동 값)', R && R.hyp === null && R.auto && R.auto.rr === 3.0, '');

/* 값 칸 — 0·음수·NaN → —, 소수 둘째 자리 고정 */
ok('C-7 손익비 칸 소수 둘째 자리 고정', candRrNum({ rr:3 }) === '3.00:1' && candRrNum({ rr:0.456 }) === '0.46:1', candRrNum({ rr:3 }));
ok('C-8 예상% 칸 0·음수·NaN → —', candRrPct({ pct:0 }) === '—' && candRrPct({ pct:-1.2 }) === '—' &&
   candRrPct({ pct:NaN }) === '—' && candRrPct(null) === '—', '');
ok('C-9 손익비 NaN·없음 → —', candRrNum({ rr:NaN }) === '—' && candRrNum({}) === '—' && candRrNum(null) === '—', '');
ok('C-10 예상% 칸 양수는 부호 + 와 %', candRrPct({ pct:7.35 }) === '+7.35%' && candRrPct({ pct:0.5 }) === '+0.50%', candRrPct({ pct:7.35 }));
ok('C-11 진입 가능(go)만으로도 대표 후보 값이 있어 진입 가능끼리 손익비 순으로 정렬된다',
   (function(){ const r = candRROf('DOGEUSDT', st(0, false, true), ana('DOGEUSDT', 'long'), V()); return r && r.src === '자동 1' && r.rr === 3.1; })(), '');

/* ---------- D) 진입 가능(go) ---------- */
const VB = o => Object.assign({ ok:true, reason:'hit', inZone:true, rrOk:true, confOk:true }, o || {});
ok('D-1 자동 1 지금 진입 조건 충족 — inZone·rrOk·confOk 모두 ✓', auto1GoOf(VB()) === true, '');
ok('D-2 확인봉 미충족이면 false', auto1GoOf(VB({ confOk:false })) === false, '');
ok('D-3 구간 밖(inZone false)이면 false', auto1GoOf(VB({ inZone:false })) === false, '');
ok('D-4 손익비 3:1 미달(rrOk false)이면 false', auto1GoOf(VB({ rrOk:false })) === false, '');
ok('D-5 무효·손절·만료는 confOk 여도 false', auto1GoOf(VB({ reason:'void' })) === false &&
   auto1GoOf(VB({ reason:'stop' })) === false && auto1GoOf(VB({ reason:'past' })) === false, '');
ok('D-6 판정 없음·ok:false 는 false', auto1GoOf(null) === false && auto1GoOf({ ok:false }) === false, '');

/* ---------- E) 정렬 — 진입 가능이 맨 앞 ---------- */
const ids = o => o.map(s => s.id).join(',');
reset();
state.statusMap = {
  BTCUSDT: Object.assign(st(3), { cand:{ rr:5.0 } }),
  ETHUSDT: Object.assign(st(2), { cand:{ rr:4.0 } }),
  SOLUSDT: Object.assign(st(0, true), { cand:{ rr:3.0 } }),
  XRPUSDT: Object.assign(st(0, false, true), { cand:{ rr:1.5 } }),   /* 진입 가능(go) */
  BNBUSDT: st(0), DOGEUSDT: st(0)
};
ok('E-1 진입 가능(go) 종목이 3/3·2/3·자동 1 을 제치고 맨 앞', ids(getOrderedSymbols()) === 'XRPUSDT,BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT,DOGEUSDT', ids(getOrderedSymbols()));

/* 진입 중 포지션보다도 진입 가능이 먼저 */
reset();
state.pos = { DOGEUSDT: { entry:0.05, at: 1000 } };
state.statusMap = {
  BTCUSDT: Object.assign(st(3), { cand:{ rr:5.0 } }),
  DOGEUSDT: st(0),
  ETHUSDT: Object.assign(st(0, false, true), { cand:{ rr:2.0 } }),   /* go */
  SOLUSDT: st(0), XRPUSDT: st(0), BNBUSDT: st(0)
};
ok('E-2 진입 가능이 진입 중 포지션보다도 앞', ids(getOrderedSymbols()) === 'ETHUSDT,DOGEUSDT,BTCUSDT,SOLUSDT,XRPUSDT,BNBUSDT', ids(getOrderedSymbols()));

/* 진입 가능이 여러 개면 손익비 높은 순, 동률이면 타점 점수 → 거래대금 순 */
reset();
state.statusMap = {
  BTCUSDT: Object.assign(st(3, false, true), { cand:{ rr:2.0 } }),
  ETHUSDT: Object.assign(st(2, false, true), { cand:{ rr:4.5 } }),
  SOLUSDT: Object.assign(st(0, true, true), { cand:{ rr:3.0 } }),
  XRPUSDT: st(0), BNBUSDT: st(0), DOGEUSDT: st(0)
};
ok('E-3 진입 가능 여럿이면 손익비 순 (그 뒤 비-go 종목)', ids(getOrderedSymbols()) === 'ETHUSDT,SOLUSDT,BTCUSDT,XRPUSDT,BNBUSDT,DOGEUSDT', ids(getOrderedSymbols()));

/* 진입 가능이면서 진입 중이면 맨 앞에 한 번만 (중복 없음) */
reset();
state.pos = { BTCUSDT: { entry:50000, at: 2000 }, DOGEUSDT: { entry:0.05, at: 1000 } };
state.statusMap = {
  BTCUSDT: Object.assign(st(3, false, true), { cand:{ rr:4.0 } }),
  ETHUSDT: st(0), SOLUSDT: st(0), XRPUSDT: st(0), BNBUSDT: st(0), DOGEUSDT: st(0)
};
ok('E-4 진입 가능 + 진입 중 종목은 맨 앞에 한 번만', ids(getOrderedSymbols()) === 'BTCUSDT,DOGEUSDT,ETHUSDT,SOLUSDT,XRPUSDT,BNBUSDT', ids(getOrderedSymbols()));

/* 진입 가능이 없으면 기존 순서 그대로 — 포지션 → 3/3 → 2/3 → 자동 1 → 거래대금 */
reset();
state.pos = { DOGEUSDT: { entry:0.05, at: 1000 } };
state.statusMap = {
  BTCUSDT: Object.assign(st(3), { cand:{ rr:2.5 } }),
  ETHUSDT: Object.assign(st(2), { cand:{ rr:4.8 } }),
  SOLUSDT: Object.assign(st(0, true), { cand:{ rr:3.9 } }),
  XRPUSDT: st(0), BNBUSDT: st(0), DOGEUSDT: st(0)
};
ok('E-5 진입 가능 없으면 기존 순서 그대로', ids(getOrderedSymbols()) === 'DOGEUSDT,BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT,BNBUSDT', ids(getOrderedSymbols()));

/* isGoSym 헬퍼 */
reset();
state.statusMap = { BTCUSDT: st(0, false, true), ETHUSDT: st(0) };
ok('E-6 isGoSym — go 만 true', isGoSym('BTCUSDT') === true && isGoSym('ETHUSDT') === false && isGoSym('XRPUSDT') === false, '');

"""

CTX = quickjs.Context()
CTX.set_memory_limit(256 * 1024 * 1024)
for src in (PRELUDE, HYP_MOD, HYP_HELP, ZONE_FN, FEE_MOD, ORDER_MOD):
    CTX.eval(src)
CTX.eval('globalThis.__run = function(){\n' + DRIVER + '\nreturn __out;\n};')
rows = json.loads(CTX.eval('JSON.stringify(__run())'))


def ctest(name, cond, extra=''):
    rows.append({'name': name, 'pass': bool(cond), 'extra': str(extra)})


# F) 화면 — 불·범례·설명
ctest('F-1 2/3 대기 주황 불 제거 — st2 규칙·토글 없음',
      '.chip.st2' not in HTML and '.psym.st2' not in HTML and "toggle('st2'" not in HTML, '')
ctest('F-2 범례 — 타점 도달 3/3 · 자동 1 도달 · 진입 가능, 2/3 대기 없음',
      '<i class="d3"></i>타점 도달 3/3' in HTML and '<i class="d1"></i>자동 1 도달' in HTML and
      '<i class="dg"></i>진입 가능' in HTML and '<i class="d2"></i>' not in HTML, '')
ctest('F-3 칩·미니 탭에 초록 불(.gd) 요소 — 진입 가능일 때만 표시',
      HTML.count('<i class="gd" aria-hidden="true"></i>') == 2 and '.chip.go .gd{display:block}' in HTML and '.psym.go .gd{display:block}' in HTML, '')
ctest('F-4 paintSymStatus 가 go 를 켜고 st2 는 건드리지 않음',
      "b.classList.toggle('go', go);" in HTML and "b.classList.toggle('a1', a1);" in HTML and "toggle('st2'" not in HTML, '')
_m5 = re.search(r'\.chip \.gd\{([^}]*)\}', HTML)
ctest('F-5 진입 가능 불 상시 점등 — .gd 규칙에 animation 없음 · opacity 1',
      bool(_m5) and 'animation' not in _m5.group(1) and 'opacity:1' in _m5.group(1), _m5 and _m5.group(1)[:80])
_m6 = re.search(r'\.chip\.st3 \.st\{([^}]*)\}', HTML)
ctest('F-6 타점 도달 빨간 불도 깜빡임 없음 — .chip.st3 .st 규칙에 animation 없음',
      bool(_m6) and 'animation' not in _m6.group(1), _m6 and _m6.group(1)[:80])
ctest('F-7 진입 가능 초록 강조 — .chip.go 규칙과 초록 불 색',
      '.chip.go{border-color:rgba(34,197,94,.9)' in HTML and 'background:#22c55e' in HTML, '')
ctest('F-8 설명 문구 — 진입 가능 맨 앞 · 가설/자동 두 줄 · 초록 불 상시 점등',
      '<b>진입 가능 → 진입 중 포지션(최근 진입 순) → 3/3 타점 도달(손익비 순)' in HTML and
      '<b>가설 4.82:1 +7.35%</b>' in HTML and '<b>자동 3.10:1 +5.20%</b>' in HTML and
      '진입 가능한 종목은 맨 앞에 서고 초록 불은 깜빡임 없이 계속 켜져 있습니다' in HTML, '')
ctest('F-9 예전 주황 2/3 대기 불 설명 없음',
      '주황 점</b>으로 두고' not in HTML and '주황 점 = 하나 모자람' not in HTML and '빨간·주황 점' not in HTML, '')


# G) statusOfAnalysis — 멀티프레임 «지금 진입 가능»(mfGo)
SCTX = quickjs.Context()
SCTX.eval("function isNum(v){ return typeof v === 'number' && isFinite(v); }")
SCTX.eval(STATUS_MOD)
SCTX.eval(r"""
globalThis.__out2 = (function(){
  const aHit = (timing) => ({ nSide:3, nS:3, nL:0, side:'short', price:58000, zoneHit:true, zoneGap:0, zoneEntry:58000,
    zone:{ code:'short', cls:'short' }, gate:{ stage:'hit', label:'도달', gapPct:0, entry:58000 }, timing:timing });
  const aNear = (timing) => ({ nSide:3, nS:3, nL:0, side:'short', price:57520, zoneHit:false, zoneGap:-0.83, zoneEntry:58000,
    zone:{ code:'mid', cls:'neutral' }, gate:{ stage:'near', label:'근접', gapPct:-0.83, entry:58000 }, timing:timing });
  return {
    go: statusOfAnalysis(aHit({ state:'go', cls:'go', short:'지금 진입' })),
    wait: statusOfAnalysis(aHit({ state:'wait', cls:'wait', short:'마감 대기' })),
    near: statusOfAnalysis(aNear({ state:'wait', cls:'wait', short:'마감 대기' })),
    none: statusOfAnalysis(aHit(null))
  };
})();
""")
res2 = json.loads(SCTX.eval('JSON.stringify(__out2)'))
ctest('G-1 statusOfAnalysis — timing.state go → mfGo true · timingState go',
      res2['go']['mfGo'] is True and res2['go']['timingState'] == 'go', res2['go'].get('timingState'))
ctest('G-2 3/3 타점 도달이지만 1H 확인봉 대기면 mfGo false',
      res2['wait']['level'] == 3 and res2['wait']['mfGo'] is False, res2['wait'].get('timingState'))
ctest('G-3 2/3 대기(level 2)면 mfGo false',
      res2['near']['level'] == 2 and res2['near']['mfGo'] is False, res2['near'].get('timingState'))
ctest('G-4 timing 이 없어도 오류 없이 mfGo false', res2['none']['mfGo'] is False and res2['none']['timingState'] == '', '')

passed = sum(1 for r in rows if r['pass'])
for r in rows:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + (('  → ' + r['extra']) if r['extra'] else ''))
print()
print('%d/%d passed' % (passed, len(rows)))
raise SystemExit(0 if passed == len(rows) else 1)
