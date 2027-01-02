#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""예약주문 체결·물타기 «진입 근거 스냅샷» 누락 수정 테스트 (2027-01-02).
   실행: python3 scripts/test-order-fill-snapshot.py

   버그(2027-01-02 ETH 롱, 예약주문 체결 + 물타기 2차):
     · fillOrder() 가 snap 에 plan·hyp·rr·order 만 저장하고 3중 점검(check)·RSI·mtf·a1·auto·nw 를
       넣지 않아, 위쪽 «📌 진입 근거 스냅샷» 카드는 뜨는데 «🔍 왜 패했을까?» ① 진입 근거가
       «진입 근거 스냅샷이 없어 점검값을 되살릴 수 없습니다» 로 나왔습니다.
     · 이미 그 문구로 저장된 과거 기록(e.review)도 그대로 남았습니다.

   확인하는 것
     A. 구조 계약 — fillOrder 가 orderFillSnapshot 으로 전체 근거를 저장, 물타기 합산은 빠진 check 를 채움
     B. orderFillSnapshot 동작 — 같은 종목(state.ana·state.mw) / 다른 종목(altCtx) / 분석 없음 / 옛 state.ana
     C. fillOrder 동작 — 새 기록 스냅샷에 check, 물타기 합산의 backfill(checkFrom 'add'), 기존 check 보존, snap null 보존
     D. buildLossReview 예외 문구 — lossCheckMissingMsg (예약주문 체결 기록 / 점검 빠진 스냅샷 / 스냅샷 없음)
     E. 저장된 옛 리뷰 문구 교체 — lossItemV · lossBoxHtml
