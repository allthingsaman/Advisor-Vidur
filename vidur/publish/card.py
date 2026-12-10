"""The pictures Vidur draws by code: a LinkedIn post's card when he hasn't sent a screenshot (1200 x 1200 PNG), and an
Instagram post (1080 x 1080 JPEG, the account's own colours; since 1.2.0 over a photo of the story, in one of the LOOKS,
see post()). A big line, a small line, a footer, and Vidur's
round picture (his Telegram photo) as a watermark in the bottom-right corner (his word, 5 Dec 2026). The text is
always spelled right, because nothing generates it as an image.

Drawn with Pillow. Where the running Python has no Pillow (Hermes' own, on the server), the card is drawn by a small
Python of Vidur's own that has it (`linkedin.card_python`, made once with Hermes' bundled uv; docs/building.md).
Its font is the one Pillow carries (Aileron), so no font has to be installed.

    python -m vidur.publish.card '{"big": "...", "small": "...", "footer": "...", "out": "/path.png"}'

Since 1.8.3 a LinkedIn card can carry a short list instead of the small line ("points": up to 6 lines, each with an
icon drawn by code: youtube, instagram, telegram, gmail, linkedin, or a plain dot), for a picture like "the releases
from 1.4 to 1.8" that he asks for in the chat.
"""
from __future__ import annotations

import functools
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

SIZE = 1200
INSTAGRAM = (1080, 1080)         # 1:1 (his word, 5 Dec 2026, Vidur 1.2.0)
LOOKS = ("photo", "split", "framed", "pair", "number", "text")
PHOTO_LOOKS = ("photo", "split", "framed", "pair")
TRIM = 0.08                     # the bottom of a photo left out (news sites' watermarks sit there)
MARK_FILE = "vidur-mark.jpg"
COLOURS = {"bg": "#0F172A", "fg": "#F8FAFC", "muted": "#CBD5E1", "accent": "#F59E0B"}
ICONS = ("youtube", "instagram", "telegram", "gmail", "linkedin")
MAX_POINTS = 6
PACKAGE_ROOT = Path(__file__).resolve().parents[2]       # the folder that holds the vidur package


def release() -> None:
    """Let go of any database write of this thread before a drawing (seconds long): other jobs never wait on it."""
    try:
        from .. import db
        db.release()
    except Exception:
        pass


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


def _icon(d, kind: str, x: int, y: int, s: int, accent: str) -> None:
    """A small icon, s pixels square, drawn by code: the shape and colour people know each service by."""
    r = round(s * 0.24)
    if kind == "youtube":
        d.rounded_rectangle([x, y + s * 0.14, x + s, y + s * 0.86], radius=r, fill="#FF0000")
        d.polygon([(x + s * 0.40, y + s * 0.33), (x + s * 0.40, y + s * 0.67), (x + s * 0.70, y + s * 0.50)],
                  fill="#FFFFFF")
    elif kind == "instagram":
        d.rounded_rectangle([x, y, x + s, y + s], radius=r, fill="#D62976")
        w = max(3, round(s * 0.08))
        d.rounded_rectangle([x + s * 0.2, y + s * 0.2, x + s * 0.8, y + s * 0.8], radius=round(s * 0.16),
                            outline="#FFFFFF", width=w)
        d.ellipse([x + s * 0.36, y + s * 0.36, x + s * 0.64, y + s * 0.64], outline="#FFFFFF", width=w)
        d.ellipse([x + s * 0.66, y + s * 0.27, x + s * 0.72, y + s * 0.33], fill="#FFFFFF")
    elif kind == "telegram":
        d.ellipse([x, y, x + s, y + s], fill="#229ED9")
        d.polygon([(x + s * 0.22, y + s * 0.50), (x + s * 0.76, y + s * 0.28), (x + s * 0.66, y + s * 0.74),
                   (x + s * 0.46, y + s * 0.60)], fill="#FFFFFF")
    elif kind == "gmail":
        d.rounded_rectangle([x, y + s * 0.18, x + s, y + s * 0.82], radius=round(s * 0.1), fill="#FFFFFF")
        w = max(3, round(s * 0.1))
        d.line([(x + s * 0.12, y + s * 0.30), (x + s * 0.5, y + s * 0.58), (x + s * 0.88, y + s * 0.30)],
               fill="#EA4335", width=w, joint="curve")
    elif kind == "linkedin":
        from PIL import ImageFont
        d.rounded_rectangle([x, y, x + s, y + s], radius=r, fill="#0A66C2")
        d.text((x + s * 0.5, y + s * 0.53), "in", font=ImageFont.load_default(size=round(s * 0.62)), fill="#FFFFFF",
               anchor="mm", stroke_width=1, stroke_fill="#FFFFFF")
    else:
        d.ellipse([x + s * 0.3, y + s * 0.3, x + s * 0.7, y + s * 0.7], fill=accent)


