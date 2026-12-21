#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""동기화 열쇠·시트 저장·알림 보호 테스트 (2026-12-22 점검 후속).

실행: python3 scripts/test-sync-key.py

점검에서 확인한 문제
  · 시트 웹앱 주소가 공개 저장소에 있고 열쇠 검사가 없어, 주소만 알면 누구나 매매기록을 읽고 지울 수 있었다.
  · 잠금 화면 뒤에서도 앱이 시트 기록을 받아 왔다.
  · 앱을 열 때마다 바뀐 게 없어도 전체를 다시 저장했고(15초에 끊김), CORS 로 응답을 못 읽은 저장은
    기록 id 만 보고 성공으로 표시해 청산·메모 수정이 저장되지 않아도 «동기화됨»이 떴다.
  · ntfy 토픽이 공개돼 있었고, 오래된 가설로도 경고 없이 알림이 나갔다.

확인하는 것
  S) apps-script-sync.gs — 열쇠를 만들기 전엔 예전처럼 열림 / 만든 뒤엔 열쇠 없는 GET·JSONP·POST 거절,
     거절은 잠금을 잡기 전에, 지문만 저장, 끄기
  C) index.html 동기화 모듈 — 열쇠 동봉(GET·JSONP·POST), #key= 링크 저장 후 주소에서 지움, 열쇠 요구 시
     «동기화 열쇠 필요» 배지, 시트와 같으면 저장 생략, no-cors 확인은 내용 비교, 잠금 해제 뒤에만 시작
  P) ntfy_alert.py · binance_sync.py — 토픽 비밀값, 열쇠 동봉, 오래된 가설 경고, 자체 점검
실제 시트·ntfy·GitHub 에는 아무것도 보내지 않습니다.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import uuid
from datetime import datetime, timedelta

import quickjs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
HTML = open('index.html', encoding='utf-8').read()
GS = open('scripts/apps-script-sync.gs', encoding='utf-8').read()
HARNESS = open('scripts/test-sync-harness.py', encoding='utf-8').read()

results = []


def ok(name, cond, extra=''):
    results.append({'name': name, 'pass': bool(cond), 'extra': str(extra)})


def py_str(src, name):
    m = re.search(name + r' = r"""(.*?)"""', src, re.S)
    assert m, name + ' 를 찾지 못했습니다'
    return m.group(1)


def js_sha256_bytes(s):
    return json.dumps([b - 256 if b > 127 else b for b in hashlib.sha256(s.encode('utf-8')).digest()])


