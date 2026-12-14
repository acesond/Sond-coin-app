#!/usr/bin/env python3
"""본절청산(전량 청산) 뒤 차트에 «평단» 선이 남던 문제 — 회귀 테스트 (2026-12-14)

   요청(성훈님): "코인웹앱 좀 봐줘 나 본절청산했는데 차트에 아직 평단 나온다"

   확인하는 것
     1) 구조 — wdClearFor 가 있고, 전량 청산(closePositionRecord)·기록 삭제(deleteRecord)·
        다른 기기 동기화(syncApply) 세 길에서 모두 불린다. 부분 청산(closePositionPartial)에는 없다
     2) wdClearFor — 그 종목의 저장값만 지우고(다른 종목은 그대로), 보고 있는 종목이면 상자도 빈칸으로
        다시 그린 뒤 차트·안내줄을 다시 그린다
     3) 전량 청산 — 본절 종료(tp1be)·손절(stop)·2차 익절(tp2)·수동 100% 모두 저장된 물타기 행을 비운다
     4) 부분 청산 — 1차 익절·2차 유지중(tp1hold), 수동 50% 는 계속 보유라 그대로 둔다
     5) 차트 선 — 진행 중 포지션도 없고 물타기 상자도 닫혀 있으면 「물타기·평단」을 그리지 않고,
        ⏳예약 선은 그대로 그린다. 포지션이 있거나 상자를 열어 계획 중이면 예전처럼 그린다
     6) 동기화 — 다른 기기에서 청산된 기록이 오면 이 기기의 포지션·물타기 행도 정리한다
     7) 기록 삭제 — 진행 중이던 기록을 지우면 물타기 행도 정리하고, 종료 기록 삭제는 건드리지 않는다
"""
import sys, json, quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


# 청산 사유 계산·청산 시트
EXIT_MOD = block('/* 청산 — 사유별 실현 ROE */', 'function closePositionRecord(id, reason, opt){', '청산 계산·모달')
# 물타기(추가 진입) 모듈 — wdClearFor·hasOpenFor 포함
WD_MOD = block("const WD_KEY = 'maeyo.waterdown.v1';", '/* 합산 계산', '물타기 모듈')
WD_CALC = block('function wdCalc(pArg){', 'function wdRRCls(', '물타기 합산')
# 차트 선
CHART_POS = block('function chartPos(){', '/* drawChart 는 마우스 move', 'chartPos')
EXTRA = block('function extraChartLevels(){', '/* ========================= 매매기록 (2페이지)', 'extraChartLevels')
# 청산 실행 · 부분 청산 · 1차 익절
CLOSE_MOD = block('function closePositionRecord(id, reason, opt){', '/* 2페이지 렌더 */', '청산 기록')
# 기록 삭제
DEL_MOD = block('function deleteRecord(id){', 'function bindJournal(){', 'deleteRecord')
# 동기화 합치기 · 반영
MERGE_MOD = block('function syncMergeJournal(local, remote){', '/* ---------- 아직 못 올린 자산 수정', 'syncMergeJournal')
SYNC_MOD = block('function syncApply(data){', 'function syncPushBodyOk(res){', 'syncApply')

# ---- 구조(계약) 확인 — 고친 자리가 실제로 그 자리에 있는지 ----
assert 'function wdClearFor(symArg){' in WD_MOD, 'wdClearFor 가 물타기 모듈에 없습니다'
assert 'function hasOpenFor(sym){' in WD_MOD, 'hasOpenFor 가 없습니다'
assert 'function wdClearIfClosed(sym){' in WD_MOD, 'wdClearIfClosed 가 없습니다'
assert 'function wdSyncClosed(openBefore){' in WD_MOD, 'wdSyncClosed 가 없습니다'
assert 'wd.rows = [{ price:\'\', margin:\'\' }];' in WD_MOD, 'wdClearFor 가 물타기 행을 비우지 않습니다'
assert "store(WD_KEY, all)" in WD_MOD, 'wdClearFor 가 저장값을 지우지 않습니다'
for call in ('wdRenderRows()', 'wdPaint()', 'drawChart()', 'updateChartHint()'):
    assert call in WD_MOD, 'wdClearFor 가 ' + call + ' 를 부르지 않습니다'
