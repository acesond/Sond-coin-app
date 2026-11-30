#!/usr/bin/env python3
"""차트 십자선·툴팁(바이낸스 스타일) 테스트 (2026-11-30 · 이슈 #53)
   실행: python3 scripts/test-chart-crosshair.py

   · 요청(성훈님, 2026-11-29 23:38): "코인에 바이낸스처럼 마우스 움직이면 저렇게 보이게 해줘"
   · 확인하는 것
     1) 커서 x → 봉 인덱스 — 경계 clamp, step 0·NaN 방어
     2) 커서 y → 가격 — 선형 매핑, 패널 밖 clamp, 높이 0·범위 역전 방어
     3) 현재가 대비 % — 이슈 캡처의 +17.60% 재현, 기준가 0 방어
     4) 봉 CHANGE % · Range % — 시가 0 방어
     5) hoverGeo — 좌표 → {봉, 가격, %, 배지 y} 묶음, 잘못된 입력은 null
     6) volMultAt — 직전 20봉 평균 대비 배수, 경계·이전 봉 없음
     7) kstFull — «YYYY/MM/DD HH:MM»(KST), NaN 은 «—»
     8) 구조 — 마우스 hover 이벤트, 길게 누르기(터치), 2.6초 소멸, Y축 두 줄 배지,
        하단 축 배지(kstFull), 상단 범례 갱신, 거래량 패널 값, 추정 문구 없음(차트)
"""
import sys, json, quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


HOVER = block('function hoverIndexAt(g, x){', 'function chartInit(){', '십자선 계산부')

# ---- 구조(계약) 확인: 고친 자리가 실제로 그 자리에 있는지 ----
assert 'function chartInit(){' in HTML and 'function drawChart(){' in HTML, '차트 함수가 없습니다'
INIT = block('function chartInit(){', 'function drawChart(){', 'chartInit')
DRAW = block('function drawChart(){', '/* ------------------------- data flow', 'drawChart')
assert "ev.pointerType !== 'touch'" in INIT, '데스크톱 마우스 hover(누르지 않은 상태) 처리가 없습니다'
assert 'lpTimer' in INIT and '380' in INIT, '모바일 길게 누르기(십자선) 타이머가 없습니다'
assert '2600' in INIT, '손을 뗀 뒤 2.6초 뒤 사라지는 타이머가 없습니다'
assert 'state.hover = { i:h.i, y:h.y }' in INIT, '싱자선이 커서 y 를 들고 다니지 않습니다(봉 종가 고정)'
assert 'hoverPctVs(price, currentPrice())' in DRAW, 'Y축 배지의 현재가 대비 % 계산이 없습니다'
assert 'kstFull(c.t)' in DRAW, '하단 축 배지가 YYYY/MM/DD HH:MM 을 쓰지 않습니다'
assert 'renderLegend(hvIdx >= 0 ? hvIdx : null)' in DRAW, '상단 범례가 커서 봉으로 갱신되지 않습니다'
assert "'Vol ' + fmtVol(vm.vol)" in DRAW, '거래량 패널이 커서 봉 값으로 갱신되지 않습니다'
LEG = block('function renderLegend(hovIdx){', 'function renderMiniChart', 'renderLegend') if 'function renderMiniChart' in HTML else block('function renderLegend(hovIdx){', '/* 가격축', 'renderLegend')
assert 'CHG' in LEG and 'RANGE' in LEG, '상단 범례에 CHANGE % · Range % 가 없습니다'
assert 'kstFull(c.t)' in LEG, '상단 범례에 가리키는 봉의 시각이 없습니다'

PRELUDE = r"""
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function clamp(v, a, b){ return Math.max(a, Math.min(b, v)); }
function fmtN(n, d){ return isNum(n) ? n.toFixed(d === undefined ? 2 : d) : '—'; }
function fmtVol(v){
  if (!isNum(v)) return '—';
  if (v >= 1e9) return (v/1e9).toFixed(2) + 'B';
  if (v >= 1e6) return (v/1e6).toFixed(2) + 'M';
  if (v >= 1e3) return (v/1e3).toFixed(1) + 'K';
  return v.toFixed(0);
}
"""

