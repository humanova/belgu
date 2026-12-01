"""Model review of the open decision lists in site/MISSING.md, and helpers for the build to apply the decisions.

Sections decided (ids as the build identifies the items):
  plates             "Catalogue plates to review": a plates-appendix photo -> catalogue entry TB-n or "none".
                     id "<volume>/p<pdf_page_index>/x<xref>" (+ raw_path, pdf_page_index, xref)
  name_links         "Name-only links (for review)": bitig object -> catalogue entry, "confirm" or "reject".
                     id "oid <oid> -> TB-n" (+ oid, work_id)
  altai_frankfurt    "Gorno-Altai catalogue (Frankfurt) not matched": A-number -> register find id (RF-...) or "none".
  bl_manuscripts     "Runic manuscripts in the British Library not in the edition": shelf mark -> "oid <n>" or "none".
  catalogue_images   "Catalogue image checks": each image of a flagged entry -> "keep" or "drop".

Output: site/build/vendor/reviews/decisions.json (one entry per item: section, item_id, decision, confidence, reason,
model, date) and site/build/vendor/reviews/responses.jsonl (usage per request).

Run (from the repo root; needs ANTHROPIC_API_KEY):
  uv run --with anthropic python site/build/review_items.py estimate     # token count + cost estimate, no generation
  uv run --with anthropic python site/build/review_items.py run [section ...]
The build only imports the helpers at the bottom (no anthropic import at module level).
"""
from __future__ import annotations

import base64
import csv
import html
import json
import re
import sqlite3
import sys
import time
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = HERE.parent
from common import ROOT  # noqa: E402  (the corpus checkout or an unpacked build bundle)
CACHE = HERE / ".cache"
OUT_DIR = HERE / "vendor" / "reviews"
DECISIONS = OUT_DIR / "decisions.json"
RESPONSES = OUT_DIR / "responses.jsonl"
MODEL = "claude-opus-5-5"
PRICE = {"in": 4.0, "out": 20.0, "cache_read": 0.4, "cache_write": 5.0}      # $ per million tokens
FORBIDDEN = ("hts-log.txt", "hts-cache")
CONF_RANK = {"high": 3, "medium": 2, "low": 1}


# =============================================================================== data gathering (read-only)
def _db():
    return sqlite3.connect(f"file:{ROOT / 'corpus' / 'corpus.sqlite'}?mode=ro", uri=True)


def _guard(p):
    if any(f in str(p) for f in FORBIDDEN):
        raise RuntimeError(f"refusing to read {p}")


def _clip(s, n):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def _strip_html(h):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h or ""))).strip()


def catalogue(con):
    """{TB-n: entry} for every Turkic Academy catalogue entry."""
    out = {}
    for wid, title, alt, raw, md in con.execute(
            "select work_id, title, alt_names, raw_path, metadata from works where work_id like 'turkicacademy:katalog:%'"):
        m = json.loads(md or "{}")
        sh = m.get("sheet") or {}
        tb = wid.rsplit(":", 1)[-1]
        out[tb] = {"tb": tb, "work_id": wid, "vol": m.get("volume"), "raw": raw, "title": title, "alt": alt if alt not in (None, "–") else "",
                   "local": sh.get("Yazıtın yerel katalog numarası") or sh.get("Yazıtın katalog numarası") or "",
                   "abbr": sh.get("Yazıtın kısaltması") or "", "found": sh.get("Yazıtın ilk bulunduğu yerin adı") or "",
                   "now": sh.get("Yazıtın bugünkü yeri ve adresi") or "", "date": sh.get("Yazıtın dikildiği tarih") or "",
                   "material": sh.get("Yazıtın materyali") or "", "size": sh.get("Yazıtın ölçütleri") or "",
                   "lines": sh.get("Yazıtın satır sayısı") or "", "kind": sh.get("Yazıtın türü") or "",
                   "content": sh.get("Yazıtın kısa içeriği") or "", "found_when": sh.get("Yazıtın bulunma tarihi") or "",
                   "finder": sh.get("Yazıtı bulan kişi") or "", "page": m.get("pdf_page_index")}
    return dict(sorted(out.items(), key=lambda kv: int(kv[0].split("-")[1])))


_BROAD = re.compile(r"Federasyonu|Cumhuriyeti|^Moğolistan$|^Kazakistan$|^Kırgızistan$|^Çin$|\bİli\b|Aymağı|Özerk Bölgesi", re.I)


def catalogue_listing(cat):
    rows, vol = [], None
    for e in cat.values():
        if e["vol"] != vol:
            vol = e["vol"]
            rows.append(f"[volume {vol}]")
        bits = [f"{e['tb']} {re.sub(r' (Bitigtaşı|Yazıtı|Yazıtları|Bitigtaşları)$', '', e['title'] or '')}"]
        if e["alt"]:
            bits.append("aka " + _clip(e["alt"], 60))
        if e["local"] and e["local"] not in ("–", "-"):
            bits.append(_clip(e["local"], 20))
        rows.append(" | ".join(bits))
    return "\n".join(rows)


