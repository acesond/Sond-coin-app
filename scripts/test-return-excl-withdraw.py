#!/usr/bin/env python3
"""출금(원금 회수·외부 출금)을 수익률에서 빼는 테스트 — 이슈 #96 (2026-12-01)
   실행: python3 scripts/test-return-excl-withdraw.py

   · 요청: 전체는 전체 탭에서 보면 되니까, 출금은 수익률 계산에 넣지 말 것
   · 확인하는 것
     1) 잔액(총 자산)에서는 출금이 그대로 빠진다 — 초기 + 실현 손익 − 출금
     2) 순수 매매 수익률 = 실현 순손익 ÷ 초기 시드 — 출금을 넣어도·지워도·여러 건 넣어도 안 바뀐다
     3) 잔액 보정(수익률 분모에서 빠지는 몫)도 수익률을 흔들지 않는다
     4) 기간(월·주) 수익률의 분모(기간 시작 자산)에도 출금·보정이 들어가지 않는다
     5) 미실현(진행 중) 손익은 수익률에 들어가지 않고, 종료 기록만 센다
     6) 자산현황 카드·전체 탭(#jStats)이 같은 수익률을 보여 주고, 출금 내역에 '수익률 제외'가 찍힌다
     7) 출금을 기록할 때 안내 문구가 수익률은 그대로라고 알린다
     8) 구조 — 수익률 칸에 출금액이 섞이지 않는다(totalWithdrawals 는 잔액 계산에만)
"""
import json
import quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


ASSET = block('/* ---------- 자산현황 (초기 금액', '/* ---------- 새벽 BTC 숏 시드', '자산현황 블록')
PERIOD = block('/* ---------- 기간 보기: KST 기준 주(월~일)·월 묶음 ---------- */', 'function journalCards(){', '기간 모듈')
STATS = block('function renderJournalStats(cardsArg){', 'function scanPick(', '요약 카드') if 'function scanPick(' in HTML else block('function renderJournalStats(cardsArg){', 'function renderPeriodPick(){', '요약 카드')