# ───────────────────────────── S) Apps Script ─────────────────────────────
GS_PRELUDE = py_str(open('scripts/test-apps-script-orders.py', encoding='utf-8').read(), 'PRELUDE')
GS_EXTRA = r"""
globalThis.__logs = [];
globalThis.Logger = { log(m){ __logs.push(String(m)); } };
Utilities.DigestAlgorithm = { SHA_256: 'SHA_256' };
Utilities.Charset = { UTF_8: 'UTF_8' };
Utilities.computeDigest = function(alg, s){ return JSON.parse(pySha(String(s))); };
Utilities.getUuid = function(){ return pyUuid(); };
globalThis.__tryLocks = 0;
globalThis.LockService = { getScriptLock(){ return { tryLock(){ __tryLocks++; return true; }, releaseLock(){} }; } };
function get(params){ return JSON.parse(doGet({ parameter: params }).getContent()); }
function post(body){ return JSON.parse(doPost({ postData: { contents: JSON.stringify(body) } }).getContent()); }
"""
GS_DRIVER = r"""
globalThis.__run = function(){
 try {
  const J = [{ id:'tl-a', sym:'BTCUSDT', code:'BTC', side:'short', lev:5, margin:100, entry:47000, stop:48000,
               t1:46000, t2:45000, at:1797000000000, status:'open' }];
  const js = SS.insertSheet('_JournalJSON'); js.data = [['id','json'], ['tl-a', JSON.stringify(J[0])]];
  const sy = SS.insertSheet('_Sync'); sy.data = [['key','value'], ['schema', 2], ['updatedAt', 1797000000000],
                                                ['asset', JSON.stringify({ initial: 734, withdrawals: [] })]];

  /* 1) 열쇠를 만들기 전 — 예전처럼 누구나(앱·스크립트가 먼저 바뀌어도 안 끊기게) */
  let r = get({ action: 'pull' });
  ok('S-1 열쇠 전: 열쇠 없이 pull 됨', r.ok === true && r.count === 1, JSON.stringify(r).slice(0, 60));
  r = get({ action: 'ping' });
  ok('S-2 열쇠 전: ping auth=false', r.ok === true && r.auth === false && r.count === 1, JSON.stringify(r));
  r = get({ action: 'pull', key: 'anything' });
  ok('S-3 열쇠 전: 열쇠를 보내도 무시하고 됨', r.ok === true, r.ok);

  /* 2) setupSyncKey */
  const key = setupSyncKey();
  const au = SS.getSheetByName('_Auth');
  ok('S-4 열쇠는 64자리 hex', /^[0-9a-f]{64}$/.test(key), key.length);
  ok('S-5 _Auth 숨김 시트에 지문만(열쇠 원문 없음)',
     au && au.hidden === true && au.data[0][1] === pyHex(key) && JSON.stringify(au.data).indexOf(key) < 0,
     au && JSON.stringify(au.data).slice(0, 90));
  ok('S-6 실행 로그에 앱 링크(#key=)·binance.env·GitHub 안내',
     __logs.some(l => l.indexOf('https://acesond.github.io/Sond-coin-app/#key=' + key) >= 0)
     && __logs.some(l => l.indexOf('SYNC_KEY=' + key) >= 0) && __logs.some(l => l.indexOf('Secrets') >= 0), __logs.length);

  /* 3) 읽기 */
  r = get({ action: 'pull' });
  ok('S-7 열쇠 없는 pull 거절', r.ok === false && r.error === 'auth' && !r.journal, JSON.stringify(r));
  r = get({ action: 'pull', key: 'deadbeef' });
  ok('S-8 틀린 열쇠 pull 거절', r.ok === false && r.error === 'auth', JSON.stringify(r));
  r = get({ action: 'pull', key: key });
  ok('S-9 맞는 열쇠 pull 됨', r.ok === true && r.journal.length === 1 && r.journal[0].id === 'tl-a', r.count);
  r = get({ action: 'pull', key: '  ' + key + '\n' });
  ok('S-10 앞뒤 공백 붙은 열쇠도 됨(붙여넣기)', r.ok === true, r.ok);
  ok('S-11 열쇠 없는 binance·orders 도 거절',
     get({ action: 'binance' }).error === 'auth' && get({ action: 'orders' }).error === 'auth', '');
  r = get({ action: 'ping' });
  ok('S-12 ping 은 열쇠 없이도 살아 있음만(auth=true, 건수 없음)', r.ok === true && r.auth === true && r.count === undefined, JSON.stringify(r));
  r = get({ action: 'ping', key: key });
  ok('S-13 맞는 열쇠 ping 은 건수까지', r.ok === true && r.count === 1, JSON.stringify(r));
  const jp = doGet({ parameter: { action: 'pull', callback: '__cb' } }).getContent();
  ok('S-14 JSONP 도 열쇠 없으면 거절', /^__cb\(\{"ok":false,"error":"auth"/.test(jp), jp.slice(0, 50));

  /* 4) 쓰기 — 거절은 잠금 잡기 전에 */
  __tryLocks = 0;
  r = post({ action: 'save', journal: [], asset: { initial: 1, withdrawals: [] } });
  ok('S-15 열쇠 없는 save 거절', r.ok === false && r.error === 'auth', JSON.stringify(r));
  ok('S-16 거절할 땐 잠금을 잡지 않음', __tryLocks === 0, __tryLocks);
  r = post({ action: 'delete', ids: ['tl-a'] });
  ok('S-17 열쇠 없는 delete 거절', r.ok === false && r.error === 'auth', JSON.stringify(r));
  r = post({ action: 'binance', snapshot: { totals: { totalUsdt: 1 } } });
  ok('S-18 열쇠 없는 binance 쓰기 거절', r.ok === false && r.error === 'auth', JSON.stringify(r));
  r = get({ action: 'pull', key: key });
  ok('S-19 거절 뒤에도 기록 1건·자산 734 그대로', r.journal.length === 1 && r.asset.initial === 734, JSON.stringify(r.asset));
  r = post({ action: 'save', key: key, journal: J.concat([Object.assign({}, J[0], { id: 'tl-b' })]),
             asset: { initial: 734, withdrawals: [] }, baseUpdatedAt: 1797000000000 });
  ok('S-20 맞는 열쇠 save 됨(잠금 사용)', r.ok === true && r.count === 2 && __tryLocks === 1, JSON.stringify(r).slice(0, 60));
  ok('S-21 열쇠는 기록에 저장되지 않음', JSON.stringify(SS.getSheetByName('_JournalJSON').data).indexOf(key) < 0
     && JSON.stringify(SS.getSheetByName('_Sync').data).indexOf(key) < 0, '');

  /* 5) 열쇠 바꾸기 · 끄기 */
  const key2 = setupSyncKey();
  ok('S-22 다시 만들면 예전 열쇠 무효', key2 !== key && get({ action: 'pull', key: key }).error === 'auth'
     && get({ action: 'pull', key: key2 }).ok === true, '');
  disableSyncKey();
  r = get({ action: 'pull' });
  ok('S-23 disableSyncKey 뒤엔 다시 열림', r.ok === true && r.count === 2, r.count);
 } catch (e){ ok('S-예외', false, String(e && (e.message || e)) + ' ' + String(e && e.stack)); }
 return JSON.stringify(__out);
};
"""
ctx = quickjs.Context()
ctx.add_callable('pySha', js_sha256_bytes)
ctx.add_callable('pyHex', lambda s: hashlib.sha256(s.encode('utf-8')).hexdigest())
ctx.add_callable('pyUuid', lambda: str(uuid.uuid4()))
ctx.eval(GS_PRELUDE + GS_EXTRA + GS + GS_DRIVER)
for row in json.loads(ctx.eval('__run()')):
    results.append({'name': row['name'], 'pass': row['pass'], 'extra': str(row['extra'])})

