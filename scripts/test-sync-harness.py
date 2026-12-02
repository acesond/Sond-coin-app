#!/usr/bin/env python3
"""구글 시트 동기화 클라이언트(index.html 안 sync 모듈)를 가짜 서버로 돌려 보는 테스트.
   실행: python3 scripts/test-sync-harness.py
   · index.html 에서 sync 모듈 블록만 떼어 내, DOM/localStorage/fetch를 흉내 낸 환경에서 돌립니다."""
import re, sys, json, quickjs

HTML = open('index.html', encoding='utf-8').read()

# 증거금 되살리기 헬퍼(#99·#100) — syncApply 가 시트 사본을 합친 뒤에도 증거금이 비지 않게 씀
H0 = HTML.find('function marginOf(e){')
H1 = HTML.find('/* 수수료 반영 순손익', H0)
assert H0 > 0 and H1 > H0, '증거금 헬퍼 블록을 찾지 못했습니다'
HELPERS = HTML[H0:H1]

START = '/* ========================= 구글 시트 자동 동기화'
END = '/* 진입 시점 근거 스냅샷 */'
i = HTML.find(START)
j = HTML.find(END, i)
assert i > 0 and j > i, 'sync 모듈 블록을 찾지 못했습니다'
MODULE = HTML[i:j]

