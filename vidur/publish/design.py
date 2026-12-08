"""Vidur's Instagram cards since 1.10.0: 4:5 (1080 x 1350), the Montserrat font, colours from each photo, every word
checked, no head cut and no word on a face.

His words, 7 Dec 2026, on the templates he ranked: "template number 2, then template number 1 and 3, which is equally
good, then template number 4 … when we put two photo above and below … the face or the main content would cut. And
fifth, I would not recommend because there is no image to show, only text"; for the phones "the two photos which is
side by side is looks more good"; "switch to the taller 4:5 size"; "You can use any color gradient you want. Just have
a knowledge about which combination of colors looks better"; and on template 2: "the head of the Doctor Doom is being
cut out … that's the problem you need to fix … if you have any way to found this problem prior before you send to AI,
then that's well and good".

The looks (LOOKS, his order first):
- corner: the big photo edge to edge at the top, fading into the card's dark colour where the words sit, a second
  photo in its top corner with a white edge (his template 2);
- split: the same with one photo;
- inset: the photo framed (rounded, shadowed) over its own blurred copy, the second photo in its corner (template 1);
- framed: the same with one photo (template 3);
- pair: two photos side by side, never one above the other (template 4; the phones);
- photo: the photo fills the card and the words sit on a fade at its foot, only where no face is;
- text: the words alone, only when there is no picture at all (template 5, which he would not use).

Every crop keeps the faces (else the main subject) whole with room above the head; the second photo goes to a corner
with no face under it. Next to the picture goes <out>.json with what code measured, for the critic (critic.py):
the share of the card used, words cut short, every word's contrast and the words that don't read, faces cut by an edge
and faces covered by a word, the name plate or the second photo.

Drawn with Pillow only (no numpy); runs in Vidur's own Python on the server (card.render).
"""
from __future__ import annotations

import functools
import json
import re
import unicodedata
from pathlib import Path

from . import colour

SIZE = (1080, 1350)               # 4:5 (his yes, 7 Dec 2026): the grid's 3:4 crop takes 34 px a side, not 135
LOOKS = ("corner", "split", "inset", "framed", "pair", "photo", "text")
TWO = ("corner", "inset", "pair")  # the looks with two photos
FONT_DIR = Path(__file__).resolve().parent / "fonts"
M = 64                            # the side margin: text and the mark stay inside the grid's crop
TOP = 56                          # the name plate's top
MARK, MARK_GAP = 96, 56
INSET_SHARE = 0.34                # the second photo's width, a share of the card (or of the framed photo)
HEADROOM = {"corner": 0.15, "split": 0.15, "photo": 0.12, "inset": 0.07, "framed": 0.07, "pair": 0.07, "small": 0.06}
FACE_AIM = 0.36                   # where the faces' middle goes, a share of the crop's height from its top
BACKGROUND = 0.4                  # a face under 40% of the biggest one's area is an extra far behind: it may be covered


@functools.lru_cache(maxsize=32)
def font(size: int, weight: str = "ExtraBold"):
    from PIL import ImageFont
    path = FONT_DIR / f"Montserrat-{weight}.otf"
    try:
        return ImageFont.truetype(str(path), size)
    except OSError:
        return ImageFont.load_default(size=size)


# --- characters the font can't draw --------------------------------------------------------------------------
SWAP = {"‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "―": "-", "−": "-",
        " ": " ", " ": " ", " ": " ", " ": " ", "​": "", "•": "·", "×": "x",
        "′": "'", "″": '"'}


@functools.lru_cache(maxsize=2048)
def _ink(ch: str) -> bytes:
    from PIL import Image, ImageDraw
    im = Image.new("L", (64, 64))
    ImageDraw.Draw(im).text((8, 8), ch, font=font(32), fill=255)
    return im.tobytes()


def safe(text: str) -> str:
    """The text with what Montserrat can't draw swapped for its plain form or left out (Hindi letters, emoji)."""
    out = []
    for ch in str(text or ""):
        ch = SWAP.get(ch, ch)
        if len(ch) == 1 and ord(ch) > 126 and _ink(ch) == _ink("￿"):
            ch = unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode()
        out.append(ch)
    return re.sub(r" {2,}", " ", "".join(out)).strip()


# --- pictures -------------------------------------------------------------------------------------------------
def _open(path):
    from . import card
    pic = card._open(path)
    if pic is None:
        return None, None
    full = (pic.width, round(pic.height / (1 - card.TRIM))) if pic.height > 200 else pic.size
    return pic, full


def _boxes(boxes, full):
    from . import card
    return card._boxes_after_trim([b for b in boxes or [] if len(b) == 4], full)


def main_faces(faces) -> list:
    faces = [b for b in faces or [] if len(b) == 4]
    if not faces:
        return []
    area = [max(0.0, (b[2] - b[0]) * (b[3] - b[1])) for b in faces]
    top = max(area)
    return [b for b, a in zip(faces, area) if a >= top * BACKGROUND]


def keep_boxes(faces, subject) -> list:
    """What a crop must keep whole: the faces that matter; with none, the top of the main subject (its head)."""
    found = main_faces(faces)
    if found:
        return found
    if subject and len(subject) == 4:
        x0, y0, x1, y1 = subject
        return [[x0, y0, x1, y0 + (y1 - y0) * 0.35]]
    return []


