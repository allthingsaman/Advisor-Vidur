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
from pathlib import Path

from . import colour, design

LAYOUTS = ("band-top", "band-bottom", "on-picture", "subtitle", "labels", "side-by-side", "stacked", "one-liner",
           "spots")
BANDS = ("white", "dark", "colour")
W, H = 1080, 1350
MARGIN = 60
EMOJI_FONT = design.FONT_DIR / "NotoColorEmoji.ttf"      # the bitmap (CBDT) build: 109 is its only size
EMOJI_SIZE = 109
EMOJI_SCALE = 1.18                                        # an emoji is this much of the words' size
TAG_LOGO, TAG_TEXT, TAG_LEFT, TAG_BOTTOM = 44, 29, 48, 40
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

def words_of(text: str, hi) -> list[tuple[list, bool]]:
    """Each word as (its runs, highlighted). Text runs are made drawable by Montserrat; highlighted neighbours join."""
    want = {design._norm(w) for h in hi or [] for w in str(h).split() if design._norm(w)}
    out: list = []
    for word in str(text or "").replace("\\n", " ").split():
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


def fit(d, words, width, max_lines, big, small, weight="ExtraBold", step=2):
    """(font, lines, cut): the biggest size whose lines fit; cut when even the smallest needed an ending '…'."""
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

def tag(img, mark: str | None, name: str, on_photo: bool, text_rgb=None, bottom: int = TAG_BOTTOM) -> list:
    """The page's name at the bottom left: its round mark and the name, on a dark pill over a photo; over a plain
    band no pill, the name a softer shade of the band's words. Returns its box."""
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
    pad_x, pad_y = 16, 10
    y1 = h - bottom
    y0 = y1 - TAG_LOGO - 2 * pad_y
    x0 = TAG_LEFT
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


def _place(img, pic, full, faces, box, subject=None, aim=0.36, headroom=0.06):
    """The picture cover-cropped into box (x0, y0, x1, y1) around its faces. Returns (the faces seen, in the card's
    pixels; how many an edge cuts)."""
    x0, y0, x1, y1 = box
    got, info = design.fit(pic, full, x1 - x0, y1 - y0, faces or [], subject, headroom, aim=aim)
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


# --- the card -------------------------------------------------------------------------------------------------------

def draw(spec: dict) -> str:
    """A meme card. spec: layout, setup, punch, hi (words to highlight), labels, photo, faces, subject, photo2,
    faces2, band (white, dark or colour), name (the page's name), mark, palette (the page's colours, for a card with
    no picture), out. Writes the JPEG and, next to it, what code measured. Returns the JPEG's path."""
    from PIL import Image, ImageDraw
    layout = spec.get("layout") if spec.get("layout") in LAYOUTS else "band-top"
    pic, full, faces = _picture(spec)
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
    setup_w = words_of(spec.get("setup") or "", spec.get("hi"))
    punch_w = words_of(spec.get("punch") or "", spec.get("hi"))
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
    if layout in ("band-top", "labels"):
        bh = max(200, 44 + band_height(W - 2 * MARGIN) + 36)
        bh = min(bh, round(H * 0.46))
        seen, cut = _place(img, pic, full, faces, (0, bh, W, H), spec.get("subject"), aim=0.34)
        band_text(44, W - 2 * MARGIN)
        note.update(band=bh, faces_cut=cut)
        if layout == "labels":
            note["faces_covered"] += _labels(img, spec.get("labels") or [], seen, (0, bh, W, H), pal)
    elif layout == "band-bottom":
        text_h = band_height(W - 2 * MARGIN)
        bh = min(max(250, 40 + text_h + 30 + TAG_LOGO + 2 * 10 + TAG_BOTTOM), round(H * 0.5))
        seen, cut = _place(img, pic, full, faces, (0, 0, W, H - bh), spec.get("subject"), aim=0.4)
        band_text(H - bh + 40, W - 2 * MARGIN)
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
        note["faces_covered"] += _panel_labels(img, spec.get("labels") or [], boxes, layout, seen)
    elif layout == "spots":
        bh = min(max(150, 44 + band_height(W - 2 * MARGIN) + 30), round(H * 0.3)) if (setup_w or punch_w) else 0
        foot = TAG_LOGO + 2 * 10 + TAG_BOTTOM + 14
        whole = _whole(spec.get("photo")) or pic
        s_ = min(W / whole.width, (H - bh - foot) / whole.height)
        pw, ph = round(whole.width * s_), round(whole.height * s_)
        px, py = (W - pw) // 2, bh + (H - bh - foot - ph) // 2
        img.paste(design.grade(whole.resize((pw, ph), Image.LANCZOS)), (px, py))
        if bh:
            band_text(44, W - 2 * MARGIN)
        got = _spot_words(img, spec.get("spots") or [], spec.get("labels") or [], (px, py, pw, ph), spec.get("hi"))
        count(got)
        note.update(band=bh, spots=len(spec.get("spots") or []), cut=note["cut"] or got["cut"])
        tag_on_photo = False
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
    elif layout == "subtitle":
        line_w, top_w = (punch_w, setup_w) if punch_w else (setup_w, [])
        top = 0
        if top_w:
            f0, ls0, c0 = fit(probe, top_w, W - 2 * MARGIN, 3, 54, 40, "Bold")
            top = 40 + block_height(ls0, f0) + 30
            note["cut"] |= c0
        bar = 64
        seen, cut = _place(img, pic, full, faces, (0, max(top, bar), W, H - bar), spec.get("subject"), aim=0.38)
        d = ImageDraw.Draw(img)
        d.rectangle((0, 0, W, max(top, bar)), fill=(8, 8, 10))
        d.rectangle((0, H - bar, W, H), fill=(8, 8, 10))
        if top_w:
            y = 40
            for ln in ls0:
                count(draw_line(img, MARGIN, y, ln, f0, colour.WHITE, colour.INK, colour.with_lightness(
                    pal["accent"], 0.82, 0.15)))
                y += round(f0.size * 1.2)
        f, ls, c1 = fit(probe, line_w, W - 2 * MARGIN, 2, 54, 42, "SemiBold")
        last = H - 200
        y = last - block_height(ls, f, 1.18) + round(f.size * 0.25)
        box = (MARGIN, y, W - MARGIN, last + round(f.size * 0.3))
        _shade(img, y - 140, H - bar, False, max(0.35, _shade_for(img, box) - 0.15))
        fill = SUBTITLE_YELLOW if spec.get("yellow") else colour.WHITE
        for ln in ls:
            x = (W - line_width(d, ln, f)) / 2
            count(draw_line(img, x, y, ln, f, fill, HIGHLIGHT_ON_PICTURE, stroke=2, stroke_fill=(0, 0, 0)))
            y += round(f.size * 1.18)
        note.update(band=max(top, bar), faces_cut=cut, faces_covered=_covered(box, seen))
        note["cut"] |= c1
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
        f, ls, cut = fit(probe, plain, W - 2 * MARGIN - 40, 5, 96, 60, "ExtraBold")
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
    tag(img, spec.get("mark"), spec.get("name") or spec.get("label") or "", tag_on_photo,
        None if tag_on_photo else bc["soft"])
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
            return p.convert("RGB")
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
    setup_w = words_of(spec.get("setup") or "", spec.get("hi"))
    punch_w = words_of(spec.get("punch") or "", spec.get("hi"))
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
