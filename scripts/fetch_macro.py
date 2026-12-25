#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""손디 코인 웹앱 — 거시 3종(VIX · DXY · US10Y) 스냅샷 생성 (2026-12-25 추가)

웹앱 «🚦 환경 신호등(참고)» 카드의 거시 입력값을 만듭니다.
  · Yahoo Finance chart API (^VIX · DX-Y.NYB · ^TNX) 조회 — 브라우저에서는 CORS 로 막히므로
    피클 3호기 정기 스케줄이 하루 4회 이 스크립트를 돌려 data/macro.json 을 자동 갱신(커밋·푸시)합니다.
  · 웹앱은 fetch('./data/macro.json') 으로 읽기만 하고, 실패하면 안내 문구만 표시합니다(앱 무중단).

계산 (미리보기 v2 와 같은 임계값):
  · VIX   — 경보 ≥25 또는 전일 대비 +15%↑ · 주의 ≥20 또는 +8%↑
  · DXY   — 경보 ≥107 또는 +0.8%↑ · 주의 ≥105 또는 +0.4%↑
  · US10Y — 경보 ≥5.2% 또는 +10bp↑ · 주의 ≥4.8% 또는 +5bp↑
  · 전일 = 바로 전 확정 종가(chart 종가 배열). 현재가가 마지막 종가와 같으면 그 전날 종가를 씁니다.

사용법:
    python3 scripts/fetch_macro.py                 # data/macro.json 갱신 (기본 경로)
    python3 scripts/fetch_macro.py --out data/macro.json
    python3 scripts/fetch_macro.py --print         # 파일을 쓰지 않고 결과만 출력

네트워크 실패: 항목별로 기존 파일의 값을 유지하고, 하나도 못 받았으면 기존 파일을 그대로 두고
  종료 코드 0 (기존 파일조차 없으면 1). 값이 그대로면 파일을 다시 쓰지 않습니다(불필요한 커밋 방지).
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_OUT = os.path.join(ROOT, "data", "macro.json")
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
KST = timezone(timedelta(hours=9))
HTTP_TIMEOUT = 20

# key: (Yahoo 심볼, 표시 이름, 부제, 임계값)
RULES = {
    "VIX": {
        "symbol": "^VIX", "label": "VIX", "sub": "변동성 지수",
        "alert_abs": 25.0, "alert_pct": 15.0, "warn_abs": 20.0, "warn_pct": 8.0,
        "rule": "≥25 또는 +15%↑",
    },
    "DXY": {
        "symbol": "DX-Y.NYB", "label": "DXY", "sub": "달러 인덱스",
        "alert_abs": 107.0, "alert_pct": 0.8, "warn_abs": 105.0, "warn_pct": 0.4,
        "rule": "≥107 또는 +0.8%↑",
    },
    "US10Y": {
        "symbol": "^TNX", "label": "미 10년물", "sub": "미 국채 수익률",
        "alert_abs": 5.2, "alert_pct": None, "alert_bp": 10.0,
        "warn_abs": 4.8, "warn_pct": None, "warn_bp": 5.0,
        "rule": "≥5.2% 또는 +10bp↑",
    },
}
ORDER = ["VIX", "DXY", "US10Y"]
STATE_KR = {"ok": "정상", "warn": "주의", "alert": "경보"}


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f != f or f in (float("inf"), float("-inf")):
        return None
    return f


