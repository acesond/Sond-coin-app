#!/usr/bin/env python3
"""매매기록 기간 보기 접기/펴기 · 월 시작 금액 테스트 — 이슈 #97 (2026-12-02)
   실행: python3 scripts/test-journal-collapse.py

   · 요청(성훈님, 이슈 #97): "거기에 접었다 폈다 기능넣어주고 월 시작 금액도 넣어줘"
     ("거기" = 2페이지 매매기록의 기간 보기 — 전체/월별/주별 달력 화면)
   · 확인하는 것
     1) 접힘 상태 기본값 — 펼침, 저장값이 없거나 깨졌어도 화면이 깨지지 않는다
     2) 저장·복원 — 접은 구역만 false 로 maeyo.journal.open.v1 에 남고, 새로 열면 그대로 복원
     3) 렌더 재호출 유지 — renderJournal·renderJournalStats·renderPeriodPick 을 다시 불러도 접힘 유지
     4) 잠금 경계(#86) — 잠금 해제 전에는 새 키를 읽지도 쓰지도 않는다(해제 뒤 첫 렌더에서 복원)
     5) 월 시작 금액 — 초기 시드 + 그 달 전 누적 순손익(출금·보정 제외) · 0건 달도 값이 나온다
     6) 화면 — 달력 12칸 세 번째 줄 '시작 …', 요약 머리글 '월/주 시작 금액 … U · 출금 제외',
        기간 묶음 머리글 '시작 … U' 칩, 접으면 본문(.jbody)만 숨고 머리글 요약은 남는다
     7) 수익률 계산식 불변(#96) — 분모 = 기간 시작 자산, 출금 제외 (표시만 추가)
     8) 구조 — data-jclp 배선·32px 터치 영역·시트(_JournalJSON) 미전송
   ※ 실제 브라우저(playwright) 확인은 없으면 SKIP — 라이브 실측은 검증 하네스가 따로 합니다.
"""
import sys, json, re, importlib.util

HTML = open('index.html', encoding='utf-8').read()
out = []


def ok(name, cond, extra=''):
    out.append({'name': name, 'pass': bool(cond), 'extra': '' if cond else str(extra)})


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


PERIOD = block('/* ---------- 기간 보기: KST 기준 주(월~일)·월 묶음 ---------- */', 'function journalCards(){', '기간 모듈')
PERIODCARDS = block('/* 기간 탭에서 고른 달·주의 기록만', 'function jSnapHtml(e){', 'periodCards')
STATS = block('function renderJournalStats(cardsArg){', 'function renderPeriodPick(){', '요약 카드')
PICKR = block('function renderPeriodPick(){', 'function renderJournalFilters(){', '달력 선택기 렌더')
OPENMOD = block("const JOPEN_KEY = 'maeyo.journal.open.v1';", 'function journalCards(){', '접힘 모듈')

# ---------------------------------------------------------------- B. 구조(계약) 확인
ok('B1 접힘 상태 키 정의가 한 곳', HTML.count("const JOPEN_KEY = 'maeyo.journal.open.v1';") == 1
   and "maeyo.journal.open.v1" not in block('function saveTradeLog(){', 'function syncSchedule(', '저장 경로'),
   HTML.count("'maeyo.journal.open.v1'"))
ok('B2 기본값은 펼침(const jOpen = { pick:true, stats:true, groups:{} })',
   "const jOpen = { pick:true, stats:true, groups:{} };" in HTML)
ok('B3 접힘 상태는 기기 저장소에만 — 시트(_JournalJSON)로 올리지 않는다',
   '_JournalJSON' not in OPENMOD and 'sync' not in OPENMOD.lower(), OPENMOD[:120])
ok('B4 잠금 경계 — lockSaved() 로 해제 여부를 먼저 본다',
   'function jOpenUnlocked(){' in OPENMOD and "typeof lockSaved === 'function'" in OPENMOD
   and 'return (typeof lockSaved' in OPENMOD)
ok('B5 읽기 전에 잠금 확인 — loadJournalOpen 첫 줄에서 막는다',
   "if (jOpenLoaded || !jOpenUnlocked()) return false;" in OPENMOD)
