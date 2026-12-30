/**
 * 코인 매매기록 동기화 — Google Apps Script (V8)
 * ──────────────────────────────────────────────────────────────
 * 대상 스프레드시트: "코인 매매기록 동기화"
 *   https://docs.google.com/spreadsheets/d/13U4opKJqUnW06BWhEyeWb7MxHXLt6KvYwQcveew2euI/edit
 *
 * 쓰는 법 (딱 한 번)
 *   1. 시트를 열고  확장 프로그램 → Apps Script   (PC 크롬 권장 — 폰 시트 앱에는 이 메뉴가 없습니다)
 *      · 폰만 있으면 script.google.com → 새 프로젝트에서도 됩니다(아래 SPREADSHEET_ID로 시트를 엽니다)
 *   2. 기본 Code.gs 내용을 모두 지우고 이 파일 전체를 붙여넣기 → 저장(Ctrl+S)
 *   3. 배포 → 새 배포 → 유형 '웹 앱'
 *        · 설명: 매매기록 동기화
 *        · 다음 사용자로 실행: 나
 *        · 액세스 권한: 모든 사용자(Anyone)   ← 폰 브라우저에서 부르려면 필요
 *   4. 배포 후 나오는 '웹 앱 URL'(…/exec)을 복사해 피클에게 전달
 *      → 피클이 웹앱(index.html)의 SYNC_URL 에 넣고 배포합니다.
 *
 * 통신 규칙 (GitHub Pages에서 CORS 프리플라이트 없이 부르기 위한 규칙)
 *   · 읽기(GET)  : <웹앱URL>            → JSON 문자열 그대로 응답
 *                  <웹앱URL>?callback=cb  → JSONP(cb({…})) 로도 응답 (CORS가 막힐 때 보조)
 *   · 쓰기(POST) : <웹앱URL>  Content-Type: text/plain;charset=utf-8
 *                  본문 = JSON 문자열 (application/json 으로 보내면 프리플라이트가 떠서 실패할 수 있음)
 *
 * 시트 구성
 *   · 매매기록   : 사람이 보는 표 (진입일시·종목·방향·진입가·청산가·레버리지·증거금·손익·ROE·결과·메모)
 *   · 요약       : 자산현황 · 매매 요약 · 마지막 동기화 시각
 *   · 출금내역   : 출금 기록 표
 *   · _JournalJSON : (숨김) 매매 1건 = 1행, 앱이 쓰는 원본 JSON
 *   · 예약주문     : (보임) 앱의 미체결 예약주문 표 (지정가·증거금·SL·TP·상태)
 *   · _OrdersJSON  : (숨김) 예약주문 1건 = 1행, 앱이 쓰는 원본 JSON
 *   · _Sync        : (숨김) 자산 설정·수정시각 등 메타 정보
 *   원본은 _JournalJSON + _OrdersJSON + _Sync 이고, 나머지 시트는 매번 원본에서 다시 그려집니다.
 *   (시트에서 직접 고친 표 내용은 다음 동기화 때 원본 값으로 되돌아갑니다.)
 *
 * v2 (2026-11-27 추가): 예약주문(지정가 대기) 동기화
 *   · doGet  pull 응답에 orders(예약주문 배열)·ordersUpdatedAt·orderCount 를 더했습니다. (기존 필드는 그대로)
 *   · doPost save 본문에 orders 배열이 있으면 그것을 예약주문 원본으로 저장합니다.
 *     orders 를 보내지 않는 예전 앱의 저장은 지금 시트에 있는 예약주문을 지우지 않습니다.
 *   · 예약주문은 매매기록(journal)과 완전히 분리돼 있어 승률·자산·매매기록 표에 영향이 없습니다.
 *
 * v3 (2026-11-27 추가): 예약주문 '감시 기준' 보관
 *   · 주문마다 source 필드(manual = 가설 / auto1 = 🤖 자동 1 / custom = 직접 입력)를 같이 저장합니다.
 *     관점 감시(ntfy_alert.py)가 수동 가설선과 자동 1 후보를 섞지 않고 각자 기준으로 판정하려면 필요합니다.
 *   · 값이 없는 예전 주문은 빈 문자열로 두고, 감시 쪽이 지정가·손절가를 가설과 비교해 추정합니다.
 *     (이 코드를 다시 배포하지 않아도 감시는 그대로 동작하고, 배포하면 '감시 기준' 칸이 채워집니다.)
 *
 * v4 (2026-12-22 추가): 동기화 열쇠 — 주소만 알면 누구나 읽고 지우던 문제를 막습니다
 *   · 웹앱 주소가 공개 저장소에 있어서, 열쇠 없이는 누구나 매매기록·자산·출금내역을 읽고 지울 수 있었습니다.
 *   · 편집기에서 setupSyncKey 를 한 번 실행하면 무작위 열쇠를 만들고, 그 지문(SHA-256)만 숨김 시트 _Auth 에 둡니다.
 *     그때부터 열쇠 없는 읽기(GET)·쓰기(POST)는 모두 { ok:false, error:'auth' } 로 거절합니다(ping 만 예외).
 *   · 열쇠를 만들기 전에는 예전처럼 동작합니다 — 앱·스크립트가 먼저 열쇠를 보내게 바꿔 두고, 마지막에 켜는 순서입니다.
 *   · 열쇠를 바꾸려면 setupSyncKey 를 다시 실행(예전 열쇠는 즉시 무효). 급할 때 끄기: disableSyncKey.
 *   · 새 권한이 필요 없습니다(시트·Utilities 만 씀) — 붙여넣고 '배포 관리 → 수정 → 새 버전'이면 주소도 그대로입니다.
 *
 * v5 (2026-12-31 추가): 매매기록 표에 진입근거(P열) — 매매 1건의 기록 JSON 에 있는 basis 값을 사람이 읽는 말로 보여 줍니다
 *   · hyp = «가설», auto1 = «자동 1», direct = «직접 입력», 값이 없으면 빈 칸(예전 기록은 손대지 않아 그대로 빈 칸입니다).
 *   · _JournalJSON 원본은 바꾸지 않고 매매기록 표만 16열로 넓힙니다 — 열쇠·기존 기록은 그대로입니다.
 */

const SCHEMA_VERSION = 2;
const SPREADSHEET_ID = '13U4opKJqUnW06BWhEyeWb7MxHXLt6KvYwQcveew2euI';
const TZ = 'Asia/Seoul';
const DEFAULT_INITIAL = 730;          // 앱의 ASSET_DEFAULT 와 동일

const SHEET_JOURNAL  = '매매기록';
const SHEET_SUMMARY  = '요약';
const SHEET_WITHDRAW = '출금내역';
const SHEET_ORDERS   = '예약주문';
const SHEET_JSON     = '_JournalJSON';
const SHEET_ORDERS_JSON = '_OrdersJSON';
const SHEET_STATE    = '_Sync';

/* 바이낸스 자동 동기화 (scripts/binance_sync.py 가 POST action=binance 로 보냅니다)
   · 앱이 쓰는 매매기록(journal)·예약주문(orders)·자산설정(asset)은 절대 건드리지 않습니다.
   · 원본은 숨김 시트 _BinanceJSON 한 곳이고, 나머지 네 탭은 매번 원본에서 다시 그려집니다. */
