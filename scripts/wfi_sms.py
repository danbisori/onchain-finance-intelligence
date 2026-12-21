"""Send an opt-in WFI SMS; no phone numbers, secrets, or provider payloads are logged."""
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import urllib.error
import urllib.request

REPO = "danbisori/onchain-finance-intelligence"
BRANCH = "oci-sms-state"
STATE = ".oci-sms-state.json"
FEED = "https://danbisori.github.io/onchain-finance-intelligence/data/wfi-oci.json"
PROVIDER = "https://api.solapi.com/messages/v4/send-many/detail"
TOKEN = "0x90c48855bb69f9d2c261efd0d8c7f35990f2dd6f"
DISTRIBUTOR = "0x904ad7c1d9a9c22eb6028fbc888eb25cc0e9fcf2"
DAY = 86400
WATCH = {
    "CONTROL_LOG", "CONTROL_CHANGE", "SUPPLY_CHANGE", "SUPPLY_OVER_CAP", "COUNTER_OVER_UNLOCK",
    "COUNTER_DECREASE", "CLAIM_PAUSED", "BALANCE_LARGE_MOVE", "RATE_CHANGE",
    "RECONCILIATION_MISMATCH", "TRANSFER_RECONCILIATION_MISMATCH",
}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def request(url, *, headers=None, body=None, method=None):
    headers = {"User-Agent": "OFI-WFI-SMS", **(headers or {})}
    payload = None if body is None else json.dumps(body).encode()
    if payload is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, payload, headers, method=method)
    with urllib.request.build_opener(NoRedirect).open(req, timeout=18) as res:
        data = res.read(3_000_001)
    if len(data) > 3_000_000:
        raise ValueError("Response too large")
    return json.loads(data)

def timestamp(value):
    try:
        d = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return int(d.timestamp()) if d.tzinfo else None
    except (ValueError, OverflowError):
        return None

def alert_ids(data, now, since):
    """Only explicitly allowlisted, post-activation records with credible timestamps."""
    note = data.get("notification", {})
    t = timestamp(note.get("checkedAt"))
    if (data.get("chainId") != 56 or str(data.get("token")).lower() != TOKEN
            or str(data.get("distributor")).lower() != DISTRIBUTOR
            or note.get("schema") != "OFI-OCI-notify-v1"
            or t is None or t > now + 120):
        raise ValueError("Feed schema, identity or timestamp is invalid")
    stale_minutes = note.get("staleAfterMinutes")
    if type(stale_minutes) is not int or not 30 <= stale_minutes <= 360:
        raise ValueError("Missing or unrealistic freshness limit")
    events = note.get("recentEvents", note.get("events", []))
    found = set()
    for row in events:
        event_at = timestamp(row.get("occurredAt") or row.get("observedAt") or row.get("checkedAt"))
        identifier = row.get("id")
        if (row.get("code") in WATCH and row.get("severity") in {"high", "warning", "critical"}
                and isinstance(identifier, str) and 0 < len(identifier) <= 200
                and event_at is not None and max(since, now - 2 * DAY) < event_at <= min(t + 120, now + 120)):
            found.add(hashlib.sha256(identifier.encode()).hexdigest())
    return found, note.get("monitorStatus") == "coverage_gap" or now - t > stale_minutes * 60

def github(path, body=None, method=None):
    token = os.environ["GITHUB_TOKEN"]
    return request("https://api.github.com/repos/" + REPO + path,
                   headers={"Authorization": "Bearer " + token,
                            "Accept": "application/vnd.github+json"},
                   body=body, method=method)

def ledger(now):
    try:
        github("/git/ref/heads/" + BRANCH)
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise
        github("/git/refs", {"ref": "refs/heads/" + BRANCH, "sha": os.environ["GITHUB_SHA"]})
    try:
        item = github("/contents/" + STATE + "?ref=" + BRANCH)
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise
        return {"since": now, "seen": {}, "attempts": [], "gap": False}, None
    state = json.loads(base64.b64decode(item["content"]))
    if not (isinstance(state.get("since"), int) and isinstance(state.get("seen"), dict)
            and isinstance(state.get("attempts"), list) and isinstance(state.get("gap"), bool)):
        raise ValueError("SMS ledger invalid")
    return state, item["sha"]

def save(state, sha):
    body = {
        "branch": BRANCH, "message": "Update OCI SMS notification checkpoint",
        "content": base64.b64encode(json.dumps(state, sort_keys=True).encode()).decode(),
    }
    if sha:
        body["sha"] = sha
    return github("/contents/" + STATE, body, "PUT")["content"]["sha"]

