#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Apps Script 바이낸스 탭(action=binance) 을 가짜 스프레드시트에서 돌려 보는 테스트.

실행: python3 scripts/test-binance-tabs.py

확인하는 것
  · doPost action=binance 로 스냅샷을 보내면 바이낸스·포지션·바이낸스주문·체결내역 탭이 그려진다.
  · 숨김 _BinanceJSON 에 저장되고 doGet action=binance 로 그대로 돌아온다(4만 자 넘는 큰 스냅샷 포함).
  · 앱이 쓰는 매매기록·예약주문·자산설정(초기금액 734)은 그대로다 — 이 코드는 손대지 않는다.
  · 포지션·주문·체결이 하나도 없는 빈 스냅샷도 오류 없이 그려진다.
  · 조회 경고(errors)는 '확인 필요' 줄에 남는다.
실제 구글 시트에는 아무것도 쓰지 않습니다(모두 메모리 안 가짜 시트).
"""
import json
import sys

import quickjs

GS = open('scripts/apps-script-sync.gs', encoding='utf-8').read()

PRELUDE = r"""
globalThis.Logger = { log(){} };

globalThis.Utilities = {
  formatDate(d, tz, f) {
    const p = n => (n < 10 ? '0' : '') + n;
    return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) +
      ' ' + p(d.getHours()) + ':' + p(d.getMinutes());
  }
};

function DummyRange(sheet){ this.sheet = sheet; }
['setFontWeight','setFontColor','setBackground','setHorizontalAlignment','setVerticalAlignment',
 'setNumberFormat','setFontSize','merge','breakApart','setWrap','clearContents'].forEach(function(m){
  DummyRange.prototype[m] = function(){ return this; };
});

function Sheet(name){ this.name = name; this.data = []; this.hidden = false; }
Sheet.prototype.getLastRow = function(){ return this.data.length; };
Sheet.prototype.clearContents = function(){ this.data = []; return this; };
Sheet.prototype.hideSheet = function(){ this.hidden = true; };
Sheet.prototype.setFrozenRows = function(){ return this; };
Sheet.prototype.setColumnWidth = function(){ return this; };
Sheet.prototype.getRange = function(r, c, nr, nc){
  const self = this;
  if (typeof r === 'string') return new DummyRange(self);
  nr = nr || 1; nc = nc || 1;
  return {
    getValues(){
      const out = [];
      for (let i = 0; i < nr; i++){
        const row = self.data[r - 1 + i] || [];
        const rr = [];
        for (let j = 0; j < nc; j++){ const v = row[c - 1 + j]; rr.push(v === undefined ? '' : v); }
        out.push(rr);
      }
      return out;
    },
    setValues(m){
      for (let i = 0; i < m.length; i++){
        const ri = r - 1 + i;
        while (self.data.length <= ri) self.data.push([]);
        const row = self.data[ri];
        for (let j = 0; j < m[i].length; j++){
          while (row.length < c - 1 + j + 1) row.push('');
          row[c - 1 + j] = m[i][j];
        }
      }
      return this;
    },
    setValue(v){
      while (self.data.length < r) self.data.push([]);
      const row = self.data[r - 1];
      while (row.length < c) row.push('');
      row[c - 1] = v;
      return this;
    },
    setFontWeight(){ return this; }, setFontColor(){ return this; }, setBackground(){ return this; },
    setHorizontalAlignment(){ return this; }, setVerticalAlignment(){ return this; },
    setNumberFormat(){ return this; }, setFontSize(){ return this; }, merge(){ return this; },
    breakApart(){ return this; },
    setWrap(){ return this; }, clearContents(){ return this; }
  };
};

function FakeSS(){ this.sheets = {}; this.order = []; }
FakeSS.prototype.getSheetByName = function(name){ return this.sheets[name] || null; };
FakeSS.prototype.insertSheet = function(name){ const s = new Sheet(name); this.sheets[name] = s; this.order.push(name); return s; };

globalThis.SS = new FakeSS();
globalThis.SpreadsheetApp = {
  getActive(){ return SS; },
  openById(){ return SS; }
};
globalThis.LockService = { getScriptLock(){ return { tryLock(){ return true; }, releaseLock(){} }; } };

function Out(text){ this.text = String(text); this.mime = ''; }
Out.prototype.setMimeType = function(m){ this.mime = m; return this; };
Out.prototype.getContent = function(){ return this.text; };
globalThis.ContentService = {
  MimeType: { JSON: 'application/json', JAVASCRIPT: 'application/javascript' },
  createTextOutput(t){ return new Out(t); }
};

