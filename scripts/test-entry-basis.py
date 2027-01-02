#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""진입근거(e.basis) 자동 저장 + 구글 시트 P열 «진입근거» 유지 테스트 (2026-12-31, B안).
   실행: python3 scripts/test-entry-basis.py

   확정 지시(1호기·성훈 님): 매매기록마다 «어떤 근거로 들어왔는지»(가설 / 자동 1 / 직접 입력)를
   기록에 함께 저장하고, 시트 «매매기록» 표의 P열 «진입근거»에 사람이 읽는 말로 보여 줍니다.
     · 가설 슬롯 h1·h2·br → basis 'hyp'   → 시트 «가설»
     · 🤖 자동 1 (auto1)  → basis 'auto1' → 시트 «자동 1»
     · 수동·재량 (manual) → basis 'direct' → 시트 «직접 입력»
     · 미지정·그 외       → basis ''       → 시트 빈 칸
   기존 기록(_JournalJSON 32건)은 손대지 않으며 basis 가 없어 P열이 저절로 빈 칸이 됩니다.
   예약주문 쪽 source 는 manual = «가설 기준 주문» 이라 매매기록 basis 로는 'hyp' 로 옮깁니다
   (매매기록 src 의 manual = 수동·재량과 뜻이 다름).

   확인하는 것
     A. tradeBasisFromSrc() 매핑
     B. loadOrders() 가 주문 source(auto1/manual/custom/이상값)를 보존·정규화
     C. fillOrder() 가 주문 source → basis 로 저장, 물타기 합산은 기존 basis 유지
     D. doOpenPosition() 이 진입 출처에 맞는 basis 를 저장
     E. setTradeSrc() 가 e.basis 를 함께 갱신
     F. syncMergeJournal() 이 최신 srcAt 쪽 basis 를 함께 채택
     G. apps-script-sync.gs — JOURNAL_HEADERS 16열(P1='진입근거'), 새 기록은 P열 유지, 기존 기록은 빈 칸