def send_sms(config, message):
    key, secret, sender, recipient = config
    if not re.fullmatch(r"[A-Za-z0-9_-]{4,128}", key):
        raise ValueError("Invalid SOLAPI key format")
    if not re.fullmatch(r"[0-9]{8,12}", sender) or not re.fullmatch(r"010[0-9]{8}", recipient):
        raise ValueError("Invalid Korean sender/recipient format")
    if len(message.encode("euc-kr")) > 90:
        raise ValueError("Text exceeds SMS budget")
    date = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    salt = secrets.token_hex(16)
    signature = hmac.new(secret.encode(), (date + salt).encode(), hashlib.sha256).hexdigest()
    auth = f"HMAC-SHA256 apiKey={key}, date={date}, salt={salt}, signature={signature}"
    result = request(PROVIDER, headers={"Authorization": auth},
                     body={"messages": [{"from": sender, "to": recipient, "text": message, "type": "SMS"}]})
    messages = result.get("messageList", [])
    if result.get("failedMessageList") or len(messages) != 1 or str(messages[0].get("statusCode")) != "2000":
        raise ValueError("SOLAPI did not confirm acceptance")

def main():
    if os.environ.get("GITHUB_REPOSITORY") != REPO or os.environ.get("GITHUB_REF") != "refs/heads/main":
        raise ValueError("Unexpected repository or ref")
    mode = os.environ.get("SMS_MODE", "monitor")
    if mode not in {"monitor", "test"}:
        raise ValueError("Invalid workflow mode")
    if mode == "monitor" and os.environ.get("OCI_SMS_ENABLED", "").lower() != "true":
        print("SMS disabled; no network request was made.")
        return
    config = [os.environ.get(k, "").strip() for k in
              ("SOLAPI_API_KEY", "SOLAPI_API_SECRET", "OCI_SMS_FROM", "OCI_SMS_TO")]
    if not all(config):
        raise ValueError("Missing SMS secrets")
    now = int(dt.datetime.now(dt.timezone.utc).timestamp())
    if mode == "test":
        send_sms(config, "[OFI] WFI 모니터 문자 연결 테스트입니다.")
        print("Test SMS accepted by provider; confirm on handset.")
        return
    state, sha = ledger(now)
    if sha is None:
        save(state, None)
        print("SMS checkpoint initialized; historical events will not be sent.")
        return
    try:
        event_ids, gap = alert_ids(request(FEED), now, state["since"])
    except (OSError, ValueError, TypeError, AttributeError):
        failures = int(state.get("failedReads", 0)) + 1
        if failures <= 2:
            state["failedReads"] = failures
            sha = save(state, sha)
        event_ids, gap = set(), failures >= 2 or state["gap"]
    else:
        if "failedReads" in state:
            del state["failedReads"]
            sha = save(state, sha)
    seen = {k: v for k, v in state["seen"].items() if v >= now - 3 * DAY}
    attempts = [t for t in state["attempts"] if t >= now - DAY]
    new_ids = event_ids - set(seen)
    new_gap = gap and not state["gap"]
    if not new_ids and not new_gap:
        if state["gap"] and not gap:
            state["gap"] = False
            save(state, sha)
        print("No new actionable WFI SMS.")
        return
    if len(attempts) >= 8:
        print("SMS limit reached; check the dashboard and ChatGPT fallback.")
        return
    # First reserve the event IDs, then send; unknown provider outcome is never retried automatically.
    state.update(seen={**seen, **dict.fromkeys(new_ids, now)}, attempts=attempts + [now], gap=gap,
                 lastAttempt="reserved")
    sha = save(state, sha)
    if new_ids and new_gap:
        body = "[OFI] WFI 중요 경보 및 감시 공백. 온체인 모니터를 확인하세요."
    elif new_ids:
        body = "[OFI] WFI 중요 경보. 온체인 모니터에서 거래 근거를 확인하세요."
    else:
        body = "[OFI] WFI 감시 공백. 온체인 모니터의 수집 상태를 확인하세요."
    try:
        send_sms(config, body)
    except (OSError, ValueError, TypeError, AttributeError):
        state["lastAttempt"] = "provider_unconfirmed"
        save(state, sha)
        raise ValueError("SMS not confirmed; check SOLAPI console before retrying")
    state["lastAttempt"] = "provider_accepted"
    save(state, sha)
    print("WFI SMS accepted by provider.")

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        print("OCI SMS workflow failed without logging provider data: " + type(exc).__name__, file=sys.stderr)
        sys.exit(1)