assert 'if (wd.open || chartPos()){' in EXTRA, 'extraChartLevels 가 포지션·상자 열림을 보지 않습니다'
assert "pendingOrders(state.sym).forEach" in EXTRA, '⏳예약 선이 사라졌습니다'
assert "if (typeof wdClearIfClosed === 'function') wdClearIfClosed(e.sym);" in CLOSE_MOD, '전량 청산이 물타기 행을 비우지 않습니다'
PARTIAL_MOD = block('function closePositionPartial(e, px, pct, reason){', 'function closePositionTp1Hold(e){', '부분 청산')
assert 'wdClearFor' not in PARTIAL_MOD, '부분 청산(closePositionPartial)은 물타기 행을 지우지 않습니다'
assert "if (e.status === 'open' && typeof wdClearIfClosed === 'function') wdClearIfClosed(e.sym);" in DEL_MOD, '기록 삭제가 물타기 행을 정리하지 않습니다'
assert 'wdSyncClosed(openBefore)' in SYNC_MOD, '동기화로 닫힌 기록의 물타기 행을 정리하지 않습니다'

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
Number.prototype.toLocaleString = function(){ return String(this); };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
/* ---- localStorage 흉내 (물타기 저장값 확인용) ---- */
const __ls = {};
globalThis.localStorage = {
  getItem(k){ return Object.prototype.hasOwnProperty.call(__ls, k) ? __ls[k] : null; },
  setItem(k, v){ __ls[k] = String(v); },
  removeItem(k){ delete __ls[k]; }
};
function store(key, val){
  if (val === undefined){ const v = localStorage.getItem(key); return v ? JSON.parse(v) : null; }
  localStorage.setItem(key, JSON.stringify(val));
  return null;
}
const SYMBOLS = [
  { id:'BTCUSDT', code:'BTC', dp:1 },
  { id:'ETHUSDT', code:'ETH', dp:2 },
  { id:'DOGEUSDT', code:'DOGE', dp:5 }
];
function symOf(id){ return SYMBOLS.find(s => s.id === id) || SYMBOLS[0]; }
function fmtN(n, d){
  if (!isNum(n)) return '—';
  const s = Math.abs(n).toFixed(d);
  const p = s.split('.');
  p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return (n < 0 ? '-' : '') + p.join('.');
}
function pxOf(v, sym){ return isNum(v) ? fmtN(v, symOf(sym).dp) : '—'; }
function fmtPx(v){ return pxOf(v, state.sym); }
function dp(){ return symOf(state.sym).dp; }
function escHtml(s){
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
function roeOf(entry, px, side, lev){
  if (!isNum(entry) || !entry || !isNum(px)) return NaN;
  return ((side === 'long' ? px - entry : entry - px) / entry) * 100 * (lev || 5);
}
function roeTxt(v){ return isNum(v) ? (v > 0 ? '+' : '') + v.toFixed(2) + '%' : '—'; }
function heldTime(){ return '3시간'; }
function kst(){ return '12/14 12:34'; }
const FEE_RATES = { taker: 0.001, maker: 0.0004 };
const FEE_MODE_LABEL = { taker: '시장가 0.10%', maker: '지정가 0.04%' };
function feeModeOf(v){ return v === 'maker' ? 'maker' : 'taker'; }
function feeRateOfMode(m){ return FEE_RATES[feeModeOf(m)] || FEE_RATES.taker; }
function storedFeeRate(e){
  const r = e ? parseFloat(e.feeRate) : NaN;
  return isNum(r) && r > 0 && r < 0.01 ? r : null;
}
function roundTripFee(e, rate){
  const m = e ? parseFloat(e.margin) : NaN;
  const lev = e ? (parseInt(e.lev, 10) || 5) : 5;
  const r = isNum(rate) ? rate : NaN;
  if (!isNum(m) || m <= 0 || !isNum(r)) return NaN;
  return Math.round(m * lev * r * 100) / 100;
}
function marginOf(e){ return e && isNum(parseFloat(e.margin)) && parseFloat(e.margin) > 0 ? Math.round(parseFloat(e.margin) * 100) / 100 : NaN; }
const assetState = { initial: 730, withdrawals: [], corr: [] };
function guessMarginFor(e){ return isNum(marginOf(e)) ? marginOf(e) : NaN; }
function ensureMargin(e){ const m = marginOf(e); return isNum(m) ? m : NaN; }
const EXIT_REASON = {
  tp1hold:{ kr:'1차 익절 · 2차 유지중', desc:'절반(50%)은 1차 목표에서 익절 확정, 남은 절반은 계속 보유' },
  tp1be:  { kr:'1차 익절 · 본절 종료', desc:'절반은 1차 목표에서 익절, 남은 절반은 본절(진입가)에 정리' },
  tp2:    { kr:'2차 익절', desc:'1차 50% 익절 후 2차 목표에서 나머지 50% 정리' },
  stop:   { kr:'손절', desc:'손절가에서 전량 정리(물타기 없음)' },
  manual: { kr:'수동 청산', desc:'청산 가격·비중(%)을 직접 넣어 부분·전액 청산' }
};
const EXIT_ORDER = ['tp1hold', 'tp1be', 'tp2', 'stop', 'manual'];
function mc2(v){ return Math.round(v * 100) / 100; }
function mcPctTxt(v){
  const n = Math.round((parseFloat(v) || 0) * 10) / 10;
  return n === Math.round(n) ? String(Math.round(n)) : n.toFixed(1);
}
function qtyTxt(v){ return isNum(v) ? String(v) : '—'; }
function mcSigned(v, d){ return isNum(v) ? (v > 0 ? '+' : '') + v.toFixed(d === undefined ? 2 : d) : '—'; }
const state = { pos: {}, sym: 'BTCUSDT', candles: [] };
const LOG_KEY = 'maeyo.tradeLog.v1';
const POS_KEY = 'maeyo.pos.v1';
const ASSET_KEY = 'maeyo.asset.v1';
const SYNC_TS_KEY = 'maeyo.syncTs.v1';
const ORD_SYNC_TS_KEY = 'maeyo.ordSyncTs.v1';
function savePos(){}
let __live = 63000;
function livePriceOf(){ return __live; }
let tradeLog = [];
let __saves = 0;
function saveTradeLog(){ __saves++; }
function posOf(sym){ return state.pos && state.pos[sym]; }
let __toasts = [];
function toast(t, b){ __toasts.push(String(t) + ' | ' + String(b || '')); }
function renderChips(){}
function renderPbarSyms(){}
function renderPosition(){}
function renderJournal(){}
function refreshAutoMargin(){}
/* ---- 차트·물타기 상자 흉내 — «몇 번 다시 그렸는지» 만 셉니다 ---- */
let __draw = 0, __hint = 0, __render = 0, __paint = 0;
function drawChart(){ __draw++; }
function updateChartHint(){ __hint++; }
function wdRenderRows(){ __render++; }
function wdPaint(){ __paint++; }
/* ---- 입력 폼·예약주문·동기화 흉내 ---- */
function readPlanForm(){ return { side:'long', lev:5, entry:62000, stop:60000, t1:64000, t2:66000, margin:100 }; }
function calcEntryPlan(){ return readPlanForm(); }
function riskMarginFor(){ return { margin: 100 }; }
function defaultMargin(){ return 100; }
let __orders = [];
function pendingOrders(sym){ return __orders.filter(o => o.status === 'pending' && (!sym || o.sym === sym)); }
let syncApplying = false;
function syncDelIds(){ return new Set(); }
function syncSeenIds(){ return __seen; }
let __seen = new Set();
function markDeletedIds(){}
function rememberSeedDeleted(){}
function syncRememberSeen(){}
function isPurgeTestRecord(){ return false; }
function healTradeMargins(){ return false; }
function syncPendingAsset(){ return null; }
function reconcileAssetFrozen(){}
function updateJournalBadges(){}
function renderOrderMini(){}
function renderOrders(){}
function syncOrdersLocal(){ return []; }
function syncCleanOrder(o){ return o; }
function syncMergeOrders(a){ return a || []; }
/* ---- 시트 DOM 흉내 ---- */
const __els = {};
let __sheetHtml = '';
function openSheet(html){ __sheetHtml = html; }
function closeSheet(){ __sheetHtml = ''; }
function $(s){
  if (!__els[s]) __els[s] = { addEventListener(){}, onclick:null, dataset:{}, value:'', classList:{ toggle(){}, add(){}, remove(){} }, setAttribute(){}, closest(){ return null; } };
  return __els[s];
}
function $$(){ return []; }
"""

DRIVER = r"""
globalThis.__run = function(){
 const out = [];
 const ok = (name, cond, extra) => out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
 const WD_KEY = 'maeyo.waterdown.v1';
 const wdStore = () => store(WD_KEY) || {};
 const wdRows = sym => (wdStore()[sym] || []);

 function rec(o){
  const base = { id:'op1', sym:'BTCUSDT', code:'BTC', side:'long', lev:5, entry:62000,
    stop:60000, t1:64000, t2:66000, margin:730, feeMode:'taker', feeRate:0.001,
    at: Date.now() - 3600000, status:'open', memo:'', snap:{ price:62000 } };
  return Object.assign(base, o || {});
 }
 function reset(e){
  const r = e || rec();
  tradeLog = [ r ];
  state.pos = r.status === 'open'
    ? { [r.sym]: { side:r.side, entry:r.entry, stop:r.stop, t1:r.t1, t2:r.t2, lev:r.lev, at:r.at, half:false, logId:r.id } }
    : {};
  state.sym = r.sym;
  wd.sym = r.sym; wd.open = false; wd.rows = [{ price:'', margin:'' }];
  store(WD_KEY, {});
  store(WD_KEY, { BTCUSDT: [{ price:60000, margin:100 }], ETHUSDT: [{ price:3000, margin:50 }] });
  __orders = [];
  __toasts = []; __saves = 0; __live = 63000;
  __draw = 0; __hint = 0; __render = 0; __paint = 0;
  __seen = new Set([String(r.id)]);
 }

 /* ---- 1) wdClearFor — 그 종목만 지우고 화면을 다시 그린다 ---- */
 reset();
 wd.sym = 'BTCUSDT'; wd.open = false; wd.rows = [{ price:60000, margin:100 }];
 const had1 = wdClearFor('BTCUSDT');
 ok('1-1 저장값에서 지운 종목만 빠진다', had1 === true && !wdRows('BTCUSDT').length && wdRows('ETHUSDT').length === 1,
    JSON.stringify(wdStore()));
 ok('1-2 다른 종목(ETH) 값은 그대로', wdRows('ETHUSDT')[0].price === 3000, JSON.stringify(wdRows('ETHUSDT')));
 ok('1-3 보고 있는 종목이면 물타기 행을 빈칸 한 줄로', wd.rows.length === 1 && wd.rows[0].price === '' && wd.rows[0].margin === '',
    JSON.stringify(wd.rows));
 ok('1-4 상자·차트·안내줄을 다시 그린다', __render === 1 && __paint === 1 && __draw === 1 && __hint === 1,
    [__render, __paint, __draw, __hint].join('/'));
 const had2 = wdClearFor('BTCUSDT');
 ok('1-5 이미 비어 있으면 지울 게 없다(중복 호출 안전)', had2 === false, had2);

 /* 다른 종목을 지우면 지금 보는 종목의 입력값은 건드리지 않는다 */
 reset();
 wd.sym = 'BTCUSDT'; wd.rows = [{ price:61000, margin:200 }];
 const had3 = wdClearFor('ETHUSDT');
 ok('1-6 다른 종목 정리 — 저장값만 지운다', had3 === true && !wdRows('ETHUSDT').length, JSON.stringify(wdStore()));
 ok('1-7 다른 종목 정리 — 입력 중인 행은 그대로', wd.rows[0].price === 61000 && wd.rows[0].margin === 200,
    JSON.stringify(wd.rows));
 ok('1-8 다른 종목 정리 — 차트는 다시 그린다', __draw === 1 && __hint === 1 && __render === 0, [__render, __draw, __hint].join('/'));

 /* ---- 2) 전량 청산 — 네 가지 사유 모두 저장된 물타기 행을 비운다 ---- */
 [['tp1be', {}], ['stop', {}], ['tp2', {}], ['manual', { price:63000, pct:100 }]].forEach((c, i) => {
   const key = c[0], opt = c[1];
   reset(rec({ tp1Hit: key === 'tp2' || key === 'tp1be' }));
   wd.sym = 'BTCUSDT'; wd.rows = [{ price:60000, margin:100 }];
   closePositionRecord('op1', key, opt);
   const gone = tradeLog.find(x => x.id === 'op1');
   ok('2-' + (i + 1) + ' ' + key + ' — 기록은 종료', gone.status === 'closed' && gone.exitReason === key, gone.exitReason);
   ok('2-' + (i + 1) + 'a ' + key + ' — 저장된 물타기 행이 사라진다', !wdRows('BTCUSDT').length, JSON.stringify(wdStore()));
   ok('2-' + (i + 1) + 'b ' + key + ' — 물타기 상자도 빈칸', wd.rows[0].price === '' && wd.rows[0].margin === '', JSON.stringify(wd.rows));
   ok('2-' + (i + 1) + 'c ' + key + ' — 차트를 다시 그린다', __draw >= 1 && __hint >= 1, [__draw, __hint].join('/'));
 });

 /* ---- 3) 부분 청산은 계속 보유 — 그대로 둔다 ---- */
 reset();
 wd.sym = 'BTCUSDT'; wd.rows = [{ price:60000, margin:100 }];
 closePositionRecord('op1', 'tp1hold');
 ok('3-1 1차 익절·2차 유지중 — 진행 기록 유지', tradeLog.find(x => x.id === 'op1').status === 'open');
 ok('3-2 1차 익절·2차 유지중 — 물타기 행 그대로', wdRows('BTCUSDT').length === 1 && wdRows('BTCUSDT')[0].price === 60000,
    JSON.stringify(wdStore()));
 ok('3-3 1차 익절·2차 유지중 — 상자도 그대로', wd.rows[0].price === 60000, JSON.stringify(wd.rows));
 reset();
 wd.sym = 'BTCUSDT'; wd.rows = [{ price:60000, margin:100 }];
 closePositionRecord('op1', 'manual', { price:63000, pct:50 });
 ok('3-4 수동 50% — 진행 기록 유지', tradeLog.find(x => x.id === 'op1').status === 'open');
 ok('3-5 수동 50% — 물타기 행 그대로', wdRows('BTCUSDT').length === 1, JSON.stringify(wdStore()));

 /* ---- 4) 차트 선 — 포지션도 없고 상자도 닫혀 있으면 안 그린다 ---- */
 reset(rec({ status:'closed', exitReason:'tp1be', exitPrice:62000 }));
 store(WD_KEY, { BTCUSDT: [{ price:60500, margin:100 }] });
 wd.sym = 'BTCUSDT'; wd.open = false; wd.rows = [{ price:60500, margin:100 }];
 state.candles = [{ o:61000, h:61500, l:60800, c:61000 }];
 __orders = [{ id:'o1', status:'pending', sym:'BTCUSDT', price:60800, side:'long' }];
 let lv = extraChartLevels();
 ok('4-1 청산 뒤 — 평단 선이 없다', !lv.some(l => l.tag === '평단'), JSON.stringify(lv));
 ok('4-2 청산 뒤 — 물타기 선이 없다', !lv.some(l => String(l.tag).indexOf('물타기') === 0), JSON.stringify(lv));
 ok('4-3 청산 뒤 — ⏳예약 선은 그대로', lv.some(l => l.tag === '⏳예약'), JSON.stringify(lv));

 state.pos = { BTCUSDT: { side:'long', entry:62000, stop:60000, t1:64000, t2:66000, lev:5, at:Date.now(), logId:'op1' } };
 lv = extraChartLevels();
 ok('4-4 포지션이 있으면 다시 평단 선', lv.some(l => l.tag === '평단' && l.col === '#c084fc'), JSON.stringify(lv));
 ok('4-5 포지션이 있으면 물타기 선', lv.some(l => l.tag === '물타기1' && l.col === '#f59e0b'), JSON.stringify(lv));

 state.pos = {};
 wd.open = true;
 lv = extraChartLevels();
 ok('4-6 상자를 열어 계획 중이면 그린다', lv.some(l => l.tag === '평단'), JSON.stringify(lv));
 wd.open = false;
 wd.rows = [{ price:'', margin:'' }];
 store(WD_KEY, {});
 lv = extraChartLevels();
 ok('4-7 입력을 비우면 평단 선도 없다', !lv.some(l => l.tag === '평단'), JSON.stringify(lv));

 /* 진행 중 기록만 있어도(state.pos 비어 있음) 포지션으로 본다 */
 reset();
 delete state.pos.BTCUSDT;
 wd.sym = 'BTCUSDT'; wd.rows = [{ price:60500, margin:100 }];
 store(WD_KEY, { BTCUSDT: [{ price:60500, margin:100 }] });
 state.candles = [{ o:61000, h:61500, l:60800, c:61000 }];
 __orders = [];
 lv = extraChartLevels();
 ok('4-8 매매기록의 진행 기록도 포지션으로 인정', lv.some(l => l.tag === '평단'), JSON.stringify(lv));

 /* ---- 5) 동기화 — 다른 기기에서 청산된 기록 ---- */
 reset();
 wd.sym = 'BTCUSDT'; wd.rows = [{ price:60500, margin:100 }];
 store(WD_KEY, { BTCUSDT: [{ price:60500, margin:100 }] });
 __seen = new Set(['op1']);
 syncApply({ journal: [ rec({ status:'closed', exitReason:'tp1be', exitPrice:62000, exitAt: Date.now(), roe:0 }) ] });
 ok('5-1 동기화로 종료된 기록은 종료로 남는다', tradeLog.find(x => x.id === 'op1').status === 'closed');
 ok('5-2 동기화 뒤 이 기기 포지션 정리', !state.pos.BTCUSDT);
 ok('5-3 동기화 뒤 저장된 물타기 행 정리', !wdRows('BTCUSDT').length, JSON.stringify(wdStore()));
 ok('5-4 동기화 뒤 차트 다시 그리기', __draw >= 1 && __hint >= 1, [__draw, __hint].join('/'));

 /* 아직 진행 중인 기록이 오면(다른 기기가 계획만 저장) 건드리지 않는다 */
 reset();
 wd.sym = 'BTCUSDT'; wd.rows = [{ price:60500, margin:100 }];
 store(WD_KEY, { BTCUSDT: [{ price:60500, margin:100 }] });
 __seen = new Set(['op1']);
 syncApply({ journal: [ rec({ status:'open', margin:730 }) ] });
 ok('5-5 진행 중 기록 동기화는 물타기 행을 건드리지 않는다', wdRows('BTCUSDT').length === 1, JSON.stringify(wdStore()));

 /* ---- 6) 기록 삭제 ---- */
 reset();
 wd.sym = 'BTCUSDT'; wd.rows = [{ price:60500, margin:100 }];
 deleteRecord('op1');
 ok('6-1 진행 기록 삭제 — 포지션도 사라진다', !state.pos.BTCUSDT && tradeLog.length === 0, tradeLog.length);
 ok('6-2 진행 기록 삭제 — 물타기 행도 정리', !wdRows('BTCUSDT').length, JSON.stringify(wdStore()));
 reset(rec({ status:'closed', exitReason:'tp1be', exitPrice:62000 }));
 wd.sym = 'BTCUSDT'; wd.rows = [{ price:60500, margin:100 }];
 store(WD_KEY, { BTCUSDT: [{ price:60500, margin:100 }] });
 deleteRecord('op1');
 ok('6-3 종료 기록 삭제 — 물타기 행은 건드리지 않는다', wdRows('BTCUSDT').length === 1, JSON.stringify(wdStore()));

 /* ---- 7) 한 종목에 진행 기록이 둘이면 지우지 않는다 ---- */
 reset();
 tradeLog.push(rec({ id:'op2' }));
 wd.sym = 'BTCUSDT'; wd.rows = [{ price:60500, margin:100 }];
 store(WD_KEY, { BTCUSDT: [{ price:60500, margin:100 }] });
 closePositionRecord('op1', 'tp1be');
 ok('7-1 다른 진행 기록이 남았으면 물타기 행 유지', wdRows('BTCUSDT').length === 1, JSON.stringify(wdStore()));
 ok('7-2 그 기록이 아직 진행 중', tradeLog.find(x => x.id === 'op2').status === 'open');

 return out;
};
"""

ctx = quickjs.Context()
for src in (PRELUDE, EXIT_MOD, WD_MOD, WD_CALC, CHART_POS, EXTRA, CLOSE_MOD, DEL_MOD, MERGE_MOD, SYNC_MOD, DRIVER):
    ctx.eval(src)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
fails = [r for r in res if not r['pass']]
for r in res:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print()
print('%d/%d passed' % (len(res) - len(fails), len(res)))
sys.exit(1 if fails else 0)
