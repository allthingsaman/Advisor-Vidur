"""The pictures Vidur draws by code: a LinkedIn post's card when he hasn't sent a screenshot (1200 x 1200 PNG), and an
Instagram post's card (1080 x 1350 JPEG, the account's own colours). A big line, a small line, a footer, and Vidur's
round picture (his Telegram photo) as a watermark in the bottom-right corner (his word, 5 Dec 2026). The text is
always spelled right, because nothing generates it as an image.

Drawn with Pillow. Where the running Python has no Pillow (Hermes' own, on the server), the card is drawn by a small
Python of Vidur's own that has it (`linkedin.card_python`, made once with Hermes' bundled uv; docs/building.md).
Its font is the one Pillow carries (Aileron), so no font has to be installed.

    python -m vidur.publish.card '{"big": "...", "small": "...", "footer": "...", "out": "/path.png"}'
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SIZE = 1200
INSTAGRAM = (1080, 1350)         # 4:5, the tallest a feed picture can be
MARK_FILE = "vidur-mark.jpg"
COLOURS = {"bg": "#0F172A", "fg": "#F8FAFC", "muted": "#CBD5E1", "accent": "#F59E0B"}
PACKAGE_ROOT = Path(__file__).resolve().parents[2]       # the folder that holds the vidur package


def _wrap(draw, text: str, font, width: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def _mark(img, path: str, size: int, margin: int) -> None:
    """Vidur's picture as a circle with a thin white ring, in the bottom-right corner."""
    from PIL import Image, ImageDraw, ImageOps
    try:
        with Image.open(path) as m:
            face = ImageOps.fit(m.convert("RGB"), (size, size))
    except OSError:
        return                                       # a broken picture: the card goes without the mark
    ring = 4
    disc = Image.new("L", (size + 2 * ring, size + 2 * ring), 0)
    ImageDraw.Draw(disc).ellipse([0, 0, size + 2 * ring - 1, size + 2 * ring - 1], fill=255)
    inner = Image.new("L", (size, size), 0)
    ImageDraw.Draw(inner).ellipse([0, 0, size - 1, size - 1], fill=255)
    x, y = img.width - margin - size - ring, img.height - margin - size - ring
    img.paste(Image.new("RGB", disc.size, "#FFFFFF"), (x, y), disc)
    img.paste(face, (x + ring, y + ring), inner)


def draw(big: str, small: str, footer: str, out: str, colours: dict | None = None, size: tuple = (SIZE, SIZE),
         label: str = "", mark: str | None = None) -> str:
    """Draw a card. `label` is a short line above the big one (the account's name); `mark` is the watermark's picture.
    A path ending in .jpg is saved as JPEG (what Instagram takes), anything else as PNG."""
    from PIL import Image, ImageDraw, ImageFont
    c = {**COLOURS, **(colours or {})}
    w, h = int(size[0]), int(size[1])
    img = Image.new("RGB", (w, h), c["bg"])
    d = ImageDraw.Draw(img)
    margin = round(w * 0.092)
    width = w - 2 * margin
    top = round(h * 0.125) if h > w else 150
    if label:
        d.text((margin, top - 70), label.upper(), font=ImageFont.load_default(size=34), fill=c["accent"])
    d.rectangle([margin, top, margin + 120, top + 12], fill=c["accent"])
    # The big line: the largest size at which it fits in five lines.
    for fs in range(110 if w >= 1200 else 100, 47, -6):
        font = ImageFont.load_default(size=fs)
        lines = _wrap(d, big, font, width)
        if len(lines) <= 5:
            break
    y = top + 80
    for line in lines[:5]:
        d.text((margin, y), line, font=font, fill=c["fg"], stroke_width=2, stroke_fill=c["fg"])
        y += int(fs * 1.22)
    if small:
        sfont = ImageFont.load_default(size=44)
        y += 40
        for line in _wrap(d, small, sfont, width)[:4]:
            d.text((margin, y), line, font=sfont, fill=c["muted"])
            y += 58
    mark_size = round(w * 0.11)
    ffont = ImageFont.load_default(size=36 if w >= 1200 else 32)
    room = width - (mark_size + 40 if mark else 0)
    foot = _wrap(d, footer, ffont, room)[:2] if footer else []
    for k, line in enumerate(foot):
        d.text((margin, h - margin - 10 - 46 * (len(foot) - k)), line, font=ffont, fill=c["accent"])
    if mark and Path(mark).is_file():
        _mark(img, mark, mark_size, round(margin * 0.6))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    if str(out).lower().endswith((".jpg", ".jpeg")):
        img.save(out, "JPEG", quality=90, optimize=True)
    else:
        img.save(out, "PNG", optimize=True)
    return out


def render(settings, spec: dict) -> str | None:
    """Draw the card; returns its path, or None when no Python here can draw it (the draft then waits for a
    screenshot). spec: big, small, footer, out, and optionally colours, size [w, h], label, mark."""
    spec = {"colours": settings.get("linkedin.card_colours") or None, **spec}
    try:
        import PIL  # noqa: F401
        return _draw_spec(spec)
    except ImportError:
        pass
    py = Path(str(settings.get("linkedin.card_python") or "~/.hermes/vidur/venv/bin/python")).expanduser()
    if not py.is_file():
        return None
    r = subprocess.run([str(py), "-m", "vidur.publish.card", json.dumps(spec)],
                       cwd=str(PACKAGE_ROOT), capture_output=True, text=True, timeout=90)
    return spec["out"] if r.returncode == 0 and Path(spec["out"]).is_file() else None


def _draw_spec(s: dict) -> str:
    return draw(s["big"], s.get("small", ""), s.get("footer", ""), s["out"], s.get("colours"),
                tuple(s.get("size") or (SIZE, SIZE)), s.get("label", ""), s.get("mark"))


def mark_of(settings, home, environ: dict | None = None) -> str | None:
    """Vidur's watermark picture: his bot's Telegram photo, fetched once and kept as vidur-mark.jpg in his data folder.
    None when there is none yet and it can't be fetched (no token, no photo, no internet): the card goes without it.
    A failed fetch is tried again at most once a day."""
    if home is None:
        return None
    path = Path(home) / MARK_FILE
    if path.is_file():
        return str(path)
    stamp = Path(home) / (MARK_FILE + ".tried")
    import time
    if stamp.is_file() and time.time() - stamp.stat().st_mtime < 86400:
        return None
    from . import telegram
    try:
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.write_text("")
        telegram.bot_photo(telegram.token(settings, environ), str(path))
    except (telegram.SendError, OSError):
        return None
    return str(path) if path.is_file() else None


if __name__ == "__main__":
    print(_draw_spec(json.loads(sys.argv[1])))