const BINANCE_SCHEMA = 1;
const SHEET_BN        = '바이낸스';
const SHEET_BN_POS    = '포지션';
const SHEET_BN_ORD    = '바이낸스주문';
const SHEET_BN_TRADE  = '체결내역';
const SHEET_BN_JSON   = '_BinanceJSON';

/* 동기화 열쇠(v4) — 열쇠 자체는 어디에도 저장하지 않고, 지문(SHA-256 hex)만 숨김 시트 _Auth!B1 에 둡니다. */
const SHEET_AUTH = '_Auth';
const APP_URL = 'https://acesond.github.io/Sond-coin-app/';

const JOURNAL_HEADERS = [
  '번호', '진입일시(KST)', '청산일시(KST)', '종목', '방향', '레버리지',
  '진입가', '청산가', '증거금(USDT)', '손익(USDT)', 'ROE(%)',
  '결과', '청산사유', '메모', '기록ID', '진입근거'
];

const ORDER_HEADERS = [
  '번호', '상태', '등록일시(KST)', '종목', '방향', '종류', '지정가', '증거금(USDT)',
  '레버리지', '주문금액(USDT)', '손절(SL)', 'TP1', 'TP2', '메모', '감시 기준', '주문ID'
];

/* ───────────────────────── HTTP 진입점 ───────────────────────── */

function doGet(e) {
  const cb = e && e.parameter && e.parameter.callback;
  try {
    const action = (e && e.parameter && e.parameter.action) || 'pull';

    const key = e && e.parameter && e.parameter.key;
    const hash = authHash_();                    // '' = 열쇠를 아직 안 만듦(예전처럼 열림)
    const authed = authMatch_(hash, key);

    let payload;
    if (action === 'ping') {
      // 살아 있는지 + 열쇠 검사가 켜져 있는지(auth). 기록 건수·시각은 열쇠가 맞을 때만 알려 줍니다.
      payload = { ok: true, schema: SCHEMA_VERSION, auth: !!hash };
      if (authed) {
        const st0 = readState_();
        payload.updatedAt = st0.updatedAt;
        payload.count = st0.journal.length;
      }
    } else if (!authed) {
      payload = { ok: false, error: 'auth', reason: 'auth' };
    } else if (action === 'pull') {
      const st = readState_();
      payload = {
        ok: true,
        schema: SCHEMA_VERSION,
        updatedAt: st.updatedAt,
        count: st.journal.length,
        journal: st.journal,
        asset: st.asset,
        ordersUpdatedAt: st.ordersUpdatedAt,
        orderCount: st.orders.length,
        orders: st.orders
      };
    } else if (action === 'binance') {
      const snap = readBinance_();
      payload = snap ? { ok: true, schema: BINANCE_SCHEMA, snapshot: snap }
                     : { ok: true, schema: BINANCE_SCHEMA, snapshot: null };
    } else if (action === 'orders') {
      const st = readState_();
      payload = {
        ok: true,
        schema: SCHEMA_VERSION,
        ordersUpdatedAt: st.ordersUpdatedAt,
        orderCount: st.orders.length,
        orders: st.orders
      };
    } else {
      payload = { ok: false, error: 'unknown action: ' + action };
    }

    // JSONP 보조 경로 — 어떤 브라우저에서 CORS가 막혀도 읽기만은 되게
    if (cb && /^[A-Za-z_$][A-Za-z0-9_$.]*$/.test(String(cb))) return jsonp_(String(cb), payload);
    return json_(payload);
  } catch (err) {
    const payload = { ok: false, error: errText_(err) };
    if (cb && /^[A-Za-z_$][A-Za-z0-9_$.]*$/.test(String(cb))) return jsonp_(String(cb), payload);
    return json_(payload);
  }
}