# ───────────────────────────── C) 앱 동기화 모듈 ─────────────────────────────
H0 = HTML.find('function marginOf(e){')
H1 = HTML.find('/* 수수료 반영 순손익', H0)
i0 = HTML.find('/* ========================= 구글 시트 자동 동기화')
i1 = HTML.find('/* 진입 시점 근거 스냅샷 */', i0)
assert 0 < H0 < H1 and 0 < i0 < i1
HELPERS = HTML[H0:H1]
MODULE = HTML[i0:i1]
C_PRELUDE = py_str(HARNESS, 'PRELUDE')
# 링크(#key=)로 들어온 열쇠 — 모듈을 읽는 순간 저장하고 주소에서 지워야 함
C_LOC = r"""
globalThis.location = { hash: '#key=LINKKEY123&tab=journal', pathname: '/Sond-coin-app/', search: '' };
globalThis.__replaced = [];
globalThis.history = { replaceState(a, b, url){ __replaced.push(String(url)); location.hash = String(url).split('#')[1] ? '#' + String(url).split('#')[1] : ''; } };
"""
C_DRIVER = r"""
/* 가짜 서버에 열쇠 검사 + 요청 기록 + «바빠서 저장 안 함» 흉내를 덧씌웁니다 */
const __fetch0 = globalThis.fetch;
const __req = [];
SRV.needKey = ''; SRV.dropNoCors = false;
function keyOfUrl(u){ const m = /[?&]key=([^&]*)/.exec(String(u)); return m ? decodeURIComponent(m[1]) : ''; }
function authFail(){ return { ok:true, status:200, text(){ return Promise.resolve(JSON.stringify({ ok:false, error:'auth', reason:'auth' })); } }; }
globalThis.fetch = function(url, opt){
  opt = opt || {};
  const isGet = !opt.method || opt.method === 'GET';
  let body = null; try { body = opt.body ? JSON.parse(opt.body) : null; } catch (e){}
  __req.push({ url: String(url), method: isGet ? 'GET' : 'POST', mode: opt.mode || '', key: isGet ? keyOfUrl(url) : (body && body.key) || '' });
  const k = isGet ? keyOfUrl(url) : ((body && body.key) || '');
  if (SRV.needKey && k !== SRV.needKey && SRV.mode !== 'down'){
    if (isGet && SRV.mode === 'corsget') return Promise.reject(new TypeError('Failed to fetch'));
    if (opt.mode === 'no-cors') return Promise.resolve({ ok:true, status:0, type:'opaque', text(){ return Promise.resolve(''); } });
    return Promise.resolve(authFail());
  }
  if (opt.mode === 'no-cors' && SRV.dropNoCors) return Promise.resolve({ ok:true, status:0, type:'opaque', text(){ return Promise.resolve(''); } });
  return __fetch0(url, opt);
};
const __head0 = document.head.appendChild;
const __jsonpSrc = [];
document.head.appendChild = function(script){ __jsonpSrc.push(String(script.src || '')); return __head0.call(this, script); };
function rst(opt){ reset(opt); SRV.needKey = ''; SRV.dropNoCors = false; }
function posts(){ return __req.filter(r => r.method === 'POST'); }
function clearReq(){ __req.length = 0; __jsonpSrc.length = 0; }

globalThis.__run = async function(){
 try {
  /* C-0) 링크로 들어온 열쇠 */
  ok('C-1 #key= 링크의 열쇠를 이 기기에 저장', syncKey() === 'LINKKEY123', syncKey());
  ok('C-2 주소창에서 열쇠만 지우고 나머지(#tab=journal)는 남김',
     __replaced.length === 1 && __replaced[0] === '/Sond-coin-app/#tab=journal', JSON.stringify(__replaced));

  /* C-1) 열쇠가 없으면 아무것도 붙이지 않음(열쇠 전 시트와 그대로 호환) */
  rst({ serverHasSeed: true }); clearReq();
  tradeLog = [clone(SEED), clone(ENTRY2)];
  syncNow(); await pump(40);
  ok('C-3 열쇠 없으면 GET 에 key 없음', __req.filter(r => r.method === 'GET').every(r => r.url.indexOf('key=') < 0), JSON.stringify(__req.map(r => r.url.slice(-40))));
  ok('C-4 열쇠 없으면 POST 본문에 key 없음', posts().length === 1 && posts()[0].key === '', JSON.stringify(posts()));
  ok('C-5 그래도 저장은 됨(열쇠 없는 시트)', SRV.journal.length === 2 && badge().cls.indexOf('ok') >= 0, badge().txt);

  /* C-2) 열쇠가 있으면 GET·POST 에 함께 */
  rst({ serverHasSeed: true }); clearReq();
  SRV.needKey = 'K-777'; syncSetKey(' K-777 ');
  tradeLog = [clone(SEED), clone(ENTRY2)];
  syncNow(); await pump(40);
  ok('C-6 붙여넣은 열쇠의 공백은 지움', syncKey() === 'K-777', JSON.stringify(syncKey()));
  ok('C-7 pull GET 에 key', __req.some(r => r.method === 'GET' && r.key === 'K-777' && r.url.indexOf('action=pull') >= 0), JSON.stringify(__req.map(r => r.url.slice(-50))));
  ok('C-8 save POST 본문에 key', posts().length === 1 && posts()[0].key === 'K-777', JSON.stringify(posts()));
  ok('C-9 열쇠가 맞으면 저장·배지 정상', SRV.journal.length === 2 && badge().cls.indexOf('ok') >= 0, badge().txt);

  /* C-3) JSONP 로 돌아갈 때도 key */
  rst({ serverHasSeed: true }); clearReq();
  SRV.needKey = 'K-777'; syncSetKey('K-777'); SRV.mode = 'corsget';
  tradeLog = [clone(SEED)];
  syncNow(); await pump(40);
  ok('C-10 JSONP 주소에도 key', __jsonpSrc.length > 0 && __jsonpSrc.every(s => s.indexOf('key=K-777') >= 0), JSON.stringify(__jsonpSrc.map(s => s.slice(-60))));

  /* C-4) 시트가 열쇠를 요구하는데 이 기기에 없음/틀림 */
  rst({ serverHasSeed: true }); clearReq();
  SRV.needKey = 'K-777';
  tradeLog = [clone(SEED), clone(ENTRY2)];
  syncNow(); await pump(40);
  ok('C-11 열쇠 없으면 «동기화 열쇠 필요» 배지', badge().cls.indexOf('err') >= 0 && badge().txt.indexOf('동기화 열쇠 필요') >= 0, badge().txt);
  ok('C-12 그 상태를 기억(auth)', syncState.auth === true && (store(SYNC_STAT_KEY) || {}).auth === true, JSON.stringify(store(SYNC_STAT_KEY)));
  ok('C-13 열쇠 없으면 저장 시도 안 함·이 기기 기록 그대로', posts().length === 0 && tradeLog.length === 2, posts().length);
  syncSetKey('wrong'); clearReq();
  syncNow(); await pump(40);
  ok('C-14 틀린 열쇠도 같은 배지', badge().txt.indexOf('동기화 열쇠 필요') >= 0 && posts().length === 0, badge().txt);
  syncSetKey('K-777');
  syncNow(); await pump(40);
  ok('C-15 맞는 열쇠를 넣으면 바로 정상', badge().cls.indexOf('ok') >= 0 && syncState.auth === false && SRV.journal.length === 2, badge().txt);

  /* C-5) 시트와 같으면 저장 생략 */
  rst({ serverHasSeed: true }); clearReq();
  tradeLog = [clone(SEED)];
  syncNow(); await pump(40);
  ok('C-16 시트와 같으면 POST 없음', posts().length === 0 && SRV.saves.length === 0, SRV.saves.length);
  ok('C-17 그래도 동기화됨 배지', badge().cls.indexOf('ok') >= 0, badge().txt);
  tradeLog[0] = Object.assign(clone(SEED), { memo: '복기 메모 수정' });
  saveTradeLog(); flushTimers(); await pump(40);      /* 앱에서 메모를 고치면 이 경로(모아서 올리기)로 갑니다 */
  ok('C-18 메모만 바뀌어도 저장', SRV.saves.length === 1 && SRV.journal[0].memo === '복기 메모 수정', SRV.saves.length);
  syncNow(); await pump(40);
  ok('C-19 저장 뒤 다시 열면 또 생략', SRV.saves.length === 1, SRV.saves.length);

  /* C-6) 아직 못 올린 자산(대기)이 시트와 같아졌으면 대기 표시를 지움 */
  rst({ serverHasSeed: true }); clearReq();
  tradeLog = [clone(SEED)];
  store(ASSET_PENDING_KEY, { at: Date.now(), initial: 734, withdrawals: [], corr: [], anchor: null });
  syncNow(); await pump(40);
  ok('C-20 대기 자산 = 시트 → 저장 없이 대기 해제', SRV.saves.length === 0 && !syncPendingAsset(), JSON.stringify(store(ASSET_PENDING_KEY)));
  store(ASSET_PENDING_KEY, { at: Date.now(), initial: 800, withdrawals: [], corr: [], anchor: null });
  syncNow(); await pump(40);
  ok('C-21 대기 자산이 다르면 저장', SRV.saves.length === 1 && SRV.asset.initial === 800 && !syncPendingAsset(), JSON.stringify(SRV.asset));

  /* C-7) CORS 로 응답을 못 읽은 저장 — 시트 내용으로 확인 */
  rst({}); clearReq();
  const OPEN = Object.assign(clone(ENTRY2), { status: 'open' });
  SRV.journal = [clone(SEED), clone(OPEN)]; SRV.updatedAt = 1795500000000;
  store(SYNC_TS_KEY, 1795500000000);
  store(SYNC_SEEN_KEY, [SEED.id, OPEN.id]);
  SRV.mode = 'corspost'; SRV.dropNoCors = true;      /* 시트가 바빠서(잠금) 저장을 안 함 */
  tradeLog = [clone(SEED), Object.assign(clone(OPEN), { status: 'closed', exitAt: 1795700000000, exitPrice: 3200, exitReason: 'tp1' })];
  saveTradeLog(); flushTimers(); await pump(60);
  ok('C-22 저장 안 된 청산을 «동기화됨»으로 보이지 않음', badge().cls.indexOf('err') >= 0, badge().txt);
  ok('C-23 시트는 여전히 진행 중(실제로 저장 안 됨)', SRV.journal.find(e => e.id === OPEN.id).status === 'open', '');
  SRV.dropNoCors = false; clearReq();
  syncPushNow(); await pump(60);
  ok('C-24 저장되면 내용 확인 후 정상', badge().cls.indexOf('ok') >= 0 && SRV.journal.find(e => e.id === OPEN.id).status === 'closed', badge().txt);
 } catch (e){ ok('C-예외', false, String(e && (e.message || e)) + ' ' + String(e && e.stack)); }
 globalThis.__result = JSON.stringify(__out);
 return 1;
};
"""
ctx2 = quickjs.Context()
ctx2.eval(HELPERS + C_LOC + C_PRELUDE + MODULE + C_DRIVER)
ctx2.eval('__run()')
for _ in range(40000):
    if not ctx2.execute_pending_job():
        break
