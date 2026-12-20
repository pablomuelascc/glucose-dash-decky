"""Glucose readers: Nightscout, LibreLinkUp, Dexcom Share and xDrip+/Juggluco's local web server.

Ported from Glucose Dash (Karoo / phone app, LibreLinkUp.kt, Dexcom.kt, Live.kt). Read only, standard library only.
Every reader returns a list of (mgdl, epoch_ms, direction) oldest first; direction uses Nightscout's words.
"""
import hashlib
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone


class SourceError(Exception):
    pass


def _ssl_context():
    # Decky's bundled Python may not find SteamOS's CA store on its own.
    for cafile in ("/etc/ssl/certs/ca-certificates.crt", "/etc/ca-certificates/extracted/tls-ca-bundle.pem"):
        if os.path.exists(cafile):
            return ssl.create_default_context(cafile=cafile)
    return ssl.create_default_context()


_SSL = None


def http(method, url, headers=None, body=None, timeout=25):
    """One request; returns (status, text). Network failures raise SourceError."""
    global _SSL
    if _SSL is None:
        _SSL = _ssl_context()
    data = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_SSL) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:  # DNS, timeout, refused…
        raise SourceError(f"network: {e}") from e


def _json(text, who):
    try:
        return json.loads(text)
    except ValueError:
        raise SourceError(f"{who}: unreadable answer")


def _ok(v):
    return isinstance(v, (int, float)) and 20 <= v <= 800


# ---------------------------------------------------------------- Nightscout and xDrip+/Juggluco

def parse_entries(text):
    out = []
    for o in _json(text, "Nightscout") or []:
        if isinstance(o, dict) and _ok(o.get("sgv")) and isinstance(o.get("date"), (int, float)):
            out.append((round(o["sgv"]), int(o["date"]), o.get("direction")))
    return sorted(out, key=lambda r: r[1])


def nightscout(url, token):
    url = url.strip().rstrip("/")
    if not url:
        raise SourceError("Nightscout: no URL")
    if not url.startswith("http"):
        url = "https://" + url
    q = {"count": 36}
    headers = {"Accept": "application/json"}
    if token:
        q["token"] = token.strip()
        headers["api-secret"] = hashlib.sha1(token.strip().encode()).hexdigest()  # for sites that use API_SECRET
    status, text = http("GET", f"{url}/api/v1/entries/sgv.json?{urllib.parse.urlencode(q)}", headers)
    if status in (401, 403):
        raise SourceError("Nightscout: check the token")
    if status != 200:
        raise SourceError(f"Nightscout: HTTP {status}")
    return parse_entries(text)


def xdrip(host):
    host = host.strip().rstrip("/")
    if not host:
        raise SourceError("xDrip+: no phone address")
    if not host.startswith("http"):
        host = "http://" + host
    if not re.search(r":\d+$", host):
        host += ":17580"
    status, text = http("GET", f"{host}/sgv.json?count=36", {"Accept": "application/json"}, timeout=10)
    if status != 200:
        raise SourceError(f"xDrip+: HTTP {status}")
    return parse_entries(text)


def find_xdrip(old_host=""):
    """The router gave the phone another address: try every address of the same home network (x.y.z.1-254)
    on xDrip+/Juggluco's port and return the first one that answers with readings, or None."""
    import socket
    from concurrent.futures import ThreadPoolExecutor
    m = re.search(r"(\d+\.\d+\.\d+)\.\d+", old_host or "")
    if m:
        prefix = m.group(1)
    else:  # no old address: use the Deck's own network
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("192.0.2.1", 9))  # no packet is sent; it only picks the outgoing interface
            prefix = sock.getsockname()[0].rsplit(".", 1)[0]
        finally:
            sock.close()

    def probe(i):
        host = f"{prefix}.{i}"
        try:
            status, text = http("GET", f"http://{host}:17580/sgv.json?count=1", timeout=1.5)
            if status == 200 and isinstance(json.loads(text), list):
                return host
        except Exception:
            pass
        return None

    with ThreadPoolExecutor(64) as pool:
        for host in pool.map(probe, range(1, 255)):
            if host:
                return host
    return None


# ---------------------------------------------------------------- LibreLinkUp

LLU_DEFAULT = "https://api-eu.libreview.io"
LLU_TRENDS = {1: "SingleDown", 2: "FortyFiveDown", 3: "Flat", 4: "FortyFiveUp", 5: "SingleUp"}


