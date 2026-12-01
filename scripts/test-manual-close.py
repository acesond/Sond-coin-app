#!/usr/bin/env python3
"""수동 청산 — 청산 가격(USDT)·청산 비중(%) 입력 시트와 부분 청산 회계 테스트.
   실행: python3 scripts/test-manual-close.py

   · index.html 의 «청산 기록» 블록(closePositionRecord ~ closePositionPartial)을 떼어 내,
     DOM/시트/토스트를 흉내 낸 환경에서 돌립니다.
   · 확인하는 것
     1) 수동 청산을 누르면 시트(가격·비중 입력)가 열리고, 현재가가 기본값으로 들어간다
     2) 25/50/75/100% 빠른 선택과 숫자 입력·슬라이더가 같은 값을 공유한다
     3) 미리보기: 실현 ROE·실현 손익·왕복 수수료·순손익·남는 증거금/수량
     4) 100% = 전량 청산(기존 동작과 같은 종료 · 입력가가 청산가)
     5) 50% = 부분 청산 기록 1건 + 진행 기록 증거금 절반 유지 (자산 = 초기 + 실현 손익 정합)
     6) 동기화: 부분 청산으로 줄인 증거금(marginAt)이 다른 기기의 옛 값보다 우선
"""
import sys, re, json, quickjs

HTML = open('index.html', encoding='utf-8').read()

# 증거금 되살리기 헬퍼(#99·#100) — 매매기록에 증거금이 비어 있을 때 계산이 막히지 않는지 같이 봅니다
H0 = HTML.find('function marginOf(e){')
H1 = HTML.find('/* 수수료 반영 순손익', H0)
assert H0 > 0 and H1 > H0, '증거금 헬퍼 블록을 찾지 못했습니다'
HELPERS = HTML[H0:H1]

START = 'function closePositionRecord(id, reason, opt){'
END = '/* 2페이지 렌더 */'
i = HTML.find(START)
j = HTML.find(END, i)
assert i > 0 and j > i, '청산 기록 블록을 찾지 못했습니다'
MODULE = HTML[i:j]

