#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""거시 3종 스냅샷(fetch_macro.py · data/macro.json · macro-snapshot 워크플로) 테스트 (2026-12-25)

실행: python3 scripts/test-fetch-macro.py   (네트워크 없이)

  · parse_chart — Yahoo chart 응답에서 현재가·전일 종가·시각 (None 종가·현재 봉 포함 처리, 오류 응답)
  · state_of / item_of — 정상 · 주의 · 경보 경계값 (VIX · DXY · US10Y), 전일 대비 %·bp 계산
  · build_snapshot / merge_old — 거시 경보 판정, 못 받은 항목은 기존 값 유지, 아무것도 못 받으면 기존 파일 유지
  · data/macro.json 실제 파일 형식 · .github/workflows/macro-snapshot.yml (하루 4회 cron + 수동 실행 + 커밋·푸시)
"""
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = importlib.util.spec_from_file_location("fetch_macro", os.path.join(ROOT, "scripts", "fetch_macro.py"))
fm = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fm)

PASS = [0]
FAIL = []


def check(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)


def chart(price, closes, mtime=1798142394, tz_ok=True, err=None):
    c = {"result": [{"meta": {"regularMarketPrice": price, "regularMarketTime": mtime},
                     "timestamp": [int(1798000000 + i * 86400) for i in range(len(closes))],
                     "indicators": {"quote": [{"close": closes}]}}]}
    if err:
        c["error"] = err
    return {"chart": c}


# ---------------------------------------------------------------- parse_chart
p, prev, mt = fm.parse_chart(chart(14.82, [24.61, 25.4, 15.68, 14.82, None]))
check(abs(p - 14.82) < 1e-9 and abs(prev - 15.68) < 1e-9, "None 종가·현재 봉 포함 시 전일(15.68)이 틀립니다: %s/%s" % (p, prev))
check(mt == 1798142394, "시세 시각이 그대로가 아닙니다")
p, prev, _ = fm.parse_chart(chart(106.064, [105.92, 106.06]))
check(abs(p - 106.064) < 1e-9 and abs(prev - 105.92) < 1e-9, "현재가가 마지막 종가와 비슷하면 전일은 그 앞 종가여야 합니다: %s" % prev)
p, prev, _ = fm.parse_chart(chart(14.82, [24.61, 25.4, 15.68]))
check(abs(prev - 15.68) < 1e-9, "현재 봉이 종가 배열에 없으면 마지막 종가가 전일이어야 합니다")
p, prev, _ = fm.parse_chart({"chart": {"result": [{"meta": {"regularMarketPrice": 5.0, "chartPreviousClose": 4.8}}]}})
check(abs(prev - 4.8) < 1e-9, "종가 배열이 없으면 chartPreviousClose 를 써야 합니다")
p, prev, _ = fm.parse_chart({"chart": {"result": [{"meta": {}, "indicators": {"quote": [{"close": [46100.0, 46500.0]}]}}]}})
check(abs(p - 46500.0) < 1e-9, "regularMarketPrice 가 없으면 마지막 종가를 현재가로")
for bad in ({"chart": {"result": []}}, {"chart": {"error": {"description": "Not Found"}}}, {}, "x", {"chart": {"result": [{"meta": {"regularMarketPrice": 0}}]}}):
    try:
        fm.parse_chart(bad)
        check(False, "형식 오류인데 예외가 나지 않았습니다: %r" % (bad,))
    except ValueError:
        check(True, "")

# ---------------------------------------------------------------- state_of 경계
cases = [
    ("VIX", 14.82, -5.5, -86, "ok"), ("VIX", 19.99, 1.0, 0, "ok"),
    ("VIX", 20.0, 0.0, 0, "warn"), ("VIX", 19.0, 8.0, 0, "warn"),
    ("VIX", 24.9, 14.9, 0, "warn"), ("VIX", 25.0, 0.0, 0, "alert"), ("VIX", 19.0, 15.0, 0, "alert"),
    ("DXY", 104.0, 0.1, 0, "ok"), ("DXY", 105.0, 0.0, 0, "warn"), ("DXY", 104.0, 0.4, 0, "warn"),
    ("DXY", 106.9, 0.79, 0, "warn"), ("DXY", 107.0, 0.0, 0, "alert"), ("DXY", 106.0, 0.8, 0, "alert"),
    ("US10Y", 4.5, 1.0, 0, "ok"), ("US10Y", 4.8, 0.0, 0, "warn"), ("US10Y", 4.5, 0.0, 5.0, "warn"),
    ("US10Y", 5.19, 0.0, 9.9, "warn"), ("US10Y", 5.2, 0.0, 0, "alert"), ("US10Y", 5.0, 0.0, 10.0, "alert"),
]
for key, v, chg, bp, exp in cases:
    got = fm.state_of(key, v, chg, bp)
    check(got == exp, "state_of(%s, %s, %s%%, %sbp) = %s (기대 %s)" % (key, v, chg, bp, got, exp))
check(fm.state_of("US10Y", 4.5, 20.0, 0) == "ok", "US10Y 는 % 급등이 아니라 bp 로 봅니다")

# ---------------------------------------------------------------- item_of
it = fm.item_of("US10Y", 5.028, 5.028, 1798142394)
check(abs(it["bp"]) < 1e-9 and it["state"] == "warn", "US10Y 5.028(전일 5.028, 0bp) = 주의(고금리)")
check(it["asof"] and it["asof"].startswith("2026-12-25T"), "갱신 시각이 KST ISO 형식이 아닙니다: %s" % it["asof"])
it = fm.item_of("VIX", 14.82, 15.68)
check(abs(it["change_pct"] - (-5.485)) < 0.01 and it["state"] == "ok" and it["state_kr"] == "정상", "VIX 전일 대비 %% 계산이 틀립니다: %s" % it)
it = fm.item_of("DXY", 108.0, 106.0)
check(abs(it["change_pct"] - 1.887) < 0.01 and it["state"] == "alert" and it["state_kr"] == "경보", "DXY 108 = 경보/경보 계산이 틀립니다")
check(all(k in it for k in ("symbol", "label", "sub", "value", "prev", "change_pct", "bp", "state", "state_kr", "rule", "asof")), "item 필드가 빠졌습니다")

# ---------------------------------------------------------------- build_snapshot
charts = {
    "VIX": chart(14.82, [24.61, 15.68, 14.82, None]),
    "DXY": chart(106.064, [106.37, 106.064]),
    "US10Y": chart(5.028, [5.011, 5.028]),
}
snap = fm.build_snapshot(charts)
check(set(snap["items"]) == {"VIX", "DXY", "US10Y"}, "스냅샷 항목이 VIX·DXY·US10Y 가 아닙니다")
check(snap["alert"] is False and snap["alert_keys"] == [], "거시 경보 없음이어야 합니다")
check(snap["warn_keys"] == ["DXY", "US10Y"], "주의권 목록이 DXY·US10Y 가 아닙니다: %s" % snap["warn_keys"])
check(snap["rules"]["VIX"].startswith("≥25") and "15%" in snap["rules"]["VIX"], "VIX 규칙 문구가 틀립니다")
check(snap["source"] and snap["updated_at"].endswith("+09:00"), "출처·갱신 시각 형식이 틀립니다")
snap2 = fm.build_snapshot({"VIX": chart(26.5, [20.0, 26.5]), "DXY": charts["DXY"]})
check(snap2["alert"] is True and snap2["alert_keys"] == ["VIX"], "VIX 26.5 = 거시 경보 여야 합니다")
check("US10Y" in snap2.get("missing", []), "못 받은 항목이 missing 에 없습니다")
snap3 = fm.build_snapshot({"VIX": "broken", "DXY": {"chart": {"result": []}}})
check(snap3["items"] == {} and len(snap3.get("missing", [])) == 3, "깨진 응답은 missing 으로 빠져야 합니다")

# ---------------------------------------------------------------- merge_old (실패 시 기존 값 유지)
old = fm.build_snapshot(charts)
merged = fm.merge_old(fm.build_snapshot({"VIX": chart(26.5, [20.0, 26.5])}), old)
check(set(merged["items"]) == {"VIX", "DXY", "US10Y"}, "못 받은 항목을 기존 값으로 채워야 합니다")
check(merged["items"]["DXY"].get("stale") is True, "기존 값으로 채운 항목에 stale 표시가 없습니다")
check(merged["alert"] is True and merged["alert_keys"] == ["VIX"], "유지한 값 기준으로 경보를 다시 계산해야 합니다")
kept = fm.merge_old(fm.build_snapshot({}), old)
check(set(kept["items"]) == {"VIX", "DXY", "US10Y"} and "kept_at" in kept, "아무것도 못 받으면 기존 스냅샷을 그대로 유지해야 합니다")
check(fm.same_items(old, old) is True and fm.same_items(old, merged) is False, "값 변동 비교(same_items)가 틀립니다")

# ---------------------------------------------------------------- 실제 파일 · 워크플로
macro = json.load(open(os.path.join(ROOT, "data", "macro.json"), encoding="utf-8"))
check(set(macro.get("items", {})) == {"VIX", "DXY", "US10Y"}, "data/macro.json 에 VIX·DXY·US10Y 가 없습니다")
for k in ("VIX", "DXY", "US10Y"):
    m = macro["items"][k]
    check(m["state"] in ("ok", "warn", "alert") and isinstance(m["value"], (int, float)) and m["value"] > 0, "%s 값·상태가 이상합니다" % k)
    check(abs((m["value"] / m["prev"] - 1) * 100 - m["change_pct"]) < 0.01, "%s 전일 대비 %% 가 값과 맞지 않습니다" % k)
check(macro["alert"] == any(macro["items"][k]["state"] == "alert" for k in ("VIX", "DXY", "US10Y")), "macro.json alert 가 항목 상태와 안 맞습니다")
check(macro.get("source", "").startswith("Yahoo"), "macro.json 출처가 Yahoo 가 아닙니다")
check(macro.get("updated_at", "").endswith("+09:00"), "macro.json 갱신 시각이 KST 가 아닙니다")

wf_path = os.path.join(ROOT, ".github", "workflows", "macro-snapshot.yml")
check(os.path.exists(wf_path), ".github/workflows/macro-snapshot.yml 이 없습니다")
wf = open(wf_path, encoding="utf-8").read() if os.path.exists(wf_path) else ""
check("cron:" in wf and "workflow_dispatch:" in wf, "워크플로에 cron·workflow_dispatch 가 없습니다")
cron = [l.strip() for l in wf.splitlines() if l.strip().startswith("- cron:")]
check(len(cron) == 1 and cron[0].count(",") == 3, "cron 이 하루 4회(쉼표 3개)가 아닙니다: %s" % cron)
check("contents: write" in wf, "워크플로에 contents: write 권한이 없습니다")
check("scripts/fetch_macro.py" in wf, "워크플로가 fetch_macro.py 를 부르지 않습니다")
check("data/macro.json" in wf and "git commit" in wf and "git push" in wf, "워크플로가 macro.json 자동 커밋·푸시를 하지 않습니다")
check("actions/checkout@v4" in wf and "setup-python" in wf, "워크플로 체크아웃·파이썬 설정이 없습니다")
src = open(os.path.join(ROOT, "scripts", "fetch_macro.py"), encoding="utf-8").read()
for sym in ("^VIX", "DX-Y.NYB", "^TNX", "query1.finance.yahoo.com"):
    check(sym in src, "fetch_macro.py 에 %s 가 없습니다" % sym)

print("%d/%d passed" % (PASS[0], PASS[0] + len(FAIL)))
for fmsg in FAIL:
    print("  ✗ " + fmsg)
sys.exit(1 if FAIL else 0)
