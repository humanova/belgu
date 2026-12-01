"""Link-preview cards (1200×630 JPEG) for the inscription pages: name, siglum, region and date, the first runic line and
the page's lead image, one card per page and language under dist/img/og/<lang>/<slug>.jpg.

Cards are redrawn only when their content changes (hash in build/.cache/og_cards.json). They need PT Serif (macOS
ships it) and the Old Turkic font in src/fonts; where PT Serif is missing, existing cards are kept and pages without one
use the site's default card (assets/og.png).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:          # build run without site/requirements.txt: keep existing cards, draw none
    Image = ImageDraw = ImageFont = None

W, H = 1200, 630
BG, SUNK, INK, MUTED, LINE, RUNE = "#f3efe4", "#e8e2d3", "#23211d", "#5c574c", "#d3ccbb", "#16140f"
VERSION = "2"
SERIF = [Path("/System/Library/Fonts/Supplemental/PTSerif.ttc"), Path("/usr/share/fonts/truetype/paratype/PTSerif.ttc")]


def _fonts(src_fonts: Path):
    path = next((p for p in SERIF if p.exists()), None)
    if not path or ImageFont is None:
        return None
    faces = {}
    for i in range(4):
        try:
            f = ImageFont.truetype(str(path), 10, index=i)
        except OSError:
            break
        faces[f.getname()[1]] = i
    reg, bold = faces.get("Regular", 0), faces.get("Bold", 0)
    return lambda size, b=False: ImageFont.truetype(str(path), size, index=bold if b else reg), \
        lambda size: ImageFont.truetype(str(src_fonts / "NotoSansOldTurkic-Regular.ttf"), size)


def _wrap(d, text, font, width, max_lines):
    words, lines, cur = text.split(), [], ""
    for w in words:
        nxt = (cur + " " + w).strip()
        if d.textlength(nxt, font=font) <= width:
            cur = nxt
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while lines[-1] and d.textlength(lines[-1] + "…", font=font) > width:
            lines[-1] = lines[-1][:-1]
        lines[-1] = lines[-1].rstrip() + "…"
    return lines


def _runes(d, text, font, right, width, y, max_lines=2):
    """Old Turkic runs right to left: lay out words from the right edge, drawing each line's characters reversed."""
    # only the Old Turkic block (U+10C00–10C4F) is in the font: separators and other marks become spaces
    text = "".join(ch if 0x10C00 <= ord(ch) <= 0x10C4F else " " for ch in text)
    words, lines, cur = text.split(), [], []
    for w in words:
        if d.textlength(" ".join(cur + [w]), font=font) <= width:
            cur.append(w)
        else:
            if cur:
                lines.append(cur)
            cur = [w]
            if len(lines) == max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    for i, ws in enumerate(lines[:max_lines]):
        s = " ".join(ws)[::-1]
        d.text((right - d.textlength(s, font=font), y + i * int(font.size * 1.35)), s, font=font, fill=RUNE)


def draw(c, serif, oldturkic, dist: Path, out: Path):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([28, 28, W - 28, H - 28], outline=LINE, width=2)
    text_right = 1120
    if c.get("image") and (dist / c["image"]).exists():
        try:
            pic = Image.open(dist / c["image"]).convert("RGB")
            box = (700, 56, 1144, 574)
            d.rectangle(box, fill=SUNK)
            bw, bh = box[2] - box[0] - 24, box[3] - box[1] - 24
            k = min(bw / pic.width, bh / pic.height, 3.0)      # small drawings are enlarged, up to three times
            pic = pic.resize((max(1, round(pic.width * k)), max(1, round(pic.height * k))), Image.LANCZOS)
            im.paste(pic, (box[0] + (box[2] - box[0] - pic.width) // 2, box[1] + (box[3] - box[1] - pic.height) // 2))
            text_right = 660
        except OSError:
            pass
    x, width = 80, text_right - 80
    y = 74
    d.text((x, y), c["siglum"], font=serif(32), fill=MUTED)
    y += 56
    for size in (64, 56, 48, 42, 36):
        f = serif(size, True)
        lines = _wrap(d, c["name"], f, width, 3)
        if len(lines) <= 3 and not lines[-1].endswith("…") or size == 36:
            break
    for ln in lines:
        d.text((x, y), ln, font=f, fill=INK)
        y += int(size * 1.18)
    y += 12
    for ln in _wrap(d, c["sub"], serif(30), width, 2):
        d.text((x, y), ln, font=serif(30), fill=MUTED)
        y += 40
    if c.get("runes"):
        _runes(d, c["runes"], oldturkic(46), text_right, width, max(y + 24, 400))
    d.line([x, 528, text_right, 528], fill=LINE, width=2)
    d.text((x, 546), "Belgü · belgu.org", font=serif(28), fill=MUTED)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=84, optimize=True, progressive=True)


def make(cards: list[dict], dist: Path, src_fonts: Path, cache_file: Path) -> dict:
    """cards: dicts with key ('<lang>/<slug>'), siglum, name, sub, runes, image (dist-relative). Returns key → card path."""
    cache = json.loads(cache_file.read_text(encoding="utf-8")) if cache_file.exists() else {}
    fonts = _fonts(src_fonts)
    out, drawn = {}, 0
    for c in cards:
        rel = f"img/og/{c['key']}.jpg"
        h = hashlib.sha1((VERSION + json.dumps(c, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()[:16]
        if c.get("image") and (dist / c["image"]).exists():
            h += hashlib.sha1((dist / c["image"]).read_bytes()).hexdigest()[:8]
        if cache.get(rel) == h and (dist / rel).exists():
            out[c["key"]] = rel
        elif fonts:
            draw(c, *fonts, dist, dist / rel)
            cache[rel] = h
            out[c["key"]] = rel
            drawn += 1
        elif (dist / rel).exists():
            out[c["key"]] = rel          # no font here: keep the card made elsewhere
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(cache, sort_keys=True), encoding="utf-8")
    print(f"link-preview cards: {len(out)} ({drawn} drawn{'' if fonts else ', Pillow or PT Serif missing: none drawn'})")
    return out
