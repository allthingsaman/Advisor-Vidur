"""The picture for a LinkedIn post when he hasn't sent a screenshot: a clean card drawn by code (a big line, a small
line, his name), 1200 x 1200. The text is always spelled right, because nothing generates it as an image.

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


def draw(big: str, small: str, footer: str, out: str, colours: dict | None = None) -> str:
    from PIL import Image, ImageDraw, ImageFont
    c = {**COLOURS, **(colours or {})}
    img = Image.new("RGB", (SIZE, SIZE), c["bg"])
    d = ImageDraw.Draw(img)
    margin, width = 110, SIZE - 220
    d.rectangle([margin, 150, margin + 120, 162], fill=c["accent"])
    # The big line: the largest size at which it fits in five lines.
    for size in range(110, 47, -6):
        font = ImageFont.load_default(size=size)
        lines = _wrap(d, big, font, width)
        if len(lines) <= 5:
            break
    y = 230
    for line in lines[:5]:
        d.text((margin, y), line, font=font, fill=c["fg"], stroke_width=2, stroke_fill=c["fg"])
        y += int(size * 1.22)
    if small:
        sfont = ImageFont.load_default(size=44)
        y += 40
        for line in _wrap(d, small, sfont, width)[:4]:
            d.text((margin, y), line, font=sfont, fill=c["muted"])
            y += 58
    ffont = ImageFont.load_default(size=36)
    d.text((margin, SIZE - 140), footer, font=ffont, fill=c["accent"])
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "PNG", optimize=True)
    return out


def render(settings, spec: dict) -> str | None:
    """Draw the card; returns its path, or None when no Python here can draw it (the draft then waits for a
    screenshot)."""
    colours = settings.get("linkedin.card_colours") or None
    try:
        import PIL  # noqa: F401
        return draw(spec["big"], spec.get("small", ""), spec.get("footer", ""), spec["out"], colours)
    except ImportError:
        pass
    py = Path(str(settings.get("linkedin.card_python") or "~/.hermes/vidur/venv/bin/python")).expanduser()
    if not py.is_file():
        return None
    r = subprocess.run([str(py), "-m", "vidur.publish.card", json.dumps({**spec, "colours": colours})],
                       cwd=str(PACKAGE_ROOT), capture_output=True, text=True, timeout=90)
    return spec["out"] if r.returncode == 0 and Path(spec["out"]).is_file() else None


if __name__ == "__main__":
    s = json.loads(sys.argv[1])
    print(draw(s["big"], s.get("small", ""), s.get("footer", ""), s["out"], s.get("colours")))