def draw(big: str, small: str, footer: str, out: str, colours: dict | None = None, size: tuple = (SIZE, SIZE),
         label: str = "", mark: str | None = None, points: list | None = None, photo: str | None = None,
         photo2: str | None = None) -> str:
    """Draw a card. `label` is a short line above the big one (the account's name); `mark` is the watermark's picture.
    `points` (1.8.3), a list of {"text", "icon"}, is drawn under the big line instead of the small one.
    `photo` (1.8.4) fills the card behind the text, softened and darkened so the words stay easy to read; with
    `photo2` too, the two sit side by side with a gap (two tall pictures, never one with empty sides). A photo that
    can't be opened leaves the plain colour.
    A path ending in .jpg is saved as JPEG (what Instagram takes), anything else as PNG."""
    from PIL import Image, ImageDraw, ImageFont
    c = {**COLOURS, **(colours or {})}
    w, h = int(size[0]), int(size[1])
    img = _backdrop(w, h, c["bg"], photo, photo2)
    d = ImageDraw.Draw(img)
    margin = round(w * 0.092)
    width = w - 2 * margin
    top = round(h * 0.125) if h > w else 150
    if label:
        d.text((margin, top - 70), label.upper(), font=ImageFont.load_default(size=34), fill=c["accent"])
    d.rectangle([margin, top, margin + 120, top + 12], fill=c["accent"])
    points = [p for p in (points or []) if str(p.get("text") or "").strip()][:MAX_POINTS]
    # The big line: the largest size at which it fits in five lines (three, and smaller, above a list).
    most = 3 if points else 5
    for fs in range((84 if points else 110) if w >= 1200 else (76 if points else 100), 47, -6):
        font = ImageFont.load_default(size=fs)
        lines = _wrap(d, big, font, width)
        if len(lines) <= most:
            break
    y = top + 80
    for line in lines[:most]:
        d.text((margin, y), line, font=font, fill=c["fg"], stroke_width=2, stroke_fill=c["fg"])
        y += int(fs * 1.22)
    if points:
        icon = round(w * 0.05)
        gap = icon + 30
        bottom = h - margin - round(w * 0.11) - 10              # stop above the footer and the round mark
        y += 30
        for pfs in (50, 46, 42, 38, 34, 30):                    # the largest size at which the whole list fits
            pfont = ImageFont.load_default(size=pfs)
            rows = [_wrap(d, str(p["text"]), pfont, width - gap)[:2] for p in points]
            need = sum(len(r) * int(pfs * 1.3) + 34 for r in rows)
            if y + need <= bottom:
                break
        for p, row in zip(points, rows):
            if y + len(row) * int(pfs * 1.3) > bottom:
                break
            kind = str(p.get("icon") or "").lower()
            _icon(d, kind if kind in ICONS else "", margin, y + round((pfs * 1.3 - icon) / 2), icon, c["accent"])
            for line in row:
                d.text((margin + gap, y), line, font=pfont, fill=c["fg"])
                y += int(pfs * 1.3)
            y += 34
    elif small:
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


def _open(path: str | None):
    """The picture, its bottom strip left out (news sites' watermarks), or None."""
    from PIL import Image
    if not path:
        return None
    try:
        with Image.open(path) as p:
            pic = p.convert("RGB")
    except (OSError, ValueError):
        return None
    return pic.crop((0, 0, pic.width, pic.height - round(pic.height * TRIM))) if pic.height > 200 else pic


def _backdrop(w: int, h: int, bg: str, photo: str | None, photo2: str | None = None):
    """The card's background: the plain colour, or the photo (two side by side) softened and darkened under it."""
    from PIL import Image, ImageFilter
    img = Image.new("RGB", (w, h), bg)
    first, second = _open(photo), _open(photo2)
    if first is None:
        return img
    if second is not None and not _alike(first, second):
        gap = round(w * 0.022)
        half = (w - gap) // 2
        img.paste(_cover(first, half, h, 0.3), (0, 0))
        img.paste(_cover(second, w - half - gap, h, 0.3), (half + gap, 0))
    else:
        img.paste(_cover(first, w, h, 0.35), (0, 0))
    img = img.filter(ImageFilter.GaussianBlur(3))
    _fade(img, bg, round(h * 0.1), h, 150, 205)     # darker towards the bottom, where the list and footer sit
    return img


def render(settings, spec: dict) -> str | None:
    """Draw the card; returns its path, or None when no Python here can draw it (the draft then waits for a
    screenshot). spec: big, small, footer, out, and optionally colours, size [w, h], label, mark."""
    spec = {"colours": settings.get("linkedin.card_colours") or None, **spec}
    try:
        import PIL  # noqa: F401
    except ImportError:
        pass
    else:
        try:
            return _draw_spec(spec)
        except (OSError, ValueError):
            return None
    py = Path(str(settings.get("linkedin.card_python") or "~/.hermes/vidur/venv/bin/python")).expanduser()
    if not py.is_file():
        return None
    release()
    r = subprocess.run([str(py), "-m", "vidur.publish.card", json.dumps(spec)],
                       cwd=str(PACKAGE_ROOT), capture_output=True, text=True, timeout=90)
    return spec["out"] if r.returncode == 0 and Path(spec["out"]).is_file() else None


# --- an Instagram post in one of its looks (1.2.0) -------------------------------------------------------------

def _font(size: int):
    from PIL import ImageFont
    return ImageFont.load_default(size=size)


def _fits(d, lines: list, font, width: int) -> bool:
    return all(d.textlength(x, font=font) <= width for x in lines)


def _fit(d, text: str, width: int, max_lines: int, big: int, small: int, step: int = 4):
    """The largest font size, from big down to small, at which the text fits in max_lines lines, every line inside
    the width (1.9.1: one long word, like "7,000mAh", ran off the card on 7 Dec 2026; a word too long even at the
    smallest size makes the size smaller still)."""
    for fs in range(big, small - 1, -step):
        lines = _wrap(d, text, _font(fs), width)
        if len(lines) <= max_lines and _fits(d, lines, _font(fs), width):
            return _font(fs), fs, lines
    while small > 16 and not _fits(d, _wrap(d, text, _font(small), width), _font(small), width):
        small -= 2
    lines = _wrap(d, text, _font(small), width)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(" .,;:") + "…"
    return _font(small), small, lines


