#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""바이낸스 조회 전용(Read-Only) API → 코인 매매기록 시트 자동 동기화.

하는 일
  1. 바이낸스 선물·현물·자금 지갑에서 실제 잔액을 읽습니다.
     · 선물 지갑 잔액/가용잔액, 미실현 손익      (/fapi/v2/account, /fapi/v2/balance)
     · 진행 중 포지션                             (/fapi/v2/positionRisk)
     · 미체결 주문                                (/fapi/v1/openOrders)
     · 체결 내역(실현 손익)                        (/fapi/v1/income, /fapi/v1/userTrades)
     · 현물 지갑                                  (/api/v3/account)
     · 자금 지갑(펀딩)                             (/sapi/v1/asset/get-funding-asset)
  2. 한 덩어리 스냅샷(JSON)으로 만들어 Apps Script 웹앱에 POST 합니다.
     → 시트에 '바이낸스 · 포지션 · 바이낸스주문 · 체결내역' 탭이 다시 그려집니다.
  3. 앱이 쓰는 매매기록(journal)·예약주문(orders)·자산설정(asset, 초기금액 734)은
     건드리지 않습니다. 이 스크립트는 asset/journal/orders 를 보내지 않습니다.

쓰는 법
  BINANCE_API_KEY / BINANCE_API_SECRET 환경변수 또는 --env-file 파일(KEY=VALUE 줄)로 키를 넣고,

    python3 binance_sync.py --url "<Apps Script 웹앱 URL>"        # 동기화 1회
    python3 binance_sync.py --dump                                # 읽은 값만 사람이 보게 출력
    python3 binance_sync.py --dry-run --json-out snapshot.json     # 시트에 안 쓰고 파일로만
    python3 binance_sync.py --selftest                            # 네트워크 없이 자체 점검

  종료 코드: 0 정상, 2 접속/서명 실패(차단·키 오류), 3 스냅샷을 만들지 못함, 4 시트 전송 실패
  ※ fapi.binance.com 은 미국 IP 에서 HTTP 451 로 막힙니다. 한국 IP(집 PC)에서 실행하세요.

binance.env 에 더 넣을 수 있는 줄 (2026-12-22)
  SYNC_KEY=…            시트 동기화 열쇠(Apps Script setupSyncKey 실행 로그). 시트가 열쇠를 요구하면 꼭 필요합니다.
  GH_DISPATCH_TOKEN=…   GitHub 토큰(이 저장소 Actions 읽기·쓰기만). 있으면 실행할 때마다 coin-alert 알림 점검을
                        바로 깨웁니다 — GitHub 예약 실행은 15분 간격이어도 실제로는 수십 분씩 밀리거나 빠지기 때문입니다.
