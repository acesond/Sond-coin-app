#!/usr/bin/env python3
"""도달 예상 시간(reachEta) 테스트 (2026-11-30 · 이슈 #45)
   실행: python3 scripts/test-reach-eta.py

   · 요청(성훈님, 2026-11-29 21:12): "코인웹앱에 언제쯤 도달 예정인지도 표현해줘"
   · 확인하는 것
     1) 정방향 — 남은 거리 ÷ (1H·4H ATR × 계수 0.3~0.5) 로 최소~최대 «범위» 를 만드는지
     2) 역방향 — 목표가가 현재가 뒤쪽이면 «방향 반대 · 도달 조건 미충족»
     3) 상한 캡 — 7일 초과는 «7일+», atMax 도 7일을 넘지 않음
     4) 횡보 — 최근 6봉 변동폭 < 1H ATR 이면 «횡보 — 도달 시점 불확실»
     5) 역추세 — 목표 반대 방향 추세가 ATR×1.5 넘으면 «역방향 — 시간 추정 보류»
     6) 계산 불가 — 캔들 부족·현재가/목표가 없음은 «—» + 사유
     7) 0 나누기 · NaN · Infinity 방어 — 모든 숫자 필드가 유한값
     8) 구조 — 화면에 「추정 · 참고용(확정 예측 아님)」 문구와 셀별 도달 예상 줄이 실제로 있음
     9) 포지션(이슈 #69) — 진행 중 포지션의 1·2차 목표 칸에 붙는 도달 예상
        · 롱/숯 TP1·TP2 범위·시각, 이미 도달, 손절선 이탈, 1차 익절(half) 뒤 TP1 자리
        · 캔들 없음·현재가 없음은 «— 사유», NaN/Infinity 노출 없음
        · renderPosition 구조 — 두 칸에 posEtaCellHtml 이 각각 붙고 하단에 «추정 · 참고용» 한 줄
    10) 차트 표시(이슈 #69 재오픈) — 차트 1·2차 목표선의 «도달 예상» 배지
        · chartEtaBadge — 상태를 캔버스 문구로(⏳/✅/🚨/⏸/—), 긴 문구 축약·자리 없으면 생략
        · chartEtaTargets — posTargetEta 재사용, 롱/숯·done·half·stopped·캔들 없음·현재가 없음·NaN 0
        · 가설선과 같은 가격(dup)·±12% 밖(inRange:false)·1·2차 같은 가격(skip)
        · 구조 — drawChart 가 차트 표시 함수를 쓰고, state.showLines 대입·padR 식·캔들 루프 안 reachEtaCtx 가 그대로
        · #lineLegend 가 «가설 없음» 조기 return 앞에서도 포지션 칩을 그림
    11) 매매기록 카드(이슈 #73) — jEtaRowHtml
        · 진행 중 기록만 목표 줄(종료 기록은 줄 자체를 그리지 않음)
        · 롱/숯 범위·tp1Hit 로 1차 익절·이미 도달·손절 이탈·캔들 없음·현재가 없음·NaN 0
        · 캔들은 state.mtf 가 아니라 cacheFor(e.sym).mtf · 키별 캐시로 15초 재렌더에 재계산 없음
        · 쓰기 함수(ensureOpenRecord·savePos·saveTradeLog)를 부르지 않음
    12) 복기 차트(이슈 #73) — rplEtaRows · rplEtaBadgesHtml · rplDraw 배지
        · 진행 기록만, rpl 캔들이 아니라 cacheFor(e.sym).mtf 로 ATR · rpl.etaMemo 캐시
        · 섬머리 HTML 배지 문구·title, 캔버스는 왼쪽 정렬 ETA 배지 · padR 식 불변
"""
import sys, json, quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


ATR_MOD = block('function calcATR(cs, period){', 'function reachEtaCtx(', 'ATR·횡보 보조')
ETA_MOD = block('function reachEtaCtx(', '/* 반대 방향으로 ATR×2.5', 'reachEta')

# ---- 구조(계약) 확인: 고친 자리가 실제로 그 자리에 있는지 ----
assert 'function reachEta(o){' in ETA_MOD, '순수 함수 reachEta 가 없습니다'
assert 'function reachEtaCtx(cs1h, cs4h){' in ETA_MOD, '컨텍스트 함수 reachEtaCtx 가 없습니다'
assert 'K_MIN: 0.3' in ATR_MOD and 'K_MAX: 0.5' in ATR_MOD, 'ATR 계수 0.3~0.5 가 없습니다'
assert 'CAP_H: 168' in ATR_MOD, '상한 캡 7일(168시간)이 없습니다'
assert '추정 · 참고용(확정 예측 아님)' in HTML, '«추정 · 참고용» 문구가 화면에 없습니다'
assert HTML.count('추정 · 참고용(확정 예측 아님)') >= 2, '수작업·자동 카드 양쪽에 추정 문구가 필요합니다'
assert '.scn-cell .eta{' in HTML, '도달 예상 줄 CSS(.eta)가 없습니다'
SCN = block('function renderScenarios(){', '/* ------------------------- 수작업 가설의 나이', 'renderScenarios')
AUTO_SCN = block('function renderAutoScenarios(){', '/* 타점을 저장·수정·초기화했을 때', 'renderAutoScenarios')
for name, mod in (('수작업 가설 카드', SCN), ('자동 후보 카드', AUTO_SCN)):
    assert 'reachEtaCtx(' in mod, name + ' 가 도달 예상 컨텍스트를 쓰지 않습니다'
    assert mod.count('etaCellHtml(') >= 2, name + ' 의 목표가 셀에 도달 예상이 붙지 않습니다'

# ---- 포지션 카드(이슈 #69) — 1·2차 목표 칸에만, #45 함수 재사용 ----
assert 'function posTargetEta(o){' in ETA_MOD, '포지션 도달 예상 함수(posTargetEta)가 없습니다'
assert 'function posEtaCellHtml(r){' in ETA_MOD, '포지션 칸 표시 함수(posEtaCellHtml)가 없습니다'
assert '.pos-leg .eta{' in HTML, '포지션 칸 도달 예상 CSS(.pos-leg .eta)가 없습니다'
assert '.pos-eta-note{' in HTML, '포지션 카드 하단 안내 CSS(.pos-eta-note)가 없습니다'
POS = block('function renderPosition(){', '/* ========================= 물타기', 'renderPosition')
assert 'posTargetEta(' in POS, '진행 중 포지션 카드가 #45 모델을 쓰지 않습니다'
assert POS.count('posEtaCellHtml(') >= 2, '1차·2차 목표 칸 두 곳에 도달 예상이 붙지 않습니다'
assert "reachEtaCtx(state.mtf['1H'], state.mtf['4H'])" in POS, '상태 컨텍스트를 쓰지 않습니다'
assert 'half:!!p.half' in POS, '1차 익절(half) 상태가 전달되지 않습니다'
assert '추정 · 참고용(확정 예측 아님)' in POS, '포지션 카드 하단 «추정 · 참고용» 한 줄이 없습니다'
# 범위 가드 — 이번 수정은 renderPosition 만. 계산기·손익비는 그대로
PLAN = block('function renderPlanner(force){', 'let saveTimer = null;', 'renderPlanner')
assert 'posTargetEta' not in PLAN and 'posEtaCellHtml' not in PLAN, '이번 범위 밖(계산기)에 도달 예상이 들어갔습니다'