# --- 구조(계약) 확인 ---
assert 'function currentAsset(){ return Math.round((baseAsset() + totalCorrections() + realizedPnlUsd() - totalWithdrawals()) * 100) / 100; }' in HTML, '총 자산 정의가 바뀌었습니다'
CARD = block('function renderAssetCard(){', 'function backfillSeedSnap', '자산현황 카드')
RATE_BLOCK = CARD[CARD.find('순수 매매 수익률'):CARD.find('원화 환산')]
assert '순수 매매 수익률' in CARD and 'retBase' in CARD, '자산현황 카드에 순수 매매 수익률이 없습니다'
assert 'totalWithdrawals()' not in RATE_BLOCK, '수익률 칸에 출금액이 섞였습니다'
assert "real / retBase * 100" in CARD, '수익률이 실현 손익 ÷ 초기 시드로 계산되지 않습니다'
assert '수익률 제외' in CARD, '출금 내역에 수익률 제외 표시가 없습니다'
assert '출금·보정은 들어가지 않습니다' in CARD, '출금이 수익률에서 빠진다는 안내가 없습니다'
assert '수익률은 그대로(출금 제외)' in HTML, '출금 기록 안내 문구가 없습니다'
assert '.ass-rate{' in HTML and '.ass-rate b.up' in HTML and '.ass-rate .ass-rate-s{flex:1 1 100%' in HTML, '수익률 줄 레이아웃(390px 줄바꿈)이 없습니다'
assert "const ret = (isNum(retBase) && retBase > 0 && isNum(real)) ? real / retBase * 100 : NaN;" in HTML, '수익률 계산식이 다릅니다'
assert 'function tradeReturnPct(){' in HTML and 'rateOfPnl(agg.pnl, seedBaseUsd())' in HTML, '전체 수익률 함수가 없습니다'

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
function toast(title, body){ __toasts.push(String(title) + ' | ' + String(body || '')); }
let syncApplying = false;
let __syncSchedules = 0;
function syncSchedule(){ __syncSchedules++; }
function syncEnabled(){ return true; }
let __renders = 0;
function renderJournal(){ __renders++; }
function refreshAutoMargin(){}
const __els = {};
function El(id){ this.id = id; this.innerHTML = ''; this.listeners = {}; }
El.prototype.addEventListener = function(t, f){ (this.listeners[t] = this.listeners[t] || []).push(f); };
['#jAsset','#jStats','#jPick','#assInit','#assSave','#assFix','#assFixGo','#assWd','#assWdMemo','#assWdAdd'].forEach(s => { __els[s] = new El(s); });
function $(s){ return __els[s] || null; }
function kst(at, short){ return '2026-12-01 10:00'; }
function escHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function krwAmt(){ return '약 1,200,000원'; }
function fxBadgeTxt(){ return '환율 1,400.0원'; }
function fxBadgeCls(){ return 'ass-fx live'; }
function fxSubLine(){ return ''; }
function updateFxDisplays(){}
function hasFeeRecord(e){ return e && isNum(e.feeRate); }
function feeRateOfMode(){ return 0.001; }
function roundTripFee(){ return NaN; }
function roeOf(entry, px, side, lev){ return NaN; }
function livePriceOf(){ return NaN; }
function heldTime(){ return '3일'; }
function roeTxt(v){ return isNum(v) ? (v > 0 ? '+' : '') + v.toFixed(2) + '%' : '—'; }
const JRESULT = [['all','전체'],['win','승'],['loss','패'],['open','진행중'],['closed','종료']];
const JRESULT_LABEL = { all:'결과 전체', win:'승', loss:'패', open:'진행중' };
const jFilter = { period:'all', sym:'ALL', result:'all', month:'2026-12', week:'2026-11-30' };
let tradeLog = [
  { id:'t1', sym:'BTCUSDT', status:'closed', margin:730, roe:14, pnl:102.2, feeRate:0.001, fee:1.24 },
  { id:'t2', sym:'ETHUSDT', status:'open',  margin:200, roe:NaN, pnl:NaN, entry:100, lev:5 }
];
"""

DRIVER = r"""
globalThis.__run = function(){
  const out = [];
  const ok = (name, cond, extra) => out.push({ name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
  const near = (a, b) => isNum(a) && isNum(b) && Math.abs(a - b) < 0.005;
  try {
    loadAssetState();
    /* 1) 출금이 없을 때 */
    ok('1-1 총 자산 = 734 + 60.96(11월 −40 + 12월 +100.96)', near(currentAsset(), 794.96), currentAsset());
    ok('1-2 기준 시드 734', near(baseAsset(), 734), baseAsset());
    const r0 = tradeReturnPct();
    ok('1-3 수익률 = 60.96 / 734 = +8.30%', near(r0, 60.96 / 734 * 100), r0);
    ok('1-4 진행 중 미실현은 수익률에 없음', near(r0, realizedPnlUsd() / 734 * 100), realizedPnlUsd());

    /* 2) 출금 300 을 넣어도 수익률은 그대로 */
    addWithdrawal({ value: '300' }, { value: '원금 회수' });
    ok('2-1 잔액은 494.96 으로 줄어듦', near(currentAsset(), 494.96), currentAsset());
    ok('2-2 총 출금 300', near(totalWithdrawals(), 300), totalWithdrawals());
    ok('2-3 수익률 그대로 +8.30%', near(tradeReturnPct(), r0), tradeReturnPct());
    ok('2-4 초기 시드도 그대로 734', near(baseAsset(), 734), baseAsset());
    ok('2-5 실현 손익도 그대로 60.96', near(realizedPnlUsd(), 60.96), realizedPnlUsd());
    ok('2-6 출금 안내에 수익률 그대로', (__toasts[__toasts.length - 1] || '').indexOf('수익률은 그대로(출금 제외)') >= 0, __toasts[__toasts.length - 1]);

    /* 3) 출금을 두 번 더 넣어도, 지워도 수익률은 고정 */
    addWithdrawal({ value: '150.25' }, { value: '생활비' });
    ok('3-1 출금 2건 450.25 · 잔액 344.71', near(totalWithdrawals(), 450.25) && near(currentAsset(), 344.71), JSON.stringify([totalWithdrawals(), currentAsset()]));
    ok('3-2 수익률 그대로', near(tradeReturnPct(), r0), tradeReturnPct());
    const last = assetState.withdrawals[assetState.withdrawals.length - 1];
    delWithdrawal(last.id);
    ok('3-3 출금 삭제 뒤 잔액 494.96', near(currentAsset(), 494.96), currentAsset());
    ok('3-4 출금 삭제 뒤 수익률 그대로', near(tradeReturnPct(), r0), tradeReturnPct());
    assetState.withdrawals = []; saveAssetState();
    ok('3-5 출금 0건이면 잔액 794.96', near(currentAsset(), 794.96), currentAsset());

    /* 4) 잔액 보정도 수익률을 흔들지 않는다 (보정은 분모에서 빠지는 몫) */
    fixCurrentAsset('500');
    ok('4-1 보정 뒤 가용 500 · 총 자산 700(묶인 200)', near(availAsset(), 500) && near(currentAsset(), 700), JSON.stringify([availAsset(), currentAsset()]));
    ok('4-2 보정 뒤에도 기준 시드 734', near(baseAsset(), 734) && near(assetState.initial, 734), assetState.initial);
    ok('4-3 보정 뒤에도 수익률 +8.30%', near(tradeReturnPct(), r0), tradeReturnPct());
    assetState.corr = []; saveAssetState();
    assetState.initial = 734; saveAssetState();

    /* 5) 기간(월·주) 수익률의 분모에도 출금·보정이 안 들어간다 */
    const startNoWd = periodStartAsset('month', '2026-12');
    ok('5-1 12월 시작 자산 = 시드 + 이전 누적(−40) = 694', near(startNoWd, 694), startNoWd);
    addWithdrawal({ value: '200' }, { value: '출금' });
    ok('5-2 출금을 넣어도 기간 시작 자산 그대로', near(periodStartAsset('month', '2026-12'), startNoWd), periodStartAsset('month', '2026-12'));
    ok('5-3 기간 수익률도 그대로 = 100.96 / 690', near(periodSummary(tradeLog.filter(e => periodKeyOf(e.at, 'month') === '2026-12'), 'month', '2026-12').rate,
                                      100.96 / startNoWd * 100), '');
    assetState.withdrawals = []; saveAssetState();

    /* 6) 자산현황 카드 — 수익률 줄·출금 내역 표시 */
    addWithdrawal({ value: '300' }, { value: '원금 회수' });
    renderAssetCard();
    const h = __els['#jAsset'].innerHTML;
    ok('6-1 카드에 순수 매매 수익률 +8.3%', h.indexOf('순수 매매 수익률') >= 0 && h.indexOf('+8.3%') >= 0, '');
    ok('6-2 수익률 식 = 실현 순손익 ÷ 초기 시드 734', h.indexOf('실현 순손익 +60.96 U ÷ 초기 시드 734.00 U') >= 0, '');
    ok('6-3 출금은 수익률에서 빠짐 안내', h.indexOf('출금 300.00 U는 수익률에서 빠짐(잔액에서만 −)') >= 0, '');
    ok('6-4 출금 내역 머리에 수익률 제외', h.indexOf('출금 내역 1건 · 수익률 제외') >= 0, '');
    ok('6-5 잔액 계산식은 출금을 뺀다', h.indexOf('− 총 출금') >= 0 && h.indexOf('494.96') >= 0, '');
    /* 7) 전체 탭 요약도 같은 수익률 */
    jFilter.period = 'all';
    renderJournalStats(journalCardsStub());
    const st = __els['#jStats'].innerHTML;
    ok('7-1 전체 탭 수익률 +8.3%', st.indexOf('수익률') >= 0 && st.indexOf('+8.3%') >= 0, '');
    ok('7-2 전체 탭 분모 = 초기 시드 734', st.indexOf('초기 시드 734.00 기준') >= 0, '');
    ok('7-3 전체 탭에 출금액이 안 나온다', st.indexOf('300') < 0, st.slice(0, 200));
    /* 8) 종료 기록이 없으면 수익률 없음 */
    const keep = tradeLog; tradeLog = [keep[2]];   /* 진행 중 1건만 */
    ok('8-1 종료 기록 0건이면 수익률 —', isNaN(tradeReturnPct()), tradeReturnPct());
    tradeLog = keep;
  } catch (e) {
    out.push({ name: '예외', pass: false, extra: String(e) + ' || ' + String(e && e.stack || '') });
  }
  return out;
};
"""

# 기간 테스트용 기록 — 11월에 −40, 12월에 +100.96 (수수료 포함 순손익)
DRIVER = DRIVER.replace(
    "loadAssetState();",
    """tradeLog = [
      { id:'p1', sym:'BTCUSDT', at: Date.parse('2026-11-18T10:00:00+09:00'), status:'closed', margin:800, roe:-5, pnl:-40 },
      { id:'t1', sym:'BTCUSDT', at: Date.parse('2026-12-01T10:00:00+09:00'), status:'closed', margin:730, roe:14, pnl:102.2, feeRate:0.001, fee:1.24 },
      { id:'t2', sym:'ETHUSDT', at: Date.parse('2026-12-02T10:00:00+09:00'), status:'open',  margin:200, roe:NaN, pnl:NaN, entry:100, lev:5 }
    ];
    function journalCardsStub(){ return tradeLog.slice(); }
    loadAssetState();""")

JS = PRELUDE + ASSET + PERIOD + STATS + DRIVER

ctx = quickjs.Context()
ctx.eval(JS)
results = json.loads(ctx.eval('JSON.stringify(__run())'))

failed = [r for r in results if not r['pass']]
for r in results:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + (('  → ' + r['extra']) if r['extra'] else ''))
print()
print('%d/%d passed' % (len(results) - len(failed), len(results)))
import sys
sys.exit(1 if failed else 0)