def llu_region(region):
    r = region.strip().lower()
    return {"cn": "https://api-cn.myfreestyle.cn", "ru": "https://api.libreview.ru",
            "gb": "https://api-eu2.libreview.io", "uk": "https://api-eu2.libreview.io"}.get(r, f"https://api-{r}.libreview.io")


def llu_time(s):
    """"FactoryTimestamp" (UTC, like "5/21/2022 11:38:50 AM") to epoch ms."""
    try:
        return int(datetime.strptime(s, "%m/%d/%Y %I:%M:%S %p").replace(tzinfo=timezone.utc).timestamp() * 1000)
    except (TypeError, ValueError):
        return None


def llu_parse_graph(root):
    data = root.get("data") if isinstance(root, dict) else None
    if not isinstance(data, dict):
        return []

    def reading(o, trend):
        if not isinstance(o, dict):
            return None
        v = o.get("ValueInMgPerDl", o.get("Value"))
        t = llu_time(o.get("FactoryTimestamp"))
        if not _ok(v) or t is None:
            return None
        return (round(v), t, LLU_TRENDS.get(o.get("TrendArrow")) if trend else None)

    rows = [reading(o, False) for o in data.get("graphData") or []]
    conn = data.get("connection") or {}
    rows.append(reading(conn.get("glucoseMeasurement") or conn.get("glucoseItem"), True))
    return sorted({r[1]: r for r in rows if r}.values(), key=lambda r: r[1])


class LibreLinkUp:
    def __init__(self, store_path):
        self.path = store_path  # session file: token, region, ids (no password)
        self.version = "5.2.0"   # Abbott refuses versions older than its minimum (403, status 920)
        self.paused_until = 0

    def _load(self):
        try:
            with open(self.path) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _save(self, s):
        with open(self.path, "w") as f:
            json.dump(s, f)
        os.chmod(self.path, 0o600)

    def _call(self, method, url, s=None, body=None):
        headers = {"product": "llu.android", "version": self.version, "Accept": "application/json",
                   "Cache-Control": "no-cache", "Content-Type": "application/json"}
        if s:
            headers["Authorization"] = "Bearer " + s["token"]
            headers["Account-Id"] = s["account_id"]
        status, text = http(method, url, headers, body)
        if status == 429:
            self._rate_limited(None)
        root = _json(text, "LibreLinkUp") if text.strip() else {}
        if isinstance(root, dict) and root.get("status") == 429:
            self._rate_limited(root.get("data"))
        return status, root

    def _rate_limited(self, data):
        lockout = 300
        if isinstance(data, dict):
            lockout = (data.get("data") or {}).get("lockout") or data.get("lockout") or 300
        lockout = max(60, min(3600, int(lockout)))
        self.paused_until = time.time() + lockout
        raise SourceError(f"LibreLinkUp: too many requests, waiting {lockout // 60 + 1} min")

    def _login(self, email, password, key):
        base = self._load().get("base", LLU_DEFAULT)
        for _ in range(4):
            status, root = self._call("POST", f"{base}/llu/auth/login", body={"email": email.strip(), "password": password})
            data = root.get("data") if isinstance(root, dict) else None
            code = root.get("status") if isinstance(root, dict) else None
            if isinstance(data, dict) and data.get("redirect"):
                base = llu_region(data.get("region") or "eu")
                continue
            if code == 920 and isinstance(data, dict) and data.get("minimumVersion"):
                self.version = str(data["minimumVersion"])
                continue
            if code == 4:
                raise SourceError("LibreLinkUp: open the LibreLinkUp app and accept its terms")
            if code != 0 or not isinstance(data, dict):
                raise SourceError("LibreLinkUp: sign-in failed, check email and password")
            ticket = data.get("authTicket") or {}
            user_id = (data.get("user") or {}).get("id")
            if not ticket.get("token") or not user_id:
                raise SourceError("LibreLinkUp: no session in the answer")
            s = {"account": key, "base": base, "token": ticket["token"],
                 "account_id": hashlib.sha256(user_id.encode()).hexdigest(),
                 "expires": (ticket.get("expires") or time.time() + 86400) * 1000}
            self._save(s)
            return s
        raise SourceError("LibreLinkUp: too many redirects")

    def _graph(self, s):
        if not s.get("patient"):
            status, root = self._call("GET", f"{s['base']}/llu/connections", s)
            if status == 401:
                raise PermissionError
            first = (root.get("data") or [None])[0] if isinstance(root, dict) else None
            if not isinstance(first, dict) or not first.get("patientId"):
                raise SourceError("LibreLinkUp: this account follows nobody (accept the invitation in LibreLinkUp)")
            s["patient"] = first["patientId"]
            self._save(s)
        status, root = self._call("GET", f"{s['base']}/llu/connections/{s['patient']}/graph", s)
        if status in (401, 403):
            raise PermissionError
        if status != 200:
            raise SourceError(f"LibreLinkUp: HTTP {status}")
        return llu_parse_graph(root)

    def fetch(self, email, password):
        if not email or not password:
            raise SourceError("LibreLinkUp: email and password needed")
        if time.time() < self.paused_until:
            raise SourceError("LibreLinkUp asked to wait")
        key = hashlib.sha256(email.strip().lower().encode()).hexdigest()
        s = self._load()
        if s.get("account") != key or s.get("expires", 0) < (time.time() + 60) * 1000:
            s = self._login(email, password, key)
        try:
            return self._graph(s)
        except PermissionError:  # the session ended early: sign in once more
            return self._graph(self._login(email, password, key))


