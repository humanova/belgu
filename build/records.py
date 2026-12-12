"""One uniform record per find (bitig object, catalogue-only entry, Uppsala-only inscription) for tables,
the index, the map and the search index.  Pages still read the underlying data (D.objects, finds)."""
from __future__ import annotations

import re
from collections import defaultdict

import bwpick
import finds as F_
from i18n import LANGS, REGIONS

E_RE = re.compile(r"\(?\b[EЕ]\s*[-–]?\s*(\d{1,3})\b")



def _site(row):
    """The register's find place without its working remarks ("(numbering not verified)")."""
    return re.sub(r"\s*\([^()]*\bnot verified\b[^()]*\)", "", row.get("site") or "").strip()


def _clip(s, n):
    """At most n characters, cut at a word boundary with an ellipsis (never mid-word)."""
    if len(s) <= n:
        return s
    return s[:n].rsplit(" ", 1)[0].rstrip(" ,;:(") + " …"


def _e_from(s):
    m = E_RE.search(s or "")
    return f"E-{m.group(1)}" if m else None


def tb_display_name(title):
    t = re.sub(r"\s+(Yazıtı|Yazıtları|Bitigtaşı|Bediz Taşı Yazıtı)\s*$", "", (title or "").strip())
    return t or title


def region_fallback(f):
    vol = f.get("volume") or ""
    p = (f.get("place") or "") + " " + (f.get("title") or "")
    if "Çin" in p or "Turfan" in p or "Dunhuan" in p:
        return "Turfan"
    if vol.startswith("i-cilt"):
        return "Orhon"
    if vol.startswith("iii-cilt-i-"):
        return "Altai" if "Altay" in p else "Yenisei"
    if vol.startswith("iii-cilt-ii"):
        return "Baikal" if re.search(r"Baykal|Lena|İrkutsk|Buryat", p) else "Yenisei"
    if vol == "ii-cilt":
        if re.search(r"Macaristan|Ukrayna|Estonya|Bulgaristan|Rusya", p):
            return "Europe"
        if re.search(r"Özbekistan|Tacik|Fergana", p):
            return "Fergana"
        if re.search(r"Kırgız|Talas|Isık", p):
            return "Talas"
        return "Kazakstan"
    return "Orhon"


def candidates_bitig(o, links, ta_photos):
    c = []
    for tab, kind in (("copies", "copy"), ("sizes", "size"), ("pictures", "photo")):
        for i, g in enumerate(o["galleries"][tab]):
            im = g.get("img")
            if im and im.get("thumb"):
                c.append({"kind": kind, "thumb": im["thumb"], "full": im["full"], "w": im.get("w"), "h": im.get("h"),
                          "tile": f"img-{tab}-{i + 1}"})
    k = 0
    for l in links:
        for it in ta_photos.get(l["work_id"], []):
            k += 1
            c.append({"kind": "ta", "thumb": it["thumb"], "full": it["full"], "w": it["w"], "h": it["h"], "tile": f"img-ta-{k}",
                      "key": f'{it["raw_path"]}#{it["xref"]}'})
    return c


def candidates_tb(work_ids, ta_photos):
    c, k = [], 0
    for wid in work_ids:
        for it in ta_photos.get(wid, []):
            k += 1
            c.append({"kind": "ta", "thumb": it["thumb"], "full": it["full"], "w": it["w"], "h": it["h"], "tile": f"img-ta-{k}",
                      "key": f'{it["raw_path"]}#{it["xref"]}'})
    return c


def candidates_ru(work_ids):
    """Figures from the Uppsala wiki pages (RU_PHOTOS, set by build.py); tile ids match gallery_items."""
    c, k = [], 0
    for wid in work_ids:
        for it in RU_PHOTOS.get(wid, []):
            k += 1
            if it["credit"] == "3D model":
                continue
            c.append({"kind": "ru", "thumb": it["thumb"], "full": it["full"], "w": it["w"], "h": it["h"], "tile": f"img-ru-{k}"})
    return c


RU_PHOTOS = {}
SHARED = set()
CAND_LOG = {}
USED_SIG = set()


