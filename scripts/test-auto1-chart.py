#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🤖 자동 1 판정 — 전용 4H 차트 · 진입 방식 · 1H 타이밍 · 진입 게이트 테스트 (2026-12-14)

   실행: python3 scripts/test-auto1-chart.py

   요청(성훈님): «자동 1 판정»을 멀티 타임프레임 판정(#chartSec + #verdictCard + #evSec)과
   같은 수준으로 올려 달라 — 차트도, 진입 방식 배지도, 1H 마감 타이밍도, 진입 게이트도.

   확인하는 것
   1) 구조 — #auto1Card 안에 전용 캔버스(#a1Chart)·범례·진입 방식(#a1Method)·타이밍 박스(#a1Timing)가 있고,
      #evA1Card 에는 진입 게이트(#evA1Gate)가 있다. 차트 영역은 카드 클릭(타점 계획 이동)을 막는다.
   2) 큰 차트 — 차트 아래 «자동1선» 칩이 기본 off 로 있고, 켜면 진입·손절·1차·2차 네 선을 겹친다.
   3) auto1ChartLevels() — 네 선의 역할·색·태그, 가격이 없으면 그 선만 빠짐, 판정이 없으면 빈 배열.
   4) auto1Timing() — 판정값(v.inZone·v.confOk·v.rrOk·v.reason)에 따라 go/wait/hold,
      언제나 «필요 조건»과 «직전 1H 마감» 두 줄을 함께 돌려준다.
   5) auto1GateRows() — 4개 게이트(3중 근거·진입가 ±0.2%·손익비 3:1·1H 확인봉)의 통과/미달.
   6) 카드 내용 — 1차·2차 목표에 진입가 대비 변동률(pctE1·pctE2)과 «4H 파동 → 1H 확인봉» 기준을 적는다.
   7) 큰 차트 «자동1선» 예상 경로 — 진입→1차→2차 점선(화살촉·경유점)과 FUT,
      auto1PathPts()·auto1PathColor() 의 순서·건너뛰기·색(롱=청록 · 숏=분홍).

   네트워크·거래소 호출 없음(가짜 판정값).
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


A1_MOD = block('/* 큰 차트에 겹칠 4개 수평선', '/* 🤖 자동 1 전용 4H 차트 그리기', '자동 1 선·타이밍·게이트')
CHART_MOD = block('function drawA1Chart(v){', '/* 자동 1 진입 게이트 표', 'drawA1Chart')
DRAW = block('function drawChart(){', '/* ------------------------- data flow', 'drawChart')
CARD_HTML = block('<div class="card" id="auto1Card"', '<div class="card tight" id="tfList">', 'auto1Card')
EV_HTML = block('<div class="card" id="evA1Card"', '<section id="scnSec">', 'evA1Card')
RENDER_MOD = block('function renderAuto1Verdict(a){', '/* 자동 1 판정 → 타점 계획(#planSec)으로 내려가기', 'renderAuto1Verdict')
SHAPE_MOD = block('function candleShape(c){', 'function entryTiming(', 'candleShape')

OUT = []


def ok(name, cond, extra=''):
    OUT.append((name, bool(cond), str(extra)))


# ---------------------------------------------------------------- 1) 구조
ok('1-1 #auto1Card 안에 전용 캔버스 #a1Chart 가 있다', 'id="a1Chart"' in CARD_HTML)
ok('1-2 캔버스가 #a1Nums 보다 위에 있다(판정 → 차트 → 숫자 순서)',
   CARD_HTML.find('id="a1Chart"') < CARD_HTML.find('id="a1Nums"'), 'a1Chart idx < a1Nums idx')
ok('1-3 차트 아래 범례(#a1ChartLegend)가 있다', 'id="a1ChartLegend"' in CARD_HTML)
ok('1-4 진입 방식(#a1Method)과 1H 타이밍(#a1Timing) 자리가 있다',
   'id="a1Method"' in CARD_HTML and 'id="a1Timing"' in CARD_HTML)