for row in json.loads(ctx2.get('__result') or '[]'):
    results.append({'name': row['name'], 'pass': row['pass'], 'extra': str(row['extra'])})

# 정적 확인 — 저장 제한시간 · 잠금 해제 뒤 시작
gs_lock = re.search(r'tryLock\((\d+)\)', GS)
post_ms = re.search(r'const SYNC_POST_MS = (\d+);', HTML)
ok('C-25 앱 저장 제한시간 > 시트 잠금 대기', gs_lock and post_ms and int(post_ms.group(1)) > int(gs_lock.group(1)) + 5000,
   (post_ms and post_ms.group(1), gs_lock and gs_lock.group(1)))
tail = HTML[HTML.rfind('function bootApp(){'):]
ok('C-26 앱 시작은 bootApp — 잠겨 있으면 기다림', "if (document.documentElement.classList.contains('locked')) return;" in tail
   and "document.addEventListener('DOMContentLoaded', bootApp);" in tail and "\nelse init();" not in HTML, '')
lock_ok = HTML[HTML.find('async function lockSubmit(){'):HTML.find('function lockInit(){')]
ok('C-27 비밀번호를 맞히면 그때 시작', "if (typeof bootApp === 'function') bootApp();" in lock_ok, '')
ok('C-28 init() 을 직접 부르는 곳은 bootApp 하나', HTML.count('init();') == 1 and '  init();\n}' in tail, HTML.count('init();'))