def lead_of(fid, cands):
    for c in cands:
        c["shared"] = c.get("key") in SHARED
    best, scored = bwpick.pick(fid, cands)
    CAND_LOG[str(fid)] = [{"full": c["full"], "thumb": c["thumb"], "kind": c["kind"], "score": sc,
                           "drawing": bwpick.is_drawing(st) or (c["kind"] in ("copy", "size") and bwpick.is_bw(st))}
                          for sc, c, st in sorted(scored, key=lambda x: -x[0])]
    if not best:
        return None
    st = next((s for sc, c, s in scored if c is best), None)
    # bitig Copies / Sizes are drawings or estampages by definition, even when dense hatching fails the paper-white test
    lead = dict(best, drawing=bwpick.is_drawing(st) or (best["kind"] in ("copy", "size") and bwpick.is_bw(st)), bw=bwpick.is_bw(st))
    if lead["drawing"]:
        tt = bwpick.trimmed_thumb(best, st)
        if tt:
            lead["thumb"] = tt
    return lead


def place_label(loc):
    if not loc or loc.get("level") in ("region",) or not loc.get("label"):
        return ""
    lab = loc["label"]
    if re.match(r"^[\d\s°'′\".,NSEWºNE-]+$", lab):      # a coordinate string, not a place
        return ""
    parts = [p.strip() for p in lab.split(",")]
    return ", ".join(parts[:2])


