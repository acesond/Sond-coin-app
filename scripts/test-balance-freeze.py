#!/usr/bin/env python3
"""#101 회귀 — 맞춘 잔액 고정 + «실현 손익을 초기 금액에 맞춤».
   실행: python3 scripts/test-balance-freeze.py

   사고(2026-12-02 01:49, 성훈님): 「잔액을 맞춰놓으면 자꾸 바뀌네」
     · 잔액은 저장값이 아니라 «기록에서 매번 다시 계산»되므로, 지난 기록의 증거금이 자동 복구되거나
       (#99·#100) 수수료·손익이 고쳐지고, 시트 사본과 합쳐지면 맞춰 둔 잔액까지 같이 움직였습니다.
     · 그리고 「실현손익을 초기금액에 맞춰서 해줘」 — 초기 금액 + 실현 손익 − 출금 = 잔액이
       한 줄로 맞아떨어지게(잔액 맞추기 조정을 실현 손익에 넣어) 보여 달라는 요청.

   확인하는 것
     A. 맞춘 잔액이  새로고침 · 시트 사본 병합 · 증거금 자동 복구 · 수수료/손익 수정 에 흔들리지 않는다
     B. 새 거래 청산 · 새 출금 은 그대로 잔액을 움직인다(정당한 변동)
     C. 맞추기 전에 있던 기록을 지워도 잔액은 그대로(이미 그때 손익으로 고정)
     D. 실현 손익 = 매매 손익 + 잔액 맞추기 → 초기 금액 + 실현 손익 − 출금 = 잔액 (항상)
     E. 자동 보정 내역(«과거 기록 다시 계산»)이 남고, 초기 금액(시드)·순수 매매 수익률 분모는 그대로
     F. 증거금 자동 복구의 마지막 안전값은 «보정이 섞인 기준값»이 아니라 «초기 금액(시드)»
"""
import json
import quickjs

HTML = open('index.html', encoding='utf-8').read()

START = '/* ---------- 자산현황 (초기 금액'
END = '/* ---------- 새벽 BTC 숏 시드'
i, j = HTML.find(START), HTML.find(END)
assert i > 0 and j > i, '자산현황 블록을 찾지 못했습니다'
MODULE = HTML[i:j]


def block(a, b, label):
    x = HTML.find(a)
    assert x > 0, label + ' 시작점을 찾지 못했습니다'
    y = HTML.find(b, x)
    assert y > x, label + ' 끝점을 찾지 못했습니다'
    return HTML[x:y]


CARD = block('function renderAssetCard(){', 'function backfillSeedSnap', '자산현황 카드')

# --- 계약(구조) 확인 ---
assert 'function assetAnchorOf(){' in MODULE, '맞춘 잔액 앵커가 없습니다'
assert 'function assetFrozenDrift(){' in MODULE, '고정 차이 계산이 없습니다'
assert 'function reconcileAssetFrozen(){' in MODULE, '고정 흡수가 없습니다'
assert '과거 기록 다시 계산 자동 보정' in MODULE, '자동 보정 표시가 없습니다'
assert 'assetState.anchor = assetAnchorOf();' in HTML, '맞추기·초기금액 저장이 앵커를 만들지 않습니다'
assert 'if (typeof reconcileAssetFrozen === \'function\') reconcileAssetFrozen();' in HTML, \
    '기록 저장·동기화 뒤 흡수 호출이 없습니다'
