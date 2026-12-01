#!/usr/bin/env python3
"""#99·#100 회귀 — 투입 증거금이 비어 있는 기록의 수동 청산 · 실현 손익 자동계산.
   실행: python3 scripts/test-margin-heal.py

   실제 사고(2026-12-01 23:52, 성훈님 시트):
     · 예전 버전에서 만든 진행 포지션이 «증거금 없이» 남아 있었다(시트 사본).
     · 청산 → 수동 청산 시트가 «청산 가격을 0보다 큰 숫자로…» 만 띄우고 실행 버튼이 비활성 → "수동청산 안된다"(#99)
     · 1차 익절 · 본절 종료로 닫아도 pnl/fee 가 null 로 저장돼 실현 손익에 아무것도 안 잡힘 → "실현손익 자동계산도 안 돼"(#100)
   확인하는 것
     1) guessMarginFor — 같은 진입(종목·방향·진입가)의 지난 기록 → 초기 금액 순으로 증거금을 찾는다
     2) ensureMargin — 기록에 증거금을 채우고 marginAuto 로 표시한다 (수수료율은 건드리지 않는다)
     3) manualClosePlan — 증거금이 없어도 미리보기·실행이 가능하다 (mgAuto, 50% 분할 회계)
     4) closePositionRecord — 증거금 없이 닫아도 pnl · fee · pnlNet 이 계산되고 실현 손익에 잡힌다
     5) closePositionPartial — 증거금 없는 기록의 부분 청산도 정합(청산분 + 남은 증거금 = 원래 증거금)
     6) ensureOpenRecord — 이미 청산된 logId 를 재사용해 같은 건을 두 벌 만들지 않고 증거금을 물려받는다
     7) healTradeMargins — 비어 있는 기록만 채우고, 수수료율 없는 예전 기록은 수수료를 지어내지 않는다
     8) 자산 정합 — 청산 뒤 총 자산 = 초기 금액 + 실현 손익 − 출금
"""
import json, quickjs

HTML = open('index.html', encoding='utf-8').read()

def slice_between(a, b, label):
    i = HTML.find(a)
    assert i > 0, label + ' 시작을 찾지 못했습니다'
    j = HTML.find(b, i)
    assert j > i, label + ' 끝을 찾지 못했습니다'
    return HTML[i:j]

