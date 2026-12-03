"""Voice notes that came out in Urdu letters.

The transcription service guesses the language. For Hindi it sometimes guesses Urdu and writes the
words in Urdu letters. Forcing Hindi for every note would wreck English notes (tested on the owner's
own notes, 3 Dec 2026), so only a note that came out in Urdu letters is transcribed once more as Hindi.
"""
from __future__ import annotations

import re
import uuid
from pathlib import Path

from . import net
from .keys import KeyPool, NoKey

URL = "https://api.groq.com/openai/v1/audio/transcriptions"
MODEL = "whisper-large-v3-turbo"
AUDIO = re.compile(r"\[User sent audio: ([^\]\s]+)")
URDU = re.compile(r"[؀-ۿ]")
LETTER = re.compile(r"[^\W\d_]")


def came_out_urdu(text: str) -> bool:
    """True when most letters of the transcript are Urdu (Arabic-script) letters."""
    spoken = AUDIO.split(text or "")[0]
    letters = LETTER.findall(spoken)
    return bool(letters) and len(URDU.findall(spoken)) / len(letters) > 0.5


def audio_path(text: str) -> Path | None:
    m = AUDIO.search(text or "")
    return Path(m.group(1)) if m else None


def transcribe_hindi(pool: KeyPool, path: Path) -> str | None:
    """The note transcribed again with the language set to Hindi. None when it can't be done."""
    try:
        data = Path(path).read_bytes()
        key = pool.pick("groq")
    except (OSError, NoKey):
        return None
    boundary = uuid.uuid4().hex
    fields = b"".join(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
                      for k, v in (("model", MODEL), ("language", "hi")))
    body = fields + (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"note.ogg\"\r\n"
                     "Content-Type: audio/ogg\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
    try:
        r = net.request("POST", URL, {"Authorization": f"Bearer {key.reveal()}",
                                      "Content-Type": f"multipart/form-data; boundary={boundary}"}, body, timeout=60)
        pool.used(key)
        text = (r.json().get("text") or "").strip() if r.status == 200 else ""
    except net.NetError:
        return None
    return text or None
