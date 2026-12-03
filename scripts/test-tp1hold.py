#!/usr/bin/env python3
"""「1차 익절 · 2차 유지중」(tp1hold) 청산 사유 테스트 — 2026-12-03
   실행: python3 scripts/test-tp1hold.py

   요청: "청산기록에 1차익절 2차 유지중 넣어줘"

   확인하는 것
     1) EXIT_REASON·EXIT_ORDER — '1차 익절 · 2차 유지중' 이 청산 시트 맨 위에 있다
     2) exitOrderFor — 1차 목표가 있는 진행 기록에만, 1차 익절을 이미 기록하면 사라진다
     3) exitQuote — tp1hold = 1차 목표가 / 1차 ROE(절반 증거금 기준), 1차 익절 후에는
        tp2 = 2차 ROE만(가중 없음) · tp1be = 0% · 손절 = 본절(진입가)
     4) 청산 시트 — 새 사유 행의 가격 라벨·순손익이 「절반」 기준으로 계산된다
     5) 실행 — closePositionRecord('tp1hold') → 종료 기록 1건(50% 실현) + 진행 기록 유지
        (증거금 절반 · tp1Hit/tp1At · partials), 포지션 카드 half
     6) 두 번 기록 금지 · 1차 목표 없음 방어
     7) 이어서 2차 익절 — 남은 50%만 실현(가중 없음), 합계 = 전량 익절과 같은 손익
     8) 자산 정합 — 실현 순손익 합계·묶인 증거금(절반)이 맞는다
     9) 매매기록 카드 — 배지 `1차 익절` / `2차 유지중`, 사유 줄 `1차 익절 · 2차 유지중`
    10) 숏 대칭 · 동기화(marginAt 우선)
"""
import sys, json, quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


# 청산 사유 표기·계산·청산 시트
EXIT_MOD = block('/* 청산 — 사유별 실현 ROE */', 'function closePositionRecord(id, reason, opt){', '청산 계산·모달')
# 청산 실행 · 부분 청산 · 1차 익절 기록
CLOSE_MOD = block('function closePositionRecord(id, reason, opt){', '/* 2페이지 렌더 */', '청산 기록')
# 매매기록 카드
JCARD_MOD = block('function jCard(e){', 'function jMoneyHtml(e, roe){', 'jCard')
# 동기화 합치기(진행 기록 marginAt 우선 규칙)
MERGE_MOD = block('function syncMergeJournal(local, remote){', 'function syncApply(data){', 'syncMergeJournal')

