"""The meme card (1.14.0): eight layouts in one frame, colours from each still, colour emoji, one highlighted word in
a box and a quiet name tag at the bottom left.

Why (8 Dec 2026): he called the white band with black words on every meme cheap ("use emojis and colours … keep the
font … ALL THINGS at the bottom left … don't restrict yourself to any one kind of template"). The research (private/
reports/Making Indian memes that land.md, "Seventeen layouts in one frame") gives the frame: 60 px margins on 1080 x
1350, the main words 52-64 px, big one-liners 72-96 px, labels 34-44 px, at most three lines in a band and two on a
picture, the page's name small at the bottom left (a 44 px round logo and the name, on a dark pill over a photo), the
band's colour taken from the still, emoji like punctuation, drawn from the bitmap Noto font (the colour one the
system ships draws nothing in Pillow).

The layouts, as the writer names them:
- band-top: the words in a band above the picture (the face is the punch). "POV:" starts in the accent colour; a
  "Nobody: / Me:" ladder gets a line each.
- band-bottom: the picture first, the words in a band under it (the picture sets the scene, the words land it).
- on-picture: the setup at the picture's top and the turn at its foot, on soft shade, white with a thin dark edge.
- subtitle: a film still with the line as its subtitle; the setup, if any, in the dark bar above.
- labels: words on the people or things in the picture (by the faces found, left to right), the setup in a band.
- side-by-side and stacked: two pictures under a band, each with its label.
- one-liner: the words alone, big, on two soft colours, with one big emoji like a sticker.
"""
from __future__ import annotations

import functools
import json
import re
from pathlib import Path

from . import colour, design, vision

LAYOUTS = ("band-top", "band-bottom", "on-picture", "subtitle", "labels", "side-by-side", "stacked", "one-liner",
           "spots")
BANDS = ("white", "dark", "colour")
W, H = 1080, 1350
MIN_H = 566                    # Instagram's widest picture, 1.91:1: a card is never shorter (1.16.0)
MARGIN = 60
EMOJI_FONT = design.FONT_DIR / "NotoColorEmoji.ttf"      # the bitmap (CBDT) build: 109 is its only size
EMOJI_SIZE = 109
EMOJI_SCALE = 1.18                                        # an emoji is this much of the words' size
TAG_LOGO, TAG_TEXT, TAG_LEFT, TAG_BOTTOM = 44, 29, 48, 40
SUB_FOOT = 40                  # a line said sits this far above the picture's foot
SUBTITLE_YELLOW = (255, 226, 110)
PUNCH = (255, 255, 255)
HIGHLIGHT_ON_PICTURE = (255, 214, 10)


# --- emoji ----------------------------------------------------------------------------------------------------------

def _emoji_start(cp: int) -> bool:
    return (0x1F000 <= cp <= 0x1FAFF or 0x2600 <= cp <= 0x27BF or 0x23E9 <= cp <= 0x23FA or
            cp in (0x231A, 0x231B, 0x2328, 0x23CF, 0x2B50, 0x2B55, 0x2B1B, 0x2B1C, 0x203C, 0x2049, 0x3030, 0x303D))


def runs(text: str) -> list[tuple[str, str]]:
    """The text cut into ("t", words) and ("e", one emoji) runs. An emoji keeps its skin tone, its variation sign,
    its ZWJ parts (a family, a man facepalming), a flag's two letters and a keycap together."""
    out: list[tuple[str, str]] = []
    cps = [ord(c) for c in str(text or "")]
    i, buf = 0, []
    while i < len(cps):
        cp = cps[i]
        keycap = chr(cp) in "#*0123456789" and i + 1 < len(cps) and (
            cps[i + 1] == 0x20E3 or (cps[i + 1] == 0xFE0F and i + 2 < len(cps) and cps[i + 2] == 0x20E3))
        if not (_emoji_start(cp) or keycap):
            if cp not in (0xFE0F, 0x200D):
                buf.append(chr(cp))
            i += 1
            continue
        if buf:
            out.append(("t", "".join(buf)))
            buf = []
        seq = [cp]
        i += 1
        if 0x1F1E6 <= cp <= 0x1F1FF and i < len(cps) and 0x1F1E6 <= cps[i] <= 0x1F1FF:
            seq.append(cps[i])                            # a flag: two regional letters
            i += 1
        while i < len(cps):
            nxt = cps[i]
            if nxt in (0xFE0F, 0x20E3) or 0x1F3FB <= nxt <= 0x1F3FF or 0xE0020 <= nxt <= 0xE007F:
                seq.append(nxt)
                i += 1
            elif nxt == 0x200D and i + 1 < len(cps) and _emoji_start(cps[i + 1]):
                seq += [nxt, cps[i + 1]]
                i += 2
            else:
                break
        out.append(("e", "".join(chr(c) for c in seq)))
    if buf:
        out.append(("t", "".join(buf)))
    return out


@functools.lru_cache(maxsize=1)
def _emoji_font():
    from PIL import ImageFont
    try:
        return ImageFont.truetype(str(EMOJI_FONT), EMOJI_SIZE)
    except OSError:
        return None


@functools.lru_cache(maxsize=256)
def emoji_tile(seq: str, h: int):
    """One emoji as a picture h pixels tall (cropped, with its own see-through edges), or None when the font has no
    such emoji: then it is left out, never drawn as an empty box."""
    from PIL import Image, ImageDraw
    f = _emoji_font()
    if f is None:
        return None
    tile = Image.new("RGBA", (EMOJI_SIZE * 3, EMOJI_SIZE * 2), (0, 0, 0, 0))
    try:
        ImageDraw.Draw(tile).text((4, 4), seq, font=f, embedded_color=True)
    except (OSError, ValueError):
        return None
    box = tile.getbbox()
    if box is None:
        return None
    tile = tile.crop(box)
    if tile.width > tile.height * 1.6:                    # two pictures: the font had no single one for it
        return None
    return tile.resize((max(1, round(tile.width * h / tile.height)), h), Image.LANCZOS)


def emoji_ok() -> bool:
    """The self-test: a crying-laughing face comes out in colour (a font swap must never quietly drop emoji)."""
    t = emoji_tile("\U0001F62D", 60)
    if t is None:
        return False
    rgb = t.convert("RGBA")
    return sum(1 for r, g, b, a in rgb.getdata() if a > 128 and max(r, g, b) - min(r, g, b) > 60) > 200


# --- words with emoji -----------------------------------------------------------------------------------------------

def words_of(text: str, hi, breaks: bool = False) -> list[tuple[list, bool]]:
    """Each word as (its runs, highlighted). Text runs are made drawable by Montserrat; highlighted neighbours join.
    With `breaks`, a lone "/" or a new line between words starts a new line (10 Dec 2026: the writer's "Wi-Fi down' /
    Discord status" showed its slash)."""
    want = {design._norm(w) for h in hi or [] for w in str(h).split() if design._norm(w)}
    out: list = []
    text = str(text or "").replace("\\n", "\n")
    for word in (re.sub(r"\s*\n\s*", " / ", text) if breaks else text.replace("\n", " ")).split():
        if breaks and word == "/":
            if out and out[-1] != BREAK:
                out.append(BREAK)
            continue
        rs = [(k, design.safe(s) if k == "t" else s) for k, s in runs(word)]
        rs = [(k, s) for k, s in rs if s]
        if not rs:
            continue
        lit = bool(want) and design._norm(word) in want
        if lit and out and out[-1][1]:
            out[-1] = (out[-1][0] + [("t", " ")] + rs, True)
        else:
            out.append((rs, lit))
    return out


