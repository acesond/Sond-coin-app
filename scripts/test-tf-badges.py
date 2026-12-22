#!/usr/bin/env python3
"""가설·진입 근거의 «확인 봉»(타임프레임) 표시 테스트 — 2026-12-02

   실행: python3 scripts/test-tf-badges.py

   요청: 「가설이랑 진입근거에 몇 시간봉으로 확인해야하는지도 넣어줘」

   A) 가설 데이터 — HYP 6종목 18개 가설 모두 tf(방향·자리·진입 확인 봉 + 확인 방법)를 갖는다
   B) 표시 규칙 — tf 가 있으면 그대로, 없으면 설명문(why)의 1D·4H·1H 언급에서 채우고 «설명문 기준»으로 밝힌다
   C) 저장 — 진입 근거 스냅샷이 tf 를 남기고, 예전 기록도 저장된 가설에서 되살린다
   D) 화면 연결 — 가설 카드(.scn)·3중 점검 머리·매매기록 진입 근거·차트보기 4종이 같은 배지를 쓴다
"""
import json
import re
import quickjs

HTML = open('index.html', encoding='utf-8').read()


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


HYP_MOD = block('const HYP = {', '/* 구간 판정 기준', '가설 데이터')
# EM_TOL = ENTRY_HIT_TOL (2026-12-22) — 도달 폭은 entryGate 한 곳에서만 정합니다. 그 줄을 index.html 에서 그대로 가져옵니다
import re as _re
TOL_LINE = _re.search(r'^const ENTRY_HIT_TOL = [0-9.]+;', HTML, _re.M).group(0)
TF_MOD = TOL_LINE + '\n' + block("const HYP_ORDER = ['h1', 'h2', 'br'];", '/* 판정 카드 상단 진입 타이밍 박스', '가설 헬퍼')

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function escHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function fmtPx(v){ return isNum(v) ? String(v) : '—'; }
function fmtPct(v){ return (isNum(v) ? v.toFixed(1) : '—') + '%'; }
function kst(ts){ return '12/02 08:00'; }
function store(){ return null; }
const state = { sym: 'BTCUSDT' };
function planFor(){ return {}; }
function calcPlan(){ return {}; }
function hypOf(){ return null; }
"""

DRIVER = r"""
globalThis.__out = [];
const ok = (name, cond, extra) => __out.push({ name: name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
const SLOTS = ['h1', 'h2', 'br'];
const ALLOW = ['15m', '1H', '4H', '1D'];

/* ---------- A) 가설 데이터 ---------- */
const syms = Object.keys(HYP);
ok('A-1 6종목', syms.length === 6, syms.join(','));
let nH = 0, badTf = [], noNote = [], badT = [], badSet = [];
syms.forEach(sy => SLOTS.forEach(sl => {
  const h = (HYP[sy] || {})[sl];
  if (!h) return;
  nH++;
  if (!h.tf || typeof h.tf !== 'object'){ badTf.push(sy + '/' + sl); return; }
  if (!h.tf.n || !String(h.tf.n).trim()) noNote.push(sy + '/' + sl);
  if (h.tf.t !== '1H') badT.push(sy + '/' + sl + ':' + h.tf.t);
  ['d', 's', 't'].forEach(k => { if (h.tf[k] && ALLOW.indexOf(h.tf[k]) < 0) badSet.push(sy + '/' + sl + '.' + k + '=' + h.tf[k]); });
  if (ALLOW.indexOf(h.tf.s) < 0) badSet.push(sy + '/' + sl + '.s=' + h.tf.s);
}));
ok('A-2 가설 18개 모두 tf 있음', nH === 18 && badTf.length === 0, nH + ' / 없음: ' + badTf.join(','));
ok('A-3 확인 방법(n) 모두 채워짐', noNote.length === 0, noNote.join(','));
ok('A-4 진입 확인 봉은 1H', badT.length === 0, badT.join(','));
ok('A-5 허용 봉만 씀(15m·1H·4H·1D)', badSet.length === 0, badSet.join(','));
ok('A-6 자리 봉은 4H', syms.every(sy => SLOTS.every(sl => !HYP[sy][sl] || HYP[sy][sl].tf.s === '4H')), '');
ok('A-7 지지 롱은 일봉 방향까지', HYP['BTCUSDT'].h2.tf.d === '1D' && HYP['ETHUSDT'].h2.tf.d === '1D', '');

/* ---------- B) 표시 규칙 ---------- */
const b1 = hypTfOf(HYP['BTCUSDT'].h1);
ok('B-1 HYP 값 그대로', b1.d === '1D' && b1.s === '4H' && b1.t === '1H' && b1.derived === false, JSON.stringify(b1));
ok('B-2 설명문(4H 자리)', b1.n === HYP['BTCUSDT'].h1.tf.n && b1.n.indexOf('4H') >= 0, b1.n);
const legacy = { title: '예전 가설', why: '일봉 저점은 높아지고 4H 지지는 58,925, 1H 아래꼬리 양봉으로 확인.' };
const b2 = hypTfOf(legacy);
ok('B-3 tf 없으면 설명문에서 채움', b2.d === '1D' && b2.s === '4H' && b2.t === '1H' && b2.derived === true, JSON.stringify(b2));
const b3 = hypTfOf({ why: '그냥 4H 지지 자리입니다' });
ok('B-4 설명문에 일봉 없으면 방향 봉 생략', b3.d === '' && b3.s === '4H' && b3.derived === true, JSON.stringify(b3));
const b4 = hypTfOf({});
ok('B-5 아무 정보 없으면 기본 4H 자리·1H 확인', b4.s === '4H' && b4.t === '1H' && b4.derived === true, JSON.stringify(b4));
ok('B-6 가설 없으면 null', hypTfOf(null) === null, '');
ok('B-7 문장형 요약', hypTfText(HYP['BTCUSDT'].h1) === '1D 방향 → 4H 자리 → 1H 확인', hypTfText(HYP['BTCUSDT'].h1));
ok('B-8 방향 봉 없으면 두 단계', hypTfText({ why: '4H 지지' }) === '4H 자리 → 1H 확인', hypTfText({ why: '4H 지지' }));
let chip = tfChipsHtml(b1);
ok('B-9 배지에 확인 봉·세 봉', chip.indexOf('확인 봉') >= 0 && chip.indexOf('1D') >= 0 && chip.indexOf('4H') >= 0 && chip.indexOf('1H') >= 0, '');
ok('B-10 역할 이름', chip.indexOf('<i>방향</i>') >= 0 && chip.indexOf('<i>자리</i>') >= 0 && chip.indexOf('<i>진입</i>') >= 0, '');
ok('B-11 확인 방법 함께', chip.indexOf(HYP['BTCUSDT'].h1.tf.n) >= 0, '');
ok('B-12 봉별 색 구분 클래스', chip.indexOf('tf-b d') >= 0 && chip.indexOf('tf-b s') >= 0 && chip.indexOf('tf-b t') >= 0, '');
ok('B-13 설명문 기준이면 그렇게 밝힘', tfChipsHtml(b2).indexOf('설명문 기준') >= 0, '');
ok('B-14 값이 없으면 빈 문자열', tfChipsHtml(null) === '', '');
ok('B-15 HTML 이스케이프', tfChipsHtml({ d:'', s:'4H', t:'1H', n:'<b>x</b>' }).indexOf('&lt;b&gt;') >= 0, '');
ok('B-16 줄 이름 있는 자리에서는 배지만(k:false)', tfChipsHtml(b1, { k:false }).indexOf('<span class="tf-k">') < 0 && tfChipsHtml(b1, { k:false }).indexOf('1D') >= 0, '');

/* ---------- C) 스냅샷 ---------- */
const s1 = { tf: { d:'1D', s:'4H', t:'1H', n:'1H 종가' }, hyp: { title:'가설 1' } };
const c1 = snapTfOf(s1);
ok('C-1 저장된 tf 를 그대로', c1.n === '1H 종가' && c1.derived === false, JSON.stringify(c1));
const c2 = snapTfOf({ hyp: { title:'가설 2', tf: { d:'1D', s:'4H', t:'1H', n:'1H 확정 종가' } } });
ok('C-2 가설 안의 tf 도 읽음', c2.n === '1H 확정 종가' && c2.derived === false, '');
const c3 = snapTfOf({ hyp: { title:'옛 가설', why:'4H 지지에서 1H 반전 확인' }, nw: { bar:'1H' }, rsi: { '1H': 55 } });
const c5 = snapTfOf({ hyp: { title:'시드', why:'1D 하락 추세 + 1H 저항 확인 진입' }, check: { items: [{ name:'자리', ok:false, text:'4H 레그가 없음' }] } });
ok('C-5 점검 문구의 4H 도 읽음', c5 && c5.d === '1D' && c5.s === '4H' && c5.derived === true, JSON.stringify(c5));
ok('C-3 예전 기록은 설명문에서 되살림', c3 && c3.s === '4H' && c3.t === '1H' && c3.derived === true, JSON.stringify(c3));
ok('C-4 근거가 아예 없으면 표시 안 함', snapTfOf({}) === null && snapTfOf(null) === null, '');

/* ---------- D) 구조(화면 연결) ---------- */
const html = globalThis.__HTML || '';
ok('D-1 가설 카드에 확인 봉 줄', html.indexOf('\'<div class="scn-tf">\' + tfChipsHtml(hypTfOf(def)) + \'</div>\'') >= 0, '');
ok('D-2 3중 점검 머리에도 같은 배지', html.indexOf('tfChipsHtml(hypTfOf(p))') >= 0, '');
ok('D-3 매매기록 진입 근거에 «확인 봉» 줄', html.indexOf('<span class="j-k">확인 봉</span>') >= 0 && html.indexOf('tfChipsHtml(tfs)') >= 0, '');
ok('D-4 차트보기 4종 가설 카드에 배지', html.indexOf('rc-tf-line') >= 0 && html.indexOf('tfChipsHtml(tfs)') >= 0, '');
ok('D-5 스냅샷에 tf 저장', html.indexOf('tf: tfOf(hp)') >= 0, '');
ok('D-6 배지 CSS 있음', ['.tf-b', '.tf-b.d', '.tf-b.s', '.tf-b.t', '.scn-tf', '.rc-tf-line'].every(c => html.indexOf(c) >= 0), '');
"""

ctx = quickjs.Context()
ctx.set_memory_limit(256 * 1024 * 1024)
ctx.eval(PRELUDE)
ctx.eval(HYP_MOD)
ctx.eval(TF_MOD)
ctx.eval('globalThis.__HTML = ' + json.dumps(HTML) + ';')
ctx.eval('globalThis.__run = function(){\n' + DRIVER + '\nreturn __out;\n};')
rows = json.loads(ctx.eval('JSON.stringify(__run())'))

# D) 는 파이썬에서 직접 확인 — quickjs 로 큰 HTML 을 넘기지 않아도 됩니다
rows = [r for r in rows if not r['name'].startswith('D-')]


def ctest(name, cond, extra=''):
    rows.append({'name': name, 'pass': bool(cond), 'extra': str(extra)})


def has(x):
    return x in HTML


ctest('D-1 가설 카드에 확인 봉 줄',
      has("""'<div class="scn-tf">' + tfChipsHtml(hypTfOf(def)) + '</div>'"""), '')
ctest('D-2 3중 점검 머리에도 같은 배지', has('tfChipsHtml(hypTfOf(p))'), '')
ctest('D-3 매매기록 진입 근거에 «확인 봉» 줄',
      has('<span class="j-k">확인 봉</span>') and has('tfChipsHtml(tfs)'), '')
ctest('D-4 차트보기 4종 가설 카드에 배지', has('rc-tf-line') and has('tfChipsHtml(tfs)'), '')
ctest('D-5 스냅샷에 tf 저장', has('tf: tfOf(hp)'), '')
ctest('D-6 배지 CSS 있음',
      all(c in HTML for c in ['.tf-b{', '.tf-b.d{', '.tf-b.s{', '.tf-b.t{', '.scn-tf{', '.rc-tf-line{']), '')
ctest('D-7 가설 카드 3장 모두에 들어감(슬롯 순회)',
      HTML.find("const slots = ['h1', 'h2', 'br'];") > 0 and has("tfChipsHtml(hypTfOf(def))"), '')

passed = sum(1 for r in rows if r['pass'])
for r in rows:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + (('  → ' + r['extra']) if r['extra'] else ''))
print()
print('%d/%d passed' % (passed, len(rows)))
raise SystemExit(0 if passed == len(rows) else 1)
