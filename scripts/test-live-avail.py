#!/usr/bin/env python3
"""실시간 가용 자산 · 증거금 (가용자산과 증거금을 한 장부로) — 2026-12-10
   실행: python3 scripts/test-live-avail.py

   요청: 「코인앱 가용자산이랑 증거금 달라 수정해줘 / 실시간 반영으로 바꿔 가용자산을」

   확인하는 것
     1) 스냅샷이 없으면 지금까지 그대로 — 가용 = 총 자산 − 묶인 증거금 (기록 기준)
     2) 스냅샷이 있으면 가용·증거금·총 자산이 «한 장부»: 총 자산 = 가용 + 증거금 (+현물·자금)
        · 증거금 = 선물 지갑 증거금잔고(지갑 + 미실현) − 거래소 가용  ← 거래소가 실제로 묶은 금액
     3) 실시간 반영 — 스냅샷 뒤 이 앱에서 한 일이 그 위에 얹힙니다
        · 스냅샷 뒤 진입: 증거금 ↑ · 가용 ↓ (총 자산은 그대로)
        · 스냅샷 뒤 청산: 묶였던 증거금이 가용으로 복귀 + 실현 순손익 반영
        · 스냅샷 뒤 1차 익절(부분 청산): 남은 증거금만 묶이고 청산분만큼 가용 복귀
        · 실시간 미실현 손익: 가용이 가격을 따라 움직임(포지션 수가 앱·거래소에서 같을 때만)
     4) 계산기의 가용 자산(권장 증거금·비중 슬라이더·기본 증거금)도 같은 «실시간» 값
     5) 화면 — 큰 숫자 = 가용 자산(실시간), 그 아래 총 자산 − 증거금 = 가용 한 줄,
        기록 기준 값은 따로 병기 · 초기 금액·매매기록은 건드리지 않음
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


ASSET_MOD = block('/* ---------- 실시간 USD/KRW 환율', '/* ---------- 새벽 BTC 숏 시드', '환율·바이낸스·자산현황')
RISK_MOD = block('const RISK_TIERS = {', 'function renderMarginNote(', '권장 증거금')
PCT_MOD = block('function assetNow(){', '/* 계산기 수수료 줄', '증거금 비중 슬라이더')

# 계약(구조) — 가용·증거금·총 자산을 같은 장부로 계산하는 자리가 실제로 있는지
assert 'function availLiveUsd()' in HTML and 'function tiedLiveUsd()' in HTML and 'function totalLiveUsd()' in HTML, \
    '실시간 가용·증거금·총 자산 함수가 없습니다'
assert 'const asset = availLiveUsd();' in RISK_MOD, '권장 증거금이 실시간 가용 자산을 쓰지 않습니다'
assert 'function assetNow(){ const a = availLiveUsd();' in PCT_MOD, '비중 슬라이더가 실시간 가용 자산을 쓰지 않습니다'
assert 'if (typeof renderAssetCard === \'function\') renderAssetCard();' in HTML, \
    '스냅샷을 받은 뒤 자산현황을 다시 그리지 않습니다(실시간 반영 누락)'

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
const LS = {};
function store(key, val){
  if (val === undefined){ const v = LS[key]; return v === undefined ? null : JSON.parse(v); }
  LS[key] = JSON.stringify(val);
  return null;
}
function isNum(v){ return typeof v === 'number' && isFinite(v); }
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
let __toasts = [];
function toast(title, body){ __toasts.push(String(title) + ' | ' + String(body || '')); }
let __syncSchedules = 0;
function syncSchedule(){ __syncSchedules++; }
let syncApplying = false;
function syncEnabled(){ return true; }
let __renders = 0;
function renderJournal(){ __renders++; }
let __refresh = 0;
function refreshAutoMargin(){ __refresh++; }

function El(id){ this.id = id; this.innerHTML = ''; this.textContent = ''; this.className = ''; this.listeners = {}; }
El.prototype.addEventListener = function(t, f){ (this.listeners[t] = this.listeners[t] || []).push(f); };
const __els = {};
['#jAsset','#assInit','#assSave','#assFix','#assFixGo','#assWd','#assWdMemo','#assWdAdd','#assKrw','#assFxBadge','#assKrwSub','#bnLive','#bnNow']
  .forEach(s => { __els[s] = new El(s); });
function $(s){ return __els[s] || null; }
function kst(ts, withDate){
  if (!isNum(ts) || ts <= 0) return '—';
  const d = new Date(ts + 9 * 3600 * 1000);
  const p = n => (n < 10 ? '0' : '') + n;
  return (withDate ? p(d.getUTCMonth() + 1) + '.' + p(d.getUTCDate()) + ' ' : '') + p(d.getUTCHours()) + ':' + p(d.getUTCMinutes());
}
function escHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function hasFeeRecord(e){ return false; }
function roundTripFee(e){ return NaN; }
/* 현재가 — 테스트가 갈아끼우는 표 (없으면 NaN: 미실현 보정을 건너뛰는지 확인용) */
let __prices = {};
function livePriceOf(sym){ const p = __prices[sym]; return isNum(p) ? p : NaN; }
function roeOf(entry, px, side, lev){
  if (!isNum(entry) || !isNum(px) || entry <= 0) return NaN;
  const long = side !== 'short';
  return (long ? (px - entry) : (entry - px)) / entry * 100 * (lev || 1);
}
function neowaveHint(){ return ''; }
const state = { ana: null, mw: null, sym: 'BTCUSDT' };
let tradeLog = [];
"""