"""
import json
import re
import sys

import quickjs

HTML = open('index.html', encoding='utf-8').read()

results = []


def ok(name, cond, extra=''):
    results.append({'name': name, 'pass': bool(cond), 'extra': str(extra)})


def fn_src(src, name):
    """index.html 에서 function name(...){ ... } 본문 전체를 뽑습니다 (문자열·주석의 괄호는 건너뜀)."""
    i = src.find('function ' + name + '(')
    assert i >= 0, name + ' 를 찾지 못했습니다'
    j = src.find('{', i)
    assert j > i, name + ' 본문 시작을 찾지 못했습니다'
    depth = 0
    k = j
    n = len(src)
    while k < n:
        c = src[k]
        if c in "'\"`":
            q = c
            k += 1
            while k < n and src[k] != q:
                if src[k] == '\\':
                    k += 1
                k += 1
        elif c == '/' and k + 1 < n and src[k + 1] == '/':
            k = src.find('\n', k)
            if k < 0:
                k = n
        elif c == '/' and k + 1 < n and src[k + 1] == '*':
            e = src.find('*/', k + 2)
            k = (e + 1) if e >= 0 else n
        elif c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                break
        k += 1
    assert depth == 0, name + ' 본문 괄호가 맞지 않습니다'
    return src[i:k + 1]


OFS_B = fn_src(HTML, 'orderFillSnapshot')
FILL_B = fn_src(HTML, 'fillOrder')
LMSG_B = fn_src(HTML, 'lossCheckMissingMsg')
LITEM_B = fn_src(HTML, 'lossItemV')
LBOX_B = fn_src(HTML, 'lossBoxHtml')
BUILD_B = fn_src(HTML, 'buildLossReview')
SNAPTF_B = fn_src(HTML, 'snapTfOf')
HYPTF_B = fn_src(HTML, 'hypTfOf')

mconst = re.search(r"const LOSS_OLD_NOCHECK = '([^']*)';", HTML)
LOSS_OLD_CONST = mconst.group(1) if mconst else ''

# ── A) 구조(계약) 확인 ──────────────────────────────────────────────
MERGE_PART = FILL_B[:FILL_B.find('if (!merged){')] if 'if (!merged){' in FILL_B else ''

ok('A-1 fillOrder 새 기록은 orderFillSnapshot(o, at) 으로 스냅샷을 만든다',
   'const snap = orderFillSnapshot(o, at);' in FILL_B and "hyp: { title: '⏳ 예약주문 체결'" not in FILL_B)
ok('A-2 orderFillSnapshot 이 3중 점검(check)을 저장한다',
   "snap.check = { side: side, n: side === 'short' ? a.nS : a.nL, total: 3," in OFS_B and
   "items: evs.map(e => ({ name: e.name, ok: !!e.ok, text: e.text }))," in OFS_B and
   "label: a.vLabel || '', otherN: side === 'short' ? a.nL : a.nS };" in OFS_B)
ok('A-3 orderFillSnapshot 이 RSI·mtf·a1·auto·nw·v 를 함께 저장한다',
   "snap.rsi[pair[0]] = +t.rsiNow.toFixed(1);" in OFS_B and
   'snap.mtf = mtfEntrySnapshot(a);' in OFS_B and
   'snap.a1 = auto1EntrySnapshot(a, ctx || state);' in OFS_B and
   'snap.auto = autoEntrySnapshot(ctx || state);' in OFS_B and
   'snap.nw = { pattern: nw.primaryPattern' in OFS_B and
   "v: (typeof BASIS_VER === 'number') ? BASIS_VER : 2," in OFS_B)
ok('A-4 orderFillSnapshot 이 rr 를 지정가(체결가)·maker 기준으로 계산한다',
   'rr: rrEntrySnapshot(plan, o.margin),' in OFS_B and "feeMode: 'maker' };" in OFS_B)
ok('A-5 orderFillSnapshot 이 보고 있는 종목은 state.ana, 다른 종목은 altCtx(o.sym) 로 분석한다',
   "if (o.sym === state.sym){" in OFS_B and "a = (state.ana && state.ana.sym === state.sym) ? state.ana : null;" in OFS_B and
   'const c = altCtx(o.sym);' in OFS_B and 'a = buildAnalysis(c);' in OFS_B)
ok('A-6 물타기 합산 갈래가 check 빠진 스냅샷을 이번 체결 점검값으로 채운다',
   "e.snap.checkFrom = 'add';" in MERGE_PART and
   'e.snap && typeof e.snap === \'object\' && !(e.snap.check && isNum(e.snap.check.n))' in MERGE_PART)
ok('A-7 물타기 합산 갈래는 기존 basis 를 건드리지 않는다', MERGE_PART and '.basis' not in MERGE_PART)
ok('A-8 buildLossReview 가 점검 없는 기록에 예외 문구 함수를 쓴다',
   'f1.push(lossCheckMissingMsg(e));' in BUILD_B and LOSS_OLD_CONST not in BUILD_B)
ok('A-9 lossItemV 가 옛 문구 상수(LOSS_OLD_NOCHECK)를 새 문구로 바꾼다',
   'v.indexOf(LOSS_OLD_NOCHECK) < 0' in LITEM_B and 'lossCheckMissingMsg(e)' in LITEM_B and LOSS_OLD_CONST != '')
ok('A-10 lossBoxHtml 이 저장된 리뷰 항목을 lossItemV 로 그린다', 'lossItemV(e, it)' in LBOX_B)
ok('A-11 매매기록 스냅샷·차트보기 3중 점검에 «물타기 체결 시점» 표시가 있다',
   HTML.count("ck.checkFrom === 'add'") >= 2 and '물타기 체결 시점의 3중 점검값입니다' in HTML)
ok('A-12 autoEntrySnapshot·auto1EntrySnapshot 이 문맥(c) 인자를 받는다',
   'function autoEntrySnapshot(c){' in HTML and 'autoHypotheses(c || state)' in HTML and
   'function auto1EntrySnapshot(a, c){' in HTML and 'auto1Verdict(c || state, a || state.ana || null)' in HTML)

# ── B~E) index.html 동작 확인 (quickjs) ────────────────────────────
PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function escHtml(s){ return String(s == null ? '' : s); }
function fmtN(n, d){
  if (!isNum(n)) return '—';
  const p = n.toFixed(d === undefined ? 2 : d).split('.');
  p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return p.join('.');
}
const SYMBOLS = [{ id:'ETHUSDT', code:'ETH', dp:2 }, { id:'BTCUSDT', code:'BTC', dp:1 }, { id:'SOLUSDT', code:'SOL', dp:2 }];
function symOf(id){ return SYMBOLS.find(s => s.id === id) || SYMBOLS[0]; }
function pxOf(v, sym){ return isNum(v) ? fmtN(v, symOf(sym).dp) : '—'; }
const BARS = [{ k:'15m', label:'15m' }, { k:'1h', label:'1H' }];
const BASIS_VER = 2;
const FEE_RATES = { taker: 0.001, maker: 0.0004 };
function ordRound(v, sym){ const k = Math.pow(10, symOf(sym).dp); return Math.round(v * k) / k; }
function orderSideKr(o){ return o.side === 'long' ? '롱' : '숏'; }
function orderTypeKr(o){ return '지정가'; }
function marginOf(e){ const v = e ? parseFloat(e.margin) : NaN; return isNum(v) && v > 0 ? Math.round(v * 100) / 100 : NaN; }

let __rrCalls = [];
function rrEntrySnapshot(plan, mg){
  __rrCalls.push({ entry: plan.entry, feeMode: plan.feeMode, mg: mg, side: plan.side });
  return { side: plan.side, entry: plan.entry, r1: 3.2, feeMode: plan.feeMode };
}
let __calls = { mtf:[], auto:[], a1:[], build:[] };
function mtfEntrySnapshot(a){ __calls.mtf.push(a && a.sym); return { items: [], side: a && a.side, n: (a && a.side === 'long' ? a.nL : a.nS), from: 'mtf-stub' }; }
function autoEntrySnapshot(c){ __calls.auto.push(c && c.sym); return { at: 0, list: [], from: 'auto-stub', ctxSym: c && c.sym }; }
function auto1EntrySnapshot(a, c){ __calls.a1.push(c && c.sym); return { ok: true, from: 'a1-stub', anaSym: a && a.sym, ctxSym: c && c.sym }; }
let __alts = {};
function altCtx(id){ return __alts[id] || null; }
let __anas = {};
function buildAnalysis(c){ __calls.build.push(c && c.sym); return (c && __anas[c.sym]) || null; }

const state = { sym:'ETHUSDT', bar:'15m', ana:null, mw:null, pos:{} };

let orderLog = [], tradeLog = [];
let __saves = { order:0, log:0, pos:0, sync:0, renders:0 };
function saveOrdersRaw(){ __saves.order++; }
function saveTradeLog(){ __saves.log++; }
function savePos(){ __saves.pos++; }
let syncApplying = false;
function syncSchedule(){ __saves.sync++; }
function renderChips(){}
function renderPbarSyms(){}
function renderOrderMini(){}
function renderPosition(){}
function renderJournal(){ __saves.renders++; }
function refreshAutoMargin(){}
let __toasts = [];
function toast(t, b){ __toasts.push(String(t) + ' | ' + String(b || '')); }

const lossRev = { running:{}, queued:{}, failed:{} };
"""