ok('1-5 타점 계획으로 넘어가는 .a1-go 안내는 그대로 있다', 'id="a1GoHint"' in CARD_HTML and 'loadAuto1ToPlan' in HTML)
ok('1-6 #evA1Card 에 진입 게이트(#evA1Gate)가 있다', 'id="evA1Gate"' in EV_HTML)
ok('1-7 차트 영역은 click·pointerdown·touchstart 를 stopPropagation 한다',
   "['click', 'pointerdown', 'touchstart'].forEach" in HTML and 'e.stopPropagation()' in HTML and "const a1wrap = $('#a1ChartWrap')" in HTML)
ok('1-8 캔버스는 읽기용(aria-hidden), 감싸는 상자는 role=img + 설명', 'id="a1Chart" aria-hidden="true"' in CARD_HTML
   and 'id="a1ChartWrap" role="img"' in CARD_HTML)
ok('1-9 카드 폭이 바뀌면 자동 1 차트를 다시 그린다', 'drawA1Chart(chart.a1v)' in HTML and 'ResizeObserver' in HTML)

# ---------------------------------------------------------------- 2) 큰 차트 «자동1선»
ok('2-1 차트 아래 토글에 «자동1선» 칩이 기본 off 로 있다',
   '<button class="toggle" id="a1Toggle" type="button" aria-pressed="false"' in HTML
   and '자동1선</button>' in HTML)
ok('2-2 상태 기본값 auto1On: false', 'auto1On: false' in HTML)
ok('2-3 켠 상태를 저장·복원한다', "const A1_ON_KEY = 'maeyo.auto1line.on.v1'" in HTML
   and 'store(A1_ON_KEY, !!state.auto1On)' in HTML and 'store(A1_ON_KEY) === true' in HTML)
ok('2-4 칩을 누르면 toggleChartOverlay(\'auto1\')', "toggleChartOverlay('auto1')" in HTML)
ok('2-5 auto1 은 가설선과 별개 오버레이(overlayToggle 3종에 섞지 않음)',
   "const CHART_OVERLAYS = ['channel', 'monowave', 'lines'];" in HTML)
ok('2-6 큰 차트가 자동 1 선을 계산해 범위에 넣고 그린다',
   "const a1Lines = a1v ? auto1ChartLevels(a1v) : [];" in HTML
   and 'if (state.auto1On && a1Lines.length){' in HTML)
ok('2-7 힌트에 자동 1 선 색 설명이 붙는다', "파랑 = 자동 1 진입 · 빨강 = 손절 · 초록 = 1·2차" in HTML)
ok('2-8 hover 마다 다시 계산하지 않게 판정을 chart.a1v 에 보관', 'chart.a1v = v;' in HTML)

# ---------------------------------------------------------------- 3) 카드 내용 계약
ok('3-1 진입 방식 배지를 entryMethodOf 로 그린다',
   "emLineHtml(entryMethodOf(v.h, { side:v.side, entry:h.entry, stop:h.stop }, v.price))" in RENDER_MOD)
ok('3-2 1H 타이밍을 #vTiming 과 같은 함수로 그린다', "renderVTiming(auto1Timing(v), $('#a1Timing'))" in RENDER_MOD)
ok('3-3 판정이 없으면 타이밍 박스를 숨긴다', "renderVTiming(null, $('#a1Timing'))" in RENDER_MOD)
ok('3-4 1차·2차 목표에 진입가(진입 구간이면 불리한 끝) 대비 변동률을 붙인다',
   'const pE1 = zA ? v.pctW1 : v.pctE1, pE2 = zA ? v.pctW2 : v.pctE2;' in RENDER_MOD
   and 'pctTag(pE1)' in RENDER_MOD and 'pctTag(pE2)' in RENDER_MOD)
ok('3-5 확인봉 기준 «4H 파동 → 1H 확인봉» 문구', '4H 파동 ' in RENDER_MOD and '→ 1H 확인봉</b>' in RENDER_MOD)
ok('3-6 진입 게이트는 auto1GateRows 하나로 그린다', 'const rows = auto1GateRows(v);' in HTML)
ok('3-7 게이트 4개 이름', all(x in A1_MOD for x in ["name:'3중 근거'", "name:'진입가 ±0.2%'", "name:'손익비 3:1'", "name:'1H 확인봉'"]))
ok('3-8 차트에 진입 방식 배지를 붙인다',
   'const m = entryMethodOf(v.h, { side:v.side, entry:h.entry, stop:h.stop }, price);' in CHART_MOD)

