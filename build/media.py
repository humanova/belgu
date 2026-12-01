"""Images for the site: copies of the raw files plus thumbnails, all under site/dist/img/.

* bitig gallery images (mirror / Wayback) and the Digital Turfan Archive images -> copied with
  `cp -c` (APFS clone, no extra space), thumbnails made with macOS `sips`.
* Turkic Academy catalogue photos -> extracted from the catalogue PDFs (written permission) with
  PyMuPDF, only from the page range of a catalogue entry that is cross-linked to a bitig object.
Every output image is recorded in a manifest with its raw file (and PDF page) for traceability.
"""
from __future__ import annotations

import hashlib
import unicodedata
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import CACHE, DIST, ROOT, dump_json, guard, load_json

IMG = DIST / "img"
THUMB_PX = 520


SIPS = shutil.which("sips")             # macOS; elsewhere Pillow (if installed) measures and resizes


def _clone(src: Path, dst: Path):
    if dst.exists() and (not src.exists() or dst.stat().st_size == src.stat().st_size):
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    # keep the source's mtime, so thumbnails made from the copy stay valid on a fresh checkout
    r = subprocess.run(["cp", "-c", "-p", str(src), str(dst)], capture_output=True)
    if r.returncode != 0:
        shutil.copy2(src, dst)


def _resize(src: Path, dst: Path, px: int, quality: int):
    if SIPS:
        subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", str(quality), "-Z", str(px), str(src), "--out", str(dst)],
                       capture_output=True)
        return
    try:
        from PIL import Image
        with Image.open(src) as im:
            im = im.convert("RGB")
            im.thumbnail((px, px))
            im.save(dst, "JPEG", quality=quality)
    except Exception:  # noqa: BLE001 - no Pillow or unreadable image: callers fall back to the full image
        pass


def _thumb(src: Path, dst: Path):
    if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    _resize(src, dst, THUMB_PX, 78)


def _dkey(p: Path) -> str:
    """Cache key: path relative to dist/ plus size, so the cache stays valid in another checkout."""
    try:
        rel = p.relative_to(DIST)
    except ValueError:
        rel = p
    return f"{rel}|{p.stat().st_size}"


def _dims(paths):
    """{path: (w, h)} using one sips call per batch (Pillow without sips); cached by relative path and size."""
    cache = load_json(CACHE / "dims.json", {}) or {}
    todo = [p for p in paths if p.exists() and _dkey(p) not in cache]
    if todo and not SIPS:
        try:
            from PIL import Image
            for p in todo:
                with Image.open(p) as im:
                    cache[_dkey(p)] = im.size
        except ImportError:
            print(f"warning: {len(todo)} image sizes unknown (no sips, no Pillow)")
        todo = []
    for i in range(0, len(todo), 200):
        batch = todo[i:i + 200]
        out = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", *map(str, batch)], capture_output=True, text=True).stdout
        cur, w = None, None
        for line in out.splitlines():
            if not line.startswith(" "):
                cur = line.strip()
                continue
            m = re.match(r"\s+pixel(Width|Height):\s*(\d+)", line)
            if m and cur:
                if m.group(1) == "Width":
                    w = int(m.group(2))
                else:
                    cache[_dkey(Path(cur))] = (w, int(m.group(2)))
    dump_json(CACHE / "dims.json", cache)
    return {p: tuple(cache.get(_dkey(p), (0, 0))) for p in paths if p.exists()}


def prepare_bitig(objects: dict):
    """Copy every resolved gallery file; fill g['img'] = {full, thumb, w, h, tw, th} (paths relative to dist/)."""
    jobs = []
    for o in objects.values():
        for tab, gal in o["galleries"].items():
            for g in gal:
                f = g.get("file")
                if not f:
                    continue
                src = ROOT / f["raw_path"]
                guard(src)
                if f.get("external"):
                    name = re.sub(r"[^A-Za-z0-9._-]", "_", g["key"].rsplit("/", 1)[-1])
                    rel = f"img/bbaw/{name}"
                else:
                    rel = "img/bitig" + g["key"]
                trel = "img/thumb/" + rel[4:].rsplit(".", 1)[0] + ".jpg"
                g["img"] = {"full": rel, "thumb": trel}
                jobs.append((src, DIST / rel, DIST / trel))
    seen = set()
    uniq = [j for j in jobs if not (j[1] in seen or seen.add(j[1]))]
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda j: _clone(j[0], j[1]), uniq))
        list(ex.map(lambda j: _thumb(j[1], j[2]), uniq))
    dims = _dims([j[1] for j in uniq] + [j[2] for j in uniq])
    for o in objects.values():
        for gal in o["galleries"].values():
            for g in gal:
                if "img" in g:
                    full, th = DIST / g["img"]["full"], DIST / g["img"]["thumb"]
                    g["img"]["w"], g["img"]["h"] = dims.get(full, (0, 0))
                    g["img"]["tw"], g["img"]["th"] = dims.get(th, (0, 0))
                    if not th.exists():          # sips failed: fall back to the full image
                        g["img"]["thumb"] = g["img"]["full"]
                        g["img"]["tw"], g["img"]["th"] = g["img"]["w"], g["img"]["h"]
    return len(uniq)


