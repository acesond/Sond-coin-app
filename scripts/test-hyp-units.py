#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""가설값 자릿수·사본 일치 테스트 (2026-12-04)

   실행: python3 scripts/test-hyp-units.py

   계기: 2026-12-04 06:45 가설(index.html · scripts/ntfy_alert.py)에서 XRP·BNB·DOGE
   세 종목의 `LEVELS` p 값만 소수점이 빠져 각각 1만 배·10배·10만 배 어긋났고,
   1시간 점검(check.sh)이 「눌림 롱 손절·이탈 경계」 오탐 6건을 냈다.

   확인하는 것
   A) index.html 과 scripts/ntfy_alert.py HYP_DATA 가 같은 값인지
      (LEVELS·ZONE_DEF·WATCH_DEF·DEFAULT_PLANS 는 완전 일치, HYP 는 공유 필드,
       HYP_VERSION 문자열) — 두 파일을 손으로 같이 고치는 구조라 가장 흔한 사고
   B) LEVELS 모든 p 값의 자릿수 — 같은 종목 ZONE_DEF 범위의 0.5~2.0배 안
      (소수점 하나 빠지면 10배 이상 벌어져 바로 잡힘)
   C) 가설 방향·손익비 구조 — 숏 stop>entry>=t1>t2, 롱 stop<entry<=t1<t2
   D) HYP_VER_KEY 저장값과 HYP_VERSION 비교 로직이 남아 있는지(내 수정값 초기화 경로)

   네트워크 없음(정적 검사만).
