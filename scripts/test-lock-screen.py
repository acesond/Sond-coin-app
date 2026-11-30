#!/usr/bin/env python3
"""비밀번호 잠금 화면 테스트 (2026-12-01 · 이슈 #86)
   실행: python3 scripts/test-lock-screen.py

   · 요청(성훈님, 이슈 #86): "손디코인분석에 비밀번호 잠금 화면을 달아 달라.
     원본 비밀번호는 어디에도 남기지 말고 솔트+SHA-256 해시만 쓰고, 한 번 열면 그 기기에서는
     계속 열리게, 상단에 🔒 잠금 버튼으로 다시 잠글 수 있게."
   · 원본 비밀번호는 코드·테스트·문서 어디에도 두지 않습니다. 기대 해시만 씁니다.
     '올바른 비밀번호로 열림' 경로는 crypto.subtle.digest를 기대 해시로 바꿔 끼워 검증하고,
     해시 계산 자체(솔트·hex)는 'abc' 같은 시험 문자열을 파이썬 hashlib과 맞대어 확인합니다.

   A. 순수 로직 (quickjs — 브라우저 없이 항상 실행)
     1) lockHex — 바이트 → 소문자 2자리 hex
     2) lockMatch — 기대 해시만 통과(대소문자 무시·길이 64·그 외 거부)
     3) 저장 상태 — 값이 해시면 열림, 다르거나 저장 불가(사생활 모드)면 잠김
     4) 저장·삭제 — 해제 시 해시 저장, 🔒 잠금 시 삭제
     5) 계약 — 솔트 'sond-auth-v1:'·해시가 <html data-lock-hash> 한 곳에만 있다
   B. 화면 구조 (index.html 정적 확인)
     6) 기본이 잠김(html class="locked") — 스크립트가 죽어도 본문이 새지 않음
     7) 잠금 동안 본문 비노출 CSS — visibility:hidden
     8) 입력창·보기 토글·해제 버튼·상단 잠금 버튼이 한 벌로 존재
     9) 기존 기능(코인 분석·구글 시트·종목 조회) 흔적 유지
   C. 실제 브라우저 (playwright 크롬 — 없으면 SKIP)
    10) 390×844 잠금 화면이 화면을 덮고 본문은 보이지 않음 + 가로 넘침 0
    11) 틀린 비밀번호 — 잠김 유지, 오류 문구 표시, 입력창은 그대로 보임
    12) 보기 토글 — password ↔ text
    13) 올바른 해시 경로 — 해제 + localStorage 저장 + 본문 표시
    14) 새로고침 — 저장된 기기에서는 잠금 화면 없이 열림
    15) 🔒 잠금 버튼 — 저장값 삭제 + 즉시 잠금 + 입력창 초점
    16) 1280×900 — 잠금 화면 레이아웃·가로 넘침 0
"""
import sys, json, re, hashlib, importlib.util

HTML = open('index.html', encoding='utf-8').read()
out = []


def ok(name, cond, extra=''):
    out.append({'name': name, 'pass': bool(cond), 'extra': '' if cond else extra})


# ---------------------------------------------------------------- 대상 코드
def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


HASH = re.search(r'data-lock-hash="([0-9a-f]{64})"', HTML)
HASH = HASH.group(1) if HASH else ''
PURE = block("const LOCK_KEY = 'sond_coin_auth_v1';", "\nfunction lockSetMsg(", '잠금 순수 함수')


# ---------------------------------------------------------------- A. 순수 로직
PRELUDE = """
var window = { SOND_LOCK_HASH: %s };
function makeStorage(v, throwOn){
  return {
    _v: v, _t: !!throwOn,
    getItem: function(k){ if (this._t) throw new Error('blocked'); return this._v; },
    setItem: function(k, val){ if (this._t) throw new Error('blocked'); this._v = val; window.__lastSet = [k, val]; },
    removeItem: function(k){ if (this._t) throw new Error('blocked'); this._v = null; window.__removed = k; }
  };
}
var localStorage = makeStorage(null, false);
""" % json.dumps(HASH)