def parse_chart(payload):
    """Yahoo chart 응답 → (현재가, 전일 종가, 시세 시각 epoch 초).

    실패하면 ValueError. 종가 배열의 마지막 값이 현재가와 같으면(장중 현재 봉) 그 앞 종가를 전일로 봅니다.
    """
    if not isinstance(payload, dict):
        raise ValueError("Yahoo 응답이 객체가 아닙니다")
    chart = payload.get("chart") or {}
    if chart.get("error"):
        raise ValueError("Yahoo 오류: %s" % (chart.get("error") or {}).get("description", "unknown"))
    res_list = chart.get("result") or []
    if not res_list or not isinstance(res_list[0], dict):
        raise ValueError("Yahoo 응답에 result 가 없습니다")
    res = res_list[0]
    meta = res.get("meta") or {}
    price = _num(meta.get("regularMarketPrice"))
    quotes = ((res.get("indicators") or {}).get("quote") or [{}])
    closes = quotes[0].get("close") if isinstance(quotes[0], dict) else None
    vals = [v for v in (_num(c) for c in (closes or [])) if v is not None]
    if price is None and vals:
        price = vals[-1]
    if price is None or price <= 0:
        raise ValueError("현재가가 없습니다")
    prev = None
    if len(vals) >= 2 and abs(vals[-1] - price) <= abs(price) * 0.0002:
        prev = vals[-2]
    elif vals:
        prev = vals[-1]
    if prev is None:
        prev = _num(meta.get("chartPreviousClose")) or _num(meta.get("previousClose"))
    if prev is None or prev <= 0:
        prev = price
    mtime = _num(meta.get("regularMarketTime"))
    return price, prev, (int(mtime) if mtime else None)


def state_of(key, value, chg_pct, bp):
    """정상(ok) / 주의(warn) / 경보(alert) — 경보 조건(신호등 입력)이 먼저입니다."""
    r = RULES[key]
    if value >= r["alert_abs"]:
        return "alert"
    if r.get("alert_pct") is not None and chg_pct >= r["alert_pct"]:
        return "alert"
    if r.get("alert_bp") is not None and bp >= r["alert_bp"]:
        return "alert"
    if value >= r["warn_abs"]:
        return "warn"
    if r.get("warn_pct") is not None and chg_pct >= r["warn_pct"]:
        return "warn"
    if r.get("warn_bp") is not None and bp >= r["warn_bp"]:
        return "warn"
    return "ok"


def item_of(key, value, prev, mtime=None):
    """항목 하나의 스냅샷 — 값·전일 대비(%·bp)·상태·갱신 시각."""
    r = RULES[key]
    value = float(value)
    prev = float(prev) if prev else value
    chg_pct = ((value / prev - 1.0) * 100.0) if prev else 0.0
    bp = (value - prev) * 100.0 if prev else 0.0
    st = state_of(key, value, chg_pct, bp)
    asof = None
    if mtime:
        asof = datetime.fromtimestamp(int(mtime), KST).isoformat(timespec="seconds")
    return {
        "symbol": r["symbol"], "label": r["label"], "sub": r["sub"],
        "value": round(value, 4), "prev": round(prev, 4),
        "change_pct": round(chg_pct, 3), "bp": round(bp, 2),
        "state": st, "state_kr": STATE_KR[st],
        "rule": r["rule"], "asof": asof,
    }


def build_snapshot(charts, now=None):
    """charts: {key: Yahoo chart 응답} → macro.json 내용.

    받지 못한 항목(key 누락·형식 오류)은 items 에서 빠지고 missing 에 남습니다.
    """
    now = now or datetime.now(KST)
    items, missing = {}, []
    for key in ORDER:
        if key not in charts:
            missing.append(key)
            continue
        try:
            price, prev, mtime = parse_chart(charts[key])
        except ValueError as e:
            missing.append("%s (%s)" % (key, e))
            continue
        items[key] = item_of(key, price, prev, mtime)
    alert_keys = [k for k in ORDER if items.get(k, {}).get("state") == "alert"]
    warn_keys = [k for k in ORDER if items.get(k, {}).get("state") == "warn"]
    snap = {
        "updated_at": now.isoformat(timespec="seconds"),
        "source": "Yahoo Finance chart API",
        "alert": bool(alert_keys),
        "alert_keys": alert_keys,
        "warn_keys": warn_keys,
        "items": items,
        "rules": {k: RULES[k]["rule"] for k in ORDER},
    }
    if missing:
        snap["missing"] = missing
    return snap