"""
import argparse
import hashlib
import hmac
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

FAPI = "https://fapi.binance.com"
SAPI_HOST = "https://api.binance.com"
SPOT = "https://api.binance.com"

UA = "sond-coin-app/binance-sync (python)"
REPORT_VERSION = 1

# 알림 점검(coin-alert) 깨우기 — GH_DISPATCH_TOKEN 이 있을 때만
ALERT_REPO = "acesond/Sond-coin-app"
ALERT_WORKFLOW = "coin-alert.yml"

# 동기화 대상 기간·건수 (체결 내역)
DEFAULT_DAYS = 14
MAX_TRADE_SYMBOLS = 12
TRADE_PAGE = 200
MAX_TRADE_ROWS = 300


# ───────────────────────────── HTTP ─────────────────────────────

class Http:
    """얇은 HTTP 래퍼 — 테스트에서 opener 를 바꿔 끼울 수 있게 분리했습니다."""

    def __init__(self, timeout=20.0, opener=None):
        self.timeout = timeout
        self._opener = opener or self._default

    def _default(self, url, method="GET", headers=None, body=None):
        data = None
        if body is not None:
            data = body.encode("utf-8") if isinstance(body, str) else body
        req = urllib.request.Request(url, data=data, method=method,
                                     headers=headers or {})
        req.add_header("User-Agent", UA)
        ctx = ssl.create_default_context()
        with urllib.request.urlopen(req, timeout=self.timeout, context=ctx) as r:
            return r.status, r.read().decode("utf-8", "replace")

    def __call__(self, url, method="GET", headers=None, body=None):
        return self._opener(url, method, headers, body)


class BinanceError(Exception):
    def __init__(self, msg, status=None, code=None):
        Exception.__init__(self, msg)
        self.status = status
        self.code = code


class Binance:
    """조회 전용 서명 클라이언트 (HMAC-SHA256)."""

    def __init__(self, key, secret, http=None, recv_window=10000):
        if not key or not secret:
            raise BinanceError("API 키/시크릿이 없습니다.")
        self.key = key
        self.secret = secret
        self.http = http or Http()
        self.recv_window = recv_window
        self._offset = 0
        self._prices = {}

    # ── 서명 ──
    def _sign(self, query):
        return hmac.new(self.secret.encode("utf-8"), query.encode("utf-8"),
                        hashlib.sha256).hexdigest()

    def _call(self, base, path, params=None, signed=True, method="GET"):
        params = dict(params or {})
        if signed:
            params["timestamp"] = int(time.time() * 1000) + self._offset
            params["recvWindow"] = self.recv_window
        query = urllib.parse.urlencode(params, doseq=True)
        if signed:
            query = (query + "&" if query else "") + "signature=" + self._sign(query)
        url = base + path + (("?" + query) if query and method == "GET" else "")
        headers = {}
        if signed:
            headers["X-MBX-APIKEY"] = self.key
        body = None
        if method != "GET":
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            body = query
        try:
            status, text = self.http(url, method, headers, body)
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "replace")
            except Exception:  # noqa: BLE001
                pass
            raise BinanceError("HTTP %s %s %s" % (e.code, path, detail[:300]), e.code,
                               _err_code(detail))
        except Exception as e:  # noqa: BLE001  (URLError, timeout 등)
            raise BinanceError("%s %s" % (type(e).__name__, e), None, None)
        try:
            return json.loads(text)
        except Exception:  # noqa: BLE001
            raise BinanceError("JSON 아님 %s: %s" % (path, text[:200]))

    # ── 시각 보정 ──
    def sync_time(self):
        t0 = time.time()
        d = self._call(FAPI, "/fapi/v1/time", {}, signed=False)
        t1 = time.time()
        server = int(d.get("serverTime") or 0)
        if server:
            self._offset = server - int((t0 + t1) / 2 * 1000)
        return self._offset

    # ── 선물 ──
    def futures_account(self):
        return self._call(FAPI, "/fapi/v2/account")

    def futures_balance(self):
        return self._call(FAPI, "/fapi/v2/balance")

    def position_risk(self):
        return self._call(FAPI, "/fapi/v2/positionRisk")

    def open_orders(self):
        return self._call(FAPI, "/fapi/v1/openOrders")

    def income(self, start_ms, income_type=None, limit=1000):
        p = {"startTime": int(start_ms), "limit": limit}
        if income_type:
            p["incomeType"] = income_type
        return self._call(FAPI, "/fapi/v1/income", p)

    def user_trades(self, symbol, start_ms=None, limit=TRADE_PAGE, from_id=None):
        """체결 1페이지. fromId 를 주면 그 다음부터, 아니면 startTime 부터(오래된 것부터)."""
        p = {"symbol": symbol, "limit": limit}
        if from_id is not None:
            p["fromId"] = int(from_id)
        else:
            p["startTime"] = int(start_ms)
        return self._call(FAPI, "/fapi/v1/userTrades", p)

    def user_trades_all(self, symbol, start_ms, limit=TRADE_PAGE, max_pages=6):
        """startTime 이후 체결을 끝까지(페이지 최대 max_pages) 모읍니다.

        userTrades 는 startTime 부터 '오래된 순'으로 limit 개만 주기 때문에, 한 번만 부르면
        거래가 많은 종목은 최근 체결이 잘립니다. 마지막 id 다음부터 이어 받아 채웁니다."""
        out = []
        from_id = None
        for _ in range(max_pages):
            rows = self.user_trades(symbol, start_ms, limit=limit, from_id=from_id) or []
            if not rows:
                break
            out.extend(rows)
            if len(rows) < limit:
                break
            from_id = int(rows[-1].get("id") or 0) + 1
        return out

    def futures_prices(self):
        rows = self._call(FAPI, "/fapi/v1/ticker/price", {}, signed=False)
        out = {}
        for r in rows or []:
            s = r.get("symbol") or ""
            if s.endswith("USDT"):
                try:
                    out[s[:-4]] = float(r["price"])
                except Exception:  # noqa: BLE001
                    pass
        return out

    # ── 현물·자금 ──
    def spot_account(self):
        return self._call(SPOT, "/api/v3/account")

    def spot_prices(self):
        rows = self._call(SPOT, "/api/v3/ticker/price", {}, signed=False)
        out = {}
        for r in rows or []:
            s = r.get("symbol") or ""
            if s.endswith("USDT"):
                try:
                    out[s[:-4]] = float(r["price"])
                except Exception:  # noqa: BLE001
                    pass
        return out

    def funding_assets(self):
        return self._call(SAPI_HOST, "/sapi/v1/asset/get-funding-asset", {}, method="POST")

    def asset_price(self, asset):
        """자산 → USDT 가격. 선물 시세 우선, 없으면 현물 시세."""
        if asset in ("USDT", "USDC", "BUSD"):
            return 1.0
        if not self._prices:
            self._prices = {"futures": self.futures_prices(), "spot": self.spot_prices()}
        for src in ("futures", "spot"):
            p = (self._prices.get(src) or {}).get(asset)
            if p and p > 0:
                return float(p)
        return 0.0


def _err_code(text):
    try:
        return int(json.loads(text).get("code"))
    except Exception:  # noqa: BLE001
        return None


# ───────────────────────── 스냅샷 만들기 ─────────────────────────

def _f(v, d=0.0):
    try:
        n = float(v)
        return n if n == n and abs(n) != float("inf") else d
    except Exception:  # noqa: BLE001
        return d


def _r(v, n=4):
    return round(_f(v), n)


def build_snapshot(bn, now_ms=None, days=DEFAULT_DAYS, errors=None):
    """바이낸스에서 읽어 시트에 그릴 스냅샷(dict)을 만듭니다. 일부 호출 실패는 errors 에 남깁니다."""
    fetched = int(now_ms if now_ms is not None else time.time() * 1000)
    errors = list(errors or [])
    start_ms = fetched - days * 86400000

    # 1) 선물 계정
    fut = {"wallet": 0.0, "available": 0.0, "unrealized": 0.0, "margin": 0.0,
           "assets": []}
    try:
        acc = bn.futures_account()
        fut["wallet"] = _r(acc.get("totalWalletBalance"), 2)
        fut["unrealized"] = _r(acc.get("totalUnrealizedProfit"), 2)
        fut["margin"] = _r(acc.get("totalMarginBalance"), 2)
        fut["available"] = _r(acc.get("availableBalance"), 2)
    except BinanceError as e:
        errors.append("선물 계정: %s" % e)
    try:
        for b in bn.futures_balance() or []:
            bal = _f(b.get("balance"))
            if abs(bal) < 1e-12:
                continue
            fut["assets"].append({"asset": b.get("asset") or "", "wallet": _r(bal, 8),
                                  "available": _r(b.get("availableBalance"), 8)})
        fut["assets"].sort(key=lambda x: -x["wallet"])
    except BinanceError as e:
        errors.append("선물 잔액: %s" % e)

    # 2) 포지션
    positions = []
    try:
        for p in bn.position_risk() or []:
            amt = _f(p.get("positionAmt"))
            if abs(amt) < 1e-12:
                continue
            entry = _f(p.get("entryPrice"))
            mark = _f(p.get("markPrice"))
            upnl = _f(p.get("unRealizedProfit"))
            lev = _f(p.get("leverage"), 0)
            margin = _f(p.get("isolatedMargin")) or (abs(amt) * mark / lev if lev else 0.0)
            positions.append({
                "sym": p.get("symbol") or "",
                "side": "short" if amt < 0 else "long",
                "qty": _r(abs(amt), 8),
                "entry": _r(entry, 8),
                "mark": _r(mark, 8),
                "notional": _r(abs(amt) * mark, 2),
                "margin": _r(margin, 2),
                "lev": int(lev) if lev else 0,
                "upnl": _r(upnl, 2),
                "roe": _r((upnl / margin * 100) if margin else 0.0, 2),
                "liq": _r(p.get("liquidationPrice"), 8),
                "mode": p.get("marginType") or ("isolated" if _f(p.get("isolated")) else ""),
            })
        positions.sort(key=lambda x: -abs(x["notional"]))
    except BinanceError as e:
        errors.append("포지션: %s" % e)

    # 3) 미체결 주문
    orders = []
    try:
        for o in bn.open_orders() or []:
            orders.append({
                "id": str(o.get("orderId") or ""),
                "sym": o.get("symbol") or "",
                "side": "short" if str(o.get("side")).upper() == "SELL" else "long",
                "type": o.get("type") or "",
                "price": _r(o.get("price"), 8),
                "stop": _r(o.get("stopPrice"), 8),
                "qty": _r(o.get("origQty"), 8),
                "filled": _r(o.get("executedQty"), 8),
                "reduceOnly": bool(o.get("reduceOnly")),
                "status": o.get("status") or "",
                "time": int(o.get("time") or 0),
            })
        orders.sort(key=lambda x: -x["time"])
    except BinanceError as e:
        errors.append("미체결 주문: %s" % e)

    # 4) 체결 내역 — 실현손익이 있는 종목만 골라 userTrades 를 읽습니다.
    incomes = []
    try:
        incomes = bn.income(start_ms, income_type="REALIZED_PNL") or []
    except BinanceError as e:
        errors.append("실현손익: %s" % e)

    syms = []
    for i in incomes:
        s = i.get("symbol") or ""
        if s and s not in syms:
            syms.append(s)
    for p in positions:
        if p["sym"] not in syms:
            syms.append(p["sym"])
    for o in orders:
        if o["sym"] not in syms:
            syms.append(o["sym"])
    syms = syms[:MAX_TRADE_SYMBOLS]

    trades = []
    for s in syms:
        try:
            rows = bn.user_trades_all(s, start_ms) or []
        except BinanceError as e:
            errors.append("체결 %s: %s" % (s, e))
            continue
        for t in rows:
            trades.append({
                "id": "%s-%s" % (s, t.get("id")),
                "sym": s,
                "side": "short" if str(t.get("side")).upper() == "SELL" else "long",
                "price": _r(t.get("price"), 8),
                "qty": _r(t.get("qty"), 8),
                "realizedPnl": _r(t.get("realizedPnl"), 2),
                "commission": _r(t.get("commission"), 6),
                "commissionAsset": t.get("commissionAsset") or "",
                "time": int(t.get("time") or 0),
                "orderId": str(t.get("orderId") or ""),
            })
    trades.sort(key=lambda x: -x["time"])
    trades = trades[:MAX_TRADE_ROWS]

    # 5) 현물 지갑
    spot = {"usdt": 0.0, "value": 0.0, "assets": []}
    try:
        acc = bn.spot_account()
        for b in acc.get("balances") or []:
            free = _f(b.get("free"))
            locked = _f(b.get("locked"))
            tot = free + locked
            if tot <= 0:
                continue
            asset = b.get("asset") or ""
            price = bn.asset_price(asset)
            spot["assets"].append({"asset": asset, "free": _r(free, 8),
                                   "locked": _r(locked, 8),
                                   "value": _r(tot * price, 2)})
            if asset == "USDT":
                spot["usdt"] = _r(tot, 2)
        spot["assets"].sort(key=lambda x: -x["value"])
        spot["value"] = _r(sum(a["value"] for a in spot["assets"]), 2)
    except BinanceError as e:
        errors.append("현물: %s" % e)

    # 6) 자금(펀딩) 지갑
    funding = {"value": 0.0, "assets": []}
    try:
        for a in bn.funding_assets() or []:
            free = _f(a.get("free"))
            locked = _f(a.get("locked"))
            freeze = _f(a.get("freeze"))
            withdrawing = _f(a.get("withdrawing"))
            tot = free + locked + freeze + withdrawing
            if tot <= 0:
                continue
            asset = a.get("asset") or ""
            price = bn.asset_price(asset)
            funding["assets"].append({"asset": asset, "free": _r(free, 8),
                                      "locked": _r(locked + freeze + withdrawing, 8),
                                      "value": _r(tot * price, 2)})
        funding["assets"].sort(key=lambda x: -x["value"])
        funding["value"] = _r(sum(a["value"] for a in funding["assets"]), 2)
    except BinanceError as e:
        errors.append("자금 지갑: %s" % e)

    # 7) 합계
    realized = _r(sum(_f(i.get("income")) for i in incomes), 2)
    total = _r(fut["margin"] + spot["value"] + funding["value"], 2)
    snap = {
        "version": REPORT_VERSION,
        "fetchedAt": fetched,
        "days": days,
        "totals": {
            "totalUsdt": total,
            "futures": fut,
            "spot": spot,
            "funding": funding,
            "realizedPnl": realized,
            "realizedCount": len(incomes),
        },
        "positions": positions,
        "openOrders": orders,
        "trades": trades,
        "errors": errors,
    }
    return snap


class SheetAuthError(BinanceError):
    """시트가 동기화 열쇠를 요구하는데 없거나 틀림 — 다시 보내도 소용없으므로 재시도하지 않습니다."""


def push_snapshot(snap, url, http=None, timeout=30.0, retries=2, sync_key=""):
    """Apps Script 웹앱 action=binance 로 스냅샷을 POST 합니다 (CORS 프리플라이트 회피: text/plain).
    sync_key 가 있으면 본문에 key 로 함께 보냅니다(시트 v4 동기화 열쇠)."""
    http = http or Http(timeout=timeout)
    payload = {"action": "binance", "snapshot": snap}
    if sync_key:
        payload["key"] = sync_key
    body = json.dumps(payload, ensure_ascii=False)
    last = None
    for i in range(retries + 1):
        try:
            status, text = http(url, "POST", {"Content-Type": "text/plain;charset=utf-8"}, body)
            try:
                res = json.loads(text)
            except Exception:  # noqa: BLE001
                raise BinanceError("시트 응답이 JSON 이 아님: %s" % text[:200], status)
            if not res.get("ok"):
                if res.get("error") == "auth" or res.get("reason") == "auth":
                    raise SheetAuthError("시트가 동기화 열쇠를 요구합니다 — binance.env 에 SYNC_KEY=… 줄을 넣으세요"
                                         if not sync_key else "동기화 열쇠가 틀립니다 — binance.env 의 SYNC_KEY 를 새 열쇠로 바꾸세요",
                                         status)
                raise BinanceError("시트 거부: %s" % (res.get("error") or res), status)
            return res
        except SheetAuthError:
            raise
        except Exception as e:  # noqa: BLE001
            last = e
            if i < retries:
                time.sleep(2 + i * 3)
    raise BinanceError("시트 전송 실패: %s" % last, getattr(last, "status", None))


def dispatch_alert(token, repo=ALERT_REPO, workflow=ALERT_WORKFLOW, ref="main", http=None, timeout=15.0):
    """GitHub Actions coin-alert 를 지금 실행시킵니다(workflow_dispatch). 성공 = HTTP 204.
    집 PC 의 10분 스케줄러가 «시계» 역할을 해서, 밀리기 쉬운 GitHub 예약 실행을 보완합니다."""
    http = http or Http(timeout=timeout)
    url = "https://api.github.com/repos/%s/actions/workflows/%s/dispatches" % (repo, workflow)
    headers = {"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json"}
    status, _ = http(url, "POST", headers, json.dumps({"ref": ref}))
    return status


# ───────────────────────── 사람이 보는 요약 ─────────────────────────

def human(snap):
    t = snap["totals"]
    fut, spot, fund = t["futures"], t["spot"], t["funding"]
    lines = []
    lines.append("총자산 %.2f USDT" % t["totalUsdt"])
    lines.append("  선물 지갑 %.2f (가용 %.2f · 미실현 %+.2f)" %
                 (fut["wallet"], fut["available"], fut["unrealized"]))
    lines.append("  현물 %.2f (USDT %.2f)" % (spot["value"], spot["usdt"]))
    lines.append("  자금 지갑 %.2f" % fund["value"])
    lines.append("  실현손익(%d일) %+.2f (%d건)" % (snap["days"], t["realizedPnl"], t["realizedCount"]))
    lines.append("포지션 %d · 미체결 %d · 체결 %d" %
                 (len(snap["positions"]), len(snap["openOrders"]), len(snap["trades"])))
    for p in snap["positions"]:
        lines.append("  P %-10s %-5s %-10s @%-10s now %-10s %6.2fx  upnl %+.2f (%+.2f%%)" %
                     (p["sym"], p["side"], p["qty"], p["entry"], p["mark"], p["lev"] or 0,
                      p["upnl"], p["roe"]))
    for o in snap["openOrders"][:10]:
        lines.append("  O %-10s %-5s %-12s @%-10s qty %-10s %s" %
                     (o["sym"], o["side"], o["type"], o["price"], o["qty"], o["status"]))
    for tr in snap["trades"][:10]:
        lines.append("  T %-10s %-5s %-10s x%-10s pnl %+.2f" %
                     (tr["sym"], tr["side"], tr["price"], tr["qty"], tr["realizedPnl"]))
    if snap["errors"]:
        lines.append("경고: " + " / ".join(snap["errors"]))
    return "\n".join(lines)


def load_env(path):
    out = {}
    if not path:
        return out
    with open(path, "r", encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def selftest():
    """네트워크 없이 스냅샷 조립·서명·전송 본문을 점검합니다."""
    import types

    class FakeBn:
        def futures_account(self):
            return {"totalWalletBalance": "1000.5", "totalUnrealizedProfit": "-12.25",
                    "totalMarginBalance": "988.25", "availableBalance": "420.75"}

        def futures_balance(self):
            return [{"asset": "USDT", "balance": "1000.5", "availableBalance": "420.75"},
                    {"asset": "BNB", "balance": "0", "availableBalance": "0"}]

        def position_risk(self):
            return [{"symbol": "XRPUSDT", "positionAmt": "-300", "entryPrice": "0.9469",
                     "markPrice": "0.9400", "unRealizedProfit": "2.07", "leverage": "5",
                     "isolatedMargin": "0", "liquidationPrice": "1.2", "marginType": "cross"},
                    {"symbol": "BTCUSDT", "positionAmt": "0", "entryPrice": "0"}]

        def open_orders(self):
            return [{"orderId": 111, "symbol": "XRPUSDT", "side": "BUY", "type": "LIMIT",
                     "price": "0.9300", "origQty": "100", "executedQty": "0",
                     "time": 1796000000000, "status": "NEW", "reduceOnly": True, "stopPrice": "0"}]

        def income(self, start_ms, income_type=None, limit=1000):
            return [{"symbol": "XRPUSDT", "income": "-5.5", "time": 1796000000000},
                    {"symbol": "BTCUSDT", "income": "12.0", "time": 1796000001000}]

        def user_trades_all(self, symbol, start_ms, limit=TRADE_PAGE, max_pages=6):
            return self.user_trades(symbol, start_ms)

        def user_trades(self, symbol, start_ms=None, limit=TRADE_PAGE, from_id=None):
            if symbol == "XRPUSDT":
                return [{"id": 9, "side": "SELL", "price": "0.94", "qty": "300",
                         "realizedPnl": "-5.5", "commission": "0.12",
                         "commissionAsset": "USDT", "time": 1796000000000, "orderId": 7}]
            return []

        def spot_account(self):
            return {"balances": [{"asset": "USDT", "free": "50", "locked": "0"},
                                 {"asset": "XRP", "free": "10", "locked": "0"}]}

        def funding_assets(self):
            return [{"asset": "USDT", "free": "25", "locked": "0", "freeze": "0", "withdrawing": "0"}]

        def asset_price(self, asset):
            return {"XRP": 0.94}.get(asset, 1.0 if asset == "USDT" else 0.0)

    snap = build_snapshot(FakeBn(), now_ms=1796169600000)
    assert snap["totals"]["totalUsdt"] == round(988.25 + (50 + 10 * 0.94) + 25, 2), snap["totals"]
    assert len(snap["positions"]) == 1 and snap["positions"][0]["side"] == "short"
    assert snap["positions"][0]["roe"] == round(2.07 / (300 * 0.94 / 5) * 100, 2)
    assert snap["openOrders"][0]["sym"] == "XRPUSDT" and snap["openOrders"][0]["reduceOnly"] is True
    assert snap["totals"]["realizedPnl"] == 6.5 and len(snap["trades"]) == 1
    assert snap["trades"][0]["realizedPnl"] == -5.5
    assert snap["errors"] == []

    # 서명·전송 본문
    bn = Binance("k", "s")
    assert bn._sign("a=1&b=2") == hmac.new(b"s", b"a=1&b=2", hashlib.sha256).hexdigest()
    sent = {}

    def fake_http(url, method="GET", headers=None, body=None):
        sent["url"], sent["method"], sent["body"] = url, method, body
        return 200, json.dumps({"ok": True, "positions": 1})

    res = push_snapshot(snap, "https://example.test/exec", http=fake_http)
    assert res["ok"] is True
    payload = json.loads(sent["body"])
    assert payload["action"] == "binance" and payload["snapshot"]["version"] == REPORT_VERSION
    assert sent["method"] == "POST"
    assert "key" not in payload                      # 열쇠가 없으면 보내지 않음

    push_snapshot(snap, "https://example.test/exec", http=fake_http, sync_key="abc123")
    assert json.loads(sent["body"])["key"] == "abc123"

    def auth_http(url, method="GET", headers=None, body=None):
        sent["n"] = sent.get("n", 0) + 1
        return 200, json.dumps({"ok": False, "error": "auth", "reason": "auth"})

    try:
        push_snapshot(snap, "https://example.test/exec", http=auth_http, sync_key="wrong")
        raise AssertionError("열쇠 오류인데 성공 처리됨")
    except SheetAuthError as e:
        assert "SYNC_KEY" in str(e) and sent["n"] == 1   # 재시도 없이 바로

    def gh_http(url, method="GET", headers=None, body=None):
        sent["gh"] = (url, method, headers, body)
        return 204, ""

    assert dispatch_alert("tok", http=gh_http) == 204
    gh_url, gh_method, gh_headers, gh_body = sent["gh"]
    assert gh_url.endswith("/repos/acesond/Sond-coin-app/actions/workflows/coin-alert.yml/dispatches")
    assert gh_method == "POST" and gh_headers["Authorization"] == "Bearer tok" and json.loads(gh_body) == {"ref": "main"}
    print("selftest ok · 총자산 %.2f USDT · 포지션 %d" %
          (snap["totals"]["totalUsdt"], len(snap["positions"])))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="바이낸스 조회 전용 → 매매기록 시트 동기화")
    ap.add_argument("--env-file", default="", help="KEY=VALUE 줄이 든 파일 (BINANCE_API_KEY 등)")
    ap.add_argument("--key", default=os.environ.get("BINANCE_API_KEY", ""))
    ap.add_argument("--secret", default=os.environ.get("BINANCE_API_SECRET", ""))
    ap.add_argument("--url", default=os.environ.get("COIN_SYNC_URL", ""),
                    help="Apps Script 웹앱 URL (없으면 --dry-run 처럼 동작)")
    ap.add_argument("--state", default="", help="마지막 결과를 남길 JSON 파일")
    ap.add_argument("--days", type=int, default=DEFAULT_DAYS, help="체결 내역 조회 기간(일)")
    ap.add_argument("--timeout", type=float, default=20.0)
    ap.add_argument("--dry-run", action="store_true", help="시트에 쓰지 않음")
    ap.add_argument("--dump", action="store_true", help="사람이 보는 요약 출력")
    ap.add_argument("--json-out", default="", help="스냅샷 JSON 을 파일로도 저장")
    ap.add_argument("--selftest", action="store_true", help="네트워크 없이 자체 점검")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()

    env = load_env(args.env_file)
    sync_key = (env.get("SYNC_KEY", "") or os.environ.get("SYNC_KEY", "")).strip()
    gh_token = (env.get("GH_DISPATCH_TOKEN", "") or os.environ.get("GH_DISPATCH_TOKEN", "")).strip()
    if gh_token and not args.dry_run and not args.dump:
        try:
            st_code = dispatch_alert(gh_token)
            print("알림 점검 깨우기 %s" % ("완료" if st_code == 204 else "응답 %s" % st_code))
        except Exception as e:  # noqa: BLE001
            print("알림 점검 깨우기 실패(토큰 권한·만료 확인): %s" % e, file=sys.stderr)

    key = args.key or env.get("BINANCE_API_KEY", "")
    secret = args.secret or env.get("BINANCE_API_SECRET", "")
    if not key or not secret:
        print("API 키가 없습니다. --env-file 또는 BINANCE_API_KEY/BINANCE_API_SECRET 을 넣으세요.", file=sys.stderr)
        return 2

    http = Http(timeout=args.timeout)
    bn = Binance(key, secret, http=http)
    try:
        bn.sync_time()
    except BinanceError as e:
        print("바이낸스 접속 실패(451 차단·네트워크 확인): %s" % e, file=sys.stderr)
        return 2

    try:
        snap = build_snapshot(bn, days=args.days)
    except BinanceError as e:
        print("스냅샷 실패: %s" % e, file=sys.stderr)
        return 3

    if args.dump:
        print(human(snap))

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(snap, f, ensure_ascii=False, indent=1)

    rc = 0
    if args.url and not args.dry_run:
        try:
            res = push_snapshot(snap, args.url, timeout=max(args.timeout, 25.0), sync_key=sync_key)
            if not args.dump:
                print("시트 동기화 완료 · 총자산 %.2f USDT · 포지션 %d · 미체결 %d · 체결 %d" %
                      (snap["totals"]["totalUsdt"], len(snap["positions"]),
                       len(snap["openOrders"]), len(snap["trades"])))
            if res.get("warn"):
                print("시트 경고: %s" % res["warn"], file=sys.stderr)
        except BinanceError as e:
            print("시트 전송 실패: %s" % e, file=sys.stderr)
            rc = 4
    elif not args.dump:
        print("(dry-run) 총자산 %.2f USDT" % snap["totals"]["totalUsdt"])

    if args.state:
        st = {"lastRunAt": int(time.time() * 1000), "rc": rc,
              "totalUsdt": snap["totals"]["totalUsdt"],
              "positions": len(snap["positions"]), "openOrders": len(snap["openOrders"]),
              "trades": len(snap["trades"]), "errors": snap["errors"]}
        try:
            with open(args.state, "w", encoding="utf-8") as f:
                json.dump(st, f, ensure_ascii=False, indent=1)
        except OSError:
            pass
    return rc


if __name__ == "__main__":
    sys.exit(main())