function doPost(e) {
  // 본문 확인·열쇠 검사는 잠금을 잡기 전에 — 열쇠 없는 요청이 잠금을 붙잡아 진짜 저장을 막지 않게
  const body = readBody_(e);
  if (!body) return json_({ ok: false, error: 'JSON 본문을 읽지 못했습니다.' });
  if (!authOk_(body.key)) return json_({ ok: false, error: 'auth', reason: 'auth' });

  const lock = LockService.getScriptLock();
  try {
    if (!lock.tryLock(25000)) return json_({ ok: false, error: 'busy', retry: true });

    const action = body.action || 'save';
    const st = readState_();

    if (action === 'pull' || action === 'get') {
      return json_({ ok: true, schema: SCHEMA_VERSION, updatedAt: st.updatedAt,
                     count: st.journal.length, journal: st.journal, asset: st.asset,
                     ordersUpdatedAt: st.ordersUpdatedAt, orderCount: st.orders.length, orders: st.orders });
    }

    if (action === 'binance') {
      const snap = body.snapshot;
      if (!snap || typeof snap !== 'object' || !snap.totals) {
        return json_({ ok: false, error: 'snapshot 객체가 필요합니다.' });
      }
      // 잠금은 이미 잡혀 있습니다. 앱 데이터(journal/orders/asset)는 읽지도 쓰지도 않습니다.
      writeBinance_(snap);
      renderBinance_(spreadsheet_(), snap);
      return json_({ ok: true, schema: BINANCE_SCHEMA, fetchedAt: numOr_(snap.fetchedAt, 0),
                     positions: (snap.positions || []).length,
                     openOrders: (snap.openOrders || []).length,
                     trades: (snap.trades || []).length,
                     warn: (snap.errors && snap.errors.length) ? String(snap.errors.join(' / ')).slice(0, 200) : '' });
    }

    if (action === 'save' || action === 'replace') {
      if (!Array.isArray(body.journal)) return json_({ ok: false, error: 'journal 배열이 필요합니다.' });

      const base = numOr_(body.baseUpdatedAt, NaN);
      const stale = !body.force && isFinite(base) && st.updatedAt > 0 && st.updatedAt > base + 1500;
      if (stale) {
        // 다른 기기가 먼저 저장했습니다. 덮어쓰지 않고 최신 상태를 돌려줍니다.
        return json_({ ok: false, error: 'stale', reason: 'stale',
                       updatedAt: st.updatedAt, count: st.journal.length,
                       journal: st.journal, asset: st.asset });
      }

      // 예약주문: 이번 저장 본문에 orders 가 있으면 통째로 교체, 없으면(예전 앱) 지금 것을 그대로 둡니다.
      const hasOrders = Array.isArray(body.orders);
      const next = {
        schema: SCHEMA_VERSION,
        updatedAt: Date.now(),
        asset: normalizeAsset_(body.asset),
        journal: sortJournal_(body.journal.map(cleanEntry_).filter(Boolean)),
        orders: hasOrders ? sortOrders_(body.orders.map(cleanOrder_).filter(Boolean)) : st.orders,
        ordersUpdatedAt: hasOrders ? Date.now() : st.ordersUpdatedAt
      };
      writeState_(next);
      return json_({ ok: true, updatedAt: next.updatedAt, count: next.journal.length,
                     journal: next.journal, asset: next.asset,
                     ordersUpdatedAt: next.ordersUpdatedAt, orderCount: next.orders.length, orders: next.orders });
    }

    if (action === 'upsert') {
      const entry = cleanEntry_(body.entry);
      if (!entry) return json_({ ok: false, error: 'entry 객체가 필요합니다.' });

      const journal = st.journal.slice();
      const i = journal.findIndex(x => x.id === entry.id);
      if (i >= 0) journal[i] = entry; else journal.push(entry);

      const next = {
        schema: SCHEMA_VERSION,
        updatedAt: Date.now(),
        asset: body.asset ? normalizeAsset_(body.asset) : st.asset,
        journal: sortJournal_(journal),
        orders: Array.isArray(body.orders) ? sortOrders_(body.orders.map(cleanOrder_).filter(Boolean)) : st.orders,
        ordersUpdatedAt: Array.isArray(body.orders) ? Date.now() : st.ordersUpdatedAt
      };
      writeState_(next);
      return json_({ ok: true, updatedAt: next.updatedAt, count: next.journal.length,
                     journal: next.journal, asset: next.asset,
                     ordersUpdatedAt: next.ordersUpdatedAt, orderCount: next.orders.length, orders: next.orders });
    }

    if (action === 'delete') {
      const ids = (Array.isArray(body.ids) ? body.ids : (body.id ? [body.id] : [])).map(String);
      if (!ids.length) return json_({ ok: false, error: 'ids 배열이 필요합니다.' });

      const next = {
        schema: SCHEMA_VERSION,
        updatedAt: Date.now(),
        asset: body.asset ? normalizeAsset_(body.asset) : st.asset,
        journal: st.journal.filter(x => ids.indexOf(String(x.id)) < 0),
        orders: st.orders,
        ordersUpdatedAt: st.ordersUpdatedAt
      };
      writeState_(next);
      return json_({ ok: true, updatedAt: next.updatedAt, count: next.journal.length,
                     journal: next.journal, asset: next.asset,
                     ordersUpdatedAt: next.ordersUpdatedAt, orderCount: next.orders.length, orders: next.orders });
    }

    if (action === 'asset') {
      const next = {
        schema: SCHEMA_VERSION,
        updatedAt: Date.now(),
        asset: normalizeAsset_(body.asset),
        journal: st.journal,
        orders: st.orders,
        ordersUpdatedAt: st.ordersUpdatedAt
      };
      writeState_(next);
      return json_({ ok: true, updatedAt: next.updatedAt, count: next.journal.length,
                     journal: next.journal, asset: next.asset,
                     ordersUpdatedAt: next.ordersUpdatedAt, orderCount: next.orders.length, orders: next.orders });
    }

    return json_({ ok: false, error: 'unknown action: ' + action });
  } catch (err) {
    return json_({ ok: false, error: errText_(err) });
  } finally {
    try { lock.releaseLock(); } catch (_) {}
  }
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

function jsonp_(cb, obj) {
  return ContentService.createTextOutput(cb + '(' + JSON.stringify(obj) + ');')
    .setMimeType(ContentService.MimeType.JAVASCRIPT);
}

function readBody_(e) {
  let text = '';
  try {
    if (e && e.postData && e.postData.contents) text = e.postData.contents;
  } catch (_) {}
  if (!text && e && e.parameter && e.parameter.payload) text = e.parameter.payload;
  if (!text) return null;
  try { return JSON.parse(text); } catch (_) { return null; }
}

function errText_(err) {
  return String((err && err.message) || err || 'unknown error');
}

/* ───────────────────────── 동기화 열쇠 (v4) ───────────────────────── */

function sha256Hex_(s) {
  const bytes = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, String(s), Utilities.Charset.UTF_8);
  return bytes.map(b => ('0' + ((b + 256) % 256).toString(16)).slice(-2)).join('');
}

/* 저장된 지문 — 없으면 '' (열쇠 검사 꺼짐) */
function authHash_() {
  const sh = spreadsheet_().getSheetByName(SHEET_AUTH);
  if (!sh || sh.getLastRow() < 1) return '';
  return String(sh.getRange(1, 2, 1, 1).getValues()[0][0] || '').trim().toLowerCase();
}

function authMatch_(hash, key) {
  if (!hash) return true;                       // 열쇠를 아직 안 만듦 — 예전처럼 열어 둠
  const k = String(key == null ? '' : key).trim();
  if (!k) return false;
  return sha256Hex_(k) === hash;
}

function authOk_(key) {
  return authMatch_(authHash_(), key);
}

/**
 * 편집기에서 한 번 실행: 위쪽 함수 목록에서 setupSyncKey 를 고르고 ▶ 실행 → 아래 '실행 로그'에 열쇠가 나옵니다.
 * 다시 실행하면 새 열쇠로 바뀌고 예전 열쇠는 바로 거절됩니다.
 */
function setupSyncKey() {
  const key = (Utilities.getUuid() + Utilities.getUuid()).replace(/-/g, '').toLowerCase();
  const ss = spreadsheet_();
  const sh = ensureSheet_(ss, SHEET_AUTH, { hidden: true });
  sh.clearContents();
  sh.getRange(1, 1, 3, 2).setValues([
    ['keySha256', sha256Hex_(key)],
    ['createdAt', fmtTs_(Date.now())],
    ['note', '열쇠 자체는 저장하지 않습니다. 잃어버리면 setupSyncKey 를 다시 실행하세요.']
  ]);
  try { sh.hideSheet(); } catch (_) {}
  Logger.log('=== 동기화 열쇠를 만들었습니다 — 지금부터 열쇠 없는 읽기·쓰기는 거절됩니다 ===');
  Logger.log('열쇠: ' + key);
  Logger.log('① 폰·PC에서 이 링크를 한 번 열기 (그 기기에 열쇠 저장): ' + APP_URL + '#key=' + key);
  Logger.log('② PC binance.env 에 한 줄 추가:  SYNC_KEY=' + key);
  Logger.log('③ GitHub 저장소 Settings → Secrets and variables → Actions → New repository secret  이름: SYNC_KEY');
  Logger.log('④ 피클 예약 작업(check.sh)에도 SYNC_KEY 환경변수로 전달');
  return key;
}

/** 급할 때만: 열쇠 검사를 끕니다(주소만 알면 다시 누구나 읽고 쓸 수 있게 됩니다). */
function disableSyncKey() {
  const sh = spreadsheet_().getSheetByName(SHEET_AUTH);
  if (sh) sh.clearContents();
  Logger.log('동기화 열쇠 검사를 껐습니다. 다시 켜려면 setupSyncKey 를 실행하세요.');
}

/* ───────────────────────── 원본 읽기/쓰기 ───────────────────────── */