TA_CACHE = "ta_photos_v2.json"
# a catalogue page that belongs to an entry carries the running header (page no. + "TÜRK BİTİG YAZITLARI KATALOGU" or the
# volume line "I. CİLT. …" / "II. MERKEZİ ASYA …"); back matter (naming table, maps, bibliography, index, colophon) and the
# plates appendix do not
_HDR = re.compile(r"KATALOGU|(?:^|\n)\s*[IІ]{1,3}\.\s+[A-ZÇĞİÖŞÜ]")
_BACK = re.compile(r"Adlandırılması|ADLANDIRILMASI|Haritası|Harita\b|HARİTA|Kaynakça|KAYNAKÇA|Dizin\b|DİZİN|İçindekiler|İÇİNDEKİLER|Teknik Editör")
_NAME_DROP = re.compile(r"\b(yazitlari|yazitlar|yazitlarinin|yazitinin|yaziti|yazit|bitigtasi|bitigtaslari|bitig|tasi|ve|el yazmasi|seramik)\b")


def _norm_name(s):
    s = unicodedata.normalize("NFKD", (s or "").replace("İ", "I").replace("ı", "i"))
    s = "".join(c for c in s if not unicodedata.combining(c)).casefold()
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = _NAME_DROP.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def _split_credit(caption):
    """'Karatöbe Yazıtı (E. Smagulov)' -> ('Karatöbe Yazıtı', 'E. Smagulov'); a parenthesis without initials, a comma or a
    year is part of the name ('Hüis Tolgoy I (Niri Kağan) Bitigtaşı')."""
    m = re.search(r"\(([^()]*)\)\s*$", caption)
    if m and re.search(r"[A-ZÇŞÖÜ]\.|,|\d{4}", m.group(1)):
        return caption[:m.start()].strip(), m.group(1).strip()
    return caption.strip(), None


def entry_end(doc, start, nxt):
    """First page after `start` that is no longer part of the entry (next entry, back matter, plates, section title)."""
    for p in range(start + 1, nxt):
        head = doc[p].get_text()[:300]
        if not _HDR.search(head) or _BACK.search(head):
            return p
    return nxt


def _save_image(doc, xref, tb, pno, raw, extra=None):
    import pymupdf
    pix = pymupdf.Pixmap(doc, xref)
    if pix.n - pix.alpha >= 4:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    if pix.alpha:
        pix = pymupdf.Pixmap(pix, 0)
    rel = f"img/ta/{tb}/p{pno}_x{xref}.jpg"
    dst = DIST / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.exists():
        pix.save(str(dst), jpg_quality=86)
    trel = f"img/thumb/ta/{tb}/p{pno}_x{xref}.jpg"
    _thumb(dst, DIST / trel)
    return {"full": rel, "thumb": trel, "w": pix.width, "h": pix.height, "raw_path": raw, "pdf_page_index": pno, "xref": xref,
            "sha1": hashlib.sha1(dst.read_bytes()).hexdigest()[:12], **(extra or {})}