"""
import json
import re
import sys

import quickjs

HTML = open('index.html', encoding='utf-8').read()
GS = open('scripts/apps-script-sync.gs', encoding='utf-8').read()

results = []


def ok(name, cond, extra=''):
    results.append({'name': name, 'pass': bool(cond), 'extra': str(extra)})


def fn_src(src, name):
    """index.html / .gs 에서 function name(...){ ... } 본문 전체를 뽑습니다 (문자열·주석의 괄호는 건너뜀)."""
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


# ── 구조(계약) 확인 — 저장되는 자리와 표시되는 자리가 실제로 이어져 있는지 ──
LOAD_B = fn_src(HTML, 'loadOrders')
OFS_B = fn_src(HTML, 'orderFillSnapshot')   # 2027-01-02 — fillOrder 가 체결 스냅샷을 이 함수로 만듭니다
FILL_B = fn_src(HTML, 'fillOrder')
OPEN_B = fn_src(HTML, 'doOpenPosition')
SETSRC_B = fn_src(HTML, 'setTradeSrc')
MERGE_B = fn_src(HTML, 'syncMergeJournal')
PARTIAL_B = fn_src(HTML, 'closePositionPartial')
BASIS_B = fn_src(HTML, 'tradeBasisFromSrc')

ok('계약-1 loadOrders 가 source 를 보존한다',
   "source: (o.source === 'auto1' || o.source === 'manual' || o.source === 'custom') ? o.source : ''" in LOAD_B)
ok('계약-2 fillOrder 가 주문 source 를 basis 로 옮긴다',
   "basis: o.source === 'manual' ? 'hyp' : (o.source === 'auto1' ? 'auto1' : (o.source === 'custom' ? 'direct' : ''))" in FILL_B)
ok('계약-3 doOpenPosition 이 tradeBasisFromSrc(srcNow) 를 저장한다', 'basis: tradeBasisFromSrc(srcNow)' in OPEN_B)
ok('계약-4 setTradeSrc 가 e.basis 를 함께 갱신한다', 'e.basis = tradeBasisFromSrc(v)' in SETSRC_B)
ok('계약-5 syncMergeJournal 이 최신 쪽 basis 를 함께 복사한다', 'w.basis = best.basis' in MERGE_B)
ok('계약-6 부분 청산은 JSON 깊은 복사로 basis 를 그대로 유지한다',
   'JSON.parse(JSON.stringify(e))' in PARTIAL_B and '.basis' not in PARTIAL_B)
# 물타기 합산(merged) 갈래는 기존 기록 e 를 그대로 두고 평단만 고침 — basis 를 건드리지 않는다
MERGE_PART = FILL_B[:FILL_B.find('if (!merged){')] if 'if (!merged){' in FILL_B else ''
ok('계약-7 물타기 합산 갈래는 기존 basis 를 건드리지 않는다', MERGE_PART and '.basis' not in MERGE_PART)
ok('계약-8 tradeBasisFromSrc 가 세 근거와 빈 값을 돌려준다',
   "'hyp'" in BASIS_B and "'auto1'" in BASIS_B and "'direct'" in BASIS_B and "''" in BASIS_B)

# ── index.html 동작 확인 (quickjs) ──
PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
const LS = {};
function store(key, val){
  if (val === undefined){ const v = LS[key]; return v === undefined ? null : JSON.parse(v); }
  LS[key] = JSON.stringify(val); return null;
}
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function clamp(v, a, b){ return Math.max(a, Math.min(b, v)); }
function escHtml(s){ return String(s == null ? '' : s); }
const SYMBOLS = [{ id:'BTCUSDT', code:'BTC', dp:1 }, { id:'ETHUSDT', code:'ETH', dp:2 },
                 { id:'SOLUSDT', code:'SOL', dp:2 }, { id:'XRPUSDT', code:'XRP', dp:3 },
                 { id:'DOGEUSDT', code:'DOGE', dp:5 }];
function symOf(id){ return SYMBOLS.find(s => s.id === id) || SYMBOLS[0]; }
function fmtN(n, d){ return isNum(n) ? n.toFixed(d) : '—'; }
function pxOf(v, sym){ return isNum(v) ? fmtN(v, symOf(sym).dp) : '—'; }
function kst(ts, short){ return '12/31 03:00'; }
let __toasts = [], __pos = 0, __ordSaves = 0, __logSaves = 0, __renders = 0;
function toast(t, b){ __toasts.push(String(t) + ' | ' + String(b || '')); }
function marginOf(e){ const v = e ? parseFloat(e.margin) : NaN; return isNum(v) && v > 0 ? Math.round(v * 100) / 100 : NaN; }
const FEE_RATES = { taker: 0.001, maker: 0.0004 };
const BASIS_VER = 2;
const BARS = [{ k:'1h', label:'1H' }];
const FEE_MODE_LABEL = { taker: '시장가 0.10%', maker: '지정가 0.04%' };
function feeModeOf(v){ return v === 'maker' ? 'maker' : 'taker'; }
function feeRateOfMode(m){ return FEE_RATES[feeModeOf(m)] || FEE_RATES.taker; }
function orderNum(v){ const n = parseFloat(v); return isNum(n) ? n : NaN; }
function isOrderTestNoise(o){ return false; }
function orderSideKr(o){ return o.side === 'long' ? '롱' : '숏'; }
function orderTypeKr(o){ return '지정가'; }
function ordRound(v, sym){ const k = Math.pow(10, symOf(sym).dp); return Math.round(v * k) / k; }
function tradeSrcOk(v){ return ['', 'h1', 'h2', 'br', 'auto1', 'manual'].indexOf(String(v)) >= 0; }
const TRADE_SRC_KR = { '': '미지정', h1: '가설 1', h2: '가설 2', br: '가설 3', auto1: '🤖 자동', manual: '수동·재량' };
function rrEntrySnapshot(){ return { ok: true }; }
function entrySnapshot(){ return {}; }
function defaultMargin(){ return 700; }
function calcEntryPlan(){ return null; }
function savePos(){ __pos++; }
function saveOrdersRaw(){ __ordSaves++; }
function saveTradeLog(){ __logSaves++; }
function renderChips(){}
function renderPbarSyms(){}
function renderOrderMini(){}
function renderPosition(){}
function renderJournal(){ __renders++; }
function refreshAutoMargin(){}
const ORDERS_KEY = 'maeyo.orders.v1';
let orderLog = [];
let tradeLog = [];
const state = { sym: 'BTCUSDT', activeSlot: 'h1', planSource: '', pos: {}, bar: '1h' };
"""

