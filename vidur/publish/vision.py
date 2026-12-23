"""What code can see in a picture (1.10.0), run in Vidur's own Python (Pillow; OpenCV when it is there).

- Fingerprints (pHash, plus one of the middle and one of the mirror image): a picture used before comes back as a copy
  at another size or quality, which they catch (his word, 7 Dec 2026: "you used same image for all the doomsday post").
- The same picture re-cut (another crop or colour of the same key art, which fingerprints miss: the two TMDB files of
  the Doomsday key art were 30 of 64 bits apart): OpenCV's ORB features matched with a geometric check.
- Exact face boxes (OpenCV's YuNet, when its model file is there): where heads are, so no crop cuts one and no word,
  plate or second photo covers one (his word, 7 Dec 2026: "the head of the Doctor Doom is being cut out").
- Two cards side by side, marked A and B, for the critic's "which is better" question.

Without OpenCV the fingerprints still work and the faces come from the AI that sees pictures (picture.subjects).
"""
from __future__ import annotations

import math
from pathlib import Path

SAME_BITS = 10            # pHash bits apart for "the same picture" (copies at another size sit 0-6 apart, others ~32)
FLAT = 6.0                # a picture whose small grey copy varies less than this (std dev) is nearly plain: its
                          # fingerprint says nothing (every plain picture gets the same one), so it never matches
RECUT_INLIERS = 25        # ORB matches that agree on one geometry: the same picture, re-cut
YUNET = "face_detection_yunet_2023mar.onnx"
_COS = [[math.cos((2 * x + 1) * u * math.pi / 64) for x in range(32)] for u in range(8)]


def flat(img):
    """The picture in plain colours, a see-through one laid on white (on dark grey when what shows is nearly white).
    Until 1.24.0 the see-through part was only dropped, and whatever colours the file kept under it came out: black
    with white stripes round a pair of headphones (the Gaming card of 21 Dec 2026)."""
    from PIL import Image, ImageStat
    if img.mode not in ("RGBA", "LA", "PA") and "transparency" not in img.info:
        return img.convert("RGB")
    img = img.convert("RGBA")
    alpha = img.getchannel("A")
    if alpha.getextrema()[0] >= 250:
        return img.convert("RGB")
    light = ImageStat.Stat(img.convert("L"), alpha.point(lambda v: 255 if v > 128 else 0))
    back = Image.new("RGB", img.size, "#2A2A2E" if light.count[0] and light.mean[0] > 225 else "#FFFFFF")
    back.paste(img, mask=alpha)
    return back


def _open(path: str):
    from PIL import Image
    with Image.open(path) as p:
        return flat(p)


def _trim(img):
    """The picture without plain borders and letterbox bars."""
    from PIL import ImageChops, Image
    g = img.convert("L")
    for colour in (0, 255):
        bbox = ImageChops.difference(g, Image.new("L", g.size, colour)).point(lambda v: 255 if v > 18 else 0).getbbox()
        if bbox and (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]) > g.width * g.height * 0.4:
            img, g = img.crop(bbox), g.crop(bbox)
    return img


def phash(img) -> int:
    """64-bit perceptual hash: the low frequencies of a 32 x 32 grey copy, each above or below their median."""
    from PIL import Image
    px = list(img.convert("L").resize((32, 32), Image.LANCZOS).getdata())
    rows = [px[y * 32:(y + 1) * 32] for y in range(32)]
    tmp = [[sum(_COS[u][x] * rows[y][x] for x in range(32)) for u in range(8)] for y in range(32)]
    coef = [sum(_COS[v][y] * tmp[y][u] for y in range(32)) for v in range(8) for u in range(8)]
    med = sorted(coef[1:])[31]
    bits = 0
    for c in coef:
        bits = bits << 1 | (c > med)
    return bits


def prints(path: str) -> dict | None:
    """The picture's fingerprints: {"p": whole, "c": middle 70%, "m": mirror}, as hex, and "flat": true for a nearly
    plain picture; None if it can't be read."""
    from PIL import Image, ImageOps, ImageStat
    try:
        img = _trim(_open(path))
    except (OSError, ValueError):
        return None
    w, h = img.size
    mid = img.crop((round(w * 0.15), round(h * 0.15), round(w * 0.85), round(h * 0.85)))
    out = {"p": "%016x" % phash(img), "c": "%016x" % phash(mid), "m": "%016x" % phash(ImageOps.mirror(img))}
    if ImageStat.Stat(img.convert("L").resize((32, 32), Image.LANCZOS)).stddev[0] < FLAT:
        out["flat"] = True
    return out


