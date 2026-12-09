"""Tiny control server for a cloud box: daily broker login callback + private status/kill.

  GET  /login                      links to the Kite / Upstox login pages
  GET  /kite/callback?request_token=…   (set as the Redirect URL in your Kite Connect app)
  GET  /upstox/callback?code=…          (set as the Redirect URI in your Upstox app)
  GET  /health                     liveness + age of the autopilot's last tick (for uptime monitors)
  GET  /status                     autopilot status (JSON)          ┐ need the web key: header
  POST /kill · /resume · /flatten  queue a command for the loop     ┘ "Authorization: Bearer KEY"
                                                                      (or ?key=KEY, kept for old links)

Brokers need a human login every day (2FA); this does NOT automate the password/TOTP, it only
catches the redirect after YOU log in on your phone, so the server gets the day's token.
A token is accepted only if the logged-in user id matches KITE_USER_ID / UPSTOX_USER_ID, so a
stranger who opens the login link cannot swap your account for theirs.
Run it behind HTTPS (Caddy/nginx); bind stays 127.0.0.1 unless you change --host.
"""

from __future__ import annotations

import hmac
import html
import json
import os
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import autopilot, broker as bk, config
from .data import DataError
from .execution import _request


SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
}
# Requests per minute, per bucket, for the whole server (one user: global limits are enough and work behind a proxy).
LIMITS = {"callback": 10, "auth_fail": 10, "other": 120}