PRELUDE = r"""
globalThis.window = globalThis;
globalThis.addEventListener = function(){};
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
const __timers = []; let __tid = 1;
globalThis.setTimeout = function(fn, ms){ const id = __tid++; __timers.push({id, fn, ms: ms||0}); return id; };
globalThis.clearTimeout = function(id){ const k = __timers.findIndex(t => t.id === id); if (k >= 0) __timers.splice(k,1); };
function flushTimers(){
  let n = 0;
  while (__timers.length && n < 50){ const t = __timers.shift(); n++; try { t.fn(); } catch(e){ __log.push('timer error: ' + e.message); } }
  return n;
}
const __log = [];
function El(id){ this.id = id; this.innerHTML = ''; this.className = ''; this.title = ''; this.textContent = '';
  this.classList = { contains(){ return false; }, add(){}, remove(){}, toggle(){} };
  this.listeners = {}; }
El.prototype.addEventListener = function(t, f){ (this.listeners[t] = this.listeners[t] || []).push(f); };
El.prototype.setAttribute = function(){};
El.prototype.appendChild = function(){};
El.prototype.closest = function(){ return null; };
El.prototype.focus = function(){};
const __els = {};
['#syncPillTop','#syncPillJournal','#jSyncNote','#pgJournalN','#jHint','#jList','#jAsset'].forEach(s => { __els[s] = new El(s); });
globalThis.document = {
  head: { appendChild(script){
    const src = String(script.src || '');
    const m = /callback=([A-Za-z0-9_$]+)/.exec(src);
    Promise.resolve().then(function(){
      if (!m) { script.onerror && script.onerror(); return; }
      const fn = globalThis[m[1]];
      if (typeof fn === 'function') fn(srvGet());
    });
  } },
  body: { classList: { add(){}, remove(){} }, contains(){ return true; } },
  activeElement: null,
  createElement(tag){ return { tagName: String(tag).toUpperCase(), src: '', onerror: null, parentNode: null }; },
  querySelector(s){ return __els[s] || null; },
  addEventListener(){}
};
const $ = s => __els[s] || null;
function store(key, val){
  if (val === undefined){ const raw = localStorage[key]; return raw ? JSON.parse(raw) : undefined; }
  localStorage[key] = JSON.stringify(val); return val;
}
const localStorage = {};
function isNum(v){ return typeof v === 'number' && isFinite(v); }

/* 가짜 Apps Script 서버 */
const SRV = { updatedAt: 0, journal: [], orders: [], ordersUpdatedAt: 0, asset: { initial: 734, withdrawals: [] }, mode: 'ok', jsonp: 'ok', saves: [], pulls: 0, legacyOrders: false };
const clone = o => JSON.parse(JSON.stringify(o));
function srvGet(){ SRV.pulls++; const d = { ok:true, schema:1, updatedAt: SRV.updatedAt || 1, count: SRV.journal.length, journal: clone(SRV.journal), asset: clone(SRV.asset) };
  if (!SRV.legacyOrders){ d.orders = clone(SRV.orders); d.ordersUpdatedAt = SRV.ordersUpdatedAt; d.orderCount = SRV.orders.length; }
  return d; }
function srvPost(body){
  SRV.saves.push(clone(body));
  const base = Number(body.baseUpdatedAt);
  const stale = !body.force && isFinite(base) && SRV.updatedAt > 0 && SRV.updatedAt > base + 1500;
  if (stale) return { ok:false, error:'stale', reason:'stale', updatedAt: SRV.updatedAt, count: SRV.journal.length, journal: clone(SRV.journal), asset: clone(SRV.asset), orders: clone(SRV.orders), ordersUpdatedAt: SRV.ordersUpdatedAt };
  SRV.journal = clone(body.journal || []); SRV.asset = clone(body.asset || SRV.asset);
  if (Array.isArray(body.orders)){ SRV.orders = clone(body.orders); SRV.ordersUpdatedAt = Date.now(); }
  SRV.updatedAt = Date.now();
  return { ok:true, updatedAt: SRV.updatedAt, count: SRV.journal.length, journal: clone(SRV.journal), asset: clone(SRV.asset), orders: clone(SRV.orders), ordersUpdatedAt: SRV.ordersUpdatedAt, orderCount: SRV.orders.length };
}
function mkRes(data){ return { ok:true, status:200, text(){ return Promise.resolve(JSON.stringify(data)); } }; }
globalThis.fetch = function(url, opt){
  opt = opt || {};
  if (SRV.mode === 'down') return Promise.reject(new TypeError('Failed to fetch'));
  if (!opt.method || opt.method === 'GET'){
    if (String(url).indexOf('callback=') >= 0) return Promise.reject(new TypeError('CORS'));
    if (SRV.mode === 'corsget') return Promise.reject(new TypeError('Failed to fetch'));
    return Promise.resolve(mkRes(srvGet()));
  }
  if (opt.mode === 'no-cors'){ srvPost(JSON.parse(opt.body)); return Promise.resolve({ ok:true, status:0, type:'opaque', text(){ return Promise.resolve(''); } }); }
  if (SRV.mode === 'corspost') return Promise.reject(new TypeError('Failed to fetch'));
  return Promise.resolve(mkRes(srvPost(JSON.parse(opt.body))));
};

/* 앱 쪽 스텁 */
const LOG_KEY = 'maeyo.tradeLog.v1', ASSET_KEY = 'maeyo.assetState.v1', SEED_DEL_KEY = 'maeyo.seedDeleted.v1';
const __render = { journal:0, auto:0, badge:0 };
function renderJournal(){ __render.journal++; }
function refreshAutoMargin(){ __render.auto++; }
function updateJournalBadges(){ __render.badge++; }
let tradeLog = [];
let assetState = { fmt: 2, initial: 734, withdrawals: [] };
const ORDERS_KEY = 'maeyo.orders.v1';
let orderLog = [];
function saveOrdersRaw(){ store(ORDERS_KEY, orderLog); }
function saveOrders(){ saveOrdersRaw(); renderOrderMini(); renderOrders(); try { if (!syncApplying) syncSchedule(); } catch (e) {} }
function renderOrders(){ __render.orders = (__render.orders || 0) + 1; }
function renderOrderMini(){ __render.ordersMini = (__render.ordersMini || 0) + 1; }
function symOf(s){ return { code: String(s || '').replace('USDT', '').slice(0, 4), dp: 2 }; }
function feeModeOf(v){ return v === 'taker' ? 'taker' : 'maker'; }
function isOrderTestNoise(o){
  if (!o) return true;
  const note = String(o.note || '');
  if (o.status === 'pending') return /^\s*테스트/.test(note);
  return /테스트|검증/.test(note);
}
function saveTradeLog(){ store(LOG_KEY, tradeLog); updateJournalBadges(); syncSchedule(); }
function saveAssetState(){ store(ASSET_KEY, assetState); if (typeof syncMarkAssetPending === 'function') syncMarkAssetPending(); if (!syncApplying) syncSchedule(); }
const SEED = { id:'seed-btc-20261124-62000', sym:'BTCUSDT', code:'BTC', side:'short', lev:5, margin:730,
  entry:62000, stop:63700, t1:60770, t2:59800, at:1795449600000, status:'closed', exitReason:'tp2',
  exitAt:1795489200000, exitPrice:59800, roe:13.83, pnl:100.96, seed:true, memo:'시드' };
const ENTRY2 = { id:'tl-test-1', sym:'ETHUSDT', code:'ETH', side:'long', lev:5, margin:100,
  entry:3000, stop:2900, t1:3200, t2:3300, at:1795600000000, status:'open', memo:'' };
function badge(){ const e = __els['#syncPillTop']; return { cls: e.className, txt: e.innerHTML.replace(/<[^>]+>/g,'') }; }
function reset(opt){
  Object.keys(localStorage).forEach(k => delete localStorage[k]);
  SRV.updatedAt = 0; SRV.journal = []; SRV.asset = { initial: 734, withdrawals: [] };
  SRV.orders = []; SRV.ordersUpdatedAt = 0; SRV.legacyOrders = false;
  SRV.mode = 'ok'; SRV.jsonp = 'ok'; SRV.saves = []; SRV.pulls = 0;
  __timers.length = 0; __log.length = 0;
  tradeLog = [clone(SEED)]; assetState = { fmt: 2, initial: 734, withdrawals: [] };
  orderLog = [];
  syncBusy = false; syncApplying = false; clearTimeout(syncTimer); syncTimer = null;
  syncState = { kind:'idle', at:0, msg:'' };
  if (opt && opt.serverHasSeed){ SRV.journal = [clone(SEED)]; SRV.updatedAt = 1795500000000; }
  if (opt && opt.serverBumps && SRV.updatedAt > 0) SRV.updatedAt += 60000;
}
const __out = [];
const T0J = 1795500000000;
function ok(name, cond, extra){ __out.push({ name, pass: !!cond, extra: extra === undefined ? '' : extra }); }
async function pump(n){ for (let i = 0; i < (n || 12); i++){ await Promise.resolve(); } }
/* 자산 모듈 스텁 — 초기 금액(시드)과 보정을 따로 두는 형식(#103). 계산 자체는 test-asset-adjust.py 가 봅니다 */
const ASSET_FMT = 2;
function baseAsset(){ return Math.round((isNum(parseFloat(assetState.initial)) ? parseFloat(assetState.initial) : 734) * 100) / 100; }
function totalCorrections(){ return Math.round(((Array.isArray(assetState.corr) ? assetState.corr : []).reduce((a, c) => a + (+c.delta || 0), 0)) * 100) / 100; }
function syncEffectiveInit(){ return Math.round((baseAsset() + totalCorrections()) * 100) / 100; }
/* 맞춘 잔액 고정 헬퍼(#101) — 불린 횟수만 세는 스텁(계산 자체는 test-balance-freeze.py 가 봅니다) */
let __anchor = 0, __reconcile = 0;
function assetAnchorOf(){ __anchor++; return { at: Date.now(), pnlSum: 0, pnlIds: ['STUB'], wdSum: 0, wdIds: [] }; }
function reconcileAssetFrozen(){ __reconcile++; return 0; }
"""

