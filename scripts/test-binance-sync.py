#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""binance_sync.py 의 서명·오류 처리·스냅샷 조립을 가짜 응답으로 점검합니다.

실행: python3 scripts/test-binance-sync.py     (네트워크를 쓰지 않습니다)

확인하는 것
  · 서명 요청에 X-MBX-APIKEY·timestamp·recvWindow·signature 가 붙는다(HMAC-SHA256).
  · HTTP 451(미국 IP 차단)은 상태코드를 보존한 오류로 올라온다.
  · 일부 엔드포인트가 실패해도 나머지로 스냅샷을 만들고 errors 에 남긴다.
  · 미체결 주문이 reduceOnly·방향·상태 그대로 담긴다.
  · 시트 전송이 한 번 실패해도 재시도로 성공한다.
  · .env 파일(KEY=VALUE) 을 읽는다.
"""
import json
import os
import sys
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import binance_sync as bs  # noqa: E402

OUT = []


def ok(name, cond, extra=''):
    OUT.append((name, bool(cond), str(extra)))


def make_opener(routes, calls):
    """경로별 (status, body) 를 돌려주는 가짜 opener. 451 은 HTTPError 로 만듭니다."""
    def opener(url, method="GET", headers=None, body=None):
        calls.append({"url": url, "method": method, "headers": headers or {}, "body": body})
        path = url.split("?")[0].split("binance.com")[-1]
        item = routes.get(path)
        if item is None:
            raise AssertionError("예상 못한 경로: " + path)
        status, text = item
        if status >= 400:
            raise urllib.error.HTTPError(url, status, "err", {}, __import__("io").BytesIO(text.encode()))
        return status, text
    return opener


def test_signing():
    calls = []
    routes = {"/fapi/v2/account": (200, json.dumps({"totalWalletBalance": "1"}))}
    bn = bs.Binance("KEY123", "SEC456", http=bs.Http(opener=make_opener(routes, calls)))
    bn.futures_account()
    c = calls[-1]
    ok("1-1 URL 에 signature", "signature=" in c["url"], c["url"][:80])
    ok("1-2 X-MBX-APIKEY 헤더", c["headers"].get("X-MBX-APIKEY") == "KEY123")
    ok("1-3 timestamp·recvWindow", "timestamp=" in c["url"] and "recvWindow=10000" in c["url"])


def test_451():
    calls = []
    routes = {"/fapi/v1/time": (451, ""), "/fapi/v2/account": (451, "")}
    bn = bs.Binance("k", "s", http=bs.Http(opener=make_opener(routes, calls)))
    try:
        bn.futures_account()
        ok("2-1 451 이 오류로 올라옴", False)
    except bs.BinanceError as e:
        ok("2-1 451 이 오류로 올라옴", e.status == 451, e)


def test_partial_failure():
    calls = []
    routes = {
        "/fapi/v2/account": (200, json.dumps({
            "totalWalletBalance": "1200.5", "totalUnrealizedProfit": "-12.25",
            "totalMarginBalance": "1188.25", "availableBalance": "420.75"})),
        "/fapi/v2/balance": (200, json.dumps([
            {"asset": "USDT", "balance": "1200.5", "availableBalance": "420.75"}])),
        "/fapi/v2/positionRisk": (200, json.dumps([
            {"symbol": "XRPUSDT", "positionAmt": "-300", "entryPrice": "0.9469", "markPrice": "0.94",
             "unRealizedProfit": "2.07", "leverage": "5", "isolatedMargin": "0",
             "liquidationPrice": "1.2", "marginType": "cross"}])),
        "/fapi/v1/openOrders": (200, json.dumps([
            {"orderId": 111, "symbol": "XRPUSDT", "side": "BUY", "type": "STOP_MARKET",
             "price": "0", "stopPrice": "1.2", "origQty": "300", "executedQty": "0",
             "time": 1796000000000, "status": "NEW", "reduceOnly": True}])),
        "/fapi/v1/income": (200, json.dumps([
            {"symbol": "XRPUSDT", "income": "-5.5", "time": 1796000000000}])),
        "/fapi/v1/userTrades": (200, json.dumps([
            {"id": 9, "side": "SELL", "price": "0.94", "qty": "300", "realizedPnl": "-5.5",
             "commission": "0.12", "commissionAsset": "USDT", "time": 1796000000000, "orderId": 7}])),
        "/api/v3/account": (200, json.dumps({"balances": [
            {"asset": "USDT", "free": "50", "locked": "0"}]})),
        "/sapi/v1/asset/get-funding-asset": (451, ""),   # 자금 지갑만 실패
        "/api/v3/ticker/price": (200, json.dumps([{"symbol": "XRPUSDT", "price": "0.94"}])),
    }
    bn = bs.Binance("k", "s", http=bs.Http(opener=make_opener(routes, calls)))
    snap = bs.build_snapshot(bn, now_ms=1796169600000)
    ok("3-1 자금 지갑 실패는 errors 에", any("자금 지갑" in e for e in snap["errors"]), snap["errors"])
    ok("3-2 나머지로 총자산 계산", snap["totals"]["totalUsdt"] == round(1188.25 + 50, 2), snap["totals"]["totalUsdt"])
    o = snap["openOrders"][0]
    ok("3-3 reduceOnly·방향·발동가", o["reduceOnly"] is True and o["side"] == "long" and o["stop"] == 1.2, o)
    ok("3-4 체결 1건 실현손익", len(snap["trades"]) == 1 and snap["trades"][0]["realizedPnl"] == -5.5)
    ok("3-5 실현손익 합계", snap["totals"]["realizedPnl"] == -5.5)
    ok("3-6 positionRisk 만 호출(중복 없음)", sum(1 for c in calls if "positionRisk" in c["url"]) == 1)


def test_trade_paging():
    """userTrades 는 오래된 순 1000건까지만 주므로 이어 받아 최근 체결까지 모으는지."""
    calls = []

    class PageBn:
        def user_trades(self, symbol, start_ms=None, limit=1000, from_id=None):
            calls.append(from_id)
            if from_id is None:
                return [{"id": i, "price": "1", "qty": "1", "side": "BUY", "time": 1,
                         "realizedPnl": "0", "commission": "0", "commissionAsset": "USDT",
                         "orderId": 1} for i in range(1, 1001)]
            return [{"id": i, "price": "1", "qty": "1", "side": "SELL", "time": 2,
                     "realizedPnl": "1", "commission": "0", "commissionAsset": "USDT",
                     "orderId": 2} for i in range(1001, 1006)]

    bn = bs.Binance("k", "s")
    bn.user_trades = PageBn().user_trades
    rows = bn.user_trades_all("XRPUSDT", 0)
    ok("6-1 두 페이지 합쳐 1005건", len(rows) == 1005, len(rows))
    ok("6-2 두 번째 호출은 fromId=1001", calls[1] == 1001, calls)


def test_push_retry():
    tries = {"n": 0}

    def http(url, method="GET", headers=None, body=None):
        tries["n"] += 1
        if tries["n"] == 1:
            return 500, "boom"
        return 200, json.dumps({"ok": True, "positions": 1})

    snap = {"version": 1, "fetchedAt": 1, "days": 14, "totals": {"totalUsdt": 1},
            "positions": [], "openOrders": [], "trades": [], "errors": []}
    old = bs.time.sleep
    bs.time.sleep = lambda s: None
    try:
        res = bs.push_snapshot(snap, "https://example.test/exec", http=http, retries=2)
        ok("4-1 실패 후 재시도 성공", res.get("ok") is True and tries["n"] == 2, tries["n"])
    finally:
        bs.time.sleep = old


def test_env_file():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".tmp-env-test")
    with open(path, "w", encoding="utf-8") as f:
        f.write("# 주석\nBINANCE_API_KEY = 'AAA'\nBINANCE_API_SECRET=BBB\n빈줄\n")
    try:
        env = bs.load_env(path)
        ok("5-1 env 파일 파싱", env.get("BINANCE_API_KEY") == "AAA" and env.get("BINANCE_API_SECRET") == "BBB", env)
    finally:
        os.remove(path)


def main():
    for t in (test_signing, test_451, test_partial_failure, test_trade_paging, test_push_retry, test_env_file):
        try:
            t()
        except Exception as e:  # noqa: BLE001
            ok(t.__name__ + " 예외", False, "%s: %s" % (type(e).__name__, e))
    fails = [r for r in OUT if not r[1]]
    for name, passed, extra in OUT:
        print(("PASS " if passed else "FAIL ") + name + (("  → " + extra) if extra else ""))
    print("\n%d/%d passed" % (len(OUT) - len(fails), len(OUT)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