DRIVER = """
var __results = [];
function t(name, fn){ try { __results.push({name:name, pass:!!fn(), extra:''}); }
  catch(e){ __results.push({name:name, pass:false, extra:String(e)}); } }

t('1-1 lockHex 32바이트 0 → 64자 0', function(){
  return lockHex(new Uint8Array(32).buffer) === new Array(65).join('0');
});
t('1-2 lockHex 소문자 2자리 채움', function(){
  return lockHex(new Uint8Array([0,1,15,16,255]).buffer) === '00010f10ff';
});
t('2-1 기대 해시 통과', function(){ return lockMatch(LOCK_HASH) === true; });
t('2-2 대문자 해시도 같은 값으로 인정', function(){ return lockMatch(LOCK_HASH.toUpperCase()) === true; });
t('2-3 한 글자만 달라도 거부', function(){
  var bad = (LOCK_HASH[0] === 'a' ? 'b' : 'a') + LOCK_HASH.slice(1);
  return lockMatch(bad) === false;
});
t('2-4 빈 값·null·짧은 값 거부', function(){
  return lockMatch('') === false && lockMatch(null) === false && lockMatch(undefined) === false
      && lockMatch(LOCK_HASH.slice(0, 63)) === false;
});
t('2-5 다른 해시 거부', function(){ return lockMatch('f'.repeat(64)) === false; });
t('3-1 저장값이 해시면 열림', function(){
  localStorage = makeStorage(LOCK_HASH, false); window.localStorage = localStorage;
  return lockSaved() === true;
});
t('3-2 저장값이 다르면 잠김', function(){
  localStorage = makeStorage('0'.repeat(64), false);
  return lockSaved() === false;
});
t('3-3 저장이 막힌 환경(사생활 모드)에서도 잠김·예외 없음', function(){
  localStorage = makeStorage(null, true);
  return lockSaved() === false && (lockPersist(), true) && (lockClear(), true);
});
t('4-1 해제 시 해시를 sond_coin_auth_v1 에 저장', function(){
  localStorage = makeStorage(null, false);
  lockPersist();
  return localStorage._v === LOCK_HASH && window.__lastSet[0] === 'sond_coin_auth_v1';
});
t('4-2 🔒 잠금 시 저장값 삭제', function(){
  localStorage = makeStorage(LOCK_HASH, false);
  lockClear();
  return localStorage._v === null && window.__removed === 'sond_coin_auth_v1';
});
t('5-1 솔트는 sond-auth-v1:', function(){ return LOCK_SALT === 'sond-auth-v1:'; });
t('5-2 코드가 읽는 해시 = <html data-lock-hash>', function(){ return LOCK_HASH === window.SOND_LOCK_HASH; });
JSON.stringify(__results)
"""

import quickjs  # 저장소 기존 테스트와 같은 엔진

ctx = quickjs.Context()
ctx.set_memory_limit(200 * 1024 * 1024)
ctx.eval(PRELUDE)
ctx.eval(PURE)
ctx.eval(DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__results)'))
for r in res:
    ok(r['name'], r['pass'], r.get('extra', ''))

# ---------------------------------------------------------------- B. 화면 구조
ok('6-1 html 이 기본 잠김(class="locked")', re.search(r'<html[^>]*class="locked"', HTML) is not None,
   HTML[:120])
ok('6-2 해시는 64자 소문자 hex 한 곳(data-lock-hash)', len(HASH) == 64 and HTML.count(HASH) == 1,
   'count=%d' % HTML.count(HASH))
ok('6-3 첫 화면 전에 저장값 확인(깜빡임 방지)', "localStorage.getItem('sond_coin_auth_v1') === window.SOND_LOCK_HASH" in HTML)
ok('7-1 잠금 동안 본문 visibility:hidden',
   'html.locked body > *:not(.lock):not(script){visibility:hidden!important}' in HTML)
