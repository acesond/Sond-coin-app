#!/usr/bin/env python3
"""실시간 USD/KRW 환율 · 원화(₩) 잔액 환산 테스트.
   실행: python3 scripts/test-fx-krw.py
   · index.html 의 환율 모듈 + 자산현황 블록을 떼어 내, 가짜 네트워크/localStorage 환경에서 돌립니다.
   · 1차(open.er-api) → 2차(frankfurter) 폴백, 성공 환율 캐시, API 전면 장애 시 마지막 성공/오프라인
     기준 표시, 잔액 변경 시 원화 즉시 재계산까지 확인합니다.
"""
import sys, json, quickjs

HTML = open('index.html', encoding='utf-8').read()
START = '/* ---------- 실시간 USD/KRW 환율'
END = '/* ---------- 새벽 BTC 숏 시드'
i = HTML.find(START)
j = HTML.find(END, i)
assert i > 0 and j > i, '환율·자산현황 블록을 찾지 못했습니다'
MODULE = HTML[i:j]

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
let __toasts = [];
function toast(title, body){ __toasts.push(String(title) + ' | ' + String(body || '')); }
function syncSchedule(){ __syncSchedules++; }
let __syncSchedules = 0;
let syncApplying = false;
function syncEnabled(){ return true; }
function renderJournal(){ __renders++; }
function refreshAutoMargin(){}
let __renders = 0;

function El(id){ this.id = id; this.innerHTML = ''; this.textContent = ''; this.className = ''; this.listeners = {}; }
El.prototype.addEventListener = function(t, f){ (this.listeners[t] = this.listeners[t] || []).push(f); };
const __els = {};
['#jAsset','#assInit','#assSave','#assFix','#assFixGo','#assWd','#assWdMemo','#assWdAdd','#assKrw','#assFxBadge','#assKrwSub']
  .forEach(s => { __els[s] = new El(s); });
function $(s){ return __els[s] || null; }
function kst(at, short){ return '2026-11-28 10:00'; }
function escHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function hasFeeRecord(e){ return false; }
function roundTripFee(e){ return NaN; }
function roeOf(entry, px, side, lev){ return NaN; }
function livePriceOf(){ return NaN; }
let tradeLog = [
  { id:'a', sym:'BTCUSDT', status:'closed', margin:500, roe:16, pnl:80 },
  { id:'b', sym:'ETHUSDT', status:'closed', margin:400, roe:-5, pnl:-20 }
];

/* ---------- 가짜 네트워크 ---------- */
globalThis.__net = [];
globalThis.__urls = [];
globalThis.fetch = function(url){
  __urls.push(String(url));
  const req = __net.length ? __net.shift() : { ok:false };
  if (req.throw) return Promise.reject(new Error('network'));
  return Promise.resolve({
    ok: !!req.ok,
    json: function(){ return Promise.resolve(req.body === undefined ? {} : req.body); }
  });
};
globalThis.__timers = []; let __tid = 1;
globalThis.setTimeout = function(fn, ms){ const id = __tid++; __timers.push({ id, fn, ms: ms || 0 }); return id; };
globalThis.clearTimeout = function(id){ const k = __timers.findIndex(t => t.id === id); if (k >= 0) __timers.splice(k, 1); };
globalThis.__intervals = [];
globalThis.setInterval = function(fn, ms){ __intervals.push({ fn, ms }); return __intervals.length; };
globalThis.__vis = [];
globalThis.document = {
  hidden: false,
  addEventListener(t, f){ if (t === 'visibilitychange') __vis.push(f); }
};
"""

DRIVER = r"""
globalThis.__out = [];
const ok = (name, cond, extra) => __out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
const resetFx = () => { fxState = { rate: FX_DEFAULT, at: 0, source: '', live: false, tried: false }; };