def tb_lines(con, wid, n=3):
    rows = con.execute("select edition, transliteration, transcription from records where work_id=? and unit_type='inscription_line' "
                       "order by seq", (wid,)).fetchall()
    eds = []
    for ed, tl, tc in rows:
        if ed not in eds:
            eds.append(ed)
    first = [r for r in rows if r[0] == eds[0]] if eds else []
    return len(first), [_clip(r[2] or r[1], 90) for r in first[:n] if (r[2] or r[1])]


def bitig_lines(con, oid, n=3):
    rows = con.execute("select transcription, original_script from records where work_id=? and source_id='bitig' and "
                       "unit_type='inscription_line' order by seq", (f"bitig:oid{oid}",)).fetchall()
    return len(rows), [_clip(r[0], 90) for r in rows[:n] if r[0]]


def missing_md_list(section):
    md = (SITE / "MISSING.md").read_text(encoding="utf-8")
    m = re.search(rf"^## {re.escape(section)}\n(.*?)(?=^## |\Z)", md, re.S | re.M)
    return [ln[2:].strip() for ln in (m.group(1) if m else "").splitlines() if ln.startswith("- ")]


# ------------------------------------------------------------------ section items
def _jpeg(pix, maxdim):
    import pymupdf
    if pix.alpha:
        pix = pymupdf.Pixmap(pix, 0)
    if pix.colorspace is None or pix.colorspace.name not in (pymupdf.csRGB.name, pymupdf.csGRAY.name):
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)   # CMYK, DeviceN, ...
    k = min(1.0, maxdim / max(pix.width, pix.height))
    if k < 1:
        pix = pymupdf.Pixmap(pix, int(pix.width * k), int(pix.height * k), None)
    return pix.tobytes("jpeg", jpg_quality=80)


def plate_items(con, cat):
    """The 38 plates-appendix photos from the build's cache, each with its image (downscaled) and page text."""
    import pymupdf
    cache = json.loads((CACHE / "ta_photos_v2.json").read_text(encoding="utf-8"))
    vol_of = {e["raw"]: e["vol"] for e in cat.values()}
    items = []
    for raw, rows in (cache.get("_plates_review") or {}).items():
        _guard(raw)
        doc = pymupdf.open(ROOT / raw)
        for r in rows:
            pno, xref = r["pdf_page_index"], r["xref"]
            page_txt = _clip(doc[pno].get_text(), 700)
            jpg = _jpeg(pymupdf.Pixmap(doc, xref), 800)
            items.append({"item_id": f"{vol_of.get(raw, '?')}/p{pno}/x{xref}", "raw_path": raw, "pdf_page_index": pno, "xref": xref,
                          "volume": vol_of.get(raw), "caption": r["caption"], "candidates_by_build": r.get("candidates") or [],
                          "page_text": page_txt, "jpeg": jpg})
        doc.close()
    return items


def _stem(s):
    s = unicodedata.normalize("NFKD", (s or "").replace("İ", "I").replace("ı", "i").casefold())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return [w for w in re.findall(r"[a-z]+", s) if len(w) >= 4 and w not in {"yaziti", "yazitlari", "bitigtasi", "bitigtaslari"}]


def siblings(cat, tb, n=8):
    """Other catalogue entries sharing the first significant name word (other stones / numbers at one site)."""
    key = (_stem(cat[tb]["title"]) or [""])[0]
    return [f"{e['tb']} {e['title']}" for e in cat.values() if e["tb"] != tb and key and key in _stem(e["title"] + " " + e["alt"])][:n]


