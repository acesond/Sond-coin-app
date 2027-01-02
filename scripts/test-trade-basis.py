#!/usr/bin/env python3
"""매매기록 «📈 차트 보기» 진입 근거 4종 — 저장·복원·표시 테스트 (2026-11-29 · 이슈 #34)
   실행: python3 scripts/test-trade-basis.py

   · 요청: 차트보기를 누르면 진입했던 근거도 같이 보이게 —
     멀티타임프레임 판정 · 자동 판정 · 가설 카드 · 손익비 계산기
   · 확인하는 것
     1) 스냅샷 저장 — entrySnapshot 이 ①mtf ②a1 ④rr(+hyp/check/rsi/auto)를 함께 남기고 v=2 표식
     2) 각 스냅샷 값 — mtf TF별 RSI·배열·판정 / a1 상태·3중 점검 / rr R:R·레버리지·증거금·수수료
     3) 저장·복원 — 시트로 가는 JSON 왕복(중첩 객체)에서 값이 그대로, 예전 기록도 깨지지 않음
     4) 차트보기 모달 — 네 가지 근거가 모두 나오고, 예전 스냅샷·스냅샷 없음 기록은 안내로 폴백
     5) 진입 저장 — 실제로 넣은 증거금으로 rr 을 다시 채우고 기록에 남김
     6) 표시 안전 — 긴 시나리오는 접어서(가로 넘침 방지), 텍스트는 escape
"""
import sys, re, json, quickjs

HTML = open('index.html', encoding='utf-8').read()

def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]

SNAP_MOD = block('/* ------------------------- 진입 근거 4종 스냅샷', '/* 진입 시점 근거 스냅샷 */', '4종 스냅샷')
ENTRY_MOD = block('/* 진입 시점 근거 스냅샷 */', '/* 바텀 시트 */', 'entrySnapshot')
RENDER_MOD = block('/* 매매근거 — 진입 시점에 저장한 근거를 네 가지로', 'function rplBindSheet(){', '차트보기 진입근거')
CALC_MOD = block('function splitExitCalc(p, base){', '/* 가설 카드 미니 차트', 'calcPlan + 분할 익절')
OPEN_MOD = block('function doOpenPosition(plan, memo, snap, margin, atArg){', '/* 청산 — 사유별 실현 ROE */', 'doOpenPosition')

# 계약(구조) 확인 — 저장되는 자리와 표시되는 자리가 실제로 이어져 있는지
assert 'mtf: mtfEntrySnapshot(a)' in ENTRY_MOD and 'a1: auto1EntrySnapshot(a)' in ENTRY_MOD, \
    'entrySnapshot 이 mtf·a1 스냅샷을 저장하지 않습니다'
assert 'rr: rrEntrySnapshot(plan, plan.margin)' in ENTRY_MOD, 'entrySnapshot 이 rr 스냅샷을 저장하지 않습니다'
assert 'snap: sn' in OPEN_MOD and 'sn.rr = rrEntrySnapshot(plan, mg)' in OPEN_MOD, \
    '진입 저장이 실제 증거금으로 rr 을 확정하지 않습니다'
assert "const plan = { side: o.side, entry: o.price, stop: o.stop, t1: o.t1, t2: o.t2, lev: o.lev, margin: o.margin, feeMode: 'maker' };" in HTML \
    and 'rr: rrEntrySnapshot(plan, o.margin)' in HTML and 'const snap = orderFillSnapshot(o, at);' in HTML, \
    '예약주문 체결 기록에 rr 스냅샷이 없습니다'