globalThis.__run = async function(){
  try {
    /* 1) 기본 상태 — 캐시 없음, 기본 1,400원 */
    loadAssetState();
    resetFx();
    ok('1-1 기본 환율 1400', fxState.rate === 1400, fxState.rate);
    ok('1-2 790 USDT → 약 1,106,000원', krwAmt(790) === '약 1,106,000원', krwAmt(790));
    ok('1-3 첫 배지 = 확인 중', fxBadgeTxt() === '환율 1,400.0원 · 확인 중', fxBadgeTxt());
    ok('1-4 천 단위 쉼표', krwNum(1234567) === '1,234,567', krwNum(1234567));
    ok('1-5 소수 1자리', krwNum(1412.34, 1) === '1,412.3', krwNum(1412.34, 1));
    ok('1-6 범위 밖 환율 거부', !fxRateOk(12) && !fxRateOk(6000) && fxRateOk(1400.5) && !fxRateOk(NaN), '');

    /* 2) 1차 소스 성공 — 1,412.5원 */
    __net = [{ ok:true, body:{ result:'success', rates:{ KRW:1412.5 } } }];
    __urls = [];
    const r2 = await refreshFxRate();
    ok('2-1 1차 소스 성공', r2 === true, r2);
    ok('2-2 환율 1412.5', fxState.rate === 1412.5, fxState.rate);
    ok('2-3 출처 open.er-api', fxState.source === 'open.er-api', fxState.source);
    ok('2-4 배지 실시간', fxBadgeTxt() === '환율 1,412.5원 · 실시간', fxBadgeTxt());
    ok('2-5 요청 URL 1차 소스', __urls[0] === 'https://open.er-api.com/v6/latest/USD', __urls[0]);
    ok('2-6 성공 환율 저장', (store('maeyo.fxRate.v1') || {}).rate === 1412.5, JSON.stringify(store('maeyo.fxRate.v1')));
    ok('2-7 800 USDT → 1,130,000원', krwAmt(800) === '약 1,130,000원', krwAmt(800));

    /* 3) 카드 렌더 — USDT 아래 큰 원화 금액 + 환율 배지 + 보조 줄 */
    renderAssetCard();
    const h = __els['#jAsset'].innerHTML;
    ok('3-1 원화 환산 줄', h.indexOf('원화 환산') >= 0 && h.indexOf('id="assKrw"') >= 0, '');
    ok('3-2 현재 자산 원화 1,121,525원', h.indexOf('약 1,121,525원') >= 0, '');
    ok('3-3 환율 배지 노출', h.indexOf('환율 1,412.5원 · 실시간') >= 0 && h.indexOf('ass-fx live') >= 0, '');
    ok('3-4 초기·실현 원화 보조', h.indexOf('초기 ≈ 1,036,775원') >= 0 && h.indexOf('실현 +84,750원') >= 0, '');
    ok('3-5 보조 줄 id', h.indexOf('id="assKrwSub"') >= 0, '');

    /* 4) 1차 실패 → 2차(frankfurter) 폴백 */
    resetFx();
    __net = [{ ok:false, body:{} }, { ok:true, body:{ amount:1, base:'USD', rates:{ KRW:1405.2 } } }];
    __urls = [];
    const r4 = await refreshFxRate();
    ok('4-1 폴백 성공', r4 === true && fxState.rate === 1405.2, fxState.rate);
    ok('4-2 출처 frankfurter', fxState.source === 'frankfurter', fxState.source);
    ok('4-3 2차 URL 호출(.dev/v1 — CORS 되는 주소)', __urls[1] === 'https://api.frankfurter.dev/v1/latest?from=USD&to=KRW', __urls[1]);
    ok('4-4 폴백도 실시간 배지', fxBadgeTxt() === '환율 1,405.2원 · 실시간', fxBadgeTxt());

    /* 5) 응답에 KRW 없음 → 다음 소스로 */
    resetFx();
    __net = [{ ok:true, body:{ rates:{} } }, { ok:true, body:{ rates:{ KRW:1444 } } }];
    await refreshFxRate();
    ok('5-1 KRW 없는 응답은 건너뜀', fxState.rate === 1444 && fxState.source === 'frankfurter', fxState.rate + '/' + fxState.source);

    /* 6) 두 소스 모두 실패 — 저장된 마지막 성공 환율 유지 */
    store('maeyo.fxRate.v1', { rate:1430, at: 1764300000000, source:'open.er-api' });
    loadFxRate();
    ok('6-1 캐시 복원 1430', fxState.rate === 1430 && fxState.live === false, fxState.rate);
    ok('6-2 캐시 배지 = 마지막 성공', fxBadgeTxt().indexOf('환율 1,430.0원 · 마지막 성공') === 0, fxBadgeTxt());
    __net = [{ throw:true }, { ok:false, body:{} }];
    const r6 = await refreshFxRate();
    ok('6-3 갱신 실패해도 환율 유지', r6 === false && fxState.rate === 1430, fxState.rate);
    ok('6-4 끊기지 않는 원화 표시', krwAmt(790) === '약 1,129,700원', krwAmt(790));

    /* 7) 캐시도 없이 전면 장애 → 기본값 + 오프라인 기준 */
    resetFx();
    store('maeyo.fxRate.v1', null);
    __net = [{ throw:true }, { throw:true }];
    await refreshFxRate();
    ok('7-1 기본 1400 유지', fxState.rate === 1400, fxState.rate);
    ok('7-2 오프라인 기준 배지', fxBadgeTxt() === '환율 1,400.0원 · 오프라인 기준', fxBadgeTxt());
    ok('7-3 오프라인 클래스', fxBadgeCls() === 'ass-fx off', fxBadgeCls());

    /* 8) 잔액 맞추기 → 원화 즉시 재계산 */
    resetFx(); fxState = { rate:1400, at:Date.now(), source:'open.er-api', live:true, tried:true };
    renderAssetCard();
    fixCurrentAsset({ value:'800' });
    ok('8-1 현재 자산 800', Math.abs(currentAsset() - 800) < 0.005, currentAsset());
    renderAssetCard();
    const h8 = __els['#jAsset'].innerHTML;
    ok('8-2 원화도 1,120,000원으로', h8.indexOf('약 1,120,000원') >= 0, '');

    /* 9) updateFxDisplays — 카드 재렌더 없이 원화만 갱신 */
    __els['#assKrw'].textContent = '옛 값';
    fxState = { rate:1500, at:Date.now(), source:'open.er-api', live:true, tried:true };
    updateFxDisplays();
    ok('9-1 인플레이스 갱신', __els['#assKrw'].textContent === '약 1,200,000원', __els['#assKrw'].textContent);
    ok('9-2 배지 클래스 갱신', __els['#assFxBadge'].className === 'ass-fx live', __els['#assFxBadge'].className);
    ok('9-3 보조 줄 갱신', __els['#assKrwSub'].textContent.indexOf('초기 ≈ 1,101,000원') === 0, __els['#assKrwSub'].textContent);

    /* 10) 5분 주기 · 화면 복귀 갱신 등록 */
    __intervals = []; __vis = [];
    __net = [{ ok:true, body:{ rates:{ KRW:1410 } } }];
    store('maeyo.fxRate.v1', null);
    resetFx();
    const sp = startFxUpdates();
    ok('10-1 5분 인터벌 등록', __intervals.length === 1 && __intervals[0].ms === 300000, JSON.stringify(__intervals.map(x => x.ms)));
    ok('10-2 가시성 리스너 등록', __vis.length === 1, __vis.length);
    await sp;
    ok('10-3 시작 시 1회 갱신', fxState.rate === 1410 && fxState.live === true, fxState.rate);
  } catch (e) {
    __out.push({ name: '예외', pass: false, extra: String(e && e.stack || e) });
  }
  return __out.length;
};
"""

ctx = quickjs.Context()
ctx.eval(PRELUDE + MODULE + DRIVER)
ctx.eval('__run()')
for _ in range(2000):
    if not ctx.execute_pending_job():
        break
raw = ctx.eval('JSON.stringify(__out)')
results = json.loads(raw)

fails = 0
for r in results:
    if r['pass']:
        print('PASS %s  → %s' % (r['name'], r['extra']))
    else:
        fails += 1
        print('FAIL %s  → %s' % (r['name'], r['extra']))
print()
print('%d/%d passed' % (len(results) - fails, len(results)))
sys.exit(1 if fails else 0)
