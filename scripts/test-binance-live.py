#!/usr/bin/env python3
"""바이낸스 실시간 자산 연동(?action=binance) 테스트 — 2026-12-02

   실행: python3 scripts/test-binance-live.py

   집 PC의 10분 스케줄러가 시트에 올린 바이낸스 스냅샷을 앱이 ?action=binance 로 받아
   자산현황에 «보여 주기만» 하는지 확인합니다.

   A) 화면·계산 (환율 + 바이낸스 실시간 + 자산현황 모듈, 가짜 DOM/localStorage)
     1) 스냅샷이 없으면 기존 기록 계산 그대로 — 큰 숫자 = 가용 자산, 초기 금액 734 유지
     2) 스냅샷을 받으면 총 자산(USDT·원화)·선물 지갑·가용·미실현·동기화 시각(KST)이 그 값으로
     3) totals.totalUsdt 가 없는 응답은 버리고 직전 값을 유지(기록 계산으로 되돌아가지 않음)
     4) 초기 금액(734)·매매기록·실현 손익은 스냅샷과 무관하게 그대로
     5) 30분이 지난 값은 «오래됨», 마지막 성공 스냅샷은 localStorage 에 남아 다시 열어도 표시
     6) 가용(futures.available)이 없으면 총 자산으로 대신, 진행 중 포지션은 바이낸스 미실현을 씀

   B) 통신 (바이낸스 모듈 + sync 통신부, 가짜 네트워크)
     7) GET ?action=binance 한 번 — 쓰기(POST)는 절대 하지 않음
     8) fetch 가 막히면 JSONP 로 한 번 더
     9) 실패·스냅샷 없음은 false 로 끝나고 직전 성공 값을 지우지 않음

   C) 구조 — syncNow 가 pull 과 «병렬»로 부르는지, 5분마다 다시 받는지, 시트 자산·기록을 안 건드리는지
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
BN_MOD = block('/* ---------- 바이낸스 실시간 자산', '/* ---------- 자산현황 (초기 금액', '바이낸스 실시간')
COMM_MOD = block('/* ---------- 통신 ---------- */', '/* 서버에서 최신 상태 받기', 'sync 통신')
# 동기화 열쇠 도우미(2026-12-22) — 바이낸스·통신 블록이 열쇠를 붙여 보내므로 같이 싣습니다
KEY_MOD = block('/* ---------- 동기화 열쇠 (시트 보호', '/* 배지를 눌렀을 때 열쇠 붙여넣기', '동기화 열쇠')

# ───────────────────────────── A) 화면·계산 ─────────────────────────────

PRELUDE_A = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
const LS = {};
function store(key, val){
  if (val === undefined){ const v = LS[key]; return v === undefined ? null : JSON.parse(v); }
  LS[key] = JSON.stringify(val);
  return null;
}
function isNum(v){ return typeof v === 'number' && isFinite(v); }
let __toasts = [];
function toast(title, body){ __toasts.push(String(title) + ' | ' + String(body || '')); }
let __syncSchedules = 0;
function syncSchedule(){ __syncSchedules++; }
let syncApplying = false;
function syncEnabled(){ return true; }
let __renders = 0;
function renderJournal(){ __renders++; }
function refreshAutoMargin(){}

function El(id){ this.id = id; this.innerHTML = ''; this.textContent = ''; this.className = ''; this.listeners = {}; }
El.prototype.addEventListener = function(t, f){ (this.listeners[t] = this.listeners[t] || []).push(f); };
const __els = {};
['#jAsset','#assInit','#assSave','#assFix','#assFixGo','#assWd','#assWdMemo','#assWdAdd','#assKrw','#assFxBadge','#assKrwSub','#bnLive','#bnNow']
  .forEach(s => { __els[s] = new El(s); });
function $(s){ return __els[s] || null; }
/* 실제 KST 표기(12.02 17:05)를 흉내 냅니다 — 동기화 시각이 KST 인지 확인하려고 */
function kst(ts, withDate){
  if (!isNum(ts) || ts <= 0) return '—';
  const d = new Date(ts + 9 * 3600 * 1000);
  const p = n => (n < 10 ? '0' : '') + n;
  const md = p(d.getUTCMonth() + 1) + '.' + p(d.getUTCDate());
  const hm = p(d.getUTCHours()) + ':' + p(d.getUTCMinutes());
  return withDate ? md + ' ' + hm : hm;
}
function escHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function hasFeeRecord(e){ return false; }
function roundTripFee(e){ return NaN; }
function roeOf(entry, px, side, lev){ return NaN; }
function livePriceOf(){ return NaN; }
let tradeLog = [
  { id:'a', sym:'BTCUSDT', status:'closed', margin:500, roe:16, pnl:80 },
  { id:'b', sym:'ETHUSDT', status:'closed', margin:400, roe:-5, pnl:-20 }
];
"""