def _block(d, big: str, small: str, width: int, try_: tuple) -> tuple[list, int, bool]:
    """The headline and the small line laid out: ([(text, font, colour key, y, bold)], height, whether a line had to
    be cut short)."""
    (top_size, low_size), max_big, small_size, max_small = try_
    bf, bs, bl = _fit(d, big, width, max_big, top_size, low_size)
    cut = bool(bl) and bl[-1].endswith("…")
    rows, y = [], 0
    for line in bl:
        rows.append((line, bf, "fg", y, True))
        y += int(bs * 1.16)
    if small and max_small:
        sf = _font(small_size)
        sl = _wrap(d, small, sf, width)
        if len(sl) > max_small:
            sl = sl[:max_small]
            sl[-1] = sl[-1].rstrip(" .,;:") + "…"
            cut = True
        y += 18
        for line in sl:
            rows.append((line, sf, "small", y, False))
            y += int(small_size * 1.3)
    return rows, y, cut


def _fit_block(d, big: str, small: str, width: int, room: int, tries: list) -> tuple[list, int, bool]:
    """The first way of laying out the text that fits the room with nothing cut short (else the last way); and
    whether that way still had to cut a line short or overflows the room (1.9.2: the critic is told)."""
    for try_ in tries:
        rows, height, cut = _block(d, big, small, width, try_)
        if height <= room and not cut:
            break
    return rows, height, cut or height > room


# --- the short facts under the small line, and how much of the square is used (1.9.2) ----------------------------
# His word, 7 Dec 2026, on the Gaming Things card: "you are not utilizing the space. There are a lot of space in the
# picture which is empty … you could use the bigger picture … or more than one picture, or more writings below the
# sub headline."

CHIP_FONT, CHIP_H, CHIP_PAD, CHIP_GAP = 30, 54, 22, 14
MAX_CHIPS = 3
GRID = 20                       # the square is measured in cells of 20 px


def _chips(d, points, width: int) -> tuple[list, int]:
    """The short facts as pills, in one or two rows inside the width: ([(x, y, w, text)], height), from the block's
    top-left corner. A fact too long for the width is left out."""
    f = _font(CHIP_FONT)
    out, x, y = [], 0, 0
    for text in [" ".join(str(p).split()) for p in points or [] if str(p).strip()][:MAX_CHIPS]:
        cw = round(d.textlength(text, font=f) + 2 * CHIP_PAD)
        if cw > width:
            continue
        if x and x + cw > width:
            if y:
                break
            x, y = 0, y + CHIP_H + CHIP_GAP
        out.append((x, y, cw, text))
        x += cw + CHIP_GAP
    return out, (y + CHIP_H if out else 0)


