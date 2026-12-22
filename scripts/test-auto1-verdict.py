#!/usr/bin/env python3
"""자동 1 판정 — ③ 확인봉 방향 일치 · ② 라인 외부 레벨 한정 테스트 (2026-11-29 · 이슈 #37)
   실행: python3 scripts/test-auto1-verdict.py

   · 요청(성훈님, 2026-11-29): 자동 1이 계속 3/3(타점 도달)으로 뜨는 문제
     ① ③ 확인봉 — SOL·XRP 롱인데 직전 1H 확정봉(18:00 음봉·윗꼬리)이 confOk 를 통과
     ② ② 라인 — 외부 4H 레벨(extRef)이 없어도 자체 모노웨이브 되돌림(ownRef)만으로 통과
   · 확인하는 것
     1) candleShape 꼬리 경계 — wickOk(꼬리 ≥ 몸통, 꼬리 ≥ 범위 15%) 그대로 쓰는지
     2) 롱 — 양봉·아래꼬리 인정 / 윗꼬리 음봉·위꼬리 우세·꼬리 미달 제외
     3) 숏 — 음봉·윗꼬리 인정 / 아래꼬리 양봉·아래꼬리 우세·꼬리 미달 제외
     4) auto1Verdict ③ — 위 버그 재현(롱 + 음봉·윗꼬리 → 2/3 대기), 다이버전스 경로는 그대로,
        진행 중 봉은 확인봉으로 세지 않음
     5) auto1Verdict ② — ownRef 만 가까우면 라인 ✗, extRef(4H 레그·스윙선)만 ✓,
        ±1.2% 경계, 78.6% 초과 약한 자리는 extRef 여도 ✗
     6) 회귀 — 무효/손절/1차 목표/±1.0% 구간/손익비 게이트와 3/3 «타점 도달» 조건
     7) 구조 — index.html 에 옛 ownRef 허용 식·«자체 되돌림 근거» 문구가 남지 않았고,
        scripts/ntfy_alert.py 에는 이 3중 점검 로직이 없음(알림은 진입가 근접 기준 그대로)
"""
import sys, json, quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


SHAPE_MOD = block('function candleShape(c){', 'function entryTiming(', 'candleShape')
A1_MOD = block('const AUTO1_TOL = ENTRY_HIT_TOL;', '/* 자동 1 판정 카드 그리기', '자동 1 판정')
# 진입 구간(채널) 도우미 — 2026-12-22. 자동 1 판정도 entryZoneOf·entryGapPct 를 씁니다 (h.zone 이 없으면 예전과 같음)
ZONE_FN = block('/* ── 진입 구간(채널) — 2026-12-22', '/* 같은 방향 가설 중', '진입 구간 도우미')

# 계약(구조) 확인 — 고친 자리가 실제로 그 자리에 있는지
assert 'function auto1ConfirmCandle(shp, side){' in A1_MOD, '확인봉 방향 일치 함수가 없습니다'
assert 'const confOk = auto1ConfirmCandle(shp, side);' in A1_MOD, 'confOk 가 새 함수를 쓰지 않습니다'
assert 'const lineRef = (extRef && dist(extRef) <= AUTO1_LINE_TOL && !weak) ? extRef : null;' in A1_MOD, \
    '② 라인이 외부 레벨(extRef)로 한정되지 않았습니다'
assert '(ownRef && dist(ownRef) <= AUTO1_LINE_TOL && !weak) ? ownRef' not in HTML, \
    'ownRef 허용 식이 아직 남아 있습니다'