ok('7-2 잠금 동안 배경 스크롤 막음', 'html.locked, html.locked body{overflow:hidden}' in HTML)
ok('8-1 비밀번호 입력창(가림형)', re.search(r'id="lockInput"[^>]*type="password"', HTML) is not None)
ok('8-2 보기 토글 버튼', re.search(r'id="lockEye"[^>]*aria-pressed="false"', HTML) is not None)
ok('8-3 해제 버튼(submit) + 폼', re.search(r'id="lockSubmit"[^>]*type="submit"', HTML) is not None
   and 'id="lockForm"' in HTML)
ok('8-4 상단 🔒 잠금 버튼', re.search(r'id="lockBtnTop"[^>]*>🔒 잠금<', HTML) is not None)
ok('8-4b 스크롤해도 쓸 수 있는 축소 바 잠금 버튼', re.search(r'id="lockBtnMini"', HTML) is not None)
ok('8-5 잠금 버튼은 저장값을 지우고 잠금', 'function lockEngage(focus){\n  lockClear();' in HTML)
ok('8-6 오류 문구는 role=alert · aria-live', 'id="lockMsg" role="alert" aria-live="polite"' in HTML)
ok('9-1 기존 코인 분석 화면 유지', 'id="page-live"' in HTML and 'function chartInit(' in HTML)
ok('9-2 구글 시트 연동 유지', 'id="syncPillTop"' in HTML and 'apps-script' in HTML)
ok('9-3 종목 조회 유지', 'id="symSearch"' in HTML)

