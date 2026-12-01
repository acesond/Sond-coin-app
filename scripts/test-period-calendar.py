#!/usr/bin/env python3
"""주별·월별 달력 기간 보기 테스트 — 이슈 #95 (2026-12-01)
   실행: python3 scripts/test-period-calendar.py

   · 요청: 코인에 주별·월별 달력 기준으로 나눠 주고, 고른 달·주의 수익·수익률만 보게
   · 확인하는 것
     1) 달력 경계 — 주는 KST 월요일~일요일, 달은 1일~말일 (월 경계·주 경계·연 경계)
     2) 주차 표기(2026년 11월 5주차 (11/30~12/06)) · 달 이동·해 이동·주 이동
     3) monthWeeks — 그 달 달력에 걸린 주(월요일 키·날짜 배열·달 안 날짜 수)
     4) 기간 집계 — 건수·진행·숭패·숭률·평균 ROE·수수료 차감 순손익 합계
     5) 기간 시작 자산 = 시드 + 그 기간 전 누적 순손익 → 기간 수익률
     6) 기간 탭(전체/월별/주별) 표시 · 고른 기간의 기록만 남기는 periodCards
     7) 달력 선택기 DOM(월 그리드·주 달력·이번 달/이번 주·‹ ›) 와 요약 카드(#jStats) 문구
     8) 390px 가로 넘침 방지 CSS(그리드 minmax(0,1fr) · 줄바꿈) · 탭 순서 전체/월별/주별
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


PERIOD = block('/* ---------- 기간 보기: KST 기준 주(월~일)·월 묶음 ---------- */', 'function journalCards(){', '기간 모듈')
PERIODCARDS = block('/* 기간 탭에서 고른 달·주의 기록만', 'function jSnapHtml(e){', 'periodCards')
STATS = block('function renderJournalStats(cardsArg){', 'function renderPeriodPick(){', '요약 카드')
PICKR = block('function renderPeriodPick(){', 'function renderJournalFilters(){', '달력 선택기 렌더')

# --- 구조(계약) 확인 — 화면이 실제로 새 기간 보기를 쓰는지 ---
JOURNAL = block('<div class="ass-card" id="jAsset"></div>', '<div id="jList"></div>', '매매기록 화면')
assert 'id="jPeriod"' in JOURNAL and 'id="jPick"' in JOURNAL, '달력 선택기 자리가 없습니다'
assert JOURNAL.find('id="jPeriod"') < JOURNAL.find('id="jPick"') < JOURNAL.find('id="jResult"'), '기간 탭 → 선택기 → 결과 필터 순서가 아닙니다'
RENDERJ = block('function renderJournal(){', 'function startMemoEdit(btn){', 'renderJournal')
assert 'periodCards(journalCards())' in RENDERJ, 'renderJournal 이 고른 기간으로 거르지 않습니다'
assert 'renderPeriodStats' not in RENDERJ
BIND = block('function bindJournal(){', 'function rplBarMs(bar){', 'bindJournal')
for attr in ('data-jmonth', 'data-jweek', 'data-jnav', 'data-jnow'):
    assert attr in BIND, 'bindJournal 이 ' + attr + ' 를 처리하지 않습니다'
FILTERS = block('function renderJournalFilters(){', 'function kstYmd(ts){', '기간 탭 렌더')
assert 'renderPeriodPick()' in FILTERS, '기간 탭 렌더가 달력 선택기를 부르지 않습니다'
assert "const JPERIOD = [['all', '전체'], ['month', '월별'], ['week', '주별']]" in HTML, '기간 탭이 전체/월별/주별 순서가 아닙니다'
assert 'JPICK_KEY' in HTML and 'saveJournalPick' in HTML and 'loadJournalPick()' in HTML, '고른 달·주를 기억하지 않습니다'
GROUPHEAD = block('function jGroupHead(g){', 'function journalCards(){', '그룹 헤더')
assert '수익 ' in GROUPHEAD and '수익률 ' in GROUPHEAD, '기간 그룹 헤더에 수익·수익률이 없습니다'
# 390px 가로 넘침 방지 — 그리드 칸이 줄어들고 글자가 줄바꿈된다
assert '.jpk-grid{display:grid; grid-template-columns:repeat(3,minmax(0,1fr))' in HTML, '월 그리드가 좁아지지 않습니다'
assert '.jwk-days{display:grid; grid-template-columns:repeat(7,minmax(0,1fr))' in HTML, '주 달력이 좁아지지 않습니다'
assert '.jwk-f{display:flex; align-items:baseline; gap:4px; flex-wrap:wrap' in HTML, '주 요약 줄이 줄바꿈되지 않습니다'
assert '.jpick[hidden]{display:none}' in HTML, '숨긴 선택기가 자리를 차지합니다'

PRELUDE = r"""
globalThis.window = globalThis;
if (!globalThis.console) globalThis.console = { warn(){}, log(){} };
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function escHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function heldTime(ts){ return isNum(ts) ? '3일 2시간' : '—'; }
function roeTxt(v){ return isNum(v) ? (v > 0 ? '+' : '') + v.toFixed(2) + '%' : '—'; }
function baseAsset(){ return 730; }   /* 기간 계산만 보는 스텁 — 제품 기본 초기 금액(734)과 무관한 고정값 */
function netPnlUsd(e, roe){ return isNum(e && e.pnl) ? e.pnl : NaN; }
let tradeLog = [];
const jFilter = { period:'all', sym:'ALL', result:'all', month:'2026-12', week:'2026-11-30' };
const JRESULT = [['all','전체'],['win','승'],['loss','패'],['open','진행중'],['closed','종료']];
const JRESULT_LABEL = { all:'결과 전체', win:'승', loss:'패', open:'진행중' };
const __els = {};
function El(id){ this.id = id; this.innerHTML = ''; this.hidden = false; }
['#jStats','#jPick'].forEach(s => { __els[s] = new El(s); });
function $(s){ return __els[s] || null; }
function monthBucket(){ return { key:'2026-12', label:'2026년 12월', sub:'' }; }   /* 이번 달 고정 */
function weekBucket(){ return { key:'2026-12-01', label:'2026년 12월 1주차', sub:'(12/01~12/07)' }; }
"""

DRIVER = r"""
globalThis.__run = function(){
  const out = [];
  const ok = (name, cond, extra) => out.push({ name, pass: !!cond, extra: extra === undefined ? '' : String(extra) });
  const KST = s => Date.parse(s + '+09:00');
  const mk = (id, at, status, roe, margin, pnl) => ({ id, sym:'BTCUSDT', at: KST(at), status, roe, margin, pnl, entry:100, lev:5 });
  try {
    /* 1) 달력 경계 — 주는 월요일~일요일 (KST) */
    ok('1-1 2026-11-30(월) 은 11/30 주', weekBucket(KST('2026-11-30T00:00:00')).key === '2026-11-30', weekBucket(KST('2026-11-30T00:00:00')).key);
    ok('1-2 2026-12-06(일) 23:59 도 같은 주', weekBucket(KST('2026-12-06T23:59:59')).key === '2026-11-30', weekBucket(KST('2026-12-06T23:59:59')).key);
    ok('1-3 2026-12-07(월) 00:00 부터 다음 주', weekBucket(KST('2026-12-07T00:00:00')).key === '2026-12-07', weekBucket(KST('2026-12-07T00:00:00')).key);
    const wb = weekBucket(KST('2026-12-02T10:00:00'));
    ok('1-4 주차 표기 2026년 11월 5주차', wb.label === '2026년 11월 5주차', wb.label);
    ok('1-5 주 날짜 범위 (11/30~12/06)', wb.sub === '(11/30~12/06)', wb.sub);
    /* 2) 달력 경계 — 달은 1일~말일 */
    ok('2-1 2026-11-30 23:59 은 11월', monthBucket(KST('2026-11-30T23:59:59')).key === '2026-11', monthBucket(KST('2026-11-30T23:59:59')).key);
    ok('2-2 2026-12-01 00:00 은 12월', monthBucket(KST('2026-12-01T00:00:00')).key === '2026-12', monthBucket(KST('2026-12-01T00:00:00')).key);
    ok('2-3 연 경계 2027-01-01', monthBucket(KST('2027-01-01T00:00:00')).key === '2027-01', monthBucket(KST('2027-01-01T00:00:00')).key);
    ok('2-4 기간 키 — 전체는 all', periodKeyOf(KST('2026-12-02T10:00:00'), 'all') === 'all');
    ok('2-5 기간 키 — 달', periodKeyOf(KST('2026-12-02T10:00:00'), 'month') === '2026-12');
    ok('2-6 기간 키 — 주', periodKeyOf(KST('2026-12-02T10:00:00'), 'week') === '2026-11-30');
    ok('2-7 시각 없으면 빈 키', periodKeyOf(NaN, 'month') === '' && periodKeyOf(null, 'week') === '');

    /* 3) 달 이동 · 해 이동 · 주 이동 */
    ok('3-1 12월 → 다음 달 2027-01', monthKeyShift('2026-12', 1) === '2027-01', monthKeyShift('2026-12', 1));
    ok('3-2 1월 → 이전 달 2025-12', monthKeyShift('2026-01', -1) === '2025-12', monthKeyShift('2026-01', -1));
    ok('3-3 해 이동은 달 유지', yearKeyShift('2026-12', -1) === '2025-12', yearKeyShift('2026-12', -1));
    ok('3-4 연 12개월', monthKeysOfYear(2026).length === 12 && monthKeysOfYear(2026)[0] === '2026-01' && monthKeysOfYear(2026)[11] === '2026-12');
    ok('3-5 주 이동 +1 (연 넘김)', weekKeyShift('2026-12-28', 1) === '2027-01-04', weekKeyShift('2026-12-28', 1));
    ok('3-6 주 이동 -1', weekKeyShift('2026-11-30', -1) === '2026-11-23', weekKeyShift('2026-11-30', -1));
    ok('3-7 달 이름', monthKeyText('2026-12') === '2026년 12월', monthKeyText('2026-12'));

    /* 4) monthWeeks — 그 달 달력에 걸린 주 */
    const dec = monthWeeks('2026-12');
    ok('4-1 2026년 12월은 5줄', dec.length === 5, dec.map(w => w.key).join(','));
    ok('4-2 첫 줄은 11/30 주', dec[0].key === '2026-11-30', dec[0].key);
    ok('4-3 첫 줄은 달 안 날짜 6일(12/1~12/6)', dec[0].inMonth === 6, dec[0].inMonth);
    ok('4-4 첫 줄 날짜 배열 11/30~12/6', dec[0].days[0].d === 30 && dec[0].days[0].inMonth === false && dec[0].days[1].d === 1 && dec[0].days[6].d === 6, JSON.stringify(dec[0].days.map(d => d.d)));
    ok('4-5 마지막 줄은 12/28 주', dec[4].key === '2026-12-28', dec[4].key);
    ok('4-6 마지막 줄 날짜 범위 12/28~1/03', dec[4].range === '12/28~01/03', dec[4].range);
    ok('4-7 주차 이름이 월요일 기준', dec[0].label === '2026년 11월 5주차', dec[0].label);
    const nov = monthWeeks('2026-11');
    ok('4-8 2026년 11월은 6줄(11/1 이 일요일)', nov.length === 6, nov.map(w => w.key).join(','));
    ok('4-9 11월 첫 줄은 달 안 날짜 1일', nov[0].inMonth === 1 && nov[0].days[6].d === 1 && nov[0].days[6].inMonth === true, nov[0].inMonth);
    ok('4-10 2026년 2월(2/1 일요일)은 5줄', monthWeeks('2026-02').length === 5, monthWeeks('2026-02').length);

    /* 5) 기간 집계 */
    tradeLog = [
      mk('a', '2026-11-10T10:00:00', 'closed', 10, 1000, 100),
      mk('b', '2026-11-25T10:00:00', 'closed', -5, 800, -40),
      mk('c', '2026-12-02T10:00:00', 'closed', 8, 500, 40),
      mk('d', '2026-12-09T10:00:00', 'open', NaN, 300, NaN),
      mk('e', '2026-12-15T10:00:00', 'closed', 0, 300, 0)
    ];
    const decCards = tradeLog.filter(e => periodKeyOf(e.at, 'month') === '2026-12');
    const aDec = periodAgg(decCards);
    ok('5-1 12월 거래 3건', aDec.n === 3, aDec.n);
    ok('5-2 12월 종료 2건', aDec.closedN === 2, aDec.closedN);
    ok('5-3 12월 진행 1건', aDec.open === 1, aDec.open);
    ok('5-4 12월 승 1 · 패 0 · 본전 1', aDec.wins === 1 && aDec.loss === 0 && aDec.even === 1, JSON.stringify([aDec.wins, aDec.loss, aDec.even]));
    ok('5-5 12월 승률 100%', aDec.rate === 100, aDec.rate);
    ok('5-6 12월 순손익 +40', aDec.pnl === 40, aDec.pnl);
    ok('5-7 12월 평균 ROE +4%', Math.abs(aDec.avg - 4) < 1e-9, aDec.avg);
    const novAgg = periodAgg(tradeLog.filter(e => periodKeyOf(e.at, 'month') === '2026-11'));
    ok('5-8 11월 순손익 +60 · 승률 50%', novAgg.pnl === 60 && novAgg.rate === 50, JSON.stringify([novAgg.pnl, novAgg.rate]));
    const weekAgg = periodAgg(tradeLog.filter(e => periodKeyOf(e.at, 'week') === '2026-11-30'));
    ok('5-9 11/30 주(12/1~12/6) 순손익 +40', weekAgg.pnl === 40 && weekAgg.n === 1, JSON.stringify([weekAgg.pnl, weekAgg.n]));

    /* 6) 기간 시작 자산과 수익률 */
    ok('6-1 전체 기준 자산 = 초기 시드 730', periodStartAsset('all', '') === 730, periodStartAsset('all', ''));
    ok('6-2 11월 시작 자산 730', periodStartAsset('month', '2026-11') === 730, periodStartAsset('month', '2026-11'));
    ok('6-3 12월 시작 자산 730 + 60 = 790', periodStartAsset('month', '2026-12') === 790, periodStartAsset('month', '2026-12'));
    ok('6-4 12/14 주 시작 자산 730 + 100 = 830', periodStartAsset('week', '2026-12-14') === 830, periodStartAsset('week', '2026-12-14'));
    const sDec = periodSummary(decCards, 'month', '2026-12');
    ok('6-5 12월 수익률 = 40 / 790 = +5.06%', Math.abs(sDec.rate - 40 / 790 * 100) < 1e-9, sDec.rate);
    ok('6-6 11월 수익률 = 60 / 730 = +8.22%', Math.abs(periodSummary(tradeLog.filter(e => periodKeyOf(e.at, 'month') === '2026-11'), 'month', '2026-11').rate - 60 / 730 * 100) < 1e-9);
    ok('6-7 전체 수익률 = 100 / 730 = +13.70%', Math.abs(tradeReturnPct() - 100 / 730 * 100) < 1e-9, tradeReturnPct());
    ok('6-8 본전 주는 0% (기준 자산 있어 0 이 아님)', periodSummary(tradeLog.filter(e => periodKeyOf(e.at, 'week') === '2026-12-14'), 'week', '2026-12-14').rate === 0);
    ok('6-9 기준 자산이 0 이하면 수익률 없음(NaN)', isNaN(rateOfPnl(10, 0)) && isNaN(rateOfPnl(10, -5)) && isNaN(rateOfPnl(NaN, 100)));

    /* 7) 기간 탭 · 고른 기간의 기록만 */
    jFilter.period = 'month'; jFilter.month = '2026-12';
    const picked = periodCards(tradeLog);
    ok('7-1 월별 탭 — 12월 기록 3건만', picked.length === 3 && picked.every(e => periodKeyOf(e.at, 'month') === '2026-12'), picked.map(e => e.id).join(','));
    jFilter.period = 'week'; jFilter.week = '2026-11-30';
    ok('7-2 주별 탭 — 11/30 주 1건만', periodCards(tradeLog).length === 1 && periodCards(tradeLog)[0].id === 'c', periodCards(tradeLog).map(e => e.id).join(','));
    jFilter.period = 'all';
    ok('7-3 전체 탭 — 다 보임', periodCards(tradeLog).length === 5, periodCards(tradeLog).length);
    jFilter.period = 'month'; jFilter.month = '2027-03';
    ok('7-4 기록 없는 달은 빈 목록', periodCards(tradeLog).length === 0, periodCards(tradeLog).length);

    /* 8) 기간 그룹 헤더 — 기간마다 수익·수익률 */
    jFilter.period = 'month';
    const groups = periodGroups(tradeLog);
    ok('8-1 월 그룹 2개(최신 먼저)', groups.length === 2 && groups[0].key === '2026-12', groups.map(g => g.key).join(','));
    ok('8-2 12월 그룹 수익 +40 · 수익률 +5.06%', groups[0].pnl === 40 && Math.abs(groups[0].ret - 40 / 790 * 100) < 1e-9, JSON.stringify([groups[0].pnl, groups[0].ret]));
    ok('8-3 11월 그룹 수익 +60 · 수익률 +8.22%', groups[1].pnl === 60 && Math.abs(groups[1].ret - 60 / 730 * 100) < 1e-9, JSON.stringify([groups[1].pnl, groups[1].ret]));
    const head = jGroupHead(groups[0]);
    ok('8-4 헤더에 수익·수익률 칩', head.indexOf('수익 +40.0 U') >= 0 && head.indexOf('수익률 +5.1%') >= 0, head.slice(0, 260));
    ok('8-5 기간 집계 수 — 주 5 · 달 2', periodCounts().week === 5 && periodCounts().month === 2, JSON.stringify(periodCounts()));

    /* 9) 요약 카드(#jStats) — 고른 기간의 손익·수익률·숭률·건수 */
    jFilter.period = 'month'; jFilter.month = '2026-12';
    renderJournalStats(decCards);
    const st = __els['#jStats'].innerHTML;
    ok('9-1 기간 머리글 2026년 12월', st.indexOf('📅 2026년 12월') >= 0, '');
    ok('9-2 머리글에 월 시작 금액 790.00 · 출금 제외', st.indexOf('월 시작 금액 790.00 U') >= 0 && st.indexOf('출금 제외') >= 0 && st.indexOf('수익률 분모') < 0, '');
    ok('9-3 수익(순손익) +40.0', st.indexOf('수익(순손익)') >= 0 && st.indexOf('+40.0') >= 0, '');
    ok('9-4 수익률 +5.1%', st.indexOf('+5.1%') >= 0, '');
    ok('9-5 승률 100.0% · 1승 0패', st.indexOf('100.0%') >= 0 && st.indexOf('1승 0패') >= 0, '');
    ok('9-6 기간 매매 3건', st.indexOf('기간 매매') >= 0 && st.indexOf('3건') >= 0, '');
    jFilter.period = 'week'; jFilter.week = '2026-12-14';
    renderJournalStats(tradeLog.filter(e => periodKeyOf(e.at, 'week') === '2026-12-14'));
    const stw = __els['#jStats'].innerHTML;
    ok('9-7 주 요약 — 주차 이름 · 날짜 범위', stw.indexOf('2026년 12월 2주차') >= 0 && stw.indexOf('(12/14~12/20)') >= 0, stw.slice(0, 200));
    ok('9-8 주 요약 — 수익률 0.0% (분모 830)', stw.indexOf('0.0%') >= 0 && stw.indexOf('830.00') >= 0, '');
    jFilter.period = 'all';
    renderJournalStats(tradeLog);
    const sta = __els['#jStats'].innerHTML;
    ok('9-9 전체 — 기간 머리글 없음', sta.indexOf('📅') < 0, '');
    ok('9-10 전체 — 초기 시드 730 기준 수익률', sta.indexOf('초기 시드 730.00') >= 0, '');
    ok('9-11 전체 — 총 손익 +100', sta.indexOf('총 손익') >= 0 && sta.indexOf('+100') >= 0, '');

    /* 10) 달력 선택기 — 월 그리드 */
    jFilter.period = 'month'; jFilter.month = '2026-12';
    renderPeriodPick();
    const mp = __els['#jPick'];
    ok('10-1 월별 선택기가 보임', mp.hidden === false, mp.hidden);
    ok('10-2 12개월 칸', (mp.innerHTML.match(/data-jmonth=/g) || []).length === 12, (mp.innerHTML.match(/data-jmonth=/g) || []).length);
    ok('10-3 고른 달이 켜짐', mp.innerHTML.indexOf('class="jmon up on" data-jmonth="2026-12"') >= 0, '');
    ok('10-4 12월 칸에 수익 +40.0', mp.innerHTML.indexOf('data-jmonth="2026-12"') >= 0 && mp.innerHTML.indexOf('+40.0') >= 0, '');
    ok('10-5 11월 칸에 수익 +60.0', mp.innerHTML.indexOf('data-jmonth="2026-11"') >= 0 && mp.innerHTML.indexOf('+60.0') >= 0, '');
    ok('10-6 해 이동·이번 달 버튼', mp.innerHTML.indexOf('data-jnav="year-1"') >= 0 && mp.innerHTML.indexOf('data-jnav="year+1"') >= 0 && mp.innerHTML.indexOf('data-jnow="month"') >= 0, '');
    ok('10-7 2026년 표시', mp.innerHTML.indexOf('2026년') >= 0, '');

    /* 11) 달력 선택기 — 주 달력 */
    jFilter.period = 'week'; jFilter.week = '2026-11-30';
    renderPeriodPick();
    const wp = __els['#jPick'];
    ok('11-1 주별 선택기가 보임', wp.hidden === false, wp.hidden);
    ok('11-2 월~일 요일 머리글', wp.innerHTML.indexOf('jwk-wd') >= 0 && wp.innerHTML.indexOf('<span>월</span>') >= 0 && wp.innerHTML.indexOf('<span>일</span>') >= 0, '');
    ok('11-3 고른 주의 달(11월) 달력 6줄', (wp.innerHTML.match(/data-jweek=/g) || []).length === 6 && wp.innerHTML.indexOf('data-jweek="2026-11-02"') >= 0, (wp.innerHTML.match(/data-jweek=/g) || []).length);
    ok('11-4 고른 주가 켜짐', wp.innerHTML.indexOf('class="jwk up on" data-jweek="2026-11-30"') >= 0, '');
    ok('11-5 그 주 수익 +40.0 · 수익률 +5.1%', wp.innerHTML.indexOf('+40.0') >= 0 && wp.innerHTML.indexOf('+5.1%') >= 0, '');
    ok('11-6 이전·다음 주 버튼', wp.innerHTML.indexOf('data-jnav="week-1"') >= 0 && wp.innerHTML.indexOf('data-jnav="week+1"') >= 0 && wp.innerHTML.indexOf('data-jnow="week"') >= 0, '');
    ok('11-7 주 라벨 2026년 11월 5주차', wp.innerHTML.indexOf('2026년 11월 5주차') >= 0, '');
    ok('11-8 기록 없는 주는 기록 없음/진행', wp.innerHTML.indexOf('기록 없음') >= 0, '');
    /* 12) 전체 탭에서는 선택기가 숨는다 */
    jFilter.period = 'all';
    renderPeriodPick();
    ok('12-1 전체 탭에서 선택기 숨김', __els['#jPick'].hidden === true && __els['#jPick'].innerHTML === '', __els['#jPick'].hidden);

    /* 13) 기간 이동 — pickNav·pickNow 계약(함수 존재·분기) */
    ok('13-1 pickNav 가 해·주 이동을 나난다', /s\.indexOf\('year'\) === 0/.test(String(pickNav)) && /s\.indexOf\('week'\) === 0/.test(String(pickNav)), '');
    ok('13-2 pickNow 가 이번 달/이번 주를 고른다', String(pickNow).indexOf('weekBucket(Date.now())') >= 0 && String(pickNow).indexOf('monthBucket(Date.now())') >= 0, '');
  } catch (e) {
    out.push({ name: '예외', pass: false, extra: String(e && e.stack || e) });
  }
  return out;
};
"""

JS = PRELUDE + PERIOD + PERIODCARDS + STATS + PICKR + DRIVER

ctx = quickjs.Context()
ctx.eval(JS)
results = json.loads(ctx.eval('JSON.stringify(__run())'))

failed = [r for r in results if not r['pass']]
for r in results:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + (('  → ' + r['extra']) if r['extra'] else ''))
print()
print('%d/%d passed' % (len(results) - len(failed), len(results)))
sys_exit = 1 if failed else 0
import sys
sys.exit(sys_exit)