assert '자체 되돌림 근거' not in HTML, '«자체 되돌림 근거» 문구가 UI 에 남아 있습니다'
assert 'v.lineRef || v.extRef || v.ownRef' not in HTML, '② 라인 그림이 아직 ownRef 를 후보로 그립니다'

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
const ENTRY_HIT_TOL = 0.2;    /* 이슈 #108 — 진입가 도달 폭 (index.html entryGate와 같은 값 · 2026-12-22 0.35→0.2) */
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function clamp(v, a, b){ return Math.max(a, Math.min(b, v)); }
function fmtPx(n){ return isNum(n) ? (Math.round(n * 100) / 100).toFixed(2) : '—'; }
function fmtPct(v){ return isNum(v) ? (v > 0 ? '+' : '') + (+v).toFixed(2) + '%' : '—'; }
function kst(t){ return '11/29 18:00'; }
const state = { sym: 'SOLUSDT', ana: null, mtf: { '1H': [], '4H': [] } };
let __price = 0;
function currentPrice(){ return __price; }
let __auto = null;
function autoHypotheses(){ return __auto; }
let __levels = [];
function levelsFor(){ return __levels; }
function divergence(){ return null; }
function rsiSeries(a){ return (a || []).map(() => 50); }
"""

DRIVER = r"""
globalThis.__run = function(){
  const out = [];
  const ok = (name, cond, extra) => out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });

  /* ---------------- 도우미 ---------------- */
  function C(o, h, l, c, opt){
    return Object.assign({ o:o, h:h, l:l, c:c, conf:true, t:1764400000000 }, opt || {});
  }
  /* 롱: m1 상승(100→110) → 0.5=105 · 0.618=103.82 · 0.786=102.14
     숏: m1 하락(120→100) → 0.5=105 · 0.618=106.18 · 0.786=107.86 */
  const ENTRY = { long:103.82, short:106.18 };
  function mk(side, opt){
    opt = opt || {};
    const long = side === 'long';
    const m1 = long ? { id:'w3', dir:1, len:10, startPrice:100, endPrice:110, bars:5 }
                    : { id:'w3', dir:-1, len:10, startPrice:120, endPrice:100, bars:5 };
    const entry = opt.entry != null ? opt.entry : ENTRY[side];
    const h = { id:'a1', side:side, kind:side, entry:entry,
      stop: opt.stop != null ? opt.stop : (long ? 99 : 112),
      t1: long ? 110 : 100, t2: long ? 120 : 88, r:0.618,
      weak: !!opt.weak, voided: !!opt.voided,
      tags: opt.weak ? [{ t:'되돌림 78.6% 초과 — 재개 근거 약함', cls:'warn' }] : [],
      title:'자동 1 · 추세 재개', why:'' };
    __auto = { ok:true, list:[h], m1:m1, atr:1, waves:[{}, {}, {}], at:0 };
    __price = opt.price != null ? opt.price : entry;
    __levels = opt.levels || [];
    return h;
  }
  function ana(cs1, div, leg4){
    const a = { sym:'SOLUSDT', tfs:{ '1Dutc':{ trend:'up' }, '4H':{ trend:'up' },
                                    '1H':{ cs:cs1 || [], div: div || null } } };
    if (leg4) a.leg4 = { level: leg4 };
    return a;
  }
  const run = (h, a) => auto1Verdict({ sym:'SOLUSDT' }, a);

  /* 확인봉 모양 — 이슈에 나온 그 봉: 18:00 음봉·윗꼬리(아래꼬리도 살짝 길다) */
  const BEAR_UPPER = C(100, 101, 99.5, 99.8);          /* body .2 · upper 1.0 · lower .3 → 음봉·윗꼬리 */
  const BULL_LOWER = C(100, 100.3, 99.5, 100.2);        /* body .2 · upper .1 · lower .5 → 양봉·아래꼬리 */
  const BEAR_LOWER = C(100.2, 100.3, 99, 100);         /* body .2 · upper .1 · lower 1.0 → 음봉·아래꼬리 */
  const BULL_UPPER = C(99.5, 101, 99.4, 100);          /* body .5 · upper 1.0 · lower .1 → 양봉·윗꼬리 */
  const BULL_BODY  = C(99, 100.4, 98.9, 100);          /* 양봉 몸통 우세 */
  const BEAR_BODY  = C(100, 100.1, 98.6, 99);          /* 음봉 몸통 우세 */
  const DOJI_LOWER = C(100, 100.1, 99, 100);           /* 도지 · 아래꼬리 1.0 */
  const DOJI_UPPER = C(100, 101, 99.9, 100);           /* 도지 · 윗꼬리 1.0 */
  const DOJI_EVEN  = C(100, 100.6, 99.4, 100);         /* 도지 · 양쪽 꼬리 0.6 씩 */
  const DOJI_UPTOP = C(100, 100.8, 99.6, 100);         /* 도지 · 위꼬리 .8 > 아래꼬리 .4 */
  const DOJI_LOWTOP= C(100, 100.4, 99.2, 100);         /* 도지 · 아래꼬리 .8 > 위꼬리 .4 */

  /* ================= 1) candleShape — 꼬리 경계 (기존 계산 그대로 쓰는지) ================= */
  const s1 = candleShape(BEAR_UPPER);
  ok('1-1 음봉·윗꼬리 모양 그대로', s1.bear && s1.longUpper && s1.longLower && s1.text === '음봉·윗꼬리', s1.text);
  ok('1-2 양봉·아래꼬리 모양 그대로', candleShape(BULL_LOWER).text === '양봉·아래꼬리', candleShape(BULL_LOWER).text);
  ok('1-3 음봉·아래꼬리 모양 그대로', candleShape(BEAR_LOWER).text === '음봉·아래꼬리', candleShape(BEAR_LOWER).text);
  /* 꼬리 정확히 범위의 15% — wickOk 통과, 14% 는 미달 */
  ok('1-4 꼬리 = 범위 15% 는 꼬리로 인정',
     candleShape(C(100.15, 101, 100, 100.25)).longLower === true);
  ok('1-5 꼬리 = 범위 14% 는 꼬리 아님',
     candleShape(C(100.14, 101, 100, 100.25)).longLower === false);
  ok('1-6 꼬리가 몸통보다 짧으면 꼬리 아님',
     candleShape(C(100.3, 101.4, 100.0, 101.3)).longLower === false);   /* body 1.0 · lower .3 */
  const s6 = candleShape(C(99.6, 99.6, 99.0, 99.6));                    /* 윗꼬리 0 (고가=시가=종가) */
  ok('1-7 윗꼬리 0 은 윗꼬리 아님', s6.longUpper === false && s6.longLower === true, s6.text);
  /* 숫자 경계: wickOk 는 꼬리 ≥ 몸통 AND 꼬리 ≥ 범위*0.15 */
  const edge = candleShape(C(100.3, 101.0, 100.0, 100.35));           /* body .05 · lower .3 · range 1.0 */
  ok('1-8 몸통보다 긴 꼬리(15% 이상) 인정', edge.longLower === true);

  /* ================= 2) 롱 확인봉 ================= */
  ok('2-1 롱 · 양봉 → 인정', auto1ConfirmCandle(candleShape(BULL_BODY), 'long') === true);
  ok('2-2 롱 · 양봉·아래꼬리 → 인정', auto1ConfirmCandle(candleShape(BULL_LOWER), 'long') === true);
  ok('2-3 롱 · 음봉·아래꼬리 → 인정', auto1ConfirmCandle(candleShape(BEAR_LOWER), 'long') === true);
  ok('2-4 롱 · 도지·아래꼬리 → 인정', auto1ConfirmCandle(candleShape(DOJI_LOWER), 'long') === true);
  ok('2-5 롱 · 음봉·윗꼬리(이슈 버그 봉) → 불인정', auto1ConfirmCandle(candleShape(BEAR_UPPER), 'long') === false);
  ok('2-6 롱 · 양봉·윗꼬리 → 양봉이라 인정', auto1ConfirmCandle(candleShape(BULL_UPPER), 'long') === true);
  ok('2-7 롱 · 양쪽 꼬리 같은 도지 → 인정(경계)',
     auto1ConfirmCandle(candleShape(DOJI_EVEN), 'long') === true);
  ok('2-8 롱 · 위꼬리가 더 긴 도지 → 불인정',
     auto1ConfirmCandle(candleShape(DOJI_UPTOP), 'long') === false);
  ok('2-9 롱 · 아래꼬리가 더 긴 도지 → 인정',
     auto1ConfirmCandle(candleShape(DOJI_LOWTOP), 'long') === true);
  ok('2-10 롱 · 음봉 몸통(꼬리 없음) → 불인정', auto1ConfirmCandle(candleShape(BEAR_BODY), 'long') === false);
  ok('2-11 롱 · 봉 없음 → 불인정', auto1ConfirmCandle(null, 'long') === false);

  /* ================= 3) 숏 확인봉 ================= */
  ok('3-1 숏 · 음봉 → 인정', auto1ConfirmCandle(candleShape(BEAR_BODY), 'short') === true);
  ok('3-2 숏 · 음봉·윗꼬리 → 인정', auto1ConfirmCandle(candleShape(BEAR_UPPER), 'short') === true);
  ok('3-3 숏 · 도지·윗꼬리 → 인정', auto1ConfirmCandle(candleShape(DOJI_UPPER), 'short') === true);
  ok('3-4 숏 · 양봉·아래꼬리(대칭 버그 봉) → 불인정', auto1ConfirmCandle(candleShape(BULL_LOWER), 'short') === false);
  ok('3-5 숏 · 양봉·윗꼬리 → 윗꼬리라 인정', auto1ConfirmCandle(candleShape(BULL_UPPER), 'short') === true);
  ok('3-6 숏 · 양봉 몸통(꼬리 없음) → 불인정', auto1ConfirmCandle(candleShape(BULL_BODY), 'short') === false);
  ok('3-7 숏 · 아래꼬리가 더 긴 도지 → 불인정',
     auto1ConfirmCandle(candleShape(DOJI_LOWTOP), 'short') === false);
  ok('3-8 숏 · 위꼬리가 더 긴 도지 → 인정',
     auto1ConfirmCandle(candleShape(DOJI_UPTOP), 'short') === true);
  ok('3-9 숏 · 양쪽 꼬리 같은 도지 → 인정(경계)',
     auto1ConfirmCandle(candleShape(DOJI_EVEN), 'short') === true);
  ok('3-10 방향별 판정이 서로 다름 — 같은 음봉·윗꼬리 봉',
     auto1ConfirmCandle(candleShape(BEAR_UPPER), 'long') === false &&
     auto1ConfirmCandle(candleShape(BEAR_UPPER), 'short') === true);

  /* ================= 4) auto1Verdict ③ — 이슈 재현과 경로 ================= */
  const near = entry => [{ p: entry * 1.002, label:'4H 지지선' }];
  /* 4-1 버그 재현: 롱 + 음봉·윗꼬리 + 라인·자리 충족 → 2/3 대기(예전엔 3/3 타점 도달) */
  let h = mk('long', { levels: near(103.82) });
  let v = run(h, ana([BEAR_UPPER, C(100, 100.2, 99.8, 100.1, { conf:false })]));
  ok('4-1 롱 + 음봉·윗꼬리 → 확인봉 불인정', v.confOk === false);
  ok('4-2 그래서 근거 2/3 «대기» (예전 버그: 3/3)', v.n === 2 && v.label === '대기' && v.reason === 'two', v.title);
  ok('4-3 ③ 문구가 전환 신호 미확인으로', /전환 신호 미확인/.test(v.checks[2].text), v.checks[2].text);
  ok('4-4 예전 식이면 통과했을 봉임을 확인(회귀 가드)',
     candleShape(BEAR_UPPER).bull === false && candleShape(BEAR_UPPER).longLower === true &&
     candleShape(BEAR_UPPER).longUpper === true);
  /* 4-5 같은 자리에서 양봉 확정봉이면 3/3 타점 도달 */
  h = mk('long', { levels: near(103.82) });
  v = run(h, ana([BULL_BODY]));
  ok('4-5 롱 + 양봉 → 3/3 타점 도달', v.confOk === true && v.n === 3 && v.reason === 'hit', v.title);
  /* 4-6 진행 중(conf:false) 봉은 확인봉으로 세지 않음 */
  h = mk('long', { levels: near(103.82) });
  v = run(h, ana([BEAR_UPPER, C(99, 101, 98.8, 100.5, { conf:false })]));
  ok('4-6 진행 중 봉은 ③ 에 안 씀', v.confOk === false && v.last1 && v.last1.conf === true);
  /* 4-7 확정봉 자체가 없으면 ③ ✗ */
  h = mk('long', { levels: near(103.82) });
  v = run(h, ana([C(99, 101, 98.8, 100.5, { conf:false })]));
  ok('4-7 확정봉 없음 → ③ ✗', v.confOk === false && v.last1 === null);
  /* 4-8 1H 상승 다이버전스는 확인봉과 별개 경로 — 음봉·윗꼬리여도 ③ 충족 */
  h = mk('long', { levels: near(103.82) });
  v = run(h, ana([BEAR_UPPER], { bull:true, bear:false }));
  ok('4-8 다이버전스 경로는 그대로 ③ 충족', v.divOk === true && v.n === 3 && v.reason === 'hit');
  /* 4-9 숏 대칭 — 양봉·아래꼬리 확정봉은 불인정 */
  h = mk('short', { levels: near(106.18) });
  v = run(h, ana([BULL_LOWER]));
  ok('4-9 숏 + 양봉·아래꼬리 → 확인봉 불인정', v.confOk === false && v.n === 2 && v.reason === 'two', v.title);
  /* 4-10 숏 + 음봉이면 3/3 */
  h = mk('short', { levels: near(106.18) });
  v = run(h, ana([BEAR_BODY]));
  ok('4-10 숏 + 음봉 → 3/3 타점 도달', v.confOk === true && v.n === 3 && v.reason === 'hit', v.title);

  /* ================= 5) auto1Verdict ② — 외부 4H 레벨 한정 ================= */
  /* 5-1 외부 레벨이 멀고 자체 모노웨이브 0.618 에 딱 붙은 진입가 → 라인 ✗ */
  h = mk('long', { levels: [] });            /* extRef = m1 끝 110(5.95%)·시작 100(3.68%) 뿐 */
  v = run(h, ana([BULL_BODY]));
  ok('5-1 ownRef(0.618)만 맞으면 라인 ✗', v.checks[1].ok === false && v.lineRef === null);
  ok('5-2 그래서 3/3 이 아니라 2/3', v.n === 2 && v.reason === 'two', v.title);
  ok('5-3 ownRef 거리는 알려 주되 근거로는 안 센다',
     v.ownRef && Math.abs((103.82 - v.ownRef.p) / v.ownRef.p * 100) < 0.01 &&
     /자체 모노웨이브 되돌림/.test(v.checks[1].text) && /근거로 세지 않음/.test(v.checks[1].text),
     v.checks[1].text);
  ok('5-4 문구에 «자체 되돌림 근거» 없음', !/자체 되돌림 근거/.test(v.checks[1].text), v.checks[1].text);
  /* 5-5 외부 4H 스윙선이 ±1.2% 안 → 라인 ✓ */
  h = mk('long', { levels: near(103.82) });
  v = run(h, ana([BEAR_UPPER]));
  ok('5-5 외부 4H 레벨이 가까우면 라인 ✓', v.checks[1].ok === true && v.lineRef && v.lineRef.own !== true);
  ok('5-6 라인 문구가 4H 구조 라인 일치', /4H 구조 라인 일치/.test(v.checks[1].text), v.checks[1].text);
  /* 5-7 4H 현재 레그 되돌림(외부)도 인정 */
  h = mk('long', { levels: [] });
  v = run(h, ana([BEAR_UPPER], null, () => 104.0));
  ok('5-7 4H 현재 레그 레벨도 외부 레벨로 인정',
     v.checks[1].ok === true && /4H 현재 레그/.test(v.lineRef.label), v.lineRef && v.lineRef.label);
  /* 5-8 ±1.2% 경계 — 1.18% 안 / 1.35% 밖 */
  h = mk('long', { levels: [{ p: 103.82 / 1.0118, label:'4H 지지선' }] });
  v = run(h, ana([BULL_BODY]));
  const inTol = v.checks[1].ok;
  h = mk('long', { levels: [{ p: 103.82 / 1.0135, label:'4H 지지선' }] });
  v = run(h, ana([BULL_BODY]));
  ok('5-8 ±1.2% 경계 — 1.18% 인정 / 1.35% 불인정', inTol === true && v.checks[1].ok === false);
  /* 5-9 78.6% 넘어선 약한 자리는 외부 레벨이 맞아도 ✗ */
  h = mk('long', { levels: near(103.82), weak: true });
  v = run(h, ana([BULL_BODY]));
  ok('5-9 weak(78.6% 초과)는 외부 레벨도 안 셈', v.checks[1].ok === false && /78.6%/.test(v.checks[1].text));
  /* 5-10 숏 대칭 — ownRef 만 맞으면 ✗ */
  h = mk('short', { levels: [] });
  v = run(h, ana([BEAR_BODY]));
  ok('5-10 숏도 ownRef 만으로는 라인 ✗', v.checks[1].ok === false && v.n === 2, v.checks[1].text);
  /* 5-11 lineRef 는 언제나 외부(own 아님) */
  h = mk('long', { levels: near(103.82) });
  v = run(h, ana([BULL_BODY]));
  ok('5-11 lineRef.own 은 항상 false', !!v.lineRef && !v.lineRef.own && v.lineOk !== false);

  /* ================= 6) 회귀 — 안전장치·게이트 ================= */
  h = mk('long', { levels: near(103.82), voided: true });
  v = run(h, ana([BULL_BODY]));
  ok('6-1 파동 무효 → 무효(3/3 아님)', v.reason === 'void' && v.label === '무효');
  h = mk('long', { levels: near(103.82), stop: 104 });        /* 현재가 ≤ 손절 */
  v = run(h, ana([BULL_BODY]));
  ok('6-2 손절선 이탈 → 무효', v.reason === 'stop');
  h = mk('long', { levels: near(103.82), price: 112 });        /* 1차 목표 110 통과 */
  v = run(h, ana([BULL_BODY]));
  ok('6-3 1차 목표 통과 → 만료', v.reason === 'past');
  h = mk('long', { levels: near(103.82), price: 90 });         /* 손절 아래 → 무효(stop) */
  v = run(h, ana([BULL_BODY]));
  ok('6-4 손절 아래 가격은 무효', v.reason === 'stop');
  h = mk('long', { levels: near(103.82), price: 105.6 });      /* 진입가 +1.7% — 구간 밖 */
  v = run(h, ana([BULL_BODY]));
  ok('6-5 구간 밖이면 자리 ✗ → 2/3 대기(자리 필요)', v.n === 2 && v.reason === 'two' && v.checks[0].ok === false, v.title);
  const h6 = mk('long', { levels: near(103.82) });
  h6.t2 = 106.5;                                              /* 현재가 기준 2차 손익비 < 3 */
  v = run(h6, ana([BULL_BODY]));
  ok('6-6 손익비 3:1 미달이면 «손익비 미달»', v.reason === 'rr' && v.label === '손익비 미달', v.rrN2);
  h = mk('long', { levels: near(103.82) });
  v = run(h, ana([]));
  ok('6-7 1H 봉이 없어도 계산은 안 깨짐', v.ok === true && v.n === 2);
  __auto = { ok:false, why:'4H 캔들 부족' };
  v = run(null, ana([]));
  ok('6-8 4H 부족이면 ok:false + 이유', v.ok === false && /4H/.test(v.why), v.why);

  /* ================= 7) 목표가까지 예상 수익률 pctE1·pctE2 — 종목 칩 «예상 +x%» 와 같은 기준 ================= */
  /* 진입가 대비 가격 변동률(레버리지 미반영) — 방향에 따라 부호가 뒤집힙니다 */
  h = mk('long', { levels: near(103.82) });
  v = run(h, ana([BULL_BODY]));
  ok('7-1 롱 pctE1 = (1차−진입)/진입', v.ok && Math.abs(v.pctE1 - (110 - 103.82) / 103.82 * 100) < 1e-9, v.pctE1);
  ok('7-2 롱 pctE2 = (2차−진입)/진입', v.ok && Math.abs(v.pctE2 - (120 - 103.82) / 103.82 * 100) < 1e-9, v.pctE2);
  h = mk('short', { levels: near(106.18) });
  v = run(h, ana([BEAR_BODY]));
  ok('7-3 숏 pctE1 = (진입−1차)/진입 (양수)', v.ok && Math.abs(v.pctE1 - (106.18 - 100) / 106.18 * 100) < 1e-9, v.pctE1);
  ok('7-4 숏 pctE2 = (진입−2차)/진입 (양수)', v.ok && Math.abs(v.pctE2 - (106.18 - 88) / 106.18 * 100) < 1e-9, v.pctE2);
  /* 손익비와 같은 진입가·목표가에서 나온 값 — 손절폭이 같으므로 pct/rr = 손절폭% */
  ok('7-5 손익비와 같은 손절폭으로 계산(pctE1/rrE1 = 손절폭%)',
     Math.abs(v.pctE1 / v.rrE1 - Math.abs(106.18 - 112) / 106.18 * 100) < 1e-9, v.pctE1 / v.rrE1);
  h = mk('long', { levels: near(103.82) });
  h.t2 = 90;                                                 /* 목표가가 진입가 아래(잘못된 값) */
  __auto = { ok:true, list:[h], m1:{ id:'w3', dir:1, len:10, startPrice:100, endPrice:110, bars:5 }, atr:1, waves:[{}, {}, {}], at:0 };
  v = run(h, ana([BULL_BODY]));
  ok('7-6 목표가가 반대쪽이면 pctE2 음수(화면에서 숨김)', v.ok && !(v.pctE2 > 0), v.pctE2);

  /* ================= 8) 진입 구간(채널) — 2026-12-22 · h.zone 이 있으면 «구간 안 = 도달», 손익비는 불리한 끝 ================= */
  h = mk('long', { levels: near(103.82), price: 103.7 });
  h.zone = [103.6, 104.04];
  v = run(h, ana([BULL_BODY]));
  ok('8-1 롱 구간 안(103.70) → ① 자리 ✓ · 3/3 타점 · 문구 «진입 구간 … 안»',
     v.inZone && v.checks[0].ok && v.reason === 'hit' && v.zone && /진입 구간 103\.60~104\.04 안/.test(v.checks[0].text), v.checks[0].text);
  h = mk('long', { levels: near(103.82), price: 103.95 });
  h.zone = [103.75, 103.90];
  v = run(h, ana([BULL_BODY]));
  ok('8-2 구간 위 0.05%(진입가 +0.13% — 예전 ±0.2% 면 도달) → ① 자리 ✗ · 2/3 대기',
     !v.inZone && !v.checks[0].ok && v.reason === 'two'
     && /진입 구간 103\.75~103\.90까지 0\.05% 남음 \(구간 밖\)/.test(v.checks[0].text), v.checks[0].text);
  delete h.zone;
  v = run(h, ana([BULL_BODY]));
  ok('8-3 같은 자리에서 구간이 없으면 예전처럼 진입가 ±0.2% → 도달', v.inZone && v.reason === 'hit' && !v.zone, v.title);
  const h8 = mk('long', { levels: near(103.82), price: 103.62 });
  h8.zone = [103.6, 104.04]; h8.t2 = 118.5;
  v = run(h8, ana([BULL_BODY]));
  ok('8-4 현재가 기준 3.2:1 이어도 불리한 끝(104.04) 2.87:1 → «손익비 미달»',
     v.rrN2 >= 3 && Math.abs(v.rrW2 - (118.5 - 104.04) / (104.04 - 99)) < 1e-9 && v.reason === 'rr'
     && /구간 불리한 끝 104\.04 기준 2차 2\.9:1/.test(v.title), v.title);
  ok('8-5 쉬운 설명 — 불리한 끝에서도 3:1 이 나와야 들어간다', /불리한 끝 104\.04/.test(v.easy) && /건너뜁니다/.test(v.easy), v.easy);
  h = mk('long', { levels: near(103.82), price: 103.7 });
  h.zone = [103.6, 104.04];
  v = run(h, ana([BULL_BODY]));
  ok('8-6 목표 % 는 불리한 끝 대비(pctW1·pctW2)', Math.abs(v.pctW1 - (110 - 104.04) / 104.04 * 100) < 1e-9
     && Math.abs(v.pctW2 - (120 - 104.04) / 104.04 * 100) < 1e-9, v.pctW1);
  h = mk('short', { levels: near(106.18), price: 106.25 });
  h.zone = [105.95, 106.40];
  v = run(h, ana([BEAR_BODY]));
  ok('8-7 숏 — 구간 안 도달 · 불리한 끝 = 아래 끝 105.95',
     v.inZone && v.zone && v.zone.worst === 105.95 && Math.abs(v.rrW2 - (105.95 - 88) / (112 - 105.95)) < 1e-9, v.rrW2);
  h = mk('long', { levels: near(103.82), price: 103.7 });
  h.zone = [103.6, 110.5];                                   /* 1차 목표(110)가 구간 안 — 잘못된 구간 */
  v = run(h, ana([BULL_BODY]));
  ok('8-8 잘못된 구간(1차 목표가 안)은 무시 → 진입가 ±0.2%', !v.zone && v.inZone === (Math.abs(103.7 - 103.82) / 103.82 * 100 <= 0.2), v.zone);

  return out;
};
"""

ctx = quickjs.Context()
ctx.set_memory_limit(400 * 1024 * 1024)
ctx.eval(PRELUDE)
ctx.eval(SHAPE_MOD)
ctx.eval(ZONE_FN)
ctx.eval(A1_MOD)
ctx.eval(DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
fails = [r for r in res if not r['pass']]
for r in res:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print()
print('%d/%d passed' % (len(res) - len(fails), len(res)))
sys.exit(1 if fails else 0)
