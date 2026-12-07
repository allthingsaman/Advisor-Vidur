"""Colours that read and go together, for Vidur's Instagram cards (1.10.0).

His words, 7 Dec 2026: "using a different color than pink, because pink is not readable when you write [the account's
name] above"; and later the same day: "I don't want to limit my channel to any selective color … You can
use any color gradient you want. Just have a knowledge about which combination of colors looks better."

So every card takes its colours from its own photo, and code checks every word (the research of 7 Dec 2026,
`private/reports/Instagram news card design and engagement.md`):
- readability is lightness, not hue: a bright-looking pink or blue is a mid-tone and fails as small letters on a dark
  photo. So the colour never draws small letters on a photo: it fills plates (the account's name, the facts) with white
  words on them, darkened until those words pass, and one or two headline words take a pale tint of it;
- a word passes only when BOTH the WCAG 2 ratio and the APCA lightness contrast (Lc) are high enough for its role,
  measured against the hardest pixel behind it (the 98th brightest for light words), never against an average;
- the accent comes from the photo (its most colourful real colour, never skin, grey, black or white); a photo with
  none gets a colour from a small set that goes with the photo's main colour; the dark base is the photo's own main
  hue, nearly black.

Plain Python (the colour maths) plus Pillow images where a picture is measured; nothing here needs numpy.
"""
from __future__ import annotations

import math

WHITE = (255, 255, 255)
INK = (17, 17, 17)

# What each kind of word needs: (WCAG ratio, APCA |Lc|). The headline is big and bold; the small line, the source and
# the plates' words are small on a phone (a 1080 px card is shown about a third of its size).
ROLES = {"headline": (4.5, 60.0), "highlight": (4.5, 60.0), "subline": (4.5, 75.0), "footer": (4.5, 70.0),
         "plate": (4.5, 75.0)}

# Accents that go well on dark cards, for a photo with no usable colour of its own (grey, black and white, or only skin).
CURATED = ((255, 176, 32), (34, 211, 238), (163, 230, 53), (255, 107, 107), (167, 139, 250), (250, 204, 21),
           (45, 212, 191), (251, 113, 133), (96, 165, 250), (232, 121, 249))


def _lin(c: int) -> float:
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


LUT = [_lin(i) for i in range(256)]


def lum(rgb) -> float:
    """WCAG relative luminance, 0 (black) to 1 (white)."""
    r, g, b = rgb[:3]
    return 0.2126 * LUT[r] + 0.7152 * LUT[g] + 0.0722 * LUT[b]


def ratio(a, b) -> float:
    """The WCAG 2 contrast ratio, 1 to 21."""
    y1, y2 = lum(a), lum(b)
    return (max(y1, y2) + 0.05) / (min(y1, y2) + 0.05)


def apca(text, bg) -> float:
    """APCA lightness contrast (Lc) of text on bg, about -108 (white on black) to 106 (black on white)."""
    def y(rgb):
        r, g, b = [(c / 255) ** 2.4 for c in rgb[:3]]
        v = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
        return v + (0.022 - v) ** 1.414 if v < 0.022 else v
    yt, yb = y(text), y(bg)
    if abs(yb - yt) < 0.0005:
        return 0.0
    if yb > yt:
        s = (yb ** 0.56 - yt ** 0.57) * 1.14
        return 0.0 if s < 0.1 else (s - 0.027) * 100
    s = (yb ** 0.65 - yt ** 0.62) * 1.14
    return 0.0 if s > -0.1 else (s + 0.027) * 100


def passes(text, bg, role: str) -> bool:
    need_ratio, need_lc = ROLES[role]
    return ratio(text, bg) >= need_ratio and abs(apca(text, bg)) >= need_lc


def score(text, bg) -> tuple[float, float]:
    return round(ratio(text, bg), 2), round(abs(apca(text, bg)), 1)


# --- OKLab / OKLCH (lightness 0-1, chroma, hue in radians) ------------------------------------------------------

def oklab(rgb) -> tuple[float, float, float]:
    r, g, b = [LUT[c] for c in rgb[:3]]
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l, m, s = [math.copysign(abs(v) ** (1 / 3), v) for v in (l, m, s)]
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def oklch(rgb) -> tuple[float, float, float]:
    L, a, b = oklab(rgb)
    return L, math.hypot(a, b), math.atan2(b, a)


def _enc(v: float) -> float:
    v = max(0.0, min(1.0, v))
    return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


def from_oklch(L: float, C: float, h: float) -> tuple[int, int, int]:
    """The sRGB colour; chroma is lowered until it fits."""
    for _ in range(80):
        A, B = C * math.cos(h), C * math.sin(h)
        l_ = L + 0.3963377774 * A + 0.2158037573 * B
        m_ = L - 0.1055613458 * A - 0.0638541728 * B
        s_ = L - 0.0894841775 * A - 1.2914855480 * B
        l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
        lin = (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
               -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
               -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)
        if all(-0.0005 <= v <= 1.0005 for v in lin):
            return tuple(round(_enc(v) * 255) for v in lin)
        C *= 0.94
    g = round(_enc(max(0.0, L) ** 3) * 255)
    return g, g, g


def with_lightness(rgb, L: float, chroma_max: float | None = None):
    _, C, h = oklch(rgb)
    return from_oklch(L, min(C, chroma_max) if chroma_max is not None else C, h)