DRIVER = r"""
globalThis.__run = function(){
 const out = [];
 const ok = (name, cond, extra) => out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
 try {
  const mkOrder = o => Object.assign({ id:'o', sym:'BTCUSDT', code:'BTC', side:'short', kind:'entry',
    price:100, margin:100, lev:5, stop:110, t1:90, t2:80, feeMode:'maker', at:1, note:'',
    status:'pending', hitAt:0, st:1 }, o || {});

  /* ── A) tradeBasisFromSrc 매핑 ── */
  ok('A-1 h1·h2·br → hyp', tradeBasisFromSrc('h1') === 'hyp' && tradeBasisFromSrc('h2') === 'hyp' && tradeBasisFromSrc('br') === 'hyp',
     [tradeBasisFromSrc('h1'), tradeBasisFromSrc('h2'), tradeBasisFromSrc('br')].join(','));
  ok('A-2 auto1 → auto1', tradeBasisFromSrc('auto1') === 'auto1', tradeBasisFromSrc('auto1'));
  ok('A-3 manual → direct', tradeBasisFromSrc('manual') === 'direct', tradeBasisFromSrc('manual'));
  ok('A-4 미지정·이상값·null → 빈 값',
     tradeBasisFromSrc('') === '' && tradeBasisFromSrc('xyz') === '' && tradeBasisFromSrc(null) === '' && tradeBasisFromSrc(undefined) === '',
     [tradeBasisFromSrc(''), tradeBasisFromSrc('xyz'), tradeBasisFromSrc(null)].join(','));

  /* ── B) loadOrders — 주문 source 보존/정규화 ── */
  store(ORDERS_KEY, [
    mkOrder({ id:'o-auto', source:'auto1', sym:'BTCUSDT', code:'BTC' }),
    mkOrder({ id:'o-man', source:'manual', sym:'ETHUSDT', code:'ETH' }),
    mkOrder({ id:'o-cus', source:'custom', sym:'SOLUSDT', code:'SOL' }),
    mkOrder({ id:'o-bad', source:'weird', sym:'XRPUSDT', code:'XRP' }),
    mkOrder({ id:'o-none', sym:'DOGEUSDT', code:'DOGE' })
  ]);
  loadOrders();
  const byId = id => orderLog.find(o => o.id === id);
  ok('B-1 auto1 보존', byId('o-auto') && byId('o-auto').source === 'auto1', byId('o-auto') && byId('o-auto').source);
  ok('B-2 manual 보존', byId('o-man') && byId('o-man').source === 'manual', byId('o-man') && byId('o-man').source);
  ok('B-3 custom 보존', byId('o-cus') && byId('o-cus').source === 'custom', byId('o-cus') && byId('o-cus').source);
  ok('B-4 이상값·없음 → 빈 문자열', byId('o-bad').source === '' && byId('o-none').source === '',
     [byId('o-bad').source, byId('o-none').source].join(','));
  store(ORDERS_KEY, orderLog);
  loadOrders();
  ok('B-5 저장→재로드 뒤에도 source 유지', byId('o-auto').source === 'auto1' && byId('o-man').source === 'manual' && byId('o-cus').source === 'custom',
     [byId('o-auto').source, byId('o-man').source, byId('o-cus').source].join(','));

  /* ── C) fillOrder — 주문 source → basis ── */
  orderLog = []; tradeLog = []; state.pos = {};
  const cases = [['manual', 'hyp'], ['auto1', 'auto1'], ['custom', 'direct'], ['', '']];
  for (let i = 0; i < cases.length; i++){
    const id = 'fo' + (i + 1), sy = SYMBOLS[i + 1];
    orderLog.push(mkOrder({ id:id, sym: sy.id, code: sy.code, side:'short', source: cases[i][0] }));
    fillOrder(id);
  }
  const recOf = oid => tradeLog.find(e => e.fromOrder === oid);
  ok('C-1 manual 주문(가설 기준) 체결 → basis hyp', recOf('fo1') && recOf('fo1').basis === 'hyp', recOf('fo1') && recOf('fo1').basis);
  ok('C-2 auto1 주문 체결 → basis auto1', recOf('fo2') && recOf('fo2').basis === 'auto1', recOf('fo2') && recOf('fo2').basis);
  ok('C-3 custom 주문(직접 입력) 체결 → basis direct', recOf('fo3') && recOf('fo3').basis === 'direct', recOf('fo3') && recOf('fo3').basis);
  ok('C-4 source 없는 주문 체결 → basis 빈 값', recOf('fo4') && recOf('fo4').basis === '', recOf('fo4') && recOf('fo4').basis);
  ok('C-5 매매기록 src 규칙은 그대로(manual 주문 → 미지정, auto1 → auto1, custom → manual)',
     recOf('fo1').src === '' && recOf('fo2').src === 'auto1' && recOf('fo3').src === 'manual',
     [recOf('fo1').src, recOf('fo2').src, recOf('fo3').src].join(','));
  /* 물타기 합산 — 기존 기록의 basis 유지 */
  tradeLog = [{ id:'hold-eth', sym:'ETHUSDT', code:'ETH', side:'long', lev:5, entry:100, margin:100,
                status:'open', basis:'hyp', src:'h1', srcAt:1, memo:'' }];
  orderLog = [mkOrder({ id:'add-eth', sym:'ETHUSDT', code:'ETH', side:'long', kind:'add', price:90, margin:100, source:'custom' })];
  fillOrder('add-eth');
  ok('C-6 물타기 합산은 기존 기록의 basis 유지', tradeLog.length === 1 && tradeLog[0].id === 'hold-eth' &&
     tradeLog[0].basis === 'hyp' && tradeLog[0].water === 2,
     tradeLog.length + ' / ' + tradeLog[0].basis + ' / water ' + tradeLog[0].water);

  /* ── D) doOpenPosition — 진입 출처 → basis ── */
  tradeLog = []; state.pos = {};
  const plan = { side:'short', entry:100, stop:110, t1:90, t2:80, lev:5, margin:500, feeMode:'taker' };
  state.planSource = 'auto1'; state.activeSlot = 'h1';
  doOpenPosition(plan, 'auto', {}, 500, 1700000000001);
  ok('D-1 자동 1 진입 → src auto1 · basis auto1', tradeLog[0].src === 'auto1' && tradeLog[0].basis === 'auto1',
     tradeLog[0].src + ' / ' + tradeLog[0].basis);
  state.planSource = 'custom'; state.activeSlot = 'h1';
  doOpenPosition(plan, 'custom', {}, 500, 1700000000002);
  ok('D-2 직접 입력 진입 → src manual · basis direct', tradeLog[0].src === 'manual' && tradeLog[0].basis === 'direct',
     tradeLog[0].src + ' / ' + tradeLog[0].basis);
  state.planSource = ''; state.activeSlot = 'h2';
  doOpenPosition(plan, 'hyp', {}, 500, 1700000000003);
  ok('D-3 가설 2 진입 → src h2 · slot h2 · basis hyp',
     tradeLog[0].src === 'h2' && tradeLog[0].slot === 'h2' && tradeLog[0].basis === 'hyp',
     [tradeLog[0].src, tradeLog[0].slot, tradeLog[0].basis].join(' / '));
  state.planSource = ''; state.activeSlot = '';
  doOpenPosition(plan, 'none', {}, 500, 1700000000004);
  ok('D-4 미지정 진입 → src 빈 값 · basis 빈 값', tradeLog[0].src === '' && tradeLog[0].basis === '',
     tradeLog[0].src + ' / ' + tradeLog[0].basis);

  /* ── E) setTradeSrc — 출처를 바꾸면 basis 도 함께 ── */
  tradeLog = [{ id:'t1', sym:'BTCUSDT', code:'BTC', at:1, src:'', slot:'' }];
  setTradeSrc('t1', 'h1');
  ok('E-1 h1 → src h1 · slot h1 · basis hyp', tradeLog[0].src === 'h1' && tradeLog[0].slot === 'h1' && tradeLog[0].basis === 'hyp',
     [tradeLog[0].src, tradeLog[0].slot, tradeLog[0].basis].join(' / '));
  setTradeSrc('t1', 'auto1');
  ok('E-2 auto1 → slot 빈 값 · basis auto1', tradeLog[0].slot === '' && tradeLog[0].basis === 'auto1', tradeLog[0].basis);
  setTradeSrc('t1', 'manual');
  ok('E-3 manual → basis direct', tradeLog[0].src === 'manual' && tradeLog[0].basis === 'direct', tradeLog[0].basis);
  setTradeSrc('t1', 'br');
  ok('E-4 br → slot br · basis hyp', tradeLog[0].slot === 'br' && tradeLog[0].basis === 'hyp', tradeLog[0].basis);
  setTradeSrc('t1', '');
  ok('E-5 미지정 → basis 빈 값', tradeLog[0].src === '' && tradeLog[0].basis === '', JSON.stringify(tradeLog[0].basis));
  const before = JSON.stringify(tradeLog);
  setTradeSrc('t1', 'xyz'); setTradeSrc('nope', 'h1'); setTradeSrc('t1', null);
  ok('E-6 잘못된 값·없는 기록은 아무것도 바꾸지 않음', JSON.stringify(tradeLog) === before, String(tradeLog[0].basis));

  /* ── F) syncMergeJournal — 최신 srcAt 쪽 basis 채택 ── */
  let m = syncMergeJournal(
    [{ id:'m1', status:'open', at:10, src:'h1', srcAt:200, slot:'h1', basis:'hyp' }],
    [{ id:'m1', status:'open', at:10, src:'auto1', srcAt:100, basis:'auto1' }])[0];
  ok('F-1 이 기기가 더 늦게 고름 → src h1 · basis hyp', m.src === 'h1' && m.basis === 'hyp', m.src + ' / ' + m.basis);
  m = syncMergeJournal(
    [{ id:'m2', status:'open', at:10, src:'h1', srcAt:100, slot:'h1', basis:'hyp' }],
    [{ id:'m2', status:'open', at:10, src:'manual', srcAt:300, basis:'direct' }])[0];
  ok('F-2 다른 기기가 더 늦게 고름 → src manual · basis direct', m.src === 'manual' && m.basis === 'direct', m.src + ' / ' + m.basis);
  m = syncMergeJournal(
    [{ id:'m3', status:'open', at:10, src:'auto1', srcAt:300 }],
    [{ id:'m3', status:'open', at:10, src:'h1', srcAt:100, slot:'h1', basis:'hyp' }])[0];
  ok('F-3 최신 쪽에 basis 가 없으면 빈 값으로 맞춤', m.src === 'auto1' && (m.basis === '' || m.basis === undefined),
     m.src + ' / ' + JSON.stringify(m.basis));
  m = syncMergeJournal(
    [{ id:'m4', status:'open', at:10, src:'h1', srcAt:100, slot:'h1', basis:'hyp' }],
    [{ id:'m4', status:'open', at:10, src:'auto1', srcAt:300 }])[0];
  ok('F-4 다른 기기 옛 앱(최신인데 basis 없음) → basis 없음 유지', m.src === 'auto1' && (m.basis === '' || m.basis === undefined),
     m.src + ' / ' + JSON.stringify(m.basis));
  m = syncMergeJournal(
    [{ id:'m5', status:'open', at:10, src:'h1' }],
    [{ id:'m5', status:'open', at:10, src:'h1' }])[0];
  ok('F-5 srcAt 없는 예전 기록 병합은 basis 를 만들지 않음', m.basis === undefined, JSON.stringify(m.basis));
  m = syncMergeJournal(
    [{ id:'m6', status:'closed', at:10, src:'auto1' }],
    [{ id:'m6', status:'open', at:10, src:'auto1' }])[0];
  ok('F-6 기존 기록(basis 없음) 병합 결과도 basis 없음', m.basis === undefined && m.status === 'closed', JSON.stringify(m.basis));

  globalThis.__result = JSON.stringify({ results: out });
  return 1;
 } catch (e){ globalThis.__result = JSON.stringify({ results: out, fatal: String(e && (e.message || e)) + ' || ' + String(e && e.stack) }); }
};
"""

