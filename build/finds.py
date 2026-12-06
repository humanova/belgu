"""Every Old Turkic runic find in the corpus, beyond the 301 bitig objects.

* Turkic Academy catalogue entries (TB-n) not cross-linked to a bitig object -> own page tb/TB-n.html
* Uppsala runiform inscriptions not cross-linked -> own page u/<slug>.html
* coordinates for every find (bitig, TB, runiform): exact where a source gives coordinates, else geocoded
  from the find-place text with build/gazetteer.json (level site / district / province / country), else
  the region centre. Approximate coordinates are flagged on the site.
* literature per catalogue entry (the catalogue's "Yazıt Üzerinde Yapılan Çalışmalar" list, split into
  references), plus corpus/curation/runic_literature.csv when it exists (hook for the research register).
"""
from __future__ import annotations

import glyphs  # noqa: E402
import atexit
import csv
import json
import re
import unicodedata

from common import CACHE, ROOT, SITE, dump_json, load_json

GAZ = SITE / "build" / "gazetteer.json"
LIT_CSV = ROOT / "corpus" / "curation" / "runic_literature.csv"
FINDS_CSV = ROOT / "corpus" / "curation" / "runic_finds_register.csv"
LEVEL_RANK = {"exact": 5, "site": 4, "district": 3, "province": 2, "country": 1, "region": 0}

# ------------------------------------------------------------------ geocoding
_FOLD = str.maketrans({"ş": "s", "ğ": "g", "ı": "i", "ö": "o", "ü": "u", "ç": "c", "â": "a", "î": "i", "û": "u",
                       "ҫ": "c", "­": "", "’": "'", "–": "-", "—": "-"})


def gfold(s: str) -> str:
    s = (s or "").lower().translate(_FOLD)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s.replace("- ", "-").replace(" -", "-")).strip()


class Gazetteer:
    def __init__(self):
        g = load_json(GAZ, {}) or {}
        self.entries = []
        for e in g.get("entries", []):
            for m in e.get("match", []):
                self.entries.append((gfold(m), e))
        self.by_tb = g.get("by_tb", {})

    def locate(self, text, tb=None):
        if tb and tb in self.by_tb:
            return dict(self.by_tb[tb], via="by_tb")
        f = gfold(text)
        best = None
        for m, e in self.entries:
            if m and m in f:
                k = (LEVEL_RANK.get(e["level"], 0), len(m))
                if best is None or k > best[0]:
                    best = (k, m, e)
        if not best:
            return None
        e = best[2]
        return {"lon": e["lon"], "lat": e["lat"], "level": e["level"], "region": e.get("region"), "label": e.get("label"),
                "via": best[1]}


DMS_RE = re.compile(r"(\d{1,3})°\s*(\d{1,2})['′]\s*([\d.]+)?[\"″]?\s*([NS]),?\s*(\d{1,3})°\s*(\d{1,2})['′]\s*([\d.]+)?[\"″]?\s*([EW])")


def parse_dms(s):
    m = DMS_RE.search(s or "")
    if not m:
        return None
    lat = int(m.group(1)) + int(m.group(2)) / 60 + float(m.group(3) or 0) / 3600
    lon = int(m.group(5)) + int(m.group(6)) / 60 + float(m.group(7) or 0) / 3600
    return (-lon if m.group(8) == "W" else lon), (-lat if m.group(4) == "S" else lat)


# ------------------------------------------------------------------ literature
_REF_SPLIT = re.compile(
    r"(?<=[.\]»)])\s+(?=(?:[A-ZÀ-ÖØ-ÞА-ЯЁІҚҒҮҰӨҺӘŞİ][\w’'ʼ\-]+,?\s+){1,2}(?:[A-ZА-ЯЁŞİ]\.\s?){1,3}|[A-ZÀ-ÖØ-Þ][\w’'\-]+\s+[A-Z][\w\-]+\s+[A-Z][a-zı]+\.\s)")


def split_refs(blob):
    if not blob:
        return []
    s = re.sub(r"(\w)- (\w)", r"\1\2", blob.replace("­", ""))
    s = re.sub(r"\s+", " ", s).strip()
    s = re.split(r"\s(?=\S+ Yazıtlarının Adlandırılması)", s)[0]     # a names concordance printed after some lists
    parts = [p.strip() for p in _REF_SPLIT.split(s) if p and p.strip()]
    return [p for p in parts if len(p) > 12]