function readState_() {
  const ss = spreadsheet_();
  const st = { schema: SCHEMA_VERSION, updatedAt: 0, ordersUpdatedAt: 0,
               asset: normalizeAsset_(null), journal: [], orders: [] };

  const sync = ss.getSheetByName(SHEET_STATE);
  if (sync && sync.getLastRow() > 1) {
    const vals = sync.getRange(2, 1, sync.getLastRow() - 1, 2).getValues();
    const kv = {};
    vals.forEach(r => { if (r[0] !== '' && r[0] != null) kv[String(r[0])] = r[1]; });
    if (kv.updatedAt) st.updatedAt = Number(kv.updatedAt) || 0;
    if (kv.ordersUpdatedAt) st.ordersUpdatedAt = Number(kv.ordersUpdatedAt) || 0;
    if (kv.asset) { try { st.asset = normalizeAsset_(JSON.parse(String(kv.asset))); } catch (_) {} }
  }

  const js = ss.getSheetByName(SHEET_JSON);
  if (js && js.getLastRow() > 1) {
    const vals = js.getRange(2, 1, js.getLastRow() - 1, 2).getValues();
    for (let i = 0; i < vals.length; i++) {
      const raw = vals[i][1];
      if (!raw) continue;
      try {
        const o = JSON.parse(String(raw));
        if (o && o.id) st.journal.push(o);
      } catch (_) { /* 깨진 행은 건너뜀 */ }
    }
  }

  const oj = ss.getSheetByName(SHEET_ORDERS_JSON);
  if (oj && oj.getLastRow() > 1) {
    const vals = oj.getRange(2, 1, oj.getLastRow() - 1, 2).getValues();
    for (let i = 0; i < vals.length; i++) {
      const raw = vals[i][1];
      if (!raw) continue;
      try {
        const o = JSON.parse(String(raw));
        if (o && o.id) st.orders.push(o);
      } catch (_) { /* 깨진 행은 건너뜀 */ }
    }
  }

  st.journal = sortJournal_(st.journal.map(cleanEntry_).filter(Boolean));
  st.orders = sortOrders_(st.orders.map(cleanOrder_).filter(Boolean));
  return st;
}

function writeState_(st) {
  const ss = spreadsheet_();

  // 1) 원본 메타 (_Sync)
  const sync = ensureSheet_(ss, SHEET_STATE, { hidden: true });
  sync.clearContents();
  sync.getRange(1, 1, 1, 2).setValues([['key', 'value']]);
  const orders = Array.isArray(st.orders) ? st.orders : [];
  const meta = [
    ['schema', SCHEMA_VERSION],
    ['updatedAt', st.updatedAt],
    ['ordersUpdatedAt', st.ordersUpdatedAt || 0],
    ['asset', JSON.stringify(st.asset)],
    ['count', st.journal.length],
    ['orderCount', orders.length],
    ['syncedAtKst', fmtTs_(st.updatedAt)]
  ];
  sync.getRange(2, 1, meta.length, 2).setValues(meta);

  // 2) 원본 매매 JSON (_JournalJSON) — 1건 = 1행
  const js = ensureSheet_(ss, SHEET_JSON, { hidden: true });
  const rows = [['id', 'json']];
  st.journal.forEach(e => rows.push([String(e.id), JSON.stringify(e)]));
  js.clearContents();
  js.getRange(1, 1, rows.length, 2).setValues(rows);

  // 3) 예약주문 원본 (_OrdersJSON) — 1건 = 1행
  const oj = ensureSheet_(ss, SHEET_ORDERS_JSON, { hidden: true });
  const orows = [['id', 'json']];
  orders.forEach(o => orows.push([String(o.id), JSON.stringify(o)]));
  oj.clearContents();
  oj.getRange(1, 1, orows.length, 2).setValues(orows);

  // 4) 사람이 보는 시트 다시 그리기
  renderJournal_(ss, st);
  renderWithdrawals_(ss, st);
  renderOrders_(ss, st);
  renderSummary_(ss, st);
}

/* ───────────────────────── 예약주문 표 ───────────────────────── */

function renderOrders_(ss, st) {
  const sh = ensureSheet_(ss, SHEET_ORDERS);
  const list = Array.isArray(st.orders) ? st.orders : [];
  const rows = [ORDER_HEADERS];
  list.forEach((o, i) => {
    rows.push([
      i + 1,
      orderStatusLabel_(o),
      numOr_(o.at, 0) ? fmtTs_(o.at) : '',
      String(o.sym || o.code || ''),
      o.side === 'short' ? '숏' : '롱',
      o.kind === 'add' ? '물타기' : '진입',
      numOr_(o.price, ''),
      numOr_(o.margin, ''),
      numOr_(o.lev, ''),
      numOr_((Number(o.margin) || 0) * (Number(o.lev) || 0), ''),
      numOr_(o.stop, ''),
      numOr_(o.t1, ''),
      numOr_(o.t2, ''),
      String(o.note || ''),
      orderSourceLabel_(o.source),
      String(o.id || '')
    ]);
  });

  sh.clearContents();
  sh.getRange(1, 1, rows.length, ORDER_HEADERS.length).setValues(rows);
  sh.getRange(1, 1, 1, ORDER_HEADERS.length)
    .setFontWeight('bold').setFontColor('#ffffff').setBackground('#0f172a')
    .setHorizontalAlignment('center').setVerticalAlignment('middle');
  sh.setFrozenRows(1);
  [44, 96, 132, 84, 54, 64, 104, 106, 72, 118, 104, 104, 104, 300, 88, 200].forEach((w, i) => sh.setColumnWidth(i + 1, w));
  sh.getRange(2, 1, Math.max(rows.length - 1, 1), 1).setHorizontalAlignment('center');
  sh.getRange(2, 2, Math.max(rows.length - 1, 1), 1).setHorizontalAlignment('center');
  sh.getRange(2, 5, Math.max(rows.length - 1, 1), 2).setHorizontalAlignment('center');
  sh.getRange('A2:A1000').setNumberFormat('0');
  sh.getRange('I2:I1000').setNumberFormat('0');
  sh.getRange('G2:H1000').setNumberFormat('#,##0.00####');
  sh.getRange('J2:J1000').setNumberFormat('#,##0.00');
  sh.getRange('K2:M1000').setNumberFormat('#,##0.00####');
  if (list.length) sh.getRange(2, 1, list.length, ORDER_HEADERS.length).setVerticalAlignment('middle');
}

/* ───────────────────────── 화면용 시트 ───────────────────────── */

