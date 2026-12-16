"""Your own Angel One SmartAPI account inside ULTRON: live prices, option chain (OI, change in OI, PCR, max pain,
OI support / resistance), MCX commodities in rupees, and your holdings.

- Credentials (API key, client code, MPIN, TOTP secret) are typed by you in ULTRON's Broker panel and saved only on
  this Mac in ~/Library/Application Support/Friday/angel.json (file mode 600). They are sent only to Angel One
  (apiconnect.angelone.in), never logged, never shown again in full.
- ULTRON logs in by itself when it starts if details are saved (SmartAPI sessions end at midnight; it logs in again).
- Read-only: ULTRON never places, modifies or cancels orders.
- The instrument list (Angel's public scrip master) is downloaded at most once a day and reduced to a small index.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import threading
import time
import urllib.request
from pathlib import Path
from typing import Optional

from .client import P_HOLDINGS, P_PROFILE, P_QUOTE, AngelSession, ProviderError

SCRIP_URL = "https://margincalculator.angelone.in/OpenAPI_File/files/OpenAPIScripMaster.json"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
MONTHS = {m: i for i, m in enumerate(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}

# index tokens on Angel (NSE segment unless noted)
INDEX_TOKENS = {"^NSEI": ("NSE", "99926000", "NIFTY"), "^NSEBANK": ("NSE", "99926009", "BANKNIFTY"),
                "NIFTY_FIN_SERVICE.NS": ("NSE", "99926037", "FINNIFTY"), "^NSEMDCP50": ("NSE", "99926074", "MIDCPNIFTY"),
                "^BSESN": ("BSE", "99919000", "SENSEX"), "^INDIAVIX": ("NSE", "99926017", "INDIA VIX")}
FIELDS = ("api_key", "client_code", "mpin", "totp_secret")


class Angel:
    def __init__(self, data_dir: Path):
        self.dir = Path(data_dir)
        self.cred_file = self.dir / "angel.json"
        self.idx_file = self.dir / "angel" / "index.json"
        self.session: Optional[AngelSession] = None
        self.state = "not set up"          # not set up | connecting | connected | error: ...
        self.user = ""
        self.idx: dict = {}
        self._lock = threading.Lock()
        self._qcache: dict = {}

    # ------------------------------------------------------------------ credentials
    def saved(self) -> dict:
        try:
            d = json.loads(self.cred_file.read_text())
            return {k: str(d.get(k, "")) for k in FIELDS}
        except Exception:
            return {}

    def has_creds(self) -> bool:
        d = self.saved()
        return all(d.get(k) for k in FIELDS)

    def masked(self) -> dict:
        d = self.saved()
        m = lambda s: (s[:2] + "•" * max(0, len(s) - 4) + s[-2:]) if len(s) > 4 else ("•" * len(s))  # noqa: E731
        return {"api_key": m(d.get("api_key", "")), "client_code": d.get("client_code", ""),
                "mpin": "•" * len(d.get("mpin", "")), "totp_secret": "•" * min(8, len(d.get("totp_secret", "")))}

    def save(self, creds: dict):
        """Keeps old values for fields left empty (so you can change one without retyping all)."""
        old = self.saved()
        d = {k: (str(creds.get(k) or "").strip() or old.get(k, "")) for k in FIELDS}
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.cred_file.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(d, f)
        os.replace(tmp, self.cred_file)
        os.chmod(self.cred_file, 0o600)
        self.session = None

    def forget(self):
        self.disconnect()
        try:
            self.cred_file.unlink()
        except FileNotFoundError:
            pass
        self.state = "not set up"

    # ------------------------------------------------------------------ session
    def connect(self) -> bool:
        if not self.has_creds():
            self.state = "not set up"
            return False
        self.state = "connecting"
        try:
            s = AngelSession(self.saved(), label="friday")
            s.login()
            try:
                prof = s.call("GET", P_PROFILE) or {}
                self.user = str(prof.get("name") or "").title()
            except ProviderError:
                self.user = ""
            self.session = s
            self.state = "connected"
            print("angel: connected", flush=True)
            threading.Thread(target=self._ensure_index, daemon=True).start()
            return True
        except ProviderError as e:
            self.session = None
            msg = str(e)
            self.state = "error: " + msg[:120]
            print("angel: login failed:", msg[:160], flush=True)
            return False
        except Exception as e:  # noqa: BLE001
            self.session = None
            self.state = "error: " + str(e)[:120]
            print("angel: login failed:", repr(e)[:160], flush=True)
            return False

    def disconnect(self):
        if self.session:
            try:
                self.session.logout()
            except Exception:
                pass
        self.session = None
        self.state = "not set up" if not self.has_creds() else "disconnected"

    def ready(self) -> bool:
        return self.session is not None and self.state == "connected"

    # ------------------------------------------------------------------ instruments
    def _ensure_index(self):
        with self._lock:
            if self.idx and time.time() - self.idx.get("_t", 0) < 18 * 3600:
                return
            try:
                if self.idx_file.exists() and time.time() - self.idx_file.stat().st_mtime < 18 * 3600:
                    self.idx = json.loads(self.idx_file.read_text())
                    return
            except Exception:
                pass
            try:
                print("angel: downloading instrument list", flush=True)
                with urllib.request.urlopen(SCRIP_URL, timeout=180) as r:
                    rows = json.loads(r.read())
            except Exception as e:  # noqa: BLE001
                print("angel: instrument list failed", e, flush=True)
                return
            today = dt.datetime.now(IST).date().isoformat()
            eq, nfo, mcx = {}, {}, {}
            for x in rows:
                ex, sym, it = x.get("exch_seg"), x.get("symbol", ""), x.get("instrumenttype", "")
                if ex == "NSE" and not it and sym.endswith("-EQ"):
                    eq[sym[:-3]] = x["token"]
                    continue
                exp = _expiry(x.get("expiry"))
                if not exp or exp < today:
                    continue
                if ex == "NFO" and it in ("OPTIDX", "OPTSTK") and sym[-2:] in ("CE", "PE"):
                    try:
                        k = float(x.get("strike") or 0) / 100.0
                        lot = int(float(x.get("lotsize") or 1))
                    except ValueError:
                        continue
                    nfo.setdefault(x.get("name", ""), {}).setdefault(exp, []).append([k, sym[-2:], x["token"], lot, sym])
                elif ex == "MCX" and it == "FUTCOM":
                    mcx.setdefault(x.get("name", ""), []).append([exp, x["token"], sym, int(float(x.get("lotsize") or 1))])
            for v in mcx.values():
                v.sort()
            self.idx = {"_t": time.time(), "eq": eq, "nfo": nfo, "mcx": mcx}
            self.idx_file.parent.mkdir(parents=True, exist_ok=True)
            self.idx_file.write_text(json.dumps(self.idx))
            print(f"angel: instruments ready ({len(eq)} stocks, {len(nfo)} option underlyings)", flush=True)

    def token_for(self, yahoo: str) -> Optional[tuple]:
        """(exchange, token, display) for a Yahoo symbol ULTRON uses, if Angel has it."""
        if yahoo in INDEX_TOKENS:
            return INDEX_TOKENS[yahoo]
        if yahoo.endswith(".NS") and self.idx.get("eq"):
            s = yahoo[:-3].upper()
            t = self.idx["eq"].get(s)
            if t:
                return ("NSE", t, s)
        return None

    # ------------------------------------------------------------------ market data
    def quote_full(self, items: list[tuple]) -> dict:
        """items: [(exch, token)] -> {token: fetched row}. Up to 50 per request, cached 2 s."""
        if not self.ready():
            return {}
        out, todo = {}, []
        now = time.time()
        for ex, tok in items:
            hit = self._qcache.get(tok)
            if hit and now - hit[0] < 2:
                out[tok] = hit[1]
            else:
                todo.append((ex, tok))
        for i in range(0, len(todo), 50):
            chunk = todo[i:i + 50]
            et: dict = {}
            for ex, tok in chunk:
                et.setdefault(ex, []).append(str(tok))
            try:
                d = self.session.call("POST", P_QUOTE, {"mode": "FULL", "exchangeTokens": et}) or {}
            except ProviderError as e:
                print("angel: quote failed", str(e)[:120], flush=True)
                if "AUTH" in str(getattr(e, "code", "")):
                    self.state = "error: session expired"
                continue
            for row in d.get("fetched") or []:
                tok = str(row.get("symbolToken"))
                out[tok] = row
                self._qcache[tok] = (now, row)
        return out

    def quote(self, yahoo: str) -> Optional[dict]:
        t = self.token_for(yahoo)
        if not t:
            return None
        return self.quote_full([(t[0], t[1])]).get(str(t[1]))

    def quote_many(self, yahoos: list[str]) -> dict:
        m = {}
        for y in yahoos:
            t = self.token_for(y)
            if t:
                m[y] = t
        if not m:
            return {}
        data = self.quote_full([(t[0], t[1]) for t in m.values()])
        return {y: data[str(t[1])] for y, t in m.items() if str(t[1]) in data}

    # ------------------------------------------------------------------ options
    def option_chain(self, name: str, spot: Optional[float] = None, width: int = 12) -> Optional[dict]:
        """Nearest expiry chain around the money: per strike CE/PE OI, change in OI, LTP, volume; plus PCR, max pain,
        highest-OI call (resistance) and put (support)."""
        self._ensure_index()
        chains = (self.idx.get("nfo") or {}).get(name.upper())
        if not chains:
            return None
        exp = sorted(chains)[0]
        rows = chains[exp]
        strikes = sorted({r[0] for r in rows})
        if spot is None:
            t = {"NIFTY": "^NSEI", "BANKNIFTY": "^NSEBANK", "FINNIFTY": "NIFTY_FIN_SERVICE.NS",
                 "MIDCPNIFTY": "^NSEMDCP50"}.get(name.upper(), name.upper() + ".NS")
            q = self.quote(t)
            spot = float(q["ltp"]) if q and q.get("ltp") else None
        if not spot:
            return None
        atm = min(strikes, key=lambda k: abs(k - spot))
        i = strikes.index(atm)
        pick = set(strikes[max(0, i - width): i + width + 1])
        sel = [r for r in rows if r[0] in pick]
        data = self.quote_full([("NFO", r[2]) for r in sel])
        table: dict = {}
        lot = sel[0][3] if sel else 1
        for k, typ, tok, lot_, sym in sel:
            d = data.get(str(tok)) or {}
            e = table.setdefault(k, {"strike": k})
            oi = float(d.get("opnInterest") or 0)
            e[typ] = {"oi": oi, "ltp": float(d.get("ltp") or 0), "chg_pct": float(d.get("percentChange") or 0),
                      "vol": float(d.get("tradeVolume") or 0), "symbol": sym}
        rowsT = [table[k] for k in sorted(table)]
        ce_oi = sum(r.get("CE", {}).get("oi", 0) for r in rowsT)
        pe_oi = sum(r.get("PE", {}).get("oi", 0) for r in rowsT)
        if not (ce_oi or pe_oi):
            return {"name": name.upper(), "expiry": exp, "spot": spot, "atm": atm, "rows": rowsT, "empty": True}

        def pain(K):
            return sum(r.get("CE", {}).get("oi", 0) * max(0, K - r["strike"]) +
                       r.get("PE", {}).get("oi", 0) * max(0, r["strike"] - K) for r in rowsT)
        mp = min((r["strike"] for r in rowsT), key=pain)
        res = max(rowsT, key=lambda r: r.get("CE", {}).get("oi", 0))["strike"]
        sup = max(rowsT, key=lambda r: r.get("PE", {}).get("oi", 0))["strike"]
        return {"name": name.upper(), "expiry": exp, "spot": spot, "atm": atm, "rows": rowsT, "lot": lot,
                "pcr": (pe_oi / ce_oi) if ce_oi else None, "max_pain": mp, "oi_res": res, "oi_sup": sup,
                "ce_oi": ce_oi, "pe_oi": pe_oi}

    # ------------------------------------------------------------------ MCX
    def mcx(self, names=("GOLD", "SILVER", "CRUDEOIL", "NATURALGAS", "COPPER")) -> list[dict]:
        self._ensure_index()
        m = self.idx.get("mcx") or {}
        items = []
        for n in names:
            v = m.get(n)
            if v:
                items.append((n, v[0]))
        data = self.quote_full([("MCX", it[1][1]) for it in items])
        out = []
        for n, (exp, tok, sym, lot) in items:
            d = data.get(str(tok))
            if d:
                out.append({"name": n, "symbol": sym, "expiry": exp, "ltp": float(d.get("ltp") or 0),
                            "chg_pct": float(d.get("percentChange") or 0)})
        return out

    # ------------------------------------------------------------------ portfolio (read-only)
    def holdings(self) -> Optional[dict]:
        if not self.ready():
            return None
        try:
            return self.session.call("GET", P_HOLDINGS) or {}
        except ProviderError as e:
            print("angel: holdings failed", str(e)[:120], flush=True)
            return None


def _expiry(s):
    import re
    if not s:
        return None
    m = re.match(r"(\d{2})([A-Z]{3})(\d{4})", s)
    if not m:
        return None
    try:
        return dt.date(int(m.group(3)), MONTHS[m.group(2)], int(m.group(1))).isoformat()
    except (KeyError, ValueError):
        return None
