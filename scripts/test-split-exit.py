#!/usr/bin/env python3
"""분할 익절 순손익(1차 50% + 2차 잔여 50%) 테스트 — 이슈 #90 (2026-12-01)
   실행: python3 scripts/test-split-exit.py

   · 요청: 코인 «내 타점 · 손익비 계산기»에 순손익 1차 50% 익절 2차 전체익절 계산 추가
   · 확인하는 것
     1) 1차 목표 50% 익절 순익·순손익(금액)·ROE, 2차 목표 나머지 50% 전량 익절 순손익·ROE
     2) 1차 + 2차 합산 순손익·합산 ROE·실효 손익비(합산 순익 ÷ 손절 순손실)
     3) 롱/숏 양방향 대칭 (같은 숫자면 같은 크기)
     4) 수수료 — 시장가 0.10% / 지정가 0.04% 왕복, 절반 tranche 마다 절반씩
        → 1차 + 2차 수수료 합 = 기존 전량 왕복 수수료(fee)와 같음
     5) 방어 — 증거금 없음 / 진입·목표 미입력 / 손절 방향 오류 / 목표가 반대 방향
     6) DOM — 분할 익절 박스(#spOut·#spBadge)가 계산기 카드 안에 있고 renderPlanner 가 갱신,
        안내 문구·경고가 실제로 그려짐, 390px 가로 넘침 방지 CSS(줄바꿈)
"""
import sys, json, quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


# 수수료 · 계산기 · 분할 익절 계산
CALC_MOD = block('const FEE_RATES = {', '/* 가설 카드 미니 차트', '손익비 계산기')
# 분할 익절 박스 렌더
SPLIT_MOD = block('/* ---------- 분할 익절 박스', 'function renderPlanner(force){', '분할 익절 박스')

# --- 구조(계약) 확인 — 화면이 실제로 새 계산을 쓰는지 ---
assert 'const split = splitExitCalc(p, {' in CALC_MOD, 'calcPlan 이 splitExitCalc 를 부르지 않습니다'
assert 'split }' in CALC_MOD or ', split }' in CALC_MOD, 'calcPlan 반환에 split 이 없습니다'
PLANNER = block('function renderPlanner(force){', 'let saveTimer = null;', 'renderPlanner')
assert 'renderSplitBox(c, p)' in PLANNER, 'renderPlanner 가 분할 익절 박스를 갱신하지 않습니다'
PLANSEC = block('<section id="planSec">', '<!-- ===== 주요 일정 =====', '내 타점 카드')
assert 'id="spOut"' in PLANSEC and 'id="spBadge"' in PLANSEC, '계산기 카드에 분할 익절 박스가 없습니다'
assert PLANSEC.find('id="spOut"') < PLANSEC.find('id="wdBox"'), '분할 익절 박스 위치가 물타기 뒤입니다'
# 레이아웃 — 390px 에서 가로 넘침이 없도록 값 칸이 줄바꿈된다
assert '.sp-row{display:flex; align-items:baseline; flex-wrap:wrap;' in HTML, '분할 익절 줄이 줄바꿈되지 않습니다'
assert 'margin-left:auto; text-align:right; font-weight:800' in HTML, '분할 익절 값 칸 정렬이 없습니다'

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function fmtPx(v){ return isNum(v) ? v.toFixed(2) : '—'; }
function El(id){ this.id = id; this.innerHTML = ''; this.textContent = ''; this.className = ''; }
const __els = { '#spOut': new El('#spOut'), '#spBadge': new El('#spBadge') };
function $(s){ return __els[s] || null; }
const state = { feeMode: 'taker' };
"""

DRIVER = r"""
globalThis.__out = [];
const ok = (name, cond, extra) => __out.push({ name: name, pass: !!cond,
  extra: extra === undefined ? '' : String(extra) });
const near = (a, b) => isNum(a) && isNum(b) && Math.abs(a - b) < 0.005;