def literature_section(other_sections):
    for k, v in (other_sections or {}).items():
        if re.search(r"Yapılan Çalışmalar", k):
            return split_refs(v)
    return []


def register_literature():
    """Hook: research register (corpus/curation/runic_literature.csv), keyed by find id; empty until it lands."""
    out = {}
    if LIT_CSV.exists():
        with open(LIT_CSV, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                key = (row.get("find_id") or row.get("catalogue") or row.get("tb") or "").strip()
                if key:
                    out.setdefault(key, []).append(row)
    return out


# ------------------------------------------------------------------ loading
_BAD_CHARS = re.compile("[\ufffd\ue000-\uf8ff\U000f0000-\U0010ffff]")


def usable_runic(row):
    """Unicode runic from runic_unicode as plain text: never with replacement / private-use characters. Lines with
    per-sign tokens are drawn from the tokens instead (see glyphs.py); low confidence is shown, marked."""
    if not row or not row[1]:
        return None
    if row[3] == "none" or _BAD_CHARS.search(row[1]):
        return None
    return row[1]


def runic_layers(row):
    """(tokens, visual_rows) from runic_unicode.extra, when the runic worker produced them."""
    if not row or len(row) < 5 or not row[4]:
        return None, None
    try:
        ex = json.loads(row[4])
    except ValueError:
        return None, None
    toks = ex.get("tokens")
    for tk in toks or []:
        glyphs.note_token(tk)
    return toks, (ex.get("as_printed") or {}).get("visual_rows")


def tb_no(work_id):
    return work_id.rsplit(":", 1)[-1]


def tb_int(tb):
    m = re.search(r"(\d+)", tb)
    return int(m.group(1)) if m else 0


def load(con, links):
    """Returns (finds dict id -> find, tb_meta dict work_id -> find-like record for every TB entry)."""
    gaz = Gazetteer()
    linked = {}
    for oid, ls in links.items():
        for l in ls:
            linked.setdefault(l["work_id"], []).append(oid)
    glyphs.load()
    ru = {r[0]: r for r in con.execute("select record_id, unicode, method, confidence, extra from runic_unicode")}
    finds, all_tb = {}, {}
    for wid, title, alt, dt, df, dto, place, url, raw, md in con.execute(
            "select work_id, title, alt_names, date_text, date_from, date_to, place, url, raw_path, metadata from works "
            "where source_id='turkicacademy' and work_id like 'turkicacademy:katalog:%:TB-%'"):
        m = json.loads(md or "{}")
        tb = tb_no(wid)
        sheet = m.get("sheet", {})
        loc = gaz.locate(" ".join(x for x in (place, sheet.get("Yazıtın ilk bulunduğu yerin adı"), title) if x), tb)
        title = re.sub(r"^[∞*†\s]+", "", title or "")          # catalogue headings sometimes start with a stray symbol
        f = {"id": tb, "kind": "tb", "work_id": wid, "title": title or tb, "alt": alt if alt and re.sub(r"[\s–—\-,.;:]", "", alt) else "",
             "date_text": dt, "date_from": df, "date_to": dto, "place": place or "", "url": url, "raw": raw, "meta": m,
             "sheet": sheet, "volume": m.get("volume"), "pdf_page": m.get("pdf_page_index"), "loc": loc,
             "region": (loc or {}).get("region"), "lit": literature_section(m.get("other_sections")),
             "manuscript": m.get("object_kind") == "El yazma (manuscript)", "linked_to": linked.get(wid, []), "lines": []}
        all_tb[wid] = f
        if not f["linked_to"]:
            finds[tb] = f
    # lines for every TB entry (used on find pages, and to show runic on bitig pages' catalogue readings)
    for rid, wid, loc_, seq, ed, tl, tc, tr, trl, raw, rloc, extra in con.execute(
            "select record_id, work_id, locator, seq, edition, transliteration, transcription, translation, translation_lang, "
            "raw_path, raw_locator, extra from records where source_id='turkicacademy' and work_id like 'turkicacademy:katalog:%' "
            "and unit_type='inscription_line' order by work_id, seq"):
        if wid not in all_tb:
            continue
        r = ru.get(rid)
        tc, tr, cleaned = clean_reading(tc, tr)
        tc, tl, tr = latin_tc(tc), latin_tc(tl), latin_tc(tr)
        if tr and (same_text(tr, tc) or same_text(tr, tl)):
            tr = ""
        all_tb[wid]["lines"].append({"rid": rid, "loc": loc_ or "", "seq": seq, "edition": ed, "tl": tl, "tc": tc, "tr": tr, "cleaned": cleaned,
                                     "trl": trl, "raw": raw, "rloc": rloc, "extra": json.loads(extra or "{}"),
                                     "u": usable_runic(r), "u_hidden": bool(r and r[1] and not usable_runic(r)),
                                     "conf": r[3] if r else None, "method": r[2] if r else None,
                                     **dict(zip(("tok", "ap"), runic_layers(r)))})
    split_packed_lines(all_tb)
    split_signed_readings(all_tb)
    tidy_catalogue_lines(all_tb)
    page_offsets(all_tb)
    # runiform
    rlines = {}
    for rid, wid, loc_, seq, ed, tl, tc, tr, trl, raw, extra in con.execute(
            "select record_id, work_id, locator, seq, edition, transliteration, transcription, translation, translation_lang, "
            "raw_path, extra from records where source_id='runiform' and unit_type='inscription_line' order by work_id, seq"):
        r = ru.get(rid)
        rlines.setdefault(wid, []).append({"rid": rid, "loc": loc_ or "", "seq": seq, "edition": ed, "tl": tl, "tc": tc, "tr": tr,
                                           "trl": trl, "raw": raw, "extra": json.loads(extra or "{}"),
                                           "u": usable_runic(r), "u_hidden": bool(r and r[1] and not usable_runic(r)),
                                           "conf": r[3] if r else None, "method": r[2] if r else None,
                                           **dict(zip(("tok", "ap"), runic_layers(r)))})
    all_ru = {}
    for wid, title, place, dt, df, dto, url, raw, md in con.execute(
            "select work_id, title, place, date_text, date_from, date_to, url, raw_path, metadata from works where source_id='runiform'"):
        m = json.loads(md or "{}")
        ds = m.get("datasheet", {})
        slug = wid.split(":", 1)[1]
        xy = parse_dms(ds.get("GPS Coordinates"))
        loc = ({"lon": xy[0], "lat": xy[1], "level": "exact", "label": ds.get("GPS Coordinates"), "via": "runiform datasheet"}
               if xy else gaz.locate(f"{title} {place}"))
        if loc and not loc.get("region"):
            g2 = gaz.locate(f"{title} {place}")
            loc["region"] = (g2 or {}).get("region")
        f = {"id": slug, "kind": "u", "work_id": wid, "title": title, "alt": "" if ds.get("Alternative names", "").strip().lower() in ("no", "none", "-", "–") else ds.get("Alternative names", ""), "date_text": dt,
             "date_from": df, "date_to": dto, "place": place or "", "url": url, "raw": raw, "meta": m, "datasheet": ds,
             "loc": loc, "region": (loc or {}).get("region"), "lit": [], "linked_to": linked.get(wid, []),
             "lines": rlines.get(wid, [])}
        all_ru[wid] = f
        if not f["linked_to"]:
            finds[slug] = f
    return finds, all_tb, all_ru, gaz


# a scholar's signature at the end of a translation cell: "(A.N. Bernştam)", "(M.Ryasyanen)", "(J. Nemeth)"
SIGNED = re.compile(r"\(\s*((?:[A-ZÇŞÖÜİĞ][a-zçşöüığ]?\.\s*){1,3}[A-ZÇŞÖÜİĞ][\w’'çşöüığ-]+(?:\s*(?:ve|and|,)\s*(?:[A-ZÇŞÖÜİĞ]\.\s*){1,3}"
                    r"[A-ZÇŞÖÜİĞ][\w’'-]+)?)\s*(?:\d{4})?\)")
_PDFS = {}


_PDF_CACHE_FILE = CACHE / "catalogue_pdf.json"
_PDF_CACHE = None


def _pdf_cached(kind, raw, args, live):
    """Values read from a catalogue PDF, kept in build/.cache/catalogue_pdf.json. With the PDF present the value is
    read fresh (and the cache refreshed); without it (a build bundle) the cached value is used."""
    global _PDF_CACHE
    if _PDF_CACHE is None:
        _PDF_CACHE = load_json(_PDF_CACHE_FILE, {}) or {}
        atexit.register(lambda: dump_json(_PDF_CACHE_FILE, _PDF_CACHE))
    key = "|".join([kind, raw or "", *map(str, args)])
    if raw and (ROOT / raw).is_file():
        _PDF_CACHE[key] = live()
    return _PDF_CACHE.get(key)


def _pdf_rows(raw, page, n_pages=4):
    rows = _pdf_cached("rows", raw, (page, n_pages), lambda: _pdf_rows_live(raw, page, n_pages))
    return [tuple(r) for r in rows or []]


def printed_page(raw, idx):
    return _pdf_cached("page", raw, (idx,), lambda: printed_page_live(raw, idx))


def _pdf_rows_live(raw, page, n_pages=4):
    """[(transcription, translation)] per signed reading, read by position from the reading table of a catalogue entry:
    column edges from the 'Okunuşu' / 'Tercümesi' headers; the translation column is cut after each '(Name)' signature
    and each reading takes the transcription lines beside it. Follows the table onto the next page."""
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        return []
    path = ROOT / raw
    if not path.exists():
        return []
    if raw not in _PDFS:
        import pymupdf
        _PDFS[raw] = pymupdf.open(path)
    doc = _PDFS[raw]
    cols, lines_tc, lines_tr = None, [], []          # (page, y, text)
    for pi in range(page, min(page + n_pages, len(doc))):
        pg = doc[pi]
        words = pg.get_text("words")
        h = pg.rect.height
        ok = next((w for w in words if w[4].startswith("Okunuşu")), None)
        te = next((w for w in words if w[4].startswith("Tercüme")), None)
        if ok and te:
            y0 = max(ok[3], te[3]) - 1                # rows are tested by their middle: the first sits just under the header
            # column left edges: where most lines under each header start (headers are centred in their cells; the
            # runic column to the left holds images or runic-font text, never transcription)
            from collections import Counter
            below = [w for w in words if (w[1] + w[3]) / 2 > y0 + 1 and (w[1] + w[3]) / 2 < y0 + 400]
            st_tc = Counter(round(w[0]) for w in below if ok[0] - 45 <= w[0] <= ok[0] + 4)
            st_tr = Counter(round(w[0]) for w in below if ok[2] - 2 <= w[0] <= te[0] + 6)
            tc_left = min(st_tc.most_common(2))[0] if st_tc else ok[0] - 25
            tr_left = st_tr.most_common(1)[0][0] if st_tr else (ok[2] + te[0]) / 2
            cols = (tc_left - 2, tr_left - 2)
        elif cols:
            y0 = 60                                   # continuation page: below the running head
        else:
            continue
        stop = [w[1] for w in words if w[1] > y0 and w[4] == "Yazıtın" and w[0] < cols[0]]   # next section heading
        y1 = min(stop) if stop else h - 50
        rows = {}
        for x0, wy0, x1, wy1, txt, *_ in words:
            if not (y0 < (wy0 + wy1) / 2 < y1) or x0 < cols[0]:
                continue
            key = (0 if x0 < cols[1] else 1, round((wy0 + wy1) / 2 / 3))
            rows.setdefault(key, []).append((x0, txt, (wy0 + wy1) / 2))
        for (c, _), ws in sorted(rows.items(), key=lambda kv: (kv[0][0], kv[0][1])):
            ws.sort()
            (lines_tc if c == 0 else lines_tr).append((pi, ws[0][2], " ".join(w[1] for w in ws)))
        if stop:
            break
    if not lines_tr:
        return []
    # cut the translation column after each signature line
    out, cur, first = [], [], None
    for pi, y, txt in lines_tr:
        if not cur:
            first = (pi, y)
        cur.append(txt)
        if SIGNED.search(" ".join(cur[-2:])):          # a signature may be broken over two lines
            out.append((first, (pi, y), " ".join(cur)))
            cur = []
    # each reading takes the transcription lines from its translation's first line to its signature line; a line in
    # the gap before the next reading goes to the nearer of the two (a run-on line sits one line step under the last
    # one; a line belonging to the next reading starts after a blank line)
    owner = []
    for pi, y, t in lines_tc:
        k = next((k for k in range(len(out) - 1, -1, -1) if (pi, y) >= (out[k][0][0], out[k][0][1] - 4)), 0)
        if k + 1 < len(out) and (pi, y) > (out[k][1][0], out[k][1][1] + 4):
            prev = [yy for (pp, yy), kk in owner if kk == k and pp == pi]
            nxt = out[k + 1][0]
            d_prev = y - prev[-1] if prev else 1e9
            d_next = nxt[1] - y if nxt[0] == pi else 1e9
            if d_next < d_prev:
                k += 1
        owner.append(((pi, y), k))
    rows = []
    for k, (_, _, tr_) in enumerate(out):
        tc_ = " ".join(t for (pi, y, t), (_, kk) in zip(lines_tc, owner) if kk == k)
        rows.append((re.sub(r"\s+", " ", tc_).strip(), re.sub(r"\s+", " ", tr_).strip()))
    return rows


_CYR_LAT = str.maketrans("АаВЕеЁёІіЇїКкМНОоРрСсТтХхУуҮүһЈјѕԛ", "AaBEeËëIiÏïKkMHOoPpCcTtXxYyYyhJjsq")


def same_text(a, b):
    """The same letters, ignoring case, spacing, punctuation and word dividers (a translation slot that only repeats
    the transcription)."""
    na, nb = (re.sub(r"[\W_\d]+", "", (x or "").casefold()) for x in (a, b))
    return bool(na) and na == nb


def latin_tc(s):
    """Cyrillic look-alike letters typed into a Latin transcription ('Teŋіri' with Cyrillic і, 'Еl', 'jїmšaq' in the
    bitig.kz and catalogue texts) -> the Latin letters, in words that also hold Latin letters (search and alignment
    otherwise miss them); fully Cyrillic words stay as they are."""
    if not s:
        return s
    return re.sub(r"\S+", lambda m: m.group(0).translate(_CYR_LAT)
                  if re.search(r"[A-Za-z\u00c0-\u024f\u0250-\u02af]", m.group(0)) and re.search(r"[\u0400-\u04ff]", m.group(0))
                  else m.group(0), s)


PAGE_OFF = {}          # catalogue PDF (raw path) -> PDF page index minus printed page number


def page_offsets(all_tb):
    """Each volume's offset between PDF page index and printed page (the most common one over its entries, so a
    misread page number does not count), and every entry's printed page."""
    from collections import Counter, defaultdict
    offs = defaultdict(Counter)
    for f in all_tb.values():
        pp = printed_page(f.get("raw"), f.get("pdf_page"))
        if pp is not None:
            offs[f["raw"]][f["pdf_page"] - pp] += 1
    for raw, c in offs.items():
        PAGE_OFF[raw] = c.most_common(1)[0][0]
    for f in all_tb.values():
        off = PAGE_OFF.get(f.get("raw"))
        f["printed"] = f["pdf_page"] - off if off is not None and f.get("pdf_page") is not None else None


def printed_page_live(raw, idx):
    """The page number printed in the catalogue on PDF page `idx` (0-based), read from the page's running head or
    foot; None if it cannot be read. Citations use the printed number; links open the PDF page (idx + 1)."""
    try:
        import pymupdf
    except ImportError:
        return None
    path = ROOT / (raw or "")
    if idx is None or not path.is_file():
        return None
    if raw not in _PDFS:
        _PDFS[raw] = pymupdf.open(path)
    doc = _PDFS[raw]
    if not 0 <= idx < len(doc):
        return None
    lines = [x.strip() for x in doc[idx].get_text().splitlines() if x.strip()]
    for cand in (lines[:1] + lines[-1:]):
        if re.fullmatch(r"\d{1,4}", cand):
            return int(cand)
    return None


def split_signed_readings(all_tb):
    """Some catalogue entries (vol. II, short inscriptions) print several scholars' readings of one line, each
    translation signed '(Name)'; the corpus keeps them as one record. Split them into one line per scholar, using the
    PDF's reading table (transcription and translation per row); without it, the translation is split at the
    signatures and the transcription stays whole on the first. Each piece keeps the record id (+ '#k') and the
    scholar's name as its edition."""
    for wid, f in all_tb.items():
        out, changed = [], False
        for ln in f["lines"]:
            sig = SIGNED.findall(ln.get("tr") or "")
            if len(sig) == 1:
                nm = re.sub(r"\s+", " ", sig[0]).strip()
                x = dict(ln)
                x["tr"] = re.sub(r"\s{2,}", " ", SIGNED.sub("", ln["tr"])).strip(" ,;")
                one = all(len(SIGNED.findall(y.get("tr") or "")) == 1 and SIGNED.findall(y["tr"])[0] == sig[0] for y in f["lines"])
                if one:                         # the whole entry is this scholar's reading: credit it to them
                    inner = re.sub(r"\s*;.*$", "", ln.get("edition") or "Türk Bitig Yazıtları Katalogu, Turkic Academy")
                    x.update({"by": nm, "edition": f"{nm} (in {inner})"})
                else:
                    x["signed"] = nm
                out.append(x)
                changed = True
                continue
            if len(sig) < 2:
                out.append(ln)
                continue
            rows = [r for r in _pdf_rows(ln.get("raw") or f.get("raw") or "", f.get("pdf_page") or 0) if SIGNED.search(r[1])]
            pieces = []
            if len(rows) == len(sig):
                for tc_, tr_ in rows:
                    nm = SIGNED.findall(tr_)[-1]
                    pieces.append((nm, tc_, SIGNED.sub("", tr_).strip(), "PDF reading table"))
            else:
                trs = [x.strip() for x in SIGNED.split(ln["tr"])]
                texts, names = trs[0::2], trs[1::2]
                for k, nm in enumerate(names):
                    pieces.append((nm, ln.get("tc") if k == 0 else "", texts[k], "translation split at the signatures"))
            inner = re.sub(r"\s*;.*$", "", ln.get("edition") or "Türk Bitig Yazıtları Katalogu, Turkic Academy")
            for k, (nm, tc_, tr_, how) in enumerate(pieces):
                x = dict(ln)
                x.update({"rid": f'{ln["rid"]}#{k + 1}', "by": re.sub(r"\s+", " ", nm).strip(), "tc": tc_, "tr": tr_, "tl": "" if k else ln.get("tl"),
                          "edition": f'{re.sub(r"\s+", " ", nm).strip()} (in {inner})', "split": how})
                if k:                           # the runic is the catalogue's own: kept with the first reading only
                    x.update({"u": None, "tok": None, "ap": None, "u_hidden": False})
                out.append(x)
            changed = True
        if changed:
            f["lines"] = out


def bitig_location(o, coords_fn, links, all_tb, all_ru, region_centre):
    """Best location for a bitig object: coordinates in its description, else linked catalogue/runiform entry."""
    c = coords_fn(o)
    best = {"lon": c[0], "lat": c[1], "level": c[3] if len(c) > 3 else "exact", "label": c[2], "via": "bitig description"} if c else None
    if best and best["level"] == "exact":
        return best
    for l in links.get(str(o["oid"]), []):
        f = all_tb.get(l["work_id"]) or all_ru.get(l["work_id"])
        if f and f.get("loc"):
            if best is None or LEVEL_RANK.get(f["loc"]["level"], 0) > LEVEL_RANK.get(best["level"], 0):
                best = dict(f["loc"], via=f"{f['id']}: {f['loc'].get('via', '')}")
    if best:
        return best
    lon, lat = region_centre
    return {"lon": lon, "lat": lat, "level": "region", "label": o["section"], "via": "region centre"}


# ------------------------------------------------------------------ research register (corpus/curation)
REGISTER_REGION = {"Mongolia": "Orhon", "Inner Mongolia/China": "Orhon", "Altai (Russia)": "Altai", "Khakassia/Minusinsk": "Yenisei",
                   "Tuva": "Yenisei", "Yenisei (Tuva/Khakassia, unspecified)": "Yenisei", "Krasnoyarsk/Yenisei": "Yenisei",
                   "Xinjiang/Gansu": "Turfan", "Kyrgyzstan": "Talas", "Kazakhstan": "Kazakstan", "Fergana/Transoxiana": "Fergana",
                   "Lena-Baikal/Yakutia": "Baikal", "Eastern Europe (Don/Volga)": "Europe", "Danube/Pannonia/Balkans": "Europe",
                   "Caucasus": "WestAsia", "Anatolia": "WestAsia", "Syria/Middle East": "WestAsia"}


def load_register():
    """(rows by find_id, literature rows). Both empty if the register has not landed."""
    rows, lit = {}, []
    if FINDS_CSV.exists():
        with open(FINDS_CSV, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                rows[r["find_id"]] = r
    if LIT_CSV.exists():
        with open(LIT_CSV, newline="", encoding="utf-8") as f:
            lit = list(csv.DictReader(f))
    return rows, lit


def register_coords(r):
    try:
        lat, lon = float(r["lat"]), float(r["lon"])
    except (TypeError, ValueError):
        return None
    prec = r.get("geo_precision") or ""
    level = "exact" if prec.startswith("exact") else ("site" if prec.startswith(("site", "settlement")) else
                                                       ("district" if prec.startswith("admin") else "province"))
    return {"lon": lon, "lat": lat, "level": level, "label": r.get("site") or "", "via": f"runic finds register ({prec})"}


def split_packed_lines(all_tb):
    """Some catalogue entries reached the corpus with every line's transcription and runic packed into line 1
    ("1. … 2. … 13–19 …") while the translations sit on their own lines (TB-5). Split line 1 back onto the lines
    whose numbers it names: the transcription at its "N." markers, the runic at its line-number tokens (stored digit by
    digit, so "1","0" is line 10). Only when every number found has a line of its own and no later line has a reading."""
    norm = lambda n: re.sub(r"[–—-]", "-", n)
    for f in all_tb.values():
        ls = f["lines"]
        if len(ls) < 3:
            continue
        first, tc = ls[0], ls[0].get("tc") or ""
        if not re.match(r"\s*1\.\s", tc) or not re.search(r"\s2\.\s", tc) or any((l.get("tc") or "").strip() for l in ls[1:]):
            continue
        byloc = {norm(re.sub(r"^line\s+", "", l["loc"]).strip()): l for l in ls}
        parts = re.split(r"(?:^|\s)(\d+(?:[–—-]\d+)?)\.\s", tc)
        segs = {norm(parts[k]): parts[k + 1].strip() for k in range(1, len(parts) - 1, 2)}
        if not segs or not set(segs) <= set(byloc):
            continue
        for n, txt in segs.items():
            byloc[n]["tc"] = txt
        toks = first.get("tok") or []
        if any("num" in x for x in toks):
            seq = []                                   # [line number, tokens, last token was a number]
            for x in toks:
                if "num" in x:
                    if seq and seq[-1][2] and norm(seq[-1][0] + x["num"]) in byloc:
                        seq[-1][0] += x["num"]
                    else:
                        seq.append([x["num"], [], True])
                elif seq:
                    seq[-1][1].append(x)
                    seq[-1][2] = False
            if all(norm(n) in byloc for n, _, _ in seq):
                for l in ls:
                    l["tok"], l["ap"] = None, None
                    if l is not first:
                        l["u"] = None
                for n, tk, _ in seq:
                    l = byloc[norm(n)]
                    l["tok"] = tk or None
                    l["u"] = "".join(" " if "sp" in t else t.get("u", "") for t in tk).strip() or None
                    l["conf"], l["method"] = first.get("conf"), first.get("method")
                if "1" not in {norm(n) for n, _, _ in seq}:
                    first["u"] = None
        first["split_from_line1"] = True


_RID_NUM = re.compile(r"^(.*?:)(\d+)(?:\s*[–—-]\s*(\d+))?$")
_EMPTY_TR = re.compile(r"^[\s.…·]*$")


def _has_text(x):
    return bool((x.get("tc") or "").strip() or (x.get("tl") or "").strip() or x.get("u") or x.get("tok"))


def tidy_catalogue_lines(all_tb):
    """Reader-shape repairs for catalogue lines, never changing a reading:
    - drop lines that carry nothing (a bare number, or a translation of only dots: TB-5 '13-19 ......');
    - within one block, put lines in line-number order (the corpus has TB-14's line 2 last), and a translation keyed by a
      range ('1–3') right after the last line it covers (TB-1, Sogdian);
    - split a translation packed into line 1 at its 'N.' markers onto lines that have none (TB-62, TB-148, TB-151);
    - a block that is all translation, printed apart from a block of text with no translation (TB-2's Brahmi glosses),
      is taken out of the line-by-line reader into f["detached"]: its lines do not match the text's lines."""
    for f in all_tb.values():
        ls = [x for x in f["lines"] if _has_text(x) or not _EMPTY_TR.match(x.get("tr") or "")]
        blocks = {}
        for x in ls:
            m = _RID_NUM.match(x["rid"])
            blocks.setdefault(m.group(1) if m else None, []).append(x)
        out = []
        for pre, bl in blocks.items():
            ms = [_RID_NUM.match(x["rid"]) for x in bl]
            if pre is not None and all(ms):
                bl = [x for _, x in sorted(zip(ms, bl), key=lambda mx: (int(mx[0].group(3) or mx[0].group(2)), bool(mx[0].group(3))))]
            out.extend(bl)
        # packed translation on the first text line: "1. … 2. … 3. …"
        txt = [x for x in out if _has_text(x)]
        if len(txt) >= 3 and txt[0].get("tr") and not any(x.get("tr") for x in txt[1:]):
            tr = txt[0]["tr"]
            parts = re.split(r"(?:^|\s)(\d{1,2})\.\s", tr)
            nums = [int(parts[k]) for k in range(1, len(parts) - 1, 2)]
            byno = {}
            for x in txt:
                m = _RID_NUM.match(x["rid"])
                if m and not m.group(3):
                    byno.setdefault(int(m.group(2)), x)
            if len(nums) >= 2 and nums == sorted(set(nums)) and set(nums) <= set(byno) and nums[0] in (1, 2):
                head = parts[0].strip()
                segs = {n: parts[k + 1].strip() for n, k in zip(nums, range(1, len(parts) - 1, 2))}
                if head:
                    segs[1] = f"{head} {segs.get(1, '')}".strip()
                if 1 in segs and all(segs.values()):
                    for n, s in segs.items():
                        byno[n]["tr"] = s
                        byno[n]["tr_split"] = True
        # a translation-only block printed apart from text with no translation
        det = []
        textual = {pre for pre, bl in blocks.items() if any(_has_text(x) for x in bl)}
        untranslated = any(_has_text(x) and not x.get("tr") for x in out)
        for pre, bl in blocks.items():
            if pre is not None and pre not in textual and untranslated and len(bl) >= 2 and all(x.get("tr") for x in bl):
                det.extend(bl)
        if det:
            f["detached"] = det
            out = [x for x in out if x not in det]
        f["lines"] = out


# ------------------------------------------------------------------ reading clean-up
# Catalogue commentary (modern Turkish prose) sometimes runs on after a transcription, and a section heading can
# lead a line. Old Turkic transcriptions never contain these modern verb forms or catalogue terms.
_HEAD_RE = re.compile(r"^\s*(Yazıtın\s+(T\s?ercümesi|Metni|Okunuşu|Harf\s+Çevirisi)|Okunuşu|Tercümesi|Harf\s+Çevirisi)\s*:?\s*", re.I)
_PROSE_RE = re.compile(r"\b\w*(mektedir|maktadır|mektedirler|maktadırlar|mişlerdir|mışlardır|miştir|mıştır|muştur|müştür|edilir)\b|"
                       r"\b(ifade|belirt\w*|yazıt\w*|satır\w*|gerekmektedir|anlam\w*|olduğu\w*|kardeşleri|nitelendir\w*)\b", re.I)


def clean_reading(tc, tr):
    """Return (tc, tr, changed) with leaked headings removed from the transcription and trailing catalogue commentary
    (modern Turkish prose) cut off. Translations are Turkish themselves and left alone; cells that hold several
    labelled proposals ("Transkripsiyon: …") are kept whole."""
    if not tc or "Transkripsiyon:" in tc:
        return tc, tr, False
    v = re.sub(r"\s+", " ", _HEAD_RE.sub("", tc)).strip()
    sents = re.split(r"(?<=[.!?])\s+", v)
    keep = []
    for s_ in sents:
        m = _PROSE_RE.search(s_)
        if m:
            if not keep:                     # commentary inside the first sentence: keep the reading before it
                head = s_[:m.start()]
                head = head[:head.rfind(",")] if "," in head else ("" if m.start() < 3 else head)
                if head.strip():
                    keep.append(head.strip(" ,;"))
            break
        keep.append(s_)
    v2 = " ".join(keep).strip()
    return v2, tr, v2 != re.sub(r"\s+", " ", tc).strip()