# 동기화 합치기 함수(부분 청산 marginAt 우선 규칙)
s0 = HTML.find('function syncMergeJournal(local, remote){')
s1 = HTML.find('function syncApply(data){', s0)
assert s0 > 0 and s1 > s0, 'syncMergeJournal 을 찾지 못했습니다'
MERGE = HTML[s0:s1]

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
Number.prototype.toLocaleString = function(){ return String(this); };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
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
function roeOf(entry, px, side, lev){
  if (!isNum(entry) || !entry || !isNum(px)) return NaN;
  return ((side === 'long' ? px - entry : entry - px) / entry) * 100 * (lev || 5);
}
function roeTxt(v){ return isNum(v) ? (v > 0 ? '+' : '') + v.toFixed(2) + '%' : '—'; }
function pxOf(v, sym){ return isNum(v) ? v.toFixed(1) : '—'; }
function heldTime(){ return '3시간'; }
const SYMBOLS = [
  { id:'BTCUSDT', code:'BTC', dp:1 },
  { id:'DOGEUSDT', code:'DOGE', dp:5 }
];
function symOf(id){ return SYMBOLS.find(s => s.id === id) || SYMBOLS[0]; }
const state = { pos: {}, sym: 'BTCUSDT' };
const assetState = { initial: 730, withdrawals: [], corr: [] };   /* 증거금 되살리기 헬퍼(#99·#100)가 쓰는 시드 */
function savePos(){}
let __live = 63000;
function livePriceOf(){ return __live; }
const EXIT_REASON = {
  tp1be: { kr:'1차 익절 · 본절 종료' }, tp2: { kr:'2차 익절' }, stop: { kr:'손절' },
  manual: { kr:'수동 청산' }
};
const EXIT_ORDER = ['tp1be', 'tp2', 'stop', 'manual'];
function exitQuote(e){
  const lev = e.lev || 5;
  const roe = px => roeOf(e.entry, px, e.side, lev);
  const r1 = isNum(e.t1) ? roe(e.t1) : NaN;
  const r2 = isNum(e.t2) ? roe(e.t2) : NaN;
  return {
    tp1be: { px: e.entry, roe: isNum(r1) ? r1 * 0.5 : 0 },
    tp2: { px: e.t2, roe: (isNum(r1) ? r1 * 0.5 : 0) + (isNum(r2) ? r2 * 0.5 : 0) },
    stop: { px: e.stop, roe: roe(e.stop) },
    manual: { px: livePriceOf(), roe: roe(livePriceOf()) }
  };
}
let tradeLog = [];
let __saves = 0;
function saveTradeLog(){ __saves++; }
let __toasts = [];
function toast(t, b){ __toasts.push(String(t) + ' | ' + String(b || '')); }
function renderChips(){}
function renderPbarSyms(){}
function renderPosition(){}
function renderJournal(){}
function refreshAutoMargin(){}
/* ---------- 시트 DOM 흉내 ---------- */
const __els = {};
let __quickEls = [];
let __sheetHtml = '';
function El(id, val){
  this.id = id; this.value = val === undefined ? '' : String(val); this.innerHTML = '';
  this.textContent = ''; this.disabled = false; this.listeners = {}; this.dataset = {};
  const _s = new Set();
  this.classList = { add(c){ _s.add(c); }, remove(c){ _s.delete(c); },
    toggle(c, on){ const v = (on === undefined) ? !_s.has(c) : !!on; if (v) _s.add(c); else _s.delete(c); return v; },
    contains(c){ return _s.has(c); } };
  this.style = { props:{}, setProperty(k, v){ this.props[k] = String(v); }, getPropertyValue(k){ return this.props[k] || ''; } };
}
El.prototype.addEventListener = function(t, f){ (this.listeners[t] = this.listeners[t] || []).push(f); };
function __buildEls(html){
  Object.keys(__els).forEach(k => delete __els[k]);
  __quickEls = [];
  let m;
  /* 모든 id 요소(div 포함)를 먼저 등록 — 미리보기·힌트 div 도 ID 로 찾습니다 */
  const are = /<[a-z]+[^>]*\bid="([^"]+)"[^>]*>/g;
  while ((m = are.exec(html))){ __els['#' + m[1]] = new El(m[1]); }
  const ire = /<input[^>]*\bid="([^"]+)"[^>]*>/g;
  while ((m = ire.exec(html))){
    const full = m[0], id = m[1], vm = /\bvalue="([^"]*)"/.exec(full);
    __els['#' + id] = new El(id, vm ? vm[1] : '');
  }
  const bre = /<button[^>]*\bid="([^"]+)"[^>]*>([\s\S]*?)<\/button>/g;
  while ((m = bre.exec(html))){
    const el = new El(m[1]);
    el.textContent = m[2].replace(/<[^>]+>/g, '');
    __els['#' + m[1]] = el;
  }
  const qre = /<button[^>]*data-mcquick="(\d+)"[^>]*>([\s\S]*?)<\/button>/g;
  while ((m = qre.exec(html))){
    const el = new El('q' + m[1]);
    el.dataset.mcquick = m[1];
    el.textContent = m[2].replace(/<[^>]+>/g, '');
    __quickEls.push(el);
  }
  __els['#sheetBd'] = new El('sheetBd');
}
function openSheet(html){ __sheetHtml = html; __buildEls(html); }
function closeSheet(){ __sheetHtml = ''; }
function $(s){ return __els[s] || null; }
function $$(s){ return (String(s).indexOf('data-mcquick') >= 0) ? __quickEls : []; }
function __fire(sel, type, val){
  const el = __els[sel];
  if (!el) throw new Error('요소 없음: ' + sel);
  if (val !== undefined) el.value = String(val);
  (el.listeners[type] || []).forEach(f => f({}));
  return el;
}
function __quick(p){
  const el = __quickEls.find(x => String(x.dataset.mcquick) === String(p));
  if (!el) throw new Error('빠른 선택 없음: ' + p);
  el.listeners.click.forEach(f => f({}));
  return el;
}
"""

DRIVER = r"""
globalThis.__run = function(){
 const out = [];
 const ok = (name, cond, extra) => out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });

 function openRec(o){
  const base = { id:'op1', sym:'BTCUSDT', code:'BTC', side:'long', lev:5, entry:62000,
    stop:60000, t1:64000, t2:66000, margin:730, feeMode:'taker', feeRate:0.001,
    at: Date.now() - 3600000, status:'open', memo:'', snap:{ price:62000 } };
  return Object.assign(base, o || {});
 }

 /* ---- 1) 순수 계산: 50% / 100% ---- */
 const e1 = openRec();
 const p50 = manualClosePlan(e1, 63000, 50);
 const p100 = manualClosePlan(e1, 63000, 100);
 const pUnit = manualClosePlan(e1, 63000, 0);
 ok('1-1 50% 청산 증거금 = 365', p50.closedMg === 365, p50.closedMg);
 ok('1-2 50% 남는 증거금 = 365', p50.remainMg === 365, p50.remainMg);
 ok('1-3 실현 ROE = 8.06% (5배)', Math.abs(p50.roe - 8.0645) < 0.001, p50.roe);
 ok('1-4 실현 손익 29.44 U', p50.gross === 29.44, p50.gross);
 ok('1-5 왕복 수수료 1.83 U (청산분만)', p50.fee === 1.83, p50.fee);
 ok('1-6 순손익 27.61 U', p50.net === 27.61, p50.net);
 ok('1-7 100% 는 남는 증거금 0', p100.full && p100.remainMg === 0, p100.remainMg);
 ok('1-8 비중 0% 입력은 1%로 올림', pUnit.pct === 1 && pUnit.full === false, pUnit.pct);
 ok('1-9 비중 150% 입력은 100%로 자름', manualClosePlan(e1, 63000, 150).pct === 100);
 ok('1-10 가격 0 이면 계산 안 함', manualClosePlan(e1, 0, 50).ok === false);
 ok('1-11 수량 = 증거금×레버리지÷진입가', Math.abs(p50.qty - 3650 / 62000) < 1e-9, p50.qty);
 ok('1-12 남는 수량 = 수량의 절반', Math.abs(p50.remainQty - p50.qty / 2) < 1e-9, p50.remainQty);

 /* ---- 2) 시트 열기: 가격 기본값=현재가, 비중 기본 50% ---- */
 tradeLog = [openRec()];
 state.pos = { BTCUSDT: { side:'long', entry:62000, stop:60000, t1:64000, t2:66000, lev:5, logId:'op1', at: Date.now() - 3600000 } };
 __live = 63000;
 openManualCloseSheet('op1');
 ok('2-1 시트가 열렸다(청산 가격·비중)', __sheetHtml.indexOf('청산 가격') >= 0 && __sheetHtml.indexOf('청산 비중') >= 0);
 ok('2-2 청산 가격 기본값 = 현재가 63000', __els['#mcPx'] && Number(__els['#mcPx'].value) === 63000, __els['#mcPx'] && __els['#mcPx'].value);
 ok('2-3 비중 기본값 50', Number(__els['#mcPctNum'].value) === 50);
 ok('2-4 미리보기에 50% 부분 청산', __els['#mcPrev'].innerHTML.indexOf('50% 부분 청산') >= 0);
 ok('2-5 미리보기에 남는 포지션 365.00', __els['#mcPrev'].innerHTML.indexOf('남는 포지션') >= 0 && __els['#mcPrev'].innerHTML.indexOf('365.00') >= 0);
 ok('2-6 실행 버튼 = 50% 부분 청산', __els['#mcGo'].textContent.indexOf('50% 부분 청산 실행') >= 0, __els['#mcGo'].textContent);
 ok('2-7 빠른 선택 4개(25/50/75/100)', __quickEls.length === 4, __quickEls.length);

 /* ---- 3) 가격·비중 입력 → 미리보기 갱신 ---- */
 __fire('#mcPx', 'input', 64000);
 ok('3-1 가격을 고치면 ROE 갱신(16.13%)', __els['#mcPrev'].innerHTML.indexOf('+16.13%') >= 0);
 ok('3-2 현재가 대비 %도 갱신(+1.59%)', __els['#mcHint'].innerHTML.indexOf('+1.59%') >= 0, __els['#mcHint'].innerHTML);
 __fire('#mcPct', 'input', 75);
 ok('3-3 슬라이더 75% → 숫자 입력도 75', Number(__els['#mcPctNum'].value) === 75);
 __fire('#mcPctNum', 'input', 25);
 ok('3-4 숫자 입력 25% → 슬라이더도 25', Number(__els['#mcPct'].value) === 25);
 ok('3-5 슬라이더 --fill 25%', __els['#mcPct'].style.getPropertyValue('--fill') === '25%', __els['#mcPct'].style.getPropertyValue('--fill'));
 __quick(100);
 ok('3-6 100% 빠른 선택 → 전액 청산 실행', __els['#mcGo'].textContent.indexOf('전액 청산 실행') >= 0, __els['#mcGo'].textContent);
 ok('3-7 100% 미리보기엔 남는 포지션 없음', __els['#mcPrev'].innerHTML.indexOf('남는 포지션') < 0);
 ok('3-8 100% 빠른 선택 버튼에 on 표시', __quickEls.filter(b => b.classList.contains('on')).length === 1);

 /* ---- 4) 50% 부분 청산 실행 ---- */
 __fire('#mcPx', 'input', 64000);
 __quick(50);
 __els['#mcGo'].listeners.click.forEach(f => f({}));
 ok('4-1 기록이 2건(진행 + 부분 청산)', tradeLog.length === 2, tradeLog.length);
 const op = tradeLog.find(x => x.id === 'op1');
 const pc = tradeLog.find(x => x.id !== 'op1');
 ok('4-2 진행 기록은 그대로 진행 중', op.status === 'open');
 ok('4-3 진행 기록 증거금 365 (절반)', op.margin === 365, op.margin);
 ok('4-4 진행 기록에 부분 청산 1회', Array.isArray(op.partials) && op.partials.length === 1);
 ok('4-5 진행 시각(marginAt) 기록', isNum(op.marginAt) && op.marginAt > 0);
 ok('4-6 부분 청산 기록은 종료됨', pc.status === 'closed' && pc.exitReason === 'manual');
 ok('4-7 부분 청산 청산가 = 입력가 64000', pc.exitPrice === 64000, pc.exitPrice);
 ok('4-8 부분 청산 증거금 365', pc.margin === 365, pc.margin);
 ok('4-9 부분 청산 ROE 16.13%', Math.abs(pc.roe - 16.1290) < 0.001, pc.roe);
 ok('4-10 부분 청산 손익 58.87 / 수수료 1.83 / 순 57.04', pc.pnl === 58.87 && pc.fee === 1.83 && pc.pnlNet === 57.04, [pc.pnl, pc.fee, pc.pnlNet].join('/'));
 ok('4-11 사유 문구에 비중·잔여', String(pc.exitNote || '').indexOf('50%') >= 0 && String(pc.exitNote || '').indexOf('잔여 50%') >= 0, pc.exitNote);
 ok('4-12 포지션 카드 유지(state.pos 남음)', !!state.pos.BTCUSDT);
 ok('4-13 토스트에 남은 증거금 안내', __toasts.some(t => t.indexOf('계속 보유') >= 0));
 ok('4-14 시트는 닫혔다', __sheetHtml === '');

 /* ---- 5) 자산 정합: 초기 + 실현 순손익 = 기대값 ---- */
 const init = 730;
 const realized = tradeLog.filter(x => x.status === 'closed')
   .reduce((a, x) => a + (isNum(x.pnlNet) ? x.pnlNet : 0), 0);
 const cur = init + realized;
 ok('5-1 현재 자산 = 730 + 57.04', Math.abs(cur - 787.04) < 0.005, cur);
 const openUnreal = tradeLog.filter(x => x.status === 'open')
   .reduce((a, x) => a + marginOf(x) * roeOf(x.entry, 64000, x.side, x.lev) / 100, 0);
 ok('5-2 남은 50% 미실현 = 58.87 (절반)', Math.abs(openUnreal - 58.87) < 0.005, openUnreal);
 ok('5-3 실현 + 미실현 = 전량 보유 시 손익', Math.abs((realized - 1.83) + openUnreal - 58.87 * 2 + 1.83 * 2) < 0.05, realized + openUnreal);

 /* ---- 6) 이어서 25% 더 청산(남은 365의 25%) ---- */
 openManualCloseSheet('op1');
 __fire('#mcPx', 'input', 64000);
 __quick(25);
 __els['#mcGo'].listeners.click.forEach(f => f({}));
 const op2 = tradeLog.find(x => x.id === 'op1');
 const parts = tradeLog.filter(x => x.status === 'closed');
 ok('6-1 두 번째 부분 청산 → 종료 기록 2건', parts.length === 2, parts.length);
 ok('6-2 남은 증거금 = 365의 75% = 273.75', Math.abs(op2.margin - 273.75) < 0.005, op2.margin);
 ok('6-3 진행 기록에 부분 청산 2회', op2.partials.length === 2, op2.partials.length);
 ok('6-4 두 번째 청산 증거금 91.25', Math.abs(parts[0].margin - 91.25) < 0.005 || Math.abs(parts[1].margin - 91.25) < 0.005);

 /* ---- 7) 100% 전액 청산 — 입력가로 종료 ---- */
 state.pos = { BTCUSDT: { side:'long', entry:62000, lev:5, logId:'op1', at: Date.now() - 3600000 } };
 openManualCloseSheet('op1');
 __fire('#mcPx', 'input', 61000);
 __quick(100);
 __els['#mcGo'].listeners.click.forEach(f => f({}));
 const full = tradeLog.find(x => x.id === 'op1');
 ok('7-1 전량 청산으로 종료', full.status === 'closed' && full.exitReason === 'manual');
 ok('7-2 청산가 = 입력한 61000', full.exitPrice === 61000, full.exitPrice);
 ok('7-3 청산가 라벨은 입력가', String(full.exitNote || '').indexOf('입력가') >= 0, full.exitNote);
 ok('7-4 100%는 진행 기록을 남기지 않는다', !tradeLog.some(x => x.sym === 'BTCUSDT' && x.status === 'open'));
 ok('7-5 포지션 카드도 지워졌다', !state.pos.BTCUSDT);
 ok('7-6 전량 청산 ROE = -8.06%', Math.abs(full.roe + 8.0645) < 0.001, full.roe);

 /* ---- 8) 동기화: 부분 청산으로 줄인 증거금이 옛 값보다 우선 ---- */
 const local = [{ id:'op1', sym:'BTCUSDT', status:'open', at:1000, margin:365, marginAt:5000 }];
 const remote = [{ id:'op1', sym:'BTCUSDT', status:'open', at:1000, margin:730 }];
 const merged = syncMergeJournal(local, remote);
 ok('8-1 줄어든 증거금(365)이 남음', merged.length === 1 && merged[0].margin === 365, merged[0].margin);
 const merged2 = syncMergeJournal([{ id:'op1', sym:'BTCUSDT', status:'open', at:1000, margin:730 }], remote2());
 function remote2(){ return [{ id:'op1', sym:'BTCUSDT', status:'open', at:1000, margin:365, marginAt:5000 }]; }
 ok('8-2 시트 쪽이 더 늦으면 시트 값(365)', merged2[0].margin === 365, merged2[0].margin);
 const merged3 = syncMergeJournal(
   [{ id:'op1', sym:'BTCUSDT', status:'open', at:1000, margin:365 }],
   [{ id:'op1', sym:'BTCUSDT', status:'open', at:1000, margin:730 }]);
 ok('8-3 marginAt 없는 옛 기록은 기존 규칙(시트 값)', merged3[0].margin === 730, merged3[0].margin);

 /* ---- 9) DOGE처럼 수량이 큰 종목도 계산 ---- */
 const dg = { id:'d1', sym:'DOGEUSDT', code:'DOGE', side:'short', lev:5, entry:0.05705, margin:725.89, feeRate:0.001, status:'open', at:1 };
 const pd = manualClosePlan(dg, 0.058, 30);
 ok('9-1 DOGE 30% 청산 증거금 217.77', Math.abs(pd.closedMg - 217.77) < 0.005, pd.closedMg);
 ok('9-2 DOGE 남는 수량 > 0', isNum(pd.remainQty) && pd.remainQty > 0, pd.remainQty);
 ok('9-3 숏 손실(가격 상승) 음수 손익', pd.roe < 0 && pd.gross < 0, pd.roe);
 return out;
};
"""

ctx = quickjs.Context()
ctx.eval(PRELUDE)
ctx.eval(HELPERS)
ctx.eval(MODULE)
ctx.eval(MERGE)
ctx.eval(DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
fails = [r for r in res if not r['pass']]
for r in res:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print()
print('%d/%d passed' % (len(res) - len(fails), len(res)))
sys.exit(1 if fails else 0)