DRIVER_A = r"""
globalThis.__out = [];
const ok = (name, cond, extra) => __out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
const MIN = 60 * 1000;
const NOW = Date.now();

function snap(opt){
  const o = opt || {};
  const t = {
    totalUsdt: o.total === undefined ? 980.68 : o.total,
    futures: o.noFutures ? {} : {
      wallet: o.wallet === undefined ? 980.66 : o.wallet,
      available: o.avail === undefined ? 980.66 : o.avail,
      unrealized: o.unreal === undefined ? 0 : o.unreal,
      margin: 980.66
    },
    spot: { usdt: 0, value: o.spot === undefined ? 0.02 : o.spot },
    funding: { value: 0 },
    realizedPnl: o.realized === undefined ? 283.97 : o.realized,
    realizedCount: 88
  };
  if (o.dropTotal) delete t.totalUsdt;
  return { version: 1, fetchedAt: o.fetchedAt === undefined ? (NOW - 5 * MIN) : o.fetchedAt,
           days: o.days === undefined ? 14 : o.days, totals: t, positions: o.positions || [], openOrders: o.openOrders || [], trades: o.trades || [] };
}
function card(){ return __els['#jAsset'].innerHTML; }
function liveBlock(){ return __els['#bnLive'].innerHTML; }

globalThis.__run = async function(){
 try {
  loadAssetState();
  fxState = { rate: 1400, at: 0, source: '', live: false, tried: false };

  /* ---------- 1) 스냅샷 없음 — 기존 기록 계산 그대로 ---------- */
  bnLive = null; bnLoadTried = true; bnErr = '';
  renderAssetCard();
  let h = card();
  ok('1-1 캐시·스냅샷 없으면 실시간 아님', bnLiveOk() === false, '');
  ok('1-2 기존 큰 숫자 = 가용 자산 794.00', h.indexOf('<span class="ass-v num">794.00</span>') >= 0, '');
  ok('1-3 기록 기준 식 유지 (초기 734 + 실현 +60)', h.indexOf('초기 <b class="num">734.00</b>') >= 0 && h.indexOf('+60.00') >= 0, '');
  ok('1-4 기존 총 자산·가용 줄 유지', h.indexOf('진행 중 포지션 없음 — 전액 가용') >= 0, '');
  ok('1-5 대기 안내', h.indexOf('바이낸스 실시간') >= 0 && h.indexOf('기록 기준') >= 0 && h.indexOf('LIVE') < 0, '');
  ok('1-6 대기 상태 클래스', h.indexOf('bn-live off') >= 0, '');
  ok('1-7 초기 금액 734 그대로', baseAsset() === 734 && assetState.initial === 734, assetState.initial);

  /* ---------- 2) 스냅샷 적용 — 바이낸스 값이 화면 기준 ---------- */
  const s2 = snap({});
  ok('2-1 스냅샷 적용 성공', bnApplySnapshot(s2) === true, '');
  ok('2-2 총 자산 980.68', bnLive.total === 980.68, bnLive.total);
  ok('2-3 선물 지갑 980.66 · 가용 980.66', bnLive.wallet === 980.66 && bnLive.avail === 980.66, bnLive.wallet + '/' + bnLive.avail);
  ok('2-4 미실현 0 · 현물 0.02 · 누적 실현 283.97',
     bnLive.unreal === 0 && bnLive.spotValue === 0.02 && bnLive.realized === 283.97,
     [bnLive.unreal, bnLive.spotValue, bnLive.realized].join('/'));
  ok('2-5 5분 전 값은 신선함', bnStale() === false && bnAgeTxt() === '5분 전', bnAgeTxt());
  renderAssetCard();
  h = card();
  ok('2-6 큰 숫자 = 바이낸스 가용 980.66', h.indexOf('<span class="ass-v num">980.66</span>') >= 0, '');
  ok('2-7 라벨 «가용 자산» + «실시간» 배지', h.indexOf('가용 자산') >= 0 && h.indexOf('ass-eq-tag">실시간</span>') >= 0, '');
  ok('2-8 총 자산 980.68 표시', h.indexOf('980.68') >= 0, '');
  ok('2-9 선물 지갑·가용 칸', h.indexOf('선물 지갑') >= 0 && h.indexOf('<i>가용</i>') >= 0, '');
  ok('2-10 미실현 +0.00', h.indexOf('+0.00') >= 0, '');
  ok('2-11 원화 환산(1400원) 1,372,952원', h.indexOf('약 1,372,952원') >= 0, '');
  ok('2-12 동기화 시각 KST', h.indexOf(kst(NOW - 5 * MIN, true) + ' 동기화') >= 0, kst(NOW - 5 * MIN, true));
  ok('2-13 LIVE 배지·정상 클래스', h.indexOf('bn-live ok') >= 0 && h.indexOf('>LIVE<') >= 0, '');
  ok('2-14 기간 실현 손익 표시(스냅샷 days=14)', h.indexOf('최근 14일 실현 +283.97 USDT') >= 0, '');
  ok('2-15 기록 기준 병기', h.indexOf('기록 기준') >= 0 && h.indexOf('794.00') >= 0, '');
  ok('2-16 가용 잔액 맞추기 기본값 = 바이낸스 가용', h.indexOf('id="assFix"') >= 0 && h.indexOf('value="980.66"') >= 0, '');
  ok('2-17 차이 표시 (980.68 − 794.00 = +186.68)', h.indexOf('+186.68') >= 0, '');

  /* ---------- 3) 자산·기록은 그대로 ---------- */
  ok('3-1 초기 금액 734 유지', baseAsset() === 734, baseAsset());
  ok('3-2 기록 기준 총 자산 794.00 그대로', Math.abs(currentAsset() - 794) < 0.005, currentAsset());
  ok('3-3 매매기록 2건 그대로', tradeLog.length === 2, tradeLog.length);
  ok('3-4 실현 손익 60 그대로', Math.abs(realizedPnlUsd() - 60) < 0.005, realizedPnlUsd());
  ok('3-5 가용 자산 표시도 바이낸스 값', bnDisplayAvail() === 980.66, bnDisplayAvail());
  ok('3-6 localStorage 캐시', (store('maeyo.binance.live.v1') || {}).total === 980.68, JSON.stringify(store('maeyo.binance.live.v1')));

  /* ---------- 4) 잘못된 응답은 버리고 직전 값 유지 ---------- */
  ok('4-1 빈 객체 거부', bnApplySnapshot({}) === false, '');
  ok('4-2 totals 없음 거부', bnApplySnapshot({ totals: null }) === false, '');
  ok('4-3 totalUsdt 없음 거부', bnApplySnapshot({ totals: { futures: { wallet: 1 } } }) === false, '');
  ok('4-4 숫자가 아닌 totalUsdt 거부', bnApplySnapshot({ totals: { totalUsdt: 'abc' } }) === false, '');
  ok('4-5 snapshot null 거부', bnApplySnapshot(null) === false, '');
  ok('4-6 직전 성공 값 유지', bnLive.total === 980.68, bnLive.total);
  ok('4-7 거부 뒤에도 화면은 바이낸스 기준', bnLiveOk() === true, '');

  /* ---------- 5) 숫자는 문자열로 와도 받는다 ---------- */
  bnApplySnapshot({ fetchedAt: NOW - 2 * MIN, totals: { totalUsdt: '1000.5', futures: { wallet: '1000', available: '990', unrealized: '-12.5' }, spot: { value: '0.5' } } });
  ok('5-1 문자열 숫자 파싱', bnLive.total === 1000.5 && bnLive.avail === 990, bnLive.total + '/' + bnLive.avail);
  ok('5-2 미실현 -12.5', bnLive.unreal === -12.5, bnLive.unreal);
  renderAssetCard();
  h = card();
  ok('5-3 음수 미실현 표시', h.indexOf('미실현 -12.50') >= 0, '');
  /* 스냅샷의 가용(990)이 증거금잔고(지갑 1000 + 미실현 -12.5 = 987.5)보다 클 수는 없습니다 —
     실제 바이낸스에서는 available ≤ totalMarginBalance 이므로 화면은 증거금잔고를 상한으로 씨웁니다. */
  ok('5-4 큰 숫자 987.50(증거금잔고 상한)', h.indexOf('<span class="ass-v num">987.50</span>') >= 0, '');

  /* ---------- 6) 가용이 없으면 총 자산으로 대신 ---------- */
  bnApplySnapshot(snap({ total: 500, noFutures: true }));
  renderAssetCard();
  h = card();
  ok('6-1 futures 없어도 총 자산으로 가용', bnLiveAvail() === 500, bnLiveAvail());
  ok('6-2 화면 큰 숫자 500.00', h.indexOf('<span class="ass-v num">500.00</span>') >= 0, '');

  /* ---------- 7) 진행 중 포지션이 있으면 바이낸스 미실현을 쓴다 ---------- */
  tradeLog = tradeLog.concat([{ id:'c', sym:'SOLUSDT', status:'open', margin:100, entry:100, side:'long', lev:5 }]);
  bnApplySnapshot(snap({ unreal: -8.25 }));
  renderAssetCard();
  h = card();
  ok('7-1 미실현 -8.25 표시(기록 계산 대신)', h.indexOf('미실현 -8.25') >= 0, '');
  ok('7-2 묶인 증거금은 기록에서 참고로', h.indexOf('기록 묶임 100.00') >= 0, '');
  tradeLog = tradeLog.filter(e => e.id !== 'c');

  /* ---------- 8) 30분이 지나면 «오래됨» ---------- */
  bnApplySnapshot(snap({ fetchedAt: NOW - 40 * MIN }));
  ok('8-1 40분 전 값은 오래됨', bnStale() === true && bnAgeTxt() === '40분 전', bnAgeTxt());
  renderAssetCard();
  h = card();
  ok('8-2 오래됨 배지', h.indexOf('오래됨') >= 0 && h.indexOf('bn-live stale') >= 0, '');
  ok('8-3 오래됐어도 값은 그대로 보여 줌', h.indexOf('980.68') >= 0, '');

  /* ---------- 9) 동기화 시각은 KST 로 ---------- */
  bnApplySnapshot(snap({ fetchedAt: 1796198702403 }));   /* 2026-12-02 17:05 KST */
  ok('9-1 fetchedAt 을 KST 로', kst(bnLive.fetchedAt, true) === '12.02 17:05', kst(bnLive.fetchedAt, true));
  ok('9-2 안내 줄에 그 시각', liveBlock().indexOf('12.02 17:05 동기화') >= 0 || bnFetchedTxt().indexOf('12.02 17:05 동기화') === 0, bnFetchedTxt());

  /* ---------- 10) 마지막 스냅샷은 저장돼 다시 열어도 나온다 ---------- */
  const cached = store('maeyo.binance.live.v1');
  bnLive = null; bnLoadTried = false;
  ok('10-1 새로 읽어도 복원', bnLiveOk() === true && bnLive.total === 980.68, bnLive && bnLive.total);
  ok('10-2 캐시에 가용·지갑·미실현도', cached.avail === 980.66 && cached.wallet === 980.66, '');
  renderAssetCard();
  ok('10-3 복원값이 화면에', card().indexOf('980.68') >= 0, '');

  /* ---------- 11) 초기화하면 기존 계산으로 ---------- */
  bnClearLive();
  renderAssetCard();
  h = card();
  ok('11-1 초기화 뒤 실시간 아님', bnLiveOk() === false, '');
  ok('11-2 캐시도 비움', store('maeyo.binance.live.v1') === null, JSON.stringify(store('maeyo.binance.live.v1')));
  ok('11-3 큰 숫자 기록 기준 794.00', h.indexOf('<span class="ass-v num">794.00</span>') >= 0, '');
  ok('11-4 가용 표시도 기록 기준', bnDisplayAvail() === 794, bnDisplayAvail());
  ok('11-5 오류 문구 없음', bnErr === '', bnErr);
  ok('11-6 다시 적용하면 살아남', bnApplySnapshot(snap({})) === true && bnLiveOk() === true, '');

 } catch (e){
  __out.push({ name: '예외', pass: false, extra: String(e && e.stack || e) });
 }
 return __out.length;
};
"""