def _eh(f) -> int:
    return round(f.size * EMOJI_SCALE)


def word_width(d, rs, f) -> float:
    w = 0.0
    for k, s in rs:
        if k == "t":
            w += d.textlength(s, font=f)
        else:
            t = emoji_tile(s, _eh(f))
            w += (t.width + f.size * 0.08) if t is not None else 0
    return w


def line_width(d, ln, f) -> float:
    return sum(word_width(d, rs, f) for rs, _ in ln) + d.textlength(" ", font=f) * max(0, len(ln) - 1)


BREAK = ([("br", "")], False)       # a new line here: the top words and the bottom words of a one-liner (9 Dec 2026)


def _wrap(d, words, f, width) -> list:
    lines, cur = [], []
    for w in words:
        if w == BREAK:
            if cur:
                lines.append(cur)
            cur = []
            continue
        if cur and line_width(d, cur + [w], f) > width:
            lines.append(cur)
            cur = [w]
        else:
            cur.append(w)
    if cur:
        lines.append(cur)
    return lines


def wrap(d, words, f, width) -> list:
    """Lines of words, balanced: the narrowest wrap that needs no more lines than the widest, so a block reads
    "Rasode mein / kaun tha?" and never leaves one short word alone at its end."""
    lines = _wrap(d, words, f, width)
    if len(lines) < 2:
        return lines
    lo, hi = width * 0.4, width
    for _ in range(14):
        mid = (lo + hi) / 2
        if len(_wrap(d, words, f, mid)) <= len(lines):
            hi = mid
        else:
            lo = mid
    return _wrap(d, words, f, hi)


def fit(d, words, width, max_lines, big, small, weight="ExtraBold", step=2, parts=True):
    """(font, lines, cut): the biggest size whose lines fit; cut when even the smallest needed an ending '…'. With
    `parts`, words broken into parts (a "/" or a new line) first try a size at which every part is one whole line
    (10 Dec 2026, his word: "Discord status and playing Valorant should be in same line")."""
    n = len(_wrap(d, words, design.font(small, weight), 10 ** 6)) if parts and BREAK in words else 0
    if 1 < n <= max_lines:
        for size in range(big, small - 1, -step):
            f = design.font(size, weight)
            lines = _wrap(d, words, f, width)
            if len(lines) == n and all(line_width(d, ln, f) <= width for ln in lines):
                return f, lines, False
    for size in range(big, small - 1, -step):
        f = design.font(size, weight)
        lines = wrap(d, words, f, width)
        if len(lines) <= max_lines and all(line_width(d, ln, f) <= width for ln in lines):
            return f, lines, False
    f = design.font(small, weight)
    lines = wrap(d, words, f, width)[:max_lines]
    if lines:
        rs, lit = lines[-1][-1]
        lines[-1] = lines[-1][:-1] + [(rs + [("t", "…")], lit)]
    return f, lines, True


def draw_line(img, x, y, ln, f, fill, lit_fill=None, box=None, stroke=0, stroke_fill=(0, 0, 0)) -> dict:
    """One line of words at x, y (the text's top). A highlighted word gets lit_fill, on `box` (a rounded fill) when
    given. Emoji sit on the middle of the small letters. Returns {"emoji": drawn, "missing": left out}."""
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    space = d.textlength(" ", font=f)
    bb = f.getbbox("Hxg")
    mid = y + (f.getbbox("x")[1] + f.getbbox("x")[3]) / 2
    got = {"emoji": 0, "missing": 0}
    for rs, lit in ln:
        ww = word_width(d, rs, f)
        if lit and box is not None:
            pad = round(f.size * 0.16)
            d.rounded_rectangle((x - pad, y + bb[1] - pad * 0.6, x + ww + pad, y + bb[3] + pad * 0.5),
                                radius=round(f.size * 0.18), fill=box)
        colour_now = (lit_fill or fill) if lit else fill
        for k, s in rs:
            if k == "t":
                d.text((x, y), s, font=f, fill=colour_now, stroke_width=stroke, stroke_fill=stroke_fill)
                x += d.textlength(s, font=f)
                continue
            t = emoji_tile(s, _eh(f))
            if t is None:
                got["missing"] += 1
                continue
            x += f.size * 0.04
            img.paste(t, (round(x), round(mid - t.height / 2)), t)
            x += t.width + f.size * 0.04
            got["emoji"] += 1
        x += space
    return got


def block_height(lines, f, lead=1.2) -> int:
    return round(f.size * lead) * len(lines)


# --- the frame: the tag, colours, pictures --------------------------------------------------------------------------

TAG_PAD_X, TAG_PAD_Y = 16, 10
CORNERS = ("bottom-left", "bottom-right", "top-right", "top-left")


def tag_size(mark: str | None, name: str) -> tuple[int, int]:
    """The page's name pill: (width, height), (0, 0) when there is nothing to show."""
    from PIL import Image, ImageDraw
    name = design.safe(name or "")
    tw = ImageDraw.Draw(Image.new("RGB", (8, 8))).textlength(name, font=design.font(TAG_TEXT, "SemiBold")) if name else 0
    has_mark = bool(mark and Path(mark).is_file())
    inner = (TAG_LOGO + (10 if name else 0) if has_mark else 0) + tw
    return (round(inner + 2 * TAG_PAD_X), TAG_LOGO + 2 * TAG_PAD_Y) if inner else (0, 0)


def tag_spot(area, size, busy, faces) -> tuple[str, tuple]:
    """Where the page's name goes on the picture `area` (x0, y0, x1, y1): the bottom left, else the first corner that
    holds no words and no face (10 Dec 2026, his word on #55: "because of my at.all things name you have to put the
    caption on the face … You could just put the at.all things anywhere on the corner, like top right"). With no free
    corner: the first without words and with the fewest faces. Returns (corner, the pill's box)."""
    x0, y0, x1, y1 = area
    w, h = size
    top = y0 + 28 if y0 else TAG_BOTTOM
    boxes = {"bottom-left": (x0 + TAG_LEFT, y1 - TAG_BOTTOM - h), "bottom-right": (x1 - TAG_LEFT - w, y1 - TAG_BOTTOM - h),
             "top-right": (x1 - TAG_LEFT - w, top), "top-left": (x0 + TAG_LEFT, top)}
    boxes = {k: (x, y, x + w, y + h) for k, (x, y) in boxes.items()}

    heads = [[f[0] - 0.35 * (f[2] - f[0]), f[1] - 0.5 * (f[3] - f[1]), f[2] + 0.35 * (f[2] - f[0]), f[3]]
             for f in faces]                # a face box stops at the brows and the ears: the hair above it and the back
                                            # of a head seen from the side count too (10 Dec 2026 trial)

    def score(k):
        b = boxes[k]
        return (sum(1 for x in busy if design._overlap(b, x, 8)), _covered(b, heads), CORNERS.index(k))
    best = min(CORNERS, key=score)
    return best, boxes[best]


