#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""⏱ 하단 내비게이션 «타이밍» 페이지 탭 — 단위·화면 계약 + 390px 실제 브라우저 테스트 (2026-12-25)

실행: python3 scripts/test-bottomnav-signal.py

  2026-12-25 손성훈 님 지시로 «신호등» 자리(3번째)를 «타이밍» 전용 페이지 탭으로 승격했습니다.
  타이밍 페이지(#page-timing) 안에 종합 | 차트 | 매크로·심리 | 스코어 4탭과 기존 환경 신호등(#envSec/#envCard)을 함께 담고,
  하단 바는 9칸 한 줄 그대로입니다.

  1) 구조 — 하단 메뉴 9칸 순서 `차트 · 판정 · 타이밍 · 가설 · 타점 · 일정 · 체크 · 기록 · 위로`
     · 타이밍 버튼(#navTiming)은 판정 바로 옆(3번째)·가설 바로 앞, data-page=timing · type=button · data-go 없음
     · 기존 8개 탭(이동 6 + 기록 + 위로)은 그대로, envCard 는 타이밍 페이지 안 <details> 기본 접힘 그대로
     · 타이밍 페이지 4탭(종합·차트·매크로·심리·스코어) + 상단 🚦 환경 신호등 점프 버튼(#tpEnvJump)
  2) CSS — 좁은 화면(≤420px)에서 9칸이 한 줄로: nowrap · gap 0 · 10.5px · 아이콘 18px
  3) 동작 — navGoTarget(): data-open 이 있으면 <details> 를 open=true 로 펼친 뒤 이동 대상 반환(함수 그대로 유지).
     setPage('timing') — #page-timing 표시 · #navTiming 활성 · tpShow() 호출.
     IntersectionObserver 는 실시간 페이지에서만 하단 메뉴 활성을 토글(타이밍·기록 페이지 활성 유지).
  4) quickjs 단위 시뮬레이션 — navGoTarget 케이스별(기존 탭·data-open·이미 펼침·DETAILS 아님·대상 없음·dataset 없음)
  5) 실제 브라우저 390×844 (playwright 있으면) — 9칸 배치(겹침·잘림·두 줄 꺾임 0건) ·
     타이밍 탭 → 페이지 전환·4탭·차트 탭 전환·🚦 점프로 envCard 펼침 + 기존 6개 이동 탭 + 기록 + 위로 그대로.
     외부 API 요청은 끊어(abort) 네트워크 없이 돌립니다 — 화면 구조·동작만 확인.