def name_link_items(con, cat):
    links = json.loads((SITE / "derived" / "crosslinks.json").read_text(encoding="utf-8"))
    objs = json.loads((CACHE / "bitig_objects.json").read_text(encoding="utf-8"))["objects"]
    claimed = defaultdict(list)
    for oid, ls in links.items():
        for l in ls:
            claimed[l["work_id"]].append(f"oid {oid} ({l['method']})")
    listed = set()
    for ln in missing_md_list("Name-only links (for review)"):
        m = re.match(r"oid (\d+) → (TB-\d+)", ln)
        if m:
            listed.add((m.group(1), m.group(2)))
    items = []
    for oid, ls in links.items():
        for l in ls:
            tb = l["work_id"].rsplit(":", 1)[-1]
            if l["method"] != "name" or (oid, tb) not in listed:
                continue
            o, e = objs[oid], cat.get(tb)
            nb, bl = bitig_lines(con, oid)
            nt, tl = tb_lines(con, l["work_id"])
            dfn = (o["definition"].get("en") or o["definition"].get("ru") or o["definition"].get("kk") or {}).get("html", "")
            items.append({"item_id": f"oid {oid} -> {tb}", "oid": int(oid), "work_id": l["work_id"], "text": "\n".join([
                f"### item_id: oid {oid} -> {tb}   (matcher evidence: {l['evidence']}, score {l['score']})",
                f"BITIG oid {oid} (section {o['section']}): names en='{o['names'].get('en', '')}', ru='{o['names'].get('ru', '')}'; date: {(o.get('dates') or {}).get('en', '')}; {nb} lines in corpus"
                + (f"; first lines: {' / '.join(bl)}" if bl else ""),
                f"  description: {_clip(_strip_html(dfn), 450)}",
                f"  all links of this object: {', '.join(x['work_id'].rsplit(':', 1)[-1] + ' (' + x['method'] + ')' for x in ls)}",
                f"CATALOGUE {tb} [{e['vol']}]: {e['title']}; other names: {e['alt'] or '–'}; local no: {e['local'] or '–'}; "
                f"found: {_clip(e['found'], 160)}; kept: {_clip(e['now'], 60)}; date: {_clip(e['date'], 60)}; found in: {_clip(e['found_when'], 40)} "
                f"by {_clip(e['finder'], 60)}; material: {_clip(e['material'], 80)}; size: {_clip(e['size'], 80)}; line count: {_clip(e['lines'], 40)}; "
                f"{nt} lines in corpus" + (f"; first lines: {' / '.join(tl)}" if tl else ""),
                f"  content: {_clip(e['content'], 160)}",
                f"  objects linked to {tb}: {', '.join(claimed[l['work_id']])}",
                f"  other catalogue entries with this name: {'; '.join(siblings(cat, tb)) or '–'}"])})
    return items


