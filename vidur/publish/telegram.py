"""Sending a post to the owner's Telegram channel, through the bot that is an admin there. Code only.

The bot's token is read from the key file, kept out of every message and error, and never stored.
"""
from __future__ import annotations

import os

from .. import keys, net

API = "https://api.telegram.org/bot{token}/{method}"
LIMIT = 4096          # Telegram's longest text message


class SendError(Exception):
    """The post did not go out. The message says why, with no token in it."""


def token(settings, environ: dict | None = None) -> str:
    real = environ is None
    environ = dict(os.environ) if real else dict(environ)
    env: dict[str, str] = {}
    for f in (environ.get("VIDUR_KEYS_FILE", ""), settings.get("keys.file", ""), "~/.hermes/.env" if real else ""):
        if f:
            env = {**keys.read_env_file(f), **env}
    env.update(environ)
    value = env.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not value:
        raise SendError("TELEGRAM_BOT_TOKEN is not in the key file.")
    keys.hide(value)
    keys.hide(value.split(":", 1)[-1])
    return value


def call(tok: str, method: str, payload: dict) -> dict:
    try:
        r = net.post_json(API.format(token=tok, method=method), payload, timeout=30)
    except net.NetError as e:
        raise SendError(keys.scrub(f"Telegram could not be reached: {e}")) from None
    try:
        data = r.json()
    except net.NetError:
        data = {}
    if r.status != 200 or not data.get("ok"):
        raise SendError(keys.scrub(f"Telegram refused: {data.get('description') or f'HTTP {r.status}'}"))
    return data.get("result") or {}


def send(tok: str, chat: str, text: str) -> dict:
    """Post text to a channel. Returns {"id", "link"}."""
    if not text.strip():
        raise SendError("The post is empty.")
    if len(text) > LIMIT:
        raise SendError(f"The post is {len(text):,} characters; Telegram takes {LIMIT:,} at most.")
    msg = call(tok, "sendMessage", {"chat_id": chat, "text": text, "link_preview_options": {"is_disabled": True}})
    mid = msg.get("message_id")
    link = f"https://t.me/{chat.lstrip('@')}/{mid}" if chat.startswith("@") and mid else ""
    return {"id": mid, "link": link}


def can_post(tok: str, chat: str) -> tuple[bool, str]:
    """Is the bot an admin of the channel, allowed to post? (True/False, a reason in plain words). Posts nothing."""
    try:
        me = call(tok, "getMe", {})
        member = call(tok, "getChatMember", {"chat_id": chat, "user_id": me["id"]})
    except SendError as e:
        return False, str(e)
    if member.get("status") == "creator" or (member.get("status") == "administrator" and member.get("can_post_messages")):
        return True, f"the bot is an admin of {chat} and may post"
    return False, f"the bot is \"{member.get('status')}\" in {chat}, without the right to post messages"