def build(D, fnd, all_tb, all_ru, ta_photos, coords_fn, fmt_date, odate, disp_name):
    recs = []
    # catalogue page images attached to more than two entries (site plans, overview sketches) rank below unique ones
    from collections import Counter
    cnt = Counter(f'{it["raw_path"]}#{it["xref"]}' for items in ta_photos.values() for it in items)
    SHARED.clear()
    SHARED.update(k for k, v in cnt.items() if v > 2)
    # ---- bitig objects
    for oid, o in sorted(D.objects.items(), key=lambda kv: int(kv[0])):
        links = D.links.get(oid, [])
        lines = D.lines.get(o["work_id"], [])
        tbs = sorted([l["work_id"] for l in links if l["source"] == "turkicacademy"], key=lambda w: F_.tb_int(F_.tb_no(w)))
        rus = [l["work_id"] for l in links if l["source"] == "runiform"]
        names = {L: disp_name(o, L)[0] for L in LANGS}
        sig = next((x for x in (_e_from(names["en"]), _e_from(" ".join(o["names"].values()))) if x), None)
        if not sig:
            for w in rus:
                sig = _e_from((all_ru.get(w) or {}).get("alt"))
                if sig:
                    break
        if not sig and tbs:
            sig = F_.tb_no(tbs[0])
        if sig in USED_SIG:                   # two bitig objects on one catalogue entry: the second keeps its own number
            sig = None
        sig = sig or f"B-{oid}"
        USED_SIG.add(sig)
        names = {L: re.sub(r"\s+", " ", re.sub(r"\s*\(\s*" + re.escape(sig) + r"\s*\)", "", n)).strip() or n for L, n in names.items()}
        tb_title = next((all_tb[w]["title"] for w in tbs if all_tb.get(w) and all_tb[w].get("title")), None)
        if tb_title:                      # Turkish pages: the catalogue's own (Turkish) name of the monument
            names["tr"] = tb_title
        loc = F_.bitig_location(o, coords_fn, D.links, all_tb, all_ru, (REGIONS[o["section"]]["lon"], REGIONS[o["section"]]["lat"]))
        place_src = next((all_tb[w]["loc"] for w in tbs if all_tb.get(w) and all_tb[w].get("loc")), None) or \
            next((all_ru[w]["loc"] for w in rus if all_ru.get(w) and all_ru[w].get("loc")), None)
        lead = lead_of(oid, candidates_bitig(o, links, ta_photos) + candidates_ru(rus))
        layers = set()
        if lines:
            layers.add("R")
            if any(l["tc"] for l in lines):
                layers.add("T")
            for L in LANGS:
                if any(l["tr"].get(L) for l in lines):
                    layers.add(L)
        if any(all_tb.get(w, {}).get("lines") for w in tbs):
            layers.add("tr")
        nimg = sum(1 for gal in o["galleries"].values() for g in gal if g.get("img")) + sum(len(ta_photos.get(w, [])) for w in tbs) \
            + sum(len(RU_PHOTOS.get(w, [])) for w in rus)
        src = ["BITIG"] + (["TA"] if tbs else []) + (["UPPSALA"] if rus else []) + (["VATEC"] if any(l["source"] == "vatec" for l in links) else [])
        tbd = next((all_tb[w] for w in tbs if all_tb.get(w) and all_tb[w].get("date_text")), None)
        date = {L: odate(o, L) or (fmt_date(tbd["date_text"], L) if tbd else None) for L in LANGS}
        dsort = (tbd or {}).get("date_from") or 9999
        recs.append({"fid": f"o{oid}", "kind": "bitig", "href": None, "oid": oid, "o": o, "siglum": sig, "name": names,
                     "region": o["section"], "loc": loc, "place": place_label(place_src or loc), "lead": lead, "layers": layers,
                     "nlines": len(lines), "tc1": next((re.sub(r"\[\d+\]", "", l["tc"]) for l in lines if l["tc"]), ""),
                     "ru1": next((l["u"] for l in lines if l.get("status") == "unicode" and l.get("u")), ""),
                     "tr1": {L: next((re.sub(r"\[\d+\]", "", l["tr"][L]) for l in lines if (l.get("tr") or {}).get(L)), "") for L in LANGS},
                     "nimg": nimg, "src": src, "date": date, "dsort": dsort, "tbs": tbs, "rus": rus,
                     "runic_lines": sum(1 for l in lines if l["status"] == "unicode"),
                     "sortkey": (0, int(oid))})
    # ---- catalogue-only and Uppsala-only finds
    for fid, f in fnd.items():
        if f["kind"] == "tb":
            sh = f["sheet"]
            sig = _e_from(sh.get("Yazıtın yerel katalog numarası")) if re.match(r"^\s*E\b", sh.get("Yazıtın yerel katalog numarası") or "") else None
            sig = sig or f["id"]
            nm = tb_display_name(f["title"])
            lead = lead_of(f["id"], candidates_tb([f["work_id"]], ta_photos))
            nimg = len(ta_photos.get(f["work_id"], []))
            src = ["TA"]
            href = f"f/{f['id'].lower()}/"
            sortkey = (1, F_.tb_int(f["id"]))
        else:
            sig = _e_from(f.get("alt")) or (f["datasheet"].get("Identifier") or f["id"])
            nm = f["title"]
            lead = lead_of(f["id"], candidates_ru([f["work_id"]]))
            nimg, src = len(RU_PHOTOS.get(f["work_id"], [])), ["UPPSALA"]
            href = "f/uppsala-" + re.sub(r"[^a-z0-9]+", "-", f["id"].lower()).strip("-") + "/"
            sortkey = (2, 0)
        lines = f["lines"]
        layers = set()
        if any(l.get("u") for l in lines):
            layers.add("R")
        if any(l.get("tc") or l.get("tl") for l in lines):
            layers.add("T")
        if any(l.get("tr") for l in lines):
            layers.add("tr" if f["kind"] == "tb" else "en")
        region = f.get("region") or region_fallback(f)
        loc = f.get("loc") or {"lon": REGIONS[region]["lon"], "lat": REGIONS[region]["lat"], "level": "region", "label": region,
                               "via": "region centre"}
        recs.append({"fid": fid, "kind": f["kind"], "href": href, "f": f, "siglum": sig, "name": {L: nm for L in LANGS},
                     "region": region, "loc": loc, "place": place_label(loc), "lead": lead, "layers": layers,
                     # a line read by several scholars is split into one piece per reading ('#1', '#2' …): count it once
                     "nlines": sum(1 for l in lines if not (l.get("split") and not l["rid"].endswith("#1"))),
                     "tc1": next((l.get("tc") or l.get("tl") for l in lines if (l.get("tc") or l.get("tl"))), "") or "",
                     "ru1": next((l["u"] for l in lines if l.get("u")), "") or "",
                     "tr1": {"tr" if f["kind"] == "tb" else "en": next((l["tr"] for l in lines if l.get("tr")), "") or ""},
                     "nimg": nimg, "src": src, "date": {L: fmt_date(f.get("date_text"), L) for L in LANGS},
                     "dsort": f.get("date_from") or 9999, "runic_lines": sum(1 for l in lines if l.get("u")), "sortkey": sortkey})
    # bitig objects: the catalogue number is the key where there is one (first object to claim it), else b-<oid>
    taken = {r["href"] for r in recs if r["href"]}
    for r in recs:
        if r["kind"] == "bitig":
            cand = [f"f/{F_.tb_no(w).lower()}/" for w in r["tbs"]]
            r["href"] = next((c for c in cand if c not in taken), f"f/b-{r['oid']}/")
            taken.add(r["href"])
    by_region = defaultdict(list)
    for r in recs:
        by_region[r["region"]].append(r)
    order = {"E": 0, "TB": 1, "B": 2}

    def natural(r):
        m = re.match(r"([A-Za-z]+)-?(\d+)", r["siglum"])
        return (order.get(m.group(1), 3), m.group(1), int(m.group(2))) if m else (4, r["siglum"], 0)
    for k in by_region:
        by_region[k].sort(key=natural)
    return recs, by_region