function renderJournal_(ss, st) {
  const sh = ensureSheet_(ss, SHEET_JOURNAL);
  const rows = [JOURNAL_HEADERS];
  st.journal.forEach((e, i) => {
    rows.push([
      i + 1,
      numOr_(e.at, 0) ? fmtTs_(e.at) : '',
      e.exitAt ? fmtTs_(e.exitAt) : '',
      String(e.sym || e.code || ''),
      e.side === 'short' ? '숏' : '롱',
      numOr_(e.lev, ''),
      numOr_(e.entry, ''),
      numOr_(e.exitPrice, ''),
      numOr_(e.margin, ''),
      numOr_(pnlOf_(e), ''),
      numOr_(e.roe, ''),
      resultLabel_(e),
      reasonLabel_(e),
      String(e.memo || ''),
      String(e.id || ''),
      entryBasisLabel_(e)
    ]);
  });

  sh.clearContents();
  sh.getRange(1, 1, rows.length, JOURNAL_HEADERS.length).setValues(rows);

  // 서식 (매 동기화 때 다시 입혀 시트가 스스로 복구되게)
  sh.getRange(1, 1, 1, JOURNAL_HEADERS.length)
    .setFontWeight('bold').setFontColor('#ffffff').setBackground('#1f2937')
    .setHorizontalAlignment('center').setVerticalAlignment('middle');
  sh.setFrozenRows(1);
  const widths = [44, 132, 132, 84, 54, 72, 104, 104, 106, 104, 78, 78, 210, 330, 200, 96];
  widths.forEach((w, i) => sh.setColumnWidth(i + 1, w));
  sh.getRange(2, 1, Math.max(rows.length - 1, 1), 1).setHorizontalAlignment('center');
  sh.getRange(2, 5, Math.max(rows.length - 1, 1), 2).setHorizontalAlignment('center');
  sh.getRange(2, 12, Math.max(rows.length - 1, 1), 1).setHorizontalAlignment('center');
  sh.getRange('A2:A1000').setNumberFormat('0');
  sh.getRange('F2:F1000').setNumberFormat('0');
  sh.getRange('G2:H1000').setNumberFormat('#,##0.00####');
  sh.getRange('I2:J1000').setNumberFormat('#,##0.00');
  sh.getRange('K2:K1000').setNumberFormat('0.00"%"');
}

function renderWithdrawals_(ss, st) {
  const sh = ensureSheet_(ss, SHEET_WITHDRAW);
  const ws = st.asset.withdrawals.slice().sort((a, b) => (b.at || 0) - (a.at || 0));
  const rows = [['출금일시(KST)', '금액(USDT)', '메모', 'ID']];
  ws.forEach(w => rows.push([fmtTs_(w.at), numOr_(w.usd, 0), String(w.memo || ''), String(w.id || '')]));
  sh.clearContents();
  sh.getRange(1, 1, rows.length, 4).setValues(rows);
  sh.getRange(1, 1, 1, 4)
    .setFontWeight('bold').setFontColor('#ffffff').setBackground('#1f2937')
    .setHorizontalAlignment('center');
  sh.setFrozenRows(1);
  [148, 110, 300, 150].forEach((w, i) => sh.setColumnWidth(i + 1, w));
  sh.getRange('B2:B1000').setNumberFormat('#,##0.00');
}

function renderSummary_(ss, st) {
  const sh = ensureSheet_(ss, SHEET_SUMMARY);
  const closed = st.journal.filter(e => e.status === 'closed');
  const open = st.journal.filter(e => e.status !== 'closed');
  const roes = closed.map(e => Number(e.roe)).filter(v => isFinite(v));
  const wins = roes.filter(v => v > 0).length;
  const losses = roes.filter(v => v < 0).length;
  const evens = roes.filter(v => v === 0).length;
  const decided = wins + losses;
  const rate = decided ? (wins / decided * 100) : NaN;
  const avg = roes.length ? roes.reduce((a, b) => a + b, 0) / roes.length : NaN;

  const realized = closed.reduce((a, e) => {
    const v = pnlOf_(e);
    return a + (isFinite(v) ? v : 0);
  }, 0);
  const wd = st.asset.withdrawals.reduce((a, w) => a + (Number(w.usd) || 0), 0);
  const current = st.asset.initial + realized - wd;

  const usd = v => (v > 0 ? '+' : '') + v.toFixed(2) + ' USDT';
  const pct = v => (isFinite(v) ? (v > 0 ? '+' : '') + v.toFixed(2) + '%' : '—');

  const rows = [
    ['코인 매매기록 동기화', ''],
    ['폰 · PC 실시간 동기화', ''],
    ['', ''],
    ['마지막 동기화', st.updatedAt ? fmtTs_(st.updatedAt) + ' KST' : '아직 없음'],
    ['기록 건수', st.journal.length + '건'],
    ['', ''],
    ['💰 자산 현황', ''],
    ['초기 금액', st.asset.initial.toFixed(2) + ' USDT'],
    ['실현 손익(누적)', usd(realized)],
    ['총 출금', (wd > 0 ? '-' + wd.toFixed(2) : '0.00') + ' USDT'],
    ['현재 자산', current.toFixed(2) + ' USDT'],
    ['', ''],
    ['📒 매매 요약', ''],
    ['총 매매', st.journal.length + '건'],
    ['진행 중', open.length + '건'],
    ['종료', closed.length + '건'],
    ['승 / 패 / 본전', wins + '승 · ' + losses + '패' + (evens ? ' · 본전 ' + evens : '')],
    ['승률', isFinite(rate) ? rate.toFixed(1) + '%' : '—'],
    ['평균 ROE(종료 기준)', pct(avg)],
    ['누적 손익', usd(realized)],
    ['', ''],
    ['ℹ️ 이 시트는 웹앱 기록에서 자동으로 다시 그려집니다. (직접 고쳐도 다음 동기화 때 원본 기준으로 되돌아갑니다)', '']
  ];

  sh.clearContents();
  sh.getRange(1, 1, rows.length, 2).setValues(rows);
  [220, 240].forEach((w, i) => sh.setColumnWidth(i + 1, w));

  sh.getRange('A1:B1').merge().setFontSize(16).setFontWeight('bold').setFontColor('#1f2937');
  sh.getRange('A2:B2').merge().setFontColor('#6b7280');
  ['A7:B7', 'A13:B13'].forEach(a1 => sh.getRange(a1).merge()
    .setFontWeight('bold').setBackground('#e8eaed').setFontColor('#1f2937'));
  ['A4:A5', 'A8:A11', 'A14:A20'].forEach(a1 => sh.getRange(a1).setFontWeight('bold'));
  sh.getRange('B4:B5').setHorizontalAlignment('right');
  sh.getRange('B8:B11').setHorizontalAlignment('right');
  sh.getRange('B14:B20').setHorizontalAlignment('right');
  sh.getRange('A22').setFontColor('#9aa0a6').setFontSize(9);
}

/* ───────────────────────── 값 가공 ───────────────────────── */

function normalizeAsset_(a) {
  a = a || {};
  let initial = numOr_(a.initial, numOr_(a.initialCapital, DEFAULT_INITIAL));
  if (!(initial > 0)) initial = DEFAULT_INITIAL;

  let ws = Array.isArray(a.withdrawals) ? a.withdrawals : [];
  ws = ws.map(w => ({
    id: String((w && w.id) || ('wd' + Math.random().toString(36).slice(2, 8))),
    at: numOr_(w && w.at, Date.now()),
    usd: round2_(numOr_(w && w.usd, numOr_(w && w.amount, 0))),
    memo: String((w && w.memo) || '').slice(0, 40)
  })).filter(w => w.usd > 0);

  // 예전 형식(합계만 있는 경우)도 받아 줍니다.
  const total = numOr_(a.totalWithdrawn, 0);
  if (!ws.length && total > 0) {
    ws = [{ id: 'wd-legacy', at: Date.now(), usd: round2_(total), memo: '(합계로만 기록된 출금)' }];
  }
  return { initial: round2_(initial), withdrawals: ws };
}