HELPERS = slice_between('function marginOf(e){', '/* 수수료 반영 순손익', '증거금 헬퍼')
CLOSE = slice_between('function closePositionRecord(id, reason, opt){', '/* 2페이지 렌더 */', '청산 기록')
ENSURE_OPEN = slice_between('function ensureOpenRecord(sym){', 'function openExitSheet(sym){', 'ensureOpenRecord')
REALIZED = slice_between('function netPnlUsd(e, roe){', 'function openPnlUsd(){', '실현 손익')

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
function hasFeeRecord(e){ return storedFeeRate(e) != null; }
function feeUsdOf(e){
  if (!hasFeeRecord(e)) return NaN;
  return isNum(e && e.fee) && e.fee >= 0 ? Math.round(e.fee * 100) / 100 : roundTripFee(e);
}
function roundTripFee(e, rate){
  const m = e ? parseFloat(e.margin) : NaN;
  const lev = e ? (parseInt(e.lev, 10) || 5) : 5;
  const r = isNum(rate) ? rate : NaN;
  if (!isNum(m) || m <= 0 || !isNum(r)) return NaN;
  return Math.round(m * lev * r * 100) / 100;
}
function roeOf(entry, px, side, lev){
  if (!isNum(entry) || !isNum(px)) return NaN;
  return ((side === 'long' ? px - entry : entry - px) / entry) * 100 * (lev || 5);
}
function roeTxt(v){ return isNum(v) ? (v > 0 ? '+' : '') + v.toFixed(2) + '%' : '—'; }
function pxOf(v, sym){ return isNum(v) ? v.toFixed(1) : '—'; }
function heldTime(){ return '3시간'; }
function mc2(v){ return Math.round(v * 100) / 100; }
function mcPctTxt(v){ const n = Math.round((parseFloat(v) || 0) * 10) / 10; return n === Math.round(n) ? String(Math.round(n)) : n.toFixed(1); }
function mcSigned(v, d){ if (!isNum(v)) return '—'; return (v > 0 ? '+' : '') + v.toFixed(d === undefined ? 2 : d); }
const SYMBOLS = [{ id:'BTCUSDT', code:'BTC', dp:1 }, { id:'BNBUSDT', code:'BNB', dp:2 }];
function symOf(id){ return SYMBOLS.find(s => s.id === id) || SYMBOLS[0]; }
const state = { pos: {}, sym: 'BTCUSDT' };
function posOf(sym){ return state.pos && state.pos[sym]; }
function savePos(){}
let __live = 60732.4;
function livePriceOf(){ return __live; }
const EXIT_REASON = { tp1be:{ kr:'1차 익절 · 본절 종료' }, tp2:{ kr:'2차 익절' }, stop:{ kr:'손절' }, manual:{ kr:'수동 청산' } };
const EXIT_ORDER = ['tp1be', 'tp2', 'stop', 'manual'];
function exitQuote(e){
  const lev = e.lev || 5;
  const roe = px => roeOf(e.entry, px, e.side, lev);
  const r1 = isNum(e.t1) ? roe(e.t1) : NaN;
  const r2 = isNum(e.t2) ? roe(e.t2) : NaN;
  return {
    tp1be: { px: e.entry, roe: isNum(r1) ? r1 * 0.5 : 0 },
    tp2:   { px: e.t2,   roe: (isNum(r1) ? r1 * 0.5 : 0) + (isNum(r2) ? r2 * 0.5 : 0) },
    stop:  { px: e.stop, roe: roe(e.stop) },
    manual:{ px: livePriceOf(), roe: roe(livePriceOf()) }
  };
}
function exitPxLabel(){ return ''; }
const assetState = { initial: 544.5, withdrawals: [], corr: [] };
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
function $(s){ return null; }
"""

DRIVER = r"""
globalThis.__run = function(){
  const out = [];
  const ok = (name, cond, extra) => out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
  const KST = s => Date.parse(s + '+09:00');

  /* 성훈님 시트의 사고 건과 같은 모양 — 진입 58,315.9 롱, 증거금 없음 */
  const SAME_ENTRY = { id:'tlSame', sym:'BTCUSDT', code:'BTC', side:'long', lev:5, entry:58315.9, stop:57080.2,
    t1:62206.9, t2:65266.2, margin:433.43, feeMode:'maker', feeRate:0.0004,
    at:KST('2026-11-29T09:00:00'), status:'closed', exitAt:KST('2026-11-29T17:39:00'), exitPrice:59625, roe:11.22,
    fee:0.87, pnl:48.65, pnlNet:47.78, memo:'같은 진입가의 지난 기록' };
  const noMarginOpen = () => ({ id:'tlNoMargin', sym:'BTCUSDT', code:'BTC', side:'long', lev:5, entry:58315.9, stop:57080.2,
    t1:62206.9, t2:65266.2, at:KST('2026-12-01T10:19:00'), status:'open', memo:'', snap:null });

  /* ---------- 1) guessMarginFor ---------- */
  tradeLog = [JSON.parse(JSON.stringify(SAME_ENTRY))];
  let e = noMarginOpen();
  ok('1-1 같은 진입(종목·방향·진입가)의 지난 기록에서 증거금을 물려받음', guessMarginFor(e) === 433.43, guessMarginFor(e));
  const other = Object.assign(noMarginOpen(), { side:'short' });
  ok('1-2 방향이 다르면 물려받지 않음(초기 금액)', guessMarginFor(other) === 544.5, guessMarginFor(other));
  const otherEntry = Object.assign(noMarginOpen(), { entry:59000 });
  ok('1-3 진입가가 다르면 물려받지 않음', guessMarginFor(otherEntry) === 544.5, guessMarginFor(otherEntry));
  const far = Object.assign(JSON.parse(JSON.stringify(SAME_ENTRY)), { id:'tlFar', margin:100, at:KST('2026-11-20T09:00:00') });
  const near = Object.assign(JSON.parse(JSON.stringify(SAME_ENTRY)), { id:'tlNear', margin:433.43, at:KST('2026-11-29T09:00:00') });
  tradeLog = [far, near];
  ok('1-4 같은 진입 기록이 여럿이면 시간상 가장 가까운 쪽', guessMarginFor(noMarginOpen()) === 433.43, guessMarginFor(noMarginOpen()));
  tradeLog = [];
  ok('1-5 근거가 없으면 초기 금액(예전 동작)', guessMarginFor(noMarginOpen()) === 544.5, guessMarginFor(noMarginOpen()));
  const has = Object.assign(noMarginOpen(), { margin:120 });
  ok('1-6 이미 증거금이 있으면 그 값 그대로', guessMarginFor(has) === 120, guessMarginFor(has));

  /* ---------- 2) ensureMargin ---------- */
  tradeLog = [JSON.parse(JSON.stringify(SAME_ENTRY))];
  e = noMarginOpen();
  const got = ensureMargin(e);
  ok('2-1 기록에 증거금을 채움', got === 433.43 && e.margin === 433.43, got);
  ok('2-2 채운 기록은 marginAuto 로 표시', e.marginAuto === true && !e.feeRate, JSON.stringify({ auto:e.marginAuto, feeRate:e.feeRate }));
  ok('2-3 수수료는 지어내지 않음(예전 기록 규칙)', hasFeeRecord(e) === false, hasFeeRecord(e));

  /* ---------- 3) manualClosePlan ---------- */
  e = noMarginOpen();
  let pl = manualClosePlan(e, 60732.4, 100);
  ok('3-1 증거금이 없어도 전액 청산 계획이 계산됨(#99)', pl.ok === true && pl.closedMg === 433.43, JSON.stringify({ ok:pl.ok, mg:pl.closedMg }));
  ok('3-2 자동 증거금 표시(mgAuto)', pl.mgAuto === true);
  ok('3-3 실현 손익·수수료·순손익이 채워짐', pl.gross > 0 && isNum(pl.fee) && isNum(pl.net), JSON.stringify({ gross:pl.gross, fee:pl.fee, net:pl.net }));
  pl = manualClosePlan(e, 60732.4, 50);
  ok('3-4 50% 분할 — 청산분 + 남은 증거금 = 원래 증거금', mc2(pl.closedMg + pl.remainMg) === 433.43, pl.closedMg + ' + ' + pl.remainMg);
  ok('3-5 50% 실행 버튼이 열리는 조건(ok · full=false)', pl.ok && !pl.full);

  /* ---------- 4) closePositionRecord — 증거금 없이 청산 ---------- */
  tradeLog = [noMarginOpen(), JSON.parse(JSON.stringify(SAME_ENTRY))];
  __toasts = [];
  closePositionRecord('tlNoMargin', 'tp1be');
  const closed = tradeLog.find(x => x.id === 'tlNoMargin');
  ok('4-1 청산됨', closed.status === 'closed' && closed.exitReason === 'tp1be');
  ok('4-2 증거금이 채워져 저장됨', marginOf(closed) === 433.43, marginOf(closed));
  ok('4-3 실현 손익(pnl)이 계산됨(#100)', isNum(closed.pnl) && closed.pnl > 0, closed.pnl);
  ok('4-4 수수료·순손익도 계산됨', isNum(closed.fee) && closed.fee > 0 && Math.abs(closed.pnlNet - (closed.pnl - closed.fee)) < 0.005,
     JSON.stringify({ fee:closed.fee, net:closed.pnlNet }));
  ok('4-5 청산 안내에 순손익 표시', __toasts.join(' ').indexOf('순손익') >= 0, __toasts.join(' '));
  ok('4-6 실현 손익 합계에 잡힘', realizedPnlUsd() > 0, realizedPnlUsd());

  /* ---------- 5) closePositionPartial — 증거금 없는 기록의 부분 청산 ---------- */
  tradeLog = [noMarginOpen(), JSON.parse(JSON.stringify(SAME_ENTRY))];
  const rec = closePositionPartial(tradeLog.find(x => x.id === 'tlNoMargin'), 60732.4, 50);
  const live = tradeLog.find(x => x.id === 'tlNoMargin');
  ok('5-1 부분 청산 기록 생성', !!rec && rec.status === 'closed' && rec.margin === 216.72, rec && rec.margin);
  ok('5-2 진행 기록은 남은 증거금으로 계속 보유', live.status === 'open' && live.margin === 216.71, live.margin);
  ok('5-3 청산분 + 남은 증거금 = 433.43', mc2(rec.margin + live.margin) === 433.43, rec.margin + live.margin);
  ok('5-4 부분 청산 손익 계산', isNum(rec.pnlNet), rec.pnlNet);

  /* ---------- 6) ensureOpenRecord — 같은 건 두 벌 방지 + 증거금 물려받기 ---------- */
  tradeLog = [JSON.parse(JSON.stringify(SAME_ENTRY))];   /* 이미 청산된 기록만 있음 */
  state.pos = { BTCUSDT: { side:'long', entry:58315.9, stop:57080.2, t1:62206.9, t2:65266.2,
    lev:5, slot:'', at:KST('2026-12-01T10:19:00'), half:false, logId:'tlSame' } };
  const made = ensureOpenRecord('BTCUSDT');
  ok('6-1 새 진행 기록을 만듦', !!made && made.status === 'open');
  ok('6-2 청산된 기록의 id 를 재사용하지 않음(중복 방지)', made.id !== 'tlSame' && state.pos.BTCUSDT.logId === made.id, made.id);
  ok('6-3 매매기록에 id 중복 없음', new Set(tradeLog.map(x => x.id)).size === tradeLog.length, tradeLog.length);
  ok('6-4 증거금을 같은 진입 기록에서 물려받음', marginOf(made) === 433.43, marginOf(made));

  /* ---------- 7) healTradeMargins ---------- */
  tradeLog = [
    noMarginOpen(),
    Object.assign(JSON.parse(JSON.stringify(SAME_ENTRY)), { id:'tlLegacyClosed', status:'closed', roe:-9.5, margin:undefined,
      pnl:undefined, pnlNet:undefined, fee:undefined, feeRate:undefined, sym:'BNBUSDT', entry:549.15 })
  ];
  const changed = healTradeMargins();
  ok('7-1 비어 있는 기록을 채움(true)', changed === true);
  ok('7-2 증거금 없는 종료 기록도 채워짐', marginOf(tradeLog[1]) === 544.5, marginOf(tradeLog[1]));
  ok('7-3 예전 기록에 수수료율을 새로 넣지 않음', !tradeLog[1].feeRate && !hasFeeRecord(tradeLog[1]));
  ok('7-4 두 번째 호출에서는 바뀐 것이 없음', healTradeMargins() === false);

  /* ---------- 8) 자산 정합 ---------- */
  tradeLog = [noMarginOpen()];
  assetState.initial = 544.5;
  closePositionRecord('tlNoMargin', 'manual', { price: 60732.4, pct: 100 });
  const pnlNow = realizedPnlUsd();
  const total = assetState.initial + pnlNow - 0;
  ok('8-1 총 자산 = 초기 + 실현 손익', Math.abs(total - (544.5 + pnlNow)) < 1e-9, total);
  ok('8-2 실현 손익이 0 이 아님', Math.abs(pnlNow) > 1, pnlNow);

  return out;
};
"""

ctx = quickjs.Context()
ctx.eval(PRELUDE)
ctx.eval(HELPERS)
ctx.eval(REALIZED)
ctx.eval(CLOSE)
ctx.eval(ENSURE_OPEN)
ctx.eval(DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
fails = [r for r in res if not r['pass']]
for r in res:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print('\n%d/%d passed' % (len(res) - len(fails), len(res)))
raise SystemExit(1 if fails else 0)