globalThis.__run = function(){
  try {
    /* 1) 롱 — 진입 100 · 손절 95 · 1차 110 · 2차 120 · 증거금 100 · 5배 · 시장가 0.10% */
    const L = { side:'long', entry:100, stop:95, t1:110, t2:120, lev:5, margin:100, feeMode:'taker' };
    const cL = calcPlan(L), sL = cL.split;
    ok('1-1 포지션 규모 500 USDT', cL.size === 500, cL.size);
    ok('1-2 절반 250 USDT', sL.halfSize === 250, sL.halfSize);
    ok('1-3 1차 50% 순익 25 (수수료 전)', near(sL.gross1, 25), sL.gross1);
    ok('1-4 1차 50% 순손익 24.75', near(sL.net1, 24.75), sL.net1);
    ok('1-5 2차 50% 순익 50 (수수료 전)', near(sL.gross2, 50), sL.gross2);
    ok('1-6 2차 50% 순손익 49.75', near(sL.net2, 49.75), sL.net2);
    ok('1-7 합산 순손익 74.50', near(sL.sumNet, 74.5), sL.sumNet);
    ok('1-8 합산 = 1차 + 2차', near(sL.sumNet, sL.net1 + sL.net2), sL.sumNet);
    ok('1-9 1차 ROE +24.75%', near(sL.roe1, 24.75), sL.roe1);
    ok('1-10 2차 ROE +49.75%', near(sL.roe2, 49.75), sL.roe2);
    ok('1-11 합산 ROE +74.50%', near(sL.sumRoe, 74.5), sL.sumRoe);
    ok('1-12 실효 손익비 2.92:1', near(sL.effRR, 2.92), sL.effRR);
    ok('1-13 손절 순손실 25.50 (손실 25 + 수수료 0.50)',
       near(sL.lossNet, 25.5) && near(cL.lossNet, -25.5), sL.lossNet + ' / ' + cL.lossNet);
    ok('1-14 분할 계산 성공 표시', sL.ok === true, sL.ok);

    /* 2) 숏 — 롱과 같은 거리면 같은 크기 */
    const S = { side:'short', entry:100, stop:105, t1:90, t2:80, lev:5, margin:100, feeMode:'taker' };
    const sS = calcPlan(S).split;
    ok('2-1 숏 절반 250', sS.halfSize === 250, sS.halfSize);
    ok('2-2 숏 1차 순손익 24.75', near(sS.net1, 24.75), sS.net1);
    ok('2-3 숏 2차 순손익 49.75', near(sS.net2, 49.75), sS.net2);
    ok('2-4 숏 합산 74.50', near(sS.sumNet, 74.5), sS.sumNet);
    ok('2-5 숏 합산 ROE +74.50%', near(sS.sumRoe, 74.5), sS.sumRoe);
    ok('2-6 숏 실효 손익비 2.92:1', near(sS.effRR, 2.92), sS.effRR);
    ok('2-7 숏 방향 정상(badDir 없음)', sS.badDir === false, sS.badDir);
    ok('2-8 롱·숏 같은 값', near(sS.sumNet, sL.sumNet) && near(sS.effRR, sL.effRR), '');

    /* 3) 지정가 0.04% — 수수료 절반 */
    const M = Object.assign({}, L, { feeMode:'maker' });
    const cM = calcPlan(M), sM = cM.split;
    ok('3-1 지정가 전량 수수료 0.20', near(cM.fee, 0.2), cM.fee);
    ok('3-2 지정가 절반 수수료 0.10', near(sM.feeHalf, 0.1), sM.feeHalf);
    ok('3-3 지정가 1차 순손익 24.90', near(sM.net1, 24.9), sM.net1);
    ok('3-4 지정가 합산 74.80', near(sM.sumNet, 74.8), sM.sumNet);
    ok('3-5 지정가 합산 ROE +74.80%', near(sM.sumRoe, 74.8), sM.sumRoe);
    ok('3-6 지정가 손절 순손실 25.20', near(sM.lossNet, 25.2), sM.lossNet);
    ok('3-7 지정가 실효 손익비 2.97:1', near(sM.effRR, 2.97), sM.effRR);

    /* 4) 수수료 정합 — 1차 + 2차 수수료 = 기존 전량 왕복 수수료 */
    [['taker', L], ['maker', M]].forEach(pair => {
      const mode = pair[0], p = pair[1];
      let worst = 0;
      [[137, 7], [733.5, 5], [1000, 20], [23, 3], [480, 10]].forEach(mm => {
        const q = Object.assign({}, p, { margin:mm[0], lev:mm[1] });
        const c = calcPlan(q);
        const diff = Math.abs(c.split.feeHalf * 2 - c.fee);
        if (diff > worst) worst = diff;
      });
      ok('4-' + (mode === 'taker' ? '1' : '2') + ' ' + mode + ' 절반×2 = 전량 왕복 수수료 (오차 ≤ 0.01)',
         worst <= 0.0100001, 'worst=' + worst.toFixed(4));
    });

    /* 5) 방어 — 증거금 없음 / 목표 미입력 / 손절 방향 오류 / 목표 반대 방향 */
    const noMargin = calcPlan(Object.assign({}, L, { margin:0 })).split;
    ok('5-1 증거금 없으면 reason=margin', noMargin.reason === 'margin' && !isNum(noMargin.sumNet), noMargin.reason);
    const zeroMargin = calcPlan(Object.assign({}, L, { margin:NaN })).split;
    ok('5-2 증거금 NaN 도 reason=margin', zeroMargin.reason === 'margin', zeroMargin.reason);
    const noT2 = calcPlan(Object.assign({}, L, { t2:NaN })).split;
    ok('5-3 2차 목표 없으면 reason=target', noT2.reason === 'target' && !isNum(noT2.net2), noT2.reason);
    const noEntry = calcPlan(Object.assign({}, L, { entry:0 })).split;
    ok('5-4 진입가 없으면 reason=target', noEntry.reason === 'target', noEntry.reason);
    const badStop = calcPlan(Object.assign({}, L, { stop:105 })).split;
    ok('5-5 손절 방향 오류 → 실효 손익비 계산 안 함', !isNum(badStop.effRR), badStop.effRR);
    const flip = calcPlan(Object.assign({}, L, { t1:90, t2:120 })).split;
    ok('5-6 롱 1차가 진입가 아래 → badDir', flip.badDir === true, flip.badDir);
    ok('5-7 badDir 이면 1차 순손익 음수', flip.net1 < 0, flip.net1);
    const sFlip = calcPlan(Object.assign({}, S, { t1:110 })).split;
    ok('5-8 숏 1차가 진입가 위 → badDir', sFlip.badDir === true, sFlip.badDir);
    const tiny = calcPlan({ side:'long', entry:0.0581, stop:0.0573, t1:0.05971, t2:0.06022, lev:5, margin:200, feeMode:'taker' });
    ok('5-9 소수점 종목(DOGE) 계산', tiny.split.ok && tiny.split.sumNet > 0, tiny.split.sumNet + ' / ' + tiny.split.effRR);

    /* 6) 화면 렌더 */
    state.feeMode = 'taker';
    renderSplitBox(cL, L);
    const h = __els['#spOut'].innerHTML;
    ok('6-1 1차 50% 줄', h.indexOf('1차 50% 익절') >= 0 && h.indexOf('목표 110.00') >= 0, '');
    ok('6-2 2차 나머지 50% 줄', h.indexOf('2차 나머지 50% 익절') >= 0 && h.indexOf('목표 120.00') >= 0, '');
    ok('6-3 합산 줄', h.indexOf('분할 익절 합산') >= 0 && h.indexOf('1차 50% + 2차 50%') >= 0, '');
    ok('6-4 금액 · ROE 표기', h.indexOf('+24.75') >= 0 && h.indexOf('ROE +24.75%') >= 0, '');
    ok('6-5 합산 금액 · ROE', h.indexOf('+74.50') >= 0 && h.indexOf('ROE +74.50%') >= 0, '');
    ok('6-6 실효 손익비 줄', h.indexOf('실효 손익비') >= 0 && h.indexOf('2.92 : 1') >= 0, '');
    ok('6-7 손절 순손실 표기', h.indexOf('-25.50') >= 0, '');
    ok('6-8 배지 = 실효 2.92:1', __els['#spBadge'].textContent === '실효 2.92:1', __els['#spBadge'].textContent);
    ok('6-9 배지 색 = warn(1:1~3:1)', __els['#spBadge'].className === 'sp-badge warn', __els['#spBadge'].className);
    ok('6-10 수수료 기준 문구', h.indexOf('시장가 0.10% 왕복 수수료를 절반씩') >= 0, '');
    ok('6-11 경고 없음(정상 입력)', h.indexOf('sp-warn') < 0, '');

    /* 지정가 배지 · 방향 오류 경고 · 미입력 안내 */
    state.feeMode = 'maker';
    renderSplitBox(cM, M);
    ok('6-12 지정가 배지/문구', __els['#spOut'].innerHTML.indexOf('지정가 0.04% 왕복') >= 0, '');
    renderSplitBox(calcPlan(Object.assign({}, L, { t2:125 })), L);
    ok('6-13 실효 3:1 이상이면 배지 up', __els['#spBadge'].className === 'sp-badge up', __els['#spBadge'].className);
    state.feeMode = 'taker';
    renderSplitBox(calcPlan(Object.assign({}, L, { t1:90 })), Object.assign({}, L, { t1:90 }));
    ok('6-14 목표 방향 경고 표시', __els['#spOut'].innerHTML.indexOf('sp-warn') >= 0 &&
       __els['#spOut'].innerHTML.indexOf('목표가가 진입가 아래') >= 0, '');
    renderSplitBox(calcPlan(Object.assign({}, L, { margin:0 })), Object.assign({}, L, { margin:0 }));
    ok('6-15 증거금 없음 안내', __els['#spOut'].innerHTML.indexOf('증거금을 넣으면') >= 0 &&
       __els['#spBadge'].textContent === '—', __els['#spBadge'].textContent);
    renderSplitBox(calcPlan(Object.assign({}, L, { t2:NaN })), Object.assign({}, L, { t2:NaN }));
    ok('6-16 목표 미입력 안내', __els['#spOut'].innerHTML.indexOf('진입가 · 1차 목표 · 2차 목표를 모두') >= 0, '');
    renderSplitBox(calcPlan(Object.assign({}, L, { stop:105 })), Object.assign({}, L, { stop:105 }));
    ok('6-17 손절 방향 오류 시 실효 —', __els['#spOut'].innerHTML.indexOf('실효 손익비') >= 0 &&
       __els['#spOut'].innerHTML.indexOf('—</span></div>') >= 0, '');
    ok('6-18 요소 없으면 조용히 통과', (function(){
      const before = __els['#spOut'].innerHTML;
      renderSplitBox(null, {});   /* c 없음 */
      return __els['#spOut'].innerHTML.indexOf('증거금을 넣으면') >= 0 && typeof before === 'string';
    })(), '');
  } catch (e) {
    __out.push({ name: '예외', pass: false, extra: String(e && e.stack || e) });
  }
  return __out.length;
};
"""

ctx = quickjs.Context()
ctx.eval(PRELUDE + CALC_MOD + SPLIT_MOD + DRIVER)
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