def _register():
    with open(ROOT / "corpus" / "curation" / "runic_finds_register.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def altai_items(con, cat):
    fr = json.loads((HERE / "sources" / "altai_frankfurt.json").read_text(encoding="utf-8"))["items"]
    by_a = {it["a_no"]: it for it in fr}
    unmatched = [ln.split(" ", 1)[0] for ln in missing_md_list("Gorno-Altai catalogue (Frankfurt) not matched")]
    objs = json.loads((CACHE / "bitig_objects.json").read_text(encoding="utf-8"))["objects"]
    rows = [r for r in _register() if r["region"] == "Altai (Russia)"]
    cands = []
    for r in rows:
        oids = re.findall(r"bitig:oid(\d+)", r["corpus_ids"])
        tbs = list(dict.fromkeys(re.findall(r"\bTB-\d+\b", r["corpus_ids"])))
        bn = "; ".join(f"bitig oid {o}: {objs[o]['names'].get('en', '')} / {objs[o]['names'].get('ru', '')}" for o in oids if o in objs)
        tbn = "; ".join(f"{t}: {cat[t]['title']}" + (f" (other: {_clip(cat[t]['alt'], 60)})" if cat[t]['alt'] else "")
                        + (f" local no {cat[t]['local']}" if cat[t]["local"] not in ("", "–") else "") for t in tbs if t in cat)
        cands.append(" | ".join(x for x in [
            f"{r['find_id']}: {r['name']}", f"other: {r['other_names']}" if r["other_names"] else "",
            "; ".join(f"{t} local no {cat[t]['local']}" for t in tbs if t in cat and cat[t]["local"] not in ("", "–")),
            "; ".join(f"bitig oid {o}: {objs[o]['names'].get('en', '')}" for o in oids if o in objs),
            f"site: {_clip(r['site'], 60)}", f"object: {r['object_type']}" if r["object_type"] else "",
            f"possibly same as: {r['possible_same_as']}" if r["possible_same_as"] else ""] if x))
    matched = []
    for it in fr:
        if it["a_no"] not in unmatched and not it.get("error"):
            matched.append(f"{it['a_no']} {it.get('name')}")
    items = []
    for a in unmatched:
        it = by_a.get(a)
        if not it:
            continue
        items.append({"item_id": a, "text": "### item_id: " + a + "\n" + json.dumps(
            {k: it.get(k) for k in ("a_no", "name", "alt_names", "location_text", "district", "lat", "lon", "coord_precision", "found",
                                    "current_location", "object", "lines", "date_text", "other_ids", "notes")}, ensure_ascii=False)})
    ctx = ("Altai (Russia) finds in the register (find_id: name | other names | linked catalogue entries | linked bitig objects | site …):\n"
           + "\n".join(cands)
           + "\n\nFrankfurt A-numbers that the build already matched by name to some find (each A-number describes one object, "
             "so these are probably taken): " + ", ".join(matched))
    return items, ctx


def bl_items(con, cat):
    d = json.loads((HERE / "sources" / "manuscripts_3d_commons.json").read_text(encoding="utf-8"))
    objs = json.loads((CACHE / "bitig_objects.json").read_text(encoding="utf-8"))["objects"]
    want = {ln.split(" — ", 1)[0] for ln in missing_md_list("Runic manuscripts in the British Library not in the edition")}
    items, ctx = [], []
    for m in d["manuscripts"]:
        if m["shelfmark"].startswith("Or."):
            if m["shelfmark"] in want:
                items.append({"item_id": m["shelfmark"], "text": "### item_id: " + m["shelfmark"] + "\n" + json.dumps(
                    {k: m.get(k) for k in ("shelfmark", "title", "find_place", "description")}
                    | {"notes": _clip(m.get("notes"), 300)}, ensure_ascii=False)})
            else:
                ctx.append(f"{m['shelfmark']} ({m.get('title')}, {m.get('find_place')}): {_clip(m.get('notes'), 160)}")
    turfan = []
    for oid, o in objs.items():
        if o["section"] == "Turfan":
            dfn = _strip_html((o["definition"].get("en") or {}).get("html", ""))
            turfan.append(f"oid {oid}: {o['names'].get('en', '')} — {_clip(dfn, 260)}")
    return items, ("British Library runic manuscripts already linked (for comparison):\n" + "\n".join(ctx)
                   + "\n\nbitig objects of the Turfan / East Turkestan section (manuscripts):\n" + "\n".join(turfan))


def catalogue_image_items(con, cat):
    import pymupdf
    cache = json.loads((CACHE / "ta_photos_v2.json").read_text(encoding="utf-8"))
    flagged = [re.match(r"(TB-\d+):", ln).group(1) for ln in missing_md_list("Catalogue image checks") if re.match(r"TB-\d+:", ln)]
    items, ctx = [], []
    for tb in flagged:
        e = cat[tb]
        its = cache.get(e["work_id"]) or []
        ctx.append(f"{tb}: {e['title']} (other: {e['alt'] or '–'}); found: {_clip(e['found'], 120)}; material: {_clip(e['material'], 80)}; "
                   f"size: {_clip(e['size'], 120)}; lines: {_clip(e['lines'], 80)}; kind: {e['kind']}; {len(its)} images from PDF pages "
                   f"{its[0]['span'] if its else ''}")
        for it in its:
            p = SITE / "dist" / it["full"]
            if not p.exists():
                continue
            jpg = _jpeg(pymupdf.Pixmap(str(p)), 512)
            items.append({"item_id": it["full"], "tb": tb, "pdf_page_index": it["pdf_page_index"], "xref": it["xref"],
                          "jpeg": jpg})
    return items, "\n".join(ctx)


# =============================================================================== prompts
GENERAL = """You are reviewing open curation decisions for "Belgü", a static scholarly site of Old Turkic runic inscriptions.
It merges several sources: bitig.kz objects ("oid N", sections Orhon, Yenisei, Altai, Talas, Kazakstan, Fergana, Turfan), the
Turkic Academy "Türk Bitig Yazıtları Katalogu" (five volumes; entries TB-1 … TB-n, Turkish), the Uppsala runiform database, a
register of runic finds (find ids RF-…), and external catalogues. Automatic matching left some items undecided; you decide them.

Rules:
- Decide only from the data given (names in Turkish, English, Russian, Kazakh and Mongolian transliterations differ: Hüis/Khuis,
  Kalbak-Taş/Jalbak-Tash/Kalbak-Tash, Biçiktu Boom/Bichiktu-Boom, Mendür-Sokkon/Mondur-Sokkon, Ş/Sh, Ç/Ch, Ğ/G, h/kh). Roman
  numerals distinguish different inscriptions at one site and must agree unless the data shows two numbering systems.
- confidence "high" only when the evidence leaves no reasonable doubt (an unambiguous name + place match, or a shared catalogue
  number); "medium" when it is the most likely answer but something is missing or slightly inconsistent; "low" when guessing.
  These decisions are applied automatically at "high" only, so do not inflate.
- reason: one short sentence (at most 25 words) naming the decisive evidence.
- Return exactly one decision per item, using the item_id exactly as given.

The full list of Turkic Academy catalogue entries, by volume (TB number + name, without "Bitigtaşı/Yazıtı" | aka other names | local catalogue no.):
"""


TASKS = {
    "plates": """TASK: catalogue plates. Each item is a photo from the plates appendix (colour plates at the end) of a catalogue volume,
with the caption printed under it and the page's text. The plates appendix of one volume may also show monuments catalogued in
another volume (e.g. volume i-cilt-ii-bolum's plates include monuments from i-cilt-i-bolum). Decide which single catalogue entry
the photo shows: decision = "TB-n", or "none" if it shows no catalogued inscription or a group that cannot be reduced to one entry.
The "candidates_by_build" came from a crude string similarity and are often wrong; match against the full list above (names, other
names, places, objects). Use the image to confirm (e.g. a coin, a vessel, a stele, a manuscript). If the caption names two
inscriptions shown together (e.g. "I-II", "I ve II") choose "none" unless the image clearly shows only one; mention both in the reason.
""",
    "name_links": """TASK: name-only links. Each item is a bitig object that the automatic matcher linked to a catalogue entry only because
their names are similar. Decide whether the catalogue entry describes the same monument (or one stone of the same memorial complex
that the bitig object covers as a whole): decision = "confirm" or "reject". Compare place, discoverer and year, object, size, line
count, date and the first lines of text (readings in different editions differ in spelling but share words). Watch for different
numbering systems at one site (e.g. Kalbak-Tash, Bichiktu-Boom, Mendur-Sokkon numbers in bitig vs. the catalogue) and for a
complex vs. a single stele. A catalogue entry linked to two bitig objects, or two catalogue entries linked to one object, needs a
reason to be accepted.
""",
    "altai_frankfurt": """TASK: Gorno-Altai (Frankfurt) A-numbers. "Runic Monuments of Gorno-Altai" (Tybykova & Nevskaya, Univ. Frankfurt)
numbers each Altai inscription A-1 … A-90; the DTS numbering "А n" and the Turkic Academy catalogue's other names / local numbers
("A 4", "A 102") use the same numbers. Each item is an A-number whose name matched no find exactly. Decide which Altai find in the
register it is: decision = the register find_id (e.g. "RF-TB-390"), or "none" if no listed find is this object. A matching "A n"
in a find's other names / local number is decisive. One A-number goes to one find; avoid finds already taken by another A-number
unless the data shows the build's earlier match is the wrong one (then say so in the reason).
""",
    "bl_manuscripts": """TASK: British Library runic manuscripts. Each item is a British Library (Stein collection, Or.8212) runic
manuscript piece that is not yet linked to a find of the edition. Decide which bitig object it belongs to (several pieces of one
manuscript group are presented as one bitig object): decision = "oid N", or "none" if no listed object covers it.
""",
    "catalogue_images": """TASK: catalogue image check. These catalogue entries have unusually many images extracted from their own
catalogue pages. Each image is labelled with its item_id. Decide for each whether it belongs in the entry's image gallery:
decision = "keep" if it shows this inscription or monument (photo, drawing, copy, estampage, detail, a face of the stone, the
find site or the monument complex), "drop" if it is something else (a map, a decorative graphic, a portrait, a book page or
table, an unrelated object or another inscription). Most images will be legitimate faces/details of multi-stone monuments.
""",
}

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["decisions"], "properties": {"decisions": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["item_id", "decision", "confidence", "reason"],
    "properties": {"item_id": {"type": "string"}, "decision": {"type": "string"},
                   "confidence": {"type": "string", "enum": ["high", "medium", "low"]}, "reason": {"type": "string"}}}}}}