def fit(pic, full, w: int, h: int, faces=None, subject=None, headroom: float = 0.07, aim: float = FACE_AIM,
        xaim: float = 0.5):
    """The picture cropped to cover w x h around what it must keep (keep_boxes), the top of it at least `headroom`
    of the height below the edge. A group (key art with many faces) that can't fit whole keeps its biggest faces that
    fit together; of a group (four or more main faces) only those count when cut, of two or three faces every one. Returns (image, {"keep": the main faces seen in the crop, in its pixels, "cut": how many main faces
    an edge slices through (partly seen), "faces": whether there were faces})."""
    from PIL import Image
    faces, subject = _boxes(faces, full), (_boxes([subject], full) or [None])[0] if subject else None
    every = keep_boxes(faces, subject)
    pw, ph = pic.size
    s = max(w / pw, h / ph)
    rw, rh = max(w, round(pw * s)), max(h, round(ph * s))
    img = pic.resize((rw, rh), Image.LANCZOS, reducing_gap=3.0)
    keep: list = []
    for b in sorted(every, key=lambda b: -(b[2] - b[0]) * (b[3] - b[1])):     # the biggest faces first
        test = keep + [b]
        span_w = (max(x[2] for x in test) - min(x[0] for x in test)) * rw
        span_h = (max(x[3] for x in test) - min(x[1] for x in test)) * rh
        if not keep or (span_w <= w * 0.96 and span_h <= h * (1 - headroom)):
            keep = test
    if keep:
        kx0, ky0 = min(b[0] for b in keep) * rw, min(b[1] for b in keep) * rh
        kx1, ky1 = max(b[2] for b in keep) * rw, max(b[3] for b in keep) * rh
        oy = (ky0 + ky1) / 2 - aim * h
        oy = min(oy, ky0 - headroom * h)              # room above the head
        if ky1 - ky0 <= h * (1 - headroom):
            oy = max(oy, ky1 - h + 4)                 # and the chin inside
        ox = (kx0 + kx1) / 2 - xaim * w
    else:
        oy, ox = (rh - h) * (0.3 if ph > pw else 0.45), (rw - w) / 2
    oy, ox = min(max(0.0, oy), rh - h), min(max(0.0, ox), rw - w)
    img = img.crop((round(ox), round(oy), round(ox) + w, round(oy) + h))
    tol = 0.02 * h
    seen, cut = [], 0
    group = len(every) >= 4                           # key art of a team: its side faces may go, its heroes not
    for b in every:
        x0, y0, x1, y1 = b[0] * rw - ox, b[1] * rh - oy, b[2] * rw - ox, b[3] * rh - oy
        area = max(1.0, (x1 - x0) * (y1 - y0))
        inside = max(0.0, min(x1, w) - max(x0, 0)) * max(0.0, min(y1, h) - max(y0, 0)) / area
        if inside >= 0.5:
            seen.append([x0, y0, x1, y1])
        if b in keep and (x0 < -tol or y0 < -tol or x1 > w + tol or y1 > h + tol):
            cut += 1                                  # a face it meant to keep, cut
        elif b not in keep and not group and 0.15 < inside < 0.9:
            cut += 1                                  # another main face (of two or three), sliced by an edge
    return img, {"keep": seen, "cut": cut, "faces": bool(main_faces(faces))}


def grade(img):
    """A light house grade: auto-contrast (not on a dark photo), contrast and colour up 6%, then one gentle sharpen."""
    from PIL import ImageEnhance, ImageFilter, ImageOps, ImageStat
    if ImageStat.Stat(img.convert("L").resize((32, 32))).mean[0] > 50:
        img = ImageOps.autocontrast(img, cutoff=0.5)
    img = ImageEnhance.Color(ImageEnhance.Contrast(img).enhance(1.06)).enhance(1.06)
    return img.filter(ImageFilter.UnsharpMask(1.0, 70, 3))


def _mask(w: int, h: int, r: int, scale: int = 4):
    from PIL import Image, ImageDraw
    m = Image.new("L", (w * scale, h * scale), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w * scale - 1, h * scale - 1], r * scale, fill=255)
    return m.resize((w, h), Image.LANCZOS)


def place(img, pic, x: int, y: int, r: int = 32, edge: int = 0, shadow=(0, 20, 32, 0.6)) -> list:
    """Paste a picture with rounded corners, a soft shadow and a contact shadow (and a white edge); its box."""
    from PIL import Image, ImageDraw, ImageFilter
    w, h = pic.size
    for dx, dy, blur, strength in (shadow, (0, 4, 6, 0.3)):
        sh = Image.new("L", img.size, 0)
        ImageDraw.Draw(sh).rounded_rectangle([x - edge + dx, y - edge + dy, x + w + edge + dx, y + h + edge + dy],
                                             r + edge, fill=round(255 * strength))
        img.paste((0, 0, 0), (0, 0, img.width, img.height), sh.filter(ImageFilter.GaussianBlur(blur)))
    if edge:
        img.paste((255, 255, 255), (x - edge, y - edge, x + w + edge, y + h + edge),
                  _mask(w + 2 * edge, h + 2 * edge, r + edge))
    img.paste(pic, (x, y), _mask(w, h, r))
    return [x - edge, y - edge, x + w + edge, y + h + edge]