def _plates(doc, first, names, freq):
    """Plates appendix: photos of many inscriptions at the end of a volume, each captioned on the page.
    Returns ([(wid, pno, xref, caption, credit)], [review rows])."""
    assigned, review = [], []
    for pno in range(first, doc.page_count):
        page = doc[pno]
        head = page.get_text()[:300]
        if _HDR.search(head) or "Teknik Editör" in head:
            continue
        imgs = [im for im in page.get_image_info(xrefs=True) if im.get("xref") and im["width"] >= 260 and im["height"] >= 200
                and freq.get(im["xref"], 0) <= 3]
        if not imgs:
            continue
        blocks, lines = [], []                       # caption lines; side-by-side captions share a block
        for bi, b in enumerate(page.get_text("dict")["blocks"]):
            if b.get("type") != 0:
                continue
            txt = re.sub(r"\s+", " ", " ".join(sp["text"] for ln in b["lines"] for sp in ln["spans"])).strip()
            if txt:
                blocks.append((b["bbox"], txt))
            for ln in b["lines"]:
                for sp in ln["spans"]:
                    if sp["text"].strip():
                        lines.append((sp["bbox"], sp["text"].strip()))
        for im in imgs:
            x0, y0, x1, y1 = im["bbox"]
            below = sorted((bb[1] - y1, bb, txt) for bb, txt in lines if bb[1] >= y1 - 6 and min(x1, bb[2]) - max(x0, bb[0]) > 0)
            if below:
                _, bb, cap = below[0]
                for _, nb, ntxt in below[1:]:               # a caption wrapped onto the next line, under the same picture
                    if 0 <= nb[1] - bb[3] < 6:
                        cap, bb = f"{cap} {ntxt}", nb
                    else:
                        break
                cap = re.sub(r"\s+", " ", cap)
            elif blocks:
                cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                cap = min(blocks, key=lambda b: ((b[0][0] + b[0][2]) / 2 - cx) ** 2 + ((b[0][1] + b[0][3]) / 2 - cy) ** 2)[1]
            else:
                cap = ""
            name, credit = _split_credit(cap)
            key = _norm_name(name)
            hits = sorted({wid for n, wid in names if n == key})
            if len(hits) == 1:
                assigned.append((hits[0], pno, im["xref"], cap, credit))
            else:
                import difflib
                best = max(names, key=lambda nw: difflib.SequenceMatcher(None, nw[0], key).ratio(), default=None)
                review.append({"pdf_page_index": pno, "xref": im["xref"], "caption": cap, "normalized": key,
                               "candidates": hits or ([best[1].rsplit(":", 1)[-1]] if best else []),
                               "why": "several entries share the name" if hits else "no catalogue name matches exactly"})
    return assigned, review


def extract_catalogue_photos(con, work_ids: set[str]):
    """Extract embedded images from the catalogue PDF pages of the given catalogue works.

    Each entry is bounded by its own pages (up to the next entry, back matter, a section title page or the plates appendix).
    Photos in a volume's plates appendix are assigned to their inscription by the caption under them; uncertain captions go
    to the review list (cache key "_plates_review"), not onto a page.
    Returns {work_id: [ {full, thumb, w, h, tw, th, raw_path, pdf_page_index, xref, sha1[, plate, caption, credit]} ]}.
    """
    import json

    import pymupdf

    cache_file = CACHE / TA_CACHE
    cache = load_json(cache_file, {}) or {}
    rows = con.execute("select work_id, raw_path, title, alt_names, metadata from works where work_id like 'turkicacademy:katalog:%'").fetchall()
    by_pdf = {}
    for wid, raw, title, alt, md in rows:
        m = json.loads(md or "{}")
        if m.get("pdf_page_index") is None:
            continue
        nm = [title, m.get("heading")] + [a for a in re.split(r"[;,/]", alt or "") if a.strip()]
        by_pdf.setdefault(raw, []).append((m["pdf_page_index"], wid, [x for x in nm if x]))
    out = {}
    for raw, entries in by_pdf.items():
        entries.sort()
        wanted = [(i, e) for i, e in enumerate(entries) if e[1] in work_ids]
        if not wanted:
            continue
        if all(e[1] in cache for _, e in wanted):
            for _, e in wanted:
                out[e[1]] = cache[e[1]]
            continue
        guard(raw)
        doc = pymupdf.open(ROOT / raw)
        freq = {}                       # xrefs used on many pages = decoration
        for pno in range(doc.page_count):
            for im in doc[pno].get_images(full=True):
                freq[im[0]] = freq.get(im[0], 0) + 1
        spans = {}
        for i, (start, wid, _) in enumerate(entries):
            nxt = entries[i + 1][0] if i + 1 < len(entries) else doc.page_count
            spans[wid] = (start, max(entry_end(doc, start, nxt), start + 1))
        for i, (start, wid, _) in wanted:
            s0, end = spans[wid]
            items, seen = [], set()
            tb = wid.rsplit(":", 1)[-1]
            for pno in range(s0, min(end, doc.page_count)):
                for im in doc[pno].get_images(full=True):
                    xref, w, h = im[0], im[2], im[3]
                    if xref in seen or freq.get(xref, 0) > 3 or w < 260 or h < 200:
                        continue
                    seen.add(xref)
                    try:
                        items.append(_save_image(doc, xref, tb, pno, raw, {"span": [s0, end - 1]}))
                    except Exception:  # noqa: BLE001 - unusual colourspaces: skip, recorded as missing
                        continue
            out[wid] = items
        # plates appendix after the last entry
        last_end = spans[entries[-1][1]][1]
        names = [(_norm_name(n), wid) for _, wid, nm in entries for n in nm]
        names = [(n, w) for n, w in names if n]
        assigned, review = _plates(doc, last_end, names, freq)
        for wid, pno, xref, cap, credit in assigned:
            if wid not in out:
                continue
            tb = wid.rsplit(":", 1)[-1]
            try:
                it = _save_image(doc, xref, tb, pno, raw, {"plate": True, "caption": cap, "credit": credit})
            except Exception:  # noqa: BLE001
                continue
            dup = any(x["sha1"] == it["sha1"] or (abs(x["w"] - it["w"]) <= 4 and abs(x["h"] - it["h"]) <= 4) for x in out[wid])
            if not dup:                    # plates often repeat a photo already printed in the entry itself
                out[wid].append(it)
        for r in review:
            r["raw_path"] = raw
        cache.setdefault("_plates_review", {})[raw] = review
        for _, e in wanted:
            items = out[e[1]]
            dims = _dims([DIST / it["thumb"] for it in items])
            for it in items:
                it["tw"], it["th"] = dims.get(DIST / it["thumb"], (0, 0))
            cache[e[1]] = items
        doc.close()
        dump_json(cache_file, cache)
    out["_plates_review"] = [r for v in (cache.get("_plates_review") or {}).values() for r in v]
    return out