DRIVER = r"""
globalThis.__out = [];
const ok = (name, cond, extra) => __out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
const MIN = 60 * 1000;
const NOW = Date.now();
const round2 = v => Math.round(v * 100) / 100;
const near = (a, b) => isNum(a) && isNum(b) && Math.abs(a - b) < 0.005;

function snap(o){
  const t = {
    totalUsdt: o.total === undefined ? 1000 : o.total,
    futures: { wallet: o.wallet === undefined ? 1000 : o.wallet,
               available: o.avail === undefined ? 1000 : o.avail,
               unrealized: o.unreal === undefined ? 0 : o.unreal,
               margin: 0 },
    spot: { usdt: 0, value: o.spot === undefined ? 0 : o.spot },
    funding: { value: o.fund === undefined ? 0 : o.fund },
    realizedPnl: 0, realizedCount: 0
  };
  const pos = [];
  for (let i = 0; i < (o.positions || 0); i++) pos.push({ sym: 'X', margin: 1 });
  return { version: 1, fetchedAt: o.fetchedAt === undefined ? (NOW - 5 * MIN) : o.fetchedAt,
           days: 14, totals: t, positions: pos, openOrders: [], trades: [] };
}
const card = () => __els['#jAsset'].innerHTML;

/* 진입·청산 기록 도우미 */
function rec(o){
  return Object.assign({ id: 'r' + (tradeLog.length + 1), sym: 'BTCUSDT', code: 'BTC', side: 'long', lev: 5,
    entry: 100, stop: 95, t1: 110, t2: 120, status: 'open', margin: 200, at: NOW - 10 * MIN }, o);
}

globalThis.__run = function(){
 try {
  loadAssetState();
  fxState = { rate: 1400, at: 0, source: '', live: false, tried: false };

  /* ---------- 1) 스냅샷 없음 — 기록 기준 그대로 ---------- */
  bnLive = null; bnLoadTried = true; bnErr = ''; tradeLog = [];
  ok('1-1 스냅샷 없으면 가용 = 기록 가용 734', near(availLiveUsd(), availAsset()) && near(availLiveUsd(), 734), availLiveUsd());
  ok('1-2 증거금 = 기록 묶임 0', near(tiedLiveUsd(), 0), tiedLiveUsd());
  ok('1-3 총 자산 = 기록 총 자산 734', near(totalLiveUsd(), 734), totalLiveUsd());
  ok('1-4 기본 증거금 = 기록 가용', near(defaultMargin(), 734), defaultMargin());
  ok('1-5 계산기 가용 자산 = 기록 가용', near(assetNow(), 734), assetNow());

  /* ---------- 2) 스냅샷 · 포지션 없음 ---------- */
  bnApplySnapshot(snap({ total: 1000, wallet: 1000, avail: 1000, unreal: 0, spot: 0 }));
  ok('2-1 가용 = 거래소 가용 1000', near(availLiveUsd(), 1000), availLiveUsd());
  ok('2-2 증거금 0', near(tiedLiveUsd(), 0), tiedLiveUsd());
  ok('2-3 총 자산 1000', near(totalLiveUsd(), 1000), totalLiveUsd());
  ok('2-4 기본 증거금·계산기 가용 = 1000 (실시간)', near(defaultMargin(), 1000) && near(assetNow(), 1000), defaultMargin());
  renderAssetCard();
  let h = card();
  ok('2-5 큰 숫자 = 가용 1000.00', h.indexOf('<span class="ass-v num">1000.00</span>') >= 0, '');
  ok('2-6 «실시간» 배지', h.indexOf('ass-eq-tag">실시간</span>') >= 0, '');
  ok('2-7 포지션 없으면 «증거금 0 — 전액 가용»', h.indexOf('증거금 0 — 전액 가용') >= 0, '');
  ok('2-8 기록 기준 734 병기', h.indexOf('기록 기준') >= 0 && h.indexOf('734.00') >= 0, '');

  /* ---------- 3) 스냅샷에 포지션 — 증거금 = 지갑 + 미실현 − 가용 ---------- */
  /* 지갑 1000 · 미실현 +20 · 가용 760  →  증거금잔고 1020 · 사용 증거금 260 */
  bnApplySnapshot(snap({ total: 1020, wallet: 1000, avail: 760, unreal: 20, positions: 0 }));
  ok('3-1 증거금 = 260 (거래소 사용 증거금)', near(tiedLiveUsd(), 260), tiedLiveUsd());
  ok('3-2 가용 = 760', near(availLiveUsd(), 760), availLiveUsd());
  ok('3-3 가용 + 증거금 = 지갑 증거금잔고 1020', near(round2(availLiveUsd() + tiedLiveUsd()), 1020), availLiveUsd() + tiedLiveUsd());
  ok('3-4 총 자산 = 1020', near(totalLiveUsd(), 1020), totalLiveUsd());
  renderAssetCard();
  h = card();
  ok('3-5 카드: 총 자산 1020.00 − 증거금 260.00 = 가용', h.indexOf('증거금</span><b class="tied">260.00</b>') >= 0, '');
  ok('3-6 카드: 가용 760.00 한 줄에', h.indexOf('<span class="ass-si avail"><span>가용</span><b>760.00</b></span>') >= 0, '');
  ok('3-7 카드: 미실현 +20.00', h.indexOf('미실현 +20.00') >= 0, '');

  /* ---------- 4) 계산기 — 권장 증거금이 «실시간» 가용 기준 ---------- */
  /* 가용 760 · 2% 리스크 = 15.20 · 손절폭 5% · 5배 → 15.20 / (0.05 × 5) = 60.8 → 61 */
  const rm = riskMarginFor({ entry: 100, stop: 95, lev: 5, side: 'long' });
  ok('4-1 권장 증거금 기준 자산 = 760', near(rm.asset, 760), rm.asset);
  ok('4-2 권장 증거금 61 USDT', rm.margin === 61, rm.margin);
  ok('4-3 비중(%)도 760 기준 (61 → 8.0%)', near(Math.round(pctOfMargin(61) * 10) / 10, 8.0), pctOfMargin(61));

  /* ---------- 5) 스냅샷 뒤 진입 — 증거금 ↑ · 가용 ↓ (총 자산 그대로) ---------- */
  tradeLog = [rec({ id: 'new1', at: NOW - 1 * MIN, margin: 200 })];
  ok('5-1 새 진입 증거금이 더해짐 460', near(tiedLiveUsd(), 460), tiedLiveUsd());
  ok('5-2 가용은 200 줄어 560', near(availLiveUsd(), 560), availLiveUsd());
  ok('5-3 총 자산은 그대로 1020 (진입은 자산을 바꾸지 않음)', near(totalLiveUsd(), 1020), totalLiveUsd());
  ok('5-4 가용 + 증거금 = 1020 그대로', near(round2(availLiveUsd() + tiedLiveUsd()), 1020), '');
  ok('5-5 기본 증거금도 560 으로', near(defaultMargin(), 560), defaultMargin());

  /* ---------- 6) 스냅샷 뒤 청산 — 증거금 복귀 + 순손익 ---------- */
  /* 스냅샷 뒤에 열고 닫은 기록: 증거금은 들어왔다 나갔으니 순손익만 반영 */
  tradeLog = [rec({ id: 'new2', at: NOW - 1 * MIN, exists: 1, status: 'closed', exitAt: NOW, exitReason: 'manual',
                    roe: 10, pnl: 20, exitPrice: 102 })];
  ok('6-1 닫은 기록의 증거금은 묶이지 않음 260', near(tiedLiveUsd(), 260), tiedLiveUsd());
  ok('6-2 가용 = 760 + 순손익 20 = 780', near(availLiveUsd(), 780), availLiveUsd());
  ok('6-3 총 자산 = 1040', near(totalLiveUsd(), 1040), totalLiveUsd());

  /* ---------- 7) 스냅샷에 있던 포지션을 뒤에 청산 — 묶였던 증거금 복귀 ---------- */
  /* 지갑 1000 · 가용 700 → 사용 증거금 300 (스냅샷에 있던 포지션) */
  bnApplySnapshot(snap({ total: 1000, wallet: 1000, avail: 700, unreal: 0 }));
  tradeLog = [rec({ id: 'old1', at: NOW - 30 * MIN, margin: 300 })];
  ok('7-1 스냅샷 포지션 증거금 300', near(tiedLiveUsd(), 300), tiedLiveUsd());
  ok('7-2 가용 700', near(availLiveUsd(), 700), availLiveUsd());
  tradeLog = [rec({ id: 'old1', at: NOW - 30 * MIN, margin: 300, status: 'closed', exitAt: NOW,
                    exitReason: 'manual', roe: 10, pnl: 30, exitPrice: 102 })];
  ok('7-3 청산하면 증거금 0', near(tiedLiveUsd(), 0), tiedLiveUsd());
  ok('7-4 가용 = 700 + 300 + 30 = 1030', near(availLiveUsd(), 1030), availLiveUsd());
  ok('7-5 총 자산 = 1030', near(totalLiveUsd(), 1030), totalLiveUsd());

  /* ---------- 8) 1차 익절(부분 청산) — 남은 절반만 묶인다 ---------- */
  bnApplySnapshot(snap({ total: 1000, wallet: 1000, avail: 700, unreal: 0 }));
  tradeLog = [
    rec({ id: 'p1', at: NOW - 30 * MIN, margin: 150, tp1Hit: true }),                       /* 진행: 절반만 */
    rec({ id: 'p1c', at: NOW - 30 * MIN, margin: 150, status: 'closed', exitAt: NOW,
          exitReason: 'tp1hold', roe: 10, pnl: 15, exitPrice: 110 })                        /* 확정된 50% */
  ];
  ok('8-1 남은 증거금 150 만 묶임', near(tiedLiveUsd(), 150), tiedLiveUsd());
  ok('8-2 가용 = 700 + 150 + 15 = 865', near(availLiveUsd(), 865), availLiveUsd());

  /* ---------- 9) 실시간 미실현 — 앱·거래소 포지션 수가 같을 때만 ---------- */
  /* 스냅샷 시점: 지갑 1000 · 미실현 0 · 가용 800 → 사용 증거금 200 (스냅숏 시점 가격 = 진입가 100) */
  bnApplySnapshot(snap({ total: 1000, wallet: 1000, avail: 800, unreal: 0, positions: 1 }));
  tradeLog = [rec({ id: 'u1', at: NOW - 30 * MIN, margin: 200 })];
  __prices = { BTCUSDT: 102 };                      /* +2% × 5배 = +10% → 200 × 10% = +20 */
  ok('9-1 미실현이 늘면 가용도 늘어남 820', near(availLiveUsd(), 820), availLiveUsd());
  ok('9-2 총 자산도 1020', near(totalLiveUsd(), 1020), totalLiveUsd());
  __prices = { BTCUSDT: 98 };                       /* -2% × 5배 = -10% → -20 */
  ok('9-3 미실현이 줄면 가용도 줄어 780', near(availLiveUsd(), 780), availLiveUsd());
  __prices = {};                                    /* 현재가를 모르면 보정하지 않음(스냅샷 값 그대로) */
  ok('9-4 현재가를 모르면 스냅샷 값 800', near(availLiveUsd(), 800), availLiveUsd());
  bnApplySnapshot(snap({ total: 1000, wallet: 1000, avail: 800, unreal: 0, positions: 2 }));
  __prices = { BTCUSDT: 98 };
  ok('9-5 앱 1건 vs 거래소 2건 — 장부가 어긋나면 미실현 보정 안 함', near(availLiveUsd(), 800), availLiveUsd());
  __prices = {};

  /* ---------- 10) 초기 금액·기록은 그대로 ---------- */
  bnApplySnapshot(snap({ total: 7000, wallet: 7000, avail: 7000, unreal: 0 }));
  ok('10-1 초기 금액 734 그대로', baseAsset() === 734 && assetState.initial === 734, assetState.initial);
  ok('10-2 매매기록 그대로', tradeLog.length === 1, tradeLog.length);
  ok('10-3 실현 손익 0 그대로', near(realizedPnlUsd(), 0), realizedPnlUsd());
  ok('10-4 스냅샷 큰 가용 7000', near(availLiveUsd(), 7000), availLiveUsd());

  /* ---------- 11) 스냅샷을 지우면 기록 기준으로 복귀 ---------- */
  bnClearLive();
  ok('11-1 스냅샷 지우면 기록 기준', near(availLiveUsd(), availAsset()), availLiveUsd());
  ok('11-2 증거금도 기록 기준', near(tiedLiveUsd(), tiedMarginUsd()), tiedLiveUsd());

 } catch (e){
  __out.push({ name: '예외', pass: false, extra: String(e && e.stack || e) });
 }
 return __out.length;
};
"""

ctx = quickjs.Context()
ctx.set_memory_limit(256 * 1024 * 1024)
ctx.eval(PRELUDE + ASSET_MOD + RISK_MOD + PCT_MOD + DRIVER)
ctx.eval('__run()')
for _ in range(4000):
    if not ctx.execute_pending_job():
        break
rows = json.loads(ctx.eval('JSON.stringify(__out)'))

bad = 0
for r in rows:
    if r['pass']:
        print('PASS %s  → %s' % (r['name'], r['extra']))
    else:
        bad += 1
        print('FAIL %s  → %s' % (r['name'], r['extra']))
print('')
print('%d/%d passed' % (len(rows) - bad, len(rows)))
raise SystemExit(1 if bad else 0)