# ---------------------------------------------------------------- 6) 큰 차트 자동 1 예상 경로
A1PATH = DRAW[DRAW.find('자동 1 예상 경로 — «자동1선»'):] if '자동 1 예상 경로 — «자동1선»' in DRAW else ''
ok('6-1 «자동1선» 이 켜지고 후보가 유효할 때만 경로를 그린다',
   'if (state.auto1On && a1Proj && atLatest){' in DRAW
   and 'const a1Proj = (a1v && a1v.ok && a1v.h) ? a1v : null;' in DRAW, 'a1Proj 조건')
ok('6-2 가설선이 꺼져 있어도 자동 1 경로가 미래 칸(FUT)을 확보한다',
   'const FUT = (((proj && state.showLines) || (state.auto1On && a1Proj)) && atLatest) ? 28 : 0;' in DRAW)
ok('6-3 경로 점은 auto1PathPts·auto1PathColor 로 만든다(테스트와 같은 함수)',
   'auto1PathPts(a1Proj.h, cs[lastIdx].c)' in DRAW and 'auto1PathColor(a1Proj)' in DRAW)
ok('6-4 대시 간격 [4, 3] — 가설 경로 [5, 4] 와 구별', 'ctx.setLineDash([4, 3])' in A1PATH)
ok('6-5 끝에 화살촉, 경유점에 속 빈 점',
   'Math.atan2(a2[1] - b2[1], a2[0] - b2[0])' in A1PATH and 'arc(q[0], q[1], 2.2' in A1PATH
   and "ctx.fillStyle = '#0b1320'; ctx.fill(); ctx.strokeStyle = acol;" in A1PATH)
ok('6-6 가로 위치가 가설 경로(0.30·0.64·0.95)와 겹치지 않는다', '{ now:0, entry:0.22, t1:0.56, t2:0.90 }' in A1PATH)
ok('6-7 목표가가 화면 밖일 때 거래량 칸으로 새지 않게 클립',
   'ctx.rect(padL, yP, areaW, hPrice); ctx.clip();' in A1PATH)
ok('6-8 화면 밖 목표도 가격 칸 안에 붙여 화살촉이 보인다',
   'const Yc = p => clamp(Y(p), yP + 3, yP + hPrice - 3);' in A1PATH and 'Yc(q.p)]' in A1PATH)
ok('6-9 힌트에 경로 색 설명이 붙는다', '점선 = 자동1 예상 경로' in HTML)