# ───────────────────────────── P) 파이썬 ─────────────────────────────
sys.path.insert(0, os.path.join(ROOT, 'scripts'))


def topic_with(env_topic):
    env = dict(os.environ)
    env.pop('NTFY_TOPIC', None)
    if env_topic is not None:
        env['NTFY_TOPIC'] = env_topic
    code = "import sys; sys.path.insert(0, 'scripts'); import ntfy_alert as n; print(n.TOPIC_URL)"
    return subprocess.run([sys.executable, '-I', '-c', code], env=env, capture_output=True, text=True, cwd=ROOT).stdout.strip()


ok('P-1 토픽 비밀값(이름)', topic_with('sond-abc-XYZ123') == 'https://ntfy.sh/sond-abc-XYZ123', topic_with('sond-abc-XYZ123'))
ok('P-2 토픽 비밀값(전체 주소)', topic_with('https://ntfy.example/t1') == 'https://ntfy.example/t1', '')
ok('P-3 비밀값 없으면 옮기는 동안 예전 토픽', topic_with(None) == 'https://ntfy.sh/sond-coin-9842k', topic_with(None))

import ntfy_alert as na  # noqa: E402

seen = {}


def fake_http(url, timeout=25, retries=3):
    seen['url'] = url
    return seen.get('reply', {'ok': True, 'orders': [], 'ordersUpdatedAt': 1})