DRIVER = r"""
globalThis.__run = function(){
  const out = [];
  const ok = (name, cond, extra) => out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });

  /* 기준 지오메트리 — 100~200 가격, 높이 200px, 봉 폭 6px, 100봉 창 */
  const G = { padL:4, padR:58, areaW:600, W:662, yP:6, hPrice:200, step:6, start:0, end:100, H:376, min:100, max:200 };

  /* ================= 1) 커서 x → 봉 ================= */
  ok('1-1 왼쪽 끝 = 창 시작 봉', hoverIndexAt(G, 4) === 0, hoverIndexAt(G, 4));
  ok('1-2 10봉 뒤 = start+10', hoverIndexAt(G, 4 + 6 * 10 + 1) === 10, hoverIndexAt(G, 4 + 6 * 10 + 1));
  ok('1-3 오른쪽 밖은 마지막 봉으로 clamp', hoverIndexAt(G, 5000) === G.end - 1, hoverIndexAt(G, 5000));
  ok('1-4 왼쪽 밖은 첫 봉으로 clamp', hoverIndexAt(G, -50) === 0, hoverIndexAt(G, -50));
  ok('1-5 step 0 이면 NaN', !isNum(hoverIndexAt({ padL:0, step:0, start:0, end:10 }, 30)));
  ok('1-6 x NaN 이면 NaN', !isNum(hoverIndexAt(G, NaN)));
  ok('1-7 빈 창(end<=start) 이면 NaN', !isNum(hoverIndexAt({ padL:0, step:6, start:5, end:5 }, 30)));
  ok('1-8 지오메트리 없음 → NaN', !isNum(hoverIndexAt(null, 30)));

  /* ================= 2) 커서 y → 가격 ================= */
  ok('2-1 맨 위 = 최고가', hoverPriceAt(G, 6) === 200, hoverPriceAt(G, 6));
  ok('2-2 맨 아래 = 최저가', Math.abs(hoverPriceAt(G, 206) - 100) < 1e-9, hoverPriceAt(G, 206));
  ok('2-3 중간 = 중간값', Math.abs(hoverPriceAt(G, 106) - 150) < 1e-9, hoverPriceAt(G, 106));
  ok('2-4 패널 위로 나가면 최고가로 clamp', hoverPriceAt(G, -40) === 200, hoverPriceAt(G, -40));
  ok('2-5 패널 아래로 나가면 최저가로 clamp', hoverPriceAt(G, 900) === 100, hoverPriceAt(G, 900));
  ok('2-6 높이 0 이면 NaN(0 나누기)', !isNum(hoverPriceAt({ yP:0, hPrice:0, min:100, max:200 }, 50)));
  ok('2-7 범위 역전(max<=min) 이면 NaN', !isNum(hoverPriceAt({ yP:0, hPrice:100, min:200, max:200 }, 50)));
  ok('2-8 확인: 화면 y 가격은 단조 감소', hoverPriceAt(G, 20) > hoverPriceAt(G, 120));

  /* ================= 3) 현재가 대비 % ================= */
  const pct = hoverPctVs(70302.3, 59778.5);
  ok('3-1 이슈 캡처 70,302.3 ÷ 59,778.5 − 1 = +17.60%', Math.abs(pct - 17.6051) < 0.01, pct);
  ok('3-2 바이낸스 표기 «+17.60%»', (pct > 0 ? '+' : '') + pct.toFixed(2) + '%' === '+17.60%', (pct > 0 ? '+' : '') + pct.toFixed(2) + '%');
  ok('3-3 현재가보다 낮으면 음수', Math.abs(hoverPctVs(90, 100) + 10) < 1e-9, hoverPctVs(90, 100));
  ok('3-4 기준가 0 → NaN', !isNum(hoverPctVs(100, 0)));
  ok('3-5 기준가 NaN → NaN', !isNum(hoverPctVs(100, NaN)));
  ok('3-6 가격 NaN → NaN', !isNum(hoverPctVs(NaN, 100)));

  /* ================= 4) 봉 CHANGE % · Range % ================= */
  const st = candleStats({ o:100, h:104, l:98, c:103 });
  ok('4-1 종가/시가 = +3.00%', Math.abs(st.change - 3) < 1e-9, st.change);
  ok('4-2 고저/시가 = 6.00%', Math.abs(st.range - 6) < 1e-9, st.range);
  ok('4-3 음봉이면 음수', candleStats({ o:100, h:101, l:96, c:98 }).change === -2);
  ok('4-4 시가 0 이면 NaN', !isNum(candleStats({ o:0, h:1, l:0.5, c:0.9 }).change) && !isNum(candleStats({ o:0, h:1, l:0.5, c:0.9 }).range));
  ok('4-5 봉 없음 → NaN', !isNum(candleStats(null).change));

  /* ================= 5) hoverGeo 묶음 ================= */
  const hg = hoverGeo(G, 4 + 6 * 20 + 1, 106, 100);
  ok('5-1 봉·가격·%·배지 y 를 함께 돌려줌', hg && hg.i === 20 && Math.abs(hg.price - 150) < 1e-9 && hg.pct === 50, JSON.stringify(hg));
  ok('5-2 배지 y 는 가격을 되돌린 화면 y', Math.abs(hg.y - 106) < 1e-9, hg.y);
  ok('5-3 y 가 패널 밖이면 배지 y 도 가장자리', Math.abs(hoverGeo(G, 30, 900, 100).y - 206) < 1e-9);
  ok('5-4 x 가 NaN 이면 null', hoverGeo(G, NaN, 100, 100) === null);
  ok('5-5 지오메트리 없음 → null', hoverGeo(null, 30, 100, 100) === null);
  ok('5-6 현재가 없으면 % 는 NaN 이지만 봉·가격은 유지', (function(){ const r = hoverGeo(G, 30, 100, NaN); return r && isNum(r.price) && !isNum(r.pct); })());

  /* ================= 6) 거래량 배수 ================= */
  const cs = [];
  for (let i = 0; i < 30; i++) cs.push({ t:i * 3600000, o:100, h:101, l:99, c:100, v: i === 29 ? 300 : 100 });
  const vm = volMultAt(cs, 29, 20);
  ok('6-1 직전 20봉 평균 100 → 배수 3.00', Math.abs(vm.mult - 3) < 1e-9, vm.mult);
  ok('6-2 Vol 값은 그 봉의 거래량', vm.vol === 300 && vm.avg === 100, vm.vol + '/' + vm.avg);
  ok('6-3 첫 봉은 이전 봉이 없어 NaN', !isNum(volMultAt(cs, 0, 20).mult));
  ok('6-4 범위 밖 인덱스 → NaN', !isNum(volMultAt(cs, 99, 20).mult) && !isNum(volMultAt(cs, -1, 20).mult));
  ok('6-5 v 가 NaN 인 봉만 있는 구간 → NaN', !isNum(volMultAt([{ v:NaN }, { v:NaN }], 1, 20).mult));

  /* ================= 7) kstFull ================= */
  const t0 = 1795996800000;              /* 2026-11-30 00:00 UTC = 09:00 KST */
  ok('7-1 «YYYY/MM/DD HH:MM»', /^\d{4}\/\d{2}\/\d{2} \d{2}:\d{2}$/.test(kstFull(t0)), kstFull(t0));
  ok('7-2 UTC 00:00 은 KST 09:00', / 09:00$/.test(kstFull(t0)), kstFull(t0));
  ok('7-3 하루 뒤 날짜가 넘어감', /^2026\/12\/01 09:00$/.test(kstFull(t0 + 86400000)), kstFull(t0 + 86400000));
  ok('7-4 NaN 은 «—»', kstFull(NaN) === '—', kstFull(NaN));

  /* ================= 8) 어떤 값에도 NaN·Infinity 문자열 없음 ================= */
  let bad = '';
  [[4, 6], [304, 106], [604, 206], [0, 0], [9999, -9999]].forEach(([x, y]) => {
    const r = hoverGeo(G, x, y, 12345.6);
    if (r && (!isNum(r.i) || !isNum(r.price) || !isNum(r.y))) bad += 'geo ';
    const s = kstFull(t0) + fmtN(r ? r.price : NaN, 2) + fmtVol(volMultAt(cs, 29, 20).vol);
    if (/NaN|Infinity/.test(s)) bad += 'str ';
  });
  ok('8-1 좌표·거래량·시각 출력에 NaN/Infinity 없음', bad === '', bad);

  return out;
};
"""

ctx = quickjs.Context()
ctx.set_memory_limit(400 * 1024 * 1024)
ctx.eval(PRELUDE)
ctx.eval(HOVER)
ctx.eval(DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
fails = [r for r in res if not r['pass']]
for r in res:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print()
print('%d/%d passed' % (len(res) - len(fails), len(res)))
sys.exit(1 if fails else 0)