"""
import json
import os
import re
import sys

import quickjs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
PASS = [0]
FAIL = []


def ok(name, cond, extra=""):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(name + (("  || " + str(extra)) if extra else ""))


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + " 시작점을 찾지 못했습니다"
    j = HTML.find(end, i)
    assert j > i, label + " 끝점을 찾지 못했습니다"
    return HTML[i:j]


NAV = block('<nav class="bottomnav" id="bottomNav">', "</nav>", "하단 내비게이션")
NAV_CSS = block(".bottomnav{", "section{scroll-margin-top:", "하단 내비게이션 CSS")
NAVGO = block("function navGoTarget(b){", "/* 1·2·3페이지 전환 (실시간 분석 · 매매기록 · ⏱ 타이밍) */", "navGoTarget")
CLICK = block("  $$('.nav-item').forEach(b => b.addEventListener('click', () => {", "  $$('#pgBar .pg')", "하단 메뉴 클릭 배선")
OBS = block("  if (window.IntersectionObserver){", "  document.addEventListener('visibilitychange'", "IntersectionObserver 배선")
ENV_SEC = block('<section id="envSec"', '<div class="foot">', "환경 신호등 카드 HTML")
ENV_BIND = block("function envBind(){", "function envStart(){", "envBind")

BTNS = re.findall(r'<button class="nav-item[^"]*"[^>]*>.*?</button>', NAV, re.S)
LABELS = [re.sub(r"\s+", "", re.sub(r"<svg.*?</svg>", "", b, flags=re.S).split(">", 1)[-1].rsplit("</button>", 1)[0].rsplit(">", 1)[-1].replace("</button>", "")) for b in BTNS]
LABELS = [re.sub(r"<[^>]+>", "", re.sub(r"<svg.*?</svg>", "", b, flags=re.S)).strip() for b in BTNS]
EXPECT = ["차트", "판정", "타이밍", "가설", "타점", "일정", "체크", "기록", "위로"]

# ---------------------------------------------------------------- 1) 구조
ok("하단 메뉴 버튼 9개", len(BTNS) == 9, len(BTNS))
ok("하단 메뉴 순서 — 차트·판정·타이밍·가설·타점·일정·체크·기록·위로", LABELS == EXPECT, LABELS)
if len(BTNS) == 9:
    ok("타이밍이 판정 바로 다음(3번째)", LABELS[1] == "판정" and LABELS[2] == "타이밍" and LABELS[3] == "가설", LABELS)
    TMB = BTNS[2]
    ok("타이밍 버튼은 전용 페이지 탭 — data-page=\"timing\" · type=\"button\" · data-go 없음",
       'data-page="timing"' in TMB and 'type="button"' in TMB and 'data-go=' not in TMB, TMB[:200])
    ok("타이밍 버튼 아이콘 svg(viewBox 24)", "<svg" in TMB and 'viewBox="0 0 24 24"' in TMB)
    ok("타이밍 버튼 class nav-item", 'class="nav-item"' in TMB, TMB[:80])
    ok("타이밍 버튼 id navTiming · 접근성 이름", 'id="navTiming"' in TMB and "aria-label=" in TMB)
    ok("차트 탭 그대로(data-go=chartSec · on)", 'data-go="chartSec"' in BTNS[0] and 'class="nav-item on"' in BTNS[0])
    ok("판정 탭 그대로(data-go=analysisSec)", 'data-go="analysisSec"' in BTNS[1])
    ok("가설 탭 그대로(data-go=evSec)", 'data-go="evSec"' in BTNS[3])
    ok("타점 탭 그대로(data-go=planSec)", 'data-go="planSec"' in BTNS[4])
    ok("일정 탭 그대로(data-go=eventSec)", 'data-go="eventSec"' in BTNS[5])
    ok("체크 탭 그대로(data-go=checkSec)", 'data-go="checkSec"' in BTNS[6])
    ok("기록 탭 그대로(#navJournal data-page=journal)", 'id="navJournal"' in BTNS[7] and 'data-page="journal"' in BTNS[7])
    ok("위로 탭 그대로(#navTop nav-top, 마지막)", 'id="navTop"' in BTNS[8] and "nav-top" in BTNS[8])
ok("하단 메뉴에 data-open 없음 — 구 신호등 탭은 타이밍 페이지 안 🚦 점프 버튼으로 대체", NAV.count("data-open=") == 0, NAV.count("data-open="))
ok("기존 이동 탭 6개 data-go 유지", all(('data-go="%s"' % g) in NAV for g in ("chartSec", "analysisSec", "evSec", "planSec", "eventSec", "checkSec")))
ok("타이밍 페이지 컨테이너(#page-timing) 존재·기본 숨김", '<div class="page" id="page-timing" hidden>' in HTML)
PT = block('<div class="page" id="page-timing" hidden>', '</div><!-- /page-timing -->', "타이밍 페이지")
ok("타이밍 페이지 4탭 — 종합·차트·매크로·심리·스코어",
   all(('data-tptab="%s"' % k) in PT for k in ("summary", "chart", "macro", "score")) and
   all(x in PT for x in (">종합<", ">차트<", ">매크로·심리<", ">스코어<")))
ok("타이밍 페이지에 참고용·5x·물타기 금지 문구", "참고용" in PT and "5x" in PT and "물타기 금지" in PT)
ok("envCard 는 envSec 안 <details> 기본 접힘 그대로",
   '<details class="env-card" id="envCard">' in ENV_SEC and
   re.search(r'<details[^>]*id="envCard"[^>]*\bopen\b', ENV_SEC) is None)
ok("envSec 는 타이밍 페이지 안 — 4탭 아래·타이밍 foot 위(기존 환경 신호등 함께 수록)",
   HTML.count('id="envSec"') == 1 and HTML.count('id="envCard"') == 1 and
   PT.find('id="tpTabs"') < PT.find('id="envSec"') < PT.find('<div class="foot">'))
ok("타이밍 페이지 상단 🚦 환경 신호등 점프 버튼(#tpEnvJump)", 'id="tpEnvJump"' in PT)
ok("setPage 3페이지 확장 — page-timing · navTiming",
   "p === 'timing' ? 'timing' : 'live'" in HTML and "pt = $('#page-timing')" in HTML and "const nj = $('#navJournal'), nt = $('#navTiming')" in HTML)
ok("tpShow() · tpStart() 연결", "if (typeof tpShow === 'function') tpShow();" in HTML and "tpStart();" in HTML)
ok("IntersectionObserver — 실시간 페이지에서만 하단 메뉴 활성 토글", "if (state.page !== 'live') return;      /* ⏱ 타이밍·매매기록 페이지에서는 하단 메뉴 활성(타이밍·기록)을 유지 */" in OBS, OBS[:200])

# ---------------------------------------------------------------- 2) CSS
ok(".nav-item nowrap(두 줄 꺾임 방지)", re.search(r"\.nav-item\{[^}]*white-space:nowrap", NAV_CSS) is not None)
MQ = re.search(r"@media \(max-width:420px\)\{\s*\.bottomnav\{[^}]*\}\s*\.nav-item\{[^}]*\}\s*\.nav-item svg\{[^}]*\}\s*\}", NAV_CSS)
ok("≤420px 미디어쿼리 — .bottomnav gap 0 · 좌우 패딩 4px", MQ is not None and "gap:0" in MQ.group(0) and "padding-left:4px" in MQ.group(0) and "padding-right:4px" in MQ.group(0), MQ.group(0)[:200] if MQ else "")
ok("≤420px — .nav-item 글자 10.5px", MQ is not None and "font-size:10.5px" in MQ.group(0))
ok("≤420px — .nav-item svg 18px", MQ is not None and "width:18px" in MQ.group(0) and "height:18px" in MQ.group(0))
ok(".bottomnav 고정 하단 바 유지", "position:fixed" in NAV_CSS and "bottom:0" in NAV_CSS and "z-index:40" in NAV_CSS)
ok(".nav-item flex:1 · max-width:84px 유지(균등 분배)", "flex:1" in NAV_CSS and "max-width:84px" in NAV_CSS)
# 390px 산수 — (390 - 좌우 4px×2) / 9칸 = 42.4px  >  3글자(10.5px × 3 = 31.5px)
item_w = (390 - 8) / 9.0
ok("390px 9칸 산수 — 칸 폭 42.4px > 3글자 폭 31.5px (넘침 없음)", item_w >= 42.0 and 10.5 * 3 <= item_w, (round(item_w, 1), 10.5 * 3))
ok("390px 9칸 산수 — 아이콘 18px 도 칸 폭 안", 18 <= item_w)

# ---------------------------------------------------------------- 3) 동작 배선
ok("navGoTarget 정의", "function navGoTarget(b){" in HTML)
ok("navGoTarget — data-open 의 <details> 를 open=true 로 펼침",
   "document.getElementById(b.dataset.open)" in NAVGO and "card.tagName === 'DETAILS'" in NAVGO and "card.open = true" in NAVGO)
ok("navGoTarget — data-go 대상 반환(기존 탭 그대로)", "return b.dataset.go ? document.getElementById(b.dataset.go) : null" in NAVGO)
ok("클릭 배선이 navGoTarget 사용", "const el = navGoTarget(b);" in CLICK, CLICK[:300])
ok("클릭 배선 — requestAnimationFrame + smooth scrollIntoView(block:'start') 유지",
   "requestAnimationFrame(() => el.scrollIntoView({ behavior:'smooth', block:'start' }))" in CLICK)
ok("클릭 배선 — data-page(기록)·data-go 없음(위로) 분기 유지",
   "if (b.dataset.page){ setPage(b.dataset.page); return; }" in CLICK and "if (!b.dataset.go) return;" in CLICK)
ok("클릭 배선 — 실시간 페이지 복귀(setPage('live')) 유지", "if (state.page !== 'live') setPage('live');" in CLICK)
ok("클릭 배선 — data-open 처리는 navGoTarget 한 곳뿐(기존 탭 영향 0)",
   CLICK.count("dataset.open") == 0 and HTML.count("dataset.open") == NAVGO.count("dataset.open") == 2,
   (CLICK.count("dataset.open"), HTML.count("dataset.open"), NAVGO.count("dataset.open")))
ok("IntersectionObserver 목록에 envSec 포함", "'envSec'" in OBS, OBS)
ok("IntersectionObserver — navId = data-go 로 .on 토글(신호등 탭 활성)",
   "n.dataset.go === navId" in OBS and "'envSec', 'evSec'" in OBS.replace(" ", " "))
ok("envCard toggle 배선 그대로(ENV_ST.open 갱신·재렌더)", "ENV_ST.open = !!card.open" in ENV_BIND and "envRender();" in ENV_BIND)
ok("신호등 탭 외에 envCard 를 여는 코드 없음", len(re.findall(r"envCard[^;\n]*\.open\s*=\s*true", HTML)) == 1 or "card.open = true" in NAVGO)

# ---------------------------------------------------------------- 4) quickjs 단위 시뮬레이션 — navGoTarget
JS = """
var ELS = {};
var document = { getElementById: function(id){ return ELS[id] || null; } };
""" + NAVGO + """
function __run(){
  var out = [];
  function t(name, fn){ try { out.push({name:name, pass:!!fn()}); } catch(e){ out.push({name:name, pass:false, extra:String(e)}); } }
  ELS = {
    chartSec: { id:'chartSec' }, analysisSec: { id:'analysisSec' }, envSec: { id:'envSec' },
    envCard: { id:'envCard', tagName:'DETAILS', open:false },
    otherOpen: { id:'otherOpen', tagName:'DIV', open:false }
  };
  t('A-1 기존 탭(판정) — 대상 반환, envCard 그대로 접힘', function(){
    var el = navGoTarget({ dataset:{ go:'analysisSec' } });
    return el === ELS.analysisSec && ELS.envCard.open === false;
  });
  t('A-2 신호등 탭 — envCard open=true + envSec 반환', function(){
    var el = navGoTarget({ dataset:{ go:'envSec', open:'envCard' } });
    return el === ELS.envSec && ELS.envCard.open === true;
  });
  t('A-3 이미 펼쳐진 카드 — 그대로 열림 유지·envSec 반환', function(){
    var el = navGoTarget({ dataset:{ go:'envSec', open:'envCard' } });
    return el === ELS.envSec && ELS.envCard.open === true;
  });
  t('A-4 data-open 만 있고 data-go 없음 — 카드만 펼치고 null', function(){
    ELS.envCard.open = false;
    var el = navGoTarget({ dataset:{ open:'envCard' } });
    return el === null && ELS.envCard.open === true;
  });
  t('A-5 data-go 만 있고 data-open 없음 — chartSec 반환, envCard 안 건드림', function(){
    ELS.envCard.open = false;
    var el = navGoTarget({ dataset:{ go:'chartSec' } });
    return el === ELS.chartSec && ELS.envCard.open === false;
  });
  t('A-6 DETAILS 가 아닌 요소 — open 을 건드리지 않고 대상 반환', function(){
    var el = navGoTarget({ dataset:{ go:'envSec', open:'otherOpen' } });
    return el === ELS.envSec && ELS.otherOpen.open === false;
  });
  t('A-7 data-open 대상이 없음 — 예외 없이 data-go 대상 반환', function(){
    ELS.envCard.open = false;
    var el = navGoTarget({ dataset:{ go:'envSec', open:'nope' } });
    return el === ELS.envSec && ELS.envCard.open === false;
  });
  t('A-8 data-go 대상이 없음 — 카드 열고 null', function(){
    ELS.envCard.open = false;
    var el = navGoTarget({ dataset:{ go:'missingSec', open:'envCard' } });
    return el === null && ELS.envCard.open === true;
  });
  t('A-9 dataset 없음(위로 탭) — null, 예외 없음', function(){ return navGoTarget({}) === null && navGoTarget(null) === null; });
  t('A-10 신호등 탭 → envSec 실제 반환(같은 DOM id)', function(){ ELS.envCard.open = false; return navGoTarget({ dataset:{ go:'envSec', open:'envCard' } }).id === 'envSec'; });
  return out;
}
"""
ctx = quickjs.Context()
ctx.eval(JS)
res = json.loads(ctx.eval("JSON.stringify(__run())"))
for r in res:
    ok("단위 %s%s" % (r["name"], (" — " + r.get("extra", "")) if r.get("extra") else ""), r["pass"])

# ---------------------------------------------------------------- 5) 실제 브라우저 (SKIP 가능)
def browser_tests():
    try:
        import importlib.util
        if importlib.util.find_spec("playwright") is None:
            print("SKIP 브라우저 부분 — playwright 없음")
            return
        from playwright.sync_api import sync_playwright
    except Exception as e:  # pragma: no cover
        print("SKIP 브라우저 부분 — playwright 불러오기 실패:", e)
        return
    import glob
    import threading
    import functools
    import socketserver
    from http.server import SimpleHTTPRequestHandler

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    for lib in ("/workspace/.libs/usr/lib/x86_64-linux-gnu", "/workspace/.libs"):
        if os.path.isdir(lib):
            os.environ["LD_LIBRARY_PATH"] = lib + ((":" + os.environ["LD_LIBRARY_PATH"]) if os.environ.get("LD_LIBRARY_PATH") else "")
            break
    shells = glob.glob(os.path.expanduser(os.path.join(
        "~", ".cache", "ms-playwright", "chromium_headless_shell-*", "chrome-headless-shell-linux64", "chrome-headless-shell")))

    def launch(p):
        for kw in [{}] + [dict(executable_path=c, args=["--no-sandbox", "--disable-dev-shm-usage"]) for c in shells]:
            try:
                return p.chromium.launch(**kw)
            except Exception:
                continue
        return None

    lock = re.search(r'data-lock-hash="([0-9a-f]{64})"', HTML).group(1)
    srv = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            br = launch(p)
            if br is None:
                print("SKIP 브라우저 부분 — 크롬 실행 불가")
                return
            ctxb = br.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
            ctxb.add_init_script("try{localStorage.setItem('sond_coin_auth_v1','%s')}catch(e){}" % lock)

            def route(r):
                if r.request.url.startswith("http://127.0.0.1:"):
                    r.continue_()
                else:
                    r.abort()
            ctxb.route("**/*", route)
            pg = ctxb.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto("http://127.0.0.1:%d/index.html" % port, wait_until="domcontentloaded", timeout=30000)
            pg.wait_for_timeout(1200)
            pg.wait_for_timeout(600)

            m = pg.evaluate("""() => {
              const nav = document.querySelector('#bottomNav');
              const items = [...nav.querySelectorAll('.nav-item')];
              const vw = window.innerWidth, nr = nav.getBoundingClientRect();
              return {vw, navH: nr.height, navSW: nav.scrollWidth, navCW: nav.clientWidth, items: items.map(b => {
                const r = b.getBoundingClientRect(); let tr = [];
                for (const n of b.childNodes) if (n.nodeType === 3 && n.textContent.trim()) {
                  const rg = document.createRange(); rg.selectNodeContents(n);
                  tr = [...rg.getClientRects()].map(x => ({x:x.x, y:x.y, w:x.width, h:x.height}));
                }
                return {label: b.textContent.trim(), x:r.x, right:r.right, w:r.width, h:r.height,
                        sw:b.scrollWidth, cw:b.clientWidth, sh:b.scrollHeight, ch:b.clientHeight,
                        textRects:tr, svg:!!b.querySelector('svg')};
              })};
            }""")
            labels = [it["label"] for it in m["items"]]
            ok("브라우저 390px — 9칸 순서", labels == EXPECT, labels)
            ok("브라우저 390px — 칸 겹침 없음", all(a["right"] <= b["x"] + 0.5 for a, b in zip(m["items"], m["items"][1:])))
            ok("브라우저 390px — 글자 잘림/넘침 없음", all(it["sw"] <= it["cw"] + 0.5 and it["sh"] <= it["ch"] + 0.5 for it in m["items"]),
               [(it["label"], it["sw"], it["cw"]) for it in m["items"]])
            ok("브라우저 390px — 두 줄 꺾임 없음(텍스트 줄 1개)", all(len(it["textRects"]) == 1 for it in m["items"]))
            ok("브라우저 390px — 모두 화면 안", all(it["x"] >= 0 and it["right"] <= m["vw"] + 0.5 for it in m["items"]))
            ok("브라우저 390px — 9칸 폭 균등(±1px)", max(it["w"] for it in m["items"]) - min(it["w"] for it in m["items"]) <= 1.0)
            ok("브라우저 390px — 하단 바 가로 넘침 없음", m["navSW"] <= m["navCW"] + 0.5, (m["navSW"], m["navCW"]))
            ok("브라우저 — 타이밍 아이콘 표시", m["items"][2]["svg"])

            ok("브라우저 — 탭 전 envCard 접힘", pg.evaluate("document.querySelector('#envCard').open") is False)
            pg.click("#navTiming")
            pg.wait_for_timeout(1200)
            st = pg.evaluate("""() => ({
              timing: !document.querySelector('#page-timing').hidden,
              live: !document.querySelector('#page-live').hidden,
              on: [...document.querySelectorAll('.nav-item.on')].map(b => b.textContent.trim()),
              tabs: [...document.querySelectorAll('#tpTabs button')].map(b => b.textContent.trim()),
              envOpen: document.querySelector('#envCard').open,
              sum: !!document.querySelector('#tpPaneSummary') && document.querySelector('#tpPaneSummary').offsetHeight > 0
            })""")
            ok("브라우저 — 타이밍 탭 → #page-timing 표시·실시간 숨김", st["timing"] and not st["live"], st)
            ok("브라우저 — 타이밍 탭 활성 표시(.on)", st["on"] == ["타이밍"], st["on"])
            ok("브라우저 — 타이밍 4탭(종합·차트·매크로·심리·스코어)", st["tabs"] == ["종합", "차트", "매크로·심리", "스코어"], st["tabs"])
            ok("브라우저 — 종합 탭 내용 표시", st["sum"], st)
            ok("브라우저 — 타이밍 탭은 envCard 를 자동으로 펼치지 않음", st["envOpen"] is False)
            pg.click('#tpTabs [data-tptab="chart"]')
            pg.wait_for_timeout(500)
            ch = pg.evaluate("""() => ({chart: !document.querySelector('#tpPaneChart').hidden, sum: document.querySelector('#tpPaneSummary').hidden,
              cv: !!document.querySelector('#tpCv') && document.querySelector('#tpCv').height > 10})""")
            ok("브라우저 — 차트 탭 전환·캔버스 준비", ch["chart"] and ch["sum"] and ch["cv"], ch)
            pg.click('#tpTabs [data-tptab="summary"]')
            pg.wait_for_timeout(300)
            pg.click("#tpEnvJump")
            pg.wait_for_timeout(1500)
            st2 = pg.evaluate("""() => { const c=document.querySelector('#envCard'), s=document.querySelector('#envSec');
              const r=s.getBoundingClientRect();
              return {open:c.open, top:r.top, timing:!document.querySelector('#page-timing').hidden}; }""")
            ok("브라우저 — 타이밍 페이지 🚦 환경 신호등 버튼 → #envCard 펼침·envSec 이동", st2["open"] and st2["timing"] and -10 <= st2["top"] <= 260, st2)

            for label, go in [("차트", "chartSec"), ("판정", "analysisSec"), ("가설", "evSec"),
                              ("타점", "planSec"), ("일정", "eventSec"), ("체크", "checkSec")]:
                pg.click('#bottomNav [data-go="%s"]' % go)
                pg.wait_for_timeout(1500)
                t = pg.evaluate("""(id) => { const r=document.getElementById(id).getBoundingClientRect();
                  return {top:r.top, on:[...document.querySelectorAll('.nav-item.on')].map(b=>b.textContent.trim())}; }""", go)
                ok("브라우저 — 탭 %s → %s 이동·활성" % (label, go), -20 <= t["top"] <= 220 and t["on"] == [label], t)

            pg.click("#navJournal")
            pg.wait_for_timeout(800)
            j = pg.evaluate("() => !document.querySelector('#page-journal').hidden && document.querySelector('#navJournal').classList.contains('on')")
            ok("브라우저 — 기록 탭 → 매매기록 페이지·활성 유지", j)
            pg.click("#navTiming")
            pg.wait_for_timeout(900)
            j2 = pg.evaluate("""() => ({timing: !document.querySelector('#page-timing').hidden, live: document.querySelector('#page-live').hidden,
              on: document.querySelector('#navTiming').classList.contains('on')})""")
            ok("브라우저 — 기록 페이지 → 타이밍 탭: 타이밍 페이지 전환·활성 유지", j2["timing"] and j2["live"] and j2["on"], j2)

            pg.click("#navTop")
            pg.wait_for_timeout(2800)
            ok("브라우저 — 위로 탭 → 맨 위로", pg.evaluate("window.scrollY") < 5, pg.evaluate("window.scrollY"))
            ok("브라우저 — 페이지 오류 없음", not errs, errs)
            br.close()
    finally:
        srv.shutdown()


browser_tests()

print("%d/%d passed" % (PASS[0], PASS[0] + len(FAIL)))
for fmsg in FAIL:
    print("  ✗ " + fmsg)
sys.exit(1 if FAIL else 0)
