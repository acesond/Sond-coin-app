#!/usr/bin/env python3
"""진행 중 포지션 증거금 자동 차감 (가용 자산) — 계산·표시·청산 복원 테스트 (2026-11-29 · 이슈 #36)
   실행: python3 scripts/test-position-margin.py

   · 요청: 코인 포지션에 들어가면 총액에서 증거금을 자동으로 줄여서 보여 줘
   · 확인하는 것
     1) 가용 자산 = 총 자산 − 진행 중 포지션 증거금 (복수 포지션 합산 · 종료 기록 제외 · 음수 방어 · 2자리 반올림)
     2) defaultMargin() · 증거금 비중(%) 슬라이더 · 권장 증거금(2% 리스크)이 모두 가용 자산 기준
     3) 자산현황 카드 — 총 자산 / 묶인 증거금(진행 N건) / 가용 자산을 구분 표기, 잔액 맞추기 기본값=가용
     4) 잔액 맞추기 — 가용 자산을 입력값으로 맞추고 묶인 증거금·실현 손익은 그대로
     5) 익절/손절/수동 전량 청산 — 묶인 증거금이 풀려 가용으로 복원 + 실현 손익 반영
     6) 부분 청산 — 남은 비중만큼만 계속 묶이고, 청산분 손익은 실현에 반영
     7) 초기 금액(initial, 예: 734.48)은 진입·청산 어느 쪽에서도 바뀌지 않음(시트 _JournalJSON 동기화 보존)
"""
import sys, json, quickjs

HTML = open('index.html', encoding='utf-8').read()

def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]

ASSET_MOD = block('/* ---------- 자산현황 (초기 금액', '/* ---------- 새벽 BTC 숏 시드', '자산현황')
RISK_MOD  = block('const RISK_TIERS = {', 'function renderMarginNote(', '권장 증거금')
PCT_MOD   = block('function assetNow(){', '/* 계산기 수수료 줄', '증거금 비중 슬라이더')
CLOSE_MOD = block('function closePositionRecord(id, reason, opt){', '/* 2페이지 렌더 */', '청산 기록')

# 계약(구조) 확인 — 가용 자산을 쓰는 자리가 실제로 이어져 있는지
assert 'const asset = availLiveUsd();' in RISK_MOD, '권장 증거금이 가용 자산(실시간)을 쓰지 않습니다'
assert 'function assetNow(){ const a = availLiveUsd();' in PCT_MOD, '비중 슬라이더가 가용 자산(실시간)을 쓰지 않습니다'
assert 'const a = availLiveUsd();' in HTML[HTML.find('function defaultMargin(){'):HTML.find('function defaultMargin(){') + 200], \
    'defaultMargin 이 가용 자산(실시간)을 쓰지 않습니다'
assert 'function availLiveUsd()' in HTML and 'return availAsset();' in HTML[HTML.find('function availLiveUsd()'):HTML.find('function availLiveUsd()') + 400], \
    '스냅샷이 없을 때 기록 기준(availAsset)으로 돌아가지 않습니다'
assert 'const tied' in HTML[HTML.find('function renderAssetCard(){'):HTML.find('function renderAssetCard(){') + 1200], \
    '자산현황 카드가 묶인 증거금을 계산하지 않습니다'
