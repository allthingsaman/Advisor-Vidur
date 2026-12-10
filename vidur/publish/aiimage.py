"""Pictures made by AI for memes (1.12.0): Cloudflare Workers AI, one free account.

His word, 7 Dec 2026: "Cloudflare key can work". The research (private/research_notes/Meme templates and India
calendar/cloudflare_images.md): FLUX.2 klein 4B makes a 4:5 picture (1024 x 1280) for about 130 to 156 of the 10,000
free "neurons" a day, so one free account makes 60 or more pictures a day, far more than four memes need. Cloudflare's
terms forbid using several accounts to get around the free limits, so Vidur uses one (CLOUDFLARE_ACCOUNT_ID and
CLOUDFLARE_API_TOKEN, a token with Workers AI read and edit). When the day's free allowance is used up (HTTP 429, code
3036) no picture is made until it resets at 05:30 IST, and the meme uses a real still instead.

Only for things that are not real people: a cartoon or stylised reaction, a scene, a prop, a background, the page's own
mascot. Never a real person's face (India's IT Rules, in force 20 Feb 2026; the model maker's terms), and never words
drawn by the AI: code draws every word.
"""
from __future__ import annotations

import base64
import json
import time
import uuid
from pathlib import Path

from .. import db, keys, net

URL = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}"
MODEL = "@cf/black-forest-labs/flux-2-klein-4b"     # multipart form, width and height 256 to 1920, JSON base64 back
SPARE = "@cf/black-forest-labs/flux-1-schnell"      # JSON body, a fixed square, JSON base64 back
SIZE = (1024, 1280)                                 # 4:5, drawn up to 1080 x 1350 by the card
ACCOUNT, TOKEN = "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"
REST_META = "aiimage_rest_until"
STYLE = ("Stylised digital illustration, bold clean shapes, expressive, cinematic light, no text, no letters, no "
         "watermark, no logo. Every character is fictional and not a real person. ")


def ready(settings, environ: dict | None = None) -> bool:
    from .. import websearch
    env = websearch._env(settings, environ)
    return bool(env.get(ACCOUNT) and env.get(TOKEN))


def _form(fields: dict) -> tuple[bytes, str]:
    boundary = "vidur" + uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n")
    parts.append(f"--{boundary}--\r\n")
    return "".join(parts).encode("utf-8"), f"multipart/form-data; boundary={boundary}"


def _code(r) -> int:
    try:
        body = r.json()
        errs = body.get("errors") or [] if isinstance(body, dict) else []
        return int((errs[0] or {}).get("code") or 0) if errs else 0
    except (net.NetError, ValueError, TypeError, AttributeError):
        return 0


def _image(r) -> bytes | None:
    if r.status != 200 or not r.body:
        return None
    if r.body[:3] == b"\xff\xd8\xff" or r.body[:8] == b"\x89PNG\r\n\x1a\n":
        return r.body
    try:
        got = json.loads(r.body)
        b64 = ((got.get("result") or {}).get("image")) if isinstance(got, dict) else None
        return base64.b64decode(b64) if b64 else None
    except (ValueError, TypeError):
        return None


def make(settings, conn, prompt: str, out: str, environ: dict | None = None, now: int | None = None,
         call=None, sleep=time.sleep) -> str | None:
    """Make the picture into `out`. Returns its path, or None (no account, the day's allowance used, a refusal)."""
    from .. import websearch
    now = int(now or time.time())
    env = websearch._env(settings, environ)
    account, token = env.get(ACCOUNT, "").strip(), env.get(TOKEN, "").strip()
    if not account or not token or not str(prompt or "").strip():
        return None
    if int(db.get_meta(conn, REST_META) or 0) > now:
        return None
    keys.hide(token)
    call = call or net.request
    text = (STYLE + str(prompt).strip())[:1800]
    head = {"Authorization": f"Bearer {token}"}
    tries = [(MODEL, *_form({"prompt": text, "width": SIZE[0], "height": SIZE[1]})),
             (SPARE, json.dumps({"prompt": text, "steps": 6}).encode(), "application/json")]
    for model, body, kind in tries:
        for attempt in range(2):
            try:
                r = call("POST", URL.format(account=account, model=model), {**head, "Content-Type": kind}, body,
                         timeout=90)
            except net.NetError:
                return None
            data = _image(r)
            if data:
                Path(out).parent.mkdir(parents=True, exist_ok=True)
                Path(out).write_bytes(data)
                return out
            code = _code(r)
            if r.status == 429 and code == 3036:          # the day's free allowance: rest until 00:00 UTC
                db.set_meta(conn, REST_META, (now // 86400 + 1) * 86400 + 60)
                conn.commit()
                return None
            if r.status == 429 and attempt == 0:          # busy (3040): one more try after a pause
                sleep(5)
                continue
            if r.status in (401, 403):
                return None                               # the token can't run Workers AI
            break                                         # this model refused: the spare one
    return None