# ---------------------------------------------------------------- Dexcom Share

DEXCOM = {
    "ous": ("https://shareous1.dexcom.com/ShareWebServices/Services", "d89443d2-327c-4a6f-89e5-496bbb0317db"),
    "us": ("https://share2.dexcom.com/ShareWebServices/Services", "d89443d2-327c-4a6f-89e5-496bbb0317db"),
    "jp": ("https://share.dexcom.jp/ShareWebServices/Services", "d8665ade-9673-4e27-9ff6-92db4ce13d13"),
}
DEXCOM_HEADERS = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "Dexcom Share/3.0.2.11"}
DEXCOM_TRENDS = ["None", "DoubleUp", "SingleUp", "FortyFiveUp", "Flat", "FortyFiveDown", "SingleDown", "DoubleDown"]


def dexcom_parse(root):
    out = []
    for o in root if isinstance(root, list) else []:
        m = re.search(r"Date\((\d+)", str(o.get("WT", ""))) if isinstance(o, dict) else None
        if not m or not _ok(o.get("Value")):
            continue
        trend = o.get("Trend")
        if isinstance(trend, int) or (isinstance(trend, str) and trend.isdigit()):
            trend = DEXCOM_TRENDS[int(trend)] if int(trend) < len(DEXCOM_TRENDS) else None
        out.append((round(o["Value"]), int(m.group(1)), trend))
    return sorted(out, key=lambda r: r[1])


class Dexcom:
    def __init__(self):
        self.key = None
        self.session = None

    def _post(self, base, path, body):
        status, text = http("POST", f"{base}/{path}", DEXCOM_HEADERS, body)
        if status == 500:
            raise PermissionError
        if status != 200:
            raise SourceError(f"Dexcom: HTTP {status}")
        return text

    def _login(self, user, password, base, app_id):
        try:
            account = self._post(base, "General/AuthenticatePublisherAccount",
                                 {"accountName": user.strip(), "password": password, "applicationId": app_id}).strip().strip('"')
            session = self._post(base, "General/LoginPublisherAccountById",
                                 {"accountId": account, "password": password, "applicationId": app_id}).strip().strip('"')
        except PermissionError:
            raise SourceError("Dexcom: check username and password")
        if not session or session == "00000000-0000-0000-0000-000000000000":
            raise SourceError("Dexcom: no session (is Share on?)")
        return session

    def fetch(self, user, password, region):
        if not user or not password:
            raise SourceError("Dexcom: username and password needed")
        base, app_id = DEXCOM.get(region, DEXCOM["ous"])
        key = f"{region}:{user.strip().lower()}"
        if key != self.key or not self.session:
            self.key, self.session = key, self._login(user, password, base, app_id)
        body = lambda: {"sessionId": self.session, "minutes": 200, "maxCount": 40}
        try:
            text = self._post(base, "Publisher/ReadPublisherLatestGlucoseValues", body())
        except PermissionError:  # SessionIdNotFound / SessionNotValid: sign in once more
            self.session = self._login(user, password, base, app_id)
            text = self._post(base, "Publisher/ReadPublisherLatestGlucoseValues", body())
        return dexcom_parse(_json(text, "Dexcom"))
