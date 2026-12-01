#!/usr/bin/env python3
"""#103 초기 금액 «734 고정» 회귀 테스트.
   실행: python3 scripts/test-initial-fixed.py

   사고(2026-12-02 08:45, 성훈님): 「초기금액은 734야 자꾸 초기금액이 바뀌는데 고정좀 해」
     · 예전에는 잔액 맞추기·과거 기록 다시 계산(증거금 자동 복구·수수료 수정)이 «초기 금액(initial)»을
       같은 금액만큼 옮겨 두었고, 시트에는 그 합쳐진 기준값 하나만 올라가 보정 내역이 없는 기기는
       화면상 초기 금액이 762.06 처럼 달라 보였습니다.
     · 이제 initial 은 «사용자가 초기 금액 칸에 넣고 [저장]한 값» 하나이고, 잔액을 움직이는 모든 조정은
       잔액 보정(corr)으로만 남습니다.

   확인하는 것
     A. 구형식 저장값(initial = 시드 + 보정)을 열면 초기 금액이 734 로 고정되고 차액은 보정으로 옮겨진다
        — 총 자산(초기 + 보정 + 실현 − 출금)은 그대로.
     B. 매매기록 추가·수정·삭제, 증거금 자동 복구, 과거 기록 다시 계산, 잔액 맞추기, 출금 추가·삭제,
        보정 삭제, 새로고침을 모두 거쳐도 초기 금액은 734 그대로.
     C. 초기 금액은 사용자가 [저장]할 때만 바뀐다.
     D. 보정 내역이 200건을 넘어 정리돼도 보정 합계(= 총 자산)는 그대로.
   · 기기 간(시트 왕복) 유지 확인은 scripts/test-sync-harness.py 18·19·24·26번이 봅니다.
"""
import sys, json, quickjs