na.http_json = fake_http
old_env = os.environ.get('SYNC_KEY')
os.environ.pop('SYNC_KEY', None)
na.fetch_pending_orders('https://script.example/exec', verbose=False)
ok('P-4 SYNC_KEY 없으면 key 를 붙이지 않음', 'key=' not in seen['url'], seen['url'])
os.environ['SYNC_KEY'] = 'abc/123+='
na.fetch_pending_orders('https://script.example/exec', verbose=False)
ok('P-5 SYNC_KEY 있으면 URL 인코딩해 붙임', '&key=abc%2F123%2B%3D&' in seen['url'], seen['url'])
seen['reply'] = {'ok': False, 'error': 'auth', 'reason': 'auth'}
r = na.fetch_pending_orders('https://script.example/exec', verbose=False)
ok('P-6 열쇠 거절이면 이유를 알려 줌', r['ok'] is False and 'SYNC_KEY' in r['why'], r['why'])
if old_env is None:
    os.environ.pop('SYNC_KEY', None)
else:
    os.environ['SYNC_KEY'] = old_env

hv = na.HYP_DATA['HYP_VERSION']
m = re.match(r'^(\d{4})-(\d{2})-(\d{2})-(\d{2})(\d{2})$', hv)
at = datetime(int(m[1]), int(m[2]), int(m[3]), int(m[4]), int(m[5]), tzinfo=na.KST)
ok('P-7 35.9시간 — 경고 없음', na.stale_note(at + timedelta(hours=35.9)) == '', '')
n36 = na.stale_note(at + timedelta(hours=36))
ok('P-8 36시간 — 경고 줄(앱과 같은 기준)', n36.startswith('⚠️ 오래된 가설') and '36시간' in n36, n36[:40])
n53 = na.stale_note(at + timedelta(hours=53.2))
ok('P-9 2일 넘으면 «D일 H시간» 표기(앱과 같음)', '2일 5시간' in n53, n53[:40])
ok('P-10 경고 태그는 맨 앞에 한 번만', na.with_stale_tag('white_check_mark,bell', n36) == 'warning,white_check_mark,bell'
   and na.with_stale_tag('warning,bell', n36) == 'warning,bell' and na.with_stale_tag('zap,bell', '') == 'zap,bell', '')