# ---- 차트 표시(이슈 #69 재오픈) — 순수 함수 위치·drawChart 연결·불변 가드 ----
assert 'function chartEtaBadge(r, o){' in ETA_MOD, '차트 배지 함수(chartEtaBadge)가 posEtaCellHtml 뒤에 없습니다'
assert 'function chartEtaTargets(pos, o){' in ETA_MOD, '차트 목표 행 함수(chartEtaTargets)가 posEtaCellHtml 뒤에 없습니다'
assert ETA_MOD.find('function posEtaCellHtml(r){') < ETA_MOD.find('function chartEtaBadge(r, o){') \
    < ETA_MOD.find('function chartEtaTargets(pos, o){'), '순수 함수가 posEtaCellHtml 바로 뒤에 오지 않았습니다'
assert 'posTargetEta(' in ETA_MOD and 'chartEtaTargets' in HTML, '차트가 posTargetEta 를 재사용하지 않습니다'
CHART_ETA = block('function chartPos(){', '/* ------------------------- data flow', 'chartPos~drawChart')
DRAW = block('function drawChart(){', '/* ------------------------- data flow', 'drawChart')
assert 'chartEtaRows(bound)' in DRAW, 'drawChart 가 차트 도달 예상 행을 쓰지 않습니다'
assert 'chartEtaTargets(' in CHART_ETA, '차트 표시 경로가 chartEtaTargets 를 부르지 않습니다'
assert 'chartEtaBadge(' in DRAW, 'drawChart 가 캔버스 배지를 그리지 않습니다'
assert 'chart.etaMemo' in CHART_ETA, '차트 도달 예상 캐시(chart.etaMemo)가 없습니다'
assert 'reachEtaCtx(' not in DRAW, 'drawChart 안에서 reachEtaCtx 를 부릅니다(성능 함정 7)'
# 세로 범위 — ±12%(near 규칙) 안쪽만 넣고, padR 식은 바꾸지 않음
RANGE = DRAW[DRAW.find('const extraLv = state.showLines'):DRAW.find('const padY =')]
assert 'etaRows.forEach' in RANGE and 'r.inRange' in RANGE, '포지션 목표가 세로 범위에 ±12% 규칙으로 들어가지 않습니다'
assert 'const csMin = min, csMax = max;' in DRAW and 'etaAllow' in RANGE, \
    '멀리 있는 목표로 캔들을 뭉개지 않는 «캔들 범위의 절반» 규칙이 없습니다'
assert 'const padL = 4, padR = d >= 7 ? 78 : 58, padT = 6, padB = 15;' in DRAW, 'padR 식이 바뀌었습니다(함정 8)'
assert HTML.count('state.showLines =') <= 3, 'state.showLines 대입이 늘었습니다(#52 보호)'
# 그리는 순서 — 캔들 루프 뒤 · 현재가 배지 앞
assert DRAW.find('/* 캔들 */') < DRAW.find('if (etaRows.length){') < DRAW.find('const last = cs[lastIdx];'), \
    '포지션 목표선이 캔들 뒤·현재가 배지 앞에 그려지지 않습니다'
assert 'etaOff.top.push(r)' in DRAW and 'etaOff.bot.push(r)' in DRAW, '화면 밖 목표 표시줄이 없습니다'
# #lineLegend — 가설 없음 조기 return 앞에서도 포지션 칩
LL = block('function renderLineLegend(){', 'function renderLegend(hovIdx){', 'renderLineLegend')
assert 'posEtaLegendHtml(b)' in LL, '#lineLegend 가 포지션 칩을 그리지 않습니다'
assert LL.find('posEtaLegendHtml(b)') < LL.find('if (!b){'), '포지션 칩이 «가설 없음» 조기 return 뒤에 있습니다'
assert "'🎯 '" in HTML, '포지션 칩에 🎯 표시가 없습니다'
assert '.line-legend .ll.eta{' in HTML, '포지션 칩 CSS 가 없습니다'
assert '⏳ 목표 도달 예상 = 1H·4H ATR(14) 추정' in HTML, 'updateChartHint 에 도달 예상 안내가 없습니다'

# ---- 매매기록 카드(이슈 #73) — jCard 목표 줄 · 캐시 · 쓰기 금지 ----
JETA = block('const jEtaMemo = {', 'function jCard(e){', 'jEtaRowHtml')
JCARD = block('function jCard(e){', 'function jMoneyHtml(e, roe){', 'jCard')
assert 'function jEtaRowHtml(e){' in JETA, '매매기록 도달 예상 함수(jEtaRowHtml)가 없습니다'
assert "if (!e || e.status !== 'open') return '';" in JETA, '종료 기록에 목표 줄을 그리지 않는 가드가 없습니다'
assert 'cacheFor(e.sym)' in JETA, '매매기록이 종목별 캐시(cacheFor)를 쓰지 않습니다'
assert 'state.mtf' not in JETA, '매매기록이 선택 종목 캔들(state.mtf)을 씁니다(함정 3)'
assert 'posTargetEta(' in JETA and 'posEtaCellHtml(r)' in JETA, '1·2차 칸에 #69 계산·표시를 재사용하지 않습니다'
assert "cell('1차 목표', rows[0])" in JETA and "cell('2차 목표', rows[1])" in JETA, '1·2차 두 칸이 그려지지 않습니다'
assert 'e.tp1Hit === true' in JETA, '매매기록의 tp1Hit 를 1차 익절로 넘기지 않습니다(함정 2)'
assert 'jEtaMemo' in JETA and 'key === key' in JETA, '재렌더용 캐시(jEtaMemo)가 없습니다(함정 3)'
assert 'jCard' in JCARD and 'jEtaRowHtml(e)' in JCARD, 'jCard 가 목표 줄을 그리지 않습니다'
assert JCARD.find('class="jline"') < JCARD.find('jEtaRowHtml(e)') < JCARD.find('class="jreason"'), \
    '목표 줄이 가격 줄과 사유 사이에 오지 않았습니다'
for bad in ('ensureOpenRecord(', 'savePos(', 'saveTradeLog('):
    assert bad not in JETA and bad not in JCARD, ('표시 경로에서 쓰기 함수(%s)를 부릅니다' % bad)
assert '.j-eta{' in HTML and 'flex-wrap:wrap' in block('.j-eta{', '\n', 'j-eta CSS'), '매매기록 목표 줄 CSS(.j-eta)가 없거나 wrap 이 없습니다'
assert '.j-eta-note{' in HTML, '매매기록 카드 하단 «추정 · 참고용» CSS 가 없습니다'
assert '.j-eta .eta' in HTML or '.j-eta-c .eta' in HTML, '목표 칸 ETA 글자 CSS 가 없습니다'