"""
import importlib.util
import json
import os
import sys

import quickjs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
HTML = open('index.html', encoding='utf-8').read()

n = 0
bad = 0


def ok(cond, name):
    global n, bad
    n += 1
    if cond:
        print('  ✓ %s' % name)
    else:
        bad += 1
        print('  ✗ %s' % name)
    return cond


def block(start, end, label):
    i = HTML.find(start)
    assert i > 0, label + ' 시작점을 찾지 못했습니다'
    j = HTML.find(end, i)
    assert j > i, label + ' 끝점을 찾지 못했습니다'
    return HTML[i:j]


SRC = '\n'.join([
    block('const LEVELS = {', 'const HYP = {', 'LEVELS'),
    block('const HYP = {', '/* 구간 판정 기준', 'HYP'),
    block('const ZONE_DEF = {', '/* 감시선', 'ZONE_DEF'),
    block('const WATCH_DEF = {', 'const DEFAULT_PLANS', 'WATCH_DEF'),
    block('const DEFAULT_PLANS = {', '/* 가설값 버전', 'DEFAULT_PLANS'),
    block("const HYP_VERSION = '", 'const HYP_VER_KEY', 'HYP_VERSION'),
    'globalThis.__out = JSON.stringify({ LEVELS, HYP, ZONE_DEF, WATCH_DEF, DEFAULT_PLANS, HYP_VERSION });',
])
ctx = quickjs.Context()
ctx.eval(SRC)
JS = json.loads(ctx.get('__out'))

spec = importlib.util.spec_from_file_location('ntfy_alert', 'scripts/ntfy_alert.py')
ntfy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ntfy)
HD = ntfy.HYP_DATA

print('1) index.html ↔ scripts/ntfy_alert.py HYP_DATA')
ok(JS['HYP_VERSION'] == HD.get('HYP_VERSION'),
   'HYP_VERSION 같음 (%s)' % JS['HYP_VERSION'])
for key in ('LEVELS', 'ZONE_DEF', 'WATCH_DEF', 'DEFAULT_PLANS'):
    same = JS[key] == HD.get(key)
    detail = ''
    if not same:
        for sym in sorted(set(JS[key]) | set(HD.get(key) or {})):
            if JS[key].get(sym) != (HD.get(key) or {}).get(sym):
                detail = ' — %s' % sym
    ok(same, '%s 값 6종목 완전 일치%s' % (key, detail))

SHARED = ('id', 'kind', 'title', 'tag', 'entry', 'stop', 't1', 't2', 'zone')   # zone = 진입 구간(2026-12-22, 없으면 None)
hyp_bad = []
for sym in JS['HYP']:
    for slot in ('h1', 'h2', 'br'):
        a = {k: JS['HYP'][sym][slot].get(k) for k in SHARED}
        b = {k: (HD.get('HYP', {}).get(sym) or {}).get(slot, {}).get(k) for k in SHARED}
        if a != b:
            hyp_bad.append('%s.%s' % (sym, slot))
ok(not hyp_bad, 'HYP 진입·손절·목표 일치%s' % ('' if not hyp_bad else ' — ' + ', '.join(hyp_bad)))
ok(set(JS['HYP']) == set(HD.get('HYP') or {}),
   'HYP 6종목 구성 일치')

print('2) LEVELS 자릿수 (같은 종목 ZONE_DEF 범위 0.5~2.0배)')
for sym, levels in JS['LEVELS'].items():
    z = JS['ZONE_DEF'].get(sym) or {}
    vals = [float(v) for k, v in z.items() if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not vals:
        ok(False, '%s ZONE_DEF 숫자 없음' % sym)
        continue
    lo, hi = min(vals) * 0.5, max(vals) * 2.0
    off = []
    for lv in levels:
        p = lv.get('p')
        if not isinstance(p, (int, float)) or not (p > 0):
            off.append('%s p 없음' % lv.get('tag'))
        elif not (lo <= p <= hi):
            off.append('%s %s (범위 %.6g~%.6g)' % (lv.get('tag'), p, lo, hi))
    pv = [lv.get('p') for lv in levels]
    ok(not off and len(levels) == 9,
       '%s 레벨 9개·범위 안 (%s)' % (sym, '%s~%s' % (min(pv), max(pv)) if not off else ', '.join(off)))

print('3) 가설 방향·손익비 구조')
for sym, hyps in JS['HYP'].items():
    for slot in ('h1', 'h2', 'br'):
        h = hyps[slot]
        if h['kind'] == 'short':
            good = h['stop'] > h['entry'] >= h['t1'] and h['t1'] > h['t2']
        else:
            good = h['stop'] < h['entry'] <= h['t1'] and h['t1'] < h['t2']
        ok(good, '%s %s %s 손절·목표 방향' % (sym, slot, h['kind']))
        # 진입 구간(피클이 적은 zone) — 있으면 아래 끝 < 위 끝, 진입가가 구간 안, 손절·1차 목표가 구간 밖
        zn = h.get('zone')
        if zn is not None:
            zok = (isinstance(zn, list) and len(zn) == 2 and all(isinstance(v, (int, float)) for v in zn)
                   and 0 < zn[0] < zn[1] and zn[0] <= h['entry'] <= zn[1]
                   and ((h['stop'] < zn[0] and h['t1'] > zn[1]) if h['kind'] == 'long'
                        else (h['stop'] > zn[1] and h['t1'] < zn[0])))
            ok(zok, '%s %s 진입 구간 %s — 진입가 안 · 손절·1차 목표 밖' % (sym, slot, zn))
    # ZONE_DEF·DEFAULT_PLANS 가 가설 1과 같은 좌표인지
    z, p = JS['ZONE_DEF'][sym], JS['DEFAULT_PLANS'][sym]
    h1 = hyps['h1']
    ok(z['stop'] == h1['stop'] and z['short'] == h1['entry'] and z['mid'] == h1['t1'],
       '%s ZONE_DEF == 가설 1' % sym)
    ok(p['entry'] == h1['entry'] and p['stop'] == h1['stop']
       and p['t1'] == h1['t1'] and p['t2'] == h1['t2'], '%s DEFAULT_PLANS == 가설 1' % sym)

print('4) 가설 버전 저장값 비교(내 수정값 초기화 경로)')
ok("const HYP_VER_KEY = 'maeyo.hypver.v1';" in HTML, 'HYP_VER_KEY 정의')
ok('hypResetNotice' in HTML, '버전 불일치 안내 변수 존재')

print('\n%d/%d 통과' % (n - bad, n))
sys.exit(1 if bad else 0)