/* 진입근거(P열) — 기록 JSON 의 basis(hyp·auto1·direct)를 시트에 보여 줄 말로 옮깁니다.
   값이 없는 예전 기록은 빈 칸('') — 32건 기존 기록은 손대지 않습니다. */
function entryBasisLabel_(e) {
  const b = e && e.basis;
  if (b === 'hyp') return '가설';
  if (b === 'auto1') return '자동 1';
  if (b === 'direct') return '직접 입력';
  return '';
}

function cleanEntry_(e) {
  if (!e || typeof e !== 'object') return null;
  const o = {};
  Object.keys(e).forEach(k => { o[k] = e[k]; });
  if (!o.id) o.id = 'tl' + numOr_(o.at, Date.now()) + Math.random().toString(36).slice(2, 6);
  o.id = String(o.id);
  if (o.side !== 'short') o.side = 'long';
  if (o.status !== 'closed') o.status = 'open';
  return o;
}

/* 예약주문 1건 정리 — 앱(localStorage)과 같은 필드만 남깁니다. */
function cleanOrder_(o) {
  if (!o || typeof o !== 'object' || !o.id) return null;
  const price = numOr_(o.price, NaN);
  const margin = numOr_(o.margin, NaN);
  if (!isFinite(price) || price <= 0) return null;
  if (!isFinite(margin) || margin <= 0) return null;
  const status = (o.status === 'cancelled' || o.status === 'filled') ? o.status : 'pending';
  const out = {
    id: String(o.id),
    sym: String(o.sym || ''),
    code: String(o.code || ''),
    side: o.side === 'long' ? 'long' : 'short',
    kind: o.kind === 'add' ? 'add' : 'entry',
    price: price,
    margin: round2_(margin),
    lev: numOr_(o.lev, 5),
    stop: isFinite(numOr_(o.stop, NaN)) ? numOr_(o.stop, 0) : null,
    t1: isFinite(numOr_(o.t1, NaN)) ? numOr_(o.t1, 0) : null,
    t2: isFinite(numOr_(o.t2, NaN)) ? numOr_(o.t2, 0) : null,
    feeMode: String(o.feeMode || 'maker'),
    at: numOr_(o.at, Date.now()),
    note: String(o.note || '').slice(0, 80),
    /* 값의 출처 — 관점 감시가 수동 가설 주문과 자동 1 주문을 섞지 않게 함께 보관합니다.
       값이 없는 예전 주문은 빈 문자열로 두고, 감시 쪽이 숫자로 추정합니다. */
    source: (o.source === 'auto1' || o.source === 'manual' || o.source === 'custom') ? o.source : '',
    baseEntry: isFinite(numOr_(o.baseEntry, NaN)) ? numOr_(o.baseEntry, 0) : null,
    hitAt: numOr_(o.hitAt, 0),
    status: status,
    st: numOr_(o.st, numOr_(o.at, 0))
  };
  if (status === 'filled') out.filledAt = numOr_(o.filledAt, out.st);
  if (status === 'cancelled') out.cancelAt = numOr_(o.cancelAt, out.st);
  return out;
}

function sortOrders_(list) {
  return list.slice().sort((a, b) => {
    const ap = a.status === 'pending' ? 0 : 1, bp = b.status === 'pending' ? 0 : 1;
    if (ap !== bp) return ap - bp;
    return numOr_(b.st, 0) - numOr_(a.st, 0);
  });
}

function orderStatusLabel_(o) {
  if (!o) return '';
  if (o.status === 'filled') return '✅ 체결됨';
  if (o.status === 'cancelled') return '❌ 취소';
  return '⏳ 대기';
}

/* 예약주문이 어느 기준으로 만들어진 주문인지 — 예약주문 시트 '감시 기준' 칸 */
function orderSourceLabel_(src) {
  if (src === 'auto1') return '🤖 자동 1';
  if (src === 'manual') return '가설';
  if (src === 'custom') return '직접 입력';
  return '';
}

function sortJournal_(list) {
  return list.slice().sort((a, b) => numOr_(b.at, 0) - numOr_(a.at, 0));
}

function pnlOf_(e) {
  if (!e) return NaN;
  if (isFinite(Number(e.pnl))) return Number(e.pnl);
  const m = Number(e.margin);
  const r = Number(e.roe);
  if (isFinite(m) && isFinite(r) && m > 0) return round2_(m * r / 100);
  return NaN;
}

function resultLabel_(e) {
  if (!e || e.status !== 'closed') return '진행 중';
  return ({
    tp2: '익절(2차)',
    tp1hold: '익절(1차·유지중)',
    tp1be: '익절(1차·본절)',
    stop: '손절',
    manual: '수동 청산'
  })[e.exitReason] || '청산';
}

function reasonLabel_(e) {
  if (e && e.exitNote) return String(e.exitNote);
  if (!e || e.status !== 'closed') return '';
  return ({
    tp2: '2차 익절 (1차 50% + 2차 50%)',
    tp1hold: '1차 익절 · 2차 유지중 (50% 익절 · 잔여 50% 보유)',
    tp1be: '1차 익절 · 남은 절반 본절',
    stop: '손절가 전량 정리',
    manual: '현재가 수동 청산'
  })[e.exitReason] || '청산';
}

/* 시트는 보통 '시트에 붙은(bound) 스크립트'로 열지만,
   script.google.com 에서 따로 만든 프로젝트에서도 돌 수 있게 시트 ID로도 엽니다. */
function spreadsheet_() {
  let ss = null;
  try { ss = SpreadsheetApp.getActive(); } catch (_) {}
  if (ss) return ss;
  return SpreadsheetApp.openById(SPREADSHEET_ID);
}

function ensureSheet_(ss, name, opt) {
  let sh = ss.getSheetByName(name);
  if (!sh) {
    sh = ss.insertSheet(name);
    if (opt && opt.hidden) { try { sh.hideSheet(); } catch (_) {} }
  }
  return sh;
}

function fmtTs_(ms) {
  const n = Number(ms);
  if (!isFinite(n) || n <= 0) return '';
  return Utilities.formatDate(new Date(n), TZ, 'yyyy-MM-dd HH:mm');
}

function numOr_(v, dflt) {
  const n = Number(v);
  return (v !== '' && v != null && isFinite(n)) ? n : dflt;
}

function round2_(v) {
  return Math.round(Number(v) * 100) / 100;
}

/* ───────────────────── 바이낸스 자동 동기화 (원본 · 탭) ─────────────────────
 * 원본: _BinanceJSON  (A열=조각 번호, B열=JSON 조각)  — 한 셀 5만 자 제한이 있어 나눠 담습니다.
 * 화면: 바이낸스(현황) · 포지션 · 바이낸스주문 · 체결내역
 * 이 네 탭과 원본만 이 코드가 씁니다. 매매기록·예약주문·요약·_Sync 는 손대지 않습니다.
 */