# ---- 복기 차트(이슈 #73) — rplEtaRows · 배지 · padR 불변 ----
RPLETA = block('function rplEtaRows(e){', 'function rplExitKr(e){', 'rplEtaRows')
RPL_SHEET = block('function rplSheetHtml(e){', 'function rcTrendKr(t){', 'rplSheetHtml')
RPL_DRAW = block('function rplDraw(){', 'window.addEventListener(\'resize\'', 'rplDraw')
assert 'function rplEtaBadgesHtml(e){' in RPLETA, '복기 섬머리 ETA 배지 함수(rplEtaBadgesHtml)가 없습니다'
assert "if (!e || e.status !== 'open') return [];" in RPLETA, '복기 차트도 종료 기록은 ETA 를 만들지 않아야 합니다'
assert 'cacheFor(e.sym)' in RPLETA, '복기 차트가 종목별 캔들을 쓰지 않습니다'
assert 'state.mtf' not in RPLETA, '복기 차트가 선택 종목 캔들(state.mtf)을 씁니다'
assert 'posTargetEta(' in RPLETA, '복기 차트가 #69 계산을 재사용하지 않습니다'
assert 'rpl.etaMemo' in RPLETA and 'rpl.candles' in RPLETA, '복기 차트 캐시(rpl.etaMemo) 키가 부족합니다'
assert 'etaMemo:null' in block("const rpl = {", '\n', 'rpl 객체'), 'rpl.etaMemo 필드가 없습니다'
assert 'rplEtaBadgesHtml(e)' in RPL_SHEET, '복기 섬머리 배지가 rc-badges 에 붙지 않습니다'
assert 'rc-eta-note' in RPL_SHEET and '추정 · 참고용(확정 예측 아님)' in RPL_SHEET, '복기 모달에 «추정 · 참고용» 안내가 없습니다'
assert 'etaRows.find(r => r.key === l.role)' in RPL_SHEET, '범례 칩에 목표 ETA 연결이 없습니다'
assert 'rplEtaRows(' in RPL_DRAW, 'rplDraw 가 목표 ETA 행을 쓰지 않습니다'
assert 'rplEtaChip(' in RPL_DRAW and 'chartEtaBadge(' in RPL_DRAW, 'rplDraw 가 캔버스 ETA 배지를 그리지 않습니다'
assert 'reachEtaCtx' not in RPL_DRAW, 'rplDraw 안에서 reachEtaCtx 를 부릅니다(캔들 주기가 바뀌는 자리)'
assert 'const padL = 2, padR = d >= 7 ? 76 : 56, padB = 15, gap = 7;' in RPL_DRAW, '복기 차트 padR 식이 바뀌었습니다'
assert '.rc-badge.eta{' in HTML and '.rc-eta-note{' in HTML, '복기 ETA 배지 CSS 가 없습니다'

PRELUDE = r"""
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
/* 앱의 escHtml 과 같은 동작(테스트용) — 포지션 칸 HTML 검사에 필요 */
function escHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
/* 이슈 #73 — 매매기록 카드·복기 차트가 쓰는 앱 함수의 최소 대역(값만 넘기고 계산은 진짜 함수로) */
const __cache = {};
function cacheFor(id){ return __cache[id] || (__cache[id] = { mtf:{ '1H':[], '4H':[] }, mtfAt:0 }); }
const __px = {};
function livePriceOf(sym){ return isNum(__px[sym]) ? __px[sym] : NaN; }
function pxOf(v, sym){ return isNum(v) ? v.toFixed(1) : '—'; }
const rpl = { e:null, bar:'1H', candles:[], etaMemo:null };
/* 1차 익절(tp1Hit) 뒤 손절선은 본절(진입가) — jEtaRowHtml 이 쓰는 앱 함수와 같은 규칙 */
function effStopOf(e){
  if (!e) return NaN;
  return (e.tp1Hit === true && isNum(e.entry) && e.entry > 0) ? e.entry : e.stop;
}
"""