DRIVER = r"""
globalThis.__run = function(){
 const out = [];
 const ok = (name, cond, extra) => out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
 try {
  function mkAna(sym, side, nL, nS){
    return {
      sym: sym, side: side, nL: nL, nS: nS,
      vLabel: (side === 'long' ? '롱 ' : '숏 ') + (side === 'long' ? nL : nS) + '/3 대기',
      ev: {
        long: [ { name:'자리', ok:true, text:'4H 상승 레그의 61% 되돌림 — 0.5~0.618 롱 자리' },
                { name:'라인', ok:false, text:'가장 가까운 롱 라인까지 0.9%' },
                { name:'다이버전스', ok:true, text:'1H 상승 다이버전스 확인' } ],
        short: [ { name:'자리', ok:false, text:'숏 자리 아님' },
                 { name:'라인', ok:false, text:'숏 라인 없음' },
                 { name:'다이버전스', ok:false, text:'숏 다이버전스 없음' } ]
      },
      tfs: {
        '1Dutc': { ok:true, rsiNow: 55.432, trend:'down' },
        '4H': { ok:true, rsiNow: 61.04, trend:'down' },
        '1H': { ok:false, rsiNow: 70.9, trend:'up' }
      }
    };
  }
  function mkOrder(o){
    return Object.assign({ id:'od1', sym:'ETHUSDT', code:'ETH', side:'long', kind:'entry',
      price:1548, margin:100, lev:5, stop:1520, t1:1600, t2:1660, feeMode:'maker', source:'manual',
      at:1700000000000, note:'', status:'pending', hitAt:0, st:1 }, o || {});
  }
  function mkMw(){
    return { nw: { primaryPattern:'터미널 충격파 (Terminal)', retracePct:34.03, ruleId:'Rule 1~2',
        timeRatioPct:103.2, timeId:'충분', slopeRatio:1.23, slopeId:'가속', integrityStatus:'1·4파 겹침 감지',
        rules:{ w2:'pass', overlap:'fail', w3:'half' } },
      waves:[{ id:'m1' }, { id:'m2' }, { id:'m3' }] };
  }
  function resetAll(){
    orderLog = []; tradeLog = []; state.pos = {};
    state.sym = 'ETHUSDT'; state.bar = '15m';
    state.ana = mkAna('ETHUSDT', 'long', 2, 1); state.mw = null;
    __alts = {}; __anas = {}; __calls = { mtf:[], auto:[], a1:[], build:[] }; __rrCalls = []; __toasts = [];
    __saves = { order:0, log:0, pos:0, sync:0, renders:0 };
  }

  /* ── B) orderFillSnapshot ─────────────────────────────── */
  resetAll();
  state.ana = mkAna('ETHUSDT', 'long', 2, 1);
  state.mw = mkMw();
  const o1 = mkOrder({});
  const s1 = orderFillSnapshot(o1, 1700000100000);
  ok('B-1 v·at·price·bar·tf', s1.v === 2 && s1.at === 1700000100000 && s1.price === 1548 && s1.bar === '15m' && s1.tf === null,
     [s1.v, s1.at, s1.price, s1.bar, s1.tf].join(' / '));
  ok('B-2 plan 은 주문 값 그대로(maker)',
     s1.plan && s1.plan.side === 'long' && s1.plan.entry === 1548 && s1.plan.stop === 1520 && s1.plan.t1 === 1600 &&
     s1.plan.t2 === 1660 && s1.plan.lev === 5 && s1.plan.margin === 100 && s1.plan.feeMode === 'maker',
     JSON.stringify(s1.plan));
  ok('B-3 hyp 은 ⏳ 예약주문 체결',
     s1.hyp && s1.hyp.title === '⏳ 예약주문 체결' && s1.hyp.kind === 'long' &&
     s1.hyp.why === '지정가 1,548.00 예약주문이 체결된 것으로 기록했습니다.', JSON.stringify(s1.hyp));
  ok('B-4 3중 점검 check — 롱 2/3 · 항목 3개',
     !!s1.check && s1.check.side === 'long' && s1.check.n === 2 && s1.check.total === 3 && s1.check.otherN === 1 &&
     s1.check.label === '롱 2/3 대기' && s1.check.items.length === 3 && s1.check.items[0].name === '자리' &&
     s1.check.items[0].ok === true && s1.check.items[1].ok === false && s1.check.items[2].ok === true,
     s1.check ? JSON.stringify({ n: s1.check.n, label: s1.check.label, items: s1.check.items.length }) : 'null');
  ok('B-5 rsi — ok 인 TF 만 소수 1자리',
     s1.rsi['1D'] === 55.4 && s1.rsi['4H'] === 61 && s1.rsi['1H'] === undefined, JSON.stringify(s1.rsi));
  ok('B-6 mtf·a1·auto — 보고 있는 종목 문맥(state) 으로 계산',
     !!s1.mtf && s1.mtf.from === 'mtf-stub' && s1.mtf.n === 2 &&
     !!s1.a1 && s1.a1.from === 'a1-stub' && s1.a1.anaSym === 'ETHUSDT' && s1.a1.ctxSym === 'ETHUSDT' &&
     !!s1.auto && s1.auto.from === 'auto-stub' && s1.auto.ctxSym === 'ETHUSDT',
     JSON.stringify([s1.mtf && s1.mtf.from, s1.a1 && s1.a1.ctxSym, s1.auto && s1.auto.ctxSym]));
  ok('B-7 nw — state.mw 값 그대로',
     !!s1.nw && s1.nw.pattern === '터미널 충격파 (Terminal)' && s1.nw.n === 3 && s1.nw.bar === '15m' &&
     s1.nw.integ === '1·4파 겹침 감지' && s1.nw.tags.overlap === 'fail', JSON.stringify(s1.nw));
  ok('B-8 rr — 지정가 1,548 · maker · 증거금 100 으로 계산',
     __rrCalls.length === 1 && __rrCalls[0].entry === 1548 && __rrCalls[0].feeMode === 'maker' &&
     __rrCalls[0].mg === 100 && s1.rr && s1.rr.r1 === 3.2, JSON.stringify(__rrCalls));
  ok('B-9 order 메타 보존',
     !!s1.order && s1.order.id === 'od1' && s1.order.price === 1548 && s1.order.margin === 100 &&
     s1.order.lev === 5 && s1.order.at === 1700000000000, JSON.stringify(s1.order));
  const s1add = orderFillSnapshot(mkOrder({ id:'odadd', kind:'add' }), 1);
  ok('B-10 물타기 주문(kind add) hyp 문구',
     s1add.hyp.why === '물타기 지정가 1,548.00 예약주문이 체결된 것으로 기록했습니다.' && s1add.order.id === 'odadd',
     s1add.hyp.why);

  /* B-11 다른 종목 — altCtx(o.sym) 캐시로 분석 */
  resetAll();
  state.ana = mkAna('ETHUSDT', 'long', 2, 1);
  state.mw = mkMw();
  __alts = { BTCUSDT: { sym:'BTCUSDT', mtf:{}, ticker:{ last:62000 }, candles:[] } };
  __anas = { BTCUSDT: mkAna('BTCUSDT', 'short', 0, 3) };
  __calls = { mtf:[], auto:[], a1:[], build:[] };
  const s2 = orderFillSnapshot(mkOrder({ id:'odbtc', sym:'BTCUSDT', code:'BTC', side:'short', price:62000, margin:50, lev:10 }), 5);
  ok('B-11 다른 종목 체결 — altCtx 로 계산한 숏 3/3 을 쓴다(state.ana 의 롱 2/3 이 아님)',
     !!s2.check && s2.check.side === 'short' && s2.check.n === 3 && s2.check.otherN === 0 &&
     s2.check.items[0].text === '숏 자리 아님' && __calls.build.indexOf('BTCUSDT') >= 0,
     s2.check ? JSON.stringify({ side: s2.check.side, n: s2.check.n, build: __calls.build }) : 'null');
  ok('B-12 다른 종목 — mtf·a1·auto 도 그 종목 문맥으로 넘긴다',
     s2.mtf && s2.mtf.from === 'mtf-stub' && s2.a1 && s2.a1.ctxSym === 'BTCUSDT' && s2.a1.anaSym === 'BTCUSDT' &&
     s2.auto && s2.auto.ctxSym === 'BTCUSDT',
     JSON.stringify([s2.mtf && s2.mtf.from, s2.a1 && s2.a1.ctxSym, s2.auto && s2.auto.ctxSym]));
  ok('B-13 다른 종목 — 화면의 NEoWave(state.mw)는 붙이지 않는다', s2.nw === null, JSON.stringify(s2.nw));
  ok('B-14 다른 종목 — RSI 도 그 종목 분석값', s2.rsi['1D'] === 55.4 && s2.rsi['4H'] === 61, JSON.stringify(s2.rsi));

  /* B-15 분석이 아직 없음 */
  resetAll();
  state.ana = null; state.mw = null; __alts = {}; __anas = {};
  const s3 = orderFillSnapshot(mkOrder({}), 7);
  ok('B-15 분석 없음 — check·mtf·a1·auto·nw 는 null, 나머지(plan·hyp·rr·order)는 그대로',
     s3.check === null && s3.mtf === null && s3.a1 === null && s3.auto === null && s3.nw === null &&
     Object.keys(s3.rsi).length === 0 && s3.plan.entry === 1548 && s3.order.id === 'od1' &&
     s3.hyp.title === '⏳ 예약주문 체결' && s3.rr.r1 === 3.2 && s3.rr.r1 === 3.2,
     JSON.stringify([s3.check, s3.mtf, s3.a1, s3.auto, s3.nw, s3.plan.entry]));

  /* B-16 전환 직후 — state.ana 가 다른 종목 것이면 쓰지 않고 buildAnalysis(state) */
  resetAll();
  state.ana = mkAna('BTCUSDT', 'short', 0, 3);
  __anas = { ETHUSDT: mkAna('ETHUSDT', 'long', 2, 1) };
  __calls = { mtf:[], auto:[], a1:[], build:[] };
  const s4 = orderFillSnapshot(mkOrder({}), 8);
  ok('B-16 state.ana 가 다른 종목 것이면 무시하고 buildAnalysis(state) 를 쓴다',
     !!s4.check && s4.check.side === 'long' && s4.check.n === 2 && __calls.build.indexOf('ETHUSDT') >= 0,
     s4.check ? JSON.stringify({ side: s4.check.side, n: s4.check.n, build: __calls.build }) : 'null');

  /* ── C) fillOrder ─────────────────────────────────────── */
  resetAll();
  orderLog = [ mkOrder({ id:'o-new' }) ];
  fillOrder('o-new');
  const r1 = tradeLog[0];
  ok('C-1 새 체결 기록 — 스냅샷에 3중 점검·mtf·v·rr 가 들어간다',
     tradeLog.length === 1 && r1.fromOrder === 'o-new' && r1.status === 'open' && r1.entry === 1548 &&
     !!r1.snap && !!r1.snap.check && r1.snap.check.n === 2 && r1.snap.check.side === 'long' &&
     r1.snap.v === 2 && r1.snap.rr.r1 === 3.2 && r1.snap.at === r1.at && r1.snap.order.id === 'o-new' &&
     r1.snap.hyp.title === '⏳ 예약주문 체결' && !!r1.snap.mtf && !!r1.snap.a1,
     r1 && r1.snap ? JSON.stringify({ n: r1.snap.check && r1.snap.check.n, v: r1.snap.v, order: r1.snap.order }) : 'no snap');
  ok('C-2 새 체결 기록 — 주문 상태 filled·포지션 연결·토스트',
     orderLog[0].status === 'filled' && state.pos.ETHUSDT && state.pos.ETHUSDT.logId === r1.id &&
     __toasts.some(t => t.indexOf('✅ 예약주문 체결') === 0) && __saves.log >= 1 && __saves.order >= 1,
     JSON.stringify([orderLog[0].status, state.pos.ETHUSDT && state.pos.ETHUSDT.logId, __toasts]));

  /* C-3 물타기 합산 — check 없는 옛 예약주문 체결 스냅샷에 이번 체결 점검값을 채움(화면 속 재현) */
  resetAll();
  const baseSnap = { at: 1, price: 1548, bar: '15m',
    plan: { side:'long', entry:1548, stop:1520, t1:1600, t2:1660, lev:5, margin:100 },
    hyp: { title:'⏳ 예약주문 체결', kind:'long', why:'지정가 1,548.00 예약주문이 체결된 것으로 기록했습니다.' },
    rr: { entry:1548 }, order: { id:'o-base', price:1548 } };
  tradeLog = [{ id:'tl-base', sym:'ETHUSDT', code:'ETH', side:'long', lev:5, entry:1548, stop:1520, t1:1600, t2:1660,
    margin:100, status:'open', memo:'⏳ 예약주문 체결 · 지정가 1,548.00', snap: baseSnap }];
  state.pos = { ETHUSDT: { side:'long', entry:1548, logId:'tl-base' } };
  orderLog = [ mkOrder({ id:'o-add', kind:'add', price:1545.20, margin:100 }) ];
  fillOrder('o-add');
  const e3 = tradeLog[0];
  ok('C-3 물타기 합산 — 평단·물타기 차수·메모 갱신은 그대로',
     tradeLog.length === 1 && e3.water === 2 && e3.entry === 1546.6 &&
     e3.memo === '⏳ 예약주문 체결 · 지정가 1,548.00 · 물타기 2차 체결 1,545.20' &&
     __toasts.some(t => t.indexOf('➕ 물타기 체결 반영') === 0) &&
     state.pos.ETHUSDT.entry === 1546.6,
     JSON.stringify([tradeLog.length, e3.water, e3.entry, e3.memo]));
  ok('C-4 물타기 합산 — 빠져 있던 check 를 채우고 checkFrom add 로 표시(기존 hyp·plan·rr·order 유지)',
     !!e3.snap.check && e3.snap.check.n === 2 && e3.snap.check.side === 'long' &&
     e3.snap.checkFrom === 'add' && !!e3.snap.mtf && !!e3.snap.a1 &&
     e3.snap.hyp.title === '⏳ 예약주문 체결' && e3.snap.order.id === 'o-base' &&
     e3.snap.plan.entry === 1548 && e3.snap.rr.entry === 1548 && e3.snap.at === 1 && e3.snap.v === 2,
     e3.snap ? JSON.stringify({ checkFrom: e3.snap.checkFrom, n: e3.snap.check && e3.snap.check.n, order: e3.snap.order }) : 'no snap');

  /* C-5 이미 check 가 있는 기록은 그대로 */
  resetAll();
  const keepCheck = { side:'long', n:3, total:3, items:[{ name:'자리', ok:true, text:'x' }], label:'롱 3/3' };
  tradeLog = [{ id:'tl-keep', sym:'ETHUSDT', code:'ETH', side:'long', lev:5, entry:1548, stop:1520, t1:1600, t2:1660,
    margin:100, status:'open', memo:'', snap: { at:1, price:1548, hyp:{ title:'가설 1', why:'4H 되돌림' },
      check: keepCheck, nw: { pattern:'기존' }, rsi: { '1H': 50 } } }];
  state.pos = { ETHUSDT: { side:'long', entry:1548, logId:'tl-keep' } };
  orderLog = [ mkOrder({ id:'o-add2', kind:'add', price:1545.20, margin:100 }) ];
  fillOrder('o-add2');
  const e5 = tradeLog[0];
  ok('C-5 check 가 이미 있는 기록은 점검값·nw·rsi 를 덮어쓰지 않는다',
     e5.snap.check.n === 3 && e5.snap.checkFrom === undefined && e5.snap.nw.pattern === '기존' &&
     e5.snap.rsi['1H'] === 50 && e5.snap.hyp.title === '가설 1' && e5.water === 2,
     JSON.stringify({ n: e5.snap.check.n, checkFrom: e5.snap.checkFrom, nw: e5.snap.nw.pattern }));

  /* C-6 snap 자체가 없는 옛 기록은 건드리지 않는다 */
  resetAll();
  tradeLog = [{ id:'tl-null', sym:'ETHUSDT', code:'ETH', side:'long', lev:5, entry:1548, stop:1520, t1:1600, t2:1660,
    margin:100, status:'open', memo:'', snap: null }];
  state.pos = { ETHUSDT: { side:'long', entry:1548, logId:'tl-null' } };
  orderLog = [ mkOrder({ id:'o-add3', kind:'add', price:1545.20, margin:100 }) ];
  fillOrder('o-add3');
  ok('C-6 snap 이 null 인 옛 기록은 물타기해도 snap 을 만들지 않는다',
     tradeLog.length === 1 && tradeLog[0].snap === null && tradeLog[0].water === 2, JSON.stringify([tradeLog[0].snap, tradeLog[0].water]));

  /* C-7 물타기 합산인데 분석이 없으면 check 를 만들지 않는다(예외 문구로 안내) */
  resetAll();
  state.ana = null; state.mw = null; __alts = {}; __anas = {};
  tradeLog = [{ id:'tl-base2', sym:'ETHUSDT', code:'ETH', side:'long', lev:5, entry:1548, stop:1520, t1:1600, t2:1660,
    margin:100, status:'open', memo:'', snap: { at:1, price:1548, hyp:{ title:'⏳ 예약주문 체결', kind:'long', why:'지정가 1,548.00 예약주문이 체결된 것으로 기록했습니다.' }, order:{ id:'x' } } }];
  state.pos = { ETHUSDT: { side:'long', entry:1548, logId:'tl-base2' } };
  orderLog = [ mkOrder({ id:'o-add4', kind:'add', price:1545.20, margin:100 }) ];
  fillOrder('o-add4');
  const e7 = tradeLog[0];
  ok('C-7 분석이 없으면 check·checkFrom 없이 물타기만 반영',
     !e7.snap.check && e7.snap.checkFrom === undefined && e7.water === 2 && e7.snap.order.id === 'x',
     JSON.stringify({ check: e7.snap.check, checkFrom: e7.snap.checkFrom }));

  /* C-8 진행 포지션이 없을 때 물타기 주문이 체결되면 새 기록 — 스냅샷에 check 가 들어간다 */
  resetAll();
  orderLog = [ mkOrder({ id:'o-add-new', kind:'add', price:1545.20 }) ];
  fillOrder('o-add-new');
  const r8 = tradeLog[0];
  ok('C-8 물타기 주문이 새 기록이 될 때도 check·hyp 문구가 들어간다',
     tradeLog.length === 1 && !!r8.snap.check && r8.snap.check.n === 2 &&
     r8.snap.hyp.why.indexOf('물타기 지정가') === 0 && r8.snap.order.id === 'o-add-new',
     r8 && r8.snap ? JSON.stringify({ n: r8.snap.check && r8.snap.check.n, why: r8.snap.hyp.why }) : 'no snap');

  /* ── D) lossCheckMissingMsg ───────────────────────────── */
  const ordSnap = { at:1, price:1548, bar:'15m', plan:{ side:'long', entry:1548 },
    hyp:{ title:'⏳ 예약주문 체결', kind:'long', why:'지정가 1,548.00 예약주문이 체결된 것으로 기록했습니다.' },
    rr:{ entry:1548 }, order:{ id:'od1' } };
  const d1 = lossCheckMissingMsg({ snap: ordSnap });
  ok('D-1 예약주문 체결 스냅샷(점검 없음) — «예약주문 체결 기록» 예외 문구 + 확인 봉 메타',
     d1.indexOf('예약주문 체결 기록') === 0 && d1.indexOf('3중 점검은 저장되지 않았습니다') >= 0 &&
     d1.indexOf('확인 봉 4H 자리 → 1H 확인') >= 0 && d1.indexOf('설명문 기준') >= 0 &&
     d1.indexOf('되살릴 수 없') < 0, d1);
  const d2 = lossCheckMissingMsg({ snap: { at:1, bar:'15m', hyp:{ title:'⏳ 예약주문 체결', why:'지정가 ...' } } });
  ok('D-2 order 없이 hyp 제목만 예약주문 체결이어도 같은 예외 문구', d2.indexOf('예약주문 체결 기록') === 0, d2);
  const d3 = lossCheckMissingMsg({ snap: { at:1, bar:'1H', hyp:{ title:'가설 1 · 반등 숏', why:'4H 저항' }, nw:{ pattern:'x' } } });
  ok('D-3 스냅샷은 있으나 점검만 빠진 기록 — 별도 문구',
     d3.indexOf('3중 점검 스냅샷이 저장되지 않았습니다') >= 0 && d3.indexOf('예약주문') < 0 &&
     d3.indexOf('되살릴 수 없') < 0, d3);
  const d4 = lossCheckMissingMsg({ snap: null });
  ok('D-4 스냅샷 자체가 없는 기록 — 별도 문구', d4.indexOf('진입 근거 스냅샷 없이 기록된 매매입니다') === 0 && d4.indexOf('되살릴 수 없') < 0, d4);
  const d5 = lossCheckMissingMsg(null);
  ok('D-5 빈 기록도 오류 없이 문구 반환', typeof d5 === 'string' && d5.length > 0, d5);
  const d6 = lossCheckMissingMsg({ snap: { at:1, bar:'1H', tf:{ d:'1D', s:'4H', t:'1H', n:'1H 마감 확인', derived:false }, hyp:{ title:'가설 1' } } });
  ok('D-6 저장된 확인 봉(tf) 메타가 있으면 그대로 문구에 쓴다',
     d6.indexOf('확인 봉 1D 방향 → 4H 자리 → 1H 확인') >= 0 && d6.indexOf('설명문 기준') < 0, d6);
  const d7 = lossCheckMissingMsg({ snap: { at:1, bar:'15m', hyp:{ title:'⏳ 예약주문 체결' }, check:{ side:'long', n:2, items:[] } } });
  ok('D-7 check 가 있으면 이 함수는 쓰이지 않지만 호출해도 문구는 안전', typeof d7 === 'string', d7);

  /* ── E) lossItemV · lossBoxHtml ───────────────────────── */
  const oldV = LOSS_OLD_NOCHECK + '<br>1D가 <h>하락 배열</h>(종가 1,507.07 · EMA20 1,545.23) — 상위 추세 역방향 진입';
  const fixed = lossItemV({ snap: ordSnap }, { k:'① 진입 근거', v: oldV });
  ok('E-1 저장된 옛 리뷰 문구가 예외 문구로 바뀌고 뒤의 1D 줄은 그대로',
     fixed.indexOf('되살릴 수 없') < 0 && fixed.indexOf('예약주문 체결 기록') === 0 &&
     fixed.indexOf('<br>1D가 <h>하락 배열</h>(종가 1,507.07 · EMA20 1,545.23) — 상위 추세 역방향 진입') > 0, fixed);
  const keepV = '<b>손익비 1차 3.32:1</b> — 3:1은 넘었습니다';
  ok('E-2 옛 문구가 없는 항목은 그대로 둔다',
     lossItemV({ snap: ordSnap }, { k:'② 손익비·손절', v: keepV }) === keepV);
  const fixedNull = lossItemV({ snap: null }, { k:'① 진입 근거', v: LOSS_OLD_NOCHECK + '<br>1D 하락' });
  ok('E-3 스냅샷 없는 기록의 옛 리뷰도 «진입 근거 스냅샷 없이 기록된 매매입니다» 로 바뀐다',
     fixedNull.indexOf('진입 근거 스냅샷 없이 기록된 매매입니다') === 0 && fixedNull.indexOf('되살릴 수 없') < 0, fixedNull);

  const eRec = { id:'tl1', status:'closed', roe:-10, snap: ordSnap,
    review: { items:[ { k:'① 진입 근거', v: oldV }, { k:'② 손익비·손절', v: keepV } ],
      basis:'진입 01/02 11:12 → 청산 01/02 23:16 KST · 1H 85봉 대조',
      sum:'<b>요약 — 1D 역추세가 겹쳤습니다.</b>' } };
  const h1 = lossBoxHtml(eRec);
  ok('E-4 lossBoxHtml — 저장된 옛 문구를 새 예외 문구로 그린다',
     h1.indexOf('왜 패했을까?') >= 0 && h1.indexOf('예약주문 체결 기록') >= 0 &&
     h1.indexOf('되살릴 수 없') < 0 && h1.indexOf('1D가 <h>하락 배열</h>') >= 0 &&
     h1.indexOf('② 손익비·손절') >= 0 && h1.indexOf('기준</span>') >= 0 && h1.indexOf('요약 — 1D 역추세') >= 0, h1.slice(0, 300));
  lossRev.running['tl2'] = 1;
  ok('E-5 리뷰 없음 상태 문구는 그대로(분석 중·분석 실패·분석 전)',
     lossBoxHtml({ id:'tl2', status:'closed', roe:-1, snap: null }).indexOf('분석 중') >= 0 &&
     (function(){ delete lossRev.running['tl2']; lossRev.failed['tl3'] = 'err'; const h = lossBoxHtml({ id:'tl3', status:'closed', roe:-1, snap: null }); delete lossRev.failed['tl3']; return h.indexOf('분석 실패') >= 0; })() &&
     lossBoxHtml({ id:'tl4', status:'closed', roe:-1, snap: null }).indexOf('분석 전') >= 0);

  globalThis.__result = JSON.stringify({ results: out });
  return 1;
 } catch (e){ globalThis.__result = JSON.stringify({ results: out, fatal: String(e && (e.message || e)) + ' || ' + String(e && e.stack) }); }
};
"""

ctx = quickjs.Context()
ctx.eval(PRELUDE)
ctx.eval("const LOSS_OLD_NOCHECK = '" + LOSS_OLD_CONST + "';")
ctx.eval(HYPTF_B)
ctx.eval(SNAPTF_B)
ctx.eval(OFS_B)
ctx.eval(FILL_B)
ctx.eval(LMSG_B)
ctx.eval(LITEM_B)
ctx.eval(LBOX_B)
ctx.eval(DRIVER)
ctx.eval('__run()')
for _ in range(20000):
    if not ctx.execute_pending_job():
        break
raw = ctx.get('__result')
data = json.loads(raw) if raw else None
if data is None:
    print('RAW: no result')
    sys.exit(1)
if data.get('fatal'):
    print('FATAL:', data['fatal'][:3000])
results.extend(data['results'])

fails = [r for r in results if not r['pass']]
for r in results:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + (('  → ' + r['extra']) if r['extra'] != '' else ''))
print()
print('%d/%d passed' % (len(results) - len(fails), len(results)))
sys.exit(1 if fails or data.get('fatal') else 0)