ctx = quickjs.Context()
ctx.eval(PRELUDE)
ctx.eval(BASIS_B)
ctx.eval(fn_src(HTML, 'tradeSrcFromPlan'))
ctx.eval(LOAD_B)
ctx.eval(OFS_B)
ctx.eval(FILL_B)
ctx.eval(OPEN_B)
ctx.eval(SETSRC_B)
ctx.eval(MERGE_B)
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
    print('FATAL:', data['fatal'][:2000])
results.extend(data['results'])

# ── G) apps-script-sync.gs — 가짜 시트에서 P열 «진입근거» 유지 확인 ──
m = re.search(r'const widths = \[([^\]]*)\];', GS)
widths = [int(x) for x in m.group(1).split(',')] if m else []
ok('G-0 widths 배열 16열(진입근거 폭 포함)', len(widths) == 16, len(widths))
ok('G-0b 머리말 v5 변경 안내', '* v5 (2026-12-31 추가)' in GS and '진입근거' in GS)

GS_PRELUDE = re.search(r'PRELUDE = r"""(.*?)"""', open('scripts/test-apps-script-orders.py', encoding='utf-8').read(), re.S).group(1)
GS_DRIVER = r"""
globalThis.__run = function(){
 try {
  const T0 = 1798600000000;
  const old = [
    { id:'old-auto', sym:'BTCUSDT', code:'BTC', side:'short', lev:5, margin:100, entry:60000, stop:61000,
      t1:59000, t2:58000, at:T0-3000, status:'closed', exitReason:'stop', exitAt:T0-2500, exitPrice:61000, roe:-8.3, src:'auto1' },
    { id:'old-h1', sym:'ETHUSDT', code:'ETH', side:'long', lev:5, margin:100, entry:3000, stop:2900,
      t1:3100, t2:3200, at:T0-2000, status:'open', src:'h1', slot:'h1' },
    { id:'old-none', sym:'SOLUSDT', code:'SOL', side:'short', lev:5, margin:100, entry:200, stop:210,
      t1:190, t2:180, at:T0-1000, status:'closed', exitReason:'tp2', exitAt:T0-500, exitPrice:190, roe:25 }
  ];
  const js = SS.insertSheet('_JournalJSON');
  js.data = [['id','json']].concat(old.map(e => [e.id, JSON.stringify(e)]));
  const sy = SS.insertSheet('_Sync');
  sy.data = [['key','value'], ['schema', 2], ['updatedAt', T0], ['asset', JSON.stringify({ initial: 734, withdrawals: [] })]];

  const pById = function(){
    const r = sheetRows('매매기록');
    const mp = {};
    for (let i = 1; i < r.length; i++) mp[String(r[i][14])] = r[i][15];
    return mp;
  };

  /* 1) 기존 기록(32건을 대신한 3건, basis 없음 · src auto1 등) — P열 빈 칸이어야 */
  let res = savePost({ action:'save', journal: old, asset:{ initial:734, withdrawals:[] }, baseUpdatedAt: T0, force: true });
  ok('G-1 기존 기록 저장 ok', res.ok === true, JSON.stringify(res).slice(0, 80));
  let rows = sheetRows('매매기록');
  ok('G-2 매매기록 머리글 16열 · P1 = 진입근거', rows && rows[0].length === 16 && rows[0][15] === '진입근거',
     rows && (rows[0].length + '열 / P1=' + rows[0][15]));
  let P = pById();
  ok('G-3 기존 기록(basis 없음) → P열 빈 칸 유지', P['old-auto'] === '' && P['old-h1'] === '' && P['old-none'] === '',
     JSON.stringify(P));

  /* 2) 새 기록(basis hyp·auto1·direct) + 기존 기록 1건 섞어 저장 */
  const fresh = [
    Object.assign({}, old[0], { id:'new-hyp', basis:'hyp', src:'h1', slot:'h1', at:T0+1000 }),
    Object.assign({}, old[0], { id:'new-auto1', basis:'auto1', src:'auto1', slot:'', at:T0+2000, exitReason:'tp2', exitPrice:59000, roe:16.6 }),
    Object.assign({}, old[1], { id:'new-direct', basis:'direct', src:'manual', slot:'', at:T0+3000 }),
    Object.assign({}, old[2], { id:'old-keep', at:T0-5000 })
  ];
  res = savePost({ action:'save', journal: fresh, asset:{ initial:734, withdrawals:[] }, baseUpdatedAt: Date.now(), force:true });
  P = pById();
  ok('G-4 basis hyp → «가설»', P['new-hyp'] === '가설', P['new-hyp']);
  ok('G-5 basis auto1 → «자동 1»', P['new-auto1'] === '자동 1', P['new-auto1']);
  ok('G-6 basis direct → «직접 입력»', P['new-direct'] === '직접 입력', P['new-direct']);
  ok('G-7 같은 시트의 기존 기록은 빈 칸 유지', P['old-keep'] === '', JSON.stringify([P['old-keep']]));

  /* 3) pull → 그대로 다시 save → renderJournal_ 재실행 — P열 값 유지 */
  const p = pull();
  ok('G-8 pull 응답에 basis 가 실려 옴', p.ok === true &&
     p.journal.find(e => e.id === 'new-hyp').basis === 'hyp' &&
     p.journal.find(e => e.id === 'new-auto1').basis === 'auto1' &&
     p.journal.find(e => e.id === 'new-direct').basis === 'direct', p.count);
  ok('G-9 기존 기록 끼어도 pull 에서 basis 를 새로 만들지 않음',
     p.journal.find(e => e.id === 'old-keep').basis === undefined, '');
  res = savePost({ action:'save', journal: p.journal, asset: p.asset, baseUpdatedAt: Date.now(), force:true });
  P = pById();
  ok('G-10 pull → save → renderJournal_ 재실행 뒤 P열 유지', res.ok === true &&
     P['new-hyp'] === '가설' && P['new-auto1'] === '자동 1' && P['new-direct'] === '직접 입력' &&
     P['old-keep'] === '', JSON.stringify(P));

  /* 4) 라벨·머리말 상수 */
  ok('G-11 entryBasisLabel_ — 모르는 값·빈 값·null 은 빈 칸',
     entryBasisLabel_({ basis:'xyz' }) === '' && entryBasisLabel_({}) === '' && entryBasisLabel_(null) === '' &&
     entryBasisLabel_({ basis:'hyp' }) === '가설' && entryBasisLabel_({ basis:'auto1' }) === '자동 1' &&
     entryBasisLabel_({ basis:'direct' }) === '직접 입력', '');
  ok('G-12 JOURNAL_HEADERS 16열 · 16번째 «진입근거»', JOURNAL_HEADERS.length === 16 && JOURNAL_HEADERS[15] === '진입근거',
     JOURNAL_HEADERS.length + ' / ' + JOURNAL_HEADERS[15]);

  globalThis.__result = JSON.stringify({ results: __out });
  return 1;
 } catch (e){ globalThis.__result = JSON.stringify({ results: __out, fatal: String(e && (e.message || e)) + ' || ' + String(e && e.stack) }); }
};
"""
ctx2 = quickjs.Context()
ctx2.eval(GS_PRELUDE + GS + GS_DRIVER)
ctx2.eval('__run()')
for _ in range(20000):
    if not ctx2.execute_pending_job():
        break
raw2 = ctx2.get('__result')
data2 = json.loads(raw2) if raw2 else None
if data2 is None:
    print('RAW: no GS result')
    sys.exit(1)
if data2.get('fatal'):
    print('FATAL(GS):', data2['fatal'][:2000])
results.extend(data2['results'])

fails = [r for r in results if not r['pass']]
for r in results:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + (('  → ' + r['extra']) if r['extra'] != '' else ''))
print()
print('%d/%d passed' % (len(results) - len(fails), len(results)))
sys.exit(1 if fails else 0)