# ---------------------------------------------------------------- 순수 함수 실행
PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function clamp(v, a, b){ return Math.max(a, Math.min(b, v)); }
function fmtN(n, d){
  if (!isNum(n)) return '—';
  const dd = (d === undefined) ? 2 : d;
  const s = Math.abs(n).toFixed(dd);
  const dot = s.indexOf('.');
  const ip = dot < 0 ? s : s.slice(0, dot);
  const fp = dot < 0 ? '' : s.slice(dot + 1);
  return (n < 0 ? '-' : '') + ip.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (fp ? '.' + fp : '');
}
function fmtPct(v){ return isNum(v) ? (v > 0 ? '+' : '') + (+v).toFixed(2) + '%' : '—'; }
function fmtPx(n){ return fmtN(n, 2); }
function symOf(id){ return { id:id, dp: 2 }; }
function kst(ts, full){ return '12/14 21:00'; }
function nextHourInfo(){ return { at:'22:00', mins:37 }; }
const state = { sym:'BTCUSDT', ana:null, mtf:{ '4H': [], '1H': [] } };
function escHtml(s){ return String(s); }
"""

DRIVER = r"""
globalThis.__run = function(){
  const out = [];
  const ok = (name, cond, extra) => out.push({ name:name, pass:!!cond, extra:extra === undefined ? '' : String(extra) });
  function C(o, h, l, c){ return { o:o, h:h, l:l, c:c, conf:true, t:1764400000, v:1 }; }
  const BULL_LOWER = C(100, 100.3, 99.5, 100.2);   /* 양봉·아래꼬리 — 롱 확인봉 */
  const BEAR_UPPER = C(100, 101, 99.5, 99.8);      /* 음봉·윗꼬리 — 롱 확인봉 아님 */
  function V(o){
    return Object.assign({
      ok:true, sym:'BTCUSDT', price:103.82, side:'long', sideKr:'롱', n:3, label:'타점 도달', cls:'a1-hit', reason:'hit',
      inZone:true, absGap:0.10, gapPct:-0.10, rrE1:3.2, rrE2:5.1, rrN1:3.1, rrN2:5.4, rrOk:true,
      pctE1:2.53, pctE2:4.88, divOk:false, confOk:true, last1:{ t:1764400000, o:100, h:100.3, l:99.5, c:100.2 },
      checks:[{ ok:true, name:'자리' }, { ok:true, name:'라인' }, { ok:true, name:'다이버전스' }],
      h:{ id:'a1', side:'long', entry:103.82, stop:99, t1:110, t2:120 }
    }, o || {});
  }

  /* ---- 3) auto1ChartLevels ---- */
  let lv = auto1ChartLevels(V());
  ok('3-1 네 선(진입·손절·1차·2차)을 돌려준다', lv.length === 4, lv.map(x => x.role).join(','));
  ok('3-2 역할·가격·태그가 맞다',
     lv[0].role === 'entry' && lv[0].p === 103.82 && /자동1 진입/.test(lv[0].tag) &&
     lv[1].role === 'stop' && lv[1].p === 99 && lv[2].p === 110 && lv[3].p === 120,
     lv.map(x => x.tag + ' ' + x.p).join(' / '));
  ok('3-3 진입=파랑·손절=빨강, 1·2차는 초록 계열로 구분', lv[0].col === '#5b8cff' && lv[1].col === '#f43f5e' &&
     lv[2].col === '#22c55e' && lv[3].col === '#86efac', lv.map(x => x.col).join(','));
  lv = auto1ChartLevels(V({ h:{ id:'a1', side:'long', entry:103.82, stop:99, t1:110, t2:null } }));
  ok('3-4 2차 목표가 없으면 그 선만 빠진다', lv.length === 3 && !lv.some(x => x.role === 't2'), lv.length);
  ok('3-5 판정이 없으면 빈 배열', auto1ChartLevels(null).length === 0 && auto1ChartLevels({ ok:false }).length === 0);

  /* ---- 4) auto1Timing ---- */
  let tm = auto1Timing(V());
  ok('4-1 타점 도달이면 go — 지금 진입 조건 충족', tm.cls === 'go' && /지금 진입/.test(tm.label), tm.label);
  ok('4-2 필요 조건·직전 마감 두 줄을 함께 준다', !!tm.need && !!tm.lastLine, tm.need + ' || ' + tm.lastLine);
  ok('4-3 직전 마감 줄은 «시각 봉 모양 (고가·종가 / 충족)» 형식',
     /12\/14 21:00 봉/.test(tm.lastLine) && /충족/.test(tm.lastLine) && !/미충족/.test(tm.lastLine), tm.lastLine);
  ok('4-4 lastOk 는 확인봉 판정 그대로', tm.lastOk === true);
  tm = auto1Timing(V({ reason:'two', n:2, confOk:false, last1:{ t:1764400000, o:100, h:101, l:99.5, c:99.8 } }));
  ok('4-5 자리 안 + 확인봉 아님 → wait (마감 대기)', tm.cls === 'wait' && /마감 대기/.test(tm.label), tm.label);
  ok('4-6 필요 조건에 확인봉 모양을 적는다', /양봉|아래꼬리/.test(tm.need), tm.need);
  ok('4-7 lastOk 는 false(미충족)', tm.lastOk === false);
  tm = auto1Timing(V({ reason:'gap', n:3, inZone:false, absGap:1.4, confOk:false }));
  ok('4-8 진입가 밖 → hold(자리 대기)', tm.cls === 'hold' && /진입가 대기/.test(tm.label), tm.label);
  ok('4-9 자리 밖이어도 직전 마감 줄은 그대로 보여 준다', !!tm.lastLine && tm.lastOk === false);
  tm = auto1Timing(V({ reason:'void', n:0, inZone:false, checks:[{ok:false},{ok:false},{ok:false}] }));
  ok('4-10 파동 무효 → hold, «다음 4H 파동» 안내', tm.cls === 'hold' && /무효/.test(tm.label) && /다음 4H 파동/.test(tm.need), tm.need);
  tm = auto1Timing(V({ reason:'rr', n:3, rrOk:false }));
  ok('4-11 손익비 미달 → hold', tm.cls === 'hold' && /손익비/.test(tm.label), tm.label);
  tm = auto1Timing(null);
  ok('4-12 판정 전이면 hold + «직전 확정 1H 봉 없음»', tm.cls === 'hold' && tm.lastLine === '직전 확정 1H 봉 없음', tm.lastLine);
  ok('4-13 대기여도 현재가 기준 2차 손익비를 적는다', /2차 .*:1/.test(auto1Timing(V()).rrNow), auto1Timing(V()).rrNow);

  /* ---- 5) auto1GateRows ---- */
  let rows = auto1GateRows(V());
  ok('5-1 게이트 4개', rows.length === 4, rows.map(r => r.name).join(','));
  ok('5-2 타점 도달이면 4개 모두 ✓', rows.every(r => r.ok), rows.map(r => r.ok).join(','));
  ok('5-3 ① 은 3중 근거 개수', /3\/3/.test(rows[0].text), rows[0].text);
  rows = auto1GateRows(V({ n:2, checks:[{ ok:true, name:'자리' }, { ok:false, name:'라인' }, { ok:true, name:'다이버전스' }] }));
  ok('5-4 근거 2/3 이면 ① ✗ + 모자란 이름', rows[0].ok === false && /라인/.test(rows[0].text), rows[0].text);
  rows = auto1GateRows(V({ inZone:false, absGap:0.8, gapPct:0.8, checks:[{ ok:false, name:'자리' }, { ok:true }, { ok:true }] }));
  ok('5-5 진입가 밖이면 ② ✗ + «±0.2% 전»', rows[1].ok === false && /±0.2% 전/.test(rows[1].text), rows[1].text);
  rows = auto1GateRows(V({ rrOk:false, rrN2:1.2 }));
  ok('5-6 손익비 미달이면 ③ ✗ + «3:1 미달»', rows[2].ok === false && /3:1 미달/.test(rows[2].text), rows[2].text);
  rows = auto1GateRows(V({ confOk:false, divOk:false, last1:{ t:1764400000, o:100, h:101, l:99.5, c:99.8 } }));
  ok('5-7 확인봉 아님 → ④ ✗ + «방향 확인 전»', rows[3].ok === false && /방향 확인 전/.test(rows[3].text), rows[3].text);
  rows = auto1GateRows(V({ confOk:false, divOk:true }));
  ok('5-8 1H 다이버전스가 있으면 ④ ✓ (다이버전스로 갈음)', rows[3].ok === true && /다이버전스/.test(rows[3].text), rows[3].text);
  rows = auto1GateRows(V({ reason:'void', n:0, inZone:false, checks:[{ok:false},{ok:false},{ok:false}], rrOk:false, confOk:false }));
  ok('5-9 무효 상태에서도 4줄을 그대로 준다(전부 ✗)', rows.length === 4 && !rows.some(r => r.ok), rows.map(r => r.ok).join(','));
  ok('5-10 판정 전이면 빈 배열', auto1GateRows(null).length === 0);

  /* ---- 5′) 진입 구간(채널) — 2026-12-22: v.zone 이 있으면 «진입 구간» 게이트 · 불리한 끝 손익비 ---- */
  const ZN = { lo:103.6, hi:104.04, entry:103.82, long:true, near:104.04, far:103.6, worst:104.04, widthPct:0.4238 };
  rows = auto1GateRows(V({ zone:ZN, absGap:0, gapPct:0, rrW1:1.18, rrW2:3.17 }));
  ok('5-11 구간이면 ② 이름이 «진입 구간» · 구간 안 — 도달', rows[1].name === '진입 구간' && rows[1].ok && /103\.60~104\.04/.test(rows[1].text)
     && /구간 안 — 도달/.test(rows[1].text), rows[1].name + ' · ' + rows[1].text);
  ok('5-12 구간이면 ③ 손익비는 «구간 불리한 끝 104.04 기준» (현재가 기준은 괄호)', /구간 불리한 끝 104\.04 기준 1차 1\.18:1 · 2차 3\.17:1/.test(rows[2].text)
     && /현재가 기준 2차/.test(rows[2].text), rows[2].text);
  rows = auto1GateRows(V({ zone:ZN, inZone:false, absGap:0.31, gapPct:0.31, checks:[{ ok:false, name:'자리' }, { ok:true }, { ok:true }] }));
  ok('5-13 구간 밖 — «현재가가 구간 위 0.31%»', rows[1].ok === false && /현재가가 구간 위 0\.31%/.test(rows[1].text), rows[1].text);
  tm = auto1Timing(V({ zone:ZN, reason:'two', n:2, inZone:false, absGap:0.31, confOk:false }));
  ok('5-14 타이밍 — 구간 밖이면 «구간 대기 — 현재가가 진입 구간 밖» · 구간까지 %', /구간 대기/.test(tm.label) && /진입 구간 103\.60~104\.04 안에 들어와야/.test(tm.need)
     && /구간까지 0\.31%/.test(tm.need), tm.label + ' · ' + tm.need);
  tm = auto1Timing(V({ zone:ZN, reason:'rr', rrOk:false, rrW2:2.4 }));
  ok('5-15 타이밍 — 손익비 미달이면 불리한 끝 기준 · 건너뜀', /구간 불리한 끝 104\.04 기준 2차 손익비 2\.4:1/.test(tm.need) && /건너뜁니다/.test(tm.need), tm.need);
  tm = auto1Timing(V({ zone:ZN, rrW2:3.6 }));
  ok('5-16 타이밍 — 지금 진입 문구 «진입 구간 안이고» · rrNow 불리한 끝 기준', tm.cls === 'go' && /진입 구간 안이고/.test(tm.need)
     && /구간 불리한 끝 104\.04 기준 2차 3\.6:1/.test(tm.rrNow), tm.need + ' · ' + tm.rrNow);

  /* ---- 7) auto1PathPts · auto1PathColor (큰 차트 자동 1 예상 경로) ---- */
  let pp = auto1PathPts({ entry:103.82, stop:99, t1:110, t2:120 }, 103.5);
  ok('7-1 경유점 순서: 현재가 → 진입 → 1차 → 2차',
     pp.map(x => x.role).join(',') === 'now,entry,t1,t2' && pp[0].p === 103.5 && pp[3].p === 120,
     pp.map(x => x.role + ' ' + x.p).join(' / '));
  ok('7-2 현재가가 없으면 진입부터 시작',
     auto1PathPts({ entry:100, t1:110, t2:120 }, null).map(x => x.role).join(',') === 'entry,t1,t2');
  ok('7-3 없는 단계는 건너뛴다(2차 목표 없음)',
     auto1PathPts({ entry:100, t1:110, t2:null }, 99).map(x => x.role).join(',') === 'now,entry,t1');
  ok('7-4 0·NaN 가격은 경유점에서 빠진다',
     auto1PathPts({ entry:0, t1:NaN, t2:120 }, 119).map(x => x.role).join(',') === 'now,t2');
  ok('7-5 점이 2개 미만이면 선을 긋지 않는다(그리는 쪽 조건과 같음)',
     auto1PathPts({}, 100).length === 1 && auto1PathPts(null, 100).length === 0
     && auto1PathPts({ entry:100 }, 99.5).length === 2);
  ok('7-6 롱=청록 · 숏=분홍',
     auto1PathColor({ side:'long' }) === 'rgba(34,211,238,.95)'
     && auto1PathColor({ side:'short' }) === 'rgba(244,114,182,.95)'
     && auto1PathColor(null) === 'rgba(34,211,238,.95)',
     auto1PathColor({ side:'short' }));

  return out;
};
"""

ctx = quickjs.Context()
ctx.set_memory_limit(400 * 1024 * 1024)
for src in (PRELUDE, SHAPE_MOD, A1_MOD, DRIVER):
    ctx.eval(src)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
struct = [{'name': n, 'pass': p, 'extra': e} for (n, p, e) in OUT]
allres = struct + res
fails = [r for r in allres if not r['pass']]
for r in allres:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print()
print('%d/%d passed' % (len(allres) - len(fails), len(allres)))
import sys
sys.exit(1 if fails else 0)