DRIVER = r"""
globalThis.__run = function(){
  const out = [];
  const ok = (name, cond, extra) => out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
  const NOW = 1764460800000;                     /* 2026-11-30 09:00 KST */

  function C(h, l, c, opt){ return Object.assign({ t:NOW, o:(h + l) / 2, h:h, l:l, c:c, conf:true }, opt || {}); }
  function flatCs(n, h, l, c){ const a = []; for (let i = 0; i < n; i++) a.push(C(h, l, c)); return a; }

  /* 1H: TR 2 (고가 101·저가 99) → ATR(14) = 2
     4H: TR 16 → ATR(14) = 16 → 시간당 4 · 1H ATR 시간당 2 → fast 4 · slow 2 */
  const cs1 = flatCs(40, 101, 99, 100);
  const cs4 = flatCs(40, 108, 92, 100);
  const ctx = reachEtaCtx(cs1, cs4);

  /* ================= 1) 컨텍스트 ================= */
  ok('1-1 1H ATR(14) = 2', Math.abs(ctx.atr1h - 2) < 1e-9, ctx.atr1h);
  ok('1-2 4H ATR(14) = 16 → 시간당 4', Math.abs(ctx.atr4h - 16) < 1e-9, ctx.atr4h);
  ok('1-3 빠른 쪽 = 4 · 느린 쪽 = 2', ctx.fast === 4 && ctx.slow === 2, ctx.fast + '/' + ctx.slow);
  ok('1-4 정상 캔들은 횡보 아님', ctx.flat === false);
  ok('1-5 추세 없으면 trend 0', ctx.trend === 0, ctx.trend);
  /* 진행 중 봉(conf:false)은 ATR 을 흔들지 않음 */
  const cs1c = flatCs(40, 101, 99, 100).concat([C(200, 1, 100, { conf:false })]);
  ok('1-6 진행 중 봉은 ATR 계산에서 제외', Math.abs(reachEtaCtx(cs1c, cs4).atr1h - 2) < 1e-9);
  const noAt = reachEtaCtx([], []);
  ok('1-7 캔들 0개 → ok:false + 사유', noAt.ok === false && /캔들/.test(noAt.why), noAt.why);

  /* ================= 2) 정방향 — 범위 ================= */
  const f = reachEta({ target:104, price:100, side:'long', cs1h:cs1, cs4h:cs4, now:NOW });
  ok('2-1 롱 정방향 → ok', f.ok === true && f.kind === 'ok', f.kind);
  ok('2-2 남은 거리 4 · 4.00%', f.dist === 4 && Math.abs(f.distPct - 4) < 1e-9, f.dist + '/' + f.distPct);
  ok('2-3 최소 시간 = 4 ÷ (4×0.5) = 2시간', Math.abs(f.hMin - 2) < 1e-9, f.hMin);
  ok('2-4 최대 시간 = 4 ÷ (2×0.3) = 6.67시간', Math.abs(f.hMax - 20 / 3) < 1e-9, f.hMax);
  ok('2-5 범위 문구 «약 2~7시간»', f.text === '약 2~7시간', f.text);
  ok('2-6 도달 예상 시각 두 값', f.atMin < f.atMax && f.atMin === NOW + 2 * 3600000, f.atMin + '~' + f.atMax);
  ok('2-7 문구에 NaN·Infinity 없음', !/NaN|Infinity/.test(f.text + f.win), f.text + ' ' + f.win);
  ok('2-8 도달 예상 시각 형식 MM/DD HH:MM~MM/DD HH:MM경',
     /^약 \d\d\/\d\d \d\d:\d\d~\d\d\/\d\d \d\d:\d\d경$/.test(f.win), f.win);
  /* 진입가(방향 무관) — 롱 눌림 진입처럼 현재가 아래에 있어도 시간은 계산 */
  const fe = reachEta({ target:98, price:100, cs1h:cs1, cs4h:cs4, now:NOW });
  ok('2-9 진입가가 아래여도(방향 미지정) 시간 계산', fe.ok === true && fe.kind === 'ok', fe.kind);
  /* 숏 정방향 */
  const fs = reachEta({ target:96, price:100, side:'short', cs1h:cs1, cs4h:cs4, now:NOW });
  ok('2-10 숏 정방향(목표가 아래) → ok', fs.ok === true && fs.kind === 'ok', fs.kind);

  /* ================= 3) 역방향 ================= */
  const rv = reachEta({ target:104, price:100, side:'short', cs1h:cs1, cs4h:cs4, now:NOW });
  ok('3-1 숏인데 목표가 위 → 역방향', rv.ok === false && rv.kind === 'reverse', rv.kind);
  ok('3-2 문구 «방향 반대 · 도달 조건 미충족»', rv.text === '방향 반대 · 도달 조건 미충족', rv.text);
  const rv2 = reachEta({ target:96, price:100, side:'long', cs1h:cs1, cs4h:cs4, now:NOW });
  ok('3-3 롱인데 목표가 아래 → 역방향', rv2.kind === 'reverse', rv2.kind);
  ok('3-4 역방향은 시간 값을 만들지 않음', !isNum(rv.hMin) && rv.win === '', rv.hMin + '/' + rv.win);

  /* ================= 4) 상한 캡 ================= */
  const cap = reachEta({ target:3000, price:100, side:'long', cs1h:cs1, cs4h:cs4, now:NOW });
  ok('4-1 7일 초과 → 문구 «7일+»', /7일\+$/.test(cap.text), cap.text);
  ok('4-2 atMax 도 7일에서 자름', cap.atMax === NOW + 168 * 3600000, (cap.atMax - NOW) / 3600000);
  ok('4-3 캡 결과도 유한값', isNum(cap.hMin) && isNum(cap.hMax) && isNum(cap.atMax));

  /* ================= 5) 횡보 ================= */
  const flatCs1 = flatCs(20, 101, 99, 100).concat(flatCs(6, 100.06, 99.94, 100));
  const fctx = reachEtaCtx(flatCs1, cs4);
  ok('5-1 최근 6봉 변동폭 < ATR → flat', fctx.flat === true, fctx.atr1h);
  const fl = reachEta({ target:104, price:100, side:'long', ctx:fctx, now:NOW });
  ok('5-2 문구 «횡보 — 도달 시점 불확실»', fl.kind === 'flat' && fl.text === '횡보 — 도달 시점 불확실', fl.text);

  /* ================= 6) 역추세 ================= */
  const down = [];
  for (let i = 0; i < 40; i++){ const c = 100 - i; down.push(C(c + 1, c - 1, c)); }
  const dctx = reachEtaCtx(down, cs4);
  ok('6-1 하락 추세 감지', dctx.trend === -1, dctx.trend);
  const ag = reachEta({ target:104, price:100, side:'long', ctx:dctx, now:NOW });
  ok('6-2 상승 목표 + 하락 추세 → 역방향 보류', ag.kind === 'against' && ag.text === '역방향 — 시간 추정 보류', ag.text);
  const ag2 = reachEta({ target:96, price:100, side:'short', ctx:dctx, now:NOW });
  ok('6-3 하락 목표 + 하락 추세 → 정상 계산', ag2.kind === 'ok', ag2.kind);

  /* ================= 7) 계산 불가 · 방어 ================= */
  const na1 = reachEta({ target:104, price:100, side:'long', cs1h:[], cs4h:[], now:NOW });
  ok('7-1 캔들 없음 → «—» + 사유', na1.kind === 'na' && na1.text === '—' && /캔들/.test(na1.why), na1.why);
  const na2 = reachEta({ target:NaN, price:100, cs1h:cs1, cs4h:cs4, now:NOW });
  ok('7-2 목표가 NaN → «목표가 없음»', na2.kind === 'na' && na2.short === '목표가 없음', na2.short);
  const na3 = reachEta({ target:104, price:0, cs1h:cs1, cs4h:cs4, now:NOW });
  ok('7-3 현재가 0 → «현재가 없음»', na3.kind === 'na' && na3.short === '현재가 없음', na3.short);
  const zero = reachEta({ target:104, price:100, side:'long', now:NOW,
    ctx:{ ok:true, atr1h:0, atr4h:0, fast:0, slow:0, flat:false, trend:0 } });
  ok('7-4 ATR 0 → 0 나누기 없이 «—»', zero.kind === 'na' && !/Infinity/.test(String(zero.hMin)), zero.short);
  const same = reachEta({ target:100, price:100, side:'long', cs1h:cs1, cs4h:cs4, now:NOW });
  ok('7-5 목표 = 현재가 → «지금 도달»', same.kind === 'ok' && same.text === '지금 도달', same.text);

  /* 모든 숫자 필드 유한 · 문구에 NaN/Infinity 없음 */
  let bad = '';
  [1, 50, 1000, 1e6].forEach(tp => {
    ['long', 'short'].forEach(sd => {
      const r = reachEta({ target:tp, price:100, side:sd, cs1h:cs1, cs4h:cs4, now:NOW });
      ['dist', 'distPct', 'hMin', 'hMax', 'atMin', 'atMax'].forEach(k => {
        if (isNum(r[k])) { if (r[k] < 0) bad += k + '<0 '; }
        else if (r.kind === 'ok') bad += k + ' not finite ';
      });
      if (/NaN|Infinity/.test(r.text + r.win)) bad += 'text ';
    });
  });
  ok('7-6 어떤 목표가에서도 음수·비유한 값 없음', bad === '', bad);

  /* ================= 8) 문구 단위 ================= */
  ok('8-1 시간 범위 «약 4~15시간»', etaRangeTxt(4, 15) === '약 4~15시간', etaRangeTxt(4, 15));
  ok('8-2 날 범위 «약 2.5~5일»', etaRangeTxt(60, 120) === '약 2.5~5일', etaRangeTxt(60, 120));
  ok('8-3 분 범위 «약 20~40분»', etaRangeTxt(0.33, 0.66) === '약 20~40분', etaRangeTxt(0.33, 0.66));
  ok('8-4 단위가 섞이면 각각 표기', etaRangeTxt(20, 30) === '약 20시간~1.3일', etaRangeTxt(20, 30));
  ok('8-5 0~0 은 «지금 도달»', etaRangeTxt(0, 0) === '지금 도달', etaRangeTxt(0, 0));
  ok('8-6 NaN 입력은 «—»', etaRangeTxt(NaN, 3) === '—' && etaRangeTxt(-1, 3) === '—');

  /* ================= 9) 포지션 카드 도달 예상 (이슈 #69) ================= */
  const P = (o) => posTargetEta(Object.assign({ now:NOW, ctx:ctx }, o));
  const L = P({ entry:100, stop:98, t1:104, t2:110, side:'long', price:100 });
  ok('9-1 롱 TP1·TP2 두 칸 모두 범위', L.length === 2 && L[0].state === 'ok' && L[1].state === 'ok', L[0].state + '/' + L[1].state);
  ok('9-2 롱 TP1 «약 2~7시간» + 시각 범위', L[0].text === '약 2~7시간' && /^약 \d\d\/\d\d \d\d:\d\d~/.test(L[0].win), L[0].text + ' | ' + L[0].win);
  ok('9-3 TP2 가 TP1 보다 오래 걸린다', L[1].hMin > L[0].hMin && L[1].hMax > L[0].hMax, L[0].hMin + '~' + L[0].hMax + ' / ' + L[1].hMin + '~' + L[1].hMax);
  ok('9-4 남은 거리 % — TP1 +4 · TP2 +10', Math.abs(L[0].pct - 4) < 1e-9 && Math.abs(L[1].pct - 10) < 1e-9, L[0].pct + '/' + L[1].pct);
  const S = P({ entry:100, stop:102, t1:96, t2:92, side:'short', price:100 });
  ok('9-5 숏 TP1·TP2 도 범위', S[0].state === 'ok' && S[1].state === 'ok' && S[0].pct < 0, S[0].text + ' / ' + S[1].text);

  /* 이미 도달 — reachEta 를 부르지 않고 «도달» (reverse 문구 방지) */
  const D1 = P({ entry:100, stop:98, t1:104, t2:110, side:'long', price:105 });
  ok('9-6 TP1 지나침 → «1차 목표 도달»', D1[0].state === 'done' && D1[0].text === '1차 목표 도달', D1[0].state + ' ' + D1[0].text);
  ok('9-7 TP1 도달 상태는 시간·시각 없음', !isNum(D1[0].hMin) && D1[0].win === '', D1[0].hMin + '/' + D1[0].win);
  ok('9-8 TP2 는 아직 ok', D1[1].state === 'ok', D1[1].state);
  const D2 = P({ entry:100, stop:98, t1:104, t2:110, side:'long', price:111 });
  ok('9-9 둘 다 지나침 → 둘 다 «도달»', D2[0].state === 'done' && D2[1].state === 'done', D2[0].state + '/' + D2[1].state);
  const SD = P({ entry:100, stop:102, t1:96, t2:92, side:'short', price:95 });
  ok('9-10 숏 TP1 지나침 → 도달', SD[0].state === 'done' && SD[1].state === 'ok', SD[0].state + '/' + SD[1].state);

  /* 1차 익절(half) — TP1 칸은 상태 문구, ETA 는 TP2 하나만 */
  const H = P({ entry:100, stop:98, t1:103, t2:110, side:'long', price:104, half:true });
  ok('9-11 half → TP1 «1차 익절 완료 · 손절 본절 이동»', H[0].state === 'tp1' && H[0].text === '1차 익절 완료 · 손절 본절 이동', H[0].state + ' ' + H[0].text);
  ok('9-12 half 뒤 ETA 는 TP2 하나만', H[1].state === 'ok' && isNum(H[1].hMin) && !isNum(H[0].hMin), H[1].state);
  const H2 = P({ entry:100, stop:98, t1:103, t2:110, side:'long', price:96, half:true });
  ok('9-13 half 는 손절선 아래여도 TP1 상태 우선', H2[0].state === 'tp1' && H2[1].state === 'stopped', H2[0].state + '/' + H2[1].state);

  /* 손절선 이탈 */
  const ST = P({ entry:100, stop:98, t1:104, t2:110, side:'long', price:97.5 });
  ok('9-14 손절선 아래 → 둘 다 «손절선 이탈»', ST[0].state === 'stopped' && ST[1].state === 'stopped', ST[0].state + '/' + ST[0].text);
  ok('9-15 손절 이탈은 시간값을 만들지 않음', !isNum(ST[0].hMin) && ST[0].win === '', String(ST[0].hMin));

  /* 계산 불가 · 방어 */
  const NC = P({ entry:100, stop:98, t1:104, t2:110, side:'long', price:100, ctx:undefined, cs1h:[], cs4h:[] });
  ok('9-16 캔들 없음 → «—» + 사유', NC[0].state === 'na' && NC[0].text === '—' && /캔들/.test(NC[0].why), NC[0].why);
  const NP = P({ entry:100, stop:98, t1:104, t2:110, side:'long', price:NaN });
  ok('9-17 현재가 없음 → «— 현재가 없음»', NP[0].state === 'na' && NP[0].short === '현재가 없음', NP[0].short);
  const NT = P({ entry:100, stop:98, side:'long', price:100 });
  ok('9-18 목표가 없음 → «— 목표 없음»', NT[0].short === '목표 없음' && NT[1].short === '목표 없음', NT[0].short);
  const pFlat1 = flatCs(20, 101, 99, 100).concat(flatCs(6, 100.06, 99.94, 100));
  const FL = P({ entry:100, stop:98, t1:104, t2:110, side:'long', price:100, ctx:reachEtaCtx(pFlat1, cs4) });
  ok('9-19 횡보 → flat 상태', FL[0].state === 'flat', FL[0].state);
  const pDown = [];
  for (let i = 0; i < 40; i++){ const c = 100 - i; pDown.push(C(c + 1, c - 1, c)); }
  const AG = P({ entry:100, stop:80, t1:104, t2:110, side:'long', price:100, ctx:reachEtaCtx(pDown, cs4) });
  ok('9-20 역추세 → against 상태', AG[0].state === 'against', AG[0].state);
  let badP = '';
  [NaN, 0, 1e-9, 50, 1000, 1e6].forEach(tp => {
    ['long', 'short'].forEach(sd => {
      [NaN, 0, 1, 100, 5000].forEach(px => {
        posTargetEta({ entry:100, stop:sd === 'long' ? 98 : 102, t1:tp, t2:tp * 1.5,
          side:sd, price:px, ctx:ctx, now:NOW }).forEach(r => {
          if (isNum(r.hMin) && r.hMin < 0) badP += 'hMin<0 ';
          if (/NaN|Infinity/.test(String(r.text))) badP += 'text ';
        });
      });
    });
  });
  ok('9-21 어떤 조합에서도 음수·비유한 값 없음', badP === '', badP);

  /* ================= 10) 차트 1·2차 목표선 배지·행 (이슈 #69 재오픈) ================= */
  const T = (o) => {
    o = o || {};
    const pos = Object.assign({ entry:100, stop:98, t1:104, t2:110, side:'long' }, o);
    return chartEtaTargets(pos, { price:('price' in o) ? o.price : 100, ctx:ctx, now:NOW });
  };
  const LT2 = T({ price:100 });
  ok('10-1 롱 1·2차 두 행 · 역할·이름', LT2.length === 2 && LT2[0].role === 't1' && LT2[1].role === 't2' &&
     LT2[0].lab === '1차' && LT2[1].name === '2차 목표', LT2.map(r => r.role + '/' + r.lab).join(','));
  ok('10-2 두 행 모두 ok · 배지 «⏳ 약 2~7시간»', LT2[0].state === 'ok' && LT2[0].badge === '⏳ 약 2~7시간', LT2[0].badge);
  ok('10-3 ±12% 안이면 inRange (TP1 +4% · TP2 +10%)', LT2[0].inRange === true && LT2[1].inRange === true);
  ok('10-4 배지에 NaN·Infinity·undefined 없음', LT2.every(r => !/NaN|Infinity|undefined/.test(r.badge)), LT2[0].badge + ' ' + LT2[1].badge);

  /* 숏 */
  const SH2 = chartEtaTargets({ entry:100, stop:102, t1:96, t2:92, side:'short' }, { price:100, ctx:ctx, now:NOW });
  ok('10-5 숏 행도 범위 배지', SH2[0].state === 'ok' && SH2[1].state === 'ok' && /^⏳ .+시간/.test(SH2[0].badge), SH2[0].badge);

  /* half · 이미 도달 · 손절 이탈 */
  const TH = T({ price:104, half:true });
  ok('10-6 half — 1차 «✅ 1차 익절 완료», ETA 는 2차만', TH[0].badge === '✅ 1차 익절 완료' && /^⏳ /.test(TH[1].badge), TH[0].badge + ' / ' + TH[1].badge);
  const TD = T({ price:105 });
  ok('10-7 이미 지난 목표는 «✅ 도달» 뿐', TD[0].state === 'done' && TD[0].badge === '✅ 도달', TD[0].badge);
  const TS = T({ price:97.5 });
  ok('10-8 손절선 이탈은 «🚨 손절선 이탈» · ETA 없음', TS[0].badge === '🚨 손절선 이탈' && /^🚨/.test(TS[1].badge), TS[0].badge);

  /* 가설선과 같은 가격(dedupe) — 새 선 없이 배지만 */
  const THY = chartEtaTargets({ entry:100, stop:98, t1:104, t2:110, side:'long' },
    { price:100, ctx:ctx, now:NOW, hyps:[{ p:104, role:'t1' }, { p:110, role:'t2' }] });
  ok('10-9 가설선과 같은 가격이면 dup(선은 한 번만)', THY[0].dup === true && THY[1].dup === true);
  ok('10-10 dup 행도 배지는 그대로', THY[0].badge === '⏳ 약 2~7시간', THY[0].badge);
  const THY2 = chartEtaTargets({ entry:100, stop:98, t1:104, t2:110, side:'long' },
    { price:100, ctx:ctx, now:NOW, hyps:[{ p:104.02 }] });
  ok('10-11 상대 0.02% 차이도 같은 가격(dup)', THY2[0].dup === true && THY2[1].dup === false);
  const THY3 = chartEtaTargets({ entry:100, stop:98, t1:104, t2:110, side:'long' },
    { price:100, ctx:ctx, now:NOW, hyps:[{ p:104.05 }] });
  ok('10-12 상대 0.05% 차이는 다른 가격', THY3[1].dup === false && THY3[0].dup === false);
  /* 1차·2차가 같은 가격이면 한 줄만 */
  const TSK = T({ t1:104, t2:104 });
  ok('10-13 1·2차 같은 가격이면 2차는 skip', TSK[0].skip === false && TSK[1].skip === true);

  /* ±12% 밖 — 범위를 늘리지 않고 «화면 밖» 표시줄로 */
  const TF = T({ t1:120, t2:140 });
  ok('10-14 현재가 +12% 밖 목표는 inRange false', TF[0].inRange === false && TF[1].inRange === false);

  /* 계산 불가 · 방어 */
  const TN = T({ t1:NaN, t2:0 });
  ok('10-15 목표가 없음은 «— 목표 없음»', TN[0].badge === '— 목표 없음' && TN[1].badge === '— 목표 없음', TN[0].badge);
  const TC2 = chartEtaTargets({ entry:100, stop:98, t1:104, t2:110, side:'long' }, { price:100, ctx:undefined, cs1h:[], cs4h:[], now:NOW });
  ok('10-16 캔들 없음은 «— 캔들 부족»', TC2[0].state === 'na' && /캔들/.test(TC2[0].badge), TC2[0].badge);
  const TP2 = T({ price:NaN });
  ok('10-17 현재가 없음은 «— 현재가 없음»', TP2[0].state === 'na' && TP2[0].badge === '— 현재가 없음', TP2[0].badge);
  const TZ = chartEtaTargets({ entry:100, stop:98, t1:104, t2:110, side:'long' },
    { price:100, now:NOW, ctx:{ ok:true, atr1h:0, atr4h:0, fast:0, slow:0, flat:false, trend:0 } });
  ok('10-18 ATR 0 은 «— ATR 0» · 0 나누기 없음', TZ[0].badge === '— ATR 0', TZ[0].badge);
  /* 횡보 · 역추세 */
  const TFL = chartEtaTargets({ entry:100, stop:98, t1:104, t2:110, side:'long' }, { price:100, ctx:reachEtaCtx(pFlat1, cs4), now:NOW });
  ok('10-19 횡보는 «⏸ 횡보»', TFL[0].state === 'flat' && TFL[0].badge === '⏸ 횡보', TFL[0].badge);
  const TAG2 = chartEtaTargets({ entry:100, stop:80, t1:104, t2:110, side:'long' }, { price:100, ctx:reachEtaCtx(pDown, cs4), now:NOW });
  ok('10-20 역추세는 «⏸ 역방향»', TAG2[0].state === 'against' && TAG2[0].badge === '⏸ 역방향', TAG2[0].badge);

  /* 배지 문구 — 축약·생략·상태 */
  const longRow = { state:'ok', text:'약 100시간~7일+ 아주 긴 문구' };
  const lb = chartEtaBadge(longRow);
  ok('10-21 긴 문구는 «약» 을 빼고 15자 이내로', lb.length > 0 && lb.length <= 15 && lb.indexOf('약') < 0, lb);
  ok('10-22 자리가 아주 좁으면 배지 생략(빈 문자열)', chartEtaBadge(longRow, { max:6 }) === '', chartEtaBadge(longRow, { max:6 }));
  ok('10-23 «⏳ 약 8시간~1.2일»', chartEtaBadge({ state:'ok', text:'약 8시간~1.2일' }) === '⏳ 약 8시간~1.2일', chartEtaBadge({ state:'ok', text:'약 8시간~1.2일' }));
  ok('10-24 상태별 문구', chartEtaBadge({ state:'done' }) === '✅ 도달' && chartEtaBadge({ state:'stopped' }) === '🚨 손절선 이탈' &&
     chartEtaBadge({ state:'flat' }) === '⏸ 횡보' && chartEtaBadge({ state:'reverse' }) === '⏸ 방향 반대' && chartEtaBadge({ state:'tp1' }) === '✅ 1차 익절 완료');
  ok('10-25 빈 행은 빈 문자열', chartEtaBadge(null) === '' && chartEtaBadge(undefined) === '');
  let badC = '';
  [NaN, 0, 1, 100, 1e6].forEach(tp => {
    ['long', 'short'].forEach(sd => {
      [NaN, 0, 1, 100, 5000].forEach(px => {
        chartEtaTargets({ entry:100, stop:sd === 'long' ? 98 : 102, t1:tp, t2:tp * 1.5, side:sd, half:tp % 2 === 0 },
          { price:px, ctx:ctx, now:NOW }).forEach(r => {
            if (/NaN|Infinity|undefined/.test(String(r.badge))) badC += 'badge ';
            if (r.badge && r.badge.length > 15) badC += 'long ';
          });
      });
    });
  });
  ok('10-26 어떤 조합에서도 배지에 비유한 값·길이 초과 없음', badC === '', badC);

  /* 칸 표시(posEtaCellHtml) — 390px 이라 짧은 시간만, 시각은 title */
  const c1 = posEtaCellHtml(L[0]);
  ok('9-22 칸은 «🕒 약 2~7시간» 만 보이고 시각은 title', /^<span class="eta" title="[^"]*">🕒 약 2~7시간<\/span>$/.test(c1), c1);
  ok('9-23 title 에 예상 시각·추정 안내', /11\/\d\d \d\d:\d\d~/.test(c1) && /추정 · 참고용\(확정 예측 아님\)/.test(c1), c1.slice(0, 200));
  ok('9-24 이미 도달 칸은 ✅', posEtaCellHtml(D1[0]).indexOf('✅ 1차 목표 도달') > 0, posEtaCellHtml(D1[0]));
  ok('9-25 half 칸은 ✅ 1차 익절 완료 문구', posEtaCellHtml(H[0]).indexOf('✅ 1차 익절 완료 · 손절 본절 이동') > 0, posEtaCellHtml(H[0]));
  ok('9-26 손절 이탈 칸은 🚨', posEtaCellHtml(ST[0]).indexOf('🚨 손절선 이탈') > 0, posEtaCellHtml(ST[0]));
  ok('9-27 캔들 없음 칸은 «— 캔들 부족»', /— 캔들/.test(posEtaCellHtml(NC[0])), posEtaCellHtml(NC[0]));
  ok('9-28 칸 HTML 에 NaN·Infinity·undefined 없음',
     [c1, posEtaCellHtml(D1[0]), posEtaCellHtml(H[0]), posEtaCellHtml(ST[0]), posEtaCellHtml(NC[0]), posEtaCellHtml(NP[0]), posEtaCellHtml(FL[0]), posEtaCellHtml(AG[0])]
       .every(h => !/NaN|Infinity|undefined/.test(h)));

  /* ================= 11) 매매기록 카드 목표·도달 예상 (이슈 #73) ================= */
  const jrec = (o) => Object.assign({ id:'r1', sym:'BTCUSDT', entry:100, stop:98, t1:104, t2:110,
    side:'long', status:'open' }, o || {});
  /* 카드 한 장 — 종목별 캐시와 현재가를 직접 세팅(앱과 같은 경로) */
  const CARD = (e, px, cs1, cs4, mtfAt) => {
    const c = cacheFor(e.sym);
    c.mtf['1H'] = cs1 || []; c.mtf['4H'] = cs4 || []; c.mtfAt = mtfAt || 0;
    if (isNum(px)) __px[e.sym] = px; else delete __px[e.sym];
    return jEtaRowHtml(e);
  };
  const cl = CARD(jrec({ status:'closed', exitPrice:106, roe:30 }), 106, cs1, cs4);
  ok('11-1 종료 기록은 목표 줄 자체를 그리지 않는다', cl === '', cl);
  const lc = CARD(jrec({}), 100, cs1, cs4, NOW);
  ok('11-2 진행 중 롱 — 1·2차 두 칸', lc.indexOf('1차 목표') > 0 && lc.indexOf('2차 목표') > 0 && lc.indexOf('class="j-eta"') >= 0);
  ok('11-3 목표가가 카드에 숫자로 보임(104.0 · 110.0)', lc.indexOf('104.0') > 0 && lc.indexOf('110.0') > 0, lc.slice(0, 120));
  ok('11-4 TP1 범위 «🕒 약 2~7시간»', lc.indexOf('🕒 약 2~7시간') > 0, lc.slice(0, 220));
  ok('11-5 카드 하단 «추정 · 참고용(확정 예측 아님)»', lc.indexOf('j-eta-note') > 0 && lc.indexOf('추정 · 참고용(확정 예측 아님)') > 0);
  ok('11-6 카드 HTML 에 NaN·Infinity·undefined 없음', !/NaN|Infinity|undefined/.test(lc), lc.slice(0, 200));
  const sc = CARD(jrec({ side:'short', stop:102, t1:96, t2:92 }), 100, cs1, cs4);
  ok('11-7 숏 기록도 범위 표시', sc.indexOf('96.0') > 0 && sc.indexOf('🕒') > 0 && !/NaN|Infinity/.test(sc), sc.slice(0, 160));
  /* tp1Hit — 매매기록에는 half 필드가 없습니다 */
  const hc = CARD(jrec({ t1:103, tp1Hit:true }), 104, cs1, cs4);
  ok('11-8 tp1Hit → 1차 칸 «✅ 1차 익절 완료»', hc.indexOf('✅ 1차 익절 완료') > 0, hc.slice(0, 200));
  ok('11-9 tp1Hit 뒤 ETA 는 2차 하나', hc.split('🕒 약').length - 1 === 1, hc.split('🕒 약').length - 1);
  const dc = CARD(jrec({}), 105, cs1, cs4);
  ok('11-10 이미 지난 1차는 «✅ 1차 목표 도달»', dc.indexOf('✅ 1차 목표 도달') > 0, dc.slice(0, 200));
  const stc = CARD(jrec({}), 97, cs1, cs4);
  ok('11-11 손절선 아래는 «🚨 손절선 이탈»', stc.indexOf('🚨 손절선 이탈') > 0 && stc.indexOf('🕒 약') < 0, stc.slice(0, 200));
  const nc = CARD(jrec({}), 100, [], []);
  ok('11-12 캔들 없으면 «— 캔들 부족» · 계산 없음', nc.indexOf('— 캔들 부족') > 0 && nc.indexOf('🕒 약') < 0, nc.slice(0, 200));
  const npx = CARD(jrec({}), NaN, cs1, cs4);
  ok('11-13 현재가 없으면 «— 현재가 없음»', npx.indexOf('— 현재가 없음') > 0, npx.slice(0, 200));
  const ntgt = CARD(jrec({ t1:NaN, t2:0 }), 100, cs1, cs4);
  ok('11-14 목표가 없는 기록은 «— 목표 없음»', ntgt.indexOf('— 목표 없음') > 0 && !/NaN/.test(ntgt), ntgt.slice(0, 200));

  /* 캐시 — 15초 재렌더에서 다시 계산하지 않습니다 */
  let __ptCalls = 0;
  const __pt0 = posTargetEta;
  globalThis.posTargetEta = function(o){ __ptCalls++; return __pt0(o); };
  CARD(jrec({ id:'memo1' }), 100, cs1, cs4, NOW);
  CARD(jrec({ id:'memo1' }), 100, cs1, cs4, NOW);
  ok('11-15 같은 캔들·현재가면 두 번째 그리기는 계산 0회(총 1회)', __ptCalls === 1, __ptCalls);
  CARD(jrec({ id:'memo1' }), 101, cs1, cs4, NOW);
  ok('11-16 현재가가 바뀌면 다시 계산', __ptCalls === 2, __ptCalls);
  CARD(jrec({ id:'memo2' }), 101, cs1, cs4, NOW);
  ok('11-17 다른 기록은 따로 계산', __ptCalls === 3, __ptCalls);
  globalThis.posTargetEta = __pt0;

  CARD(jrec({ id:'r1' }), 100, cs1, cs4, NOW);   /* 이후 섹션에 영향 없게 원상복구 */

  /* ================= 12) 복기 차트 목표 도달 예상 (이슈 #73) ================= */
  const RROWS = (e, px, cs1, cs4) => {
    const c = cacheFor(e.sym);
    c.mtf['1H'] = cs1 || []; c.mtf['4H'] = cs4 || []; c.mtfAt = NOW;
    if (isNum(px)) __px[e.sym] = px; else delete __px[e.sym];
    rpl.etaMemo = null; rpl.candles = [];
    return rplEtaRows(e);
  };
  const rClosed = RROWS(jrec({ status:'closed' }), 106, cs1, cs4);
  ok('12-1 종료 기록은 ETA 행 없음(선·마커만)', Array.isArray(rClosed) && rClosed.length === 0, JSON.stringify(rClosed));
  const rOpen = RROWS(jrec({ id:'rpl1' }), 100, cs1, cs4);
  ok('12-2 진행 기록은 1·2차 두 행', rOpen.length === 2 && rOpen[0].key === 't1' && rOpen[1].key === 't2');
  ok('12-3 두 행 모두 ok · «약 2~7시간»', rOpen[0].state === 'ok' && rOpen[0].text === '약 2~7시간', rOpen[0].text);
  ok('12-4 예상 시각 범위가 함께 나옴', /^약 \d\d\/\d\d \d\d:\d\d~/.test(rOpen[0].win), rOpen[0].win);
  /* rpl 캔들은 매매 구간만이라 ATR 로 쓰면 틀립니다 — mtf 캔들만 쓰는지 */
  rpl.candles = flatCs(6, 300, 1, 100);
  const rAgain = rplEtaRows(jrec({ id:'rpl1' }), 100);
  ok('12-5 rpl 캔들이 아니라 종목 캔들(ATR)을 쓴다', Math.abs(rAgain[0].hMin - 2) < 1e-9, rAgain[0].hMin);
  /* 캐시 */
  let __pt2 = 0;
  const __ptB = posTargetEta;
  globalThis.posTargetEta = function(o){ __pt2++; return __ptB(o); };
  rpl.etaMemo = null; rpl.candles = [];
  rplEtaRows(jrec({ id:'rpl1' }), 100); rplEtaRows(jrec({ id:'rpl1' }), 100);
  ok('12-6 같은 조건 재그리기는 계산 0회(rpl.etaMemo)', __pt2 === 1, __pt2);
  rpl.bar = '4H'; rplEtaRows(jrec({ id:'rpl1' }), 100);
  ok('12-7 봉 주기가 바뀌면 다시 계산', __pt2 === 2, __pt2);
  rpl.bar = '1H';
  globalThis.posTargetEta = __ptB;

  /* 상태별 — rplEtaRows 는 현재가를 livePriceOf 로 읽습니다 */
  rpl.etaMemo = null; rpl.candles = []; __px['BTCUSDT'] = 104;
  const rHalf = rplEtaRows(jrec({ id:'r1', t1:103, tp1Hit:true }));
  ok('12-8 tp1Hit → 1차 «tp1» · 2차만 ETA', rHalf[0].state === 'tp1' && rHalf[1].state === 'ok', rHalf[0].state);
  rpl.etaMemo = null; rpl.candles = []; __px['BTCUSDT'] = 105;
  const rDone = rplEtaRows(jrec({ id:'r1' }));
  ok('12-9 이미 지난 목표는 done', rDone[0].state === 'done', rDone[0].state);
  rpl.etaMemo = null; rpl.candles = []; __px['BTCUSDT'] = 97;
  const rSt = rplEtaRows(jrec({ id:'r1' }));
  ok('12-10 손절선 아래는 stopped', rSt[0].state === 'stopped', rSt[0].state);
  rpl.etaMemo = null; rpl.candles = []; __px['BTCUSDT'] = 100;
  const rNa = rplEtaRows(jrec({ id:'r1' }));
  ok('12-11a 정상 캔들이면 na 아님', rNa[0].state === 'ok', rNa[0].state);
  cacheFor('BTCUSDT').mtf['1H'] = []; cacheFor('BTCUSDT').mtf['4H'] = [];
  rpl.etaMemo = null;
  const rNoCs = rplEtaRows(jrec({ id:'r1' }));
  ok('12-11 캔들 없으면 na(«캔들 부족»)', rNoCs[0].state === 'na' && /캔들/.test(rNoCs[0].short), rNoCs[0].short);

  /* 섬머리 배지 */
  const c2 = cacheFor('BTCUSDT'); c2.mtf['1H'] = cs1; c2.mtf['4H'] = cs4; c2.mtfAt = NOW;
  __px['BTCUSDT'] = 100; rpl.etaMemo = null; rpl.candles = [];
  const bHtml = rplEtaBadgesHtml(jrec({ id:'r1' }));
  ok('12-12 배지 두 개 — «🕒 1차 약 2~7시간»', bHtml.indexOf('🕒 1차 약 2~7시간') > 0, bHtml.slice(0, 200));
  ok('12-13 2차 배지도 함께', bHtml.indexOf('🕒 2차') > 0);
  ok('12-14 title 에 예상 시각·«추정 · 참고용»', /title="[^"]*\d\d\/\d\d \d\d:\d\d~[^"]*추정 · 참고용\(확정 예측 아님\)/.test(bHtml), bHtml.slice(0, 260));
  ok('12-15 배지 HTML 에 NaN·Infinity·undefined 없음', !/NaN|Infinity|undefined/.test(bHtml), bHtml.slice(0, 200));
  rpl.etaMemo = null; rpl.candles = []; __px['BTCUSDT'] = 105;
  const bDone = rplEtaBadgesHtml(jrec({ id:'r1' }));
  ok('12-16 도달 배지 «✅ 1차 도달»', bDone.indexOf('✅ 1차 도달') > 0, bDone.slice(0, 120));
  __px['BTCUSDT'] = 97; rpl.etaMemo = null;
  const bSt = rplEtaBadgesHtml(jrec({ id:'r1' }));
  ok('12-17 손절 이탈 배지 «🚨 1차 손절선 이탈»', bSt.indexOf('🚨 1차 손절선 이탈') > 0, bSt.slice(0, 160));
  cacheFor('BTCUSDT').mtf['1H'] = []; cacheFor('BTCUSDT').mtf['4H'] = [];
  __px['BTCUSDT'] = 100; rpl.etaMemo = null;
  const bNa = rplEtaBadgesHtml(jrec({ id:'r1' }));
  ok('12-18 캔들 없음 배지 «— 1차 캔들 부족»', bNa.indexOf('— 1차 캔들 부족') > 0 && !/NaN|Infinity/.test(bNa), bNa.slice(0, 160));
  ok('12-19 종료 기록 배지는 빈 문자열', rplEtaBadgesHtml(jrec({ status:'closed' })) === '');
  c2.mtf['1H'] = cs1; c2.mtf['4H'] = cs4; __px['BTCUSDT'] = 100; rpl.etaMemo = null;

  return out;
};
"""

ctx = quickjs.Context()
ctx.set_memory_limit(400 * 1024 * 1024)
ctx.eval(PRELUDE)
ctx.eval(ATR_MOD)
ctx.eval(ETA_MOD)
ctx.eval(JETA)
ctx.eval(RPLETA)
ctx.eval(DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
fails = [r for r in res if not r['pass']]
for r in res:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print()
print('%d/%d passed' % (len(res) - len(fails), len(res)))
sys.exit(1 if fails else 0)