# --- 구조(계약) 확인 — 화면이 실제로 새 사유를 쓰는지 ---
assert "tp1hold:{ kr:'1차 익절 · 2차 유지중'" in HTML, 'EXIT_REASON 에 tp1hold 가 없습니다'
assert "const EXIT_ORDER = ['tp1hold', 'tp1be', 'tp2', 'stop', 'manual'];" in HTML, 'EXIT_ORDER 맨 위에 tp1hold 가 없습니다'
assert "exitOrderFor(e).map(row)" in EXIT_MOD, '청산 시트가 exitOrderFor 를 쓰지 않습니다'
assert "if (reason === 'tp1hold'){ closePositionTp1Hold(e); return; }" in CLOSE_MOD, 'closePositionRecord 가 tp1hold 를 분기하지 않습니다'
assert "closePositionPartial(e, e.t1, 50, 'tp1hold')" in CLOSE_MOD, '1차 익절이 1차 목표·50%로 기록되지 않습니다'
assert 'e.tp1Hit = true;' in CLOSE_MOD and 'e.tp1At = rec.exitAt;' in CLOSE_MOD, '진행 기록에 1차 익절 표시가 없습니다'
assert "tp1Hold ? '1차 익절'" in JCARD_MOD, '카드 배지에 1차 익절 표기가 없습니다'
assert "e.tp1Hit === true ? '1차 익절 완료 · 2차 유지중'" in JCARD_MOD, '진행 카드에 2차 유지중 문구가 없습니다'

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
Number.prototype.toLocaleString = function(){ return String(this); };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const SYMBOLS = [
  { id:'BTCUSDT', code:'BTC', dp:1 },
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
function kst(){ return '12/03 21:20'; }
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
const state = { pos: {}, sym: 'BTCUSDT' };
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
/* ---------- 시트 DOM 흉내 ---------- */
const __els = {};
let __sheetHtml = '';
function openSheet(html){ __sheetHtml = html; }
function closeSheet(){ __sheetHtml = ''; }
function $(s){ return __els[s] || { addEventListener(){}, onclick:null, dataset:{}, value:'' }; }
function $$(){ return []; }
/* jCard 가 부르는 다른 카드 조각 — 이 테스트는 배지·사유 줄만 봅니다 */
function jEtaRowHtml(){ return ''; }
function jMoneyHtml(){ return ''; }
function jSnapHtml(){ return ''; }
function tradeSrcHtml(){ return ''; }
function lossBoxHtml(){ return ''; }
function isLossRecord(){ return false; }
"""

DRIVER = r"""
globalThis.__run = function(){
 const out = [];
 const ok = (name, cond, extra) => out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });

 function rec(o){
  const base = { id:'op1', sym:'BTCUSDT', code:'BTC', side:'long', lev:5, entry:62000,
    stop:60000, t1:64000, t2:66000, margin:730, feeMode:'taker', feeRate:0.001,
    at: Date.now() - 3600000, status:'open', memo:'', snap:{ price:62000 } };
  return Object.assign(base, o || {});
 }
 function reset(e){
  tradeLog = [ e || rec() ];
  state.pos = { BTCUSDT: { side:(e || rec()).side, entry:(e || rec()).entry, stop:(e || rec()).stop,
    t1:(e || rec()).t1, t2:(e || rec()).t2, lev:5, at:(e || rec()).at, half:false, logId:'op1' } };
  __toasts = []; __saves = 0; __live = 63000;
 }

 /* ---- 1) 사유 정의 ---- */
 ok('1-1 EXIT_REASON.tp1hold = «1차 익절 · 2차 유지중»', EXIT_REASON.tp1hold.kr === '1차 익절 · 2차 유지중');
 ok('1-2 청산 시트 맨 위 사유가 tp1hold', EXIT_ORDER[0] === 'tp1hold');
 ok('1-3 문구에 «50%»·«계속 보유»', /50%/.test(EXIT_REASON.tp1hold.desc) && /보유/.test(EXIT_REASON.tp1hold.desc));

 /* ---- 2) 사유 노출 조건 ---- */
 ok('2-1 1차 목표 있는 진행 기록 → tp1hold 노출', exitOrderFor(rec()).indexOf('tp1hold') === 0);
 ok('2-2 이미 1차 익절 → tp1hold 없음', exitOrderFor(rec({ tp1Hit:true })).indexOf('tp1hold') < 0);
 ok('2-3 종료 기록 → tp1hold 없음', exitOrderFor(rec({ status:'closed' })).indexOf('tp1hold') < 0);
 ok('2-4 1차 목표 없음 → tp1hold 없음', exitOrderFor(rec({ t1:NaN })).indexOf('tp1hold') < 0);
 ok('2-5 나머지 사유는 그대로', exitOrderFor(rec()).join(',') === 'tp1hold,tp1be,tp2,stop,manual');

 /* ---- 3) 계산 ---- */
 const q = exitQuote(rec());
 ok('3-1 tp1hold 청산가 = 1차 목표 64,000', q.tp1hold.px === 64000, q.tp1hold.px);
 ok('3-2 tp1hold ROE = 1차 ROE 16.13% (절반 증거금 기준)', Math.abs(q.tp1hold.roe - 16.1290) < 0.001, q.tp1hold.roe);
 ok('3-3 손절선은 기록의 손절가 그대로(아직 1차 전)', q.stop.px === 60000, q.stop.px);
 const qD = exitQuote(rec({ tp1Hit:true }));
 ok('3-4 1차 익절 후 tp2 = 2차 ROE 32.26%만 (가중 없음)', Math.abs(qD.tp2.roe - 32.2581) < 0.001, qD.tp2.roe);
 ok('3-5 1차 익절 후 tp1be = 0%', qD.tp1be.roe === 0, qD.tp1be.roe);
 ok('3-6 1차 익절 후 손절 = 본절(진입가) 62,000 · 0%', qD.stop.px === 62000 && qD.stop.roe === 0, [qD.stop.px, qD.stop.roe].join('/'));
 ok('3-7 effStopOf — 1차 전에는 원래 손절가', effStopOf(rec()) === 60000);
 ok('3-8 가격 라벨 tp1hold = «1차 64,000.0 · 잔여 50% 보유»', exitPxLabel('tp1hold', rec(), 64000) === '1차 64,000.0 · 잔여 50% 보유', exitPxLabel('tp1hold', rec(), 64000));
 ok('3-9 가격 라벨 1차 후 tp1be = «본절 62,000.0 · 잔여 50%»', exitPxLabel('tp1be', rec({ tp1Hit:true }), 62000) === '본절 62,000.0 · 잔여 50%', exitPxLabel('tp1be', rec({ tp1Hit:true }), 62000));

 /* ---- 4) 청산 시트 ---- */
 reset();
 openExitSheet('BTCUSDT');
 const html = __sheetHtml;
 ok('4-1 시트에 «1차 익절 · 2차 유지중» 행', html.indexOf('1차 익절 · 2차 유지중') >= 0);
 ok('4-2 시트에 «1차 64,000.0 · 잔여 50% 보유»', html.indexOf('1차 64,000.0 · 잔여 50% 보유') >= 0);
 ok('4-3 순손익은 절반 기준 +57.04 U', html.indexOf('순 +57.04 U') >= 0, html.match(/순 [+-][0-9.]+ U/g));
 ok('4-4 tp1hold 행이 다른 사유보다 앞', html.indexOf('1차 익절 · 2차 유지중') < html.indexOf('1차 익절 · 본절 종료'));
 ok('4-5 1차 익절 전에는 «2차 유지중» 안내 없음', html.indexOf('1차 익절 완료 — 2차 유지중') < 0);
 reset(rec({ tp1Hit:true, margin:365, tp1At:Date.now()-600000 }));
 openExitSheet('BTCUSDT');
 const html2 = __sheetHtml;
 ok('4-6 1차 익절 후 시트에 tp1hold 행 없음', html2.indexOf('data-exit="tp1hold"') < 0);
 ok('4-7 1차 익절 후 «2차 익절 (잔여 50%)» 행', html2.indexOf('2차 익절 (잔여 50%)') >= 0);
 ok('4-8 1차 익절 후 «2차 본절 종료 (잔여 50%)» 행', html2.indexOf('2차 본절 종료 (잔여 50%)') >= 0);
 ok('4-9 1차 익절 후 안내 «1차 익절 완료 — 2차 유지중»', html2.indexOf('1차 익절 완료 — 2차 유지중') >= 0);
 ok('4-10 1차 후 2차 익절 순손익 = 365 기준 +115.91', html2.indexOf('순 +115.91 U') >= 0, html2.match(/순 [+-][0-9.]+ U/g));

 /* ---- 5) 실행 ---- */
 reset();
 const e0 = tradeLog[0];
 closePositionRecord('op1', 'tp1hold');
 ok('5-1 기록 2건(진행 + 1차 익절)', tradeLog.length === 2, tradeLog.length);
 const openRec = tradeLog.find(x => x.id === 'op1');
 const part = tradeLog.find(x => x.id !== 'op1');
 ok('5-2 진행 기록은 계속 진행 중', openRec.status === 'open');
 ok('5-3 진행 증거금 절반 365', openRec.margin === 365, openRec.margin);
 ok('5-4 진행 기록 tp1Hit', openRec.tp1Hit === true);
 ok('5-5 1차 익절 시각 기록', isNum(openRec.tp1At) && openRec.tp1At > 0);
 ok('5-6 부분 청산 1회 · 사유 tp1hold', Array.isArray(openRec.partials) && openRec.partials.length === 1 && openRec.partials[0].reason === 'tp1hold');
 ok('5-7 동기화용 marginAt', isNum(openRec.marginAt) && openRec.marginAt > 0);
 ok('5-8 종료 기록 사유 tp1hold', part.status === 'closed' && part.exitReason === 'tp1hold');
 ok('5-9 청산가 = 1차 목표 64,000', part.exitPrice === 64000, part.exitPrice);
 ok('5-10 종료 기록 증거금 365', part.margin === 365, part.margin);
 ok('5-11 ROE 16.13% · 손익 58.87 · 수수료 1.83 · 순 57.04',
    Math.abs(part.roe - 16.1290) < 0.001 && part.pnl === 58.87 && part.fee === 1.83 && part.pnlNet === 57.04,
    [part.roe, part.pnl, part.fee, part.pnlNet].join('/'));
 ok('5-12 종료 기록에 남은 물량 표시(tp1Hit) 없음', part.tp1Hit === undefined);
 ok('5-13 종료 기록 사유 문구에 «1차 익절 · 2차 유지중»·«잔여 50% 보유»',
    String(part.exitNote || '').indexOf('1차 익절 · 2차 유지중') >= 0 && String(part.exitNote || '').indexOf('잔여 50% 보유') >= 0, part.exitNote);
 ok('5-14 원 기록 연결 partialFrom', part.partialFrom === 'op1');
 ok('5-15 포지션 카드 half = true', state.pos.BTCUSDT.half === true);
 ok('5-16 logId 유지', state.pos.BTCUSDT.logId === 'op1');
 ok('5-17 토스트에 «1차 익절 기록 저장»·«2차 유지중»',
    __toasts.some(t => t.indexOf('1차 익절 기록 저장') >= 0) && __toasts.some(t => t.indexOf('2차 유지중') >= 0), __toasts.join(' / '));

 /* ---- 6) 방어 ---- */
 const before = tradeLog.length;
 closePositionRecord('op1', 'tp1hold');
 ok('6-1 같은 기록에 1차 익절 두 번 안 됨', tradeLog.length === before, tradeLog.length);
 ok('6-2 두 번째 안내 토스트', __toasts.some(t => t.indexOf('이미 1차 익절') >= 0), __toasts.join(' / '));
 reset(rec({ t1:NaN }));
 closePositionRecord('op1', 'tp1hold');
 ok('6-3 1차 목표 없으면 기록 안 함', tradeLog.length === 1 && __toasts.some(t => t.indexOf('1차 목표 확인') >= 0), __toasts.join(' / '));
 reset(rec({ entry:64000, t1:62000 }));
 closePositionRecord('op1', 'tp1hold');
 ok('6-4 롱인데 1차 목표가 진입가 아래면 막음', tradeLog.length === 1, tradeLog.length);

 /* ---- 7) 이어서 2차 익절 ---- */
 reset();
 closePositionRecord('op1', 'tp1hold');
 const op = tradeLog.find(x => x.id === 'op1');
 state.pos.BTCUSDT = { side:'long', entry:62000, stop:60000, t1:64000, t2:66000, lev:5, at:op.at, half:true, logId:'op1' };
 closePositionRecord('op1', 'tp2');
 const fin = tradeLog.find(x => x.id === 'op1');
 ok('7-1 남은 50%가 2차 익절로 종료', fin.status === 'closed' && fin.exitReason === 'tp2');
 ok('7-2 청산 ROE = 2차 ROE 32.26% (가중 없음)', Math.abs(fin.roe - 32.2581) < 0.001, fin.roe);
 ok('7-3 손익 117.74 · 순 115.91', fin.pnl === 117.74 && fin.pnlNet === 115.91, [fin.pnl, fin.pnlNet].join('/'));
 ok('7-4 포지션 카드 정리', !state.pos.BTCUSDT);
 const realized = tradeLog.filter(x => x.status === 'closed').reduce((a, x) => a + x.pnlNet, 0);
 ok('7-5 실현 합계 = 57.04 + 115.91 = 172.95', Math.abs(realized - 172.95) < 0.005, realized);
 ok('7-6 전량 익절 기대값과 같다(수수료 두 번)',
    Math.abs((58.87 + 117.74 - 1.83 * 2) - realized) < 0.005, realized);

 /* ---- 8) 자산 정합 ---- */
 reset();
 closePositionRecord('op1', 'tp1hold');
 const tied = tradeLog.filter(x => x.status === 'open').reduce((a, x) => a + marginOf(x), 0);
 ok('8-1 묶인 증거금은 남은 절반 365', tied === 365, tied);
 const real1 = tradeLog.filter(x => x.status === 'closed').reduce((a, x) => a + x.pnlNet, 0);
 ok('8-2 자산 = 730 + 57.04', Math.abs(730 + real1 - 787.04) < 0.005, 730 + real1);
 const parts = tradeLog[0].status === 'open' ? tradeLog[0] : tradeLog[1];
 const opn = tradeLog.find(x => x.status === 'open');
 ok('8-3 남은 50% 미실현 = 365 × 16.13% = 58.87',
    Math.abs(marginOf(opn) * roeOf(opn.entry, 64000, opn.side, 5) / 100 - 58.87) < 0.005,
    marginOf(opn) * roeOf(opn.entry, 64000, opn.side, 5) / 100);

 /* ---- 9) 매매기록 카드 ---- */
 const cardOpen = jCard(tradeLog.find(x => x.status === 'open'));
 ok('9-1 진행 카드 배지 «2차 유지중»', cardOpen.indexOf('2차 유지중</span>') >= 0, cardOpen.slice(cardOpen.indexOf('jstate'), cardOpen.indexOf('jstate') + 80));
 ok('9-2 진행 카드 사유 «1차 익절 완료 · 2차 유지중»', cardOpen.indexOf('1차 익절 완료 · 2차 유지중') >= 0);
 const cardPart = jCard(tradeLog.find(x => x.status === 'closed'));
 ok('9-3 1차 익절 카드 배지 «1차 익절»', cardPart.indexOf('>1차 익절</span>') >= 0, cardPart.slice(cardPart.indexOf('jstate'), cardPart.indexOf('jstate') + 80));
 ok('9-4 카드 사유 «1차 익절 · 2차 유지중»', cardPart.indexOf('사유 1차 익절 · 2차 유지중') >= 0);
 ok('9-5 카드 사유에 1차 가격·«잔여 50% 보유»', cardPart.indexOf('1차 64,000.0') >= 0 && cardPart.indexOf('잔여 50% 보유') >= 0);
 ok('9-6 카드에 «종료됨» 배지 없음', cardPart.indexOf('>종료됨</span>') < 0);
 const cardFinal = jCard(rec({ status:'closed', exitReason:'tp2', exitPrice:66000, exitAt:Date.now(), roe:32.2581, margin:365, tp1Hit:true,
   pnl:117.74, pnlNet:115.91, fee:1.83 }));
 ok('9-7 최종 카드 사유 «2차 익절 (잔여 50%)»', cardFinal.indexOf('2차 익절 (잔여 50%)') >= 0);
 ok('9-8 최종 카드에 «가중» 표기 없음', cardFinal.indexOf('가중') < 0);

 /* ---- 10) 숏 대칭 ---- */
 reset(rec({ id:'sk1', side:'short', entry:62000, stop:64000, t1:60000, t2:58000 }));
 closePositionRecord('sk1', 'tp1hold');
 const sPart = tradeLog.find(x => x.status === 'closed');
 const sOpen = tradeLog.find(x => x.status === 'open');
 ok('10-1 숏 1차 익절 ROE +16.13%', Math.abs(sPart.roe - 16.1290) < 0.001, sPart.roe);
 ok('10-2 숏 남은 50% 증거금 365', sOpen.margin === 365 && sOpen.tp1Hit === true);
 ok('10-3 숏 손절선 = 본절 62,000', exitQuote(sOpen).stop.px === 62000);

 /* ---- 11) 동기화 ---- */
 const merged = syncMergeJournal(
   [{ id:'op1', sym:'BTCUSDT', status:'open', at:1000, margin:365, marginAt:5000, tp1Hit:true }],
   [{ id:'op1', sym:'BTCUSDT', status:'open', at:1000, margin:730 }]);
 ok('11-1 옛 사본이 남은 증거금을 되돌리지 않음', merged.length === 1 && merged[0].margin === 365 && merged[0].tp1Hit === true,
    [merged[0].margin, merged[0].tp1Hit].join('/'));

 return out;
};
"""

ctx = quickjs.Context()
ctx.eval(PRELUDE)
ctx.eval(EXIT_MOD)
ctx.eval(CLOSE_MOD)
ctx.eval(JCARD_MOD)
ctx.eval(MERGE_MOD)
ctx.eval(DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
fails = [r for r in res if not r['pass']]
for r in res:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print()
print('%d/%d passed' % (len(res) - len(fails), len(res)))
sys.exit(1 if fails else 0)