ok('B6 쓰기 전에 잠금 확인 — saveJournalOpen 첫 줄에서 막는다',
   "if (!jOpenUnlocked()) return;" in OPENMOD)
BIND = block('function bindJournal(){', 'function rplBarMs(bar){', 'bindJournal')
ok('B7 클릭 배선 — data-jclp 를 처리한다',
   '[data-jclp]' in BIND and "toggleJournalOpen(t.dataset.jclp)" in BIND)
ok('B8 토글은 상태를 뒤집고 다시 그린다', 'function toggleJournalOpen(id){' in HTML and 'renderJournal();' in OPENMOD)
RENDERJ = block('function renderJournal(){', 'function startMemoEdit(btn){', 'renderJournal')
ok('B9 renderJournal 이 접힘 상태를 먼저 복원한다', 'loadJournalOpen();' in RENDERJ)
ok('B10 기간 묶음은 jGroupHtml 로 그린다(머리글 + 본문 .jbody)',
   'periodGroups(cards).map(jGroupHtml)' in RENDERJ
   and "'<div class=\"jbody\"' + (open ? '' : ' hidden') + '>' + g.items.map(jCard).join('')" in HTML)
ok('B11 요약 카드도 본문만 숨긴다(.jbody hidden)',
   "'<div class=\"jbody\"' + (openNow ? '' : ' hidden') + '>'" in STATS)
ok('B12 달력 선택기도 본문만 숨긴다(.jbody hidden)',
   "'<div class=\"jbody\"' + (open === false ? ' hidden' : '')" in PICKR)
ok('B13 머리글 버튼은 ▾ 접기 / ▸ 펴기 + aria-expanded',
   "(open ? '▾ 접기' : '▸ 펴기')" in OPENMOD and 'aria-expanded="' in OPENMOD)
ok('B14 32px 터치 영역 + 본문 숨김 CSS',
   '.jclp{flex:0 0 auto; display:inline-flex;' in HTML and 'min-height:32px' in HTML and 'min-width:32px' in HTML
   and '.jbody{display:contents}' in HTML and '.jbody[hidden]{display:none!important}' in HTML)
ok('B15 월별 달력 칸 세 번째 줄 — 시작 금액', 'jmon-b' in PICKR and "periodStartAsset('month', mk)" in PICKR)
ok('B16 요약 머리글 — 월/주 시작 금액 · 출금 제외',
   "'월 시작 금액 '" in STATS and "'주 시작 금액 '" in STATS and '출금 제외' in STATS
   and '수익률 분모' not in STATS)
ok('B17 기간 묶음 머리글 — 시작 … U 칩', "jchip b\\\">시작 '" in HTML or 'jchip b">시작 ' in HTML)
ok('B18 수익률 계산식 불변(#96) — 분모 = 기간 시작 자산, 출금 제외',
   'const rate = agg.closedN ? rateOfPnl(agg.pnl, base) : NaN;' in HTML
   and 'function rateOfPnl(pnl, base){' in HTML
   and 'const base = periodStartAsset(period, key);' in HTML)
ok('B19 기간 시작 자산 정의 불변 — 시드 + 그 기간 전 누적 순손익',
   'function periodStartAsset(period, key){' in HTML and 'seed + prior' in HTML)
ok('B20 잠금 화면 로직은 그대로(#86)',
   "const LOCK_KEY = 'sond_coin_auth_v1';" in HTML and 'function lockMatch(hex){' in HTML
   and "const LOCK_SALT = 'sond-auth-v1:';" in HTML)
ok('B21 매매기록 저장·삭제 경로에 접힘 상태가 섞이지 않는다',
   'jOpen' not in block('function saveTradeLog(){', 'function syncSchedule(', '저장 경로'))