def attach_register(recs, reg_rows, pubs, excluded=()):
    """Join the research register: status + literature on existing records, new records for finds outside the
    corpus (kind 'x', no readings), region 'WestAsia' for Caucasus / Anatolia / Syria. Finds in `excluded`
    (build/excluded_finds.json) get no page, but keep their place in the N- numbering so other sigla do not move.
    Returns (recs, rf -> record)."""
    key2rec = {}
    for r in recs:
        if r["kind"] == "bitig":
            key2rec[f"bitig:oid{r['oid']}"] = r
            for w in r["tbs"]:
                key2rec.setdefault(F_.tb_no(w), r)
            for w in r["rus"]:
                key2rec.setdefault(w, r)
        elif r["kind"] == "tb":
            key2rec[r["fid"]] = r
        elif r["kind"] == "u":
            key2rec[r["f"]["work_id"]] = r
    rf2rec = {}
    new = []
    for fid, row in reg_rows.items():
        hit = None
        for tok in (row.get("corpus_ids") or "").split():
            if tok in key2rec:
                hit = key2rec[tok]
                break
        if fid.startswith("RF-BITIG-"):
            hit = key2rec.get(f"bitig:oid{fid.rsplit('-', 1)[1]}") or hit
        if hit:
            rf2rec[fid] = hit
            hit.setdefault("regs", []).append(row)
            if row.get("region") in ("Caucasus", "Anatolia", "Syria/Middle East") and hit["kind"] != "bitig":
                hit["region"] = "WestAsia"
            rc = F_.register_coords(row)
            if rc and F_.LEVEL_RANK.get(rc["level"], 0) > F_.LEVEL_RANK.get(hit["loc"]["level"], 0):
                hit["loc"] = rc
            continue
        if row.get("corpus_ids"):
            continue
        new.append(row)
    new.sort(key=lambda r: r["find_id"])
    used = {r["siglum"] for r in recs}
    for k, row in enumerate(new, 1):
        if row["find_id"] in excluded:
            continue
        slug = re.sub(r"[^A-Za-z0-9_-]", "_", row["find_id"].replace("RF-NEW-", ""))
        on = row.get("other_names") or ""
        sig = _e_from(on) if re.match(r"^\s*E\s?\d", on) else None
        if sig in used:                       # never reuse a siglum already held by a corpus find
            sig = None
        sig = sig or f"N-{k}"
        used.add(sig)
        region = F_.REGISTER_REGION.get(row.get("region"), "Europe")
        loc = F_.register_coords(row) or {"lon": REGIONS[region]["lon"], "lat": REGIONS[region]["lat"], "level": "none",
                                          "label": _site(row), "via": "no coordinates in the register"}
        site = _site(row)
        rec = {"fid": f"x-{slug}", "kind": "x", "href": "f/rf-" + re.sub(r"[^a-z0-9]+", "-", slug.lower()).strip("-") + "/", "reg": row, "regs": [row], "siglum": sig,
               "name": {L: row["name"] for L in LANGS}, "region": region, "loc": loc,
               "place": _clip(", ".join(p.strip() for p in site.split(",")[:2]), 80), "lead": None, "layers": set(), "nlines": 0,
               "tc1": "", "ru1": "", "tr1": {}, "nimg": 0, "src": ["REG"], "date": {L: row.get("date_text") or None for L in LANGS}, "dsort": 9999,
               "runic_lines": 0, "sortkey": (3, k)}
        recs.append(rec)
        rf2rec[row["find_id"]] = rec
    for r in recs:
        r["pubs"] = []
        rg = (r.get("regs") or [None])[0]
        r["status"] = rg.get("status") if rg else None
    for p in pubs:
        for rf in (p.get("finds") or "").split():
            r = rf2rec.get(rf)
            if r is not None and p not in r["pubs"]:
                r["pubs"].append(p)
    for r in recs:
        r["pubs"].sort(key=lambda p: (p.get("year") or "9999", p.get("authors") or ""))
    return recs, rf2rec


def regroup(recs):
    by_region = defaultdict(list)
    for r in recs:
        by_region[r["region"]].append(r)
    order = {"E": 0, "TB": 1, "B": 2, "N": 3}

    def natural(r):
        m = re.match(r"([A-Za-z]+)-?(\d+)", r["siglum"])
        return (order.get(m.group(1), 4), m.group(1), int(m.group(2))) if m else (5, r["siglum"], 0)
    for k in by_region:
        by_region[k].sort(key=natural)
    return by_region