src_main = open('scripts/ntfy_alert.py', encoding='utf-8').read()
ok('P-11 3/3·1H 마감·예약주문 알림에 경고를 붙임',
   src_main.count('body = note + ') == 2 and 'note + al["body"]' in src_main, src_main.count('body = note + '))
ok('P-12 자동 1 알림(4H 캔들 새 계산)엔 안 붙임', 'body = note + auto1_body' not in src_main, '')

bs = subprocess.run([sys.executable, '-I', 'scripts/binance_sync.py', '--selftest'], capture_output=True, text=True, cwd=ROOT)
ok('P-13 binance_sync 자체 점검(열쇠 동봉·열쇠 오류 즉시·알림 깨우기 요청 모양)', bs.returncode == 0 and 'selftest ok' in bs.stdout, (bs.stdout + bs.stderr)[-200:])

wf = open('.github/workflows/coin-alert.yml', encoding='utf-8').read()
ok('P-14 워크플로가 NTFY_TOPIC·SYNC_KEY 비밀값을 넘김', '${{ secrets.NTFY_TOPIC }}' in wf and '${{ secrets.SYNC_KEY }}' in wf, '')
ok('P-15 예약 시각이 몰리는 정각·15분 단위를 피함', "cron: '7,22,37,52 * * * *'" in wf and '*/15' not in wf.split('on:')[1].split('workflow_dispatch')[0], '')
ok('P-16 동시 실행은 하나씩(concurrency)', 'group: coin-alert' in wf and 'cancel-in-progress: false' in wf, '')
readme = open('README.md', encoding='utf-8').read()
ok('P-17 README 에 토픽 이름을 적지 않음', 'ntfy.sh/sond-coin-9842k' not in readme, '')

fails = [r for r in results if not r['pass']]
for r in results:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + (('  → ' + r['extra']) if r['extra'] not in ('', 'None') else ''))
print(f"\n{len(results) - len(fails)}/{len(results)} passed")
sys.exit(1 if fails else 0)