# ---------------------------------------------------------------- C. 실제 브라우저
def browser_tests():
    if importlib.util.find_spec('playwright') is None:
        print('SKIP 브라우저 부분 — playwright 없음')
        return
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:  # pragma: no cover
        print('SKIP 브라우저 부분 — playwright 불러오기 실패:', e)
        return
    import threading, http.server, functools, socketserver

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    srv = socketserver.TCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory='.'))
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:%d/index.html' % port
    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch()
            except Exception as e:  # 크롬 실행 환경이 없는 곳에서는 건너뜁니다
                print('SKIP 브라우저 부분 — 크롬 실행 불가:', str(e).split('\n')[0])
                return
            page = browser.new_context(viewport={'width': 390, 'height': 844}).new_page()
            page_errors = []
            page.on('pageerror', lambda e: page_errors.append(str(e)))
            page.goto(url, wait_until='domcontentloaded')
            page.wait_for_timeout(700)

            st = page.evaluate("""()=>{
              const lock=document.querySelector('#lockScreen'), app=document.querySelector('.app'), inp=document.querySelector('#lockInput');
              const r=lock.getBoundingClientRect();
              const hit=document.elementFromPoint(195, 200);
              return {cls:document.documentElement.className, lockDisp:getComputedStyle(lock).display,
                lockBox:[Math.round(r.width),Math.round(r.height)], appVis:getComputedStyle(app).visibility,
                hitInLock: !!(hit && hit.closest('.lock')), inpDisp:getComputedStyle(inp).display,
                over:document.documentElement.scrollWidth-document.documentElement.clientWidth};}""")
            ok('10-1 기본 잠김 — 잠금 화면이 화면을 덮음', st['lockDisp'] == 'flex' and st['lockBox'] == [390, 844], json.dumps(st))
            ok('10-2 잠금 중 본문 비노출', st['appVis'] == 'hidden' and st['hitInLock'], json.dumps(st))
            ok('10-3 390px 가로 넘침 0', st['over'] == 0, 'over=%d' % st['over'])

            page.fill('#lockInput', 'wrong-password-123')
            page.click('#lockSubmit')
            page.wait_for_timeout(450)
            st = page.evaluate("""()=>({cls:document.documentElement.className,
              msg:document.querySelector('#lockMsg').textContent.trim(),
              bad:document.querySelector('#lockInput').classList.contains('bad'),
              inpDisp:getComputedStyle(document.querySelector('#lockInput')).display,
              saved:localStorage.getItem('sond_coin_auth_v1'),
              appVis:getComputedStyle(document.querySelector('.app')).visibility})""")
            ok('11-1 틀린 비밀번호 — 잠김 유지', st['cls'].find('locked') >= 0 and st['appVis'] == 'hidden', json.dumps(st, ensure_ascii=False))
            ok('11-2 틀린 비밀번호 — 오류 문구 표시', '맞지 않습니다' in st['msg'] and st['bad'], json.dumps(st, ensure_ascii=False))
            ok('11-3 틀린 비밀번호 — 저장값 없음', st['saved'] is None)
            ok('11-4 오류 뒤에도 입력창은 보임', st['inpDisp'] != 'none', st['inpDisp'])

            page.click('#lockEye')
            eye = page.evaluate("()=>({t:document.querySelector('#lockInput').type,p:document.querySelector('#lockEye').getAttribute('aria-pressed')})")
            page.click('#lockEye')
            eye2 = page.evaluate("()=>({t:document.querySelector('#lockInput').type,p:document.querySelector('#lockEye').getAttribute('aria-pressed')})")
            ok('12-1 보기 토글 — 보이기/가리기', eye == {'t': 'text', 'p': 'true'} and eye2 == {'t': 'password', 'p': 'false'}, json.dumps([eye, eye2]))

            # 해시 계산(솔트+hex) 자체를 파이썬 hashlib과 맞대어 확인 — 실제 비밀번호는 쓰지 않음
            got = page.evaluate("async()=>await lockHashOf('abc')")
            ok('13-1 SHA-256(‘sond-auth-v1:’+입력) 소문자 hex', got == hashlib.sha256(b'sond-auth-v1:abc').hexdigest(), got)

            # 올바른 해시 경로 — digest를 기대 해시로 바꿔 끼워 확인
            stub = page.evaluate("""()=>{const hex=window.SOND_LOCK_HASH;
              const b=new Uint8Array(hex.match(/../g).map(h=>parseInt(h,16)));
              Object.defineProperty(crypto,'subtle',{configurable:true,value:{digest:async()=>b.buffer}});
              return true;}""")
            page.fill('#lockInput', 'TEST-ONLY')
            page.click('#lockSubmit')
            page.wait_for_timeout(600)
            st = page.evaluate("""()=>({cls:document.documentElement.className,saved:localStorage.getItem('sond_coin_auth_v1'),
              appVis:getComputedStyle(document.querySelector('.app')).visibility,
              lockDisp:getComputedStyle(document.querySelector('#lockScreen')).display,
              msg:document.querySelector('#lockMsg').textContent.trim()})""")
            ok('13-2 해시 일치 — 잠금 해제', stub and 'locked' not in st['cls'].split() and st['lockDisp'] == 'none', json.dumps(st, ensure_ascii=False))
            ok('13-3 해시 일치 — 본문 표시', st['appVis'] == 'visible')
            ok('13-4 해제 상태를 localStorage 에 저장', st['saved'] == HASH)

            page.reload(wait_until='domcontentloaded')
            page.wait_for_timeout(800)
            st = page.evaluate("""()=>({cls:document.documentElement.className,
              appVis:getComputedStyle(document.querySelector('.app')).visibility,
              lockDisp:getComputedStyle(document.querySelector('#lockScreen')).display,
              over:document.documentElement.scrollWidth-document.documentElement.clientWidth})""")
            ok('14-1 새로고침 — 자동 유지(잠금 화면 없음)', st['lockDisp'] == 'none' and st['appVis'] == 'visible', json.dumps(st))
            ok('14-2 해제 상태에서도 가로 넘침 0', st['over'] == 0, 'over=%d' % st['over'])

            page.click('#lockBtnTop')
            page.wait_for_timeout(400)
            st = page.evaluate("""()=>({cls:document.documentElement.className,saved:localStorage.getItem('sond_coin_auth_v1'),
              appVis:getComputedStyle(document.querySelector('.app')).visibility,
              lockDisp:getComputedStyle(document.querySelector('#lockScreen')).display,
              focus:document.activeElement && document.activeElement.id})""")
            ok('15-1 🔒 잠금 — 저장값 삭제·즉시 잠금', st['saved'] is None and st['lockDisp'] == 'flex' and 'locked' in st['cls'], json.dumps(st, ensure_ascii=False))
            ok('15-2 🔒 잠금 — 본문 다시 가림', st['appVis'] == 'hidden')
            ok('15-3 🔒 잠금 — 입력창에 초점', st['focus'] == 'lockInput', st['focus'])

            # 다시 열고, 스크롤해 상단 바가 접혔을 때의 축소 바 잠금 버튼
            page.evaluate("(h)=>localStorage.setItem('sond_coin_auth_v1',h)", HASH)
            page.reload(wait_until='domcontentloaded')
            page.wait_for_timeout(900)
            page.evaluate('window.scrollTo(0, 600)')
            page.wait_for_timeout(400)
            st = page.evaluate("""()=>({stuck:document.querySelector('.topbar').classList.contains('stuck'),
              miniVisible:getComputedStyle(document.querySelector('#lockBtnMini')).display!=='none' && document.querySelector('#lockBtnMini').offsetParent!==null,
              over:document.documentElement.scrollWidth-document.documentElement.clientWidth}) """)
            ok('18-1 스크롤(축소 바)에서도 잠금 버튼 보임', st['stuck'] and st['miniVisible'], json.dumps(st))
            ok('18-2 축소 바에서도 가로 넘침 0', st['over'] == 0, 'over=%d' % st['over'])
            page.click('#lockBtnMini')
            page.wait_for_timeout(400)
            st = page.evaluate("""()=>({cls:document.documentElement.className,saved:localStorage.getItem('sond_coin_auth_v1'),
              lockDisp:getComputedStyle(document.querySelector('#lockScreen')).display,
              appVis:getComputedStyle(document.querySelector('.app')).visibility}) """)
            ok('18-3 축소 바 🔒 — 즉시 잠금', st['saved'] is None and st['lockDisp'] == 'flex' and st['appVis'] == 'hidden', json.dumps(st))

            wide = browser.new_context(viewport={'width': 1280, 'height': 900}).new_page()
            wide.goto(url, wait_until='domcontentloaded')
            wide.wait_for_timeout(700)
            st = wide.evaluate("""()=>{const r=document.querySelector('#lockScreen').getBoundingClientRect();
              return {box:[Math.round(r.width),Math.round(r.height)],
                over:document.documentElement.scrollWidth-document.documentElement.clientWidth,
                cardW:Math.round(document.querySelector('.lock-card').getBoundingClientRect().width)};}""")
            ok('16-1 1280×900 잠금 화면이 화면을 덮음', st['box'] == [1280, 900], json.dumps(st))
            ok('16-2 1280×900 가로 넘침 0', st['over'] == 0, 'over=%d' % st['over'])
            ok('16-3 1280px 카드 폭 상한 유지', 300 <= st['cardW'] <= 380, str(st['cardW']))
            ok('17-1 콘솔·페이지 오류 0', not page_errors, '; '.join(page_errors[:2]))
            browser.close()
    finally:
        srv.shutdown()


browser_tests()

# ---------------------------------------------------------------- 결과
fails = [r for r in out if not r['pass']]
for r in out:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print()
print('%d/%d passed' % (len(out) - len(fails), len(out)))
sys.exit(1 if fails else 0)
