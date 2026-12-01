"""Pick the lead image of each find: a black-and-white representation (copy, estampage, drawing).

Candidates, in order of preference: bitig "Copies" tab, catalogue images that are greyscale (line drawings,
estampages, old B/W photos), bitig "Sizes" tab (measured drawings). Each candidate's thumbnail is measured
with PyMuPDF (no extra dependencies): colourfulness (mean channel spread), contrast (luminance standard
deviation), ink coverage (share of dark pixels) and size. Colour photos are used only when no B/W image exists.
`lead_override.json` pins or vetoes individual choices: {"<find id>": {"pick": "<site file>"} | {"skip": [..]}}.
Results are cached by file mtime in build/.cache/bwstats.json.
"""
from __future__ import annotations

import math

from common import CACHE, DIST, SITE, dump_json, load_json

OVERRIDE = SITE / "build" / "lead_override.json"


def _measure(path):
    import pymupdf
    pix = pymupdf.Pixmap(str(path))
    if pix.alpha:
        pix = pymupdf.Pixmap(pix, 0)
    if pix.n not in (1, 3):
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    k = 0
    while pix.width > 140 and k < 4:
        pix.shrink(1)
        k += 1
    s, n = pix.samples, pix.n
    npx = len(s) // n
    lum, spread = [], 0
    if n == 1:
        lum = list(s)
    else:
        for i in range(0, len(s), n):
            r, g, b = s[i], s[i + 1], s[i + 2]
            lum.append((r * 299 + g * 587 + b * 114) // 1000)
            spread += max(r, g, b) - min(r, g, b)
    w, h = pix.width, pix.height
    cols, rows = [0] * w, [0] * h
    for i, v in enumerate(lum):
        if v < 200:
            cols[i % w] += 1
            rows[i // w] += 1
    cx = [i for i, c in enumerate(cols) if c >= max(1, 0.01 * h)]
    ry = [i for i, c in enumerate(rows) if c >= max(1, 0.01 * w)]
    bbox = [cx[0] / w, ry[0] / h, (cx[-1] + 1) / w, (ry[-1] + 1) / h] if cx and ry else [0, 0, 1, 1]
    mean = sum(lum) / npx
    std = math.sqrt(sum((v - mean) ** 2 for v in lum) / npx)
    dark = sum(1 for v in lum if v < 90) / npx
    light = sum(1 for v in lum if v > 200) / npx
    return {"colour": round(spread / npx, 1), "std": round(std, 1), "mean": round(mean, 1), "dark": round(dark, 3),
            "light": round(light, 3), "bbox": [round(x, 3) for x in bbox]}


def stats(paths):
    cache = load_json(CACHE / "bwstats.json", {}) or {}
    out = {}
    for p in paths:
        p_ = DIST / p
        if not p_.exists():
            continue
        key = f"{p}|{p_.stat().st_size}"
        if key not in cache or (cache[key] and "bbox" not in cache[key]):
            try:
                cache[key] = _measure(p_)
            except Exception:  # noqa: BLE001 - unreadable thumbnail: not a candidate
                cache[key] = None
        out[p] = cache[key]
    dump_json(CACHE / "bwstats.json", cache)
    return out


def is_bw(st):
    return bool(st) and st["colour"] < 14


def is_drawing(st):
    """Line drawing / estampage / tracing: greyscale, mostly paper-white, few mid-tones (photos are mid-tone heavy)."""
    return is_bw(st) and st["light"] > 0.7 and (1 - st["light"] - st["dark"]) < 0.3


def score(c, st):
    """Higher is better. c = {kind: copy|ta|size|photo, w, h}."""
    if not st:
        return -1e9
    w, h = c.get("w") or 0, c.get("h") or 0
    s = {"copy": 40, "ta": 20, "ru": 16, "size": 12, "photo": 0}[c["kind"]]
    if is_drawing(st):
        s += 45
    elif is_bw(st):
        s += 8                                # greyscale photo (the printed catalogue is all greyscale)
    else:
        s -= min(st["colour"], 60)            # colour photos only as a last resort
    s += min(st["std"], 90) * 0.3             # contrast
    if st["std"] < 35:                        # faint scan
        s -= 15
    ink_cov = 1 - st["light"]                 # a full drawing of the monument / runic layout carries more ink
    if is_drawing(st):
        s += min(ink_cov, 0.35) * 40
    bb = st.get("bbox") or [0, 0, 1, 1]
    fill = (bb[2] - bb[0]) * (bb[3] - bb[1])
    if fill < 0.08:                           # a tiny detail on a page
        s -= 20
    ink = st["dark"]
    if ink > 0.8:                             # solid black
        s -= 35
    if 1 - st["light"] < 0.025:               # a few strokes on an empty page
        s -= 40
    if c.get("shared"):                       # the same page image attached to several catalogue entries (site plans, overview sketches)
        s -= 30
    s += min(math.log2(max(w * h, 1)) - 16, 6) * 3   # size: ~0 at 256x256, +18 at 2048x2048
    ar = (w / h) if w and h else 1
    if ar > 3.2 or ar < 0.18:                 # strips: poor as a lead
        s -= 15
    return round(s, 1)


def pick(find_id, cands):
    """cands: list of {kind, thumb, full, w, h, ...}; returns (best, scored list)."""
    ov = (load_json(OVERRIDE, {}) or {}).get(str(find_id), {})
    if ov.get("none"):
        return None, []
    st = stats([c["thumb"] for c in cands])
    scored = []
    for c in cands:
        if c["full"] in ov.get("skip", []) or c["thumb"] in ov.get("skip", []):
            continue
        s = st.get(c["thumb"])
        scored.append((score(c, s), c, s))
    if ov.get("pick"):
        for sc, c, s in scored:
            if ov["pick"] in (c["full"], c["thumb"]):
                return c, scored
    scored.sort(key=lambda x: -x[0])
    return (scored[0][1] if scored and scored[0][0] > -1e8 else None), scored


def trimmed_thumb(c, st, px=640):
    """Crop a drawing to its ink (plus a margin) so a few strokes do not float on an empty page; returns a new
    thumbnail path (relative to dist/) or None when no crop is needed."""
    if not st or not st.get("bbox"):
        return None
    x0, y0, x1, y1 = st["bbox"]
    if (x1 - x0) * (y1 - y0) > 0.6:
        return None
    import hashlib
    import pymupdf
    src = DIST / c["full"]
    if not src.exists():
        return None
    out = f"img/lead/{hashlib.sha1(c['full'].encode()).hexdigest()[:16]}.jpg"
    dst = DIST / out
    if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
        return out
    try:
        pix = pymupdf.Pixmap(str(src))
        if pix.alpha:
            pix = pymupdf.Pixmap(pix, 0)
        if pix.n not in (1, 3):
            pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
        W, H = pix.width, pix.height
        m = 0.04
        r = pymupdf.IRect(int(max(0, x0 - m) * W), int(max(0, y0 - m) * H), int(min(1, x1 + m) * W), int(min(1, y1 + m) * H))
        crop = pymupdf.Pixmap(pix, W, H, r)
        sc = min(1.0, px / max(crop.width, crop.height))
        if sc < 1:
            crop = pymupdf.Pixmap(crop, int(crop.width * sc), int(crop.height * sc))
        dst.parent.mkdir(parents=True, exist_ok=True)
        crop.save(str(dst), jpg_quality=84) if hasattr(crop, "save") else None
        return out
    except Exception:  # noqa: BLE001 - keep the plain thumbnail
        return None