ctx = quickjs.Context()
ctx.set_memory_limit(256 * 1024 * 1024)
ctx.eval(PRELUDE_A + ASSET_MOD + DRIVER_A)
ctx.eval('__run()')
for _ in range(4000):
    if not ctx.execute_pending_job():
        break
rows = json.loads(ctx.eval('JSON.stringify(__out)'))

# ───────────────────────────── B) 통신 ─────────────────────────────

PRELUDE_B = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
const LS = {};
function store(key, val){
  if (val === undefined){ const v = LS[key]; return v === undefined ? null : JSON.parse(v); }
  LS[key] = JSON.stringify(val);
  return null;
}
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function kst(ts, withDate){ return '12.02 17:05'; }
function escHtml(s){ return String(s == null ? '' : s); }
function usd2(v){ return (v >= 0 ? '+' : '') + (Math.round(v * 100) / 100).toFixed(2); }
function krwAmt(v){ return isNum(v) ? '약 ' + Math.round(v * 1400) + '원' : '—'; }
function availAsset(){ return 700; }
function $(s){ return null; }
const SYNC_URL = 'https://script.google.com/macros/s/TEST/exec';
let __syncOn = true;
function syncEnabled(){ return __syncOn; }

globalThis.__net = [];
globalThis.__urls = [];
globalThis.__jsonp = [];
globalThis.__jsonpReply = null;
globalThis.fetch = function(url, opt){
  __urls.push({ url: String(url), method: (opt && opt.method) || 'GET' });
  const r = __net.length ? __net.shift() : { throw: true };
  if (r.throw) return Promise.reject(new TypeError('Failed to fetch'));
  return Promise.resolve({
    ok: !!r.ok, status: r.ok ? 200 : 500,
    text(){ return Promise.resolve(typeof r.body === 'string' ? r.body : JSON.stringify(r.body)); }
  });
};
globalThis.document = {
  head: { appendChild(script){
    const src = String(script.src || '');
    const m = /callback=([A-Za-z0-9_$]+)/.exec(src);
    __jsonp.push(src);
    Promise.resolve().then(function(){
      if (!m){ script.onerror && script.onerror(); return; }
      const fn = globalThis[m[1]];
      if (typeof fn === 'function') fn(__jsonpReply);
    });
  } },
  createElement(t){ return { tagName: 'SCRIPT', src: '', parentNode: null, onerror: null }; }
};
globalThis.setTimeout = function(){ return 1; };
globalThis.clearTimeout = function(){};
"""

DRIVER_B = r"""
globalThis.__out = [];
const ok = (name, cond, extra) => __out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
const snapPayload = (total) => ({ ok: true, schema: 1, snapshot: { version: 1, fetchedAt: Date.now() - 60000, totals: {
  totalUsdt: total === undefined ? 980.68 : total,
  futures: { wallet: 980.66, available: 980.66, unrealized: 0, margin: 980.66 },
  spot: { value: 0.02 }, realizedPnl: 283.97 }, positions: [], openOrders: [], trades: [] } });

