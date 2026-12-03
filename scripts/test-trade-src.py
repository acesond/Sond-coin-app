#!/usr/bin/env python3
"""매매기록 «출처» 선택(가설 1·2·3 / 🤖 자동 / 수동·재량) 테스트 — #104.
   실행: python3 scripts/test-trade-src.py

   요청(2026-12-02, 성훈님): 「가설이나 자동을 선택할 수 있게 해줘」
     · 바이낸스·예약주문으로 자동 반영됐거나 진입 때 가설을 고르지 않은 기록도
       매매기록 카드에서 가설 1·2·3 / 자동 / 수동·재량 을 바로 고를 수 있어야 합니다.

   확인하는 것
     A. 카드마다 드롭다운이 있고, 값이 없던 예전 기록은 슬롯(h1·h2·br)·주문 출처에서 추정해 보여 준다
     B. 고르면 e.src·e.slot 이 저장되고 localStorage(→ 시트 _JournalJSON)에 그대로 실린다
     C. 자동/수동/미지정을 고르면 남아 있던 가설 슬롯이 비워진다
     D. 잘못된 값·없는 기록은 아무것도 바꾸지 않는다
"""
import json
import quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(a, b, label):
    i = HTML.find(a)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(b, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


SRC_DISPLAY = block('/* ---------- 매매기록 «출처» — 가설 1·2·3', 'function jCard(e){', '출처 표시부')
CARD = block('function jCard(e){', 'function jMoneyHtml(e, roe){', 'jCard')
SRC_WRITE = block('function setTradeSrc(id, val){', 'function startMemoEdit(btn){', '출처 저장부')

# 구조(계약) 확인
assert "['h1', '가설 1']" in SRC_DISPLAY and "['auto1', '🤖 자동']" in SRC_DISPLAY, '가설·자동 선택지가 없습니다'
assert 'data-jsrc=' in SRC_DISPLAY, '드롭다운에 data-jsrc 가 없습니다'
assert 'tradeSrcHtml(e)' in CARD, '매매기록 카드가 출처 선택을 그리지 않습니다'
assert 'e.src = v;' in SRC_WRITE and 'saveTradeLog();' in SRC_WRITE, '출처 저장이 기록 저장으로 이어지지 않습니다'
assert "e.slot = (v === 'h1' || v === 'h2' || v === 'br') ? v : '';" in SRC_WRITE, '가설 선택이 슬롯과 함께 맞춰지지 않습니다'

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
const LS = {};
function store(key, val){
  if (val === undefined){ const v = LS[key]; return v === undefined ? null : JSON.parse(v); }
  LS[key] = JSON.stringify(val); return null;
}
function isNum(v){ return typeof v === 'number' && isFinite(v); }
const SYMBOLS = [ { id:'BTCUSDT', code:'BTC', dp:1 }, { id:'ETHUSDT', code:'ETH', dp:2 } ];
function symOf(id){ return SYMBOLS.find(s => s.id === id) || SYMBOLS[0]; }
function fmtN(n, d){ return isNum(n) ? n.toFixed(d) : '—'; }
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
function kst(at, short){ return '12/02 08:45'; }
function slotLabel(){ return ''; }
function marginOf(e){ return e && isNum(parseFloat(e.margin)) ? parseFloat(e.margin) : NaN; }
function pnlUsd(){ return NaN; }
function jMoneyHtml(){ return ''; }
function jSnapHtml(){ return ''; }
function lossBoxHtml(){ return ''; }
function isLossRecord(){ return false; }
function jEtaRowHtml(){ return ''; }
function storedFeeRate(e){ return null; }
function roundTripFee(){ return NaN; }
const FEE_RATES = { taker: 0.001, maker: 0.0004 };
const FEE_MODE_LABEL = { taker: '시장가 0.10%', maker: '지정가 0.04%' };
const EXIT_REASON = { tp1hold: { kr:'1차 익절 · 2차 유지중' }, tp2: { kr:'2차 익절' }, stop: { kr:'손절' }, manual: { kr:'수동 청산' }, tp1be: { kr:'1차 익절 · 본절 종료' } };
/* 청산 사유 표기 — 1차 익절을 이미 기록한 진행 기록은 남은 50% 기준 문구 (앱과 같은 규칙) */
function exitReasonMeta(k, e){
  const base = EXIT_REASON[k] || { kr:'청산', desc:'' };
  if (!e || e.tp1Hit !== true) return base;
  if (k === 'tp1be') return { kr:'2차 본절 종료 (잔여 50%)', desc:'이미 1차 50% 익절 — 남은 50%를 본절(진입가)에 정리' };
  if (k === 'tp2')   return { kr:'2차 익절 (잔여 50%)',   desc:'이미 1차 50% 익절 — 남은 50%를 2차 목표에서 정리' };
  return base;
}
const state = { pos: {}, sym: 'BTCUSDT' };
function livePriceOf(){ return 63000; }
let __toasts = [];
function toast(t, b){ __toasts.push(String(t) + ' | ' + String(b || '')); }
let __renders = 0;
function renderJournal(){ __renders++; }
let __saves = 0;
const LOG_KEY = 'maeyo.tradeLog.v1';
let tradeLog = [];
function saveTradeLog(){ __saves++; store(LOG_KEY, tradeLog); }
"""

DRIVER = r"""
globalThis.__run = function(){
 const out = [];
 const ok = (name, cond, extra) => out.push({ name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
 const rec = (o) => Object.assign({
   id:'t1', sym:'BTCUSDT', code:'BTC', side:'long', lev:5, entry:62000,
   stop:60000, t1:64000, t2:66000, margin:700, feeMode:'taker', feeRate:0.001,
   at: 1796166414037, status:'open', memo:'', snap:null, slot:''
 }, o || {});
 const hasOpt = (html, v, l) => html.indexOf('<option value="' + v + '"') >= 0 && html.indexOf('>' + l + '</option>') >= 0;
 const selOf = html => {
   const m = /<option value="([^"]*)" selected>/.exec(html);
   return m ? m[1] : null;
 };

 try {
  /* ── A) 선택지·표시 ── */
  let card = jCard(rec());
  ok('A-1 6가지 선택지(미지정·가설1·2·3·자동·수동)', 
     hasOpt(card, '', '미지정') && hasOpt(card, 'h1', '가설 1') && hasOpt(card, 'h2', '가설 2') &&
     hasOpt(card, 'br', '가설 3') && hasOpt(card, 'auto1', '🤖 자동') && hasOpt(card, 'manual', '수동·재량'),
     card.slice(0, 120));
  ok('A-2 출처가 없으면 «미지정» 이 선택됨', selOf(card) === '', selOf(card));
  ok('A-3 미지정 카드에 저장 안내', card.indexOf('가설·자동을 고르면 시트에 함께 저장됩니다') >= 0, '');
  ok('A-4 미지정 클래스(흐린 색)', card.indexOf('jsrc-sel unset') >= 0, '');

  /* 값이 없던 예전 기록 — 슬롯에서 추정 */
  ok('A-5 슬롯 h1(가설 1) 기록은 가설 1 로 보임', selOf(jCard(rec({ slot:'h1' }))) === 'h1', selOf(jCard(rec({ slot:'h1' }))));
  ok('A-6 슬롯 h2(가설 2) 기록은 가설 2', selOf(jCard(rec({ slot:'h2' }))) === 'h2', '');
  ok('A-7 슬롯 br(가설 3) 기록은 가설 3', selOf(jCard(rec({ slot:'br' }))) === 'br', '');
  ok('A-8 슬롯 custom(내 타점) 기록은 수동·재량', selOf(jCard(rec({ slot:'custom' }))) === 'manual', '');
  ok('A-9 자동 반영(auto1) 기록은 🤖 자동', selOf(jCard(rec({ src:'auto1', slot:'' }))) === 'auto1', '');
  ok('A-10 예약주문 체결(auto1 주문) 기록도 🤖 자동',
     selOf(jCard(rec({ fromOrder:'od-a1', src:'auto1', slot:'' }))) === 'auto1', '');
  ok('A-11 저장된 src 가 슬롯보다 우선', selOf(jCard(rec({ slot:'h1', src:'manual' }))) === 'manual', '');
  ok('A-12 진행 중(open) 기록에도 드롭다운', jCard(rec({ status:'open' })).indexOf('data-jsrc="t1"') >= 0, '');

  /* ── B) 고르면 저장 ── */
  tradeLog = [rec({ id:'t1' }), rec({ id:'t2', sym:'ETHUSDT', code:'ETH', slot:'custom' })];
  __saves = 0; __renders = 0; __toasts = [];
  setTradeSrc('t1', 'h2');
  ok('B-1 src·slot 이 h2 로 저장', tradeLog[0].src === 'h2' && tradeLog[0].slot === 'h2',
     tradeLog[0].src + ' / ' + tradeLog[0].slot);
  ok('B-2 저장 시각(srcAt) 남음', isNum(tradeLog[0].srcAt) && tradeLog[0].srcAt > 0, tradeLog[0].srcAt);
  ok('B-3 saveTradeLog() 로 localStorage(→ 시트 _JournalJSON)에 실림', __saves === 1 && store(LOG_KEY)[0].src === 'h2',
     JSON.stringify(store(LOG_KEY)[0].src));
  ok('B-4 화면 다시 그림', __renders === 1, __renders);
  ok('B-5 안내 문구', (__toasts[0] || '').indexOf('출처 저장') === 0 && (__toasts[0] || '').indexOf('가설 2') >= 0, __toasts[0]);
  ok('B-6 고른 뒤 카드도 가설 2 로 표시', selOf(jCard(tradeLog[0])) === 'h2', selOf(jCard(tradeLog[0])));

  setTradeSrc('t1', 'auto1');
  ok('B-7 자동을 고르면 슬롯이 비워짐', tradeLog[0].src === 'auto1' && tradeLog[0].slot === '', tradeLog[0].slot);
  ok('B-8 자동 클래스(파란 테두리)', jCard(tradeLog[0]).indexOf('jsrc-sel auto') >= 0, '');
  ok('B-9 자동 카드엔 저장 안내가 사라짐', jCard(tradeLog[0]).indexOf('가설·자동을 고르면') < 0, '');

  setTradeSrc('t1', 'manual');
  ok('B-10 수동·재량 저장', tradeLog[0].src === 'manual' && tradeLog[0].slot === '', tradeLog[0].src);

  setTradeSrc('t2', 'br');
  ok('B-11 가설 3(br) 저장 · 슬롯도 br', tradeLog[1].src === 'br' && tradeLog[1].slot === 'br', tradeLog[1].slot);

  setTradeSrc('t2', '');
  ok('B-12 미지정으로 되돌리기', tradeLog[1].src === '' && tradeLog[1].slot === '', tradeLog[1].src);

  /* ── C) 잘못된 입력·없는 기록 ── */
  const before = JSON.stringify(tradeLog);
  setTradeSrc('t1', 'xyz');
  setTradeSrc('nope', 'h1');
  setTradeSrc('t1', null);
  ok('C-1 잘못된 값·없는 기록은 아무것도 안 바꿈', JSON.stringify(tradeLog) === before, JSON.stringify(tradeLog[0].src));
  ok('C-2 잘못된 값은 저장 문구도 없음', (__toasts[__toasts.length - 1] || '').indexOf('xyz') < 0, '');

  /* ── D) 시트에 실리는 모양(레코드 그대로) ── */
  setTradeSrc('t1', 'h1');
  const pushed = store(LOG_KEY).find(e => e.id === 't1');
  ok('D-1 기록 JSON 에 src·slot 이 함께 실림', pushed && pushed.src === 'h1' && pushed.slot === 'h1', JSON.stringify(pushed && [pushed.src, pushed.slot]));
  ok('D-2 다른 값은 그대로(margin·side)', pushed && pushed.margin === 700 && pushed.side === 'long', JSON.stringify([pushed && pushed.margin, pushed && pushed.side]));

  globalThis.__result = JSON.stringify({ results: out });
  return 1;
 } catch (e){ globalThis.__result = JSON.stringify({ results: out, fatal: String(e && (e.message || e)) + ' || ' + String(e && e.stack) }); }
};
"""

ctx = quickjs.Context()
ctx.eval(PRELUDE + SRC_DISPLAY + CARD + SRC_WRITE + DRIVER)
ctx.eval('__run()')
for _ in range(20000):
    if not ctx.execute_pending_job():
        break
raw = ctx.get('__result')
data = json.loads(raw) if raw else None
if data is None:
    print('RAW: no result')
    raise SystemExit(1)
if data.get('fatal'):
    print('FATAL:', data['fatal'][:1500])
fails = [r for r in data['results'] if not r['pass']]
for r in data['results']:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + (('  → ' + str(r['extra'])) if r['extra'] != '' else ''))
print(f"\n{len(data['results']) - len(fails)}/{len(data['results'])} passed")
raise SystemExit(1 if fails or data.get('fatal') else 0)