def _img(jpg):
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.standard_b64encode(jpg).decode()}}


def build_requests(sections=None):
    con = _db()
    cat = catalogue(con)
    general, listing_head = GENERAL.split("\nThe full list of Turkic Academy", 1)
    system_full = [{"type": "text", "text": GENERAL + catalogue_listing(cat), "cache_control": {"type": "ephemeral"}}]
    system_short = [{"type": "text", "text": general}]
    reqs = []        # (name, section, effort, items, content, system)

    def want(s):
        return not sections or s in sections

    if want("plates"):
        items = plate_items(con, cat)
        groups = [[it for it in items if it["volume"] in ("i-cilt-i-bolum", "i-cilt-ii-bolum")],
                  [it for it in items if it["volume"] not in ("i-cilt-i-bolum", "i-cilt-ii-bolum")]]
        for gi, g in enumerate(groups):
            content = [{"type": "text", "text": TASKS["plates"]}]
            for it in g:
                content.append({"type": "text", "text": f"### item_id: {it['item_id']}\ncaption: “{it['caption']}”; "
                                                         f"candidates_by_build: {it['candidates_by_build']}\npage text: {it['page_text']}"})
                content.append(_img(it["jpeg"]))
            reqs.append((f"plates-{gi + 1}", "plates", "medium", g, content, system_full))
    if want("name_links"):
        items = name_link_items(con, cat)
        alt = [it for it in items if "(section Altai)" in it["text"]]
        rest = [it for it in items if it not in alt]
        for gi, g in enumerate([rest, alt[: len(alt) // 2], alt[len(alt) // 2:]]):
            if g:
                reqs.append((f"name_links-{gi + 1}", "name_links", "medium", g,
                             [{"type": "text", "text": TASKS["name_links"] + "\n\n" + "\n\n".join(it["text"] for it in g)}], system_short))
    if want("altai_frankfurt"):
        items, ctx = altai_items(con, cat)
        reqs.append(("altai_frankfurt", "altai_frankfurt", "medium", items,
                     [{"type": "text", "text": TASKS["altai_frankfurt"] + "\n" + ctx + "\n\nITEMS:\n\n" + "\n\n".join(it["text"] for it in items)}], system_short))
    if want("bl_manuscripts"):
        items, ctx = bl_items(con, cat)
        reqs.append(("bl_manuscripts", "bl_manuscripts", "low", items,
                     [{"type": "text", "text": TASKS["bl_manuscripts"] + "\n" + ctx + "\n\nITEMS:\n\n" + "\n\n".join(it["text"] for it in items)}], system_short))
    if want("catalogue_images"):
        items, ctx = catalogue_image_items(con, cat)
        content = [{"type": "text", "text": TASKS["catalogue_images"] + "\nEntries:\n" + ctx}]
        for it in items:
            content.append({"type": "text", "text": f"item_id: {it['item_id']} (entry {it['tb']}, PDF page {it['pdf_page_index']})"})
            content.append(_img(it["jpeg"]))
        reqs.append(("catalogue_images", "catalogue_images", "low", items, content, system_short))
    return reqs


# =============================================================================== API
def _client():
    import anthropic
    return anthropic.Anthropic()


def cost(u):
    cw = getattr(u, "cache_creation_input_tokens", 0) or 0
    cr = getattr(u, "cache_read_input_tokens", 0) or 0
    return (u.input_tokens * PRICE["in"] + u.output_tokens * PRICE["out"] + cr * PRICE["cache_read"] + cw * PRICE["cache_write"]) / 1e6


def estimate(only=None):
    """count_tokens per request; input cost with the plates' shared prefix cached (written once, read once)."""
    client = _client()
    reqs = [r for r in build_requests() if not only or r[0] in only or r[1] in only]
    total = 0.0
    for name, sec, eff, items, content, system in reqs:
        n = client.messages.count_tokens(model=MODEL, system=system, messages=[{"role": "user", "content": content}]).input_tokens
        c = n * PRICE["in"] / 1e6
        if system[-1].get("cache_control"):
            pre = client.messages.count_tokens(model=MODEL, system=system, messages=[{"role": "user", "content": "x"}]).input_tokens
            first = not any(r[5] is system for r in reqs[: reqs.index((name, sec, eff, items, content, system))])
            c = ((n - pre) * PRICE["in"] + pre * (PRICE["cache_write"] if first else PRICE["cache_read"])) / 1e6
        total += c
        print(f"{name:20s} {len(items):3d} items  {n:7d} input tokens  ≈ ${c:.3f} input")
    print(f"{len(reqs)} requests; input ≈ ${total:.3f}")
    return total


def _call(client, system, name, eff, content):
    t0 = time.time()
    with client.messages.stream(model=MODEL, max_tokens=32000, system=system, messages=[{"role": "user", "content": content}],
                                output_config={"effort": eff, "format": {"type": "json_schema", "schema": SCHEMA}}) as stream:
        msg = stream.get_final_message()
    if msg.stop_reason != "end_turn":
        raise RuntimeError(f"{name}: stop_reason {msg.stop_reason} {getattr(msg, 'stop_details', None)}")
    text = next(b.text for b in msg.content if b.type == "text")
    return msg, json.loads(text), time.time() - t0


def spent_so_far():
    try:
        return sum(json.loads(ln)["cost_usd"] for ln in RESPONSES.read_text(encoding="utf-8").splitlines() if ln.strip())
    except OSError:
        return 0.0


def _merge(new):
    old = json.loads(DECISIONS.read_text(encoding="utf-8")) if DECISIONS.exists() else {"decisions": []}
    keyed = {(d["section"], d["item_id"]): d for d in old["decisions"]}
    keyed.update({(d["section"], d["item_id"]): d for d in new})
    order = ["plates", "name_links", "altai_frankfurt", "bl_manuscripts", "catalogue_images"]
    allr = sorted(keyed.values(), key=lambda d: (order.index(d["section"]), d["item_id"]))
    DECISIONS.write_text(json.dumps({"_about": "Model review of the decision lists in site/MISSING.md (site/build/review_items.py). "
                                               "The build applies only confidence 'high' by default.", "decisions": allr},
                                    ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def run(only=None, budget=1.50, workers=4):
    """Run the requests (or those named in `only`: request or section names); the first plates request goes alone so the
    others read its cached prefix. Stops starting requests once the logged spend reaches `budget`."""
    import threading
    from concurrent.futures import ThreadPoolExecutor
    client = _client()
    reqs = [r for r in build_requests() if not only or r[0] in only or r[1] in only]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    today = date.today().isoformat()
    lock = threading.Lock()

    def one(r):
        name, sec, eff, items, content, system = r
        if spent_so_far() >= budget:
            print(f"{name}: skipped, budget ${budget} reached")
            return 0.0
        msg, data, dt = _call(client, system, name, eff, content)
        c = cost(msg.usage)
        by_id = {d["item_id"]: d for d in data["decisions"]}
        new = []
        for it in items:
            d = by_id.get(it["item_id"])
            if not d:
                print(f"  !! {name}: no decision for {it['item_id']}")
                continue
            e = {"section": sec, "item_id": it["item_id"], "decision": d["decision"].strip(), "confidence": d["confidence"],
                 "reason": d["reason"].strip(), "model": msg.model, "date": today}
            for k in ("raw_path", "pdf_page_index", "xref", "caption", "oid", "work_id", "tb"):
                if k in it:
                    e[k] = it[k]
            new.append(e)
        with lock:
            with RESPONSES.open("a", encoding="utf-8") as log:
                log.write(json.dumps({"request": name, "date": today, "model": msg.model, "effort": eff, "items": len(items),
                                      "decided": len(new), "seconds": round(dt, 1), "usage": msg.usage.model_dump(),
                                      "cost_usd": round(c, 5)}) + "\n")
            _merge(new)
        u = msg.usage
        print(f"{name:20s} in {u.input_tokens} cache_r {u.cache_read_input_tokens} cache_w {u.cache_creation_input_tokens} "
              f"out {u.output_tokens}  ${c:.3f}  {dt:.0f}s  {len(new)}/{len(items)} decided")
        return c

    cached = [r for r in reqs if r[5][-1].get("cache_control")]
    first = cached[:1]
    for r in first:
        one(r)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(one, [r for r in reqs if r not in first]))
    print(f"total logged spend ${spent_so_far():.3f}; decisions in {DECISIONS}")


# =============================================================================== helpers for build.py
def load(min_conf="high"):
    """{section: {item_id: decision dict}} for decisions at or above `min_conf`."""
    try:
        data = json.loads(DECISIONS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out = defaultdict(dict)
    base = {(d["section"], d["item_id"]): d for d in data.get("decisions") or []}
    try:                                        # follow-up research (vendor/reviews/research.json) overrides the first pass
        for x in json.loads((DECISIONS.parent / "research.json").read_text(encoding="utf-8")):
            if x.get("section") in ("plates", "catalogue_images", "name_links") and (x["section"], x["item_id"]) in base:
                base[(x["section"], x["item_id"])] = {**base[(x["section"], x["item_id"])], "decision": x["decision"],
                                                      "confidence": x["confidence"], "reason": x.get("evidence", ""),
                                                      "model": "claude-opus research", "date": "2026-11-29"}
    except (OSError, ValueError):
        pass
    for d in base.values():
        if CONF_RANK.get(d.get("confidence"), 0) >= CONF_RANK[min_conf]:
            out[d["section"]][d["item_id"]] = d
    return out


def apply_name_links(links, dec):
    """crosslinks {oid: [link]}: drop rejected name links, mark confirmed ones (l["reviewed"]). Returns (#rejected, #confirmed)."""
    nr = nc = 0
    sec = dec.get("name_links") or {}
    for oid, ls in links.items():
        for l in list(ls):
            d = sec.get(f"oid {oid} -> {l['work_id'].rsplit(':', 1)[-1]}")
            if l.get("method") != "name" or not d:
                continue
            if d["decision"] == "reject":
                ls.remove(l)
                nr += 1
            elif d["decision"] == "confirm":
                l["reviewed"] = f"confirmed by model review ({d['model']}, {d['date']}): {d['reason']}"
                nc += 1
    return nr, nc


def apply_plates(ta_photos, plates_review, dec):
    """Save reviewed plate photos onto their entry (as media.extract_catalogue_photos does for exact captions).
    Mutates ta_photos {work_id: [items]}; returns the review rows not placed (undecided, or decided "none" with the review's
    reason in "why")."""
    import media
    import pymupdf
    sec = dec.get("plates") or {}
    by_tb = {w.rsplit(":", 1)[-1]: w for w in ta_photos if w.startswith("turkicacademy:")}
    rest, docs = [], {}
    pfile = CACHE / "plates_applied.json"
    pcache = json.loads(pfile.read_text(encoding="utf-8")) if pfile.exists() else {}
    for r in plates_review:
        d = next((x for x in sec.values() if x.get("raw_path") == r.get("raw_path") and x.get("pdf_page_index") == r["pdf_page_index"]
                  and x.get("xref") == r["xref"]), None)
        if not d:
            rest.append(r)
            continue
        tbs = d["decision"] if isinstance(d["decision"], list) else [d["decision"]]   # a plate of two inscriptions goes on both
        wids = [(tb, by_tb[tb]) for tb in tbs if by_tb.get(tb)]
        if not wids:                                  # "none", or an entry the build does not show: stays listed, annotated
            rest.append({**r, "why": f"model review: {d['decision']} ({d['reason']})"})
            continue
        _guard(r["raw_path"])
        have_pdf = (ROOT / r["raw_path"]).is_file()      # a build bundle has no PDFs: use the items saved last time
        if have_pdf:
            doc = docs.get(r["raw_path"]) or docs.setdefault(r["raw_path"], pymupdf.open(ROOT / r["raw_path"]))
        name, credit = media._split_credit(r["caption"])
        for tb, wid in wids:
            ck = f'{r["raw_path"]}|{r["pdf_page_index"]}|{r["xref"]}|{tb}'
            if have_pdf:
                try:
                    it = media._save_image(doc, r["xref"], tb, r["pdf_page_index"], r["raw_path"],
                                           {"plate": True, "caption": r["caption"], "credit": credit, "reviewed": d["reason"]})
                except Exception:  # noqa: BLE001 - unusual colourspace
                    continue
                pcache[ck] = it
            else:
                it = pcache.get(ck)
                if not it or not (media.DIST / it["full"]).exists():
                    continue
                it = dict(it)
            items = ta_photos[wid]
            if any(x["sha1"] == it["sha1"] or (abs(x["w"] - it["w"]) <= 4 and abs(x["h"] - it["h"]) <= 4) for x in items):
                continue                               # the plate repeats a photo already printed in the entry
            it["tw"], it["th"] = media._dims([media.DIST / it["thumb"]]).get(media.DIST / it["thumb"], (0, 0))
            items.append(it)
    for doc in docs.values():
        doc.close()
    pfile.write_text(json.dumps(pcache, ensure_ascii=False), encoding="utf-8")
    return rest


def apply_catalogue_images(ta_photos, dec):
    """Drop catalogue images the review judged not to belong to their entry. Returns the number dropped."""
    drop = {k for k, d in (dec.get("catalogue_images") or {}).items() if d["decision"] == "drop"}
    n = 0
    for wid, items in ta_photos.items():
        if isinstance(items, list):
            keep = [it for it in items if it.get("full") not in drop]
            n += len(items) - len(keep)
            items[:] = keep
    return n


def _rec_for(recs, key):
    for r in recs:
        if key.startswith("RF-") and any(rg.get("find_id") == key for rg in r.get("regs") or []):
            return r
        if key.startswith("oid ") and str(r.get("oid")) == key[4:]:
            return r
    return None


def apply_altai(recs, unmatched, dec):
    """Attach reviewed Frankfurt A-numbers (as supplements.altai does). `unmatched` is supplements.altai's list
    ("A-4 Kuraj I", ...). Returns (matched, coords upgraded, lines still unmatched; reviewed ones annotated)."""
    sec = dec.get("altai_frankfurt") or {}
    fr = {it["a_no"]: it for it in json.loads((HERE / "sources" / "altai_frankfurt.json").read_text(encoding="utf-8"))["items"]}
    m = up = 0
    rest = []
    for line in unmatched:
        a = line.split(" ", 1)[0]
        d, it = sec.get(a), fr.get(a)
        r = _rec_for(recs, d["decision"]) if d and it else None
        if r is not None and any(x.get("src") == "ALTAI" for x in r.get("ext") or []):
            rest.append(f"{line} — model review: {d['decision']}, but that find already has an A-number")
            continue
        if r is None:
            rest.append(f"{line} — model review: {d['decision']} ({d['reason']})" if d else line)
            continue
        r.setdefault("ext", []).append({"src": "ALTAI", "id": a, "url": it["page_url"], "label": f"Runic Monuments of Gorno-Altai {a}",
                                        "imgs": len(it.get("image_urls") or []) + len(it.get("drawing_urls") or [])})
        m += 1
        if it.get("lat") and it.get("lon") and it.get("coord_precision") == "exact" and r["loc"]["level"] != "exact":
            r["loc"] = {"lon": float(it["lon"]), "lat": float(it["lat"]), "level": "exact", "label": it.get("location_text") or "",
                        "via": f"Runic Monuments of Gorno-Altai {a} ({it.get('coord_source') or 'page'})", "prev": r["loc"]}
            up += 1
    return m, up, rest


def apply_bl(recs, ms_new, dec):
    """Link reviewed BL manuscript pieces to their find (as supplements.media_links does). `ms_new` is media_links' list
    ("Or.8212/76(2) — title (place)"). Returns (linked, lines still unlinked; reviewed ones annotated)."""
    sec = dec.get("bl_manuscripts") or {}
    d_all = json.loads((HERE / "sources" / "manuscripts_3d_commons.json").read_text(encoding="utf-8"))
    by_sm = {m["shelfmark"]: m for m in d_all.get("manuscripts") or []}
    n, rest = 0, []
    for line in ms_new:
        sm = line.split(" — ", 1)[0]
        d, m = sec.get(sm), by_sm.get(sm)
        r = _rec_for(recs, d["decision"]) if d and m else None
        if r is None:
            rest.append(f"{line} — model review: {d['decision']} ({d['reason']})" if d else line)
            continue
        r.setdefault("ext", []).append({"src": "BL", "id": sm, "url": m.get("image_viewer_url") or m.get("catalogue_url"),
                                        "label": f"British Library {sm} (IDP)", "rights": m.get("rights") or ""})
        n += 1
    return n, rest


if __name__ == "__main__":
    cmd, args = (sys.argv[1] if len(sys.argv) > 1 else "estimate"), sys.argv[2:]
    if cmd == "estimate":
        estimate(args or None)
    elif cmd == "run":
        run(args or None)
    elif cmd == "dump":                                  # print the prompts without images, for checking
        for name, sec, eff, items, content, system in build_requests():
            if not args or name in args or sec in args:
                print("=" * 20, name, len(items))
                print("\n".join(c["text"] for c in content if c["type"] == "text"))
    else:
        sys.exit(__doc__)