assert 'anchor: assetState.anchor || null' in HTML, '시트 자산 반영이 앵커를 지웁니다'
assert "const realAll = Math.round((real + adj) * 100) / 100;" in CARD, '실현 손익 = 매매 + 잔액 맞추기가 없습니다'
assert '초기 <b class="num">\' + base.toFixed(2)' in CARD and '− 총 출금' in CARD, '잔액 계산식이 다릅니다'
assert '실현 손익 = 매매 손익' in CARD, '실현 손익 내역 줄이 없습니다'

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
const LS = {};
function store(key, val){
  if (val === undefined){ const v = LS[key]; return v === undefined ? null : JSON.parse(v); }
  LS[key] = JSON.stringify(val); return null;
}
function isNum(v){ return typeof v === 'number' && isFinite(v); }
let __toasts = []; function toast(t, b){ __toasts.push(String(t) + ' | ' + String(b || '')); }
let syncApplying = false, __syncSchedules = 0, __renders = 0;
function syncSchedule(){ __syncSchedules++; }
function syncEnabled(){ return true; }
function renderJournal(){ __renders++; }
function refreshAutoMargin(){}
const __els = {};
function El(id){ this.id = id; this.innerHTML = ''; this.listeners = {}; }
El.prototype.addEventListener = function(t, f){ (this.listeners[t] = this.listeners[t] || []).push(f); };
['#jAsset','#assInit','#assSave','#assFix','#assFixGo','#assWd','#assWdMemo','#assWdAdd'].forEach(s => { __els[s] = new El(s); });
function $(s){ return __els[s] || null; }
function kst(at, short){ return '2026-12-02 01:49'; }
function escHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function krwAmt(){ return '약 1,300,000원'; }
function fxBadgeTxt(){ return '환율 1,400.0원'; }
function fxBadgeCls(){ return 'ass-fx'; }
function fxSubLine(){ return ''; }
function updateFxDisplays(){}
const FEE_RATES = { taker: 0.001, maker: 0.0004 };
function hasFeeRecord(e){ return !!e && isNum(e.feeRate) && e.feeRate > 0 && e.feeRate < 0.01; }
function roundTripFee(e){
  const m = parseFloat(e && e.margin), lev = parseInt(e && e.lev, 10) || 5, r = parseFloat(e && e.feeRate);
  if (!isNum(m) || m <= 0 || !isNum(r)) return NaN;
  return Math.round(m * lev * r * 100) / 100;
}
function roeOf(){ return NaN; }
function livePriceOf(){ return NaN; }

/* 성훈님 시트와 같은 모양 — 11/24 시드 + 12/01 까지 종료 기록 5건, 그중 하나는 증거금이 비어 있음.
   pnl 이 비어 있는 기록은 «증거금 × ROE − 수수료»로 매번 다시 계산됩니다(바뀌기 쉬운 값). */