assert 'const before = availAsset();' in HTML, '잔액 맞추기가 기록 기준 가용 자산 기준이 아닙니다'

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
const LS = {};
function store(key, val){
  if (val === undefined){ const v = LS[key]; return v === undefined ? null : JSON.parse(v); }
  LS[key] = JSON.stringify(val); return null;
}
function isNum(v){ return typeof v === 'number' && isFinite(v); }
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
let __toasts = [];
function toast(t, b){ __toasts.push(String(t) + ' | ' + String(b || '')); }
let __syncSchedules = 0;
function syncSchedule(){ __syncSchedules++; }
let syncApplying = false;
function syncEnabled(){ return true; }
function syncMarkAssetPending(){}
let __renders = 0;
function renderJournal(){ __renders++; }
function refreshAutoMargin(){ __refresh++; }
let __refresh = 0;
function renderPlanner(){ __planner++; }
let __planner = 0;
function savePlanDebounced(){}
globalThis.document = { activeElement: null, querySelectorAll(){ return []; } };
const __els = {};
function El(id){ this.id = id; this.innerHTML = ''; this.textContent = ''; this.value = ''; this.className = ''; this.listeners = {}; this.dataset = {};
  this.style = { props:{}, setProperty(k, v){ this.props[k] = String(v); }, getPropertyValue(k){ return this.props[k] || ''; } };
  const _s = new Set(); this.classList = { add(c){ _s.add(c); }, remove(c){ _s.delete(c); },
    toggle(c, on){ const v = (on === undefined) ? !_s.has(c) : !!on; if (v) _s.add(c); else _s.delete(c); return v; },
    contains(c){ return _s.has(c); } }; }
El.prototype.addEventListener = function(t, f){ (this.listeners[t] = this.listeners[t] || []).push(f); };
['#jAsset','#assKrw','#assFxBadge','#assKrwSub','#assFix','#assInit','#assSave','#assWd','#assWdMemo','#assWdAdd',
 '#fMargin','#fPctRange','#mgPctTxt','#planSaved','#sheetBd'].forEach(s => { __els[s] = new El(s.slice(1)); });