def tag(img, mark: str | None, name: str, on_photo: bool, text_rgb=None, bottom: int = TAG_BOTTOM,
        at: tuple | None = None) -> list:
    """The page's name at the bottom left (or its box `at`, from tag_spot): its round mark and the name, on a dark pill
    over a photo; over a plain band no pill, the name a softer shade of the band's words. Returns its box."""
    from PIL import Image, ImageDraw
    w, h = img.size
    name = design.safe(name or "")
    f = design.font(TAG_TEXT, "SemiBold")
    d = ImageDraw.Draw(img)
    tw = d.textlength(name, font=f) if name else 0
    has_mark = bool(mark and Path(mark).is_file())
    inner = (TAG_LOGO + (10 if name else 0) if has_mark else 0) + tw
    if not inner:
        return [0, 0, 0, 0]
    pad_x, pad_y = TAG_PAD_X, TAG_PAD_Y
    y1 = h - bottom
    y0 = y1 - TAG_LOGO - 2 * pad_y
    x0 = TAG_LEFT
    if at:
        x0, y0 = round(at[0]), round(at[1])
        y1 = y0 + TAG_LOGO + 2 * pad_y
    x1 = x0 + inner + 2 * pad_x
    if on_photo:
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(layer).rounded_rectangle((x0, y0, x1, y1), radius=(y1 - y0) // 2, fill=(0, 0, 0, 118))
        img.paste(Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB"))
        fill = (232, 232, 232)
    else:
        fill = text_rgb or (110, 110, 110)
    x = x0 + pad_x
    if has_mark:
        design._mark_at(img, mark, TAG_LOGO - 6, x, y0 + pad_y)
        x += TAG_LOGO + 10
    if name:
        d = ImageDraw.Draw(img)
        ty = y0 + (y1 - y0) / 2 - (f.getbbox(name)[1] + f.getbbox(name)[3]) / 2
        d.text((x, ty), name, font=f, fill=fill)
    return [x0, y0, x1, y1]


def band_colours(style: str, pal: dict) -> dict:
    """The band's ground, its words, a highlight box and the box's words, for white, dark and colour bands. Every
    pair is checked to read."""
    accent = pal["accent"]
    if style == "dark":
        bg = colour.base(pal.get("main") or pal["base"], 0.16)
        text = colour.WHITE
        box = colour.with_lightness(accent, 0.78, 0.17)
    elif style == "colour":                               # the accent itself, lively, with black words
        bg = next((c for c in (colour.with_lightness(accent, L, 0.2) for L in (0.82, 0.86, 0.9, 0.94))
                   if colour.passes(colour.INK, c, "headline")), (255, 214, 10))
        text = colour.INK
        box = colour.WHITE
    else:                                                 # "white": paper with a breath of the still's colour
        bg = colour.with_lightness(accent, 0.975, 0.018)
        text = colour.INK
        box = colour.with_lightness(accent, 0.86, 0.13)
    box_text = colour.INK if colour.passes(colour.INK, box, "highlight") else colour.WHITE
    soft = tuple(round(t * 0.62 + b * 0.38) for t, b in zip(text, bg))
    return {"bg": bg, "text": text, "box": box, "box_text": box_text, "soft": soft,
            "reads": colour.passes(text, bg, "headline") and colour.passes(box_text, box, "highlight")}


def _picture(spec, key="photo", faces_key="faces"):
    pic, full = design._open(spec.get(key))
    return pic, full, design._boxes(spec.get(faces_key) or [], full) if pic is not None else []


def _place(img, pic, full, faces, box, subject=None, aim=0.36, headroom=0.06, whole=False):
    """The picture cover-cropped into box (x0, y0, x1, y1) around its faces; with `whole` (a template of two or more
    frames, which a crop would cut) shown whole over a blurred copy of itself when its shape differs from the box. A
    dark picture is lifted first, and one made much bigger is sharpened. Returns (the faces seen, in the card's
    pixels; how many an edge cuts)."""
    from PIL import Image, ImageFilter
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    pic = lift(pic)
    if whole and abs((pic.width / pic.height) / (w / h) - 1) > 0.06:
        s = min(w / pic.width, h / pic.height)
        pw, ph = round(pic.width * s), round(pic.height * s)
        backdrop(img, pic, box)
        got = pic.resize((pw, ph), Image.LANCZOS)
        if s > 1.3:
            got = got.filter(ImageFilter.UnsharpMask(2, 110, 2))
        px, py = x0 + (w - pw) // 2, y0 + (h - ph) // 2
        img.paste(design.grade(got), (px, py))
        return [], 0
    got, info = design.fit(pic, full, w, h, faces or [], subject, headroom, aim=aim)
    if max(w / pic.width, h / pic.height) > 1.3:
        got = got.filter(ImageFilter.UnsharpMask(2, 110, 2))
    img.paste(design.grade(got), (x0, y0))
    return [[b[0] + x0, b[1] + y0, b[2] + x0, b[3] + y0] for b in info["keep"]], info["cut"]


def _shade(img, y0: int, y1: int, top_dark: bool, most: float) -> None:
    """A soft black shade over rows y0..y1, darkest at the top (top_dark) or the bottom."""
    from PIL import Image
    w, h = img.size
    col = [0] * h
    span = max(1, y1 - y0)
    for y in range(max(0, y0), min(h, y1)):
        t = (y - y0) / span
        t = 1 - t if top_dark else t
        col[y] = round(255 * most * min(1.0, t) ** 1.25)
    strip = Image.new("L", (1, h))
    strip.putdata(col)
    img.paste((0, 0, 0), (0, 0, w, h), strip.resize((w, h)))


def _shade_for(img, box) -> float:
    """How dark the shade behind white words must be at their box for them to read (0.42 at least)."""
    hard = colour.hardest(img, box, light=True)
    return max(0.42, min(0.85, colour.overlay_for(colour.lum(hard), 0.16) + 0.1))


def _covered(box, faces) -> int:
    return sum(1 for f in faces if design._overlap(box, f, 6))


# --- the picture made ready (1.16.0, his words, 9 Dec 2026) -----------------------------------------------------------
# "the photo should cover the whole row. Like, I can see blank spaces on the right side"; "for G2 we could use higher
# picture quality"; the trial's own faults: a template's blank text area drawn as part of the picture, a two-frame
# template cut through its second frame, big empty bands around a wide picture, dark and soft stills.

def blank_box(pic) -> tuple[int, int, int, int] | None:
    """The picture without its blank edges (a template's empty black or white text area, a film's letterbox bars): the
    box (left, top, right, bottom) to keep, or None when no edge is blank. Only edges of nearly one colour, black or
    white, at least 4% of the side; at least 40% of each side is always kept."""
    g = pic.convert("L")
    sw = 240
    sh = max(8, round(sw * g.height / max(1, g.width)))
    small = g.resize((sw, sh))
    px = small.load()

    def flat(vals) -> bool:
        # nearly all of one colour, black or white; a thin line across it (Jethalal's black text side has a line
        # between its two frames, 9 Dec 2026) is at most 4% of the side
        vals = sorted(vals)
        k = max(1, round(len(vals) * 0.04))
        core = vals[k:-k] if len(vals) > 2 * k + 2 else vals
        mean = sum(core) / len(core)
        return core[-1] - core[0] <= 22 and (mean < 28 or mean > 232)
    cols = [flat([px[x, y] for y in range(sh)]) for x in range(sw)]
    rows = [flat([px[x, y] for x in range(sw)]) for y in range(sh)]
    l, r, t, b = 0, sw, 0, sh
    while l < sw and cols[l]:
        l += 1
    while r > l and cols[r - 1]:
        r -= 1
    while t < sh and rows[t]:
        t += 1
    while b > t and rows[b - 1]:
        b -= 1
    l, r = (l if l >= 0.04 * sw else 0), (r if sw - r >= 0.04 * sw else sw)
    t, b = (t if t >= 0.04 * sh else 0), (b if sh - b >= 0.04 * sh else sh)
    if (l, t, r, b) == (0, 0, sw, sh) or r - l < 0.4 * sw or b - t < 0.4 * sh:
        return None
    fx, fy = g.width / sw, g.height / sh
    return round(l * fx), round(t * fy), round(r * fx), round(b * fy)


def trimmed(spec: dict, key: str = "photo", faces_key: str = "faces") -> dict:
    """The spec with the picture's blank edges cut away (blank_box), as a copy next to the card, and its faces moved to
    the copy. Never for a template drawn whole with its text spots (their places are measured on the whole picture)."""
    from PIL import Image
    path = spec.get(key)
    if not path or spec.get("layout") == "spots":
        return spec
    try:
        with Image.open(path) as p:
            pic = vision.flat(p)
    except (OSError, ValueError):
        return spec
    box = blank_box(pic)
    if not box:
        return spec
    l, t, r, b = box
    out = str(Path(spec["out"]).with_name(Path(spec["out"]).stem + f"-{key}.jpg"))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    pic.crop(box).save(out, "JPEG", quality=95)
    w0, h0, w1, h1 = pic.width, pic.height, r - l, b - t
    moved = []
    for f in spec.get(faces_key) or []:
        if len(f) != 4:
            continue
        x0, y0, x1, y1 = ((f[0] * w0 - l) / w1, (f[1] * h0 - t) / h1, (f[2] * w0 - l) / w1, (f[3] * h0 - t) / h1)
        if x1 > 0 and y1 > 0 and x0 < 1 and y0 < 1:
            moved.append([max(0.0, x0), max(0.0, y0), min(1.0, x1), min(1.0, y1)])
    return {**spec, key: out, faces_key: moved}


def has_frames(pic) -> bool:
    """Whether the picture is two or more frames: a thin line of one colour right across it, away from its edges, with
    picture on both sides (a plain wall is not a line). A crop would cut a frame (A2 of the 9 Dec trial), so such a
    picture is shown whole."""
    rows, cols = _dividers(pic)
    return rows is not None or cols is not None


def frame_split(pic) -> float | None:
    """Where the first frame of a picture of frames stacked one above the other ends, as a share of its height, else
    None: a thin line of one colour right across it, or a sharp change right across it (a 1-pixel line is lost when
    the picture is made small: Thanos and Iron Man in "I am inevitable", 9 Dec 2026). Tried on the 24 Indian shelf
    stills, it found only the two that are frames. Then a change across part of it, in the middle, far sharper than any
    other row (10 Dec 2026: Panchayat's two frames of the same wall, "Dekh raha hai Binod"; on the 215 library stills it
    found only frames: Binod, Anakin and Padme, Hannibal, Drake, the math lady and a four-panel comic)."""
    line = _dividers(pic)[0]
    if line is not None:
        return line
    g = pic.convert("L")
    sw = 200
    sh = max(8, min(600, round(g.height * sw / max(1, g.width) * 2)))
    px = g.resize((sw, sh)).load()
    best = None
    for y in range(int(sh * 0.2), int(sh * 0.8)):
        jump = sum(1 for x in range(sw) if abs(px[x, min(sh - 1, y + 1)] - px[x, max(0, y - 1)]) > 25)
        if jump >= 0.8 * sw and (best is None or jump > best[1]):
            best = (y / sh, jump)
    if best:
        return best[0]
    rgb = pic.convert("RGB").resize((sw, sh)).load()
    jumps = {y: sum(1 for x in range(sw) if max(abs(a - b) for a, b in zip(rgb[x, min(sh - 1, y + 1)],
                                                                       rgb[x, max(0, y - 1)])) > 25)
             for y in range(int(sh * 0.3), int(sh * 0.7))}
    if not jumps:
        return None
    y0 = max(jumps, key=jumps.get)
    rest = max([j for y, j in jumps.items() if abs(y - y0) > 0.03 * sh] or [0])
    if jumps[y0] >= 0.4 * sw and jumps[y0] >= 3 * max(rest, 1) and 0.4 <= y0 / sh <= 0.6:
        return y0 / sh                                     # (a sheet of paper held up at 35% was the one look-alike)
    return None


def _dividers(pic) -> tuple:
    """The first line right across the picture (rows, then columns), each as a share of the side, or None."""
    g = pic.convert("L")
    sw = 200
    sh = max(8, round(sw * g.height / max(1, g.width)))
    px = g.resize((sw, sh)).load()

    def divider(flat: list[bool]) -> float | None:
        n, i = len(flat), 0
        while i < n:
            if not flat[i]:
                i += 1
                continue
            j = i
            while j < n and flat[j]:
                j += 1
            inside = 0.15 * n <= i and j <= 0.85 * n
            if inside and j - i <= max(2, 0.08 * n) and not flat[max(0, i - 3)] and not flat[min(n - 1, j + 2)]:
                return (i + j) / 2 / n
            i = j
        return None
    rows = [max(v) - min(v) <= 26 for v in ([px[x, y] for x in range(sw)] for y in range(sh))]
    cols = [max(v) - min(v) <= 26 for v in ([px[x, y] for y in range(sh)] for x in range(sw))]
    return divider(rows), divider(cols)


def lift(pic):
    """A dark still made lighter (G2 and G3 of the 9 Dec trial were murky), so faces and the scene read."""
    from PIL import ImageEnhance, ImageOps, ImageStat
    mean = ImageStat.Stat(pic.convert("L").resize((64, 64))).mean[0]
    if mean >= 82:
        return pic
    pic = ImageEnhance.Brightness(pic).enhance(min(1.45, 1 + (82 - mean) / 120))
    return ImageOps.autocontrast(pic, cutoff=1)


def backdrop(img, pic, box) -> None:
    """The box filled with the picture itself, blurred and darkened, behind a picture shown whole: never an empty band
    beside it."""
    from PIL import Image, ImageEnhance, ImageFilter
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    s = max(w / pic.width, h / pic.height)
    big = pic.resize((max(w, round(pic.width * s)), max(h, round(pic.height * s))), Image.BILINEAR)
    big = big.crop(((big.width - w) // 2, (big.height - h) // 2, (big.width - w) // 2 + w, (big.height - h) // 2 + h))
    img.paste(ImageEnhance.Brightness(big.filter(ImageFilter.GaussianBlur(28))).enhance(0.55), (x0, y0))


def natural(pic, width: int = W) -> int:
    """The picture's height when it is `width` wide."""
    return round(width * pic.height / max(1, pic.width)) if pic is not None else 0


def card_height(top: int, pic, bottom: int = 0) -> int:
    """How tall the card is: the band(s) and the whole picture at full width, between 1.91:1 and 4:5 (1.16.0: a wide
    picture no longer leaves big empty bands; A4 of the 9 Dec trial)."""
    return max(MIN_H, min(H, top + natural(pic) + bottom))


# --- the card -------------------------------------------------------------------------------------------------------

def draw(spec: dict) -> str:
    """A meme card. spec: layout, setup, punch, hi (words to highlight), labels, photo, faces, subject, photo2,
    faces2, band (white, dark or colour), name (the page's name), mark, palette (the page's colours, for a card with
    no picture), out. Writes the JPEG and, next to it, what code measured. Returns the JPEG's path."""
    from PIL import Image, ImageDraw
    layout = spec.get("layout") if spec.get("layout") in LAYOUTS else "band-top"
    spec = trimmed(trimmed({**spec, "layout": layout}), "photo2", "faces2")
    pic, full, faces = _picture(spec)
    whole = pic is not None and (int(spec.get("frames") or 1) >= 2 or has_frames(pic)   # two or more frames: never cut
                                 or frame_split(pic) is not None)          # (9 Dec 2026: Jethalal's reaction was cut)
    pic2, full2, faces2 = _picture(spec, "photo2", "faces2")
    if layout in ("side-by-side", "stacked") and pic2 is None:
        layout = "band-top"
    if pic is None and layout != "one-liner":
        layout = "one-liner"
    pal = _palette(spec, pic, pic2)
    style = spec.get("band") if spec.get("band") in BANDS else "white"
    bc = band_colours(style, pal)
    img = Image.new("RGB", (W, H), bc["bg"])
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    setup_w = words_of(label_line(spec.get("setup") or ""), spec.get("hi"), True)
    punch_w = words_of(spec.get("punch") or "", spec.get("hi"), True)
    note = {"look": f"meme-{layout}", "band": 0, "faces_covered": 0, "faces_cut": 0, "cut": False, "emoji": 0,
            "emoji_missing": 0, "filled": 1.0, "points": 0, "contrast": {}, "unreadable": [], "style": style,
            "accent": colour.hexs(pal["accent"])}
    if not bc["reads"]:
        note["unreadable"].append("band")

    def count(got):
        note["emoji"] += got["emoji"]
        note["emoji_missing"] += got["missing"]

    def band_text(y, width, x=MARGIN):
        """The setup (and the punch under it) in a band starting at y; returns the y under the words."""
        text_lines = []
        pov = setup_w and setup_w[0][0] and setup_w[0][0][0][1].upper().startswith("POV")
        ladder = _ladder(spec.get("setup") or "")
        if ladder:                                         # each line of the ladder on one line, if it can be
            wl = [words_of(ln, spec.get("hi")) for ln in ladder]
            f = next((design.font(sz, "Bold") for sz in range(58, 39, -2)
                      if all(line_width(probe, ws, design.font(sz, "Bold")) <= width for ws in wl)), None)
            if f is None:
                f = design.font(40, "Bold")
                wl = [ln for ws in wl for ln in wrap(probe, ws, f, width)]
            text_lines += [(ws, f) for ws in wl]
        elif setup_w:
            f, ls, cut = fit(probe, setup_w, width, 3, 62, 44, "Bold")
            note["cut"] |= cut
            text_lines += [(ln, f) for ln in ls]
        if punch_w and layout in ("band-top", "band-bottom", "labels", "side-by-side", "stacked", "spots"):
            f2, ls2, cut2 = fit(probe, punch_w, width, 2, 64, 44, "ExtraBold")
            note["cut"] |= cut2
            text_lines += [(None, None)] + [(ln, f2) for ln in ls2]
        d = ImageDraw.Draw(img)
        for k, (ln, f) in enumerate(text_lines):
            if ln is None:
                y += 14
                continue
            if k == 0 and pov:
                first, rest = ln[0], ln[1:]
                fb = design.font(f.size, "ExtraBold")
                light = colour.lum(bc["bg"]) > 0.4
                pov_rgb = colour.plate(pal["accent"]) if light else colour.tint(pal["accent"], bc["bg"])
                if style == "colour":
                    pov_rgb = colour.INK
                got = draw_line(img, x, y, [(first[0], False)], fb, pov_rgb)
                count(got)
                xx = x + word_width(d, first[0], fb) + d.textlength(" ", font=f)
                count(draw_line(img, xx, y, rest, f, bc["text"], bc["box_text"], bc["box"]))
            else:
                count(draw_line(img, x, y, ln, f, bc["text"], bc["box_text"], bc["box"]))
            y += round(f.size * 1.2)
        return y

    def band_height(width) -> int:
        scratch = Image.new("RGB", (W, H))
        nonlocal img
        keep, img = img, scratch
        try:
            end = band_text(0, width)
        finally:
            img = keep
        note["emoji"], note["emoji_missing"] = 0, 0
        return end

    tag_on_photo = True
    hh = H                                                 # the card's height: the picture's own shape (1.16.0)
    tag_area, on_pic, seen = None, [], []                  # the picture's box, the words drawn on it, its faces
    if layout in ("band-top", "labels"):
        bh = max(200, 44 + band_height(W - 2 * MARGIN) + 36)
        bh = min(bh, round(H * 0.46))
        hh = card_height(bh, pic)
        seen, cut = _place(img, pic, full, faces, (0, bh, W, hh), spec.get("subject"), aim=0.34, whole=whole)
        band_text(44, W - 2 * MARGIN)
        note.update(band=bh, faces_cut=cut)
        tag_area = (0, bh, W, hh)
        if layout == "labels":
            note["faces_covered"] += _labels(img, spec.get("labels") or [], seen, (0, bh, W, hh), pal)
    elif layout == "band-bottom":
        text_h = band_height(W - 2 * MARGIN)
        bh = min(max(250, 40 + text_h + 30 + TAG_LOGO + 2 * 10 + TAG_BOTTOM), round(H * 0.5))
        hh = card_height(0, pic, bh)
        seen, cut = _place(img, pic, full, faces, (0, 0, W, hh - bh), spec.get("subject"), aim=0.4, whole=whole)
        img.paste(bc["bg"], (0, hh - bh, W, H))
        band_text(hh - bh + 40, W - 2 * MARGIN)
        note.update(band=bh, faces_cut=cut)
        tag_on_photo = False
    elif layout in ("side-by-side", "stacked"):
        bh = max(220, 44 + band_height(W - 2 * MARGIN) + 36)
        bh = min(bh, round(H * 0.34))
        gap = 10
        if layout == "side-by-side":
            pw = (W - gap) // 2
            boxes = [(0, bh, pw, H), (pw + gap, bh, W, H)]
        else:
            ph = (H - bh - gap) // 2
            boxes = [(0, bh, W, bh + ph), (0, bh + ph + gap, W, H)]
        seen = []
        for (p, fl, fc), box in zip(((pic, full, faces), (pic2, full2, faces2)), boxes):
            s, c = _place(img, p, fl, fc, box, aim=0.36)
            seen += s
            note["faces_cut"] += c
        band_text(44, W - 2 * MARGIN)
        note["band"] = bh
        tag_area = (0, bh, W, H)
        note["faces_covered"] += _panel_labels(img, spec.get("labels") or [], boxes, layout, seen)
    elif layout == "spots":
        bh = min(max(150, 44 + band_height(W - 2 * MARGIN) + 30), round(H * 0.3)) if (setup_w or punch_w) else 0
        foot = TAG_LOGO + 2 * 10 + TAG_BOTTOM + 14
        entire = _whole(spec.get("photo")) or pic
        s_ = min(W / entire.width, (H - bh - foot) / entire.height)
        pw, ph = round(entire.width * s_), round(entire.height * s_)
        hh = max(MIN_H, min(H, bh + ph + foot))
        if pw < W - 8:                                     # narrower than the card: its own blurred copy beside it
            backdrop(img, entire, (0, bh, W, hh))
        px, py = (W - pw) // 2, bh + (hh - bh - foot - ph) // 2
        img.paste(design.grade(entire.resize((pw, ph), Image.LANCZOS)), (px, py))
        if bh:
            band_text(44, W - 2 * MARGIN)
        got = _spot_words(img, spec.get("spots") or [], spec.get("labels") or [], (px, py, pw, ph), spec.get("hi"))
        count(got)
        note.update(band=bh, spots=len(spec.get("spots") or []), cut=note["cut"] or got["cut"])
        tag_on_photo = pw < W - 8          # the foot is the blurred copy then: the name needs its dark pill (9 Dec 2026)
    elif layout == "on-picture":
        seen, cut = _place(img, pic, full, faces, (0, 0, W, H), spec.get("subject"), aim=0.45, headroom=0.18)
        note["faces_cut"] = cut
        d = ImageDraw.Draw(img)
        if setup_w:
            f, ls, c1 = fit(probe, setup_w, W - 2 * MARGIN, 2, 88, 52, "ExtraBold")
            y = 52
            box = (MARGIN, y, W - MARGIN, y + block_height(ls, f, 1.14))
            _shade(img, 0, box[3] + 140, True, _shade_for(img, box))
            for ln in ls:
                x = (W - line_width(d, ln, f)) / 2
                count(draw_line(img, x, y, ln, f, PUNCH, HIGHLIGHT_ON_PICTURE, stroke=max(3, f.size // 24)))
                y += round(f.size * 1.14)
            note["faces_covered"] += _covered(box, seen)
            note["cut"] |= c1
            on_pic.append(box)
        if punch_w:
            f, ls, c2 = fit(probe, punch_w, W - 2 * MARGIN, 2, 88, 52, "ExtraBold")
            bottom = H - 128
            y = bottom - block_height(ls, f, 1.14)
            box = (MARGIN, y, W - MARGIN, bottom)
            _shade(img, y - 170, H, False, _shade_for(img, box))
            for ln in ls:
                x = (W - line_width(d, ln, f)) / 2
                count(draw_line(img, x, y, ln, f, PUNCH, HIGHLIGHT_ON_PICTURE, stroke=max(3, f.size // 24)))
                y += round(f.size * 1.14)
            note["faces_covered"] += _covered(box, seen)
            note["cut"] |= c2
            on_pic.append(box)
        tag_area = (0, 0, W, H)
    elif layout == "subtitle":
        # His rule (9 Dec 2026): "for dialogue, always put the dialogue on the photo … bottom center"; what nobody
        # says (the setup, who is speaking) stays in the band above. punch is the line said; setup the band's words.
        line_w, top_w = (punch_w, setup_w) if punch_w else (setup_w, [])
        bh = 0
        if top_w and punch_w:
            bh = min(max(150, 44 + band_height(W - 2 * MARGIN) + 32), round(H * 0.4))
        f, ls, c1 = fit(probe, line_w, W - 2 * MARGIN, 2, 62, 44, "Bold")
        hh = card_height(bh, pic)
        seen, cut = _place(img, pic, full, faces, (0, bh, W, hh), spec.get("subject"), aim=0.38, whole=whole)
        if bh:
            band_text(44, W - 2 * MARGIN)
        d = ImageDraw.Draw(img)
        head, last, floor = bh, hh - SUB_FOOT, hh           # the picture's very foot: the page's name moves to a
                                                           # free corner instead (10 Dec 2026, his word on #55)
        split = frame_split(pic) if pic is not None else None
        if split:          # frames one above the other: the line is said in the first, so it sits at that frame's foot
            y0_, ph_ = bh, hh - bh                        # (9 Dec 2026: "I am inevitable" went up to the band)
            if abs((pic.width / pic.height) / (W / ph_) - 1) > 0.06:
                ph_ = round(pic.height * min(W / pic.width, (hh - bh) / pic.height))
                y0_ = bh + (hh - bh - ph_) // 2
            head, floor = y0_, round(y0_ + split * ph_)
            last = floor - 26
        tall = block_height(ls, f, 1.18)
        y = last - tall + round(f.size * 0.25)
        box = (MARGIN, y, W - MARGIN, last + round(f.size * 0.3))
        # His rule (10 Dec 2026): a line said is ON the picture, never in a band or a strip under it, and never on a
        # face ("you have to put the caption on the face of the characters … that's also a very bad thing"). The foot
        # first, then the head of the picture (of its frame). When both cover a face, the card says so (faces_covered)
        # and Vidur draws the next meme instead. (A crop with the faces higher was tried: _place already puts big
        # faces as high as their headroom allows, so it gained about 40 pixels and never freed a place.)
        y_top = head + 30
        box_top = (MARGIN, y_top - round(f.size * 0.1), W - MARGIN, y_top + tall + round(f.size * 0.2))
        at_top = _covered(box, seen) > 0 and _covered(box_top, seen) < _covered(box, seen)
        if at_top:
            y, box = y_top, box_top
            _shade(img, head, min(floor, box[3] + 150), True, max(0.35, _shade_for(img, box) - 0.12))
        else:
            _shade(img, max(bh, y - 150), floor, False, max(0.35, _shade_for(img, box) - 0.12))
        fill = SUBTITLE_YELLOW if spec.get("yellow") else colour.WHITE
        for ln in ls:
            x = (W - line_width(d, ln, f)) / 2
            count(draw_line(img, x, y, ln, f, fill, HIGHLIGHT_ON_PICTURE, stroke=max(3, f.size // 22),
                            stroke_fill=(0, 0, 0)))
            y += round(f.size * 1.18)
        note.update(band=bh, faces_cut=cut, faces_covered=_covered(box, seen), said_at="top" if at_top else "bottom")
        note["cut"] |= c1
        wide = max(line_width(d, ln, f) for ln in ls) if ls else W - 2 * MARGIN
        tag_area, on_pic = (0, bh, W, hh), [((W - wide) / 2 - 12, box[1], (W + wide) / 2 + 12, box[3])]
    else:                                                  # one-liner: the words alone
        a = colour.with_lightness(pal["accent"], 0.93, 0.05)
        b = colour.with_lightness(colour.turn(pal["accent"], 40), 0.86, 0.09)
        design.gradient_box(img, (0, 0, W, H), a, b, 0)
        setup_w = [w for w in setup_w if any(s for _, s in w[0])]
        punch_w = [w for w in punch_w if any(s for _, s in w[0])]
        stickers = [s for rs, _ in setup_w + punch_w for k, s in rs if k == "e"]

        def bare(ws):
            return [(rs, lit) for rs, lit in ([([(k, s) for k, s in rs if k == "t"], lit) for rs, lit in ws]) if rs] \
                if stickers else ws
        top_w, bottom_w = bare(setup_w), bare(punch_w)
        plain = top_w + ([BREAK] if top_w and bottom_w else []) + bottom_w     # the bottom words on their own line
        f, ls, cut = fit(probe, plain, W - 2 * MARGIN - 40, 5, 96, 60, "ExtraBold", parts=False)
        lead = round(f.size * 1.16)
        sticker_h = 220 if stickers else 0
        y = (H - lead * len(ls) - sticker_h - (40 if stickers else 0)) // 2
        d = ImageDraw.Draw(img)
        box = colour.with_lightness(pal["accent"], 0.8, 0.16)
        box_text = colour.INK if colour.passes(colour.INK, box, "highlight") else colour.WHITE
        for ln in ls:
            x = (W - line_width(d, ln, f)) / 2
            count(draw_line(img, x, y, ln, f, colour.INK, box_text, box))
            y += lead
        if stickers:
            t = emoji_tile(stickers[-1], sticker_h)
            if t is not None:
                img.paste(t, ((W - t.width) // 2, y + 40), t)
                note["emoji"] += 1
            else:
                note["emoji_missing"] += 1
        note["cut"] = cut
        tag_on_photo = False
        bc = {**bc, "soft": (90, 90, 96)}
    if hh < H:
        img = img.crop((0, 0, W, hh))
    note["height"] = img.height
    name, mark = spec.get("name") or spec.get("label") or "", spec.get("mark")
    spot = None
    if tag_area:                    # on the picture: a corner free of words and faces (10 Dec 2026)
        note["tag_at"], spot = tag_spot(tag_area, tag_size(mark, name), on_pic, seen)
    tag(img, mark, name, tag_on_photo, None if tag_on_photo else bc["soft"], at=spot)
    out = spec["out"]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "JPEG", quality=93, subsampling=0, optimize=True)
    Path(out).with_suffix(".json").write_text(json.dumps(note))
    return out


def _whole(path):
    """A template's picture with nothing cut off (its spots are measured on the whole of it)."""
    from PIL import Image
    if not path:
        return None
    try:
        with Image.open(path) as p:
            return vision.flat(p)
    except (OSError, ValueError):
        return None


def _rgb(text: str, default):
    t = str(text or "").strip().lstrip("#")
    try:
        return tuple(int(t[k:k + 2], 16) for k in (0, 2, 4)) if len(t) == 6 else default
    except ValueError:
        return default


def _spot_words(img, spots: list, labels: list, at, hi) -> dict:
    """Each label in its spot, the template makers' own place for it (spots: x, y, w, h as parts of the picture, the
    words' colour and outline, alignment, capitals), as big as the spot allows. at: the picture's (x, y, w, h) on the
    card. An empty label leaves its spot empty."""
    from PIL import ImageDraw
    px, py, pw, ph = at
    probe = ImageDraw.Draw(img)
    got = {"emoji": 0, "missing": 0, "cut": False}
    for spot, text in zip(spots, labels):
        text = str(text or "").strip()
        if not text:
            continue
        if spot.get("caps"):
            text = text.upper()
        bx, by = px + spot["x"] * pw, py + spot["y"] * ph
        bw, bh = spot["w"] * pw, spot["h"] * ph
        pad = max(4, round(min(bw, bh) * 0.04))
        width, height = bw - 2 * pad, bh - 2 * pad
        words = words_of(text, hi)
        chosen = None
        for size in range(min(78, max(22, round(height))), 21, -2):
            f = design.font(size, "ExtraBold")
            lines = wrap(probe, words, f, width)
            if all(line_width(probe, ln, f) <= width for ln in lines) and block_height(lines, f, 1.12) <= height:
                chosen = (f, lines)
                break
        if chosen is None:
            f = design.font(22, "ExtraBold")
            lines = wrap(probe, words, f, width)
            most = max(1, int(height // round(f.size * 1.12)))
            if len(lines) > most:
                lines = lines[:most]
                rs, lit = lines[-1][-1]
                lines[-1] = lines[-1][:-1] + [(rs + [("t", "…")], lit)]
                got["cut"] = True
            chosen = (f, lines)
        f, lines = chosen
        fill = _rgb(spot.get("color"), (255, 255, 255))
        edge = _rgb(spot.get("outline"), (0, 0, 0))
        stroke = max(2, f.size // 13) if edge != fill else 0
        total = block_height(lines, f, 1.12)
        valign = spot.get("valign") or "top"
        y = by + pad + (height - total if valign == "bottom" else (height - total) / 2 if valign == "middle" else 0)
        for ln in lines:
            lw = line_width(probe, ln, f)
            align = spot.get("align") or "center"
            x = bx + pad + (0 if align == "left" else width - lw if align == "right" else (width - lw) / 2)
            one = draw_line(img, x, y, ln, f, fill, HIGHLIGHT_ON_PICTURE if fill == (255, 255, 255) else None,
                            stroke=stroke, stroke_fill=edge)
            got["emoji"] += one["emoji"]
            got["missing"] += one["missing"]
            y += round(f.size * 1.12)
    return got


def _palette(spec, pic, pic2) -> dict:
    if pic is not None:
        p = colour.palette(pic, pic2)
        main = max(colour._colours(pic), key=lambda x: x[1])[0]
        return {**p, "main": main}
    given = design.given_palette(spec) or {"accent": colour.CURATED[0], "base": (14, 16, 24)}
    return {**given, "main": given["base"]}


# "GTA 6 Online maybe Summer 2027? Gamers:": the sentence is done, so who reacts starts a new line (12 Dec 2026, his
# word: "one line when complete, you could write the new word from the next line. Like gamers, you could write on the
# next line"). The label is at most four words ending in ":", after the last full stop, question or exclamation mark, comma,
# semicolon or dash.
LABEL_END = re.compile(r"^(.*\S(?:[.?!,;…]|\s[-–—]))\s+((?:[^\s.?!,;:/]+\s+){0,3}[^\s.?!,;:/]+\s*:)\s*$", re.S)


def label_line(setup: str) -> str:
    """The setup with its ending speaker label on a line of its own ("…2027?\nGamers:"); unchanged when it has none
    or is already broken into lines."""
    s = " ".join(str(setup or "").replace("\\n", "\n").split(" ")).strip()
    if "\n" in s or " / " in s or re.match(r"\s*nobody\s*:", s, re.I):
        return s
    m = LABEL_END.match(s)
    if not m or len(m.group(1).split()) < 3:
        return s
    head = m.group(1).rstrip(" -–—").strip() if m.group(1).rstrip().endswith(("-", "–", "—")) else m.group(1)
    return f"{head}\n{m.group(2).strip()}"


def _ladder(setup: str) -> list[str]:
    """A "Nobody: / Me: …" setup as its lines; [] when it isn't one."""
    import re
    if not re.match(r"\s*nobody\s*:", setup, re.I):
        return []
    parts = re.split(r"\s*(?:/|\n|\\n)\s*|\s+(?=(?:me|also me|my \w+|mummy|papa|boss|friends?)\s*:)", setup,
                     flags=re.I)
    return [p.strip() for p in parts if p and p.strip()][:4]


def _pill(img, text: str, cx: float, cy: float, f, fill=(0, 0, 0), text_rgb=colour.WHITE, clamp=None) -> list:
    """A label in a rounded pill centred on cx, cy, kept inside clamp (x0, y0, x1, y1). Returns its box."""
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    ln = [(rs, False) for rs, _ in words_of(text, [])]
    tw = line_width(d, ln, f)
    bb = f.getbbox("Hxg")
    pw, ph = tw + 2 * 20, (bb[3] - bb[1]) + 2 * 12
    x0, y0 = cx - pw / 2, cy - ph / 2
    if clamp:
        x0 = min(max(x0, clamp[0] + 16), clamp[2] - 16 - pw)
        y0 = min(max(y0, clamp[1] + 16), clamp[3] - 16 - ph)
    d.rounded_rectangle((x0, y0, x0 + pw, y0 + ph), radius=ph / 2, fill=fill)
    draw_line(img, x0 + 20, y0 + 12 - bb[1], ln, f, text_rgb)
    return [x0, y0, x0 + pw, y0 + ph]


def _labels(img, labels: list, faces: list, area, pal) -> int:
    """Labels on the people in the picture, left to right (above each head, else under its chin). Labels with no
    face to go on are spread along the picture's lower third. Returns how many faces a label covers."""
    labels = [str(x) for x in labels if str(x).strip()][:4]
    if not labels:
        return 0
    f = design.font(40, "Bold")
    fill = colour.plate(pal["accent"])
    order = sorted(faces, key=lambda b: b[0])
    boxes = []
    for k, lab in enumerate(labels):
        if k < len(order):
            fx0, fy0, fx1, fy1 = order[k]
            above = fy0 - 44 > area[1] + 20
            cy = fy0 - 44 if above else fy1 + 44
            boxes.append(_pill(img, lab, (fx0 + fx1) / 2, cy, f, fill, clamp=area))
        else:
            n = len(labels)
            cx = area[0] + (area[2] - area[0]) * (k + 0.5) / n
            boxes.append(_pill(img, lab, cx, area[1] + (area[3] - area[1]) * 0.7, f, fill, clamp=area))
    return sum(_covered(b, faces) for b in boxes)


def _panel_labels(img, labels: list, boxes: list, layout: str, faces: list) -> int:
    f = design.font(40, "Bold")
    got = []
    for lab, box in zip([str(x) for x in labels][:2], boxes):
        if not lab.strip():
            continue
        x0, y0, x1, y1 = box
        if layout == "side-by-side":                      # at the panel's foot, clear of the name tag
            got.append(_pill(img, lab, (x0 + x1) / 2, y1 - 150, f, clamp=box))
        else:                                             # at the panel's top left
            got.append(_pill(img, lab, x0 + 200, y0 + 52, f, clamp=box))
    return sum(_covered(b, faces) for b in got)


# --- a GIF meme's Reel frame (1.14.0) -------------------------------------------------------------------------------
# A Reel is 1080 x 1920; Instagram's own buttons and caption cover its bottom (about 400 px) and its right edge in the
# lower half, and its header the top 230 px. The words, the clip's hole and the page's name sit in the safe middle.
REEL_W, REEL_H = 1080, 1920
REEL_TOP, REEL_BOTTOM, REEL_RIGHT = 230, 400, 150


def reel_frame(spec: dict) -> str:
    """The still frame of a GIF meme's Reel (spec: setup, punch, hi, clip_size (w, h), band, name, mark, palette,
    out): the setup above the clip's hole, the turn under it, the page's name under that. Writes a PNG and, next to
    it, {"hole": [x, y, w, h]} for reel.meme_video. Returns the PNG's path."""
    from PIL import Image, ImageDraw
    pal = {**(design.given_palette(spec) or {"accent": colour.CURATED[0], "base": (14, 16, 24)})}
    if spec.get("accent"):
        pal["accent"] = tuple(int(str(spec["accent"]).lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    pal["main"] = pal["base"]
    style = spec.get("band") if spec.get("band") in BANDS else "dark"
    bc = band_colours(style, pal)
    img = Image.new("RGB", (REEL_W, REEL_H), bc["bg"])
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    cw, ch = (int(v) for v in (spec.get("clip_size") or (480, 270)))
    width = REEL_W - 2 * MARGIN
    setup_w = words_of(label_line(spec.get("setup") or ""), spec.get("hi"), True)
    punch_w = words_of(spec.get("punch") or "", spec.get("hi"), True)
    sf, sl, scut = fit(probe, setup_w, width, 3, 66, 46, "Bold") if setup_w else (None, [], False)
    pf, pl, pcut = fit(probe, punch_w, REEL_W - MARGIN - REEL_RIGHT, 2, 70, 48, "ExtraBold") if punch_w else \
        (None, [], False)
    s_h = block_height(sl, sf) if sl else 0
    p_h = block_height(pl, pf) if pl else 0
    tag_h = TAG_LOGO + 20
    room = REEL_H - REEL_TOP - REEL_BOTTOM
    hw, hh = REEL_W, round(REEL_W * ch / max(1, cw))
    fixed = s_h + (36 if sl else 0) + (36 if pl else 0) + p_h + 30 + tag_h
    if fixed + hh > room:                                  # a tall clip: smaller, centred
        hh = max(300, room - fixed)
        hw = min(REEL_W, round(hh * cw / max(1, ch)))
    y = REEL_TOP + max(0, (room - fixed - hh) // 2)
    note = {"look": "meme-reel", "emoji": 0, "emoji_missing": 0, "cut": bool(scut or pcut), "style": style,
            "unreadable": [] if bc["reads"] else ["band"]}
    for ln in sl:
        got = draw_line(img, MARGIN, y, ln, sf, bc["text"], bc["box_text"], bc["box"])
        note["emoji"] += got["emoji"]
        note["emoji_missing"] += got["missing"]
        y += round(sf.size * 1.2)
    if sl:
        y += 36
    hole = [(REEL_W - hw) // 2, y, hw, hh]
    ImageDraw.Draw(img).rectangle((hole[0], hole[1], hole[0] + hw - 1, hole[1] + hh - 1), fill=(0, 0, 0))
    y += hh + (36 if pl else 0)
    for ln in pl:
        got = draw_line(img, MARGIN, y, ln, pf, bc["text"], bc["box_text"], bc["box"])
        note["emoji"] += got["emoji"]
        note["emoji_missing"] += got["missing"]
        y += round(pf.size * 1.2)
    y += 30
    tag(img, spec.get("mark"), spec.get("name") or "", False, bc["soft"], bottom=REEL_H - (y + tag_h))
    note["hole"] = hole
    out = spec["out"]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "PNG", optimize=True)
    Path(out).with_suffix(".json").write_text(json.dumps(note))
    return out