def http_json(url, timeout=HTTP_TIMEOUT):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "application/json",
        "Accept-Language": "en-US,en;q=0.8",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch_charts(log=print):
    charts = {}
    for key in ORDER:
        sym = RULES[key]["symbol"]
        url = "%s%s?range=10d&interval=1d" % (YAHOO, urllib.parse.quote(sym, safe=""))
        try:
            charts[key] = http_json(url)
            price, prev, _ = parse_chart(charts[key])
            log("· %s %s = %s (전일 %s)" % (key, sym, price, prev))
        except Exception as e:  # noqa: BLE001 — 항목별 실패는 기존 값 유지로 이어 갑니다
            log("! %s %s 조회 실패: %s" % (key, sym, str(e)[:120]))
        time.sleep(0.4)
    return charts


def load_existing(path):
    try:
        with open(path, encoding="utf-8") as f:
            j = json.load(f)
        return j if isinstance(j, dict) and isinstance(j.get("items"), dict) else None
    except Exception:  # noqa: BLE001
        return None


def merge_old(snap, old, now=None):
    """이번에 못 받은 항목은 기존 파일의 값으로 채웁니다."""
    if not old:
        return snap
    now = now or datetime.now(KST)
    items = dict(snap.get("items") or {})
    for key in ORDER:
        if key not in items and key in (old.get("items") or {}):
            it = dict(old["items"][key])
            it["stale"] = True
            items[key] = it
    out = dict(snap)
    out["items"] = {k: items[k] for k in ORDER if k in items}
    alert_keys = [k for k in ORDER if out["items"].get(k, {}).get("state") == "alert"]
    warn_keys = [k for k in ORDER if out["items"].get(k, {}).get("state") == "warn"]
    out["alert"] = bool(alert_keys)
    out["alert_keys"] = alert_keys
    out["warn_keys"] = warn_keys
    if not snap.get("items"):
        # 하나도 새로 못 받음 — 기존 파일을 그대로 유지 (갱신 시각도 그대로)
        keep = dict(old)
        keep["kept_at"] = now.isoformat(timespec="seconds")
        return keep
    out.pop("missing", None)
    return out


def same_items(a, b):
    if not a or not b:
        return False
    try:
        return json.dumps(a.get("items"), sort_keys=True, ensure_ascii=False) == \
            json.dumps(b.get("items"), sort_keys=True, ensure_ascii=False)
    except Exception:  # noqa: BLE001
        return False


def main(argv=None):
    ap = argparse.ArgumentParser(description="손디코인 거시 3종(VIX·DXY·US10Y) 스냅샷 생성")
    ap.add_argument("--out", default=DEFAULT_OUT, help="출력 경로 (기본 data/macro.json)")
    ap.add_argument("--print", action="store_true", dest="to_stdout", help="파일 없이 출력만")
    args = ap.parse_args(argv)

    old = load_existing(args.out)
    charts = fetch_charts()
    snap = build_snapshot(charts)
    if not snap["items"]:
        if old:
            print("거시 조회 실패 — 기존 파일 유지: %s" % args.out)
            return 0
        print("거시 조회 실패 — 기존 파일도 없습니다", file=sys.stderr)
        return 1
    out = merge_old(snap, old)
    if old and same_items(out, old) and not out.get("kept_at"):
        out["updated_at"] = old.get("updated_at") or out["updated_at"]
        if json.dumps(out, sort_keys=True, ensure_ascii=False) == json.dumps(old, sort_keys=True, ensure_ascii=False):
            print("변동 없음 — 기존 파일 유지 (%s)" % args.out)
            return 0
    text = json.dumps(out, ensure_ascii=False, indent=2) + "\n"
    if args.to_stdout:
        print(text)
        return 0
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(text)
    st = [k + "=" + out["items"][k]["state"] for k in out["items"]]
    print("저장 %s — %s / 거시 경보 %s" % (args.out, " ".join(st), "있음 " + ",".join(out["alert_keys"]) if out["alert"] else "없음"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