function $(s){ return __els[s] || null; }
function $$(s){ return []; }
function kst(at, short){ return '2026-11-29 15:00'; }
function escHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function krwAmt(v){ return isNum(v) ? 'KRW' + v.toFixed(2) : '—'; }
function fxBadgeTxt(){ return '환율 1,400.0원 · 실시간'; }
function fxBadgeCls(){ return 'ass-fx live'; }
function fxSubLine(a, b, c){ return 'sub'; }
/* 매매기록 · 수수료 */
const FEE_RATES = { taker: 0.001, maker: 0.0004 };
const FEE_MODE_LABEL = { taker: '시장가 0.10%', maker: '지정가 0.04%' };
function feeModeOf(v){ return v === 'maker' ? 'maker' : 'taker'; }
function feeRateOfMode(m){ return FEE_RATES[feeModeOf(m)] || FEE_RATES.taker; }
function storedFeeRate(e){ const r = e ? parseFloat(e.feeRate) : NaN; return isNum(r) && r > 0 && r < 0.01 ? r : null; }
function roundTripFee(e, rate){
  const m = e ? parseFloat(e.margin) : NaN;
  const lev = e ? (parseInt(e.lev, 10) || 5) : 5;
  const r = isNum(rate) ? rate : NaN;
  if (!isNum(m) || m <= 0 || !isNum(r)) return NaN;
  return Math.round(m * lev * r * 100) / 100;
}
function hasFeeRecord(e){
  const r = e ? parseFloat(e.feeRate) : NaN;
  return isNum(r) && r > 0 && r < 0.01;
}
function roeOf(entry, px, side, lev){
  if (!isNum(entry) || !entry || !isNum(px)) return NaN;
  return ((side === 'long' ? px - entry : entry - px) / entry) * 100 * (lev || 5);
}
function roeTxt(v){ return isNum(v) ? (v > 0 ? '+' : '') + v.toFixed(2) + '%' : '—'; }
const SYMBOLS = [{ id:'BTCUSDT', code:'BTC', dp:1 }, { id:'ETHUSDT', code:'ETH', dp:1 }];
function symOf(id){ return SYMBOLS.find(s => s.id === id) || SYMBOLS[0]; }
function pxOf(v, sym){ return isNum(v) ? v.toFixed(1) : '—'; }
function heldTime(){ return '3시간'; }
let __live = 63000;
function livePriceOf(){ return __live; }
const state = { pos: {}, sym: 'BTCUSDT', ana: { nS: 2, nL: 1 }, mw: { nw: null, waves: [] }, marginAuto: false };
function savePos(){}
let __saves = 0;
function saveTradeLog(){ __saves++; }
function renderChips(){}
function renderPbarSyms(){}
function renderPosition(){}
function neowaveHint(){ return { icon: '🌊', title: '참고', text: '참고', level: 'info' }; }
const EXIT_REASON = {
  tp1be: { kr:'1차 익절 · 본절 종료', desc:'절반 익절 후 본절' },
  tp2:   { kr:'2차 익절', desc:'전량 익절' },
  stop:  { kr:'손절', desc:'손절가 도달' },
  manual:{ kr:'수동 청산', desc:'가격·비중 직접 입력' }
};
const EXIT_ORDER = ['tp1be', 'tp2', 'stop', 'manual'];
function exitQuote(e){
  const lev = e.lev || 5;
  const roe = px => roeOf(e.entry, px, e.side, lev);
  const r1 = isNum(e.t1) ? roe(e.t1) : NaN;
  const r2 = isNum(e.t2) ? roe(e.t2) : NaN;
  const cur = livePriceOf(e.sym);
  return {
    tp1be: { px: e.entry, roe: isNum(r1) ? r1 * 0.5 : 0 },
    tp2:   { px: e.t2, roe: (isNum(r1) ? r1 * 0.5 : 0) + (isNum(r2) ? r2 * 0.5 : 0) },
    stop:  { px: e.stop, roe: roe(e.stop) },
    manual:{ px: cur, roe: roe(cur) }
  };
}
function openSheet(){}
function closeSheet(){}
let tradeLog = [];
"""

DRIVER_PRE = r"""
globalThis.__run = function(){
 const out = [];
 const ok = (name, cond, extra) => out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
 const near = (a, b, e) => isNum(a) && Math.abs(a - b) < (e === undefined ? 0.005 : e);
 function resetAsset(){
   assetState.initial = 734.48; assetState.withdrawals = []; assetState.corr = [];
   tradeLog = [{ id:'c1', sym:'BTCUSDT', code:'BTC', side:'short', lev:5, margin:725, feeRate:0.001,
                 entry:60070, status:'closed', exitReason:'tp1be', roe:5.545, pnl:40.2, exitPrice:60070,
                 exitAt:1, at:0 }];
 }
 function openRec(o){
   const base = { id:'op1', sym:'BTCUSDT', code:'BTC', side:'long', lev:5, entry:62000,
     stop:60000, t1:64000, t2:66000, margin:266.5, feeMode:'taker', feeRate:0.001,
     at: 0, status:'open', memo:'', snap:{} };
   return Object.assign(base, o || {});
 }
 const CARD = () => __els['#jAsset'].innerHTML;
"""

DRIVER = r"""
 /* ---------- 1) 가용 자산 계산 ---------- */
 resetAsset();
 ok('1-1 진행 포지션 없을 때 총 자산 = 734.48 + 40.2', near(currentAsset(), 774.68), currentAsset());
 ok('1-2 묶인 증거금 0', tiedMarginUsd() === 0, tiedMarginUsd());
 ok('1-3 가용 = 총 자산', near(availAsset(), 774.68), availAsset());
 ok('1-4 진행 건수 0', openCount() === 0, openCount());

 tradeLog.push(openRec());
 ok('1-5 열린 포지션 266.5묶임', near(tiedMarginUsd(), 266.5), tiedMarginUsd());
 ok('1-6 총 자산은 그대로 (774.68)', near(currentAsset(), 774.68), currentAsset());
 ok('1-7 가용 = 774.68 − 266.5 = 508.18', near(availAsset(), 508.18), availAsset());
 ok('1-8 진행 건수 1', openCount() === 1, openCount());

 tradeLog.push(openRec({ id:'op2', sym:'ETHUSDT', code:'ETH', margin:100.01, entry:1900, stop:1800 }));
 ok('1-9 두 포지션 합산 366.51', near(tiedMarginUsd(), 366.51), tiedMarginUsd());
 ok('1-10 가용 408.17', near(availAsset(), 408.17), availAsset());
 ok('1-11 종료 기록은 묶인 증거금에서 빠짐', tradeLog.filter(e => e.status === 'closed').length === 1 &&
    near(tiedMarginUsd(), 266.5 + 100.01), tiedMarginUsd());

 /* 음수 방어 — 묶인 증거금이 총 자산보다 커도 가용은 0 */
 tradeLog.push(openRec({ id:'op3', sym:'ETHUSDT', code:'ETH', margin:1000, entry:1900 }));
 ok('1-12 가용은 음수로 가지 않는다(0)', availAsset() === 0, availAsset());
 tradeLog = tradeLog.filter(e => e.id !== 'op3');

 /* 2자리 반올림 */
 tradeLog = tradeLog.filter(e => e.status !== 'open');
 tradeLog.push(openRec({ id:'op4', margin:266.555 }));
 ok('1-13 증거금은 2자리로 반올림(266.56)', near(tiedMarginUsd(), 266.56), tiedMarginUsd());
 ok('1-14 가용도 2자리(508.12)', near(availAsset(), 508.12), availAsset());
 tradeLog = tradeLog.filter(e => e.id !== 'op4');
 tradeLog.push(openRec());

 /* 증거금 없는 기록은 묶임으로 세지 않음 */
 tradeLog.push(openRec({ id:'op5', margin:0 }));
 ok('1-15 증거금 없는 진행 기록은 0으로 셈', near(tiedMarginUsd(), 266.5), tiedMarginUsd());
 tradeLog = tradeLog.filter(e => e.id !== 'op5');

 /* ---------- 2) defaultMargin · 비중 슬라이더 · 권장 증거금 ---------- */
 ok('2-1 defaultMargin = 가용 508.18', near(defaultMargin(), 508.18), defaultMargin());
 const closed = tradeLog.filter(e => e.status === 'open');
 tradeLog = tradeLog.filter(e => e.status !== 'open');
 ok('2-2 포지션 없으면 defaultMargin = 총 자산', near(defaultMargin(), 774.68), defaultMargin());
 tradeLog = tradeLog.concat(closed);
 ok('2-3 다시 포지션 있으면 defaultMargin = 가용', near(defaultMargin(), 508.18), defaultMargin());
 const __savedLog = tradeLog;
 tradeLog = __savedLog.map(e => e.status === 'open' ? Object.assign({}, e, { margin: 774.68 }) : e);
 ok('2-4 전액 묶이면 defaultMargin = 0', defaultMargin() === 0, defaultMargin());
 ok('2-5 가용 0 이면 assetNow 는 계산 불가(NaN)', !isNum(assetNow()), assetNow());
 tradeLog = __savedLog;
 ok('2-5b 포지션 복원 뒤 assetNow = 가용', near(assetNow(), 508.18), assetNow());

 ok('2-6 pctOfMargin(가용의 25%) = 25', near(pctOfMargin(127.045), 25, 0.01), pctOfMargin(127.045));
 ok('2-7 비중 50% → 증거금 254.09', (function(){
    __els['#fMargin'].value = '';
    applyMarginPct(50);
    return near(parseFloat(__els['#fMargin'].value), 254.09);
  })(), __els['#fMargin'].value);
 ok('2-8 슬라이더로 고른 값은 수동 고정', state.marginAuto === false, state.marginAuto);
 /* renderPlanner 가 하는 일 — 증거금 → 비중(%) 배지·슬라이더 역산 */
 paintPctSlider(pctOfMargin(parseFloat(__els['#fMargin'].value)));
 ok('2-9 증거금 254.09 → % 배지 50', __els['#mgPctTxt'].innerHTML.indexOf('50') === 0, __els['#mgPctTxt'].innerHTML);
 ok('2-10 증거금 254.09 → 슬라이더 위치 50', __els['#fPctRange'].value === '50', __els['#fPctRange'].value);

 /* 권장 증거금 — 가용 508.18 기준(총 자산 774.68 기준보다 작다) */
 const p = { side:'long', entry:62000, stop:61000, t1:64000, t2:66000, lev:5 };
 const rm = riskMarginFor(p);
 ok('2-11 권장 증거금의 기준 자산은 가용', near(rm.asset, 508.18), rm.asset);
 ok('2-12 리스크 금액 = 가용 × 2%', near(rm.risk, 10.1636), rm.risk);
 ok('2-13 권장 증거금 126 (가용 기준)', rm.margin === 126, rm.margin);
 ok('2-14 총 자산 기준이면 192 — 더 크다', Math.round(774.68 * 0.248) === 192, 774.68 * 0.248);
 const rmWide = riskMarginFor({ side:'long', entry:62000, stop:61999, lev:5 });
 ok('2-15 손절폭이 좁으면 상한(가용 30%)', rmWide.capped === true && rmWide.margin === 152, rmWide.margin);
 ok('2-16 상한 금액 = 가용 × 30%', near(rmWide.margin, Math.round(508.18 * 0.3)), rmWide.margin);

 /* ---------- 3) 자산현황 카드 표시 ---------- */
 renderAssetCard();
 let h = CARD();
 ok('3-1 큰 숫자 라벨 = 가용 자산', h.indexOf('>가용 자산<') >= 0, '');
 ok('3-2 가용 금액 508.18', h.indexOf('508.18') >= 0, '');
 ok('3-3 총 자산 774.68 따로 표기', h.indexOf('총 자산') >= 0 && h.indexOf('774.68') >= 0, '');
 ok('3-4 묶인 증거금 266.50', h.indexOf('묶인 증거금') >= 0 && h.indexOf('266.50') >= 0, '');
 ok('3-5 진행 1건 표기', h.indexOf('진행 1건') >= 0, '');
 ok('3-6 가용 자산 분해 줄', h.indexOf('ass-split') >= 0 && h.indexOf('>가용<') >= 0, '');
 ok('3-7 잔액 맞추기 기본값 = 가용 508.18', h.indexOf('id="assFix"') >= 0 && h.indexOf('value="508.18"') >= 0, '');
 ok('3-8 원화 환산도 가용 기준', h.indexOf('id="assKrw">KRW508.18') >= 0, '');
 ok('3-9 안내문에 청산 시 복원 설명', h.indexOf('가용 자산에서만') >= 0, '');
 ok('3-10 미실현 참고는 그대로 표기', h.indexOf('미실현 참고') >= 0, '');

 tradeLog = tradeLog.filter(e => e.status !== 'open');
 renderAssetCard();
 h = CARD();
 ok('3-11 포지션 없으면 라벨 = 현재 자산', h.indexOf('>현재 자산<') >= 0, '');
 ok('3-12 포지션 없으면 "전액 가용" 안내', h.indexOf('진행 중 포지션 없음 — 전액 가용') >= 0, '');
 ok('3-13 포지션 없으면 묶인 증거금 줄 없음', h.indexOf('묶인 증거금') < 0, '');
 ok('3-14 잔액 맞추기 기본값 = 총 자산', h.indexOf('value="774.68"') >= 0, '');

 /* ---------- 4) 잔액 맞추기 = 가용 자산 기준 ---------- */
 resetAsset();
 tradeLog.push(openRec());
 state.pos = { BTCUSDT: { side:'long', entry:62000, lev:5, logId:'op1', at:0 } };
 const init0 = assetState.initial;
 fixCurrentAsset({ value: '500' });
 ok('4-1 가용 자산이 입력값 500', near(availAsset(), 500), availAsset());
 ok('4-2 묶인 증거금은 그대로 266.5', near(tiedMarginUsd(), 266.5), tiedMarginUsd());
 ok('4-3 총 자산 = 500 + 266.5 = 766.5', near(currentAsset(), 766.5), currentAsset());
 ok('4-4 차액만큼 보정 1건(734.48 → 726.30)', assetState.corr.length === 1 &&
    near(assetState.corr[0].delta, -8.18), JSON.stringify(assetState.corr));
 ok('4-5 초기 금액(initial)은 그대로 — 맞추기는 보정으로만', near(assetState.initial, init0) && near(totalCorrections(), -8.18),
    assetState.initial + ' / ' + totalCorrections());
 ok('4-6 실현 손익은 그대로 40.2', near(realizedPnlUsd(), 40.2), realizedPnlUsd());
 ok('4-7 화면상 초기 금액(시드) 보존 734.48', near(baseAsset(), 734.48), baseAsset());
 ok('4-8 청산하면 500 + 266.5 = 766.5 가 전액 가용', (function(){
    tradeLog = tradeLog.map(e => e.status === 'open' ? Object.assign({}, e, { status:'closed', roe:0, pnl:0, exitPrice:62000, exitAt:2 }) : e);
    return near(availAsset(), 766.5);
  })(), availAsset());

 /* ---------- 5) 종료 시 복원 — 손절 / 2차 익절 / 수동 전량 ---------- */
 resetAsset();
 tradeLog.push(openRec());
 const beforeTotal = currentAsset();
 __live = 63000;
 closePositionRecord('op1', 'stop');
 const st = tradeLog.find(e => e.id === 'op1');
 ok('5-1 손절로 종료됨', st.status === 'closed' && st.exitReason === 'stop', st.status);
 ok('5-2 손절 청산가 = 손절가 60000', st.exitPrice === 60000, st.exitPrice);
 ok('5-3 실현 ROE -16.13%', near(st.roe, -16.129, 0.01), st.roe);
 ok('5-4 순손익 -44.31 (수수료 1.33 차감)', near(st.pnlNet, -44.31), st.pnlNet);
 ok('5-5 묶인 증거금 0 으로 풀림', tiedMarginUsd() === 0, tiedMarginUsd());
 ok('5-6 총 자산 = 774.68 − 44.31 = 730.37', near(currentAsset(), 730.37), currentAsset());
 ok('5-7 가용 = 총 자산 (복원)', near(availAsset(), currentAsset()), availAsset());
 ok('5-8 손실만큼 가용이 줄어듦', availAsset() < beforeTotal, [availAsset(), beforeTotal].join('/'));

 resetAsset();
 tradeLog.push(openRec());
 closePositionRecord('op1', 'tp2');
 const tp = tradeLog.find(e => e.id === 'op1');
 ok('5-9 2차 익절 청산가 = 2차 목표 66000', tp.exitPrice === 66000, tp.exitPrice);
 ok('5-10 익절 뒤 묶임 0 · 가용 = 총 자산', tiedMarginUsd() === 0 && near(availAsset(), currentAsset()), availAsset());
 ok('5-11 익절 이익이 가용에 반영', availAsset() > 774.68, availAsset());

 resetAsset();
 tradeLog.push(openRec());
 closePositionRecord('op1', 'manual', { price: 62000, pct: 100 });
 const mn = tradeLog.find(e => e.id === 'op1');
 ok('5-12 수동 전량 청산 종료', mn.status === 'closed' && mn.exitPrice === 62000, mn.exitReason);
 ok('5-13 본절 청산 뒤 가용 = 총 자산', near(availAsset(), currentAsset()), availAsset());
 ok('5-14 본절 순손익은 수수료만 -1.33', near(mn.pnlNet, -1.33), mn.pnlNet);

 /* ---------- 6) 부분 청산 — 남은 비중만큼만 계속 묶임 ---------- */
 resetAsset();
 tradeLog.push(openRec());
 state.pos = { BTCUSDT: { side:'long', entry:62000, lev:5, logId:'op1', at:0 } };
 closePositionRecord('op1', 'manual', { price: 63000, pct: 50 });
 const left = tradeLog.find(e => e.id === 'op1');
 const part = tradeLog.find(e => e.id !== 'op1' && e.status === 'closed' && e.partialFrom);
 ok('6-1 진행 기록은 계속 진행 중', left.status === 'open', left.status);
 ok('6-2 남은 증거금 133.25 (절반)', near(left.margin, 133.25), left.margin);
 ok('6-3 부분 청산 기록 1건 남음', !!part && near(part.margin, 133.25), part && part.margin);
 ok('6-4 묶인 증거금 = 남은 133.25 만', near(tiedMarginUsd(), 133.25), tiedMarginUsd());
 ok('6-5 청산분 순손익이 실현에 반영(10.08)', near(part.pnlNet, 10.08), part.pnlNet);
 ok('6-6 총 자산 = 734.48 + 40.2 + 10.08', near(currentAsset(), 784.76), currentAsset());
 ok('6-7 가용 = 784.76 − 133.25 = 651.51', near(availAsset(), 651.51), availAsset());
 renderAssetCard();
 ok('6-8 카드에 진행 1건 · 묶인 133.25', CARD().indexOf('진행 1건') >= 0 && CARD().indexOf('133.25') >= 0, '');
 ok('6-9 기존 진행 기록에 부분 청산 내역 1회', Array.isArray(left.partials) && left.partials.length === 1);

 /* 남은 50% 전량 청산 → 전액 복원 */
 closePositionRecord('op1', 'manual', { price: 63000, pct: 100 });
 ok('6-10 남은 포지션 종료 → 묶임 0', tiedMarginUsd() === 0, tiedMarginUsd());
 ok('6-11 최종 가용 = 총 자산 794.84', near(availAsset(), 794.84), availAsset());

 /* ---------- 7) 초기 금액(initial)과 동기화 보존 ---------- */
 resetAsset();
 const initFixed = assetState.initial;
 const corrBefore = assetState.corr.length;
 tradeLog.push(openRec());
 renderAssetCard();
 ok('7-1 진입해도 initial 734.48 그대로', assetState.initial === initFixed, assetState.initial);
 ok('7-2 진입은 보정을 만들지 않는다', assetState.corr.length === corrBefore, assetState.corr.length);
 closePositionRecord('op1', 'manual', { price: 63000, pct: 50 });
 ok('7-3 부분 청산도 initial 그대로', assetState.initial === initFixed, assetState.initial);
 closePositionRecord('op1', 'manual', { price: 63000, pct: 100 });
 ok('7-4 전량 청산도 initial 그대로', assetState.initial === initFixed, assetState.initial);
 ok('7-5 기록의 증거금 필드는 그대로 유지(시트 동기화용)', (function(){
    const e = tradeLog.filter(x => x.status === 'closed').find(x => x.exitReason === 'manual');
    return isNum(marginOf(e));
  })());
 ok('7-6 매매기록 저장이 호출됨', __saves > 0, __saves);
 return out;
};
"""

ctx = quickjs.Context()
ctx.set_memory_limit(256 * 1024 * 1024)
ctx.eval(PRELUDE)
ctx.eval(ASSET_MOD)
ctx.eval(RISK_MOD)
ctx.eval(PCT_MOD)
ctx.eval(CLOSE_MOD)
ctx.eval(DRIVER_PRE + DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
fails = [r for r in res if not r['pass']]
for r in res:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + (('  → ' + r['extra']) if r['extra'] != '' else ''))
print()
print('%d/%d passed' % (len(res) - len(fails), len(res)))
sys.exit(1 if fails else 0)