DRIVER = r"""
globalThis.__run = async function(){
 try {
  /* 1) 첫 진입 — 서버에 시드 1건, 이 기기에도 같은 시드 → pull+merge 후 push */
  reset({ serverHasSeed: true });
  syncInit();
  flushTimers();
  await pump(30);
  ok('1-1 첫 동기화 성공 배지', badge().cls.indexOf('ok') >= 0, badge().txt);
  ok('1-2 서버 기록 1건 유지', SRV.journal.length === 1, SRV.journal.map(e => e.id).join(','));
  ok('1-3 자산 734 유지', SRV.asset.initial === 734, SRV.asset.initial);
  ok('1-4 기록 화면 다시 그려짐', __render.journal > 0, __render.journal);
  ok('1-5 updatedAt 저장', syncLastTs() > 0, syncLastTs());

  /* 2) 이 기기에서 새 진입 → 저장 후 자동 push */
  reset({ serverHasSeed: true });
  store(SYNC_TS_KEY, 1795500000000);          /* 1단계에서 맞춘 상태로 가정 */
  tradeLog = [clone(SEED), clone(ENTRY2)];
  saveTradeLog();
  flushTimers();
  await pump(30);
  ok('2-1 서버에 2건 저장', SRV.journal.length === 2, SRV.journal.map(e => e.id).join(','));
  ok('2-2 새 기록 id 포함', SRV.journal.some(e => e.id === 'tl-test-1'), '');
  ok('2-3 동기화됨 배지', badge().cls.indexOf('ok') >= 0, badge().txt);

  /* 3) 다른 기기가 먼저 저장(stale) → 합친 뒤 강제 저장 */
  reset({ serverHasSeed: true });
  store(SYNC_TS_KEY, 1795500000000);
  const closedRemote = Object.assign(clone(ENTRY2), { status:'closed', exitReason:'tp2', exitAt:1795700000000, exitPrice:3300, roe:50, pnl:50 });
  SRV.journal = [clone(SEED), closedRemote];
  SRV.updatedAt = 1795500000000 + 60000;      /* 내가 아는 시각보다 앞서 있음 */
  tradeLog = [clone(SEED), clone(ENTRY2)];    /* 이 기기엔 아직 진행 중 */
  saveTradeLog();
  flushTimers();
  await pump(40);
  const e2 = SRV.journal.find(e => e.id === 'tl-test-1');
  ok('3-1 stale 뒤 청산본으로 합쳐짐', e2 && e2.status === 'closed', e2 && e2.status);
  ok('3-2 서버 기록 2건 유지', SRV.journal.length === 2, SRV.journal.length);
  ok('3-3 동기화됨 배지', badge().cls.indexOf('ok') >= 0, badge().txt);

  /* 4) GET이 CORS로 막힘 → JSONP로 pull */
  reset({ serverHasSeed: true });
  SRV.mode = 'corsget';
  syncInit();
  flushTimers();
  await pump(40);
  ok('4-1 JSONP 우회로 pull 성공', SRV.pulls > 0 && SRV.journal.length === 1, 'pulls=' + SRV.pulls);
  ok('4-2 동기화됨 배지', badge().cls.indexOf('ok') >= 0, badge().txt);

  /* 5) 서버 완전 다운 → 실패 배지, 로컬 기록 유지 */
  reset({ serverHasSeed: true });
  SRV.mode = 'down';
  tradeLog = [clone(SEED), clone(ENTRY2)];
  syncInit();
  flushTimers();
  await pump(40);
  ok('5-1 실패 배지', badge().cls.indexOf('err') >= 0, badge().txt);
  ok('5-2 로컬 기록 2건 그대로', tradeLog.length === 2, tradeLog.length);
  ok('5-3 시트 쓰기 없음', SRV.saves.length === 0, SRV.saves.length);

  /* 6) 시드를 지운 기기 → 지운 시드는 다시 올리지 않음 */
  reset({ serverHasSeed: true });
  store(SEED_DEL_KEY, ['seed-btc-20261124-62000']);
  store(SYNC_TS_KEY, 1795500000000);
  tradeLog = [clone(ENTRY2)];
  saveTradeLog();
  flushTimers();
  await pump(30);
  ok('6-1 서버에 시드 없음', !SRV.journal.some(e => e.id === 'seed-btc-20261124-62000'), SRV.journal.map(e => e.id).join(','));
  ok('6-2 내 기록은 올라감', SRV.journal.some(e => e.id === 'tl-test-1'), '');

  /* 7) 자산 수정 → 자동 push */
  reset({ serverHasSeed: true });
  store(SYNC_TS_KEY, 1795500000000);
  assetState = { initial: 1000, withdrawals: [{ id:'wd1', at:1795600000000, usd: 50, memo:'출금' }] };
  saveAssetState();
  flushTimers();
  await pump(30);
  ok('7-1 서버 자산 반영', SRV.asset && SRV.asset.initial === 1000 && SRV.asset.withdrawals.length === 1,
     JSON.stringify(SRV.asset));

  /* 8) POST 응답이 CORS로 막힘 — no-cors로 보내고 pull로 확인 */
  reset({ serverHasSeed: true });
  store(SYNC_TS_KEY, 1795500000000);
  SRV.mode = 'corspost';
  tradeLog = [clone(SEED), clone(ENTRY2)];
  saveTradeLog();
  flushTimers();
  await pump(50);
  ok('8-1 no-cors 전송으로 서버 저장', SRV.journal.length === 2, SRV.journal.map(e => e.id).join(','));
  ok('8-2 동기화됨 배지', badge().cls.indexOf('ok') >= 0, badge().txt);

  /* 9) 가짜 테스트 기록 숙청 — 폰이 새 버전을 여는 순간 localStorage·시트에서 함께 사라지고 다시 안 올라감 */
  reset({});
  store(SYNC_TS_KEY, 1795500000000);
  const T_WIN  = { id:'t-win', sym:'BTCUSDT', code:'BTC', side:'short', lev:5, margin:100, entry:62000,
    stop:63000, t1:60000, t2:59800, at:1795500000000, status:'closed', exitReason:'tp2', roe:88.7, memo:'테스트 승' };
  const T_LOSS = { id:'t-loss', sym:'ETHUSDT', code:'ETH', side:'long', lev:5, margin:100, entry:1700,
    stop:1600, t1:1800, t2:1900, at:1795500000000, status:'closed', exitReason:'stop', roe:-8.82, memo:'테스트 패' };
  const T_OPEN = { id:'t-open', sym:'SOLUSDT', code:'SOL', side:'short', lev:5, margin:50, entry:72,
    stop:76, t1:68, t2:64, at:1795600000000, status:'open', memo:'테스트 진행' };
  const T_BTC  = { id:'tl17955490867980uya', sym:'BTCUSDT', code:'BTC', side:'long', lev:5, margin:200,
    entry:60200, stop:59700, t1:61200, t2:61700, at:1795549086798, status:'closed', exitReason:'stop', roe:-4.15, memo:'' };
  const T_MEMO = { id:'tl-old-fake-77', sym:'XRPUSDT', code:'XRP', side:'long', lev:5, margin:10,
    entry:0.9, stop:0.88, t1:0.95, t2:1, at:1795300000000, status:'closed', exitReason:'stop', roe:-2, memo:'테스트' };
  const fakes = [T_WIN, T_LOSS, T_OPEN, T_BTC, T_MEMO];
  SRV.journal = [clone(SEED)].concat(fakes.map(clone));
  SRV.updatedAt = 1795500000000;
  tradeLog = [clone(SEED)].concat(fakes.map(clone));
  syncInit();
  flushTimers();
  await pump(50);
  ok('9-1 이 기기에서 가짜 5건 삭제', tradeLog.length === 1 && tradeLog[0].id === SEED.id,
     tradeLog.map(e => e.id).join(','));
  ok('9-2 시트에서도 가짜 5건 삭제', SRV.journal.length === 1 && SRV.journal[0].id === SEED.id,
     SRV.journal.map(e => e.id).join(','));
  const dset9 = Array.from(deletedIdSet());
  ok('9-3 지운 목록에 5건 기록', fakes.every(f => dset9.indexOf(f.id) >= 0), dset9.join(','));

  /* 10) 다른 기기에서 지운 기록은 이 기기에서도 사라지고 되살아나지 않음 */
  reset({});
  const T0 = 1795500000000;
  store(SYNC_TS_KEY, T0);
  store(SYNC_SEEN_KEY, [SEED.id, ENTRY2.id]);     /* 지난번엔 둘 다 시트에 있었음 */
  SRV.journal = [clone(SEED)];                   /* 그 사이 다른 기기가 tl-test-1을 삭제·저장 */
  SRV.updatedAt = T0 + 60000;
  tradeLog = [clone(SEED), clone(ENTRY2)];
  syncInit();
  flushTimers();
  await pump(50);
  ok('10-1 다른 기기 삭제가 이 기기에 반영', !tradeLog.some(e => e.id === ENTRY2.id), tradeLog.map(e => e.id).join(','));
  ok('10-2 다시 올라가지 않음', !SRV.journal.some(e => e.id === ENTRY2.id), SRV.journal.map(e => e.id).join(','));
  ok('10-3 지운 목록에 기록', deletedIdSet().has(ENTRY2.id), Array.from(deletedIdSet()).join(','));

  /* 11) 서버에 아직 남아 있어도 지운 기록은 pull 때 걸러짐(옛 복사본 부활 방지) */
  reset({});
  store(SYNC_TS_KEY, 1795500000000);
  store(DEL_KEY, [ENTRY2.id]);
  SRV.journal = [clone(SEED), clone(ENTRY2)];
  SRV.updatedAt = 1795500000000;
  tradeLog = [clone(SEED)];
  syncNow();
  await pump(50);
  ok('11-1 이 기기에 되살아나지 않음', !tradeLog.some(e => e.id === ENTRY2.id), tradeLog.map(e => e.id).join(','));
  ok('11-2 시트에서도 정리됨', !SRV.journal.some(e => e.id === ENTRY2.id), SRV.journal.map(e => e.id).join(','));

  /* ---------- 예약주문 ↔ 시트 동기화 ---------- */
  const J6 = [clone(SEED),
    { id:'j2', sym:'XRPUSDT', code:'XRP', side:'short', lev:5, margin:100, entry:0.957, stop:0.98, t1:0.93, t2:0.9, at:T0J-90000000, status:'closed', exitReason:'tp2', exitAt:T0J-80000000, exitPrice:0.93, roe:14.1 },
    { id:'j3', sym:'XRPUSDT', code:'XRP', side:'long', lev:5, margin:100, entry:0.91, stop:0.89, t1:0.94, t2:0.96, at:T0J-140000000, status:'closed', exitReason:'tp2', exitAt:T0J-130000000, exitPrice:0.94, roe:16.4 },
    { id:'j4', sym:'NEARUSDT', code:'NEAR', side:'long', lev:5, margin:100, entry:2.92, stop:2.85, t1:3.0, t2:3.06, at:T0J-230000000, status:'closed', exitReason:'tp1be', exitAt:T0J-220000000, exitPrice:3.0, roe:13.7 },
    { id:'j5', sym:'DOGEUSDT', code:'DOGE', side:'short', lev:5, margin:100, entry:0.05705, stop:0.059, t1:0.055, t2:0.053, at:T0J-3600000, status:'closed', exitReason:'stop', exitAt:T0J-1800000, exitPrice:0.059, roe:-17.1 },
    { id:'j6', sym:'DOGEUSDT', code:'DOGE', side:'short', lev:5, margin:100, entry:0.05705, stop:0.059, t1:0.055, t2:0.053, at:T0J-3000000, status:'open' }];
  const ORD_A = { id:'od-a', sym:'ETHUSDT', code:'ETH', side:'long', kind:'entry', price:1670, margin:120, lev:5,
    stop:1634, t1:1712, t2:1742, feeMode:'maker', at:T0J, note:'박스 하단 지정가', status:'pending', hitAt:0, st:T0J };

  /* 12) 이 기기에서 예약주문 등록 → 시트로 올라가고 매매기록은 그대로 */
  reset({});
  store(SYNC_TS_KEY, T0J);
  tradeLog = clone(J6);
  SRV.journal = clone(J6); SRV.updatedAt = T0J;
  orderLog = [clone(ORD_A)];
  saveOrders();
  flushTimers();
  await pump(40);
  ok('12-1 시트에 예약주문 1건', SRV.orders.length === 1 && SRV.orders[0].id === 'od-a', JSON.stringify(SRV.orders).slice(0, 80));
  ok('12-2 시트 매매기록 6건 그대로', SRV.journal.length === 6, SRV.journal.length);
  ok('12-3 예약주문 저장이 매매기록을 건드리지 않음', SRV.journal.every(e => J6.some(x => x.id === e.id)), SRV.journal.map(e => e.id).join(','));

  /* 13) 다른 기기에서 열면 시트의 예약주문을 받아 온다 */
  reset({});
  store(SYNC_TS_KEY, T0J); store(ORD_SYNC_TS_KEY, T0J);
  tradeLog = clone(J6); orderLog = [];
  SRV.journal = clone(J6); SRV.updatedAt = T0J; SRV.orders = [clone(ORD_A)]; SRV.ordersUpdatedAt = T0J;
  syncNow();
  await pump(40);
  ok('13-1 다른 기기에서 예약주문 받음', orderLog.filter(o => o.status === 'pending').length === 1, JSON.stringify(orderLog));
  ok('13-2 받은 지정가·증거금 일치', orderLog[0] && orderLog[0].price === 1670 && orderLog[0].margin === 120, orderLog[0] && orderLog[0].margin);
  ok('13-3 매매기록 6건 유지', tradeLog.length === 6, tradeLog.length);
  ok('13-4 예약주문 카드 다시 그림', (__render.orders || 0) > 0, __render.orders);

  /* 14) 한 기기에서 취소 → 시트에 전파 → 다른 기기의 대기 목록에서도 빠짐 */
  reset({});
  store(SYNC_TS_KEY, T0J); store(ORD_SYNC_TS_KEY, T0J);
  tradeLog = clone(J6); orderLog = [clone(ORD_A)];
  SRV.journal = clone(J6); SRV.updatedAt = T0J; SRV.orders = [clone(ORD_A)]; SRV.ordersUpdatedAt = T0J;
  orderLog[0].status = 'cancelled'; orderLog[0].cancelAt = T0J + 60000; orderLog[0].st = T0J + 60000;
  saveOrders();
  flushTimers();
  await pump(40);
  ok('14-1 시트 주문이 취소 상태', SRV.orders.length === 1 && SRV.orders[0].status === 'cancelled', JSON.stringify(SRV.orders[0] || {}).slice(0, 90));
  ok('14-2 매매기록 6건 그대로', SRV.journal.length === 6, SRV.journal.length);
  orderLog = [clone(ORD_A)];                 /* 아직 취소를 모르는 다른 기기 */
  syncNow();
  await pump(40);
  ok('14-3 다른 기기 대기 목록에서 사라짐', orderLog.filter(o => o.status === 'pending').length === 0, JSON.stringify(orderLog.map(o => o.status)));
  ok('14-4 취소 상태로 남아 되살아나지 않음', orderLog.some(o => o.status === 'cancelled' && o.id === 'od-a'), orderLog.map(o => o.id + ':' + o.status).join(','));

  /* 15) 구버전 서버(orders 필드 없음)여도 기기 예약주문은 그대로 */
  reset({});
  store(SYNC_TS_KEY, T0J);
  tradeLog = clone(J6);
  SRV.journal = clone(J6); SRV.updatedAt = T0J; SRV.legacyOrders = true;
  orderLog = [clone(ORD_A)];
  syncNow();
  await pump(40);
  ok('15-1 예전 서버에서도 예약주문 유지', orderLog.length === 1 && orderLog[0].id === 'od-a', orderLog.length);
  ok('15-2 매매기록 6건 유지', tradeLog.length === 6 && SRV.journal.length === 6, tradeLog.length);

  /* 16) 라이브 검증 흔적(메모 테스트·검증)은 시트 예약주문에 올리지 않음 */
  reset({});
  store(SYNC_TS_KEY, T0J);
  tradeLog = clone(J6);
  SRV.journal = clone(J6); SRV.updatedAt = T0J;
  const NOISE = Object.assign(clone(ORD_A), { id:'od-noise', note:'검증용', status:'filled', filledAt:T0J + 1000, st:T0J + 1000 });
  orderLog = [clone(ORD_A), NOISE];
  saveOrders();
  flushTimers();
  await pump(40);
  ok('16-1 검증 흔적은 올라가지 않음', SRV.orders.length === 1 && SRV.orders[0].id === 'od-a', SRV.orders.map(o => o.id).join(','));

  /* 17) 값의 출처(source)가 시트를 건너도 유지됨 — 관점 감시가 수동 가설·자동 1 을 구분하는 값 */
  reset({});
  store(SYNC_TS_KEY, T0J); store(ORD_SYNC_TS_KEY, T0J);
  tradeLog = clone(J6); orderLog = [];
  SRV.journal = clone(J6); SRV.updatedAt = T0J;
  const A1 = Object.assign(clone(ORD_A), { id:'od-a1', sym:'SOLUSDT', code:'SOL', side:'short', price:73.63, stop:76.2, source:'auto1' });
  SRV.orders = [clone(ORD_A), clone(A1)]; SRV.ordersUpdatedAt = T0J;
  syncNow();
  await pump(40);
  const gotA1 = orderLog.find(o => o.id === 'od-a1');
  ok('17-1 시트에서 받은 자동 1 주문의 출처 유지', gotA1 && gotA1.source === 'auto1', gotA1 && gotA1.source);
  const gotOld = orderLog.find(o => o.id === 'od-a');
  ok('17-2 출처 없는 예전 주문은 빈 값', gotOld && (gotOld.source === '' || gotOld.source === undefined), gotOld && String(gotOld.source));
  saveOrders();
  flushTimers();
  await pump(40);
  const back = SRV.orders.find(o => o.id === 'od-a1') || {};
  ok('17-3 다시 올릴 때도 출처 유지', back.source === 'auto1', String(back.source));

  /* 18) 잔액 맞추기(현재 자산 보정) — 보정이 반영된 기준값이 시트로 올라가고
        새로고침·시트 왕복·다른 기기에서도 맞춘 현재 자산(= 기준값 + 실현 − 출금)이 유지됨 */
  reset({});
  store(SYNC_TS_KEY, T0J);
  tradeLog = clone(J6);
  SRV.journal = clone(J6); SRV.updatedAt = T0J;
  assetState = { fmt: ASSET_FMT, initial: 837.01, withdrawals: [],
    corr: [{ id:'adj1', at: T0J, delta: -3.21, memo:'바이낸스 잔액 맞추기' }] };
  saveAssetState();
  flushTimers();
  await pump(30);
  ok('18-1 시트에 보정 반영 기준값(초기+보정) 저장', SRV.asset.initial === 833.8, SRV.asset.initial);
  ok('18-2 시트에는 보정 내역을 올리지 않음(형식 그대로)', !('corr' in (SRV.asset || {})) && SRV.asset.withdrawals.length === 0,
     JSON.stringify(SRV.asset));
  syncNow();
  await pump(40);
  ok('18-3 왕복 뒤 기준값 유지', syncEffectiveInit() === 833.8, syncEffectiveInit());
  ok('18-4 왕복 뒤 보정 내역 유지', (assetState.corr || []).length === 1 && assetState.corr[0].delta === -3.21,
     JSON.stringify(assetState.corr));
  ok('18-5 왕복 뒤 화면상 초기 금액 837.01 유지', Math.abs(baseAsset() - 837.01) < 0.005, baseAsset());
  const srvAsset18 = clone(SRV.asset);       /* 시트에 올라간 기준값 — 다른 기기가 받을 값 */
  reset({});                                  /* 다른 기기(보정 내역 없는 기기)에서 열기 */
  store(SYNC_TS_KEY, T0J);
  tradeLog = clone(J6);
  SRV.journal = clone(J6); SRV.asset = srvAsset18; SRV.updatedAt = T0J + 60000;
  syncNow();
  await pump(40);
  ok('18-6 다른 기기도 맞춘 잔액 기준값을 받음', syncEffectiveInit() === 833.8, syncEffectiveInit());
  ok('18-7 다른 기기의 초기 금액은 734 그대로(바뀌지 않음)', assetState.initial === 734, assetState.initial);
  ok('18-8 다른 기기는 차액을 잔액 보정으로 복원', (assetState.corr || []).length === 1 &&
     Math.abs(totalCorrections() - 99.8) < 0.005, JSON.stringify(assetState.corr));

  /* 19) 다른 기기가 초기 금액을 바꾸면 이 기기의 보정 내역은 정리되고 새 기준을 따름 */
  reset({});
  store(SYNC_TS_KEY, T0J);
  tradeLog = clone(J6);
  SRV.journal = clone(J6);
  assetState = { fmt: ASSET_FMT, initial: 837.01, withdrawals: [], corr: [{ id:'adj1', at: T0J, delta: -3.21 }] };
  SRV.asset = { initial: 900, withdrawals: [] };
  SRV.updatedAt = T0J + 60000;
  syncNow();
  await pump(40);
  ok('19-1 다른 기기 기준값(900)을 총 자산 기준으로 따름', syncEffectiveInit() === 900, syncEffectiveInit());
  ok('19-2 초기 금액은 837.01 그대로(바뀌지 않음)', assetState.initial === 837.01, assetState.initial);
  ok('19-3 옛 보정 내역은 지우고 차액을 새 보정 한 건으로', (assetState.corr || []).length === 1 &&
     Math.abs(totalCorrections() - 62.99) < 0.005, JSON.stringify(assetState.corr));
  ok('19-4 시트 예약주문·기록 그대로', SRV.journal.length === 6, SRV.journal.length);

  /* 20) 이 기기에서 초기 금액을 저장했는데 다른 기기가 먼저 저장(stale) — 방금 넣은 값이 살아남고 시트에도 올라감 */
  reset({ serverHasSeed: true });
  store(SYNC_TS_KEY, T0J);
  tradeLog = [clone(SEED)];
  SRV.journal = [clone(SEED)];
  SRV.asset = { initial: 588.78, withdrawals: [] };
  SRV.updatedAt = T0J + 60000;                 /* 다른 기기가 먼저 저장함 */
  assetState = { initial: 734.48, withdrawals: [] };
  saveAssetState();
  flushTimers();
  await pump(60);
  ok('20-1 stale 뒤에도 이 기기 초기 금액 유지', assetState.initial === 734.48, assetState.initial);
  ok('20-2 시트에도 734.48 반영', SRV.asset.initial === 734.48, SRV.asset.initial);
  ok('20-3 매매기록 그대로', SRV.journal.length === 1 && SRV.journal[0].id === SEED.id, SRV.journal.map(e => e.id).join(','));
  ok('20-4 올렸으니 대기 표시는 지움', syncPendingAsset() === null, JSON.stringify(syncPendingAsset()));

  /* 21) 올리기 전에 앱을 다시 열어도(pull 먼저) 방금 저장한 초기 금액이 시트 옛 값에 덮이지 않음 */
  reset({ serverHasSeed: true });
  store(SYNC_TS_KEY, T0J);
  tradeLog = [clone(SEED)];
  SRV.journal = [clone(SEED)];
  SRV.asset = { initial: 588.78, withdrawals: [] };
  SRV.updatedAt = T0J + 60000;
  assetState = { initial: 734.48, withdrawals: [] };
  syncMarkAssetPending();                      /* 아직 못 올린 상태로 앱이 다시 열림 */
  SRV.mode = 'down';                           /* 첫 push는 실패 */
  syncNow();
  await pump(40);
  ok('21-1 pull이 와도 이 기기 값 유지', assetState.initial === 734.48, assetState.initial);
  ok('21-2 시트는 아직 옛 값', SRV.asset.initial === 588.78, SRV.asset.initial);
  SRV.mode = 'ok';
  syncNow();
  await pump(40);
  ok('21-3 다시 올리면 시트 반영', SRV.asset.initial === 734.48, SRV.asset.initial);
  ok('21-4 대기 표시 정리', syncPendingAsset() === null, JSON.stringify(syncPendingAsset()));

  /* 22) 맞춘 잔액 앵커(#101) — 시트 왕복·다른 기기 값 적용 뒤에도 이 기기의 고정이 유지됨 */
  reset({});
  store(SYNC_TS_KEY, T0J);
  tradeLog = clone(J6);
  SRV.journal = clone(J6); SRV.asset = { initial: 833.80, withdrawals: [] }; SRV.updatedAt = T0J;
  const ANCH = { at: T0J, pnlSum: 60, pnlIds: ['tl-1', 'tl-2'], wdSum: 0, wdIds: [] };
  assetState = { fmt: ASSET_FMT, initial: 837.01, withdrawals: [],
    corr: [{ id:'adj1', at: T0J, delta: -3.21, memo:'바이낸스 잔액 맞추기' }], anchor: clone(ANCH) };
  syncNow();
  await pump(40);
  ok('22-1 시트 왕복 뒤 앵커 유지', !!assetState.anchor && assetState.anchor.pnlIds.length === 2, JSON.stringify(assetState.anchor));
  ok('22-2 시트에는 앵커를 올리지 않음(형식 그대로)', !('anchor' in (SRV.asset || {})) && !('corr' in (SRV.asset || {})),
     JSON.stringify(SRV.asset));
  ok('22-3 왕복 뒤 초기 금액·보정 그대로', assetState.initial === 837.01 && assetState.corr.length === 1, assetState.initial);

  /* 23) 아직 못 올린 자산(pending)에 앵커가 들어 있어도 pull에 덮이지 않음 */
  reset({ serverHasSeed: true });
  store(SYNC_TS_KEY, T0J);
  tradeLog = [clone(SEED)];
  SRV.journal = [clone(SEED)]; SRV.asset = { initial: 588.78, withdrawals: [] }; SRV.updatedAt = T0J + 60000;
  assetState = { initial: 734.48, withdrawals: [], corr: [], anchor: clone(ANCH) };
  syncMarkAssetPending();
  SRV.mode = 'down';
  syncNow();
  await pump(40);
  ok('23-1 pull이 와도 앵커 유지', !!assetState.anchor && assetState.anchor.pnlIds[0] === 'tl-1', JSON.stringify(assetState.anchor));
  ok('23-2 이 기기 초기 금액 유지', assetState.initial === 734.48, assetState.initial);

  /* 24) 다른 기기가 맞춘 새 기준을 받으면 그 시점 기록부터 고정(앵커 새로) — 다음 재계산에 안 흔들리게 */
  reset({});
  store(SYNC_TS_KEY, T0J);
  tradeLog = clone(J6);
  SRV.journal = clone(J6); SRV.asset = { initial: 900, withdrawals: [] }; SRV.updatedAt = T0J + 60000;
  assetState = { fmt: ASSET_FMT, initial: 833.80, withdrawals: [], corr: [], anchor: clone(ANCH) };
  __anchor = 0; __reconcile = 0;
  syncNow();
  await pump(40);
  ok('24-1 새 기준을 받으면 앵커를 새로 잡음', __anchor === 1, __anchor);
  ok('24-2 초기 금액은 833.80 그대로 — 시트 값으로 바뀌지 않음', assetState.initial === 833.8, assetState.initial);
  ok('24-3 시트 기준값(900)은 차액을 보정으로 반영', syncEffectiveInit() === 900 && Math.abs(totalCorrections() - 66.2) < 0.005,
     syncEffectiveInit() + ' / ' + totalCorrections());
  ok('24-4 새 기준을 받을 때 옛 앵커 차이를 더하지 않음(자동 보정 없음)',
     !(assetState.corr || []).some(c => /자동 보정/.test(String(c.memo || ''))) && syncEffectiveInit() === 900,
     JSON.stringify((assetState.corr || []).map(c => c.memo)));

  /* 25) 기준값이 그대로면 앵커를 건드리지 않고, 아직 못 올린 값(pending)이면 시트 값도 안 따른다 */
  reset({});
  store(SYNC_TS_KEY, T0J);
  tradeLog = clone(J6);
  SRV.journal = clone(J6); SRV.asset = { initial: 833.80, withdrawals: [] }; SRV.updatedAt = T0J + 60000;
  assetState = { fmt: ASSET_FMT, initial: 833.80, withdrawals: [], corr: [], anchor: clone(ANCH) };
  __anchor = 0;
  syncNow();
  await pump(40);
  ok('25-1 같은 기준이면 앵커 그대로', __anchor === 0 && assetState.anchor.pnlIds[0] === 'tl-1', __anchor);
  ok('25-1b 같은 기준일 때는 흡수(#101)가 돕니다', __reconcile >= 1, __reconcile);
  assetState = { fmt: ASSET_FMT, initial: 734.48, withdrawals: [], corr: [], anchor: clone(ANCH) };
  syncMarkAssetPending();
  __anchor = 0;
  SRV.mode = 'down';
  syncNow();
  await pump(30);
  ok('25-2 못 올린 값이 있으면 시트 값으로 안 덮고 앵커도 그대로', assetState.initial === 734.48 && __anchor === 0,
     assetState.initial + ' / anchor=' + __anchor);

  /* 26) 초기 금액 고정(#103) — 다른 기기가 맞춘 기준값을 받아도 초기 금액은 734 그대로,
        그 기기에서 기록을 저장(push)해도 시트의 «기준값» 은 그대로입니다 */
  reset({});
  store(SYNC_TS_KEY, T0J);
  tradeLog = clone(J6);
  SRV.journal = clone(J6); SRV.asset = { initial: 833.8, withdrawals: [] }; SRV.updatedAt = T0J + 60000;
  syncNow();
  await pump(40);
  ok('26-1 다른 기기 기준값을 받은 뒤에도 초기 금액 734', assetState.initial === 734, assetState.initial);
  ok('26-2 차액은 잔액 보정으로 복원(833.80)', syncEffectiveInit() === 833.8 && Math.abs(totalCorrections() - 99.8) < 0.005,
     syncEffectiveInit() + ' / ' + totalCorrections());
  saveTradeLog();
  flushTimers();
  await pump(40);
  ok('26-3 기록 저장(push) 뒤에도 시트 기준값 833.80 유지', SRV.asset.initial === 833.8, SRV.asset.initial);
  ok('26-4 그 뒤에도 초기 금액 734', assetState.initial === 734, assetState.initial);

  /* 27) 출처(가설/자동)는 «마지막으로 고른 쪽» 이 이김(#104) — 옛 사본이 되돌리지 않게 */
  reset({});
  store(SYNC_TS_KEY, T0J);
  tradeLog = [Object.assign(clone(SEED), { src: 'h1', slot: 'h1', srcAt: 100 })];
  SRV.journal = [Object.assign(clone(SEED), { src: 'auto1', slot: '', srcAt: 999 })];
  SRV.updatedAt = T0J + 60000;
  syncNow();
  await pump(40);
  const gotSrc = tradeLog.find(e => e.id === SEED.id) || {};
  ok('27-1 더 늦게 고른 출처(시트)가 이김', gotSrc.src === 'auto1' && gotSrc.slot === '', gotSrc.src + ' / ' + gotSrc.slot);
  tradeLog = [Object.assign(clone(SEED), { src: 'manual', slot: '', srcAt: 5000 })];
  SRV.journal = [Object.assign(clone(SEED), { src: 'auto1', slot: '', srcAt: 999 })];
  syncNow();
  await pump(40);
  const gotSrc2 = tradeLog.find(e => e.id === SEED.id) || {};
  ok('27-2 이 기기에서 더 늦게 고른 출처가 남음', gotSrc2.src === 'manual', gotSrc2.src);
  ok('27-3 시트에도 그 출처가 올라감', (SRV.journal.find(e => e.id === SEED.id) || {}).src === 'manual',
     (SRV.journal.find(e => e.id === SEED.id) || {}).src);

  globalThis.__result = JSON.stringify({ results: __out, log: __log });
  return 1;
 } catch (e){ globalThis.__result = JSON.stringify({ results: __out, log: __log, fatal: String(e && (e.message || e)) + ' || ' + String(e && e.stack) }); }
};
"""

ctx = quickjs.Context()
ctx.eval(HELPERS + PRELUDE + MODULE + DRIVER)
ctx.eval('__run()')
for _ in range(20000):
    if not ctx.execute_pending_job():
        break
raw = ctx.get('__result')
data = json.loads(raw) if raw else None
if data is None:
    print('RAW: no result; log=', ctx.get('__log'))
    sys.exit(1)
if data.get('fatal'): print('FATAL:', data['fatal'][:1500])
fails = [r for r in data['results'] if not r['pass']]
for r in data['results']:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + (('  → ' + str(r['extra'])) if r['extra'] != '' else ''))
if data['log']:
    print('log:', data['log'])
print(f"\n{len(data['results']) - len(fails)}/{len(data['results'])} passed")
sys.exit(1 if fails else 0)