def turn(rgb, degrees: float):
    """The same colour with its hue turned (a neighbour for a gradient)."""
    L, C, h = oklch(rgb)
    return from_oklch(L, C, h + math.radians(degrees))


def plate(accent, role: str = "plate"):
    """The accent darkened (same hue) until white words on it pass `role`: the fill of a name or fact plate."""
    L0 = oklch(accent)[0]
    for k in range(160):
        c = with_lightness(accent, min(L0, 0.80) - 0.004 * k)
        if passes(WHITE, c, role):
            return c
    return (24, 24, 30)


def plate_pair(accent):
    """Two plate colours for a gradient: the accent's plate and its neighbour 28 degrees on, both passing."""
    a = plate(accent)
    b = plate(turn(accent, 28))
    return a, b


def tint(accent, bg, role: str = "highlight"):
    """The accent lightened (same hue) until it reads as words on bg; white when no tint of it does."""
    L0 = max(0.62, oklch(accent)[0])
    for k in range(80):
        c = with_lightness(accent, min(0.97, L0 + 0.005 * k))
        if passes(c, bg, role):
            return c
    return WHITE


def base(rgb, L: float = 0.17):
    """A nearly black colour of the photo's main hue: the card's dark ground."""
    _, C, h = oklch(rgb)
    return from_oklch(L, min(C, 0.045), h)


def skin(rgb) -> bool:
    """Roughly a skin colour (warm, soft, mid-light): never a card's accent, on a film star's photo it is the face."""
    L, C, h = oklch(rgb)
    deg = math.degrees(h) % 360
    return 20 <= deg <= 85 and 0.03 <= C <= 0.16 and 0.45 <= L <= 0.9


def hue_gap(a, b) -> float:
    da = abs(math.degrees(oklch(a)[2]) - math.degrees(oklch(b)[2])) % 360
    return min(da, 360 - da)


def _colours(img) -> list:
    small = img.convert("RGB").resize((112, 112))
    q = small.quantize(colors=16)
    pal = q.getpalette()[:48]
    counts = sorted(q.getcolors(16 * 16) or [], reverse=True)
    total = sum(n for n, _ in counts) or 1
    return [((pal[i * 3], pal[i * 3 + 1], pal[i * 3 + 2]), n / total) for n, i in counts]


def palette(img, img2=None) -> dict:
    """The card's colours from its photo (and its second photo): {"accent", "base", "from_photo"}. The accent is the
    most colourful real colour of the photos that is not skin, grey, black or white (weighted by how much it covers),
    lifted to a lively tone of its hue. Photos without one get the CURATED colour opposite their main tint (a
    contrasting pop), or, for grey photos, one picked by the picture itself, so the cards don't all look alike."""
    colours = _colours(img) + ([(c, s * 0.6) for c, s in _colours(img2)] if img2 is not None else [])
    main = max(colours, key=lambda x: x[1])[0] if colours else (40, 40, 48)
    best, best_score = None, 0.0
    for rgb, share in colours:
        L, C, _ = oklch(rgb)
        if C < 0.06 or L < 0.25 or L > 0.95 or skin(rgb) or share < 0.012:
            continue
        s = C * 2.2 + min(share, 0.3)
        if s > best_score:
            best, best_score = rgb, s
    from_photo = best is not None
    if best is not None:                            # a dull photo colour lifted to a lively one of the same hue
        L, C, h = oklch(best)
        best = from_oklch(max(L, 0.7), max(C, 0.15), h)
    else:
        tinted = [(oklch(c), s) for c, s in colours if oklch(c)[1] > 0.02]
        if tinted:                                  # the photo's average tint, by how much and how strongly
            x = sum(math.cos(o[2]) * o[1] * s for o, s in tinted)
            y = sum(math.sin(o[2]) * o[1] * s for o, s in tinted)
            mean = from_oklch(0.7, 0.12, math.atan2(y, x))
            best = max(CURATED, key=lambda c: (hue_gap(c, mean), -CURATED.index(c)))
        else:
            seed = sum(sum(c) * round(s * 1000) for c, s in colours)
            best = CURATED[seed % len(CURATED)]
    return {"accent": best, "base": base(main), "from_photo": from_photo}


def hardest(img, box, light: bool = True):
    """The pixel behind box (x0, y0, x1, y1) hardest for light words (the 98th brightest), or for dark ones (the 2nd)."""
    from PIL import Image
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(img.width, max(x0 + 1, x1)), min(img.height, max(y0 + 1, y1))
    reg = img.crop((x0, y0, x1, y1)).convert("RGB")
    reg.thumbnail((180, 180), Image.NEAREST)
    px = sorted(reg.getdata(), key=lum)
    return px[min(len(px) - 1, int(len(px) * 0.98))] if light else px[int(len(px) * 0.02)]


def overlay_for(y_px: float, y_target: float) -> float:
    """How much of a black layer (0-1) brings a pixel of luminance y_px down to y_target."""
    if y_px <= y_target:
        return 0.0
    return min(0.9, max(0.0, 1 - _enc(y_target) / _enc(y_px)))


def hexs(rgb) -> str:
    return "#%02X%02X%02X" % tuple(rgb[:3])