class RateLimiter:
    def __init__(self, limits: dict[str, int], window: float = 60.0):
        self.limits, self.window, self.hits, self.lock = limits, window, {}, threading.Lock()

    def allow(self, bucket: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        with self.lock:
            q = [t for t in self.hits.get(bucket, []) if now - t < self.window]
            ok = len(q) < self.limits.get(bucket, 60)
            if ok:
                q.append(now)
            self.hits[bucket] = q
            return ok

    def blocked(self, bucket: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        with self.lock:
            return len([t for t in self.hits.get(bucket, []) if now - t < self.window]) >= self.limits.get(bucket, 60)


LIMITER = RateLimiter(LIMITS)


def _page(title: str, body: str) -> bytes:
    return (f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
            f"<title>{html.escape(title)}</title><body style='font-family:system-ui;max-width:560px;margin:40px auto;padding:0 16px'>"
            f"<h2>{html.escape(title)}</h2>{body}</body>").encode()


def _profile_id(provider: str, token: str) -> str:
    if provider == "kite":
        h = {"X-Kite-Version": "3", "Authorization": f"token {os.environ['KITE_API_KEY']}:{token}"}
        return str((_request("GET", f"{bk.KITE_BASE}/user/profile", h).get("data") or {}).get("user_id", ""))
    h = {"Accept": "application/json", "Authorization": f"Bearer {token}"}
    return str((_request("GET", f"{bk.UPSTOX_BASE}/v2/user/profile", h).get("data") or {}).get("user_id", ""))


def accept_login(provider: str, code: str) -> str:
    """Exchange the redirect code for today's token, check it's YOUR account, store it. Returns a message."""
    want = os.environ.get("KITE_USER_ID" if provider == "kite" else "UPSTOX_USER_ID", "").strip().upper()
    if not want:
        raise DataError(f"server pe {'KITE_USER_ID' if provider == 'kite' else 'UPSTOX_USER_ID'} set karo (aapka client id)")
    token = bk.kite_create_token(code) if provider == "kite" else bk.upstox_create_token(code)
    got = _profile_id(provider, token).strip().upper()
    if got != want:
        raise DataError("ye login aapke account ka nahi hai — token reject kiya")
    bk.save_token(provider, token)
    return f"✓ {provider} login ho gaya ({got[:2]}***). Aaj ka token server pe save; autopilot ab isse use karega."


class Handler(BaseHTTPRequestHandler):
    server_version = "tradebrain"
    sys_version = ""  # don't advertise the Python version

    def log_message(self, fmt, *args):  # no tokens in logs
        print("[serve]", self.command, urllib.parse.urlparse(self.path).path, args[1] if len(args) > 1 else "", flush=True)

    def _send(self, code: int, body: bytes, ctype: str = "text/html; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _authed(self, q) -> bool:
        """Web key from `Authorization: Bearer KEY` (preferred: stays out of URLs and logs) or ?key=KEY.
        Repeated failures lock the key endpoints for a minute (brute-force guard)."""
        key = os.environ.get("TRADEBRAIN_WEB_KEY", "")
        if len(key) < 16 or LIMITER.blocked("auth_fail"):
            return False
        auth = self.headers.get("Authorization", "")
        given = auth[7:].strip() if auth.lower().startswith("bearer ") else (q.get("key") or [""])[0]
        if hmac.compare_digest(key.encode(), given.encode()):
            return True
        LIMITER.allow("auth_fail")
        return False

    def do_GET(self):
        try:
            self._get()
        except Exception as exc:  # never leak a traceback to the client
            print("[serve] error:", type(exc).__name__, str(exc)[:200], flush=True)
            self._send(500, _page("Error", "<p>Kuch galat hua — server log dekho.</p>"))

    def do_POST(self):
        try:
            self._post()
        except Exception as exc:
            print("[serve] error:", type(exc).__name__, str(exc)[:200], flush=True)
            self._send(500, b"error", "text/plain")

    def _get(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if not LIMITER.allow("other"):
            return self._send(429, b"too many requests", "text/plain")
        try:
            if u.path == "/health":
                body = {"ok": True, "autopilot_last_tick_age_s": None}
                if autopilot.STATE.exists():
                    body["autopilot_last_tick_age_s"] = round(time.time() - autopilot.STATE.stat().st_mtime)
                return self._send(200, json.dumps(body).encode(), "application/json")
            if u.path == "/login":
                links = []
                for name, fn in (("Zerodha Kite", bk.kite_login_url), ("Upstox", bk.upstox_login_url)):
                    try:
                        links.append(f"<p><a href='{html.escape(fn())}'>{name} login</a></p>")
                    except DataError:
                        pass
                return self._send(200, _page("Broker login", "".join(links) or "<p>KITE_API_KEY / UPSTOX_API_KEY set nahi.</p>"))
            if u.path in ("/kite/callback", "/upstox/callback"):
                provider = u.path.split("/")[1]
                code = (q.get("request_token") or q.get("code") or [""])[0]
                if not code or (provider == "kite" and (q.get("status") or ["success"])[0] != "success"):
                    return self._send(400, _page("Login fail", "<p>Code nahi mila — dobara login karo.</p>"))
                if not LIMITER.allow("callback"):  # each call hits the broker's token API
                    return self._send(429, _page("Ruko", "<p>Bahut saare login try — ek minute baad.</p>"))
                try:
                    msg = accept_login(provider, code)
                except DataError as exc:  # details stay in the server log, not on a page anyone can open
                    print(f"[serve] {provider} login rejected: {str(exc)[:200]}", flush=True)
                    return self._send(400, _page("Login fail", "<p>Login accept nahi hua — dobara try karo ya server log dekho.</p>"))
                return self._send(200, _page("Login ✓", f"<p>{html.escape(msg)}</p>"))
            if u.path == "/status":
                if not self._authed(q):
                    return self._send(403, b"forbidden", "text/plain")
                cfg = config.load()
                st = autopilot.load_state(cfg)
                body = {"status": autopilot.status_text(st, cfg), "positions": st["positions"], "log": st["log"][-30:]}
                return self._send(200, json.dumps(body, ensure_ascii=False, default=str).encode(), "application/json")
            return self._send(404, b"not found", "text/plain")
        except DataError as exc:
            return self._send(400, _page("Error", f"<p>{html.escape(str(exc))}</p>"))

    def _post(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if not LIMITER.allow("other"):
            return self._send(429, b"too many requests", "text/plain")
        if u.path not in ("/kill", "/resume", "/flatten"):
            return self._send(404, b"not found", "text/plain")
        if not self._authed(q):
            return self._send(403, b"forbidden", "text/plain")
        autopilot.queue_command(u.path.strip("/"))  # the running loop owns the state; it applies this next tick
        return self._send(200, f"queued: {u.path.strip('/')} (agle tick pe, ~1 min)".encode(), "text/plain; charset=utf-8")


def config_warnings() -> list[str]:
    """Startup check of the server's environment (names only, never values)."""
    w = []
    if len(os.environ.get("TRADEBRAIN_WEB_KEY", "")) < 16:
        w.append("TRADEBRAIN_WEB_KEY missing/short (<16): /status and /kill are disabled")
    for b, need in (("kite", ("KITE_API_KEY", "KITE_API_SECRET", "KITE_USER_ID")),
                    ("upstox", ("UPSTOX_API_KEY", "UPSTOX_API_SECRET", "UPSTOX_REDIRECT_URI", "UPSTOX_USER_ID"))):
        have = [n for n in need if os.environ.get(n)]
        if have and len(have) < len(need):
            w.append(f"{b}: missing {', '.join(n for n in need if n not in have)} — login callback will fail")
    return w


def serve(host: str = "127.0.0.1", port: int = 8080) -> None:
    print(f"tradebrain serve on http://{host}:{port}  (put HTTPS in front for the broker redirect)", flush=True)
    for w in config_warnings():
        print("[serve] ⚠", w, flush=True)
    if host not in ("127.0.0.1", "localhost", "::1"):
        print("[serve] ⚠ listening beyond localhost: keep it behind the HTTPS proxy / firewall", flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()