# ---------------------------------------------------------------- A. 순수 로직
PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
const __touch = [];
const LS = {};
function store(key, val){
  __touch.push(key + (val === undefined ? ':get' : ':set'));
  if (val === undefined){ const v = LS[key]; return v === undefined ? null : JSON.parse(v); }
  LS[key] = JSON.stringify(val); return null;
}
let __locked = true;
function lockSaved(){ return !__locked; }
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function escHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function heldTime(ts){ return '3일 2시간'; }
function roeTxt(v){ return isNum(v) ? (v > 0 ? '+' : '') + v.toFixed(2) + '%' : '—'; }
function baseAsset(){ return 730; }   /* 기간 계산만 보는 스텁 — 제품 기본 초기 금액(734)과 무관한 고정값 */
function netPnlUsd(e, roe){ return isNum(e && e.pnl) ? e.pnl : NaN; }
function jCard(e){ return '<div class="jcard" data-id="' + e.id + '">' + e.id + '</div>'; }
let tradeLog = [];
const jFilter = { period:'all', sym:'ALL', result:'all', month:'2026-12', week:'2026-11-30' };
const JRESULT = [['all','전체'],['win','승'],['loss','패'],['open','진행중'],['closed','종료']];
const JRESULT_LABEL = { all:'결과 전체', win:'승', loss:'패', open:'진행중' };
const __els = {};
function El(id){ this.id = id; this.innerHTML = ''; this.hidden = false; }
['#jStats','#jPick','#jList'].forEach(s => { __els[s] = new El(s); });
function $(s){ return __els[s] || null; }
function monthBucket(){ return { key:'2026-12', label:'2026년 12월', sub:'' }; }
function weekBucket(){ return { key:'2026-12-01', label:'2026년 12월 1주차', sub:'(12/01~12/07)' }; }
"""

DRIVER = r"""
let __renders = 0;
function renderJournal(){ __renders++; loadJournalOpen(); }
globalThis.__run = function(){
  const out = [];
  const ok = (name, cond, extra) => out.push({ name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
  const KST = s => Date.parse(s + '+09:00');
  const mk = (id, at, status, roe, pnl) => ({ id, sym:'BTCUSDT', at: KST(at), status, roe, pnl, margin:500, entry:100, lev:5 });
  const reset = () => { jOpenLoaded = false; jOpen.pick = true; jOpen.stats = true; jOpen.groups = {}; };
  const savedObj = () => { try { return JSON.parse(LS['maeyo.journal.open.v1'] || 'null'); } catch (e) { return null; } };
  const touchedOpen = () => __touch.filter(t => t.indexOf('maeyo.journal.open.v1') === 0);
  try {
    /* 1) 기본값 — 펼침 */
    __locked = false; reset(); __touch.length = 0;
    ok('1-1 저장값이 없으면 전부 펼침', jOpen.pick === true && jOpen.stats === true && jOpenOf('g','2026-12') === true);
    ok('1-2 첫 렌더에서 한 번 읽는다', loadJournalOpen() === true && touchedOpen().length === 1 && touchedOpen()[0].indexOf(':get') > 0, touchedOpen().join(','));
    ok('1-3 두 번째부터는 다시 읽지 않는다', loadJournalOpen() === false && touchedOpen().length === 1, touchedOpen().join(','));
    LS['maeyo.journal.open.v1'] = '{"pick":"x","stats":null,"groups":5}';
    reset(); loadJournalOpen();
    ok('1-4 저장값이 깨져도 펼침으로 안전하게', jOpen.pick === true && jOpen.stats === true && JSON.stringify(jOpen.groups) === '{}');
    LS['maeyo.journal.open.v1'] = 'not-json';
    reset(); loadJournalOpen();
    ok('1-5 JSON 이 아니어도 화면이 깨지지 않는다', jOpen.pick === true && jOpen.stats === true);
    delete LS['maeyo.journal.open.v1'];

    /* 2) 저장 — 접은 구역만 false */
    __locked = false; reset(); loadJournalOpen(); __touch.length = 0;
    jOpenSet('stats', '', false);
    ok('2-1 요약 접힘 저장', JSON.stringify(savedObj()) === JSON.stringify({ pick:true, stats:false, groups:{} }), LS['maeyo.journal.open.v1']);
    jOpenSet('pick', '', false);
    jOpenSet('g', '2026-12', false);
    const s2 = savedObj();
    ok('2-2 달력·기간 묶음 접힘 저장', s2.pick === false && s2.stats === false && s2.groups['2026-12'] === false, JSON.stringify(s2));
    jOpenSet('g', '2026-12', true);
    ok('2-3 다시 펴면 저장값에서 지운다', savedObj().groups['2026-12'] === undefined, LS['maeyo.journal.open.v1']);
    jOpenSet('stats', '', true); jOpenSet('pick', '', true);
    ok('2-4 전부 펴면 true 로 남는다(기본값)', savedObj().pick === true && savedObj().stats === true, LS['maeyo.journal.open.v1']);

    /* 3) 복원 — 새로 열어도 접힘 유지 */
    jOpenSet('stats', '', false); jOpenSet('g', '2026-11', false);
    reset(); loadJournalOpen();
    ok('3-1 새로 열면 접힘이 그대로', jOpenOf('stats') === false && jOpenOf('g','2026-11') === false && jOpenOf('pick') === true,
       JSON.stringify(jOpen));
    ok('3-2 저장된 구역만 접히고 나머지는 펼침', jOpenOf('g','2026-12') === true);

    /* 4) 잠금 경계 — 잠금 전에는 읽지도 쓰지도 않는다 */
    __locked = true; reset(); __touch.length = 0;
    ok('4-1 잠금 중에는 읽지 않는다', loadJournalOpen() === false && touchedOpen().length === 0, touchedOpen().join(','));
    ok('4-2 잠금 중에는 기본값(펼침)으로 그린다', jOpenOf('stats') === true && jOpenOf('pick') === true);
    jOpenSet('stats', '', false);
    ok('4-3 잠금 중에는 저장하지 않는다', touchedOpen().length === 0 && LS['maeyo.journal.open.v1'] !== undefined, touchedOpen().join(','));
    jOpenSet('stats', '', true);
    __locked = false; reset(); __touch.length = 0;
    ok('4-4 해제 뒤 첫 렌더에서 한 번 읽어 복원', loadJournalOpen() === true && touchedOpen().length === 1, touchedOpen().join(','));
    ok('4-5 새 키는 잠금 키(sond_coin_auth_v1)와 섞이지 않는다', touchedOpen().every(t => t.indexOf('sond_coin') < 0));

    /* 5) 월 시작 금액 — 초기 시드 + 그 달 전 누적 순손익 */
    __locked = false; reset(); loadJournalOpen();
    tradeLog = [
      mk('a', '2026-11-18T10:00:00', 'closed', -5, -40),
      mk('b', '2026-12-01T10:00:00', 'closed', 14, 100.96),
      mk('c', '2026-12-02T10:00:00', 'open', NaN, NaN)
    ];
    ok('5-1 11월 시작 = 초기 시드 730', periodStartAsset('month','2026-11') === 730, periodStartAsset('month','2026-11'));
    ok('5-2 12월 시작 = 730 − 40 = 690', periodStartAsset('month','2026-12') === 690, periodStartAsset('month','2026-12'));
    ok('5-3 1월 시작 = 730 − 40 + 100.96 = 790.96', Math.abs(periodStartAsset('month','2027-01') - 790.96) < 1e-9, periodStartAsset('month','2027-01'));
    ok('5-4 0건 달도 시작 금액이 나온다(2026-03 = 690)',
       periodStartAsset('month','2026-03') === 730 && periodStartAsset('month','2027-05') === 790.96,
       JSON.stringify([periodStartAsset('month','2026-03'), periodStartAsset('month','2027-05')]));
    ok('5-5 시작 금액은 진행 중(미실현)을 세지 않는다', periodStartAsset('month','2027-01') === 790.96);

    /* 6) 화면 — 달력 12칸 세 번째 줄 */
    jFilter.period = 'month'; jFilter.month = '2026-12';
    renderPeriodPick();
    const mp = __els['#jPick'].innerHTML;
    ok('6-1 12월 칸에 시작 690.00', mp.indexOf('jmon-b">시작 690.00') >= 0, mp.slice(0, 200));
    ok('6-2 11월 칸에 시작 730.00', mp.indexOf('시작 730.00') >= 0);
    jFilter.month = '2027-01'; renderPeriodPick();
    ok('6-3 다음 해 1월 칸에 시작 790.96', __els['#jPick'].innerHTML.indexOf('시작 790.96') >= 0, '');
    jFilter.month = '2026-12'; renderPeriodPick();
    ok('6-4 0건 달(3월)도 시작 730.00 을 흐리게 표시', mp.indexOf('class="jmon empty" data-jmonth="2026-03"') >= 0
        && /class="jmon empty"[^>]*data-jmonth="2026-03"[\s\S]{0,260}시작 730\.00/.test(mp), '');
    ok('6-5 0건 달은 기존처럼 —', /data-jmonth="2026-03"[\s\S]{0,200}jmon-v">—</.test(mp), '');
    ok('6-6 기존 손익·수익률 두 줄 유지', mp.indexOf('jmon-v">+101</') >= 0 && mp.indexOf('jmon-r">+14.6%</') >= 0, '');

    /* 7) 화면 — 요약 머리글 / 묶음 머리글 */
    renderJournalStats(tradeLog.filter(e => periodKeyOf(e.at, 'month') === '2026-12'));
    const st = __els['#jStats'].innerHTML;
    ok('7-1 월 요약 머리글 — 월 시작 금액 690.00 U · 출금 제외', st.indexOf('월 시작 금액 690.00 U · 출금 제외') >= 0, st.slice(0, 220));
    ok('7-2 월 요약 — 수익률 분모 문구는 사라짐', st.indexOf('수익률 분모') < 0);
    ok('7-3 수익률 값은 그대로 = 100.96 / 690', st.indexOf('+14.6%') >= 0, '');
    jFilter.period = 'week'; jFilter.week = '2026-11-30';
    renderJournalStats(tradeLog.filter(e => periodKeyOf(e.at, 'week') === '2026-11-30'));
    ok('7-4 주 요약 머리글 — 주 시작 금액', __els['#jStats'].innerHTML.indexOf('주 시작 금액 690.00 U · 출금 제외') >= 0, '');
    jFilter.period = 'month';
    const groups = periodGroups(tradeLog);
    const head = jGroupHead(groups[0]);
    ok('7-5 묶음 머리글에 시작 … U 칩', head.indexOf('시작 690.00 U') >= 0, head.slice(0, 260));
    ok('7-6 묶음 머리글 기존 칩 유지', head.indexOf('건') >= 0 && head.indexOf('수익 +101 U') >= 0 && head.indexOf('수익률 +14.6%') >= 0);
    ok('7-7 주 묶음 머리글도 시작 금액', jGroupHead(periodGroups(tradeLog)[0]).indexOf('시작 ') >= 0);

    /* 8) 접기 — 본문만 숨고 머리글 요약은 남는다 */
    reset(); loadJournalOpen();
    jFilter.period = 'month'; jFilter.month = '2026-12';
    jOpenSet('stats', '', false);
    renderJournalStats(tradeLog.filter(e => periodKeyOf(e.at, 'month') === '2026-12'));
    const stc = __els['#jStats'].innerHTML;
    ok('8-1 접힌 요약 — 본문 hidden', stc.indexOf('<div class="jbody" hidden>') >= 0);
    ok('8-2 접힌 요약 — 머리글의 월·시작 금액 남음', stc.indexOf('📅 2026년 12월') >= 0 && stc.indexOf('월 시작 금액 690.00 U') >= 0);
    ok('8-3 접힌 요약 — 머리글에 수익·수익률 칩 남음', stc.indexOf('수익 +101 U') >= 0 && stc.indexOf('수익률 +14.6%') >= 0);
    ok('8-4 접힌 요약 — 버튼은 ▸ 펴기 · aria-expanded=false',
       stc.indexOf('data-jclp="stats" aria-expanded="false"') >= 0 && stc.indexOf('▸ 펴기') >= 0);
    ok('8-5 펼친 요약 — 버튼은 ▾ 접기', (function(){ jOpenSet('stats','',true); renderJournalStats(tradeLog.filter(e => periodKeyOf(e.at,'month') === '2026-12'));
       const s = __els['#jStats'].innerHTML; return s.indexOf('▾ 접기') >= 0 && s.indexOf('<div class="jbody">') >= 0 && s.indexOf('jbody" hidden') < 0; })());
    jOpenSet('pick', '', false);
    renderPeriodPick();
    const pc = __els['#jPick'].innerHTML;
    ok('8-6 접힌 달력 — 그리드만 hidden', pc.indexOf('<div class="jbody" hidden><div class="jpk-grid">') >= 0);
    ok('8-7 접힌 달력 — 해 이동·이번 달 머리글은 남음', pc.indexOf('data-jnav="year-1"') >= 0 && pc.indexOf('이번 달') >= 0 && pc.indexOf('▸ 펴기') >= 0);
    reset(); loadJournalOpen(); jOpenSet('g', '2026-12', false);
    const gHtml = jGroupHtml(periodGroups(tradeLog)[0]);
    ok('8-8 접힌 묶음 — 기록 카드 숨김', gHtml.indexOf('<div class="jbody" hidden>') >= 0 && gHtml.indexOf('data-id="b"') >= 0);
    ok('8-9 접힌 묶음 — 머리글 칩은 남음', gHtml.indexOf('시작 690.00 U') >= 0 && gHtml.indexOf('수익 +101 U') >= 0 && gHtml.indexOf('▸ 펴기') >= 0);

    /* 9) 렌더 재호출·탭 전환·필터 변경에도 유지 */
    jOpenSet('g', '2026-12', false);
    __renders = 0;
    renderJournal(); renderJournal(); renderJournal();
    ok('9-1 renderJournal 재호출 3번에도 접힘 유지', jOpenOf('g','2026-12') === false && savedObj().groups['2026-12'] === false, __renders);
    jFilter.period = 'week'; jFilter.week = '2026-12-01'; renderJournal();
    jFilter.period = 'all'; renderJournal();    jFilter.period = 'month'; jFilter.month = '2027-01'; renderJournal();
    jFilter.result = 'win'; jFilter.sym = 'BTCUSDT'; renderJournal();
    ok('9-2 탭·필터를 바꿔도 접힘 유지', jOpenOf('g','2026-12') === false);
    reset(); loadJournalOpen();
    ok('9-3 새로 열어도(복원) 접힘 유지', jOpenOf('g','2026-12') === false);
    jOpenSet('g', '2026-12', true);

    /* 10) 토글 배선 */
    reset(); loadJournalOpen();
    toggleJournalOpen('stats');
    ok('10-1 토글 — stats 접힘', jOpenOf('stats') === false && savedObj().stats === false, LS['maeyo.journal.open.v1']);
    toggleJournalOpen('stats');
    ok('10-2 토글 — 다시 펴짐', jOpenOf('stats') === true);
    toggleJournalOpen('g:2026-12');
    ok('10-3 토글 — 기간 묶음 키', jOpenOf('g','2026-12') === false);
    toggleJournalOpen('g:');
    const before = JSON.stringify(jOpen);
    toggleJournalOpen('nope');
    ok('10-4 모르는 값은 무시', JSON.stringify(jOpen) === before);
  } catch (e) {
    out.push({ name: '예외', pass: false, extra: String(e) + ' || ' + String(e && e.stack || '') });
  }
  return out;
};
"""

import quickjs

JS = PRELUDE + PERIOD + PERIODCARDS + STATS + PICKR + DRIVER
ctx = quickjs.Context()
ctx.set_memory_limit(200 * 1024 * 1024)
ctx.eval(JS)
res = json.loads(ctx.eval('JSON.stringify(__run())'))
for r in res:
    ok(r['name'], r['pass'], r.get('extra', ''))

# ---------------------------------------------------------------- C. 실제 브라우저 (SKIP 가능)
def browser_tests():
    if importlib.util.find_spec('playwright') is None:
        print('SKIP 브라우저 부분 — playwright 없음')
        return
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:  # pragma: no cover
        print('SKIP 브라우저 부분 — playwright 불러오기 실패:', e)
        return
    import threading, http.server, functools, socketserver, os, glob

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    # 이 작업실의 크롬은 시스템 라이브러리를 workspace/.libs 에서 찾습니다(없는 환경이면 기본 경로)
    for lib in ('/workspace/.libs', os.path.join('..', '.libs')):
        if os.path.isdir(lib):
            os.environ['LD_LIBRARY_PATH'] = lib + ((':' + os.environ['LD_LIBRARY_PATH']) if os.environ.get('LD_LIBRARY_PATH') else '')
            break
    shells = glob.glob(os.path.expanduser(os.path.join(
        '~', '.cache', 'ms-playwright', 'chromium_headless_shell-*', 'chrome-headless-shell-linux64', 'chrome-headless-shell')))

    def launch(p):
        for kw in [{}] + [dict(executable_path=c, args=['--no-sandbox', '--disable-dev-shm-usage']) for c in shells]:
            try:
                return p.chromium.launch(**kw)
            except Exception:
                continue
        return None

    srv = socketserver.TCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory='.'))
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:%d/index.html' % port
    # 시트 동기화만 끈 사본을 내려 줍니다 — 구글 시트에 아무것도 쓰지 않는 격리 검증
    patched = re.sub(r"const SYNC_URL = '[^']*';", "const SYNC_URL = '';", HTML, count=1)
    assert "const SYNC_URL = '';" in patched, 'SYNC_URL 패치 실패'
    # 기간 묶음이 항상 나오도록 «오늘 1건 + 40일 전 1건» 기록을 미리 심습니다(이 기기 저장소)
    seed_js = """
      const now = Date.now();
      const rec = (id, at, roe, pnl) => ({ id, sym:'BTCUSDT', side:'long', at, status:'closed', roe, pnl,
        margin:500, entry:100, lev:5, t1:110, stop:95, exitAt:at+3600e3 });
      localStorage.setItem('maeyo.tradeLog.v1', JSON.stringify([rec('c1', now-3600e3, 12, 60), rec('c2', now-40*86400e3, -5, -30)]));
    """
    try:
        with sync_playwright() as p:
            browser = launch(p)
            if browser is None:
                print('SKIP 브라우저 부분 — 크롬 실행 불가')
                return
            ctxb = browser.new_context(viewport={'width': 390, 'height': 844})
            ctxb.route('**/index.html*', lambda r: r.fulfill(status=200, content_type='text/html; charset=utf-8', body=patched))
            ctxb.add_init_script(seed_js)
            page = ctxb.new_page()
            errs = []
            page.on('pageerror', lambda e: errs.append(str(e)))
            page.goto(url, wait_until='domcontentloaded')
            page.wait_for_timeout(900)
            # 해제 — 비밀번호 원문 없이 digest 를 기대 해시로 바꿔 끼웁니다(잠금 테스트와 같은 방식)
            page.evaluate("""()=>{const hex=window.SOND_LOCK_HASH;
              const b=new Uint8Array(hex.match(/../g).map(h=>parseInt(h,16)));
              Object.defineProperty(crypto,'subtle',{configurable:true,value:{digest:async()=>b.buffer}});}""")
            page.fill('#lockInput', 'TEST-ONLY')
            page.click('#lockSubmit')
            page.wait_for_timeout(400)
            page.click('#pgJournal')
            page.wait_for_timeout(500)
            page.click('[data-jperiod="month"]')
            page.wait_for_timeout(300)
            page.click('[data-jnow="month"]')
            page.wait_for_timeout(400)
            st = page.evaluate("""()=>{
              const groups = document.querySelectorAll('#jList .jgrp');
              const grpBtn = Array.from(groups).map(g => g.querySelectorAll('.jgrp-h .jclp').length);
              const b = document.querySelector('[data-jclp="stats"]');
              const r = b ? b.getBoundingClientRect() : {width:0, height:0};
              return { open: document.querySelectorAll('.jclp').length, groups: groups.length, grpBtn: grpBtn,
                aria: Array.from(document.querySelectorAll('.jclp')).map(x => x.getAttribute('aria-expanded')),
                box: [Math.round(r.width), Math.round(r.height)],
                over: document.documentElement.scrollWidth - document.documentElement.clientWidth,
                saved: localStorage.getItem('maeyo.journal.open.v1') }; }""")
            ok('C1 접기 버튼 — 달력 선택기·요약 카드에 있음', st['open'] >= 2, st['open'])
            ok('C2 기간 묶음이 있으면 묶음마다 버튼 하나', st['groups'] >= 1 and all(n == 1 for n in st['grpBtn']),
               json.dumps([st['groups'], st['grpBtn']]))
            ok('C3 기본은 전부 펼침', set(st['aria']) == {'true'}, st['aria'])
            ok('C4 터치 영역 32px 이상', st['box'][1] >= 32 and st['box'][0] >= 32, st['box'])
            ok('C5 390px 가로 넘침 0', st['over'] == 0, 'over=%d' % st['over'])
            ok('C6 접기 전에는 저장값 없음', st['saved'] is None, st['saved'])
            page.click('[data-jclp="stats"]')
            page.wait_for_timeout(300)
            st = page.evaluate("""()=>({aria:document.querySelector('[data-jclp="stats"]').getAttribute('aria-expanded'),
              hidden: !!document.querySelector('#jStats .jbody[hidden]'),
              head: document.querySelector('#jStats .jstat-h') ? document.querySelector('#jStats .jstat-h').innerText.replace(/\\s+/g,' ').trim() : '',
              saved: localStorage.getItem('maeyo.journal.open.v1')})""")
            ok('C7 눌러서 접힘 — aria-expanded=false · 본문 hidden', st['aria'] == 'false' and st['hidden'], json.dumps(st, ensure_ascii=False))
            ok('C8 접힌 채로 머리글 요약 유지(월 + 시작 금액)', ('월 시작 금액' in st['head']) and ('📅' in st['head']), st['head'])
            ok('C9 접힘 상태를 기기에 저장', st['saved'] is not None and '"stats":false' in st['saved'].replace(' ', ''), st['saved'])
            # 기간 묶음도 접어 봅니다 — 머리글 칩은 남고 카드만 숨는지
            page.click('#jList .jgrp .jclp')
            page.wait_for_timeout(300)
            st = page.evaluate("""()=>{const g=document.querySelector('#jList .jgrp');
              return {hidden: !!g.querySelector('.jbody[hidden]'), cards: g.querySelectorAll('.jcard').length,
                head: g.querySelector('.jgrp-h').innerText.replace(/\\s+/g,' ').trim(),
                saved: localStorage.getItem('maeyo.journal.open.v1')};}""")
            ok('C10 묶음을 접으면 기록 카드만 숨는다', st['hidden'] and st['cards'] >= 1, json.dumps(st, ensure_ascii=False))
            ok('C11 접힌 묶음 머리글에 시작 금액·수익 칩 유지', ('시작 ' in st['head']) and ('수익 ' in st['head']), st['head'])
            page.reload(wait_until='domcontentloaded')
            page.wait_for_timeout(1400)
            st = page.evaluate("""()=>({aria:document.querySelector('[data-jclp="stats"]') ? document.querySelector('[data-jclp="stats"]').getAttribute('aria-expanded') : 'none',
              hidden: !!document.querySelector('#jStats .jbody[hidden]'),
              groupHidden: !!document.querySelector('#jList .jgrp .jbody[hidden]'),
              over: document.documentElement.scrollWidth - document.documentElement.clientWidth})""")
            ok('C12 새로고침해도 접힘 유지(요약·묶음)', st['aria'] == 'false' and st['hidden'] and st['groupHidden'], json.dumps(st))
            ok('C13 새로고침 뒤에도 가로 넘침 0', st['over'] == 0, 'over=%d' % st['over'])
            ok('C14 JS 오류 0', len(errs) == 0, errs[:2])
            browser.close()
    finally:
        srv.shutdown()


browser_tests()

failed = [r for r in out if not r['pass']]
for r in out:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + (('  → ' + r['extra']) if r['extra'] else ''))
print()
print('%d/%d passed' % (len(out) - len(failed), len(out)))
sys.exit(1 if failed else 0)