def blurred(photo, w: int, h: int, ground, word_boxes, target: float = 0.06):
    """The photo blurred (at an eighth of its size), a little more colour, and the card's dark colour laid over it,
    as strongly as the brightest pixel behind the words needs to come down to `target` luminance."""
    from PIL import Image, ImageEnhance, ImageFilter
    bg = photo.copy()
    s = max(w / bg.width, h / bg.height)
    bg = bg.resize((max(w, round(bg.width * s)), max(h, round(bg.height * s))), Image.BILINEAR)
    bg = bg.crop(((bg.width - w) // 2, (bg.height - h) // 2, (bg.width - w) // 2 + w, (bg.height - h) // 2 + h))
    bg = bg.resize((w // 8, h // 8), Image.BILINEAR).filter(ImageFilter.GaussianBlur(5)).resize((w, h), Image.BICUBIC)
    bg = ImageEnhance.Color(bg).enhance(1.1)
    worst = max([colour.lum(colour.hardest(bg, b)) for b in word_boxes] or [colour.lum(colour.hardest(bg, (0, 0, w, h)))])
    alpha = max(0.38, colour.overlay_for(worst, target))
    return Image.blend(bg, Image.new("RGB", (w, h), ground), min(0.88, alpha))


def fade(img, ground, start: int, end: int, a0: float = 0.0, a1: float = 1.0, ease: float = 1.6) -> None:
    """Lay the ground colour over rows start..end, from a0 to a1 (eased), a1 below."""
    from PIL import Image
    w, h = img.size
    col = Image.new("L", (1, h))
    span = max(1, end - start)
    col.putdata([round(255 * (a0 if y <= start else a1 if y >= end else
                              a0 + (a1 - a0) * ((y - start) / span) ** ease)) for y in range(h)])
    img.paste(Image.new("RGB", (w, h), ground), (0, 0), col.resize((w, h)))


# --- words ----------------------------------------------------------------------------------------------------
def _norm(t: str) -> str:
    return re.sub(r"[^\w₹%$.]", "", t.lower()).strip(".")


def tokens(text: str, hi) -> list:
    """The headline's words, (text, highlighted); highlighted neighbours stay together on one line."""
    want = {_norm(w) for h in hi or [] for w in str(h).split() if _norm(w)}
    out: list = []
    for t in text.split():
        lit = _norm(t) in want
        if lit and out and out[-1][1]:
            out[-1] = (out[-1][0] + " " + t, True)
        else:
            out.append((t, lit))
    return out


def _wrap(d, words, f, width) -> list:
    lines, cur = [], []
    for w in words:
        test = " ".join(t for t, _ in cur + [w]).replace(" ", " ")
        if cur and d.textlength(test, font=f) > width:
            lines.append(cur)
            cur = [w]
        else:
            cur.append(w)
    if cur:
        lines.append(cur)
    return lines


def wrap(d, words, f, width) -> list:
    """Lines of words; never one word alone on the last line when a narrower wrap avoids it."""
    lines = _wrap(d, words, f, width)
    if len(lines) > 1 and len(lines[-1]) == 1:
        for k in range(1, 9):
            again = _wrap(d, words, f, width * (1 - 0.04 * k))
            if len(again) == len(lines) and len(again[-1]) > 1:
                return again
    return lines


def _line(ln) -> str:
    return " ".join(t for t, _ in ln).replace(" ", " ")


def fit_text(d, words, width, max_lines, big, small, weight="ExtraBold", step=4):
    """(font, size, lines, cut): the biggest size whose lines fit; cut when even the smallest needed an ending '…'."""
    for size in range(big, small - 1, -step):
        f = font(size, weight)
        lines = wrap(d, words, f, width)
        if len(lines) <= max_lines and all(d.textlength(_line(ln), font=f) <= width for ln in lines):
            return f, size, lines, False
    f = font(small, weight)
    lines = wrap(d, words, f, width)[:max_lines]
    if lines:
        t, lit = lines[-1][-1]
        lines[-1] = lines[-1][:-1] + [(t.rstrip(" .,;:!?") + "…", lit)]
        while len(lines[-1]) > 1 and d.textlength(_line(lines[-1]), font=f) > width:
            lines[-1] = lines[-1][:-2] + [(lines[-1][-2][0] + "…", lines[-1][-2][1])]
    return f, small, lines, True


def tracked_len(d, text, f, track=0.06) -> float:
    return sum(d.textlength(ch, font=f) + f.size * track for ch in text) - f.size * track


def gradient_box(img, box, a, b, r) -> None:
    """A rounded box filled with a left-to-right gradient from colour a to b."""
    from PIL import Image
    x0, y0, x1, y1 = (int(v) for v in box)
    w, h = max(1, x1 - x0), max(1, y1 - y0)
    row = Image.new("RGB", (w, 1))
    row.putdata([tuple(round(a[i] + (b[i] - a[i]) * x / max(1, w - 1)) for i in range(3)) for x in range(w)])
    img.paste(row.resize((w, h)), (x0, y0), _mask(w, h, r))


class Words:
    """The block of words at the foot of a card, laid out from the bottom up: the headline, the small line, the
    facts as pills, the source line; Vidur's mark sits to the right of the source line."""

    def __init__(self, d, w: int, h: int, big: str, hi, small: str, points, footer: str, tall_headline=False):
        self.width = w - 2 * M
        self.footer = footer
        self.foot_y = h - MARK_GAP - 30
        f, size, lines, cut = fit_text(d, tokens(big, hi), self.width, 4 if tall_headline else 3,
                                       112 if tall_headline else 88, 64 if tall_headline else 60)
        self.hf, self.hsize, self.hlines, self.cut = f, size, lines, cut
        self.lead = round(size * 1.1)
        self.sf = font(38, "Medium")
        sub = wrap(d, [(t, False) for t in small.split()], self.sf, self.width)
        if len(sub) > 2:
            self.cut = True
            sub = sub[:2]
            sub[-1] = sub[-1] + [("…", False)]
        self.sub = sub
        self.pf = font(30, "Bold")
        self.pills = []
        x = 0
        for t in points or []:
            t = str(t).strip()
            pw = round(d.textlength(t, font=self.pf)) + 2 * 24
            if t and x + pw <= self.width:
                self.pills.append((x, pw, t))
                x += pw + 14
        self.pills_h = 58 if self.pills else 0
        bottom = h - 172                                # above the mark and the source line
        self.pills_y = bottom - self.pills_h
        self.sub_h = round(38 * 1.32) * len(self.sub)
        self.sub_y = self.pills_y - (28 if self.pills else 0) - self.sub_h
        self.head_h = self.lead * len(self.hlines)
        self.head_y = self.sub_y - round(size * 0.42) - self.head_h

    def top(self) -> int:
        return self.head_y

    def move(self, dy: int) -> None:
        self.head_y += dy
        self.sub_y += dy
        self.pills_y += dy

    def boxes(self) -> dict:
        return {"headline": (M, self.head_y, M + self.width, self.head_y + self.head_h),
                "subline": (M, self.sub_y, M + self.width, self.sub_y + self.sub_h),
                "footer": (M, self.foot_y, M + self.width - MARK - 30, self.foot_y + 32)}


def _plate_text(img, d, box, text, f, a, b, track=0.0) -> None:
    gradient_box(img, box, a, b, (box[3] - box[1]) // 2)
    x = box[0] + 24
    y = (box[1] + box[3]) / 2
    if track:
        for ch in text:
            d.text((x, y), ch, font=f, fill=colour.WHITE, anchor="lm")
            x += d.textlength(ch, font=f) + f.size * track
    else:
        d.text((x, y), text, font=f, fill=colour.WHITE, anchor="lm")


def label_box(d, label: str) -> tuple:
    f = font(30, "Bold")
    tw = tracked_len(d, label.upper(), f)
    return (M, TOP, M + round(tw) + 48, TOP + 56)


def _mark(img, path: str | None) -> list | None:
    if not path or not Path(path).is_file():
        return None
    from . import card
    card._mark(img, path, MARK, MARK_GAP)
    w, h = img.size
    return [w - MARK_GAP - MARK - 8, h - MARK_GAP - MARK - 8, w - MARK_GAP, h - MARK_GAP]


def _overlap(a, b, pad: float = 0) -> bool:
    return a[0] - pad < b[2] and b[0] - pad < a[2] and a[1] - pad < b[3] and b[1] - pad < a[3]


# --- the card -------------------------------------------------------------------------------------------------
def post(spec: dict) -> str:
    """Draw the card (spec: look, photo, photo2, faces, subject, faces2, subject2, big, hi, small, points, footer,
    label, mark, out, size) and note what code measured next to it (<out>.json). Raises ValueError when a look's
    photo can't be opened (the caller tries another)."""
    from PIL import Image, ImageDraw
    w, h = (int(x) for x in (spec.get("size") or SIZE))
    look = spec.get("look") if spec.get("look") in LOOKS else "text"
    photo, full = _open(spec.get("photo"))
    second, full2 = _open(spec.get("photo2")) if look in TWO else (None, None)
    if look != "text" and photo is None:
        raise ValueError(f"the photo for the '{look}' look could not be opened")
    if second is not None:
        from . import card
        if card._alike(photo, second):             # one picture twice (a poster at two sizes): one picture
            second = None
    if look in TWO and second is None:
        look = {"corner": "split", "inset": "framed", "pair": "framed"}[look]
    pal = given_palette(spec) or (colour.palette(photo, second) if photo is not None else {
        "accent": colour.CURATED[0], "base": (14, 16, 24), "from_photo": False})
    ground, accent = pal["base"], pal["accent"]
    plate_a, plate_b = colour.plate_pair(accent)
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    label = safe(spec.get("label") or "")
    words = Words(probe, w, h, safe(spec.get("big") or ""), [safe(x) for x in spec.get("hi") or []],
                  safe(spec.get("small") or ""), [safe(str(x)) for x in spec.get("points") or []],
                  safe(spec.get("footer") or ""), tall_headline=look == "text")
    lab = label_box(probe, label) if label else None
    faces1, subject1 = spec.get("faces") or [], spec.get("subject")
    faces2, subject2 = spec.get("faces2") or [], spec.get("subject2")
    used: list = []
    guard: list = []                                   # boxes no face may sit under: the plate, the second photo, words
    kept: list = []                                    # the faces kept, in the card's pixels
    cut = 0
    pic_top = (lab[3] if lab else TOP) + 26
    word_top = words.top() - 40

    if look in ("corner", "split"):
        ph = min(h - 360, words.top() + 110)
        img = Image.new("RGB", (w, h), ground)
        iw = round(w * INSET_SHARE)
        ih = round(iw * 1.2)
        spot = None
        if look == "corner":                       # the faces away from the second photo's corner
            for xaim, sp in ((0.5, (w - M - iw, pic_top + 10)), (0.34, (w - M - iw, pic_top + 10)),
                             (0.66, (M, pic_top + 70))):
                big, info = fit(photo, full, w, ph, faces1, subject1, HEADROOM[look], xaim=xaim)
                spot = sp
                if not info["faces"] or not any(_overlap(b, [sp[0], sp[1], sp[0] + iw, sp[1] + ih], 24)
                                                for b in info["keep"]):
                    break
        else:
            big, info = fit(photo, full, w, ph, faces1, subject1, HEADROOM[look])
        img.paste(grade(big), (0, 0))
        kept += info["keep"] if info["faces"] else []
        cut += info["cut"]
        fade(img, ground, round(ph * 0.5), ph, 0.0, 1.0)
        fade(img, (0, 0, 0), 0, 210, 0.42, 0.0, ease=1.0)
        used.append([0, 0, w, round(ph * 0.8)])
        guard.append([0, round(ph * 0.62), w, h])     # where the photo fades under the words
        if look == "corner":
            small, info2 = fit(second, full2, iw, ih, faces2, subject2, HEADROOM["small"])
            box = place(img, grade(small), spot[0], spot[1], r=24, edge=8, shadow=(0, 12, 20, 0.55))
            cut += info2["cut"]
            used.append(box)
            guard.append(box)
    elif look in ("inset", "framed", "pair"):
        bh = max(300, word_top - pic_top)
        img = blurred(photo, w, h, ground, [b for b in words.boxes().values()])
        bw = w - 2 * M
        if look == "pair":
            gap = 16
            tw = (bw - gap) // 2
            for k, (pic, fl, fa, su) in enumerate(((photo, full, faces1, subject1), (second, full2, faces2, subject2))):
                tile, info = fit(pic, fl, tw, bh, fa, su, HEADROOM["pair"])
                x = M + k * (tw + gap)
                used.append(place(img, grade(tile), x, pic_top, r=28))
                kept += [[b[0] + x, b[1] + pic_top, b[2] + x, b[3] + pic_top] for b in info["keep"]] if info["faces"] else []
                cut += info["cut"]
        else:
            big, info = fit(photo, full, bw, bh, faces1, subject1, HEADROOM[look])
            used.append(place(img, grade(big), M, pic_top))
            placed = [[b[0] + M, b[1] + pic_top, b[2] + M, b[3] + pic_top] for b in info["keep"]]
            kept += placed if info["faces"] else []
            cut += info["cut"]
            if look == "inset":
                iw = round(bw * INSET_SHARE)
                ih = min(round(iw * 1.2), round(bh * 0.62))
                m2 = 28
                spots = [(M + bw - iw - m2, pic_top + bh - ih - m2), (M + m2, pic_top + bh - ih - m2),
                         (M + bw - iw - m2, pic_top + m2), (M + m2, pic_top + m2)]
                spot = next((s for s in spots if not any(_overlap(b, [s[0], s[1], s[0] + iw, s[1] + ih], 24)
                                                         for b in placed)), spots[0])
                small, info2 = fit(second, full2, iw, ih, faces2, subject2, HEADROOM["small"])
                box = place(img, grade(small), spot[0], spot[1], r=24, edge=8, shadow=(0, 12, 20, 0.55))
                cut += info2["cut"]
                guard.append(box)
    elif look == "photo":
        img, info = fit(photo, full, w, h, faces1, subject1, HEADROOM["photo"], aim=0.3)
        img = grade(img)
        kept += info["keep"] if info["faces"] else []
        cut += info["cut"]
        zone = [0, word_top, w, h]
        need = max(colour.overlay_for(colour.lum(colour.hardest(img, b)), 0.06) for b in words.boxes().values())
        fade(img, ground, max(0, word_top - 260), word_top + 40, 0.0, min(0.9, max(0.6, need)))
        fade(img, (0, 0, 0), 0, 210, 0.42, 0.0, ease=1.0)
        used.append([0, 0, w, h])
        guard.append(zone)
    else:                                              # no picture at all: the words on the card's own colour
        img = Image.new("RGB", (w, h), ground)
        fade(img, colour.with_lightness(accent, 0.3, 0.08), 0, h, 0.0, 0.55, ease=1.0)
        slack = words.top() - (pic_top + 60)
        if slack > 0:
            words.move(-round(slack * 0.45))
    if lab:
        guard.append(list(lab))
    arrow = swipe_box(w) if spec.get("arrow") else None
    if arrow:
        guard.append(list(arrow))

    before = img.copy()
    d = ImageDraw.Draw(img)
    checks: dict = {}

    def note(role, text_rgb, box, plate=None):
        bg = plate or colour.hardest(before, box, light=colour.lum(text_rgb) > 0.18)
        r, lc = colour.score(text_rgb, bg)
        checks[role] = [r, lc, colour.passes(text_rgb, bg, role)]

    if lab:
        f = font(30, "Bold")
        _plate_text(img, d, lab, label.upper(), f, plate_a, plate_b, track=0.06)
        note("plate", colour.WHITE, lab, plate=plate_a)
        used.append(list(lab))
    hb = words.boxes()["headline"]
    behind = colour.hardest(before, hb)
    lit = colour.tint(accent, behind)
    y = words.head_y
    for ln in words.hlines:
        x = M
        for t, hl in ln:
            d.text((x, y), t.replace(" ", " "), font=words.hf, fill=lit if hl else colour.WHITE)
            x += d.textlength(t.replace(" ", " ") + " ", font=words.hf)
        y += words.lead
    note("headline", colour.WHITE, hb)
    if any(hl for ln in words.hlines for _, hl in ln):
        note("highlight", lit, hb)
    sub_c = (242, 242, 242)
    for k, ln in enumerate(words.sub):
        d.text((M, words.sub_y + k * round(38 * 1.32)), _line(ln), font=words.sf, fill=sub_c)
    if words.sub:
        note("subline", sub_c, words.boxes()["subline"])
    for x, pw, t in words.pills:
        box = (M + x, words.pills_y, M + x + pw, words.pills_y + words.pills_h)
        _plate_text(img, d, box, t, words.pf, plate_a, plate_a)
    if words.pills:
        note("plate", colour.WHITE, None, plate=plate_a)
    used.append([M, words.head_y, M + words.width, words.pills_y + words.pills_h])
    if words.footer:
        ff = font(24, "SemiBold")
        fb = words.boxes()["footer"]
        grey = next((g for g in (200, 215, 230, 245, 255)
                     if colour.passes((g, g, g), colour.hardest(before, fb), "footer")), 255)
        d.text((M, words.foot_y), words.footer, font=ff, fill=(grey, grey, grey))
        note("footer", (grey, grey, grey), fb)
        used.append([M, words.foot_y, M + min(fb[2] - M, d.textlength(words.footer, font=ff)), words.foot_y + 30])
    if arrow:
        draw_swipe(img, d, arrow, plate_a, plate_b)
        note("plate", colour.WHITE, arrow, plate=plate_a)
        used.append(list(arrow))
    mk = _mark(img, spec.get("mark"))
    if mk:
        used.append(mk)
    words_box = [M, words.head_y, M + words.width, words.pills_y + words.pills_h]
    if look == "photo":
        guard.append(words_box)
    covered = sum(1 for f_ in kept if any(_overlap(f_, g) for g in guard))
    out = spec["out"]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "JPEG", quality=92, subsampling=0, optimize=True)
    from . import card
    Path(out).with_suffix(".json").write_text(json.dumps({
        "filled": round(card.filled(used, w, h), 3), "cut": bool(words.cut), "look": look,
        "points": len(words.pills), "contrast": checks,
        "unreadable": sorted({k for k, v in checks.items() if not v[2]}),
        "faces_cut": cut, "faces_covered": covered, "accent": colour.hexs(accent), "base": colour.hexs(ground),
        "photo_colour": pal["from_photo"]}))
    return out


# --- a carousel's other slides (1.11.0) -------------------------------------------------------------------------
# His yes, 7 Dec 2026 ("Carousels. I have no problem with carousels. Go ahead and build that"), the research's rule
# (private/reports/Viral Instagram content for news pages.md): slide 1 is the cover (one big picture and the hook, no
# pills, a small swipe arrow); slide 2 must make sense alone, because Instagram shows a carousel again from its second
# slide (the name, 3 to 5 facts, the source); every slide 4:5 and in the cover's colours.

SWIPE = (92, 56)                  # the swipe arrow's plate, top right, across from the account's name


def given_palette(spec: dict) -> dict | None:
    """The cover's colours for a carousel's other slides (spec "palette": {"accent", "base"} as #RRGGBB), or None."""
    p = spec.get("palette") or {}
    try:
        a, b = (tuple(int(str(p[k]).lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)) for k in ("accent", "base"))
    except (KeyError, ValueError, TypeError):
        return None
    return {"accent": a, "base": b, "from_photo": True}


def swipe_box(w: int) -> tuple:
    return (w - M - SWIPE[0], TOP, w - M, TOP + SWIPE[1])


def draw_swipe(img, d, box, a, b) -> None:
    """A small plate with a chevron: there is more to swipe to."""
    gradient_box(img, box, a, b, (box[3] - box[1]) // 2)
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    for dx in (-9, 9):
        d.line([(cx + dx - 7, cy - 13), (cx + dx + 6, cy), (cx + dx - 7, cy + 13)], fill=colour.WHITE, width=6,
               joint="curve")


FACT_FONT, FACT_PAD, FACT_GAP = 40, 26, 16


def facts_slide(spec: dict) -> str:
    """Slide 2 of a carousel (spec: photo, faces, subject, title, hi, facts, footer, label, mark, palette, out,
    size): the account's name, a framed photo, the subject's name, 3 to 5 facts on plates, the source line and the
    mark, in the cover's colours. Notes what code measured next to it, like post()."""
    from PIL import Image, ImageDraw
    w, h = (int(x) for x in (spec.get("size") or SIZE))
    photo, full = _open(spec.get("photo"))
    pal = given_palette(spec) or (colour.palette(photo) if photo is not None else {
        "accent": colour.CURATED[0], "base": (14, 16, 24), "from_photo": False})
    ground, accent = pal["base"], pal["accent"]
    plate_a, plate_b = colour.plate_pair(accent)
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    width = w - 2 * M
    label = safe(spec.get("label") or "")
    lab = label_box(probe, label) if label else None
    tf, tsize, tlines, cut = fit_text(probe, tokens(safe(spec.get("title") or ""), [safe(x) for x in spec.get("hi") or []]),
                                      width, 2, 76, 52)
    tlead = round(tsize * 1.1)
    ff = font(FACT_FONT, "Bold")
    lead = round(FACT_FONT * 1.28)
    rows = []
    for t in [safe(str(x)) for x in spec.get("facts") or [] if str(x).strip()][:5]:
        lines = wrap(probe, [(x, False) for x in t.split()], ff, width - 2 * FACT_PAD)
        if len(lines) > 2:
            cut = True
            lines = lines[:2]
            lines[-1] = lines[-1] + [("…", False)]
        rows.append(lines)
    heights = [2 * FACT_PAD + lead * len(ln) for ln in rows]
    facts_h = sum(heights) + FACT_GAP * max(0, len(rows) - 1)
    bottom = h - 172                                    # above the mark and the source line, as on the cover
    facts_y = bottom - facts_h
    title_h = tlead * len(tlines)
    title_y = facts_y - 40 - title_h
    pic_top = (lab[3] if lab else TOP) + 26
    ph = title_y - 44 - pic_top
    foot_y = h - MARK_GAP - 30
    boxes = [(M, title_y, M + width, title_y + title_h), (M, facts_y, M + width, bottom),
             (M, foot_y, w - M - MARK - 30, foot_y + 32)]
    if photo is not None:
        img = blurred(photo, w, h, ground, boxes)
    else:
        img = Image.new("RGB", (w, h), ground)
        fade(img, colour.with_lightness(accent, 0.3, 0.08), 0, h, 0.0, 0.55, ease=1.0)
    used, kept, faces_cut = [], [], 0
    if photo is not None and ph >= 260:
        big, info = fit(photo, full, width, ph, spec.get("faces") or [], spec.get("subject"), HEADROOM["framed"])
        used.append(place(img, grade(big), M, pic_top))
        faces_cut += info["cut"]
    elif ph > 0:                                        # no room for the photo: the words move up into its place
        shift = round(ph * 0.5)
        title_y -= shift
        facts_y -= shift
        boxes = [(M, title_y, M + width, title_y + title_h), (M, facts_y, M + width, facts_y + facts_h), boxes[2]]
    before = img.copy()
    d = ImageDraw.Draw(img)
    checks: dict = {}

    def note(role, text_rgb, box, plate=None):
        bg = plate or colour.hardest(before, box, light=colour.lum(text_rgb) > 0.18)
        r, lc = colour.score(text_rgb, bg)
        checks[role] = [r, lc, colour.passes(text_rgb, bg, role)]

    if lab:
        _plate_text(img, d, lab, label.upper(), font(30, "Bold"), plate_a, plate_b, track=0.06)
        note("plate", colour.WHITE, lab, plate=plate_a)
        used.append(list(lab))
    lit = colour.tint(accent, colour.hardest(before, boxes[0]))
    y = title_y
    for ln in tlines:
        x = M
        for t, hl in ln:
            d.text((x, y), t, font=tf, fill=lit if hl else colour.WHITE)
            x += d.textlength(t + " ", font=tf)
        y += tlead
    if tlines:
        note("headline", colour.WHITE, boxes[0])
        if any(hl for ln in tlines for _, hl in ln):
            note("highlight", lit, boxes[0])
        used.append(list(boxes[0]))
    y = facts_y
    for ln, rh in zip(rows, heights):
        box = (M, y, M + width, y + rh)
        gradient_box(img, box, plate_a, plate_a, 22)
        for k, part in enumerate(ln):
            d.text((M + FACT_PAD, y + FACT_PAD + k * lead + (lead - FACT_FONT) // 2 - 4), _line(part), font=ff,
                   fill=colour.WHITE)
        used.append(list(box))
        y += rh + FACT_GAP
    if rows:
        note("plate", colour.WHITE, None, plate=plate_a)
    footer = safe(spec.get("footer") or "")
    if footer:
        fnt = font(24, "SemiBold")
        grey = next((g for g in (200, 215, 230, 245, 255)
                     if colour.passes((g, g, g), colour.hardest(before, boxes[2]), "footer")), 255)
        d.text((M, foot_y), footer, font=fnt, fill=(grey, grey, grey))
        note("footer", (grey, grey, grey), boxes[2])
        used.append([M, foot_y, M + min(boxes[2][2] - M, d.textlength(footer, font=fnt)), foot_y + 30])
    mk = _mark(img, spec.get("mark"))
    if mk:
        used.append(mk)
    out = spec["out"]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "JPEG", quality=92, subsampling=0, optimize=True)
    from . import card
    Path(out).with_suffix(".json").write_text(json.dumps({
        "filled": round(card.filled(used, w, h), 3), "cut": bool(cut), "look": "facts", "points": len(rows),
        "contrast": checks, "unreadable": sorted({k for k, v in checks.items() if not v[2]}),
        "faces_cut": faces_cut, "faces_covered": 0, "accent": colour.hexs(accent), "base": colour.hexs(ground),
        "photo_colour": pal["from_photo"]}))
    return out


# --- the meme card (1.12.0) ----------------------------------------------------------------------------------
# Memes look different from the news card on purpose (the research's no-logo test: a page's memes should be known
# without its name): a white band on top with the setup in black, the picture below, the punchline last in big white
# letters with a black edge at the picture's foot (or in the band when it would cover a face). Looks:
# - band: the setup in the band, the punchline at the picture's foot;
# - top: both lines in the band (no face is covered), the picture whole below;
# - panels: the setup (and punchline) in the band, two pictures side by side, each with its label (a versus, an
#   expectation and its reality).
MEME_LOOKS = ("band", "top", "panels")
MM = 56                            # the meme card's side margin
MEME_MARK = 72
PUNCH = (255, 255, 255)
PUNCH_HI = (255, 214, 10)
GREY = (96, 102, 112)


def _mark_at(img, path: str | None, size: int, x: int, y: int) -> list | None:
    """Vidur's round mark (a circle with a thin white ring) with its top left at x, y."""
    if not path or not Path(path).is_file():
        return None
    from PIL import Image, ImageDraw, ImageOps
    try:
        with Image.open(path) as m:
            face = ImageOps.fit(m.convert("RGB"), (size, size))
    except OSError:
        return None
    ring = 3
    disc = Image.new("L", (size + 2 * ring, size + 2 * ring), 0)
    ImageDraw.Draw(disc).ellipse([0, 0, size + 2 * ring - 1, size + 2 * ring - 1], fill=255)
    inner = Image.new("L", (size, size), 0)
    ImageDraw.Draw(inner).ellipse([0, 0, size - 1, size - 1], fill=255)
    img.paste(Image.new("RGB", disc.size, "#FFFFFF"), (x, y), disc)
    img.paste(face, (x + ring, y + ring), inner)
    return [x, y, x + size + 2 * ring, y + size + 2 * ring]


def _covered(box, faces, pad: float = 6) -> int:
    return sum(1 for f in faces if _overlap(box, f, pad))


def meme(spec: dict) -> str:
    """A meme card (spec: look, setup, punch, hi, photo, faces, subject, photo2, faces2, labels, label (the page's
    handle), footer (the credit), mark, palette, out). Notes what code measured next to it, like post()."""
    from PIL import Image, ImageDraw
    w, h = (int(x) for x in (spec.get("size") or SIZE))
    look = spec.get("look") if spec.get("look") in MEME_LOOKS else "band"
    photo, full = _open(spec.get("photo"))
    photo2, full2 = _open(spec.get("photo2")) if look == "panels" else (None, None)
    if look == "panels" and photo2 is None:
        look = "top"
    bare = photo is None                               # no picture at all: the punchline big on the page's colours
    if bare:
        look = "band"
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    width = w - 2 * MM
    setup = safe(spec.get("setup") or "")
    punch = safe(spec.get("punch") or "")
    hi = [safe(x) for x in spec.get("hi") or []]
    in_band = look in ("top", "panels")
    sf, ssize, slines, scut = fit_text(probe, tokens(setup, []), width, 4 if not in_band else 3, 64, 40)
    slead = round(ssize * 1.18)
    pwidth = width if in_band or bare else w - 2 * (MM + MEME_MARK + 12)   # on the picture, clear of the round mark
    #   on both sides, so it stays centred (8 Dec 2026: the mark covered "die[t]" at the end of a bottom line)
    pf, psize, plines, pcut = (fit_text(probe, tokens(punch, hi), pwidth, 4 if bare else 3,
                                        96 if bare else 60 if in_band else 72, 40) if punch else (None, 0, [], False))
    plead = round(psize * 1.16) if punch else 0
    head = 30 + 34 + 16                                # the top gap, the handle's row, the gap under it
    band_h = head + slead * len(slines) + (18 + plead * len(plines) if in_band and plines else 0) + 34
    band_h = max(band_h, 230)
    pic_y, pic_h = band_h, h - band_h
    img = Image.new("RGB", (w, h), colour.WHITE)
    faces_seen, faces_cut = [], 0
    if look == "panels":
        gap = 10
        pw = (w - gap) // 2
        for k, (pic, fl, fc) in enumerate(((photo, full, spec.get("faces")), (photo2, full2, spec.get("faces2")))):
            got, info = fit(pic, fl, pw, pic_h, fc or [], None, 0.06)
            x = k * (pw + gap)
            img.paste(grade(got), (x, pic_y))
            faces_seen += [[b[0] + x, b[1] + pic_y, b[2] + x, b[3] + pic_y] for b in info["keep"]]
            faces_cut += info["cut"]
    elif photo is not None:
        got, info = fit(photo, full, w, pic_h, spec.get("faces") or [], spec.get("subject"), 0.06, aim=0.3)
        img.paste(grade(got), (0, pic_y))
        faces_seen = [[b[0], b[1] + pic_y, b[2], b[3] + pic_y] for b in info["keep"]]
        faces_cut = info["cut"]
    else:                                              # no picture (a greeting with none): the page's colours
        pal = given_palette(spec) or {"accent": colour.CURATED[0], "base": (14, 16, 24)}
        area = Image.new("RGB", (w, pic_h), pal["base"])
        fade(area, colour.with_lightness(pal["accent"], 0.42, 0.14), 0, pic_h, 0.15, 0.85, ease=1.0)
        img.paste(area, (0, pic_y))
    d = ImageDraw.Draw(img)
    used = [[0, 0, w, h]]
    handle = safe(spec.get("label") or "")
    hf = font(28, "SemiBold")
    if handle:
        d.text((MM, 30), handle, font=hf, fill=GREY)
    footer = safe(spec.get("footer") or "")
    if footer:
        ff = font(22, "Medium")
        while d.textlength(footer, font=ff) > width * 0.55 and len(footer) > 12:
            footer = footer[:-2].rstrip() + "…" if not footer.endswith("…") else footer[:-3].rstrip() + "…"
        d.text((w - MM - d.textlength(footer, font=ff), 34), footer, font=ff, fill=GREY)
    y = head
    for ln in slines:
        d.text((MM, y), _line(ln), font=sf, fill=colour.INK)
        y += slead
    covered = 0
    if punch and in_band:
        y += 18
        for ln in plines:
            x = MM
            for t, lit in ln:
                d.text((x, y), t, font=pf, fill=(214, 40, 40) if lit else colour.INK)
                x += d.textlength(t + " ", font=pf)
            y += plead
    elif punch and bare:
        block = plead * len(plines)
        y = pic_y + (pic_h - block) // 2
        for ln in plines:
            lw = d.textlength(_line(ln), font=pf)
            x = round((w - lw) / 2)
            for t, lit in ln:
                d.text((x, y), t, font=pf, fill=PUNCH_HI if lit else PUNCH)
                x += d.textlength(t + " ", font=pf)
            y += plead
    elif punch:
        block = plead * len(plines)
        top = h - 44 - block
        start = max(pic_y, top - 170)
        shade = Image.new("L", (w, h), 0)
        col = [0] * h
        for yy in range(start, h):
            col[yy] = round(190 * min(1.0, (yy - start) / max(1, h - 60 - start)) ** 1.3)
        strip = Image.new("L", (1, h))
        strip.putdata(col)
        img.paste((0, 0, 0), (0, 0, w, h), strip.resize((w, h)))
        d = ImageDraw.Draw(img)
        y = top
        for ln in plines:
            lw = d.textlength(_line(ln), font=pf)
            x = round((w - lw) / 2)
            for t, lit in ln:
                d.text((x, y), t, font=pf, fill=PUNCH_HI if lit else PUNCH, stroke_width=max(3, psize // 14),
                       stroke_fill=(0, 0, 0))
                x += d.textlength(t + " ", font=pf)
            y += plead
        covered = _covered((MM, top, w - MM, top + block), faces_seen)
    if look == "panels":
        lf = font(34, "ExtraBold")
        pw = (w - 10) // 2
        for k, lab in enumerate([safe(x) for x in (spec.get("labels") or [])[:2]]):
            if not lab:
                continue
            tw = d.textlength(lab, font=lf)
            x0 = k * (pw + 10) + 24
            box = (x0, pic_y + 24, x0 + round(tw) + 36, pic_y + 24 + 58)
            d.rounded_rectangle(box, 14, fill=(0, 0, 0))
            d.text((box[0] + 18, box[1] + 9), lab, font=lf, fill=colour.WHITE)
            covered += _covered(box, faces_seen)
    mk = _mark_at(img, spec.get("mark"), MEME_MARK, w - MM - MEME_MARK - 6, h - 36 - MEME_MARK - 6)
    if mk:
        used.append(mk)
    out = spec["out"]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "JPEG", quality=92, subsampling=0, optimize=True)
    Path(out).with_suffix(".json").write_text(json.dumps({
        "filled": 1.0, "cut": bool(scut or pcut), "look": f"meme-{look}", "points": 0, "contrast": {},
        "unreadable": [], "faces_cut": faces_cut, "faces_covered": covered, "band": band_h,
        "punch_width": round(max((probe.textlength(_line(ln), font=pf) for ln in plines), default=0)) if pf else 0}))
    return out