# ------------------------------------------------------------------ Uppsala runiform figures
RU_DIR = Path(__file__).resolve().parent / "vendor" / "runiform"
RU_FULL_PX = 1400


def ru_credit(title):
    """'File:Radloff1896LXXIXe.png' -> 'Radloff 1896, LXXIXe'; 'File:Begre 3D.png' -> '3D model'."""
    stem = title.split(":", 1)[-1].rsplit(".", 1)[0]
    if stem.endswith(" 3D"):
        return "3D model"
    m = re.match(r"^(.+?)(\d{4})([a-z](?=\d))?(.*)$", stem)
    if not m:
        return stem
    auth = re.sub(r"(?<=[a-zа-яёı'])(?=[A-ZА-ЯЁ])", " & ", m.group(1))
    rest = m.group(4)
    rest = re.sub(r"^Abb(\d)", r"Abb. \1", rest)
    rest = re.sub(r"(?<=\w)Tamga$", " (tamga)", rest)
    return f"{auth} {m.group(2)}{m.group(3) or ''}" + (f", {rest}" if rest else "")


def runiform_photos(no_media=False):
    """Figures from the Uppsala wiki pages (fetched by fetch_runiform.py into build/vendor/runiform/).
    Returns {work_id: [ {full, thumb, w, h, tw, th, title, credit, file_page, page_url, original_url, raw_path, sha256} ]}."""
    man = load_json(RU_DIR / "manifest.json", None)
    if not man:
        return {}
    out, jobs = {}, []
    for wid, rows in man["works"].items():
        items = []
        for x in rows:
            src = RU_DIR / "files" / x["file"]
            stem = x["file"].rsplit(".", 1)[0]
            full, thumb = f"img/runiform/{stem}.jpg", f"img/thumb/runiform/{stem}.jpg"
            if not src.exists() and not (DIST / full).exists():
                continue
            jobs.append((src, DIST / full, DIST / thumb))
            items.append({"full": full, "thumb": thumb, "w": 0, "h": 0, "title": x["title"].split(":", 1)[1],
                          "credit": ru_credit(x["title"]), "file_page": x["file_page"], "page_url": x["page_url"],
                          "original_url": x["original_url"], "raw_path": f"site/build/vendor/runiform/files/{x['file']}",
                          "sha256": x["sha256"]})
        out[wid] = items

    def conv(j):
        src, full, thumb = j
        if src.exists() and not (full.exists() and full.stat().st_mtime >= src.stat().st_mtime):
            full.parent.mkdir(parents=True, exist_ok=True)
            _resize(src, full, RU_FULL_PX, 84)
        if full.exists():
            _thumb(full, thumb)
    if not no_media:
        with ThreadPoolExecutor(6) as ex:
            list(ex.map(conv, jobs))
    paths = [DIST / it[k] for items in out.values() for it in items for k in ("full", "thumb")]
    dims = _dims(paths)
    for items in out.values():
        for it in items:
            it["w"], it["h"] = dims.get(DIST / it["full"], (0, 0))
            it["tw"], it["th"] = dims.get(DIST / it["thumb"], (0, 0))
            if not (DIST / it["thumb"]).exists():
                it["thumb"] = it["full"]
        items[:] = [it for it in items if (DIST / it["full"]).exists()]
    return out
