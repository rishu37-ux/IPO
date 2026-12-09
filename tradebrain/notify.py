"""Send messages to Telegram and/or email. Credentials come only from environment variables.

Telegram: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
Email:    SMTP_HOST, SMTP_PORT (587), SMTP_USER, SMTP_PASSWORD, ALERT_EMAIL_TO, [ALERT_EMAIL_FROM]
Never put these in the repo: it is public.
"""

from __future__ import annotations

import json
import os
import smtplib
import urllib.parse
import urllib.request
from email.message import EmailMessage

TELEGRAM_LIMIT = 4000  # Telegram allows 4096 chars per message


def channels() -> list[str]:
    out = []
    if os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"):
        out.append("telegram")
    if all(os.environ.get(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "ALERT_EMAIL_TO")):
        out.append("email")
    return out


def _chunks(text: str, size: int = TELEGRAM_LIMIT):
    lines, buf = text.splitlines(keepends=True), ""
    for line in lines:
        if len(buf) + len(line) > size and buf:
            yield buf
            buf = ""
        buf += line[:size]
    if buf:
        yield buf


def send_telegram(text: str, timeout: int = 15) -> None:
    token, chat = os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for part in _chunks(text):
        body = urllib.parse.urlencode({"chat_id": chat, "text": part, "disable_web_page_preview": "true"}).encode()
        with urllib.request.urlopen(urllib.request.Request(url, data=body), timeout=timeout) as resp:
            payload = json.load(resp)
            if not payload.get("ok"):
                raise RuntimeError(f"Telegram error: {payload.get('description')}")


def send_email(subject: str, text: str, html: str | None = None, timeout: int = 20) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = os.environ.get("ALERT_EMAIL_FROM") or os.environ["SMTP_USER"]
    msg["To"] = os.environ["ALERT_EMAIL_TO"]
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    port = int(os.environ.get("SMTP_PORT", "587"))
    if port == 465:
        server = smtplib.SMTP_SSL(os.environ["SMTP_HOST"], port, timeout=timeout)
    else:
        server = smtplib.SMTP(os.environ["SMTP_HOST"], port, timeout=timeout)
        server.starttls()
    with server:
        server.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        server.send_message(msg)


def send(subject: str, text: str, html: str | None = None, dry_run: bool = False) -> dict:
    """Send to every configured channel. Returns {channel: 'sent' | 'error: …' | 'dry-run'}."""
    result = {}
    for ch in channels():
        if dry_run:
            result[ch] = "dry-run"
            continue
        try:
            if ch == "telegram":
                send_telegram(f"{subject}\n\n{text}")
            else:
                send_email(subject, text, html)
            result[ch] = "sent"
        except Exception as exc:  # a failed channel must not stop the others
            result[ch] = f"error: {exc}"
    if not result:
        result["console"] = "no channel configured (set TELEGRAM_* or SMTP_* env vars)"
    return result