HTML = open('index.html', encoding='utf-8').read()
START = '/* ---------- 자산현황 (초기 금액'
END = '/* ---------- 새벽 BTC 숏 시드'
i, j = HTML.find(START), HTML.find(END)
assert i > 0 and j > i, '자산현황 블록을 찾지 못했습니다'
MODULE = HTML[i:j]

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
const LS = {};
function store(key, val){
  if (val === undefined){ const v = LS[key]; return v === undefined ? null : JSON.parse(v); }
  LS[key] = JSON.stringify(val); return null;
}
function isNum(v){ return typeof v === 'number' && isFinite(v); }
let __toasts = [];
function toast(t, b){ __toasts.push(String(t) + ' | ' + String(b || '')); }
let syncApplying = false, __syncSchedules = 0, __renders = 0;
function syncSchedule(){ __syncSchedules++; }
function syncEnabled(){ return true; }
function renderJournal(){ __renders++; }
function refreshAutoMargin(){}
function $(){ return null; }
function kst(){ return '2026-12-02 08:45'; }
function escHtml(s){ return String(s == null ? '' : s); }
function krwAmt(){ return ''; }
function fxBadgeTxt(){ return ''; }
function fxBadgeCls(){ return ''; }
function fxSubLine(){ return ''; }
function updateFxDisplays(){}
function hasFeeRecord(e){ return !!(e && isNum(e.feeRate) && e.feeRate > 0); }
function roundTripFee(e){ return NaN; }
function roeOf(){ return NaN; }
function livePriceOf(){ return NaN; }
let tradeLog = [];
"""

DRIVER = r"""
globalThis.__run = function(){
  const out = [];
  const ok = (name, cond, extra) => out.push({ name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
  const near = (a, b) => isNum(a) && isNum(b) && Math.abs(a - b) < 0.005;
  const KEY = 'maeyo.assetState.v1';
  const closed = (id, pnl, extra) => Object.assign({ id, sym:'BTCUSDT', status:'closed', margin:100, roe:0, pnl, at:1, exitAt:2 }, extra || {});
  const wipes = () => { Object.keys(LS).forEach(k => delete LS[k]); tradeLog = []; };
  try {
    /* ── A) 구형식 마이그레이션 ── */
    wipes();
    tradeLog = [closed('c1', 100), closed('c2', -30)];           /* 실현 70 */
    store(KEY, { initial: 762.06, withdrawals: [],                       /* 구형식: 시드 + 보정 */
                 corr: [{ id:'a1', at:1, delta:28.06, memo:'바이낸스 잔액 맞추기' }] });
    loadAssetState();
    ok('A-1 구형식 → 초기 금액 734 로 고정', near(assetState.initial, 734), assetState.initial);
    ok('A-2 화면상 초기 금액 734', near(baseAsset(), 734), baseAsset());
    ok('A-3 차액 28.06 은 잔액 보정으로', near(totalCorrections(), 28.06), totalCorrections());
    ok('A-3b 총 자산은 그대로 (762.06 + 70)', near(currentAsset(), 832.06), currentAsset());
    ok('A-4 저장 형식 2 로 다시 저장', store(KEY).fmt === 2, store(KEY).fmt);
    loadAssetState();
    ok('A-5 다시 열어도 734 · 보정 그대로', near(assetState.initial, 734) && near(totalCorrections(), 28.06),
       assetState.initial + ' / ' + totalCorrections());

    /* ── A') 보정 내역이 없는 기기(시트 기준값만 내려온 경우) ── */
    wipes();
    tradeLog = [closed('c1', 100), closed('c2', -30)];
    store(KEY, { initial: 762.06, withdrawals: [] });            /* 구형식 · 보정 내역 없음(= 그 기기가 보던 762.06) */
    loadAssetState();
    ok('A6 보정 내역 없던 기기도 초기 금액 734', near(assetState.initial, 734), assetState.initial);
    ok('A7 차액은 «초기 금액 734 고정» 보정 한 건', (assetState.corr || []).length === 1 &&
       near(assetState.corr[0].delta, 28.06) && String(assetState.corr[0].memo).indexOf('734') >= 0,
       JSON.stringify(assetState.corr));
    ok('A8 총 자산은 여전히 832.06', near(currentAsset(), 832.06), currentAsset());

    /* ── B) 어떤 경로로도 초기 금액은 안 바뀐다 ── */
    const INIT = () => near(assetState.initial, 734);
    /* 1. 잔액 맞추기 */
    const avail0 = availAsset();
    fixCurrentAsset(String(Math.round((avail0 + 15.5) * 100) / 100));
    ok('B-1 잔액 맞추기 뒤 초기 금액 734', INIT(), assetState.initial);
    ok('B-2 잔액 맞추기 뒤 총 자산 +15.50', near(currentAsset(), 832.06 + 15.5), currentAsset());
    /* 2. 출금 추가 */
    addWithdrawal({ value: '40' }, { value: '생활비' });
    ok('B-3 출금 추가 뒤 초기 금액 734', INIT(), assetState.initial);
    /* 3. 매매기록 추가(청산) */
    tradeLog = tradeLog.concat([closed('c3', 25.25)]);
    reconcileAssetFrozen();
    ok('B-4 새 청산으로 잔액만 늘고 초기 금액 734', INIT() && near(currentAsset(), 832.06 + 15.5 - 40 + 25.25), currentAsset());
    /* 4. 과거 기록 수정(수수료·손익 다시 계산) → 흡수 */
    const beforeFix = currentAsset();
    tradeLog = tradeLog.map(e => e.id === 'c1' ? Object.assign({}, e, { pnl: 130, feeRate: 0.001, fee: 1.5 }) : e);
    reconcileAssetFrozen();
    ok('B-5 과거 기록 재계산 흡수 뒤 초기 금액 734', INIT(), assetState.initial);
    ok('B-6 흡수 뒤 잔액은 그대로', near(currentAsset(), beforeFix), currentAsset());
    ok('B-7 흡수는 «과거 기록 다시 계산» 보정으로 남음',
       (assetState.corr || []).some(c => /과거 기록 다시 계산/.test(String(c.memo))), JSON.stringify((assetState.corr || []).map(c => c.memo)));
    /* 5. 증거금이 비던 기록 되살리기 */
    tradeLog = tradeLog.concat([{ id:'c4', sym:'ETHUSDT', status:'closed', roe:10, at:3, exitAt:4 }]);
    healTradeMargins();
    reconcileAssetFrozen();
    ok('B-8 증거금 자동 복구 뒤에도 초기 금액 734', INIT(), assetState.initial);
    ok('B-9 복구된 증거금 = 초기 금액(734)', near(marginOf(tradeLog.find(e => e.id === 'c4')), 734),
       marginOf(tradeLog.find(e => e.id === 'c4')));
    /* 6. 매매기록 삭제 */
    tradeLog = tradeLog.filter(e => e.id !== 'c2');
    reconcileAssetFrozen();
    ok('B-10 매매기록 삭제 뒤 초기 금액 734', INIT(), assetState.initial);
    /* 7. 보정 삭제 */
    const victim = assetState.corr[assetState.corr.length - 1];
    const beforeDel = currentAsset(), dv = +victim.delta;
    delCorrection(victim.id);
    ok('B-11 보정 삭제 뒤 초기 금액 734', INIT(), assetState.initial);
    ok('B-12 보정 삭제는 그 금액만큼만 잔액을 되돌림', near(currentAsset(), Math.round((beforeDel - dv) * 100) / 100), currentAsset());
    /* 8. 출금 삭제 */
    delWithdrawal(assetState.withdrawals[assetState.withdrawals.length - 1].id);
    ok('B-13 출금 삭제 뒤 초기 금액 734', INIT(), assetState.initial);
    /* 9. 새로고침 */
    const beforeReload = currentAsset(), corrN = (assetState.corr || []).length;
    loadAssetState();
    ok('B-14 새로고침 뒤 초기 금액 734', INIT(), assetState.initial);
    ok('B-15 새로고침 뒤 잔액·보정 내역 유지', near(currentAsset(), beforeReload) && (assetState.corr || []).length === corrN,
       currentAsset());
    /* 10. 여러 번 맞추기·되돌리기 반복 */
    for (let k = 0; k < 12; k++) fixCurrentAsset(String(Math.round((availAsset() + (k % 2 ? 3.7 : -2.1)) * 100) / 100));
    ok('B-16 맞추기 반복 12회 뒤에도 초기 금액 734', INIT(), assetState.initial);

    /* ── C) 사용자가 저장할 때만 바뀐다 ── */
    const beforeSet = currentAsset();
    setInitialAmount('800');
    ok('C-1 저장하면 800', near(assetState.initial, 800), assetState.initial);
    ok('C-2 총 자산은 차이(+66)만큼만', near(currentAsset(), Math.round((beforeSet + 66) * 100) / 100), currentAsset());
    fixCurrentAsset(String(Math.round((availAsset() + 5) * 100) / 100));
    ok('C-3 저장 뒤 잔액 맞추기는 800 을 건드리지 않음', near(assetState.initial, 800), assetState.initial);
    loadAssetState();
    ok('C-4 새로고침에도 저장한 800', near(assetState.initial, 800), assetState.initial);
    setInitialAmount('abc');
    ok('C-5 문자 입력은 거부(800 유지)', near(assetState.initial, 800), assetState.initial);
    setInitialAmount('-5');
    ok('C-6 음수 입력은 거부(800 유지)', near(assetState.initial, 800), assetState.initial);
    setInitialAmount('734');
    ok('C-7 734 로 되돌리기', near(assetState.initial, 734), assetState.initial);

    /* ── D) 보정 내역이 200건을 넘어도 합계 보존 ── */
    const many = [];
    for (let k = 0; k < 250; k++) many.push({ id:'m' + k, at:k, delta:1, memo:'맞추기' });
    const norm = normCorrections(many);
    ok('D-1 내역은 200건 이하로 정리', norm.length <= 200, norm.length);
    ok('D-2 정리해도 보정 합계 250 그대로', near(norm.reduce((a, c) => a + (+c.delta || 0), 0), 250),
       norm.reduce((a, c) => a + (+c.delta || 0), 0));
    ok('D-3 정리된 금액은 «이전 보정 합계» 한 줄로', norm[0].memo === '이전 보정 합계', norm[0].memo);

    /* ── E) 첫 실행 ── */
    wipes();
    loadAssetState();
    ok('E-1 저장값이 없어도 초기 금액 734', near(assetState.initial, 734), assetState.initial);
    ok('E-2 보정 없음 · 총 자산 734', near(totalCorrections(), 0) && near(currentAsset(), 734), currentAsset());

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