function readBinance_() {
  const ss = spreadsheet_();
  const sh = ss.getSheetByName(SHEET_BN_JSON);
  if (!sh || sh.getLastRow() < 2) return null;
  const vals = sh.getRange(1, 1, sh.getLastRow(), 2).getValues();
  let raw = '';
  for (let i = 1; i < vals.length; i++) {
    const idx = String(vals[i][0] === '' ? '' : vals[i][0]);
    if (idx === '') continue;
    raw += String(vals[i][1] || '');
  }
  if (!raw) return null;
  try {
    const o = JSON.parse(raw);
    return (o && o.totals) ? o : null;
  } catch (_) { return null; }
}

function writeBinance_(snap) {
  const ss = spreadsheet_();
  const sh = ensureSheet_(ss, SHEET_BN_JSON, { hidden: true });
  sh.clearContents();
  const json = JSON.stringify(snap);
  const CH = 40000;
  const rows = [['part', 'json']];
  for (let i = 0, n = 0; i < json.length; i += CH, n++) rows.push([n, json.slice(i, i + CH)]);
  sh.getRange(1, 1, rows.length, 2).setValues(rows);
  try { sh.hideSheet(); } catch (_) {}
}

function renderBinance_(ss, snap) {
  renderBinanceSummary_(ss, snap);
  renderBinancePositions_(ss, snap);
  renderBinanceOrders_(ss, snap);
  renderBinanceTrades_(ss, snap);
}

function bnHeader_(sh, headers, widths) {
  sh.clearContents();
  sh.getRange(1, 1, 1, headers.length).setValues([headers])
    .setFontWeight('bold').setFontColor('#ffffff').setBackground('#0f172a')
    .setHorizontalAlignment('center').setVerticalAlignment('middle');
  sh.setFrozenRows(1);
  widths.forEach((w, i) => sh.setColumnWidth(i + 1, w));
}

function renderBinanceSummary_(ss, snap) {
  const sh = ensureSheet_(ss, SHEET_BN);
  const t = snap.totals || {};
  const fut = t.futures || {}, spot = t.spot || {}, fund = t.funding || {};
  const usd = v => (numOr_(v, 0) > 0 ? '+' : '') + numOr_(v, 0).toFixed(2) + ' USDT';
  const walletLines = (list, label) => {
    const out = [];
    (list || []).slice(0, 8).forEach((a, i) => {
      if (numOr_(a.value, 0) < 1) return;
      out.push([label + ' · ' + String(a.asset || '') + (String(a.asset || '') === 'USDT' ? '' : ' (보유 ' + fmtQty_(a.free, a.locked) + ')'),
                numOr_(a.value, 0).toFixed(2) + ' USDT']);
    });
    return out;
  };

  const rows = [];
  const mark = {};
  const put = (a, b) => { rows.push([a, b]); return rows.length; };
  const putLabel = (key, a, b) => { mark[key] = put(a, b); };

  putLabel('title', '바이낸스 자동 동기화', '');
  putLabel('sub', '조회 전용(Read-Only) API · 읽기만 합니다', '');
  put('', '');
  putLabel('updated', '마지막 동기화 (KST)', snap.fetchedAt ? fmtTs_(snap.fetchedAt) : '아직 없음');
  put('', '');
  putLabel('total', '💰 바이낸스 총자산', numOr_(t.totalUsdt, 0).toFixed(2) + ' USDT');
  putLabel('wallet', '   선물 지갑 잔액', numOr_(fut.wallet, 0).toFixed(2) + ' USDT');
  putLabel('avail', '   선물 가용잔액', numOr_(fut.available, 0).toFixed(2) + ' USDT');
  putLabel('upnl', '   선물 미실현손익', usd(fut.unrealized));
  putLabel('margin', '   선물 마진잔액', numOr_(fut.margin, 0).toFixed(2) + ' USDT');
  putLabel('spot', '   현물 지갑', numOr_(spot.value, 0).toFixed(2) + ' USDT');
  putLabel('fund', '   자금(펀딩) 지갑', numOr_(fund.value, 0).toFixed(2) + ' USDT');

  const w1 = walletLines(spot.assets, '  현물');
  if (w1.length) { put('', ''); w1.forEach(r => put(r[0], r[1])); }
  const w2 = walletLines(fund.assets, '  자금');
  if (w2.length) { put('', ''); w2.forEach(r => put(r[0], r[1])); }

  put('', '');
  putLabel('sec2', '📒 현황', '');
  putLabel('realized', '실현손익 (' + numOr_(snap.days, 14) + '일)', usd(t.realizedPnl) + ' · ' + numOr_(t.realizedCount, 0) + '건');
  putLabel('pos', '진행 중 포지션', (snap.positions || []).length + '건');
  putLabel('ord', '미체결 주문', (snap.openOrders || []).length + '건');
  putLabel('trade', '최근 체결', (snap.trades || []).length + '건');
  put('', '');
  putLabel('warn', '⚠️ 확인 필요', (snap.errors && snap.errors.length) ? String(snap.errors.join(' / ')).slice(0, 480) : '없음');
  put('', '');
  putLabel('note', 'ℹ️ 이 탭들은 scripts/binance_sync.py 가 바이낸스에서 읽은 값을 그립니다. 매매기록·예약주문 탭과는 별개입니다.', '');

  sh.clearContents();
  // 이전 배포가 남긴 병합(예: 총자산 줄)이 있으면 값이 B열에서 사라지므로 먼저 풀어 둡니다.
  try { sh.getRange(1, 1, Math.max(rows.length, 40), 2).breakApart(); } catch (_) {}
  sh.getRange(1, 1, rows.length, 2).setValues(rows);
  [250, 320].forEach((w, i) => sh.setColumnWidth(i + 1, w));
  sh.getRange(mark.title, 1, 1, 2).merge().setFontSize(16).setFontWeight('bold').setFontColor('#1f2937');
  sh.getRange(mark.sub, 1, 1, 2).merge().setFontColor('#6b7280');
  sh.getRange(mark.total, 1, 2).setFontWeight('bold').setBackground('#e8f0fe');
  sh.getRange(mark.total, 1).setFontSize(13);
  sh.getRange(mark.total, 2).setFontSize(14).setHorizontalAlignment('right');
  sh.getRange(mark.sec2, 1, 1, 2).merge().setFontWeight('bold').setBackground('#e8eaed').setFontColor('#1f2937');
  for (const k in mark) {
    if (rows[mark[k] - 1][0]) sh.getRange(mark[k], 1).setFontWeight('bold');
  }
  sh.getRange(mark.updated, 2).setHorizontalAlignment('right');
  sh.getRange(mark.warn, 2).setWrap(true);
  sh.getRange(mark.note, 1, 1, 2).merge().setFontColor('#9aa0a6').setFontSize(9);
  if (snap.errors && snap.errors.length) sh.getRange(mark.warn, 2).setFontColor('#b91c1c');
  const up = numOr_(fut.unrealized, 0);
  sh.getRange(mark.upnl, 2).setFontColor(up > 0 ? '#c81e1e' : (up < 0 ? '#1d4ed8' : '#374151'));
  const rz = numOr_(t.realizedPnl, 0);
  sh.getRange(mark.realized, 2).setFontColor(rz > 0 ? '#c81e1e' : (rz < 0 ? '#1d4ed8' : '#374151'));
}