const __out = [];
function ok(name, cond, extra){ __out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) }); }
function pull(){ return JSON.parse(doGet({ parameter: { action: 'pull' } }).getContent()); }
function postBinance(snap){ return JSON.parse(doPost({ postData: { contents: JSON.stringify({ action:'binance', snapshot: snap }) } }).getContent()); }
function savePost(body){ return JSON.parse(doPost({ postData: { contents: JSON.stringify(body) } }).getContent()); }
function sheetRows(name){ const s = SS.getSheetByName(name); return s ? s.data : null; }
function cellText(name, needle){
  const rows = sheetRows(name) || [];
  for (let i = 0; i < rows.length; i++) for (let j = 0; j < rows[i].length; j++)
    if (String(rows[i][j]).indexOf(needle) >= 0) return rows[i][j];
  return null;
}
"""

DRIVER = r"""
globalThis.__run = function(){
 try {
  const T0 = 1795750071222;
  /* ---------- 앱 데이터가 이미 있는 시트 ---------- */
  const j = SS.insertSheet('_JournalJSON');
  const two = [
    { id:'tl1', sym:'XRPUSDT', code:'XRP', side:'long', lev:5, margin:481.41, entry:0.9469, at:T0-3600000, status:'open' },
    { id:'tl2', sym:'BNBUSDT', code:'BNB', side:'long', lev:5, margin:446.89, entry:549.15, at:T0-7200000, status:'closed', exitPrice:549.15, exitReason:'tp1be', roe:6.28, pnl:28.1 }
  ];
  j.data = [['id','json']].concat(two.map(e => [e.id, JSON.stringify(e)]));
  const oj = SS.insertSheet('_OrdersJSON');
  const oneOrder = { id:'odapp1', sym:'BTCUSDT', code:'BTC', side:'long', kind:'entry', price:58315.9,
    margin:433.43, lev:5, stop:57080.2, t1:62206.9, at:T0-10000, status:'pending', st:T0-10000 };
  oj.data = [['id','json']].concat([[oneOrder.id, JSON.stringify(oneOrder)]]);
  const sy = SS.insertSheet('_Sync');
  sy.data = [['key','value'], ['schema', 2], ['updatedAt', T0], ['ordersUpdatedAt', T0],
             ['asset', JSON.stringify({ initial: 734, withdrawals: [] })], ['count', 2], ['orderCount', 1]];

  const before = pull();
  ok('0-1 시작 상태: 매매기록 2 · 예약주문 1 · 초기금액 734',
     before.count === 2 && before.orderCount === 1 && before.asset.initial === 734,
     JSON.stringify({c: before.count, o: before.orderCount, a: before.asset}));
  // 앱이 한 번 저장한 상태를 만들어 예약주문 탭까지 그려 둔다(바이낸스 동기화가 이걸 지우지 않는지 보려고)
  savePost({ action:'save', journal: two, asset:{initial:734, withdrawals:[]},
             baseUpdatedAt: before.updatedAt, orders:[oneOrder] });
  const appOrdersBefore = JSON.stringify(sheetRows('예약주문'));
  const appJournalBefore = JSON.stringify(sheetRows('매매기록'));
  ok('0-2 앱 탭 그려짐', (sheetRows('예약주문') || []).length === 2 && (sheetRows('매매기록') || []).length === 3,
     JSON.stringify({o:(sheetRows('예약주문')||[]).length, j:(sheetRows('매매기록')||[]).length}));

  /* ---------- 스냅샷 1: 포지션·미체결·체결 있음 ---------- */
  const snap = {
    version: 1, fetchedAt: T0, days: 14,
    totals: {
      totalUsdt: 1502.75,
      futures: { wallet: 1200.5, available: 420.75, unrealized: -12.25, margin: 1188.25,
                 assets: [{ asset:'USDT', wallet:1200.5, available:420.75 }] },
      spot: { usdt: 50.0, value: 59.4, assets: [{ asset:'USDT', free:50, locked:0, value:50 },
                                                  { asset:'XRP', free:10, locked:0, value:9.4 }] },
      funding: { value: 255.0, assets: [{ asset:'USDT', free:255, locked:0, value:255 }] },
      realizedPnl: 42.5, realizedCount: 3
    },
    positions: [
      { sym:'XRPUSDT', side:'short', qty:300, entry:0.9469, mark:0.94, notional:282, margin:56.4,
        lev:5, upnl:2.07, roe:3.67, liq:1.2, mode:'cross' },
      { sym:'BTCUSDT', side:'long', qty:0.01, entry:58315.9, mark:58200, notional:582, margin:116.4,
        lev:5, upnl:-1.16, roe:-1.0, liq:48000, mode:'isolated' }
    ],
    openOrders: [
      { id:'111', sym:'XRPUSDT', side:'long', type:'LIMIT', price:0.93, stop:0, qty:100,
        filled:0, reduceOnly:true, status:'NEW', time:T0-600000 }
    ],
    trades: [
      { id:'XRPUSDT-9', sym:'XRPUSDT', side:'short', price:0.94, qty:300, realizedPnl:-5.5,
        commission:0.12, commissionAsset:'USDT', time:T0-300000, orderId:'7' }
    ],
    errors: []
  };

  let res = postBinance(snap);
  ok('1-1 binance POST ok', res.ok === true, JSON.stringify(res).slice(0, 160));
  ok('1-2 개수 응답', res.positions === 2 && res.openOrders === 1 && res.trades === 1,
     JSON.stringify({p:res.positions,o:res.openOrders,t:res.trades}));

  const bn = sheetRows('바이낸스');
  ok('2-1 바이낸스 탭 생성', !!bn && bn.length > 5, bn && bn.length);
  ok('2-2 총자산 표시', String(cellText('바이낸스', '1502.75')) !== 'null', cellText('바이낸스', '1502.75'));
  ok('2-3 마지막 동기화 표시', String(cellText('바이낸스', '마지막 동기화')).length > 0);
  ok('2-4 현물·자금 지갑 표시', String(cellText('바이낸스', '자금(펀딩) 지갑')).length > 0);
  ok('2-5 실현손익 표시', String(cellText('바이낸스', '+42.50 USDT')).length > 0, cellText('바이낸스', '실현손익'));

  const pos = sheetRows('포지션');
  ok('3-1 포지션 머리글', pos && pos[0][0] === '종목' && pos[0][1] === '방향', pos && pos[0].slice(0,3).join(','));
  ok('3-2 포지션 2행', pos && pos.length === 3, pos && pos.length);
  ok('3-3 숏/롱 라벨', pos && pos[1][1] === '숏' && pos[2][1] === '롱', pos && [pos[1][1], pos[2][1]].join(','));
  ok('3-4 XRP 수량·진입가', pos && pos[1][0] === 'XRPUSDT' && pos[1][3] === 0.9469, pos && pos[1].slice(0,4).join(','));

  const ord = sheetRows('바이낸스주문');
  ok('4-1 미체결 주문 1행', ord && ord.length === 2 && ord[1][1] === 'XRPUSDT', ord && ord.length);
  ok('4-2 축소전용 표시', ord && ord[1][8] === '○', ord && ord[1][8]);

  const tr = sheetRows('체결내역');
  ok('5-1 체결 1행', tr && tr.length === 2 && tr[1][2] === '숏', tr && tr.length);
  ok('5-2 실현손익 값', tr && tr[1][5] === -5.5, tr && tr[1][5]);

  ok('6-1 앱 매매기록 2건 그대로', pull().count === 2, pull().count);
  ok('6-2 앱 예약주문 1건 그대로', pull().orderCount === 1 && pull().orders[0].id === 'odapp1', pull().orderCount);
  ok('6-3 초기금액 734 그대로', pull().asset.initial === 734, JSON.stringify(pull().asset));
  ok('6-4 예약주문 탭 그대로', JSON.stringify(sheetRows('예약주문')) === appOrdersBefore,
     (sheetRows('예약주문') || []).length + '행');
  ok('6-5 매매기록 탭 그대로', JSON.stringify(sheetRows('매매기록')) === appJournalBefore,
     (sheetRows('매매기록') || []).length + '행');

  /* ---------- 되읽기 ---------- */
  const back = JSON.parse(doGet({ parameter: { action:'binance' } }).getContent());
  ok('7-1 binance GET 되읽기', back.ok === true && back.snapshot && back.snapshot.totals.totalUsdt === 1502.75,
     JSON.stringify(back).slice(0, 120));
  ok('7-2 포지션 되읽기', back.snapshot.positions.length === 2 && back.snapshot.positions[0].sym === 'XRPUSDT');

  /* ---------- 큰 스냅샷(4만 자 초과) 조각 저장 ---------- */
  const big = JSON.parse(JSON.stringify(snap));
  big.trades = [];
  for (let i = 0; i < 400; i++) big.trades.push({ id:'XRPUSDT-' + i, sym:'XRPUSDT', side:'long',
    price:0.94 + i / 100000, qty:300, realizedPnl:1.23, commission:0.012345, commissionAsset:'USDT',
    time:T0 - i * 60000, orderId:String(1000 + i), memo:'체결 내역 조각 확인용 더미 행 ' + i });
  const rawLen = JSON.stringify(big).length;
  postBinance(big);
  const jsonRows = sheetRows('_BinanceJSON');
  ok('8-1 큰 스냅샷 여러 조각으로 저장', jsonRows && jsonRows.length >= 3, jsonRows && jsonRows.length + '조각 / ' + rawLen + '자');
  const back2 = JSON.parse(doGet({ parameter: { action:'binance' } }).getContent());
  ok('8-2 큰 스냅샷 되읽기 일치', back2.snapshot && back2.snapshot.trades.length === 400 && back2.snapshot.trades[399].memo.indexOf('399') > 0,
     back2.snapshot && back2.snapshot.trades.length);

  /* ---------- 빈 스냅샷 ---------- */
  const empty = { version:1, fetchedAt:T0 + 1000, days:14,
    totals:{ totalUsdt:734.0, futures:{wallet:0,available:0,unrealized:0,margin:0,assets:[]},
             spot:{usdt:0,value:0,assets:[]}, funding:{value:0,assets:[]}, realizedPnl:0, realizedCount:0 },
    positions:[], openOrders:[], trades:[], errors:['현물: HTTP 418 /sapi/v1/asset/get-funding-asset'] };
  res = postBinance(empty);
  ok('9-1 빈 스냅샷 ok', res.ok === true, JSON.stringify(res).slice(0, 120));
  ok('9-2 빈 포지션 안내문', String(cellText('포지션', '진행 중 포지션 없음')).length > 0);
  ok('9-3 빈 주문 안내문', String(cellText('바이낸스주문', '미체결 주문 없음')).length > 0);
  ok('9-4 빈 체결 안내문', String(cellText('체결내역', '체결 내역 없음')).length > 0);
  ok('9-5 경고 줄에 조회 실패 표시', String(cellText('바이낸스', 'HTTP 418')).length > 0, cellText('바이낸스', '확인 필요'));
  ok('9-6 경고 없으면 없음', String(cellText('바이낸스', '없음')).length > 0);

  /* ---------- 잘못된 본문 ---------- */
  res = postBinance({ nope: 1 });
  ok('10-1 snapshot 없으면 거부', res.ok === false && String(res.error).indexOf('snapshot') >= 0, JSON.stringify(res));
  ok('10-2 거부해도 앱 데이터 그대로', pull().count === 2 && pull().asset.initial === 734);

  /* ---------- 앱이 나중에 저장해도 바이낸스 원본 유지 ---------- */
  savePost({ action:'save', journal: two, asset:{initial:734, withdrawals:[]}, baseUpdatedAt:Date.now()-1000, force:true, orders:[oneOrder] });
  const back3 = JSON.parse(doGet({ parameter: { action:'binance' } }).getContent());
  ok('11-1 앱 저장 뒤에도 바이낸스 스냅샷 남음', back3.snapshot && back3.snapshot.fetchedAt === T0 + 1000,
     back3.snapshot && back3.snapshot.fetchedAt);
  ok('11-2 앱 데이터도 그대로', pull().count === 2 && pull().asset.initial === 734);

  /* ---------- binanceRedraw 수동 실행 ---------- */
  const msg = binanceRedraw();
  ok('12-1 binanceRedraw 동작', String(msg).indexOf('다시 그렸습니다') >= 0, msg);

  globalThis.__result = JSON.stringify({ results: __out });
  return 1;
 } catch (e){ globalThis.__result = JSON.stringify({ results: __out, fatal: String(e && (e.message || e)) + ' || ' + String(e && e.stack) }); }
};
"""

ctx = quickjs.Context()
ctx.eval(PRELUDE + GS + DRIVER)
ctx.eval('__run()')
for _ in range(20000):
    if not ctx.execute_pending_job():
        break
raw = ctx.get('__result')
data = json.loads(raw) if raw else None
if data is None:
    print('RAW: no result')
    sys.exit(1)
if data.get('fatal'):
    print('FATAL:', data['fatal'][:2000])
fails = [r for r in data['results'] if not r['pass']]
for r in data['results']:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + (('  → ' + r['extra']) if r['extra'] != '' else ''))
print(f"\n{len(data['results']) - len(fails)}/{len(data['results'])} passed")
sys.exit(1 if fails or data.get('fatal') else 0)