def bits(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def same(a: dict | None, b: dict | None) -> bool:
    """Two fingerprints of one picture (a copy at another size or quality, a little crop, a mirror image)."""
    if not a or not b or a.get("flat") or b.get("flat"):
        return False
    return (bits(a["p"], b["p"]) <= SAME_BITS or bits(a["c"], b["c"]) <= SAME_BITS - 2
            or bits(a["m"], b["p"]) <= SAME_BITS - 2)


def cv2():
    try:
        import cv2 as c
        return c
    except ImportError:
        return None


def _orb(c, path: str):
    img = c.imread(path, c.IMREAD_GRAYSCALE)
    if img is None:
        return None
    s = 640 / max(img.shape[:2])
    if s < 1:
        img = c.resize(img, None, fx=s, fy=s, interpolation=c.INTER_AREA)
    img = c.equalizeHist(img)
    return c.ORB_create(1200).detectAndCompute(img, None)


def recut(candidates: list, used: list) -> list | None:
    """Which candidates (indexes) are a used picture re-cut: ORB features of both, matched (ratio test), and at least
    RECUT_INLIERS of them agreeing on one geometry (a homography). None without OpenCV."""
    c = cv2()
    if c is None:
        return None
    import numpy as np
    seen = [f for f in (_orb(c, p) for p in used) if f and f[1] is not None and len(f[0]) >= 20]
    out = []
    matcher = c.BFMatcher(c.NORM_HAMMING)
    for i, path in enumerate(candidates):
        f = _orb(c, path)
        if not f or f[1] is None or len(f[0]) < 20:
            continue
        for kp, des in seen:
            pairs = matcher.knnMatch(f[1], des, k=2)
            good = [m for m, *n in pairs if n and m.distance < 0.75 * n[0].distance]
            if len(good) < RECUT_INLIERS:
                continue
            a = np.float32([f[0][m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
            b = np.float32([kp[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
            _, mask = c.findHomography(a, b, c.RANSAC, 6.0)
            if mask is not None and int(mask.sum()) >= RECUT_INLIERS:
                out.append(i)
                break
    return out


def faces(path: str, model: str) -> list | None:
    """Face boxes [x0, y0, x1, y1] as fractions of the picture, by OpenCV's YuNet (score 0.7 or more, on a copy 640 px
    on its long side). None when OpenCV or the model file isn't there."""
    c = cv2()
    if c is None or not Path(model).is_file():
        return None
    img = c.imread(path)
    if img is None:
        return []
    h, w = img.shape[:2]
    s = 640 / max(h, w)
    small = c.resize(img, (max(1, round(w * s)), max(1, round(h * s)))) if s < 1 else img
    sh, sw = small.shape[:2]
    try:
        det = c.FaceDetectorYN.create(model, "", (sw, sh), 0.7, 0.3, 50)
        _, found = det.detect(small)
    except c.error:
        return None
    out = []
    for row in found if found is not None else []:
        x, y, bw, bh = (float(v) for v in row[:4])
        out.append([max(0.0, x / sw), max(0.0, y / sh), min(1.0, (x + bw) / sw), min(1.0, (y + bh) / sh)])
    return out


def pairup(a: str, b: str, out: str) -> str:
    """Two cards side by side, marked A and B, for the critic to choose from."""
    from PIL import Image, ImageDraw
    from .design import font
    tw = 540
    cards = []
    for p in (a, b):
        img = _open(p)
        cards.append(img.resize((tw, round(img.height * tw / img.width)), Image.LANCZOS))
    th = max(x.height for x in cards)
    sheet = Image.new("RGB", (tw * 2 + 60, th + 90), (245, 245, 245))
    d = ImageDraw.Draw(sheet)
    for k, img in enumerate(cards):
        x = 20 + k * (tw + 20)
        sheet.paste(img, (x, 70))
        d.text((x + tw // 2, 36), "AB"[k], font=font(44), fill=(20, 20, 20), anchor="mm")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, "JPEG", quality=85)
    return out


def run(spec: dict):
    """The helper's jobs, by key (card._draw_spec sends here)."""
    job = spec["vision"]
    if job == "prints":
        return [prints(p) for p in spec.get("paths") or []]
    if job == "recut":
        return recut(spec.get("paths") or [], spec.get("used") or [])
    if job == "faces":
        return faces(spec["path"], spec.get("model") or "")
    if job == "pairup":
        return pairup(spec["a"], spec["b"], spec["out"])
    raise ValueError(f"unknown vision job {job!r}")
