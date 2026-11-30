#!/usr/bin/env python3
"""포지션 1·2차 목표 도달 예상(posTargetEta · posEtaHtml) 테스트 (2026-11-30 · 이슈 #69)
   실행: python3 scripts/test-pos-eta.py

   · 요청(성훈님, 2026-11-30 14:58): "코인 포지션 잡고 언제로 1차 목표 2차 목표 예상되는지 표현할 수 있어?"
   · 확인하는 것
     1) 롱·숏 포지션에서 현재가 → 1차·2차 목표 «범위 시간 + 예상 시각» 이 #45 모델 그대로 나오는지
     2) 이미 목표를 지나쳤으면 «N차 목표 도달», 손절선을 지나쳤으면 «손절선 이탈 — 추정 없음»
     3) 목표가·현재가 없음, 캔들 부족, 횡보, 역추세는 «—»·사유로 안전하게 대체
     4) 1차 목표 시간 < 2차 목표 시간(거리 순서), 음수·NaN·Infinity 없음
     5) 화면 계약 — 진행 중 포지션 카드와 손익비 계산기에 블록이 붙고,
        «단순 추정이며 실제 도달 시점을 보장하지 않습니다» 안내가 실제로 화면에 있는지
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
ETA_MOD = block('function reachEtaCtx(', '/* 반대 방향으로 ATR×2.5', 'reachEta · posEta')

# ---- 구조(계약) 확인: 새 함수가 실제로 그 자리에 있고 화면이 그것을 쓰는지 ----
assert 'function reachEta(o){' in ETA_MOD, '#45 의 reachEta 가 없습니다'
assert 'function posTargetEta(o){' in ETA_MOD, 'posTargetEta 가 없습니다'
assert 'function posEtaHtml(o){' in ETA_MOD, 'posEtaHtml 이 없습니다'
assert '실제 도달 시점을 보장하지 않습니다' in ETA_MOD, '«단순 추정» 안내 문구가 없습니다'
assert '최근 변동성(1H·4H ATR) 기반 단순 추정' in HTML, '안내 문구가 화면에 없습니다'
assert '.pos-eta' in HTML and '.pos-eta .pe-cap' in HTML, '도달 예상 블록 CSS 가 없습니다'
assert 'id="calcEta"' in HTML, '계산기 도달 예상 자리(#calcEta)가 없습니다'

POS = block('function renderPosition(){', '/* ========================= 물타기', 'renderPosition')
assert 'posEtaHtml(' in POS, '진행 중 포지션 카드가 도달 예상을 쓰지 않습니다'
assert "t1:p.t1, t2:p.t2" in POS, '진행 중 포지션 카드에 1차·2차 목표가 넘겨지지 않습니다'

PLAN = block('function renderPlanner(force){', 'let saveTimer = null;', 'renderPlanner')
assert "#calcEta" in PLAN and 'posEtaHtml(' in PLAN, '계산기가 도달 예상을 쓰지 않습니다'

PRELUDE = r"""
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function escHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
"""

DRIVER = r"""
globalThis.__run = function(){
  const out = [];
  const ok = (name, cond, extra) => out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
  const NOW = 1764460800000;                     /* 2026-11-30 09:00 KST */

  function C(h, l, c, opt){ return Object.assign({ t:NOW, o:(h + l) / 2, h:h, l:l, c:c, conf:true }, opt || {}); }
  function flatCs(n, h, l, c){ const a = []; for (let i = 0; i < n; i++) a.push(C(h, l, c)); return a; }

  /* 1H TR 2 → ATR(14)=2 · 4H TR 16 → 시간당 4 → fast 4 · slow 2 (test-reach-eta 와 같은 셋업) */
  const cs1 = flatCs(40, 101, 99, 100);
  const cs4 = flatCs(40, 108, 92, 100);
  const ctx = reachEtaCtx(cs1, cs4);

  /* ================= 1) 롱 포지션 정방향 ================= */
  const L = posTargetEta({ entry:100, stop:98, t1:104, t2:110, side:'long', price:100, ctx:ctx, now:NOW });
  ok('1-1 두 목표 모두 행으로 나온다', L.length === 2 && L[0].key === 't1' && L[1].key === 't2', L.length);
  ok('1-2 1차 목표 범위 «약 2~7시간»', L[0].state === 'ok' && L[0].text === '약 2~7시간', L[0].state + ' ' + L[0].text);
  ok('1-3 1차 목표 예상 시각 MM/DD HH:MM~MM/DD HH:MM경',
     /^약 \d\d\/\d\d \d\d:\d\d~\d\d\/\d\d \d\d:\d\d경$/.test(L[0].win), L[0].win);
  ok('1-4 2차 목표가 1차보다 더 걸린다', isNum(L[1].hMin) && L[1].hMin > L[0].hMin && L[1].hMax > L[0].hMax,
     L[0].hMin + '~' + L[0].hMax + ' / ' + L[1].hMin + '~' + L[1].hMax);
  ok('1-5 남은 거리 % — 1차 +4% · 2차 +10%',
     Math.abs(L[0].pct - 4) < 1e-9 && Math.abs(L[1].pct - 10) < 1e-9, L[0].pct + '/' + L[1].pct);
  ok('1-6 atMin/atMax 가 유한값', isNum(L[0].atMin) && isNum(L[0].atMax) && L[0].atMin < L[0].atMax);

  /* ================= 2) 숏 포지션 정방향 ================= */
  const S = posTargetEta({ entry:100, stop:102, t1:96, t2:92, side:'short', price:100, ctx:ctx, now:NOW });
  ok('2-1 숏 1차 목표 ok', S[0].state === 'ok' && S[0].text === '약 2~7시간', S[0].state + ' ' + S[0].text);
  ok('2-2 숏 2차 목표 ok', S[1].state === 'ok' && S[1].hMin > S[0].hMin, S[1].text);
  ok('2-3 숏 거리 %는 음수(아래 방향)', S[0].pct < 0 && Math.abs(S[0].pct + 4) < 1e-9, S[0].pct);

  /* ================= 3) 이미 도달 / 손절선 이탈 ================= */
  const D1 = posTargetEta({ entry:100, stop:98, t1:104, t2:110, side:'long', price:105, ctx:ctx, now:NOW });
  ok('3-1 1차 지나침 → «1차 목표 도달»', D1[0].state === 'done' && D1[0].text === '1차 목표 도달', D1[0].state + ' ' + D1[0].text);
  ok('3-2 2차는 아직 ok', D1[1].state === 'ok' && isNum(D1[1].hMin), D1[1].state);
  const D2 = posTargetEta({ entry:100, stop:98, t1:104, t2:110, side:'long', price:111, ctx:ctx, now:NOW });
  ok('3-3 둘 다 지나침 → 둘 다 도달', D2[0].state === 'done' && D2[1].state === 'done', D2[0].state + '/' + D2[1].state);
  const SD = posTargetEta({ entry:100, stop:102, t1:96, t2:92, side:'short', price:95, ctx:ctx, now:NOW });
  ok('3-4 숏 1차 지나침 → 1차 도달', SD[0].state === 'done' && SD[1].state === 'ok', SD[0].state + '/' + SD[1].state);
  const ST = posTargetEta({ entry:100, stop:98, t1:104, t2:110, side:'long', price:97.5, ctx:ctx, now:NOW });
  ok('3-5 손절선 아래 → «손절선 이탈 — 추정 없음»',
     ST[0].state === 'stopped' && ST[1].state === 'stopped' && ST[0].text === '손절선 이탈 — 추정 없음', ST[0].state + ' ' + ST[0].text);
  ok('3-6 손절선 이탈은 시간값을 만들지 않는다', !isNum(ST[0].hMin) && ST[0].win === '', ST[0].hMin + '/' + ST[0].win);
  const STP = posTargetEta({ entry:100, stop:98, t1:104, t2:110, side:'long', price:99, ctx:ctx, now:NOW });
  ok('3-7 손절선 위에서는 정상 계산', STP[0].state === 'ok', STP[0].state);

  /* ================= 4) 목표가·현재가 없음 ================= */
  const M = posTargetEta({ entry:100, stop:98, t1:104, side:'long', price:100, ctx:ctx, now:NOW });
  ok('4-1 2차 목표 없음 → «목표가 없음» (1차는 정상)', M[0].state === 'ok' && M[1].text === '목표가 없음', M[1].text);
  const NP = posTargetEta({ entry:100, stop:98, t1:104, t2:110, side:'long', price:NaN, ctx:ctx, now:NOW });
  ok('4-2 현재가 없음 → «현재가 없음»', NP[0].text === '현재가 없음' && NP[1].text === '현재가 없음', NP[0].text);
  const NC = posTargetEta({ entry:100, stop:98, t1:104, t2:110, side:'long', price:100, cs1h:[], cs4h:[], now:NOW });
  ok('4-3 캔들 0개 → «—» + 사유', NC[0].state === 'na' && NC[0].text === '—' && /캔들/.test(NC[0].why), NC[0].why);

  /* ================= 5) 횡보 · 역추세 ================= */
  const flatCs1 = flatCs(20, 101, 99, 100).concat(flatCs(6, 100.06, 99.94, 100));
  const FC = reachEtaCtx(flatCs1, cs4);
  const FL = posTargetEta({ entry:100, stop:98, t1:104, t2:110, side:'long', price:100, ctx:FC, now:NOW });
  ok('5-1 횡보 → «횡보 — 도달 시점 불확실»', FL[0].state === 'flat' && FL[0].text === '횡보 — 도달 시점 불확실', FL[0].text);
  const down = [];
  for (let i = 0; i < 40; i++){ const c = 100 - i; down.push(C(c + 1, c - 1, c)); }
  const DC = reachEtaCtx(down, cs4);
  const AG = posTargetEta({ entry:100, stop:80, t1:104, t2:110, side:'long', price:100, ctx:DC, now:NOW });
  ok('5-2 하락 추세 속 롱 목표 → «역방향 — 시간 추정 보류»',
     AG[0].state === 'against' && AG[0].text === '역방향 — 시간 추정 보류', AG[0].text);
  const AG2 = posTargetEta({ entry:100, stop:120, t1:96, t2:92, side:'short', price:100, ctx:DC, now:NOW });
  ok('5-3 하락 추세 속 숏 목표 → 정상 계산', AG2[0].state === 'ok', AG2[0].state);

  /* ================= 6) 방어 — 어떤 조합에서도 NaN/Infinity/음수 없음 ================= */
  let bad = '';
  [NaN, 0, -1, 1e-9, 50, 1000, 1e6].forEach(tp => {
    ['long', 'short'].forEach(sd => {
      [NaN, 0, 1, 100, 5000].forEach(px => {
        const rows = posTargetEta({ entry:100, stop:sd === 'long' ? 98 : 102, t1:tp, t2:tp * 1.5,
          side:sd, price:px, ctx:ctx, now:NOW });
        rows.forEach(r => {
          if (isNum(r.hMin) && r.hMin < 0) bad += 'hMin<0 ';
          if (isNum(r.hMax) && r.hMax < 0) bad += 'hMax<0 ';
          if (/NaN|Infinity/.test(String(r.text))) bad += 'text ';
        });
      });
    });
  });
  ok('6-1 목표가·현재가 조합 어디서도 음수·비유한 값 없음', bad === '', bad);

  /* ================= 7) 화면 블록(posEtaHtml) ================= */
  const H = posEtaHtml({ entry:100, stop:98, t1:104, t2:110, side:'long', price:100, ctx:ctx, now:NOW });
  ok('7-1 두 목표 줄이 화면 블록에 있다', H.indexOf('1차 목표까지') > 0 && H.indexOf('2차 목표까지') > 0);
  ok('7-2 블록에 «보장하지 않습니다» 안내', H.indexOf('실제 도달 시점을 보장하지 않습니다') > 0);
  ok('7-3 블록에 예상 시각과 범위가 함께', /🕒 약 \d+~\d+시간 · 약 \d\d\/\d\d \d\d:\d\d~/.test(H), H.slice(0, 160));
  ok('7-4 블록에 NaN·Infinity·undefined 없음', !/NaN|Infinity|undefined/.test(H), H.slice(0, 200));
  ok('7-5 목표가가 없으면 블록을 만들지 않는다', posEtaHtml({ entry:100, stop:98, side:'long', price:100, ctx:ctx }) === '');
  const HD = posEtaHtml({ entry:100, stop:98, t1:104, t2:110, side:'long', price:105, ctx:ctx, now:NOW });
  ok('7-6 도달 상태는 ✅ 와 «도달»', HD.indexOf('✅ 1차 목표 도달') > 0, HD.slice(0, 120));
  const HS = posEtaHtml({ entry:100, stop:98, t1:104, t2:110, side:'long', price:97, ctx:ctx, now:NOW });
  ok('7-7 손절 이탈 상태는 🚨 문구', HS.indexOf('🚨 손절선 이탈 — 추정 없음') > 0, HS.slice(0, 120));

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