const T = s => Date.parse(s + '+09:00');
let tradeLog = [
  { id:'seed-btc',    sym:'BTCUSDT', status:'closed', margin:730,    lev:5, entry:62000, roe:13.83, pnl:100.96, at:T('2026-11-24T01:00:00'), exitAt:T('2026-11-24T12:00:00') },
  { id:'tl-near',     sym:'NEARUSDT',status:'closed', margin:407.8,  lev:5, entry:2.92,   roe:-17.123, pnl:-69.83, at:T('2026-11-24T20:59:00'), exitAt:T('2026-11-25T01:57:00') },
  { id:'tl-doge',     sym:'DOGEUSDT',status:'closed', margin:725.89, lev:5, entry:0.05705,roe:-3.9439,feeRate:0.001, fee:3.63, pnl:-28.63, at:T('2026-11-27T11:13:00'), exitAt:T('2026-11-27T18:49:00') },
  { id:'tl-btc-nopnl',sym:'BTCUSDT', status:'closed', margin:433.43, lev:5, entry:58315.9,roe:16.6807,feeRate:0.001, at:T('2026-11-30T17:39:00'), exitAt:T('2026-12-01T03:32:00'), exitPrice:59625, memo:'시트 사본 — pnl 이 비어 계산으로 잡히는 건' },
  { id:'tl-sol',      sym:'SOLUSDT', status:'closed', margin:837.01, lev:5, entry:73.63,  roe:21.0512,pnl:176.2, feeRate:0.0004, fee:1.67, at:T('2026-11-27T10:41:00'), exitAt:T('2026-11-30T19:41:00') },
  { id:'tl-open',     sym:'ETHUSDT', status:'open',   margin:200,    lev:5, entry:1754.47, at:T('2026-12-01T23:00:00') }
];
"""

DRIVER = r"""
globalThis.__run = function(){
  const out = [];
  const ok = (name, cond, extra) => out.push({ name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
  const near = (a, b) => isNum(a) && isNum(b) && Math.abs(a - b) < 0.005;
  const r2 = v => Math.round(v * 100) / 100;
  const rec = id => tradeLog.find(e => e.id === id);
  /* 화면 계산식 그대로 — 초기 금액 + 실현 손익(= 매매 손익 + 잔액 맞추기) − 출금 = 잔액 */
  const shownReal = () => r2(realizedPnlUsd() + totalCorrections());
  const identity = () => near(baseAsset() + shownReal() - totalWithdrawals(), currentAsset());
  const autoAdj = () => (assetState.corr || []).filter(c => /자동 보정/.test(String(c.memo || ''))).length;
  try {
    /* ── 0) 맞추기 전 — 기록 합계로 계산(예전 그대로) ── */
    loadAssetState();
    const real0 = realizedPnlUsd(), total0 = currentAsset(), avail0 = availAsset(), tied0 = tiedMarginUsd();
    ok('0-1 맞추기 전에도 계산식이 맞는다', identity(), JSON.stringify([baseAsset(), shownReal(), totalWithdrawals(), currentAsset()]));
    ok('0-2 맞추기 전 실현 손익 = 매매 손익', near(shownReal(), real0), shownReal());
    ok('0-3 앵커 없음(맞추기 전)', !assetState.anchor);
    ok('0-4 진행 중 증거금만큼 가용이 작다', near(avail0, total0 - tied0), JSON.stringify([avail0, total0, tied0]));

    /* ── 1) 잔액 맞추기 — 이때의 기록을 앵커로 고정 ── */
    const target1 = r2(avail0 + 12);                  /* 바이낸스 앱 가용 잔액이 앱보다 12 U 많음 */
    fixCurrentAsset(String(target1));
    const total1 = r2(target1 + tied0);
    ok('1-1 가용이 입력값', near(availAsset(), target1), availAsset());
    ok('1-2 총 자산 = 가용 + 묶인 증거금', near(currentAsset(), total1), currentAsset());
    ok('1-3 실현 손익 = 매매 손익 + 잔액 맞추기 12', near(shownReal(), r2(real0 + 12)), shownReal());
    ok('1-4 초기 금액(시드)은 그대로 734', near(baseAsset(), 734), baseAsset());
    ok('1-4b 맞추기가 초기 금액(initial)을 건드리지 않음', near(assetState.initial, 734), assetState.initial);
    ok('1-5 앵커에 종료 기록 5건', !!assetState.anchor && assetState.anchor.pnlIds.length === 5, assetState.anchor && assetState.anchor.pnlIds.length);
    ok('1-6 맞춘 직후 고정 차이 0', near(assetFrozenDrift(), 0), assetFrozenDrift());
    ok('1-7 계산식 유지', identity(), JSON.stringify([baseAsset(), shownReal(), totalWithdrawals(), currentAsset()]));
    renderAssetCard();
    const h1 = __els['#jAsset'].innerHTML;
    ok('1-8 카드 식이 「초기 + 실현 손익 − 총 출금」', h1.indexOf('초기 <b class="num">734.00</b>') >= 0 && h1.indexOf('− 총 출금') >= 0, '');
    ok('1-9 실현 손익 내역(매매 + 잔액 맞추기)이 보인다', h1.indexOf('실현 손익 = 매매 손익') >= 0 && h1.indexOf('잔액 맞추기') >= 0, '');
    ok('1-10 지난 기록 고정 안내', h1.indexOf('지난 기록 고정') >= 0, '');
    ok('1-11 초기 금액 고정 안내(🔒)', h1.indexOf('🔒 초기 금액 고정') >= 0, '');

    /* ── 2) 지난 기록 치유 — 증거금이 비던 기록이 채워져 손익이 다시 계산돼도 잔액·실현 손익 그대로 ── */
    const real2 = realizedPnlUsd(), corr2 = autoAdj();
    const healed = JSON.parse(JSON.stringify(tradeLog));
    healed.forEach(e => { if (e.id === 'tl-btc-nopnl') delete e.margin; });   /* 시트 사본에 증거금이 비어 내려온 상황 */
    tradeLog = healed;
    healTradeMargins();                                                       /* 초기 금액(시드)로 되살림 */
    reconcileAssetFrozen();
    ok('2-1 증거금이 되살아남', isNum(marginOf(rec('tl-btc-nopnl'))), marginOf(rec('tl-btc-nopnl')));
    ok('2-2 손익이 실제로 다시 계산됨', !near(realizedPnlUsd(), real2), realizedPnlUsd() + ' vs ' + real2);
    ok('2-3 잔액 그대로', near(currentAsset(), total1), currentAsset());
    ok('2-4 실현 손익 그대로', near(shownReal(), r2(real0 + 12)), shownReal());
    ok('2-5 초기 금액(시드) 그대로 734', near(baseAsset(), 734) && near(assetState.initial, 734), assetState.initial);
    ok('2-6 자동 보정 1건 남음', autoAdj() === corr2 + 1, autoAdj());
    ok('2-7 계산식 유지', identity(), JSON.stringify([baseAsset(), shownReal(), totalWithdrawals(), currentAsset()]));

    /* ── 3) 과거 기록의 손익이 다시 계산돼도(시트 사본이 이김·수수료 수정) 잔액 그대로 ── */
    rec('tl-btc-nopnl').pnl = 80;                       /* 다른 기기 사본이 이겨 pnl 이 바뀐 상황 */
    reconcileAssetFrozen();
    ok('3-1 pnl 이 바뀌어도 잔액 그대로', near(currentAsset(), total1), currentAsset());
    ok('3-2 실현 손익도 그대로', near(shownReal(), r2(real0 + 12)), shownReal());
    rec('tl-doge').feeRate = 0.0004;                    /* 수수료율 수정 → 순손익만 달라짐 */
    rec('tl-doge').fee = roundTripFee(rec('tl-doge'));
    reconcileAssetFrozen();
    ok('3-3 수수료가 바뀌어도 잔액 그대로', near(currentAsset(), total1), currentAsset());
    ok('3-4 수수료 수정도 자동 보정으로 흡수(3건)', autoAdj() === corr2 + 3, autoAdj());

    /* ── 4) 자동 보정이 쌓여도 두 번 흡수하지 않는다(무한 반복 방지) ── */
    ok('4-1 흡수 뒤 다시 계산하면 0', near(assetFrozenDrift(), 0) && near(reconcileAssetFrozen(), 0), reconcileAssetFrozen());
    const before4 = assetState.initial, corr4 = (assetState.corr || []).length;
    reconcileAssetFrozen();
    ok('4-2 값이 더 움직이지 않는다', assetState.initial === before4 && (assetState.corr || []).length === corr4, assetState.initial);

    /* ── 5) 새 거래 청산·새 출금은 잔액을 움직인다(정당한 변동) ── */
    const t5 = currentAsset(), s5 = shownReal(), corr5 = autoAdj();
    tradeLog = tradeLog.concat([{ id:'tl-new', sym:'BNBUSDT', status:'closed', margin:446.89, lev:5, entry:549.15,
      roe:6.287, feeRate:0.0004, fee:0.89, pnl:28.1, at:Date.parse('2026-12-02T00:30:00+09:00'), exitAt:Date.parse('2026-12-02T01:20:00+09:00') }]);
    reconcileAssetFrozen();
    ok('5-1 새 청산만큼 잔액이 늘어남', near(currentAsset(), r2(t5 + 28.1 - 0.89)), currentAsset());
    ok('5-2 실현 손익도 같이 늘어남', near(shownReal(), r2(s5 + 28.1 - 0.89)), shownReal());
    ok('5-3 새 청산은 자동 보정을 만들지 않음', autoAdj() === corr5, autoAdj());
    addWithdrawal({ value: '50' }, { value: '생활비' });
    reconcileAssetFrozen();
    ok('5-4 출금만큼 잔액이 줄어듦', near(currentAsset(), r2(t5 + 28.1 - 0.89 - 50)), currentAsset());
    ok('5-5 실현 손익은 출금에 안 흔들림', near(shownReal(), r2(s5 + 28.1 - 0.89)), shownReal());
    ok('5-6 계산식 유지', identity(), '');

    /* ── 6) 맞추기 전 기록을 지워도 잔액은 그대로 ── */
    const t6 = currentAsset(), s6 = shownReal();
    tradeLog = tradeLog.filter(e => e.id !== 'tl-near');
    reconcileAssetFrozen();
    ok('6-1 지운 뒤에도 잔액 그대로', near(currentAsset(), t6), currentAsset());
    ok('6-2 실현 손익 그대로', near(shownReal(), s6), shownReal());

    /* ── 7) 새로고침 — 저장값 그대로(앵커 유지) ── */
    const t7 = currentAsset(), s7 = shownReal(), i7 = assetState.initial, c7 = (assetState.corr || []).length;
    loadAssetState();
    ok('7-1 새로고침 뒤 잔액 그대로', near(currentAsset(), t7), currentAsset());
    ok('7-2 새로고침 뒤 실현 손익 그대로', near(shownReal(), s7), shownReal());
    ok('7-3 새로고침 뒤 앵커 유지', !!assetState.anchor, '');
    ok('7-4 새로고침 뒤 보정 내역 유지', (assetState.corr || []).length === c7 && near(assetState.initial, i7), assetState.initial);

    /* ── 8) 다시 맞추기 — 그때 잔액이 새 기준(이전 자동 보정은 흡수됨) ── */
    const target8 = r2(availAsset() + 3);
    fixCurrentAsset(String(target8));
    ok('8-1 다시 맞추면 가용이 그 값', near(availAsset(), target8), availAsset());
    ok('8-2 초기 금액(시드) 그대로 734', near(baseAsset(), 734), baseAsset());
    ok('8-3 맞춘 직후 고정 차이 0', near(assetFrozenDrift(), 0), assetFrozenDrift());
    ok('8-4 계산식 유지', identity(), '');

    /* ── 9) 초기 금액 저장 — 시드만 바뀌고 잔액은 그 차이만큼 ── */
    const before9 = currentAsset();
    setInitialAmount('700');
    ok('9-1 시드 700', near(baseAsset(), 700), baseAsset());
    ok('9-2 잔액은 시드 차이(−34)만큼', near(currentAsset(), r2(before9 - 34)), currentAsset());
    ok('9-3 계산식 유지', identity(), '');
    ok('9-4 앵커 새로 잡힘', near(reconcileAssetFrozen(), 0), '');

    /* ── 10) 잔액 보정 삭제 — 그 차액만큼만 움직인다 ── */
    const last = assetState.corr[assetState.corr.length - 1];
    const before10 = currentAsset(), d10 = +last.delta;
    delCorrection(last.id);
    ok('10-1 삭제한 보정만큼 잔액이 돌아감', near(currentAsset(), r2(before10 - d10)), currentAsset());
    ok('10-2 계산식 유지', identity(), '');

    /* ── 11) 증거금 자동 복구의 마지막 안전값 = 초기 금액(시드) ── */
    const seedNow = baseAsset();
    const bare = { id:'tl-bare', sym:'XRPUSDT', status:'open', lev:5, entry:0.95, at:Date.parse('2026-12-02T01:00:00+09:00') };
    tradeLog = tradeLog.concat([bare]);
    ok('11-1 보정이 섞인 기준값이 아니라 시드', near(guessMarginFor(bare), seedNow), guessMarginFor(bare) + ' vs ' + seedNow);
    ok('11-2 시트 기준값(초기 + 보정)과는 다르다', Math.abs(syncEffectiveInit() - seedNow) > 0.005, syncEffectiveInit() + ' / ' + seedNow);
    ok('11-3 증거금 복구가 초기 금액을 안 바꿈', near(assetState.initial, seedNow), assetState.initial);

    /* ── 12) 진행 중 포지션이 있어도 가용 기준으로 맞춘다 ── */
    const avail12 = availAsset(), tied12 = tiedMarginUsd();
    ok('12-1 묶인 증거금이 있음', tied12 > 0, tied12);
    const target12 = r2(avail12 + 5);
    fixCurrentAsset(String(target12));
    ok('12-2 가용이 입력값', near(availAsset(), target12), availAsset());
    ok('12-3 총 자산은 가용 + 묶인 증거금', near(currentAsset(), r2(availAsset() + tiedMarginUsd())), currentAsset());
    ok('12-4 계산식 유지', identity(), '');

    /* ── 13) 잔액을 흔들 수 있는 경로 전수 — 동기화가 앵커를 지우지 않는지(구조) ── */
    ok('13-1 앵커는 저장값에 들어간다', store('maeyo.assetState.v1').anchor && store('maeyo.assetState.v1').anchor.pnlIds.length > 0, '');
    globalThis.__result = JSON.stringify({ results: out });
    return 1;
  } catch (e){ globalThis.__result = JSON.stringify({ results: out, fatal: String(e && (e.message || e)) + ' || ' + String(e && e.stack) }); }
};
"""

ctx = quickjs.Context()
ctx.eval(PRELUDE + MODULE + DRIVER)
ctx.eval('__run()')
for _ in range(50000):
    if not ctx.execute_pending_job():
        break
raw = ctx.get('__result')
data = json.loads(raw) if raw else None
if data is None:
    print('RAW: no result')
    raise SystemExit(1)
if data.get('fatal'):
    print('FATAL:', data['fatal'][:2000])
fails = [r for r in data['results'] if not r['pass']]
for r in data['results']:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + (('  → ' + str(r['extra'])) if r['extra'] != '' else ''))
print(f"\n{len(data['results']) - len(fails)}/{len(data['results'])} passed")
raise SystemExit(1 if fails or data.get('fatal') else 0)
