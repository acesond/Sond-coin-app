#!/usr/bin/env python3
"""「1차 익절 · 본절 종료」(tp1be) 가격 표기 테스트.
   실행: python3 scripts/test-tp1be-label.py

   · 문제: 청산 모달과 매매기록 카드가 tp1be 를 «본절 <진입가>» 하나로만 보여,
     절반은 1차 목표(e.t1)에서 익절했다는 사실이 사라져 1차 목표가 = 진입가처럼 보였다.
   · 확인하는 것
     1) exitPxLabel — tp1be 는 «1차 <t1> · 본절 <entry>», t1 이 없으면 «본절 <entry>»
     2) tp1be 라벨의 본절가는 exitPrice 가 아니라 entry (기록 뒤 가격이 흔들려도 고정)
     3) exitQuote 의 계산(tp1be px = entry, roe = 1차 ROE 절반)은 그대로
     4) 청산 모달(openExitSheet) tp1be 행에 두 가격이 함께 뜨고 «청산 <진입가>» 는 사라짐
     5) tp2 행은 «1차 · 2차», 손절/수동 행은 기존 표기 유지
     6) 매매기록 카드(jCard) 종료 기록의 사유 줄에 두 가격이 함께 뜸
"""
import sys, re, json, quickjs

HTML = open('index.html', encoding='utf-8').read()

# 청산 계산·표기 + 청산 모달
S1 = '/* 청산 — 사유별 실현 ROE */'
E1 = 'function closePositionRecord(id, reason, opt){'
i = HTML.find(S1); j = HTML.find(E1, i)
assert i > 0 and j > i, '청산 계산·모달 블록을 찾지 못했습니다'
EXIT_MODULE = HTML[i:j]

# 매매기록 카드의 목표·도달 예상 줄 (이슈 #73) — jCard 가 jEtaRowHtml 을 부르므로 함께 올립니다
S3 = 'const jEtaMemo = {'
E3 = 'function jCard(e){'
i3 = HTML.find(S3); j3 = HTML.find(E3, i3)
assert i3 > 0 and j3 > i3, 'jEtaRowHtml 블록을 찾지 못했습니다'
JETA_MODULE = HTML[i3:j3]

# 매매기록 카드
S2 = 'function jCard(e){'
E2 = 'function jMoneyHtml(e, roe){'
i2 = HTML.find(S2); j2 = HTML.find(E2, i2)
assert i2 > 0 and j2 > i2, 'jCard 블록을 찾지 못했습니다'
JCARD_MODULE = HTML[i2:j2]