function fmtQty_(free, locked) {
  const n = numOr_(free, 0) + numOr_(locked, 0);
  return String(Math.round(n * 1e8) / 1e8);
}

function renderBinancePositions_(ss, snap) {
  const sh = ensureSheet_(ss, SHEET_BN_POS);
  const H = ['종목', '방향', '수량', '진입가', '현재가(마크)', '명목가치(USDT)', '증거금(USDT)',
             '레버리지', '미실현손익(USDT)', 'ROE(%)', '청산가', '마진모드'];
  const list = snap.positions || [];
  bnHeader_(sh, H, [110, 56, 120, 110, 110, 130, 120, 80, 140, 90, 110, 90]);
  if (!list.length) {
    sh.getRange(2, 1).setValue('진행 중 포지션 없음');
    return;
  }
  const rows = list.map(p => [
    String(p.sym || ''), p.side === 'short' ? '숏' : '롱', numOr_(p.qty, ''),
    numOr_(p.entry, ''), numOr_(p.mark, ''), numOr_(p.notional, ''), numOr_(p.margin, ''),
    numOr_(p.lev, ''), numOr_(p.upnl, ''), numOr_(p.roe, ''), numOr_(p.liq, ''),
    String(p.mode || '')
  ]);
  sh.getRange(2, 1, rows.length, H.length).setValues(rows);
  sh.getRange('D2:F1000').setNumberFormat('#,##0.00########');
  sh.getRange('G2:G1000').setNumberFormat('#,##0.00');
  sh.getRange('I2:I1000').setNumberFormat('+#,##0.00;-#,##0.00;0.00');
  sh.getRange('J2:J1000').setNumberFormat('+#,##0.00;-#,##0.00;0.00');
  sh.getRange('K2:K1000').setNumberFormat('#,##0.00########');
  sh.getRange('B2:B1000').setHorizontalAlignment('center');
  sh.getRange('H2:H1000').setHorizontalAlignment('center');
  list.forEach((p, i) => {
    const c = numOr_(p.upnl, 0);
    sh.getRange(i + 2, 9, 1, 2).setFontColor(c > 0 ? '#c81e1e' : (c < 0 ? '#1d4ed8' : '#374151'))
      .setFontWeight('bold');
  });
}

function renderBinanceOrders_(ss, snap) {
  const sh = ensureSheet_(ss, SHEET_BN_ORD);
  const H = ['등록일시(KST)', '종목', '방향', '유형', '주문가', '발동가', '수량', '체결수량',
             '축소전용', '상태', '주문ID'];
  const list = snap.openOrders || [];
  bnHeader_(sh, H, [150, 110, 56, 130, 120, 120, 120, 110, 90, 90, 170]);
  if (!list.length) {
    sh.getRange(2, 1).setValue('미체결 주문 없음');
    return;
  }
  const rows = list.map(o => [
    o.time ? fmtTs_(o.time) : '', String(o.sym || ''), o.side === 'short' ? '숏' : '롱',
    String(o.type || ''), numOr_(o.price, ''), numOr_(o.stop, ''), numOr_(o.qty, ''),
    numOr_(o.filled, ''), o.reduceOnly ? '○' : '', String(o.status || ''), String(o.id || '')
  ]);
  sh.getRange(2, 1, rows.length, H.length).setValues(rows);
  sh.getRange('E2:H1000').setNumberFormat('#,##0.00########');
  ['C', 'I', 'J'].forEach(c => sh.getRange(c + '2:' + c + '1000').setHorizontalAlignment('center'));
}

function renderBinanceTrades_(ss, snap) {
  const sh = ensureSheet_(ss, SHEET_BN_TRADE);
  const H = ['체결일시(KST)', '종목', '방향', '가격', '수량', '실현손익(USDT)', '수수료', '수수료 자산', '주문ID'];
  const list = snap.trades || [];
  bnHeader_(sh, H, [150, 110, 56, 120, 120, 140, 100, 110, 170]);
  if (!list.length) {
    sh.getRange(2, 1).setValue('조회 기간에 체결 내역 없음');
    return;
  }
  const rows = list.map(t => [
    t.time ? fmtTs_(t.time) : '', String(t.sym || ''), t.side === 'short' ? '숏' : '롱',
    numOr_(t.price, ''), numOr_(t.qty, ''), numOr_(t.realizedPnl, ''),
    numOr_(t.commission, ''), String(t.commissionAsset || ''), String(t.orderId || '')
  ]);
  sh.getRange(2, 1, rows.length, H.length).setValues(rows);
  sh.getRange('D2:E1000').setNumberFormat('#,##0.00########');
  sh.getRange('F2:F1000').setNumberFormat('+#,##0.00;-#,##0.00;0.00');
  sh.getRange('G2:G1000').setNumberFormat('#,##0.000000');
  sh.getRange('C2:C1000').setHorizontalAlignment('center');
  list.forEach((t, i) => {
    const c = numOr_(t.realizedPnl, 0);
    if (c !== 0) sh.getRange(i + 2, 6).setFontColor(c > 0 ? '#c81e1e' : '#1d4ed8');
  });
}

/** 에디터에서 수동 실행용 — 지금 저장된 바이낸스 스냅샷을 탭에 다시 그립니다. */
function binanceRedraw() {
  const snap = readBinance_();
  if (!snap) return '저장된 바이낸스 스냅샷이 없습니다.';
  renderBinance_(spreadsheet_(), snap);
  return '바이낸스 탭 4개를 다시 그렸습니다 · ' + fmtTs_(snap.fetchedAt) + ' KST 기준';
}

/* ───────────────────────── 편의 함수 (에디터에서 수동 실행) ─────────────────────────
 * 처음 한 번 setupSheets() 를 실행하면 빈 시트에 머리글·서식을 잡아 둡니다.
 * (웹앱으로 저장이 한 번이라도 들어오면 자동으로 같은 상태가 됩니다.) */
function setupSheets() {
  const ss = spreadsheet_();
  ensureSheet_(ss, SHEET_JOURNAL);
  ensureSheet_(ss, SHEET_SUMMARY);
  ensureSheet_(ss, SHEET_WITHDRAW);
  ensureSheet_(ss, SHEET_ORDERS);
  ensureSheet_(ss, SHEET_JSON, { hidden: true });
  ensureSheet_(ss, SHEET_ORDERS_JSON, { hidden: true });
  ensureSheet_(ss, SHEET_STATE, { hidden: true });
  const st = readState_();
  writeState_(st);
  return 'setup 완료 · 기록 ' + st.journal.length + '건';
}

/** 배포 후 브라우저 주소창에 ?action=ping 을 붙여 확인할 수 있습니다. */
function debugPing() {
  const st = readState_();
  Logger.log(JSON.stringify({ ok: true, schema: SCHEMA_VERSION, updatedAt: st.updatedAt,
                              count: st.journal.length, asset: st.asset,
                              orderCount: st.orders.length, ordersUpdatedAt: st.ordersUpdatedAt }, null, 2));
  return st.updatedAt;
}
