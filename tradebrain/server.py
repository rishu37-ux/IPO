"""Tiny control server for a cloud box: daily broker login callback + private status/kill.

  GET  /login                      links to the Kite / Upstox login pages
  GET  /kite/callback?request_token=…   (set as the Redirect URL in your Kite Connect app)
  GET  /upstox/callback?code=…          (set as the Redirect URI in your Upstox app)
  GET  /status?key=WEB_KEY         autopilot status (JSON)
  POST /kill?key=WEB_KEY · /resume?key=WEB_KEY · /flatten?key=WEB_KEY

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
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import autopilot, broker as bk, config
from .data import DataError
from .execution import _request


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

    def log_message(self, fmt, *args):  # no tokens in logs
        print("[serve]", self.command, urllib.parse.urlparse(self.path).path, args[1] if len(args) > 1 else "", flush=True)

    def _send(self, code: int, body: bytes, ctype: str = "text/html; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _authed(self, q) -> bool:
        key = os.environ.get("TRADEBRAIN_WEB_KEY", "")
        return len(key) >= 16 and hmac.compare_digest(key.encode(), (q.get("key") or [""])[0].encode())

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        try:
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
                msg = accept_login(provider, code)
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

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path not in ("/kill", "/resume", "/flatten"):
            return self._send(404, b"not found", "text/plain")
        if not self._authed(q):
            return self._send(403, b"forbidden", "text/plain")
        autopilot.queue_command(u.path.strip("/"))  # the running loop owns the state; it applies this next tick
        return self._send(200, f"queued: {u.path.strip('/')} (agle tick pe, ~1 min)".encode(), "text/plain; charset=utf-8")


def serve(host: str = "127.0.0.1", port: int = 8080) -> None:
    print(f"tradebrain serve on http://{host}:{port}  (put HTTPS in front for the broker redirect)", flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()