# 두 곳이 같은 표기 함수를 쓰는지(구조) 확인
assert 'exitPxLabel(k, e, v.px)' in EXIT_MODULE, '청산 모달이 exitPxLabel 을 쓰지 않습니다'
assert '청산 \' + pxOf(v.px' not in EXIT_MODULE, '청산 모달에 옛 «청산 <진입가>» 표기가 남아 있습니다'
assert 'exitPxLabel(e.exitReason, e, e.exitPrice)' in JCARD_MODULE, '매매기록 카드가 exitPxLabel 을 쓰지 않습니다'
assert 'pxLab' not in JCARD_MODULE, '매매기록 카드에 옛 pxLab 표기가 남아 있습니다'

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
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
function kst(){ return '11/28 10:00'; }
function slotLabel(){ return ''; }
function marginOf(e){ return e && isNum(parseFloat(e.margin)) ? parseFloat(e.margin) : NaN; }
function pnlUsd(){ return NaN; }
function jMoneyHtml(){ return ''; }
function jSnapHtml(){ return ''; }
function lossBoxHtml(){ return ''; }
function isLossRecord(){ return false; }
function storedFeeRate(e){
  const r = e ? parseFloat(e.feeRate) : NaN;
  return isNum(r) && r > 0 && r < 0.01 ? r : null;
}
function roundTripFee(e, rate){
  const m = marginOf(e), lev = e.lev || 5;
  return (isNum(m) && isNum(rate)) ? Math.round(m * lev * rate * 100) / 100 : NaN;
}
const FEE_RATES = { taker: 0.001, maker: 0.0004 };
const FEE_MODE_LABEL = { taker: '시장가 0.10%', maker: '지정가 0.04%' };
const EXIT_REASON = {
  tp1be: { kr:'1차 익절 · 본절 종료', desc:'절반은 1차 목표에서 익절, 남은 절반은 본절(진입가)에 정리' },
  tp2:   { kr:'2차 익절', desc:'절반은 1차, 나머지 절반은 2차 목표에서 정리' },
  stop:  { kr:'손절', desc:'손절가에 정리' },
  manual:{ kr:'수동 청산', desc:'청산 가격·비중을 직접 입력' }
};
const EXIT_ORDER = ['tp1be', 'tp2', 'stop', 'manual'];
const state = { pos: {}, sym: 'BTCUSDT' };
function savePos(){}
let __live = 63000;
function livePriceOf(){ return __live; }
let tradeLog = [];
function saveTradeLog(){}
function posOf(sym){ return state.pos && state.pos[sym]; }
function toast(){}
let __sheetHtml = '';
const __els = {};
function openSheet(html){ __sheetHtml = html; }
function closeSheet(){ __sheetHtml = ''; }
function $(s){ return __els[s] || { addEventListener(){}, onclick:null, dataset:{} }; }
function $$(){ return []; }
/* 이슈 #73 — jCard 의 목표·도달 예상 줄이 쓰는 함수(이 테스트는 청산 표기만 봅니다) */
function cacheFor(){ return { mtf:{ '1H':[], '4H':[] }, mtfAt:0 }; }
function reachEtaCtx(){ return { ok:false, why:'캔들 부족', short:'캔들 부족' }; }
function posTargetEta(o){
  return [{ key:'t1', label:'1차 목표', target:o.t1, state:'na', text:'—', short:'캔들 부족', win:'', why:'' },
          { key:'t2', label:'2차 목표', target:o.t2, state:'na', text:'—', short:'캔들 부족', win:'', why:'' }];
}
function posEtaCellHtml(r){ return '<span class="eta na">— ' + (r.short || '계산 불가') + '</span>'; }
"""

DRIVER = r"""
globalThis.__run = function(){
 const out = [];
 const ok = (name, cond, extra) => out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });

 const rec = (o) => Object.assign({
   id:'t1', sym:'BTCUSDT', code:'BTC', side:'long', lev:5, entry:62000,
   stop:60000, t1:64000, t2:66000, margin:730, feeMode:'taker', feeRate:0.001,
   at: Date.now() - 3600000, status:'open', memo:'', snap:null, slot:''
 }, o || {});

 /* ---- 1) exitPxLabel — tp1be 두 가격 ---- */
 const e1 = rec();
 ok('1-1 tp1be = «1차 64,000.0 · 본절 62,000.0»',
    exitPxLabel('tp1be', e1, e1.entry) === '1차 64,000.0 · 본절 62,000.0',
    exitPxLabel('tp1be', e1, e1.entry));
 ok('1-2 tp1be 라벨에 «청산» 접두어 없음',
    exitPxLabel('tp1be', e1, e1.entry).indexOf('청산') < 0);
 ok('1-3 tp1be 는 t1 없으면 «본절 62,000.0»',
    exitPxLabel('tp1be', rec({ t1: NaN }), 62000) === '본절 62,000.0',
    exitPxLabel('tp1be', rec({ t1: NaN }), 62000));
 ok('1-4 tp1be 본절가는 exitPrice 가 아니라 entry 로 고정',
    exitPxLabel('tp1be', e1, 62300) === '1차 64,000.0 · 본절 62,000.0',
    exitPxLabel('tp1be', e1, 62300));
 ok('1-5 tp1be px 인자 없이도 entry 로 채움',
    exitPxLabel('tp1be', e1) === '1차 64,000.0 · 본절 62,000.0');
 ok('1-6 tp2 = «1차 64,000.0 · 2차 66,000.0»',
    exitPxLabel('tp2', e1, e1.t2) === '1차 64,000.0 · 2차 66,000.0',
    exitPxLabel('tp2', e1, e1.t2));
 ok('1-7 tp2 t1 없으면 «2차 66,000.0»',
    exitPxLabel('tp2', rec({ t1: NaN }), 66000) === '2차 66,000.0',
    exitPxLabel('tp2', rec({ t1: NaN }), 66000));
 ok('1-8 손절 = «손절 60,000.0»', exitPxLabel('stop', e1, e1.stop) === '손절 60,000.0', exitPxLabel('stop', e1, e1.stop));
 ok('1-9 수동 = «현재가 63,000.0»', exitPxLabel('manual', e1, 63000) === '현재가 63,000.0', exitPxLabel('manual', e1, 63000));

 /* ---- 2) 계산은 그대로 (tp1be px = entry, roe = 1차 절반) ---- */
 const q = exitQuote(e1);
 ok('2-1 tp1be 청산가는 진입가(계산 유지)', q.tp1be.px === 62000, q.tp1be.px);
 ok('2-2 tp1be ROE = 1차 ROE(16.13%)의 절반 8.06%', Math.abs(q.tp1be.roe - 8.0645) < 0.001, q.tp1be.roe);
 ok('2-3 tp2 청산가는 2차 목표', q.tp2.px === 66000, q.tp2.px);
 ok('2-4 tp2 ROE = 1차·2차 절반씩 가중 24.19%', Math.abs(q.tp2.roe - 24.1935) < 0.001, q.tp2.roe);

 /* ---- 3) 청산 모달 — tp1be 행에 두 가격 ---- */
 state.pos = { BTCUSDT: rec() };
 tradeLog = [rec()];
 openExitSheet('BTCUSDT');
 const html = __sheetHtml;
 ok('3-1 모달 tp1be 행에 «1차 64,000.0 · 본절 62,000.0»', html.indexOf('1차 64,000.0 · 본절 62,000.0') >= 0);
 ok('3-2 모달에 «청산 62,000.0» 단독 표기 없음', html.indexOf('청산 62,000.0') < 0);
 ok('3-3 모달 tp2 행에 «1차 64,000.0 · 2차 66,000.0»', html.indexOf('1차 64,000.0 · 2차 66,000.0') >= 0);
 ok('3-4 모달 손절 행 «손절 60,000.0» 유지', html.indexOf('손절 60,000.0') >= 0);
 ok('3-5 모달 수동 행 «현재가 63,000.0» 유지', html.indexOf('현재가 63,000.0') >= 0);
 ok('3-6 tp1be ROE 표시 +8.06% 유지', html.indexOf('+8.06%') >= 0);

 /* ---- 4) 매매기록 카드 — 종료 기록 사유 줄 ---- */
 const closed1 = rec({ status:'closed', exitReason:'tp1be', exitPrice:62000, exitAt: Date.now(), roe:8.0645 });
 let card = jCard(closed1);
 ok('4-1 카드 사유에 «1차 익절 · 본절 종료»', card.indexOf('1차 익절 · 본절 종료') >= 0);
 ok('4-2 카드 사유 줄에 «1차 64,000.0 · 본절 62,000.0»', card.indexOf('1차 64,000.0 · 본절 62,000.0') >= 0);
 ok('4-3 카드 사유에 본절가는 한 번만 표기', card.split('본절 62,000.0').length - 1 === 1, card.split('본절 62,000.0').length - 1);
 const closedNoT1 = rec({ status:'closed', exitReason:'tp1be', exitPrice:62000, exitAt: Date.now(), t1: NaN, roe:0 });
 card = jCard(closedNoT1);
 ok('4-4 t1 없는 옛 기록은 «본절 62,000.0» 로 폴백', card.indexOf('본절 62,000.0') >= 0 && card.indexOf('1차 64,000.0') < 0);
 card = jCard(rec({ status:'closed', exitReason:'tp2', exitPrice:66000, exitAt: Date.now(), roe:24.1935 }));
 ok('4-5 카드 tp2 «1차 64,000.0 · 2차 66,000.0»', card.indexOf('1차 64,000.0 · 2차 66,000.0') >= 0);
 card = jCard(rec({ status:'closed', exitReason:'stop', exitPrice:60000, exitAt: Date.now(), roe:-16.129 }));
 ok('4-6 카드 손절 «손절 60,000.0» 유지', card.indexOf('손절 60,000.0') >= 0);
 card = jCard(rec({ status:'open', roe:8 }));
 ok('4-7 진행 중 카드엔 청산가 표기 없음', card.indexOf('본절 62,000.0') < 0 && card.indexOf('청산가') < 0);

 return out;
};
"""

ctx = quickjs.Context()
ctx.eval(PRELUDE)
ctx.eval(EXIT_MODULE)
ctx.eval(JETA_MODULE)
ctx.eval(JCARD_MODULE)
ctx.eval(DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
fails = [r for r in res if not r['pass']]
for r in res:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print()
print('%d/%d passed' % (len(res) - len(fails), len(res)))
sys.exit(1 if fails else 0)