globalThis.__run = async function(){
 try {
  /* ---------- 1) 정상 수신 ---------- */
  __net = [{ ok: true, body: snapPayload() }]; __urls = [];
  const r1 = await bnRefresh();
  ok('1-1 수신 성공', r1 === true && bnLiveOk() === true, r1);
  ok('1-2 총 자산 980.68', bnLive.total === 980.68, bnLive.total);
  ok('1-3 GET ?action=binance 로 한 번', __urls.length === 1 && __urls[0].method === 'GET' && __urls[0].url.indexOf('action=binance') >= 0, JSON.stringify(__urls));
  ok('1-4 시트에 쓰지 않음(POST 없음)', __urls.every(u => u.method !== 'POST'), JSON.stringify(__urls));
  ok('1-5 받은 값 저장', (store('maeyo.binance.live.v1') || {}).total === 980.68, '');
  ok('1-6 오류 문구 없음', bnErr === '', bnErr);

  /* ---------- 2) 스냅샷이 아직 없음 ---------- */
  __net = [{ ok: true, body: { ok: true, schema: 1, snapshot: null } }];
  const r2 = await bnRefresh();
  ok('2-1 스냅샷 없으면 false', r2 === false, r2);
  ok('2-2 직전 성공 값 유지', bnLive.total === 980.68, bnLive.total);
  ok('2-3 이유 기록', bnErr === '스냅샷 없음', bnErr);

  /* ---------- 3) fetch 가 막히면 JSONP ---------- */
  __net = [{ throw: true }]; __jsonp = []; __jsonpReply = snapPayload(1234.5);
  const r3 = await bnRefresh();
  ok('3-1 JSONP 폴백 성공', r3 === true && bnLive.total === 1234.5, r3 + '/' + (bnLive && bnLive.total));
  ok('3-2 callback 파라미터로 한 번 더', __jsonp.length === 1 && __jsonp[0].indexOf('callback=') >= 0 && __jsonp[0].indexOf('action=binance') >= 0, JSON.stringify(__jsonp));

  /* ---------- 4) 둘 다 실패해도 직전 값은 지우지 않음 ---------- */
  __net = [{ throw: true }]; __jsonpReply = { ok: false, error: 'boom' };
  const r4 = await bnRefresh();
  ok('4-1 실패', r4 === false, r4);
  ok('4-2 직전 성공 값 유지', bnLive.total === 1234.5, bnLive.total);
  ok('4-3 오류 문구', bnErr === 'boom', bnErr);

  /* ---------- 5) 서버가 ok:false ---------- */
  __net = [{ ok: true, body: { ok: false, error: 'busy' } }]; __jsonpReply = { ok: false, error: 'busy' };
  const r5 = await bnRefresh();
  ok('5-1 ok:false 는 실패', r5 === false && bnErr === 'busy', bnErr);

  /* ---------- 6) 동기화가 꺼져 있으면 요청하지 않음 ---------- */
  __syncOn = false; __urls = [];
  const r6 = await bnRefresh();
  ok('6-1 동기화 꺼짐 — 요청 없음', r6 === false && __urls.length === 0, __urls.length);
  __syncOn = true;

  /* ---------- 7) 동시 호출은 한 번만 ---------- */
  let __resolve = null;
  globalThis.fetch = function(url, opt){
    __urls.push({ url: String(url), method: (opt && opt.method) || 'GET' });
    return new Promise(res => { const body = snapPayload(777); __resolve = () => res({ ok: true, status: 200, text(){ return Promise.resolve(JSON.stringify(body)); } }); });
  };
  const p1 = bnRefresh();
  const p2 = bnRefresh();
  ok('7-1 진행 중이면 두 번째는 건너뜀', p2 === false || (await p2) === false, '');
  if (__resolve) __resolve();
  await p1;
  ok('7-2 첫 요청 결과 반영', bnLive.total === 777, bnLive.total);

 } catch (e){
  __out.push({ name: '예외', pass: false, extra: String(e && e.stack || e) });
 }
 return __out.length;
};
"""

ctx2 = quickjs.Context()
ctx2.set_memory_limit(256 * 1024 * 1024)
ctx2.eval(PRELUDE_B + KEY_MOD + BN_MOD + COMM_MOD + DRIVER_B)
ctx2.eval('__run()')
for _ in range(4000):
    if not ctx2.execute_pending_job():
        break
rows += json.loads(ctx2.eval('JSON.stringify(__out)'))


# ───────────────────────────── C) 구조 ─────────────────────────────

def ctest(name, cond, extra=''):
    rows.append({'name': name, 'pass': bool(cond), 'extra': str(extra)})

i_syncnow = HTML.find('async function syncNow(){')
i_parallel = HTML.find('typeof bnRefresh === \'function\'', i_syncnow)
i_pull = HTML.find('await syncPullOnce()', i_syncnow)
ctest('C-1 syncNow 가 bnRefresh 를 pull 보다 먼저(병렬) 부른다',
      0 < i_parallel < i_pull, (i_syncnow, i_parallel, i_pull))
ctest('C-2 pull 과 병렬로 기다린다(await bnP)', HTML.find('if (bnP) await bnP;', i_syncnow) > 0, '')
ctest('C-3 앱이 열려 있는 동안 5분마다 다시 받는다',
      'setInterval(bnRefresh, BN_EVERY_MS)' in HTML and 'const BN_EVERY_MS = 5 * 60 * 1000' in HTML, '')
ctest('C-4 화면이 다시 보일 때도 syncNow 로 함께 갱신', 'visibilitychange' in HTML and 'syncNow()' in HTML, '')
ctest('C-5 초기 금액 기본값은 734 그대로', 'const ASSET_DEFAULT = 734;' in HTML, '')
ctest('C-6 바이낸스 모듈은 초기 금액·기록을 건드리지 않는다',
      'assetState.initial' not in BN_MOD and 'tradeLog =' not in BN_MOD and 'saveAssetState' not in BN_MOD, '')
ctest('C-7 바이낸스 경로에 쓰기(POST) 없음', 'POST' not in BN_MOD and "'method': 'POST'" not in BN_MOD, '')
ctest('C-8 요청은 읽기 전용 action=binance (+ 동기화 열쇠)', "SYNC_URL + '?action=binance' + syncKeyQs() + '&t='" in BN_MOD, '')
ctest('C-9 기록 기준 계산식 유지(초기 + 실현 − 출금)',
      "' − 총 출금 <b class=\"num\">' + wd.toFixed(2) + '</b> ='" in HTML, '')
ctest('C-10 카드에 기록 기준 병기', 'ass-eq-tag">기록 기준' in HTML, '')

passed = sum(1 for r in rows if r['pass'])
for r in rows:
    if not r['pass']:
        print('FAIL', r['name'], ' →', r['extra'])
    else:
        print('PASS', r['name'], ' →', r['extra'])
print()
print('%d/%d passed' % (passed, len(rows)))
raise SystemExit(0 if passed == len(rows) else 1)
