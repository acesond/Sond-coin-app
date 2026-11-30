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

PRELUDE = r"""
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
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

  return out;
};
"""

ctx = quickjs.Context()
ctx.set_memory_limit(400 * 1024 * 1024)
ctx.eval(PRELUDE)
ctx.eval(ATR_MOD)
ctx.eval(ETA_MOD)
ctx.eval(DRIVER)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
fails = [r for r in res if not r['pass']]
for r in res:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + ('  → ' + r['extra'] if r['extra'] else ''))
print()
print('%d/%d passed' % (len(res) - len(fails), len(res)))
sys.exit(1 if fails else 0)