def _draw_chips(d, chips: list, left: int, top: int, colours: dict) -> list:
    """Draw the pills; returns their boxes."""
    f = _font(CHIP_FONT)
    boxes = []
    for x, y, cw, text in chips:
        box = [left + x, top + y, left + x + cw, top + y + CHIP_H]
        d.rounded_rectangle(box, CHIP_H // 2, fill=colours["bg"], outline=colours["accent"], width=3)
        d.text((left + x + CHIP_PAD, top + y + CHIP_H // 2), text, font=f, fill="#FFFFFF", anchor="lm")
        boxes.append(box)
    return boxes


def _rows_box(d, rows: list, x: int, top: int) -> list:
    """The box the headline and the small line take."""
    if not rows:
        return [x, top, x, top]
    right = max(x + d.textlength(text, font=font) for text, font, _, _, _ in rows)
    last = rows[-1]
    return [x, top, round(right), top + last[3] + round(last[1].size * 1.25)]


def filled(boxes: list, w: int, h: int) -> float:
    """The share of the square that something real covers (a sharp photo, the words, the pills, the name, the mark):
    the rest is background (1.9.2: under half used is the critic's "empty space")."""
    cols, rows_ = -(-w // GRID), -(-h // GRID)
    cells = set()
    for x0, y0, x1, y1 in boxes:
        for cx in range(max(0, int(x0) // GRID), min(cols, -(-int(x1) // GRID))):
            for cy in range(max(0, int(y0) // GRID), min(rows_, -(-int(y1) // GRID))):
                cells.add((cx, cy))
    return len(cells) / (cols * rows_)


def _framed_pictures(img, pics: list) -> list:
    """Paste the pictures with rounded corners and a soft shadow (a white edge for one laid over another); returns
    their boxes."""
    from PIL import Image, ImageDraw, ImageFilter
    w, h = img.size
    shadow = Image.new("L", (w, h), 0)
    for pic, x, y, _ in pics:
        ImageDraw.Draw(shadow).rounded_rectangle([x + 6, y + 12, x + pic.width + 6, y + pic.height + 12], 22, fill=170)
    img.paste(Image.new("RGB", (w, h), "#000000"), (0, 0), shadow.filter(ImageFilter.GaussianBlur(16)))
    boxes = []
    for pic, x, y, edge in pics:
        if edge:
            ring = Image.new("L", (pic.width + 12, pic.height + 12), 0)
            ImageDraw.Draw(ring).rounded_rectangle([0, 0, pic.width + 11, pic.height + 11], 26, fill=255)
            img.paste(Image.new("RGB", ring.size, "#FFFFFF"), (x - 6, y - 6), ring)
        corners = Image.new("L", pic.size, 0)
        ImageDraw.Draw(corners).rounded_rectangle([0, 0, pic.width - 1, pic.height - 1], 22, fill=255)
        img.paste(pic, (x, y), corners)
        boxes.append([x, y, x + pic.width, y + pic.height])
    return boxes


def _draw_rows(d, rows: list, x: int, top: int, colours: dict) -> None:
    for text, font, key, dy, bold in rows:
        fill = colours[key]
        d.text((x, top + dy), text, font=font, fill=fill, **({"stroke_width": 2, "stroke_fill": fill} if bold else {}))


def _footer(d, footer: str, x: int, bottom: int, room: int, colour: str) -> int:
    """The source line (two lines at most), ending at bottom. Returns its top."""
    if not footer:
        return bottom
    f = _font(30)
    lines = _wrap(d, footer, f, room)[:2]
    top = bottom - 40 * len(lines)
    for k, line in enumerate(lines):
        d.text((x, top + 40 * k), line, font=f, fill=colour)
    return top


def _label(d, x: int, y: int, label: str, colours: dict, on_photo: bool) -> int:
    """The account's name with the accent bar above it. Returns where it ends."""
    d.rectangle([x, y, x + 64, y + 7], fill=colours["accent"])
    if label:
        d.text((x, y + 20), label.upper(), font=_font(30), fill="#FFFFFF" if on_photo else colours["accent"])
    return y + 60


def _cover(img, w: int, h: int, focus: float = 0.5, xfocus: float = 0.5):
    """The picture scaled to fill w x h, cropped around `focus` (0 the top, 1 the bottom) and `xfocus` (0 the left,
    1 the right)."""
    from PIL import Image
    s = max(w / img.width, h / img.height)
    rw, rh = max(w, round(img.width * s)), max(h, round(img.height * s))
    img = img.resize((rw, rh), Image.LANCZOS)
    x, y = round((rw - w) * xfocus), round((rh - h) * focus)
    return img.crop((x, y, x + w, y + h))


# --- where the faces are (1.9.0, his word, 6 Dec 2026: "in some cases the text can be on above the character face or
# something important. So that's why you need to intelligently edit the picture") ------------------------------------
# Boxes are [x0, y0, x1, y1], fractions of the whole picture as found (before its bottom strip is left out).

FACE_ZONE = 0.5                 # in the "photo" look the words sit in the lower half: no face may be there
PHOTO_AIM, SPLIT_AIM = 0.28, 0.45   # where the faces' middle goes: a fraction of the photo's area, from the top
BACKGROUND = 0.4                # a face under 40% of the biggest face's size is an extra in the background (his #24,
                                # which he liked, had its words over small soldiers far behind the star)


def main_faces(faces) -> list:
    """The faces that matter: the biggest, and every face at least BACKGROUND of its size (area)."""
    faces = [b for b in faces or [] if len(b) == 4]
    if not faces:
        return []
    area = [max(0.0, (b[2] - b[0]) * (b[3] - b[1])) for b in faces]
    top = max(area)
    return [b for b, a in zip(faces, area) if a >= top * BACKGROUND]


def trimmed(size) -> tuple[int, int]:
    """A picture's size once its bottom strip is left out (post() does this to every photo)."""
    w, h = int(size[0]), int(size[1])
    return (w, h - round(h * TRIM)) if h > 200 else (w, h)


def _boxes_after_trim(boxes, size) -> list:
    w, h = int(size[0]), int(size[1])
    keep = (h - round(h * TRIM)) / h if h > 200 else 1.0
    out = []
    for x0, y0, x1, y1 in boxes or []:
        if y0 / keep < 1:
            out.append([x0, y0 / keep, x1, min(1.0, y1 / keep)])
    return out


def focus_on(boxes, size, w: int, h: int, aim: float) -> tuple[float, float]:
    """(focus, xfocus) for _cover: the boxes' middle in the middle across, and at `aim` of the height. No boxes: the
    usual middle (a tall picture a little higher)."""
    sw, sh = trimmed(size)
    boxes = _boxes_after_trim(boxes, size)
    if not boxes:
        return (0.3 if sh > sw else 0.5), 0.5
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    s = max(w / sw, h / sh)
    rw, rh = sw * s, sh * s
    fx = ((x0 + x1) / 2 * rw - w / 2) / (rw - w) if rw - w > 1 else 0.5
    fy = ((y0 + y1) / 2 * rh - aim * h) / (rh - h) if rh - h > 1 else 0.5
    return min(1.0, max(0.0, fy)), min(1.0, max(0.0, fx))


def placed(boxes, size, w: int, h: int, focus: float, xfocus: float) -> list[list[float]]:
    """The boxes as pixels of the w x h area the picture covers (cropped at focus, xfocus)."""
    sw, sh = trimmed(size)
    s = max(w / sw, h / sh)
    rw, rh = sw * s, sh * s
    ox, oy = (rw - w) * xfocus, (rh - h) * focus
    return [[b[0] * rw - ox, b[1] * rh - oy, b[2] * rw - ox, b[3] * rh - oy] for b in _boxes_after_trim(boxes, size)]


def covers_faces(size, faces, square: tuple = INSTAGRAM) -> bool:
    """Whether the "photo" look would put its words on a face that matters (not an extra far behind): a face whose
    middle or more is in the lower half once the picture is cropped around the faces."""
    w, h = int(square[0]), int(square[1])
    faces = main_faces(faces)
    fy, fx = focus_on(faces, size, w, h, PHOTO_AIM)
    return any((b[1] + b[3]) / 2 > h * FACE_ZONE or b[3] > h * (FACE_ZONE + 0.12)
               for b in placed(faces, size, w, h, fy, fx) if b[2] > 0 and b[0] < w)


def _alike(a, b) -> bool:
    """Two pictures that look the same (one poster at two sizes): their small copies nearly match, colour too."""
    from PIL import ImageChops, ImageStat
    sa, sb = (x.convert("RGB").resize((24, 24)) for x in (a, b))
    means = ImageStat.Stat(ImageChops.difference(sa, sb)).mean
    return sum(means) / len(means) < 14


def _contain(img, w: int, h: int):
    from PIL import Image
    s = min(w / img.width, h / img.height)
    return img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)


def _fade(img, colour: str, start: int, end: int, a0: int, a1: int) -> None:
    """Lay the colour over the picture from row start (opacity a0, 0-255) to row end (a1); beyond, a0 and a1."""
    from PIL import Image
    w, h = img.size
    col = Image.new("L", (1, h))
    span = max(1, end - start)
    col.putdata([a0 if y <= start else a1 if y >= end else round(a0 + (a1 - a0) * (y - start) / span)
                 for y in range(h)])
    img.paste(Image.new("RGB", (w, h), colour), (0, 0), col.resize((w, h)))


def post(spec: dict) -> str:
    """Draw an Instagram post in its look: "photo" (the photo fills the square, the text over a fade at the bottom),
    "split" (the photo on top, the account's colour with the text below), "framed" (the photo whole, on a blurred and
    darkened copy of itself; 1.9.2: as big as the room left by the words, with a second picture in its corner or
    beside it), "pair" (two tall pictures side by side), "number" (one big number from the story, the headline under
    it) or "text" (the words on a blurred photo, or on the colour when there is none). Every look has the account's
    name, the headline, the small line, up to three short facts as pills ("points", 1.9.2), the source and Vidur's
    round mark. Next to the picture goes <out>.json: how much of the square is used and whether words were cut, for the
    critic. A photo look whose photo can't be opened raises ValueError (the caller then asks for the text look)."""
    from PIL import Image, ImageDraw, ImageFilter
    c = {**COLOURS, **(spec.get("colours") or {})}
    w, h = (int(x) for x in (spec.get("size") or INSTAGRAM))
    look = spec.get("layout") if spec.get("layout") in LOOKS else "text"
    photo = _open(spec.get("photo"))        # 1.9.1: the text look too sits on a photo when there is one
    if photo is None and look in PHOTO_LOOKS:
        raise ValueError(f"the photo for the '{look}' look could not be opened")
    second = _open(spec.get("photo2")) if look in ("pair", "framed") else None
    if second is not None and _alike(photo, second):
        second = None
    if look == "pair" and second is None:   # 1.8.4: two tall pictures side by side; one alone fills the square
        look = "photo"
    big, small = str(spec.get("big") or ""), str(spec.get("small") or "")
    m = round(w * 0.074)
    width = w - 2 * m
    mark = spec.get("mark") if spec.get("mark") and Path(spec["mark"]).is_file() else None
    mark_size, mark_gap = round(w * 0.11), round(m * 0.6)
    room = width - (mark_size + 30 if mark else 0)
    bottom = h - round(m * 0.75)
    block_bottom = min(bottom - 60, h - mark_gap - mark_size - 30) if mark else bottom - 60
    on_photo = {"fg": "#FFFFFF", "small": "#E8E8E8"}
    on_panel = {"fg": c["fg"], "small": c["muted"]}
    used: list = []                         # what covers the square, for the measure
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    chips, chips_h = _chips(probe, spec.get("points") or [], width)
    if look in ("framed", "pair") and chips_h > CHIP_H:        # one row there: the pictures need the height
        chips = [x for x in chips if x[1] == 0]
        chips_h = CHIP_H
    reserve = chips_h + 22 if chips else 0  # the pills sit under the small line, at the bottom of the words

    faces = spec.get("faces") or []
    aim_at = main_faces(faces) or ([spec["subject"]] if spec.get("subject") else [])
    size = (photo.width, round(photo.height / (1 - TRIM))) if photo is not None and photo.height > 200 else (
        (photo.width, photo.height) if photo is not None else (1, 1))
    if look == "photo":
        img = _cover(photo, w, h, *focus_on(aim_at, size, w, h, PHOTO_AIM))
        _fade(img, "#000000", 0, round(h * 0.26), 175, 0)
        _fade(img, c["bg"], round(h * 0.28), h, 0, 245)
        used.append([0, 0, w, h])
        d = ImageDraw.Draw(img)
        _label(d, m, m, spec.get("label", ""), c, True)
        rows, height, cut = _fit_block(d, big, small, width, round(h * 0.48) - reserve, [
            ((88, 56), 3, 38, 3), ((76, 46), 3, 36, 2), ((64, 40), 4, 34, 2), ((56, 36), 4, 32, 1)])
        words_top = block_bottom - reserve - height
        colours = on_photo
    elif look == "split":
        ph = round(h * 0.52)
        img = Image.new("RGB", (w, h), c["bg"])
        fy, fx = focus_on(aim_at, size, w, ph, SPLIT_AIM) if aim_at else (0.35, 0.5)
        img.paste(_cover(photo, w, ph, fy, fx), (0, 0))
        _fade(img, c["bg"], ph - 240, ph, 0, 255)
        _fade(img, "#000000", 0, round(h * 0.2), 160, 0)
        used.append([0, 0, w, ph - 120])
        d = ImageDraw.Draw(img)
        _label(d, m, m, spec.get("label", ""), c, True)
        rows, height, cut = _fit_block(d, big, small, width, block_bottom - ph - 10 - reserve, [
            ((76, 50), 3, 34, 2), ((66, 44), 3, 32, 2), ((58, 40), 3, 30, 2), ((50, 34), 3, 28, 2),
            ((44, 30), 3, 28, 1)])
        words_top = block_bottom - reserve - height
        colours = on_panel
    elif look in ("framed", "pair"):
        img = Image.blend(_cover(photo, w, h).filter(ImageFilter.GaussianBlur(36)), Image.new("RGB", (w, h), c["bg"]), 0.55)
        d = ImageDraw.Draw(img)
        top = _label(d, m, round(m * 0.6), spec.get("label", ""), c, False) + 16
        words_room = max(150, min(round(h * 0.34), block_bottom - reserve - top - 34 - round(h * 0.4)))
        rows, height, cut = _fit_block(d, big, small, width, words_room, [
            ((72, 50), 3, 34, 2), ((62, 42), 3, 32, 2), ((54, 38), 3, 30, 2), ((46, 32), 3, 28, 2),
            ((40, 30), 3, 28, 1), ((36, 28), 3, 26, 1)])
        words_top = block_bottom - reserve - height
        box_h = max(240, words_top - 34 - top)          # the pictures take all the room the words leave (40% or more)
        gap = round(w * 0.022)
        pics = []
        if look == "pair" or (second is not None and photo.width < photo.height * 1.25):
            bw = (width - gap) // 2                     # two pictures side by side, each filling its half
            for k, pic in enumerate((photo, second)):
                fy, fx = focus_on(aim_at, size, bw, box_h, SPLIT_AIM) if k == 0 and aim_at else (0.3, 0.5)
                pics.append((_cover(pic, bw, box_h, fy, fx), m + k * (bw + gap), top, False))
        else:
            fg = _contain(photo, width, box_h)
            ratio = photo.width / photo.height
            if fg.width >= width - 2 and box_h - fg.height > 40:      # a wide photo with room left under it:
                fh = min(box_h, round(width / ratio * 1.35))           # trimmed a little at the sides to fill it
                fg = _cover(photo, width, fh, *focus_on(aim_at, size, width, fh, SPLIT_AIM))
            elif fg.width < width * 0.82 and ratio >= 1.2:             # nearly as wide: fill the width
                fh = min(box_h, round(width / ratio * 1.18))
                fg = _cover(photo, width, fh, *focus_on(aim_at, size, width, fh, SPLIT_AIM))
            x = (w - fg.width) // 2
            pics.append((fg, x, top, False))
            if second is not None:                      # a wide photo: the second one in its lower corner
                iw = round(fg.width * 0.36)
                ih = min(round(iw * second.height / second.width), round(fg.height * 0.62))
                pics.append((_cover(second, iw, ih, 0.3), x + fg.width - iw - 18, top + fg.height - ih - 18, True))
        used += _framed_pictures(img, pics)
        d = ImageDraw.Draw(img)
        colours = on_photo
    elif look == "number":
        if photo is not None:
            img = Image.blend(_cover(photo, w, h).filter(ImageFilter.GaussianBlur(30)), Image.new("RGB", (w, h), c["bg"]), 0.72)
        else:
            img = Image.new("RGB", (w, h), c["bg"])
        d = ImageDraw.Draw(img)
        top = _label(d, m, m, spec.get("label", ""), c, photo is not None) + 30
        rows, height, cut = _fit_block(d, big, small, width, round(h * 0.36), [
            ((70, 46), 3, 34, 2), ((60, 40), 3, 32, 2), ((50, 34), 3, 30, 2), ((44, 30), 3, 28, 1)])
        words_top = block_bottom - reserve - height
        number = str(spec.get("number") or big)
        nf, ns, _ = _fit(d, number, width - 8, 1, 230, 80, step=10)
        ny = max(top, words_top - int(ns * 1.15) - 30)
        d.text((m, ny), number, font=nf, fill=c["accent"], stroke_width=3, stroke_fill=c["accent"])
        used.append([m, ny, m + d.textlength(number, font=nf), ny + int(ns * 1.15)])
        colours = on_photo if photo is not None else on_panel
    else:
        if photo is not None:           # 1.9.1, his word, 7 Dec 2026: "there is no background image, you could do better"
            img = Image.blend(_cover(photo, w, h).filter(ImageFilter.GaussianBlur(14)), Image.new("RGB", (w, h), c["bg"]),
                              0.62)
        else:
            img = Image.new("RGB", (w, h), c["bg"])
        d = ImageDraw.Draw(img)
        top = _label(d, m, m, spec.get("label", ""), c, photo is not None) + 50
        rows, height, cut = _fit_block(d, big, small, width, block_bottom - top - reserve, [
            ((100, 60), 5, 42, 3), ((84, 50), 5, 38, 3), ((70, 44), 6, 34, 3), ((58, 36), 6, 30, 3)])
        words_top = top + max(0, round((block_bottom - top - height - reserve) * 0.35))
        colours = on_photo if photo is not None else on_panel
    _draw_rows(d, rows, m, words_top, colours)
    words = _rows_box(d, rows, m, words_top)
    pills = _draw_chips(d, chips, m, words_top + height + 22, c)
    if pills:
        words[3] = max(b[3] for b in pills)
    used.append([m, words[1], m + width, words[3]])     # a block of words takes its column, like a designer reads it
    if spec.get("label"):
        used.append([m, round(m * 0.6), m + d.textlength(str(spec["label"]).upper(), font=_font(30)), m + 60])
    footer = str(spec.get("footer") or "")
    top_of_footer = _footer(d, footer, m, bottom, room, c["accent"])
    if footer:
        used.append([m, top_of_footer, m + min(room, d.textlength(footer, font=_font(30))), bottom])
    if mark:
        _mark(img, mark, mark_size, mark_gap)
        used.append([w - mark_gap - mark_size - 8, h - mark_gap - mark_size - 8, w - mark_gap, h - mark_gap])
    out = spec["out"]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "JPEG", quality=90, optimize=True)
    Path(out).with_suffix(".json").write_text(json.dumps(
        {"filled": round(filled(used, w, h), 3), "cut": bool(cut), "look": look, "points": len(chips)}))
    return out


def measure(out: str) -> dict:
    """What post() noted next to its picture (how much of the square is used, words cut), read once and removed."""
    side = Path(out).with_suffix(".json")
    try:
        got = json.loads(side.read_text())
    except (OSError, ValueError):
        return {}
    side.unlink(missing_ok=True)
    return got if isinstance(got, dict) else {}


# --- a numbered sheet of the pictures found, for the AI to choose from in one look (1.9.2) ----------------------

def sheet(settings, paths: list, out: str) -> str | None:
    """The pictures side by side, each with its number, on one JPEG (at most 9). Like render(): Pillow here, else
    Vidur's own Python. None when it can't be made."""
    spec = {"sheet": [str(x) for x in paths][:9], "out": out}
    try:
        import PIL  # noqa: F401
    except ImportError:
        pass
    else:
        try:
            return _sheet(spec)
        except (OSError, ValueError):
            return None
    py = Path(str(settings.get("linkedin.card_python") or "~/.hermes/vidur/venv/bin/python")).expanduser()
    if not py.is_file():
        return None
    release()
    r = subprocess.run([str(py), "-m", "vidur.publish.card", json.dumps(spec)],
                       cwd=str(PACKAGE_ROOT), capture_output=True, text=True, timeout=90)
    return out if r.returncode == 0 and Path(out).is_file() else None


def _sheet(spec: dict) -> str:
    from PIL import Image, ImageDraw
    paths = spec["sheet"]
    cols = 3 if len(paths) > 4 else 2
    tw, th, gap = 300, 220, 8
    lines = -(-len(paths) // cols)
    img = Image.new("RGB", (cols * tw + (cols + 1) * gap, lines * th + (lines + 1) * gap), "#202020")
    d = ImageDraw.Draw(img)
    for k, path in enumerate(paths):
        x, y = gap + (k % cols) * (tw + gap), gap + (k // cols) * (th + gap)
        try:
            with Image.open(path) as p:
                pic = _contain(p.convert("RGB"), tw, th)
        except OSError:
            continue
        img.paste(pic, (x + (tw - pic.width) // 2, y + (th - pic.height) // 2))
        d.ellipse([x + 6, y + 6, x + 58, y + 58], fill="#FFD400", outline="#000000", width=3)
        d.text((x + 32, y + 32), str(k + 1), font=_font(34), fill="#000000", anchor="mm")
    Path(spec["out"]).parent.mkdir(parents=True, exist_ok=True)
    img.save(spec["out"], "JPEG", quality=80)
    return spec["out"]


# What the card's font can't draw (found on the first real run, 5 Dec 2026: "Take‑Two" with a non-breaking hyphen
# showed a box): the plain form of the character, or nothing.
SWAP = {"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2015": "-", "\u2212": "-",
        "\u00a0": " ", "\u202f": " ", "\u2009": " ", "\u2007": " ", "\u200b": "", "\u2022": "·", "\u00d7": "x",
        "\u2032": "'", "\u2033": '"', "\u20b9": "Rs "}


@functools.lru_cache(maxsize=1024)
def _ink(ch: str) -> bytes:
    from PIL import Image, ImageDraw
    im = Image.new("L", (64, 64))
    ImageDraw.Draw(im).text((8, 8), ch, font=_font(32), fill=255)
    return im.tobytes()


def drawable(text: str) -> str:
    """The text with every character the font can't draw swapped for its plain form (é → e, – → -) or left out."""
    out = []
    for ch in str(text or ""):
        ch = SWAP.get(ch, ch)
        if len(ch) == 1 and ord(ch) > 126 and _ink(ch) == _ink("\uffff"):
            ch = unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode()
        out.append(ch)
    return re.sub(r" {2,}", " ", "".join(out)).strip()


def small_copy(settings, path: str, out: str, most: int = 768) -> str | None:
    """A small JPEG of a picture (its longest side `most` px), to show an AI that sees pictures; None when no Python
    here can make one. Like render(): Pillow here, else Vidur's own Python."""
    spec = {"shrink": path, "out": out, "most": most}
    try:
        import PIL  # noqa: F401
    except ImportError:
        pass
    else:
        try:
            return _small(spec)
        except (OSError, ValueError):
            return None
    py = Path(str(settings.get("linkedin.card_python") or "~/.hermes/vidur/venv/bin/python")).expanduser()
    if not py.is_file():
        return None
    release()
    r = subprocess.run([str(py), "-m", "vidur.publish.card", json.dumps(spec)],
                       cwd=str(PACKAGE_ROOT), capture_output=True, text=True, timeout=60)
    return out if r.returncode == 0 and Path(out).is_file() else None


def cut_band(settings, path: str, out: str, edge: str, share: float) -> str | None:
    """The picture without its top or bottom `share` (a meme's caption band), as a JPEG at `out`; None when no Python
    here can make it. Like small_copy(): Pillow here, else Vidur's own Python (8 Dec 2026: the timed jobs' Python has
    no Pillow, so a trim there did nothing)."""
    spec = {"trim": path, "out": out, "edge": edge, "share": share}
    try:
        import PIL  # noqa: F401
    except ImportError:
        pass
    else:
        try:
            return _trim(spec)
        except (OSError, ValueError):
            return None
    py = Path(str(settings.get("linkedin.card_python") or "~/.hermes/vidur/venv/bin/python")).expanduser()
    if not py.is_file():
        return None
    release()
    r = subprocess.run([str(py), "-m", "vidur.publish.card", json.dumps(spec)],
                       cwd=str(PACKAGE_ROOT), capture_output=True, text=True, timeout=60)
    return out if r.returncode == 0 and Path(out).is_file() else None


def _trim(spec: dict) -> str:
    from PIL import Image
    with Image.open(spec["trim"]) as p:
        pic = p.convert("RGB")
    w, h = pic.size
    cut = int(h * float(spec.get("share") or 0.3))
    pic = pic.crop((0, cut, w, h) if spec.get("edge") == "top" else (0, 0, w, h - cut))
    Path(spec["out"]).parent.mkdir(parents=True, exist_ok=True)
    pic.save(spec["out"], "JPEG", quality=92)
    return spec["out"]


def _small(spec: dict) -> str:
    from PIL import Image
    with Image.open(spec["shrink"]) as p:
        pic = p.convert("RGB")
    pic.thumbnail((int(spec.get("most") or 768),) * 2)
    Path(spec["out"]).parent.mkdir(parents=True, exist_ok=True)
    pic.save(spec["out"], "JPEG", quality=82)
    return spec["out"]


def closest(settings, target: str, among: list) -> int | None:
    """Which of the pictures `among` is the same as `target` (the copy Telegram gives back when he replies to a card:
    smaller, recompressed): its index, or None. Like render(): Pillow here, else Vidur's own Python."""
    spec = {"match": str(target), "among": [str(x) for x in among]}
    try:
        import PIL  # noqa: F401
    except ImportError:
        pass
    else:
        try:
            got = _match(spec)
        except (OSError, ValueError):
            return None
        return got if got >= 0 else None
    py = Path(str(settings.get("linkedin.card_python") or "~/.hermes/vidur/venv/bin/python")).expanduser()
    if not py.is_file():
        return None
    release()
    r = subprocess.run([str(py), "-m", "vidur.publish.card", json.dumps(spec)],
                       cwd=str(PACKAGE_ROOT), capture_output=True, text=True, timeout=60)
    out = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    return int(out) if r.returncode == 0 and out.isdigit() else None


def _match(spec: dict) -> int:
    from PIL import Image, ImageChops, ImageStat
    with Image.open(spec["match"]) as t:
        a = t.convert("RGB").resize((24, 24))
    best, score = -1, 99.0
    for i, path in enumerate(spec.get("among") or []):
        try:
            with Image.open(path) as x:
                b = x.convert("RGB").resize((24, 24))
        except OSError:
            continue
        means = ImageStat.Stat(ImageChops.difference(a, b)).mean
        diff = sum(means) / len(means)
        if diff < score:
            best, score = i, diff
    return best if score < 14 else -1


def helper(settings, spec: dict, timeout: int = 120):
    """Run one job of design.py or vision.py (spec "kit": 2, or "vision": the job) where Pillow is: here, else in
    Vidur's own Python. Returns what the job returns (vision's answer as JSON, read back), or None when it couldn't
    run."""
    try:
        import PIL  # noqa: F401
    except ImportError:
        pass
    else:
        try:
            got = _draw_spec(spec)
        except (OSError, ValueError):
            return None
        return json.loads(got) if spec.get("vision") else got
    py = Path(str(settings.get("linkedin.card_python") or "~/.hermes/vidur/venv/bin/python")).expanduser()
    if not py.is_file():
        return None
    try:
        release()
        r = subprocess.run([str(py), "-m", "vidur.publish.card", json.dumps(spec)],
                           cwd=str(PACKAGE_ROOT), capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None
    out = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    if r.returncode != 0 or not out:
        return None
    if spec.get("vision"):
        try:
            return json.loads(out)
        except ValueError:
            return None
    return out


def _draw_spec(s: dict) -> str:
    if s.get("vision"):                          # 1.10.0: fingerprints, re-cuts, faces, A/B sheets (vision.py)
        from . import vision
        return json.dumps(vision.run(s))
    if s.get("match"):
        return str(_match(s))
    if s.get("shrink"):
        return _small(s)
    if s.get("trim"):
        return _trim(s)
    if s.get("sheet"):
        return _sheet(s)
    if s.get("kit") == 2:                        # the Instagram cards since 1.10.0 (design.py)
        from . import design
        if s.get("slide") == "meme":             # 1.14.0: the meme card's layouts (memecard.py)
            from . import memecard
            return memecard.draw(s)
        if s.get("slide") == "reel-frame":       # 1.14.0: a GIF meme's Reel frame
            from . import memecard
            return memecard.reel_frame(s)
        return design.facts_slide(s) if s.get("slide") == "facts" else design.post(s)
    s = {**s, **{k: drawable(s[k]) for k in ("big", "small", "footer", "label", "number") if s.get(k)}}
    if s.get("layout") and s.get("points"):
        s["points"] = [drawable(str(x)) for x in s["points"]]
    if s.get("layout"):
        return post(s)
    points = [{"text": drawable(p.get("text")), "icon": p.get("icon")} for p in s.get("points") or []
              if isinstance(p, dict)]
    return draw(s["big"], s.get("small", ""), s.get("footer", ""), s["out"], s.get("colours"),
                tuple(s.get("size") or (SIZE, SIZE)), s.get("label", ""), s.get("mark"), points,
                s.get("photo"), s.get("photo2"))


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
