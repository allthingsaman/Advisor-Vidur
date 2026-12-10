"""Sending a post to the owner's Telegram channel, through the bot that is an admin there. Code only.

The bot's token is read from the key file, kept out of every message and error, and never stored.
"""
from __future__ import annotations

import json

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


FILE = "https://api.telegram.org/file/bot{token}/{path}"


def bot_photo(tok: str, out: str) -> str:
    """Save the bot's own profile photo (the largest size) to `out`: Vidur's watermark on the cards he draws."""
    me = call(tok, "getMe", {})
    got = call(tok, "getUserProfilePhotos", {"user_id": me["id"], "limit": 1})
    photos = got.get("photos") or []
    if not photos or not photos[0]:
        raise SendError("The bot has no profile photo: set one with BotFather (/setuserpic).")
    best = max(photos[0], key=lambda p: (p.get("width") or 0) * (p.get("height") or 0))
    path = call(tok, "getFile", {"file_id": best["file_id"]}).get("file_path")
    if not path:
        raise SendError("Telegram gave no file for the bot's photo.")
    try:
        r = net.get(FILE.format(token=tok, path=path), timeout=30)
    except net.NetError as e:
        raise SendError(keys.scrub(f"Telegram could not be reached: {e}")) from None
    if r.status != 200 or not r.body:
        raise SendError(f"The bot's photo could not be downloaded (HTTP {r.status}).")
    from pathlib import Path
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_bytes(r.body)
    return out


CAPTION_MAX = 1024               # Telegram's limit for a photo's caption


def send_photo(tok: str, chat: str, path: str, caption: str = "") -> dict:
    """Send a picture (with its caption, when it fits Telegram's 1,024 characters; a longer text follows as a message).
    Returns the picture's message (its message_id). Raises SendError."""
    import uuid
    from pathlib import Path as _Path
    boundary = uuid.uuid4().hex
    p = _Path(path)
    kind = {".png": "image/png", ".webp": "image/webp"}.get(p.suffix.lower(), "image/jpeg")
    fits = len(caption) <= CAPTION_MAX
    fields = [("chat_id", str(chat))] + ([("caption", caption)] if caption and fits else [])
    body = b"".join(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n".encode() + v.encode() + b"\r\n"
                    for k, v in fields)
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"{p.name}\"\r\n"
             f"Content-Type: {kind}\r\n\r\n").encode() + p.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    try:
        r = net.request("POST", API.format(token=tok, method="sendPhoto"),
                        {"Content-Type": f"multipart/form-data; boundary={boundary}"}, body, timeout=60)
    except net.NetError as e:
        raise SendError(keys.scrub(f"Telegram could not be reached: {e}")) from None
    try:
        data = r.json()
    except net.NetError:
        data = {}
    if r.status != 200 or not data.get("ok"):
        raise SendError(keys.scrub(f"Telegram refused the picture: {data.get('description') or r.status}"))
    if caption and not fits:
        send(tok, chat, caption)
    result = data.get("result")
    return result if isinstance(result, dict) else {}


def _upload(tok: str, method: str, fields: list, files: list) -> object:
    """A multipart call with files: fields [(name, text)], files [(field name, path)]. Returns Telegram's result.
    Raises SendError."""
    import uuid
    from pathlib import Path as _Path
    boundary = uuid.uuid4().hex
    kinds = {".png": "image/png", ".webp": "image/webp", ".mp4": "video/mp4"}
    body = b"".join(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n".encode() + v.encode()
                    + b"\r\n" for k, v in fields)
    for name, path in files:
        p = _Path(path)
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; filename=\"{p.name}\"\r\n"
                 f"Content-Type: {kinds.get(p.suffix.lower(), 'image/jpeg')}\r\n\r\n").encode() + p.read_bytes() + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    try:
        r = net.request("POST", API.format(token=tok, method=method),
                        {"Content-Type": f"multipart/form-data; boundary={boundary}"}, body, timeout=120)
    except net.NetError as e:
        raise SendError(keys.scrub(f"Telegram could not be reached: {e}")) from None
    try:
        data = r.json()
    except net.NetError:
        data = {}
    if r.status != 200 or not data.get("ok"):
        raise SendError(keys.scrub(f"Telegram refused the file: {data.get('description') or r.status}"))
    return data.get("result")


ALBUM_MAX = 10                   # pictures in one Telegram album


def send_album(tok: str, chat: str, paths: list, caption: str = "") -> list:
    """Send up to 10 pictures as one album (a carousel's slides, 1.11.0), the caption under the first when it fits
    Telegram's 1,024 characters (a longer one follows as a message). Returns the album's messages. Raises SendError."""
    paths = [x for x in paths if x][:ALBUM_MAX]
    if len(paths) == 1:
        return [send_photo(tok, chat, paths[0], caption)]
    fits = len(caption) <= CAPTION_MAX
    media = [{"type": "photo", "media": f"attach://p{k}", **({"caption": caption} if k == 0 and caption and fits else {})}
             for k in range(len(paths))]
    got = _upload(tok, "sendMediaGroup", [("chat_id", str(chat)), ("media", json.dumps(media, ensure_ascii=False))],
                  [(f"p{k}", x) for k, x in enumerate(paths)])
    if caption and not fits:
        send(tok, chat, caption)
    return [m for m in got or [] if isinstance(m, dict)] if isinstance(got, list) else []


def send_video(tok: str, chat: str, path: str, caption: str = "", markup: dict | None = None) -> dict:
    """Send a video (a Reel waiting for his tap, 1.11.0 and 1.14.0) with its caption, when it fits (a longer text
    follows as a message) and its buttons (markup). Returns the video's message. Raises SendError."""
    fits = len(caption) <= CAPTION_MAX
    got = _upload(tok, "sendVideo", [("chat_id", str(chat)), ("supports_streaming", "true")]
                  + ([("caption", caption)] if caption and fits else [])
                  + ([("reply_markup", json.dumps(markup))] if markup else []), [("video", path)])
    if caption and not fits:
        send(tok, chat, caption)
    return got if isinstance(got, dict) else {}