assert 'rplReasonHtml(e) +' in HTML, '차트보기 시트가 진입근거를 그리지 않습니다'

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function clamp(v, a, b){ return Math.max(a, Math.min(b, v)); }
function escHtml(s){
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
const SYMBOLS = [{ id:'BTCUSDT', code:'BTC', dp:1 }, { id:'DOGEUSDT', code:'DOGE', dp:5 }];
function symOf(id){ return SYMBOLS.find(s => s.id === id) || SYMBOLS[0]; }
function tradeSrcFromPlan(){ return ''; }   /* 진입 출처(#104) — test-trade-src.py 가 따로 검증 */
function tradeBasisFromSrc(v){ return (v === 'h1' || v === 'h2' || v === 'br') ? 'hyp' : (v === 'auto1' ? 'auto1' : (v === 'manual' ? 'direct' : '')); }   /* 진입근거(2026-12-31) — test-entry-basis.py 가 따로 검증 */
function fmtN(n, d){
  if (!isNum(n)) return '—';
  const s = Math.abs(n).toFixed(d), p = s.split('.');
  p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return (n < 0 ? '-' : '') + p.join('.');
}
function pxOf(v, sym){ return isNum(v) ? fmtN(v, symOf(sym).dp) : '—'; }
function kst(){ return '11/28 18:00'; }
function slotLabel(){ return '가설 1'; }
const FEE_RATES = { taker: 0.001, maker: 0.0004 };
const FEE_MODE_LABEL = { taker: '시장가 0.10%', maker: '지정가 0.04%' };
function feeModeOf(v){ return v === 'maker' ? 'maker' : 'taker'; }
function feeRateOfMode(mode){ return FEE_RATES[feeModeOf(mode)] || FEE_RATES.taker; }
function marginOf(e){ const v = e ? parseFloat(e.margin) : NaN; return isNum(v) && v > 0 ? Math.round(v * 100) / 100 : NaN; }
function autoSnapHtml(a, sym, opt){
  if (!a) return '';
  return '<div class="au"><div class="au-h">' + ((opt && opt.title) || '자동 후보') + '</div>' +
    (a.list || []).map(c => '<div class="au-i"><b>' + c.id + '</b></div>').join('') + '</div>';
}
function autoEntrySnapshot(){ return { at: 0, atr: null, waves: 0, why: '',
  list: [ { id:'a1', title:'자동 1', side:'short', entry:1, stop:2, t1:3, t2:4, r1:1, r2:2, tags:[], why:'' } ] }; }
function currentPrice(){ return 59194; }
const BARS = [{ k: '1h', label: '1H' }, { k: '4h', label: '4H' }];
let __a1 = null;
function auto1Verdict(){ return __a1; }
let __plan = null, __hyp = null;
function planFor(){ return __plan; }
function hypOf(){ return __hyp; }
const state = { sym: 'BTCUSDT', activeSlot: 'h1', bar: '1h', mtfAt: 0, ana: null, mw: null,
                pos: {}, plans: {} };
let tradeLog = [];
function saveTradeLog(){}
function savePos(){}
function renderChips(){}
function renderPbarSyms(){}
function renderPosition(){}
function renderJournal(){}
function refreshAutoMargin(){}
function toast(){}
function defaultMargin(){ return 700; }
function calcEntryPlan(){ return __plan; }
"""

DRIVER = r"""
globalThis.__run = function(){
  const out = [];
  const ok = (name, cond, extra) => out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });

  const tfs = {
    '1Dutc': { ok:true, rsiNow:25.4, trend:'down', ema20:63875, ema50:70168,
               vol:{ mult:0.72 }, div:{ bull:false, bear:false }, verdict:{ label:'순추세 숏 대기', cls:'short', code:'shortWait' } },
    '4H':    { ok:true, rsiNow:40.1, trend:'down', ema20:59933, ema50:60783,
               vol:{ mult:1.31 }, div:{ bull:true, bear:false }, verdict:{ label:'조건부 롱 대기', cls:'long', code:'longWait' } },
    '1H':    { ok:true, rsiNow:38.4, trend:'down', ema20:59467, ema50:59833,
               vol:{ mult:2.05 }, div:{ bull:false, bear:false }, verdict:{ label:'관망', cls:'neutral', code:'wait' } }
  };
  const ana = { tfs: tfs, side:'short', nS:2, nL:1, vLabel:'숏 대기',
                ev:{ short:[ { name:'자리', ok:true, text:'0.382 되돌림 도달' },
                             { name:'라인', ok:true, text:'4H EMA20 겹침' },
                             { name:'다이버전스', ok:false, text:'1H 확인봉 없음' } ] } };
  state.ana = ana; state.mtfAt = Date.UTC(2026, 10, 29, 4, 0, 0);
  state.mw = { nw: { primaryPattern:'플랫', retracePct:38.2, ruleId:'Rule 1~2',
                     timeRatioPct:62, slopeRatio:1.4, integrityStatus:'정상',
                     rules:{ w2:'pass', overlap:'pass', w3:'half' } }, waves:[{}, {}, {}] };
  const plan = { side:'short', entry:60070, stop:60890, t1:58750, t2:57260, lev:5, margin:0, feeMode:'taker' };
  __plan = plan; __hyp = { title:'가설 1 · 반등 저항 숏', kind:'short', tag:'메인',
                           why:'진입 60,070은 0.382 되돌림 · 손절 60,890은 0.618 <b>무효화</b>' };
  __a1 = { ok:true, sym:'BTCUSDT', price:59194, side:'short', sideKr:'숏',
           h:{ entry:59620, stop:60310, t1:58750, t2:57900 }, n:3, label:'타점 도달', cls:'a1-hit',
           reason:'hit', title:'🔵 자동 1 타점 도달 (3/3)', easy:'자리·라인·다이버전스가 모두 겹쳤습니다.',
           checks:[ { name:'자리', ok:true, text:'현재가 59,194 · 진입가 59,620와 0.71% 차이' },
                    { name:'라인', ok:true, text:'진입가 = 4H 현재 레그 0.618 되돌림' },
                    { name:'다이버전스', ok:true, text:'1H 하락 다이버전스 확인' } ],
           gapPct:-0.7148, inZone:true, rrE1:1.72, rrE2:3.42, rrN1:1.6, rrN2:3.1, rrOk:true, rText:'0.618 되돌림' };

  /* ---- 1) 손익비 계산기 스냅샷 ---- */
  const rr = rrEntrySnapshot(plan, 725);
  ok('1-1 1차 손익비 1.61:1', rr.r1 === 1.61, rr.r1);
  ok('1-2 2차 손익비 3.43:1', rr.r2 === 3.43, rr.r2);
  ok('1-3 손절 폭 1.37%', rr.riskPct === 1.37, rr.riskPct);
  ok('1-4 상태 «2차만 3:1»', rr.status && rr.status.big === '2차만 3:1', rr.status && rr.status.big);
  ok('1-5 레버리지·증거금·수수료', rr.lev === 5 && rr.margin === 725 && rr.fee === 3.63, [rr.lev, rr.margin, rr.fee]);
  ok('1-6 수수료 모드 저장', rr.feeMode === 'taker');
  const rrNoMg = rrEntrySnapshot(plan, null);
  ok('1-7 증거금 없으면 margin·fee 는 null (기록 안 깨짐)', rrNoMg.margin === null && rrNoMg.fee === null);

  /* ---- 2) 멀티 타임프레임 스냅샷 ---- */
  const mtf = mtfEntrySnapshot(ana);
  ok('2-1 TF 3개 저장', mtf.items.length === 3, mtf.items.map(i => i.bar).join(','));
  ok('2-2 1D 방향·RSI·판정', mtf.items[0].bar === '1D' && mtf.items[0].role === '방향' &&
     mtf.items[0].rsi === 25.4 && mtf.items[0].trend === 'down' && mtf.items[0].label === '순추세 숏 대기');
  ok('2-3 4H 다이버전스 문구', mtf.items[1].div === '상승 다이버전스', mtf.items[1].div);
  ok('2-4 거래량 배수 저장', mtf.items[2].vol === 2.05, mtf.items[2].vol);
  ok('2-5 근거 수·종합 라벨', mtf.n === 2 && mtf.otherN === 1 && mtf.label === '숏 대기');
  ok('2-6 데이터 없는 TF 는 ok:false 로 저장', mtfEntrySnapshot({ tfs:{ '1Dutc':{}, '4H':tfs['4H'], '1H':tfs['1H'] } }).items[0].ok === false);

  /* ---- 3) 자동 판정 스냅샷 ---- */
  const a1 = auto1EntrySnapshot(ana);
  ok('3-1 상태·타점 도달', a1.ok && a1.label === '타점 도달' && a1.n === 3 && a1.reason === 'hit');
  ok('3-2 3중 점검 3개', a1.checks.length === 3 && a1.checks[0].ok === true);
  ok('3-3 진입가 기준 손익비', a1.rrE1 === 1.72 && a1.rrE2 === 3.42);
  ok('3-4 자동 1 타점 저장', a1.entry === 59620 && a1.stop === 60310 && a1.t1 === 58750 && a1.t2 === 57900);
  __a1 = { ok:false, why:'4H 모노웨이브가 3개 미만 — 아직 읽을 구조가 없습니다' };
  const a1no = auto1EntrySnapshot(ana);
  ok('3-5 계산 불가도 이유만 남기고 안 깨짐', a1no.ok === false && /모노웨이브/.test(a1no.why));
  __a1 = null;
  ok('3-6 판정 없음(null)도 안 깨짐', auto1EntrySnapshot(ana).ok === false);
  __a1 = { ok:true, sym:'BTCUSDT', price:59194, side:'short', sideKr:'숏',
           h:{ entry:59620, stop:60310, t1:58750, t2:57900 }, n:3, label:'타점 도달', cls:'a1-hit',
           reason:'hit', title:'🔵 자동 1 타점 도달 (3/3)', easy:'모두 겹쳤습니다.',
           checks:[ { name:'자리', ok:true, text:'현재가 59,194 · 진입가 59,620와 0.71% 차이' },
                    { name:'라인', ok:true, text:'진입가 = 4H 현재 레그 0.618 되돌림' },
                    { name:'다이버전스', ok:true, text:'1H 하락 다이버전스 확인' } ],
           gapPct:-0.7148, inZone:true, rrE1:1.72, rrE2:3.42, rrOk:true, rText:'0.618 되돌림' };

  /* ---- 4) entrySnapshot — 네 가지를 한 번에 ---- */
  const snap = entrySnapshot(Object.assign({}, plan, { margin: 725 }));
  ok('4-1 버전 표식 v=2', snap.v === 2, snap.v);
  ok('4-2 저장된 네 가지', !!snap.mtf && !!snap.a1 && !!snap.hyp && !!snap.rr);
  ok('4-3 가설 카드 값', snap.hyp.title === '가설 1 · 반등 저항 숏' && snap.hyp.entry === 60070 &&
     snap.hyp.stop === 60890 && snap.hyp.t1 === 58750 && snap.hyp.t2 === 57260);
  ok('4-4 3중 점검 유지', snap.check && snap.check.n === 2 && snap.check.items.length === 3);
  ok('4-5 RSI·bar 유지', snap.rsi['1D'] === 25.4 && snap.bar === '1H');
  ok('4-6 손익비는 계산기(마진 미입력) 기준', snap.rr.entry === 60070 && snap.rr.r1 === 1.61);

  /* ---- 5) 시트 동기화 JSON 왕복 ---- */
  const wire = JSON.stringify({ action:'save', journal:[ { id:'t1', sym:'BTCUSDT', side:'short',
    entry:60070, stop:60890, t1:58750, t2:57260, lev:5, margin:725, at:1, status:'open', snap:snap } ] });
  const back = JSON.parse(wire).journal[0].snap;
  ok('5-1 왕복 뒤 mtf 값 유지', back.mtf.items[1].rsi === 40.1 && back.mtf.items[1].div === '상승 다이버전스');
  ok('5-2 왕복 뒤 a1 값 유지', back.a1.label === '타점 도달' && back.a1.checks[2].ok === true);
  ok('5-3 왕복 뒤 rr 값 유지', back.rr.r1 === 1.61 && back.rr.margin === 725);
  ok('5-4 Apps Script cleanEntry_ 방식(키 전부 복사)에도 살아남음',
     (function(){ const o = Object.assign({}, JSON.parse(wire).journal[0]).snap; return o.v === 2 && o.a1.n === 3; })());

  /* ---- 6) 차트보기 모달 — 네 가지 근거 표시 ---- */
  const rec = { id:'t1', sym:'BTCUSDT', code:'BTC', side:'short', lev:5, entry:60070, stop:60890,
                t1:58750, t2:57260, margin:725, feeMode:'taker', feeRate:0.001,
                at: Date.now() - 3600000, status:'closed', exitReason:'stop', exitPrice:60890,
                exitAt: Date.now(), roe:-6.83, memo:'되돌림 숏 — 무효선 이탈로 손절', snap:snap };
  let html = rplReasonHtml(rec);
  ok('6-1 ① 멀티 타임프레임 판정', html.indexOf('① 멀티 타임프레임 판정') >= 0);
  ok('6-2 TF 행 1D/4H/1H', html.indexOf('>1D<') >= 0 && html.indexOf('>4H<') >= 0 && html.indexOf('>1H<') >= 0);
  ok('6-3 배열 표기', html.indexOf('하락 배열') >= 0);
  ok('6-4 2 자동 판정 + 상태 3/3', html.indexOf('② 자동 판정') >= 0 && html.indexOf('타점 도달 3/3') >= 0);
  ok('6-5 자동 3중 점검 문구', html.indexOf('자리') >= 0 && html.indexOf('0.71% 차이') >= 0);
  ok('6-6 ③ 가설 카드 + 목표가', html.indexOf('③ 가설 카드') >= 0 && html.indexOf('1차 목표') >= 0 && html.indexOf('58,750.0') >= 0);
  ok('6-7 핵심 시나리오는 접어서(가로 넘침 방지)', html.indexOf('<details class="rc-det">') >= 0 && html.indexOf('<div class="rc-scn">') >= 0);
  ok('6-8 ④ 손익비 계산기 + R:R', html.indexOf('④ 손익비 계산기') >= 0 && html.indexOf('1.61:1') >= 0 && html.indexOf('3.43:1') >= 0);
  ok('6-9 레버리지·증거금·수수료', html.indexOf('5배') >= 0 && html.indexOf('725.00 USDT') >= 0 && html.indexOf('-3.63') >= 0);
  ok('6-10 3:1 판정 배지', html.indexOf('2차만 3:1') >= 0);
  ok('6-11 NEoWave 참고 유지', html.indexOf('🌊 NEoWave 참고') >= 0);
  ok('6-12 메모 유지', html.indexOf('되돌림 숏 — 무효선 이탈로 손절') >= 0);
  ok('6-13 스냅샷은 «진입 시점 저장값»으로 표기', html.indexOf('진입 시점 저장값') >= 0);
  ok('6-14 자동 후보 저장값 접기', html.indexOf('자동 후보 1·2·3 저장값') >= 0);

  /* ---- 7) 예전 스냅샷(이전 버전) — 안 깨지고 폴백 ---- */
  const oldSnap = { price:60070, bar:'1H', at:1,
    hyp:{ title:'가설 1 · 반등 저항 숏', kind:'short', why:'예전 설명' },
    plan:{ side:'short', entry:60070, stop:60890, t1:58750, t2:57260, lev:5 },
    check:{ side:'short', n:2, total:3, items:[ { name:'자리', ok:true, text:'x' } ], label:'숏 대기' },
    rsi:{ '1D':25.4, '4H':40.1, '1H':38.4 } };
  const oldRec = { id:'t2', sym:'BTCUSDT', code:'BTC', side:'short', lev:5, entry:60070, stop:60890,
                   t1:58750, t2:57260, margin:500, feeMode:'taker', at:1, status:'closed',
                   exitReason:'stop', exitPrice:60890, exitAt:2, roe:-6.83, memo:'', snap:oldSnap };
  let oh = rplReasonHtml(oldRec);
  ok('7-1 이전 버전 표식', oh.indexOf('이전 버전 저장값') >= 0);
  ok('7-2 RSI 만 남은 ① 폴백', oh.indexOf('이전 버전') >= 0 && oh.indexOf('25.4') >= 0);
  ok('7-3 ② 미저장 안내', oh.indexOf('자동 1 판정을 저장하지 않았습니다') >= 0);
  ok('7-4 ③ 가설 카드 값은 plan 으로 폴백', oh.indexOf('③ 가설 카드') >= 0 && oh.indexOf('60,890.0') >= 0);
  ok('7-5 ④ 는 기록 값으로 계산', oh.indexOf('기록된 진입·손절·목표로 계산') >= 0 && oh.indexOf('1.61:1') >= 0);
  ok('7-6 예전 스냅샷도 3중 점검 표시', oh.indexOf('자리') >= 0 && oh.indexOf('x') >= 0);

  /* ---- 8) 스냅샷 없는 기록 ---- */
  const bare = { id:'t3', sym:'BTCUSDT', code:'BTC', side:'long', lev:5, entry:58000, stop:57200,
                 t1:59600, t2:61000, margin:400, feeMode:'maker', at:1, status:'closed',
                 exitReason:'tp2', exitPrice:61000, exitAt:2, roe:25.86, memo:'',
                 reason:'수동 메모 근거', basis:'4H 지지 반등', hyp:{ title:'가설 2 · 지지 롱' } };
  let bh = rplReasonHtml(bare);
  ok('8-1 스냅샷 없음 안내', bh.indexOf('스냅샷 없이 기록') >= 0);
  ok('8-2 옛 reason/basis/hyp 활용', bh.indexOf('수동 메모 근거') >= 0 && bh.indexOf('4H 지지 반등') >= 0 && bh.indexOf('가설 2 · 지지 롱') >= 0);
  ok('8-3 ④ 손익비는 기록 값으로', bh.indexOf('④ 손익비 계산기') >= 0 && bh.indexOf('기록된 진입·손절·목표로 계산') >= 0);
  ok('8-4 롱 R:R 1차 2.00:1', bh.indexOf('2.00:1') >= 0, bh.slice(0, 0));

  /* ---- 9) 시드 기록(가장 오래된 스냅샷) ---- */
  const seedSnap = { price:62000, bar:'1H', at:1,
    hyp:{ title:'가설 1 · 상위 저항 숏', kind:'short' },
    plan:{ side:'short', entry:62000, stop:63700, t1:60770, t2:59800, lev:5 },
    check:{ side:'short', n:1, total:3, items:[] }, rsi:{ '1D':32.5, '4H':59.6, '1H':64.8 } };
  const sh = rplReasonHtml({ id:'seed', sym:'BTCUSDT', code:'BTC', side:'short', lev:5, margin:730,
                             entry:62000, stop:63700, t1:60770, t2:59800, feeMode:'taker', at:1,
                             status:'closed', exitReason:'tp2', exitPrice:59800, exitAt:2, roe:13.83,
                             seed:true, memo:'', snap:seedSnap });
  ok('9-1 시드 가설·목표', sh.indexOf('가설 1 · 상위 저항 숏') >= 0 && sh.indexOf('59,800.0') >= 0);
  ok('9-2 시드 R:R 1차 0.72:1', sh.indexOf('0.72:1') >= 0);

  /* ---- 10) 표시 안전 ---- */
  const evil = Object.assign({}, rec, { snap: JSON.parse(JSON.stringify(snap)) });
  evil.snap.hyp.why = '<script>alert(1)</script>' + '아주 긴 시나리오 '.repeat(200);
  const eh = rplReasonHtml(evil);
  ok('10-1 시나리오 텍스트 escape', eh.indexOf('<script>') < 0 && eh.indexOf('&lt;script&gt;') >= 0);
  ok('10-2 긴 시나리오는 details 안에', /<details class="rc-det">[\s\S]*rc-scn[\s\S]*아주 긴 시나리오/.test(eh));
  ok('10-3 390px 레이아웃용 min-width:0 클래스 사용', eh.indexOf('class="rc-px"') >= 0 && eh.indexOf('class="rc-rr"') >= 0);

  /* ---- 11) 진입 저장 — 실제 증거금으로 rr 확정 ---- */
  tradeLog = [];
  doOpenPosition(plan, '메모', snap, 500, 1700000000000);
  const saved = tradeLog[0];
  ok('11-1 기록 저장', !!saved && saved.status === 'open');
  ok('11-2 실제 증거금 500 으로 rr 재계산', saved.snap.rr.margin === 500 && saved.snap.rr.fee === 2.5,
     [saved.snap.rr.margin, saved.snap.rr.fee]);
  ok('11-3 스냅샷 네 가지 그대로', !!saved.snap.mtf && !!saved.snap.a1 && !!saved.snap.rr && saved.snap.v === 2);
  ok('11-4 R:R 은 진입가 기준 그대로', saved.snap.rr.r1 === 1.61 && saved.snap.rr.r2 === 3.43);

  return out;
};
"""

ctx = quickjs.Context()
ctx.set_memory_limit(400 * 1024 * 1024)
ctx.eval(PRELUDE)
ctx.eval(CALC_MOD)
ctx.eval(SNAP_MOD)
ctx.eval(ENTRY_MOD)
ctx.eval(RENDER_MOD)
ctx.eval(OPEN_MOD)
ctx.eval(DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
fails = [r for r in res if not r['pass']]
for r in res:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print()
print('%d/%d passed' % (len(res) - len(fails), len(res)))
sys.exit(1 if fails else 0)
