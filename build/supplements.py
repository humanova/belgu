"""Site-side additions gathered for this edition (site/build/sources/*.json), joined without touching corpus/ or raw/:

- new_finds.json: runic finds published 2022-2026 (open-access papers / news). A find already in the register gets the
  publication added to its literature; a find in neither the register nor the catalogue gets its own register-style
  row (find_id "NF-...") and so its own page.
- aydin_bibliography.json: Erhan Aydın, "Türk Runik Bibliyografyası" supplements I-IV (JOTS 2019-2024), added to the
  literature list; an entry is tied to a find only when the find's distinctive name appears in its title.
- altai_frankfurt.json: "Runic Monuments of Gorno-Altai" (Tybykova & Nevskaya, Univ. Frankfurt): A-numbers, page links,
  and coordinates where the site gives exact ones (facts and links only; no texts or images copied).

Every added item keeps its source URL so it stays traceable.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

SRC = Path(__file__).resolve().parent / "sources"
REGION_KEY = {"Orhon (Mongolia)": "Mongolia", "Altai": "Altai (Russia)", "Yenisei": "Tuva", "Talas": "Kyrgyzstan",
              "Kazakstan": "Kazakhstan", "Fergana": "Fergana/Transoxiana", "Europe": "Eastern Europe (Don/Volga)",
              "WestAsia": "Caucasus", "Baikal": "Lena-Baikal/Yakutia", "Turfan (Xinjiang/East Turkestan)": "Xinjiang/Gansu"}


def _load(name):
    p = SRC / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def norm(s):
    s = unicodedata.normalize("NFKD", (s or "").replace("İ", "I").replace("ı", "i"))
    s = "".join(c for c in s if not unicodedata.combining(c)).casefold()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", s)).strip()


def _pub_from(p, finds, source, pid):
    au = p.get("authors")
    au = "; ".join(au) if isinstance(au, list) else (au or "")
    url = p.get("doi") or p.get("url") or ""
    vp = " ".join(x for x in (p.get("volume") or "", (": " + p["pages"]) if p.get("pages") else "") if x).strip()
    return {"pub_id": pid, "authors": au, "year": str(p.get("year") or ""), "title": p.get("title") or "", "venue": p.get("venue") or "",
            "volume_pages": vp, "doi_url": url, "open_access": "yes" if p.get("open_access") else "", "finds": " ".join(finds),
            "source": source, "citation_raw": p.get("raw") or "", "parse_method": source}


def add_new_finds(reg_rows, pubs):
    """Mutates reg_rows / pubs. Returns (n publications attached, [new find ids])."""
    d = _load("new_finds.json")
    if not d:
        return 0, []
    by_corpus = {}
    for fid, r in reg_rows.items():
        for tok in (r.get("corpus_ids") or "").split():
            by_corpus.setdefault(tok, fid)
    n_pub, new = 0, []
    for k, it in enumerate(d["items"]):
        m = it.get("possible_existing_match") or ""
        fid = next((x for x in re.findall(r"RF-[A-Za-z0-9_-]+", m) if x.rstrip(",;)") in reg_rows), None)
        fid = fid.rstrip(",;)") if fid else None
        if not fid:
            tb = re.search(r"\bTB-\d+\b", m)
            fid = by_corpus.get(tb.group(0)) if tb else None
        if not fid and re.search(r"\bnone\b", m, re.I):
            slug = re.sub(r"[^A-Za-z0-9]+", "_", it["name"]).strip("_")[:60]
            fid = f"NF-{slug}"
            pubd = it.get("publication") or {}
            reg_rows[fid] = {
                "find_id": fid, "name": it["name"], "other_names": ", ".join(it.get("alt_names") or []),
                "region": REGION_KEY.get(it.get("region"), "Mongolia"), "country": it.get("country") or "",
                "site": it.get("place") or "", "lat": it.get("lat") or "", "lon": it.get("lon") or "",
                "geo_precision": "site" if it.get("lat") else "", "object_type": it.get("object") or "", "script_variety": "",
                "date_text": it.get("date_text") or "", "corpus_ids": "", "first_published": str(pubd.get("year") or ""),
                "status": "accepted" if (it.get("status") or "").startswith("new find") else (it.get("status") or "unclear"),
                "new_in_register": "site supplement", "possible_same_as": "", "source": "open-access publication (2022-2026)",
                "status_source": (pubd.get("venue") or "") + (f" {pubd.get('year')}" if pubd.get("year") else ""),
                "derivation": "site/build/sources/new_finds.json", "notes": it.get("notes") or ""}
            new.append(fid)
        if fid and it.get("publication"):
            pubs.append(_pub_from(it["publication"], [fid], "newfinds", f"nf-{k}"))
            n_pub += 1
    return n_pub, new


_GENERIC = re.compile(r"\b(inscription|inscriptions|yaziti|yazitlari|yazit|bitigtasi|stele|stone|rock|the|of|and|i|ii|iii|iv|v|vi|vii|viii|ix|x)\b")


def add_aydin(reg_rows, pubs):
    """Aydın's bibliography supplements as literature entries; tied to a register find when its distinctive name
    (>= 8 letters after dropping generic words, and not shared by several finds) occurs in the title."""
    d = _load("aydin_bibliography.json")
    if not d:
        return 0, 0
    names, fulls = {}, {}
    _kind = re.compile(r"\b(inscription|inscriptions|yaziti|yazitlari|yazit|bitigtasi)\b")
    for fid, r in reg_rows.items():
        for n in [r.get("name")] + (r.get("other_names") or "").split(","):
            full = re.sub(r"\s+", " ", _kind.sub(" ", norm(n))).strip()
            if len(full.replace(" ", "")) >= 8 and re.search(r"\b[ivx]+\b", full):
                fulls.setdefault(full, set()).add(fid)
            key = _GENERIC.sub(" ", norm(n))
            key = re.sub(r"\s+", " ", key).strip()
            if len(key.replace(" ", "")) >= 8:
                names.setdefault(key, set()).add(fid)
    names = {k: v for k, v in names.items() if len(v) <= 2}
    n, linked = 0, 0
    for i, it in enumerate(d["items"]):
        title = norm(it.get("title") or it.get("raw") or "")
        finds = sorted({f for k, fs in fulls.items() if f" {k} " in f" {title} " for f in fs}) or \
            sorted({f for k, fs in names.items() if f" {k} " in f" {title} " for f in fs})
        p = {"authors": it.get("authors"), "year": it.get("year"), "title": it.get("title") or "", "venue": it.get("venue") or it.get("venue_full"),
             "volume": it.get("volume"), "pages": it.get("pages"), "doi": it.get("doi"), "url": it.get("url"), "raw": it.get("raw")}
        pub = _pub_from(p, finds, "aydin", f"ay-{i}")
        if not pub["title"]:
            pub["citation_raw"] = it.get("raw") or ""
        pub["note"] = it.get("supplement") or ""
        pubs.append(pub)
        n += 1
        linked += bool(finds)
    return n, linked


def altai(recs, region_key="Altai"):
    """Match Frankfurt A-numbers to Altai finds by name; add the link, and exact coordinates where ours are approximate.
    Returns (matched, upgraded coords, unmatched A-numbers)."""
    d = _load("altai_frankfurt.json")
    if not d:
        return 0, 0, []
    idx = {}
    for r in recs:
        if r["region"] != region_key:
            continue
        cands = set(r["name"].values())
        for rg in r.get("regs") or []:
            cands.add(rg.get("name") or "")
            cands.update((rg.get("other_names") or "").split(","))
        f = r.get("f") or {}
        cands.add(f.get("title") or "")
        cands.update((f.get("alt") or "").split(","))
        for c in cands:
            full = norm(c)
            k = re.sub(r"\s+", " ", _GENERIC.sub(" ", full)).strip()
            for key in {full, k}:
                if len(key) >= 4:
                    idx.setdefault(key, set()).add(id(r))
        r.setdefault("_altkeys", set())
    byid = {id(r): r for r in recs}
    matched = upgraded = 0
    unmatched = []
    for it in d["items"]:
        if it.get("error"):
            continue
        hits = set()
        names_ = [it.get("name")] + (it.get("alt_names") or [])
        for c in names_:                      # full name first (keeps roman numerals: Kalbak-Tash I vs II)
            if len(idx.get(norm(c), ())) == 1:
                hits = set(idx[norm(c)])
                break
        if not hits:
            for c in names_:
                k = re.sub(r"\s+", " ", _GENERIC.sub(" ", norm(c))).strip()
                if k in idx:
                    hits = set(idx[k])
                    break
        if len(hits) != 1:
            unmatched.append(it["a_no"] + " " + (it.get("name") or "") + ("" if not hits else f" ({len(hits)} candidates)"))
            continue
        r = byid[hits.pop()]
        matched += 1
        r.setdefault("ext", []).append({"src": "ALTAI", "id": it["a_no"], "url": it["page_url"],
                                        "label": f"Runic Monuments of Gorno-Altai {it['a_no']}",
                                        "imgs": len(it.get("image_urls") or []) + len(it.get("drawing_urls") or [])})
        if it.get("lat") and it.get("lon") and it.get("coord_precision") == "exact" and r["loc"]["level"] != "exact":
            r["loc"] = {"lon": float(it["lon"]), "lat": float(it["lat"]), "level": "exact", "label": it.get("location_text") or "",
                        "via": f"Runic Monuments of Gorno-Altai {it['a_no']} ({it.get('coord_source') or 'page'})", "prev": r["loc"]}
            upgraded += 1
    for r in recs:
        r.pop("_altkeys", None)
    return matched, upgraded, unmatched


# ------------------------------------------------------------------ manuscripts, 3D models, Wikimedia Commons
_NOT_ORIGINAL = re.compile(r"replica|modern|typeset|map\b|building|not runic|rendition|unidentified|sample|not a medieval|museum \(building", re.I)


_GEN2 = re.compile(r"\b(inscriptions?|stele|steles|memorial complex|memorial|complex|monument|yaziti|bitigtasi|of|the)\b")


def _lab_key(label):
    """Commons / model label -> key: the name before the first comma, dash or bracket, without generic words."""
    head = re.split(r"[,(—–;]|\s-\s", label or "")[0]
    return re.sub(r"[^a-z0-9]", "", _GEN2.sub(" ", norm(head)))


def _name_keys(r):
    out = set()
    for n in list(r["name"].values()) + list((r.get("names_orig") or {}).values()):
        nn = norm(n)
        out.add(re.sub(r"[^a-z0-9]", "", _GEN2.sub(" ", nn)))
        out.update(re.sub(r"[^a-z0-9]", "", x) for x in re.findall(r"\(([^)]*)\)", n or "") for x in re.split(r"//|/", norm(x)))
    return {k for k in out if k}


_ALIAS = {"kultegin": ["kultegin", "kultegins"], "kultegins": ["kultegin", "kultegins"], "bilgekagan": ["bilgekagans", "bilgekagan"],
          "tonyukuk": ["tonyukuks", "tonyukuk", "tonikuk"], "irkbitig": ["irkbitig", "irqbitig", "irkbitig"], "terkhin": ["tariat", "terh", "terkhin"],
          "tariat": ["tariat", "terh"], "kulicor": ["kulicor", "kulicur", "kulichor"], "uyukturan": ["uykturan"],
          "altyntamgantarkhan": ["altyntamgantarhan"], "shineusu": ["moyncor"], "tes": ["tes"], "messerschmidts": ["uybati"],
          "irkbitig": ["or8212161bookomens", "bookomens"]}


def _find_by_name(recs, label):
    k = _lab_key(label)
    if len(k) < 3:
        return None
    want = set(_ALIAS.get(k, [k]))
    exact = [r for r in recs if want & _name_keys(r)]
    if len(exact) == 1:
        return exact[0]
    starts = [r for r in recs if any(nk.startswith(w) for nk in _name_keys(r) for w in want)]
    return starts[0] if len(starts) == 1 else None


def media_links(recs):
    """BL runic manuscripts (IDP), 3D models and openly licensed Commons files, attached to their finds.
    Returns (manuscripts linked, [manuscripts not in the edition], models linked, commons files shown)."""
    d = _load("manuscripts_3d_commons.json")
    if not d:
        return 0, [], 0, 0
    by_oid = {str(r.get("oid")): r for r in recs if r.get("oid") is not None}
    n_ms, ms_new = 0, []
    for m in d.get("manuscripts") or []:
        if not m["shelfmark"].startswith("Or."):
            continue                          # Berlin U / Mainz / TM / MIK: already linked through the DTA
        mo = re.search(r"bitig oid (\d+)", m.get("notes") or "")
        r = by_oid.get(mo.group(1)) if mo else None
        if r is None and "161" in m["shelfmark"]:
            r = _find_by_name(recs, "Irk Bitig")
        if r is None:
            ms_new.append(f'{m["shelfmark"]} — {m.get("title") or ""} ({m.get("find_place") or ""})')
            continue
        r.setdefault("ext", []).append({"src": "BL", "id": m["shelfmark"], "url": m.get("image_viewer_url") or m.get("catalogue_url"),
                                        "label": f'British Library {m["shelfmark"]} (IDP)', "rights": m.get("rights") or ""})
        n_ms += 1
    n_3d = 0
    for m in d.get("models_3d") or []:
        if m.get("platform") != "Sketchfab" or "not" in (m.get("inscription") or "")[:60].lower():
            continue
        name = m["inscription"].split("(")[0].split("—")[0].split(";")[0]
        r = _find_by_name(recs, name) if re.search(r"Tariat|Messerschmidt|Uybat", m["inscription"]) else None
        if r is None:
            continue
        r.setdefault("ext", []).append({"src": "3D", "id": "3D", "url": m["url"], "label": f'3D model: {m["title"]} ({m["author"]}, Sketchfab)',
                                        "rights": m.get("licence") or ""})
        n_3d += 1
    n_c = 0
    for c in d.get("commons") or []:
        if c.get("kind") not in ("photo", "drawing", "rubbing") or c.get("confidence") == "low" or _NOT_ORIGINAL.search(c.get("inscription") or ""):
            continue
        r = _find_by_name(recs, c["inscription"])
        if r is None:
            continue
        thumb = re.sub(r"/\d+px-", "/330px-", c.get("thumb_url") or "")
        r.setdefault("commons", []).append({"thumb": thumb, "page": c["file_page_url"], "author": re.sub(r"<[^>]+>", "", c.get("author") or ""),
                                            "licence": c.get("licence") or "", "licence_url": c.get("licence_url") or "",
                                            "title": c["title"].replace("File:", ""), "kind": c.get("kind")})
        n_c += 1
    return n_ms, ms_new, n_3d, n_c
