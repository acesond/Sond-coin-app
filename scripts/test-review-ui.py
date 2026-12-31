#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""화면 정리 테스트 (2026-12-22 점검 후속).

실행: python3 scripts/test-review-ui.py

점검에서 확인한 문제
  · 같은 가설이 한 화면에서 맨 위 판정은 «롱 대기 2/3», 3중 점검은 «만료», 칩은 «2/3 대기»로 엇갈렸다.
  · 화면 글자의 62%가 11px 미만이었고, 칩 바로 아래 9줄짜리 설명 문단이 첫 화면을 차지했다.
  · «(이슈 #108)» 같은 개발 메모가 화면에 그대로 보였다.

확인하는 것
  A) 근거 2/3 + 계획 끝남(손절선 넘음·1차 목표 통과) → 맨 위 판정·설명 줄·칩 이름이 모두 만료/무효
  B) 근거 2/3 + 계획 유효 → 예전처럼 «대기»
  C) 글씨 — 선언된 글자 크기 8px 미만 없음, 설명 문단(.chip-easy·.legend-easy) 11px 이상
  D) 칩 설명은 기본 접힘(<details>, open 없음), 문구는 그대로
  E) 화면에 보이는 곳(주석 밖 HTML·title)에 «이슈 #» 없음
"""
import json
import re
import sys

import quickjs

HTML = open('index.html', encoding='utf-8').read()
rows = []


def ok(name, cond, extra=''):
    rows.append({'name': name, 'pass': bool(cond), 'extra': str(extra)})


def block(start, end):
    i = HTML.find(start)
    j = HTML.find(end, i + 1)
    assert 0 < i < j, start
    return HTML[i:j]


# ── A·B) 판정 문구 ──
STATUS = block('function statusOfAnalysis(a){', '/* 자동 1 판정이 «타점 도달»')
EASY = block('function verdictEasy(a){', 'function watchItems(){')
ctx = quickjs.Context()
ctx.eval(r"""
function isNum(v){ return typeof v === 'number' && isFinite(v); }
function fmtPx(v){ return String(v); }
""" + STATUS + EASY)


def status(n, stage):
    a = {'nSide': n, 'nS': 0, 'nL': n, 'side': 'long', 'zone': {'code': 'mid'}, 'zoneHit': False,
         'gate': {'stage': stage, 'entry': 44300, 'absGap': 1.5}, 'price': 45000}
    return json.loads(ctx.eval('JSON.stringify(statusOfAnalysis(%s))' % json.dumps(a))), ctx.eval('verdictEasy(%s)' % json.dumps(a))


st, easy = status(2, 'expired')
ok('A-1 2/3 + 1차 목표 통과 → 칩 «롱 2/3 만료»', st['label'] == '롱 2/3 만료' and st['level'] == 2, st['label'])
ok('A-2 2/3 + 1차 목표 통과 → 설명 줄도 «진입하지 않습니다»', '1차 목표를 이미 지났습니다' in easy and '기다리는 자리' not in easy, easy)
st, easy = status(2, 'void')
ok('A-3 2/3 + 손절선 넘음 → 칩 «롱 2/3 무효»', st['label'] == '롱 2/3 무효', st['label'])
ok('A-4 2/3 + 손절선 넘음 → 설명 줄 «진입 금지»', '무효' in easy and '진입 금지' in easy, easy)
st, easy = status(2, 'approach')
ok('B-1 2/3 + 계획 유효 → 예전처럼 «롱 2/3 대기»', st['label'] == '롱 2/3 대기', st['label'])
ok('B-2 2/3 + 계획 유효 → «기다리는 자리»', '기다리는 자리' in easy, easy)
st, _ = status(3, 'expired')
ok('B-3 3/3 만료 문구는 그대로', st['label'].startswith('롱 3/3 만료'), st['label'])

head = HTML[HTML.find('  } else if (best === 2) {'):HTML.find('  } else if (best === 1) {')]
ok('A-5 맨 위 판정(best 2)이 gate 만료·무효를 따름',
   "gate.stage === 'void'" in head and "vLabel = '무효'" in head and "gate.stage === 'expired'" in head and "vLabel = '만료'" in head
   and "vLabel = side === 'short' ? '숏 대기' : '롱 대기';" in head, len(head))

# ── C) 글씨 ──
sizes = [float(x) for x in re.findall(r'font-size\s*:\s*([0-9.]+)px', HTML)]
ok('C-1 선언된 글자 크기 8px 미만 없음', min(sizes) >= 8, min(sizes))
under10 = sum(1 for v in sizes if v < 10) / len(sizes)
ok('C-2 10px 미만 선언이 20% 이하(예전 46%)', under10 <= 0.20, round(under10 * 100, 1))


def css_size(sel):
    m = re.search(re.escape(sel) + r'\{[^}]*font-size\s*:\s*([0-9.]+)px', HTML)
    return float(m.group(1)) if m else None


ok('C-3 칩 설명 11px 이상', (css_size('.chip-easy') or 0) >= 11, css_size('.chip-easy'))
ok('C-4 범례 설명 11px 이상', (css_size('.legend-easy') or 0) >= 11, css_size('.legend-easy'))

# ── D) 칩 설명 접힘 ──
m = re.search(r'<details class="chip-easy" id="chipEasy"( open)?><summary>([^<]+)</summary>', HTML)
ok('D-1 칩 설명은 <details> — 기본 접힘', m and m.group(1) is None, m and m.group(0)[:80])
ok('D-2 접힌 제목이 무엇인지 알려 줌', m and '읽는 법' in m.group(2), m and m.group(2))
ok('D-3 설명 문구는 그대로(2027-01-01 진입 가능 먼저 반영)',
   '<b>진입 가능 → 진입 중 포지션(최근 진입 순) → 3/3 타점 도달(손익비 순) → 2/3 대기(손익비 순) → 자동 1 도달(손익비 순) → 바이낸스 선물 24시간 거래대금 순(6종목)</b>' in HTML, '')

# ── E) 화면에 보이는 개발 메모 ──
sc = HTML.find('<script>', HTML.find('</style>'))
static = re.sub(r'<!--.*?-->', '', HTML[:sc], flags=re.S)
static = re.sub(r'<style.*?</style>', '', static, flags=re.S)
ok('E-1 본문 HTML 에 «이슈 #» 없음', '이슈 #' not in static, re.findall(r'.{0,30}이슈 #\d+', static)[:3])
ok('E-2 title 속성에 «이슈 #» 없음', not re.search(r'title="[^"]*이슈 #', HTML), re.findall(r'title="[^"]*이슈 #[^"]*"', HTML)[:2])

fails = [r for r in rows if not r['pass']]
for r in rows:
    print(('PASS ' if r['pass'] else 'FAIL ') + r['name'] + (('  → ' + r['extra']) if r['extra'] not in ('', 'None') else ''))
print(f"\n{len(rows) - len(fails)}/{len(rows)} passed")
sys.exit(1 if fails else 0)
