"""Extract bitig.kz objects for the site from the raw mirror + Wayback copies (read-only).

The DB (`works`/`records` for source `bitig`) is the backbone (record ids, lines, ethno dictionary);
this module re-reads the raw pages the DB points to, plus the paginated gallery pages (`curi=`)
that bitig.py does not use, to get: object names and dates per language, Definition prose with
footnotes as HTML, face headings in the Texts tab, and every gallery image with its caption.

Output: site/build/.cache/bitig_objects.json (regenerable).
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict

from bs4 import BeautifulSoup, NavigableString, Tag

if __package__ in (None, ""):
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from common import (CACHE, EXTERNAL_MAP, LANGS, MIRROR, MIRROR_DATE, MIRROR_REL, ROOT, URLMAP, clean, connect,  # noqa: E402
                    dump_json, load_json, qd, read_html, wayback_entries)

TABS = {"0": "definition", "1": "texts", "2": "pictures", "3": "copies", "4": "sizes"}
MAGIC = (b"\xff\xd8\xff", b"GIF8", b"\x89PNG", b"%PDF")
ERROR_MARK = "<!-- CENTER-->"                # present on every real bitig page
END_MARKS = ("donate-button", "The basic idea of creating", "<!-- EOF Empty space -->")


# ---------------------------------------------------------------- page index
def page_index():
    """(oid, m, lang, curi) -> {raw_path, url, provenance}.  Mirror wins over Wayback; latest Wayback wins."""
    idx = {}

    def consider(key, rec, is_mirror, ts):
        old = idx.get(key)
        if old is None or (is_mirror and not old["_mirror"]) or (not is_mirror and not old["_mirror"] and ts > old["_ts"]):
            idx[key] = {**rec, "_mirror": is_mirror, "_ts": ts}

    def key_of(u):
        d = qd(u)
        if d.get("mod") != "1" or not d.get("oid", "").isdigit() or any(x in d for x in ("word", "details", "search")):
            return None
        lang = d.get("lang") or "e"
        if lang not in LANGS:
            return None
        return (d["oid"], d.get("m") or "0", lang, d.get("curi") or "0"), d.get("tid")

    for p, u in load_json(URLMAP, []):
        k = key_of(u)
        if k:
            consider(k[0], {"raw_path": p, "url": "https://" + u if not u.startswith("http") else u,
                            "provenance": MIRROR_DATE, "tid": k[1]}, True, "")
    for p, u, ts, ct in wayback_entries():
        if "html" not in ct and ct:
            continue
        k = key_of(u)
        if k:
            consider(k[0], {"raw_path": p, "url": u, "provenance": f"Wayback snapshot {ts}", "tid": k[1]}, False, ts)
    return idx


# ---------------------------------------------------------------- image index
def image_index():
    """'/pictures/37.jpg' -> {raw_path, provenance}; validated by magic bytes."""
    idx = {}
    for d in ("pictures", "copies", "sizes", "baby_pictures", "baby_copies", "baby_sizes", "small_pictures",
              "small_copies", "small_sizes", "pdf"):
        folder = MIRROR / d
        if folder.is_dir():
            for f in folder.iterdir():
                if f.is_file() and not f.name.endswith(".tmp"):
                    idx[f"/{d}/{f.name}"] = {"raw_path": f"{MIRROR_REL}/{d}/{f.name}", "provenance": MIRROR_DATE}
    for p, u, ts, ct in wayback_entries():
        m = re.search(r"bitig\.kz(/(?:baby_|small_)?(?:pictures|copies|sizes)/[^?#]+|/pdf/[^?#]+)$", u)
        if not m or m.group(1) in idx:
            continue
        try:
            head = (ROOT / p).read_bytes()[:4]
        except OSError:
            continue
        if any(head.startswith(x) for x in MAGIC):
            idx[m.group(1)] = {"raw_path": p, "provenance": f"Wayback snapshot {ts}", "url": u}
    for orig, rec in (load_json(EXTERNAL_MAP, {}) or {}).items():
        if rec.get("raw_path") and rec.get("valid"):
            idx[orig] = {"raw_path": rec["raw_path"], "provenance": f"fetched {rec.get('retrieved_at', '')[:10]} from "
                         f"{rec.get('fetched_from')}", "licence": rec.get("licence"), "external": True}
    return idx


def norm_img(src: str) -> str:
    src = src.strip().replace("\\", "/")
    if src.startswith("http"):
        m = re.match(r"https?://(?:www\.)?bitig\.kz(/.*)$", src)
        return m.group(1) if m else re.sub(r"^https://", "http://", src)
    return "/" + src.lstrip("./")


# ---------------------------------------------------------------- HTML helpers
def center(html: str) -> BeautifulSoup:
    i = html.find("<!-- CENTER-->")
    ends = [k for k in (html.find(m, i) for m in END_MARKS) if k > 0]
    j = min(ends) if ends else -1
    # the right-hand column (thumbnail links to other tabs) precedes the footer: cut at the last
    # 'Electronic fund' paragraph too
    k = html.find('<div style="width:100%; font-size:11px;">', i)
    if 0 < k < j:
        j = k
    return BeautifulSoup(html[i if i >= 0 else 0: j if j > 0 else None], "lxml")


def header_name(s: BeautifulSoup) -> str | None:
    f = s.find("font", class_="b_green")
    if not f:
        return None
    t = clean(f.get_text(" "))
    return re.sub(r"\s*\d+\s*Reference\s*:.*$", "", t).strip() or None


ALLOWED = {"p", "br", "b", "strong", "i", "em", "sub", "sup", "ul", "ol", "li", "table", "tr", "td", "th", "tbody", "h3"}


def note_of(pop: Tag):
    """(number, text) of one footnote popup (div.popup id="divN")."""
    ref = re.sub(r"\D", "", pop.get("id", ""))
    body = pop.find_all("td")
    txt = clean(body[-2].get_text(" ") if len(body) >= 2 else pop.get_text(" "))
    txt = re.sub(r"^(Reference|Сілтеме|Ссылка|Сiлтеме)\s*:\s*\[\d+\]\s*\[X\]\s*", "", txt)
    for tail in ("Move on reference number of X sign to close.", "Подведите мышь на номер ссылки или знак X, чтобы закрыть.",
                 "Жабу үшін сілтеменің немесе Х үстіне барыңыз."):
        txt = txt.replace(tail, "")
    return ref, txt.strip()


def sanitize(node: Tag, notes: dict) -> str:
    """Return cleaned inner HTML: footnote anchors -> <a class=fn>, popups collected into notes."""
    for pop in node.select("div.popup"):
        ref, txt = note_of(pop)
        if ref and txt:
            notes[ref] = txt
        pop.decompose()
    for a in node.find_all("a", onmouseover=True):
        m = re.search(r"div(\d+)", a["onmouseover"])
        if m:
            new = BeautifulSoup(f'<a class="fn" href="#fn-{m.group(1)}" data-fn="{m.group(1)}">{m.group(1)}</a>', "lxml").a
            (a.parent if a.parent and a.parent.name == "b" and len(a.parent.contents) == 1 else a).replace_with(new)

    def walk(t):
        out = []
        for ch in t.children:
            if isinstance(ch, NavigableString):
                if ch.__class__.__name__ in ("Comment", "Doctype"):
                    continue
                out.append(str(ch).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
            elif isinstance(ch, Tag):
                if ch.name == "a" and "fn" in (ch.get("class") or []):
                    out.append(str(ch))
                elif ch.name in ("script", "style", "img", "input", "form"):
                    continue
                elif ch.name in ALLOWED:
                    inner = walk(ch)
                    out.append(f"<{ch.name}>" if ch.name != "br" else "<br>")
                    if ch.name != "br":
                        out.append(inner + f"</{ch.name}>")
                else:
                    out.append(walk(ch))
        return "".join(out)

    h = walk(node)
    # <p><b>Heading</b><br></p>  -> <h3>
    h = re.sub(r"<p>\s*<b>([^<]{1,80})</b>\s*(?:<br>)?\s*", r"<h3>\1</h3><p>", h)
    h = re.sub(r"<p>\s*(<p>)", r"\1", h)
    h = re.sub(r"(</p>)\s*</p>", r"\1", h)
    h = re.sub(r"<p>\s*(?:<br>\s*)*</p>", "", h)
    h = re.sub(r"<(b|strong|i|em)>\s*</\1>", "", h)
    h = re.sub(r"\s+", " ", h).strip()
    return h


def parse_definition(html: str):
    s = center(html)
    out = {"name": header_name(s), "title": None, "date": None, "html": "", "notes": {}, "fulltext": []}
    for pop in s.select("div.popup"):         # footnote texts: kept as notes (they sit outside the text div)
        ref, txt = note_of(pop)
        if ref and txt:
            out["notes"][ref] = txt
        pop.extract()
    h2 = s.find("font", class_="h2")
    if h2:
        for sup in h2.find_all("sup"):
            sup.decompose()
        out["title"] = clean(h2.get_text(" "))
        nxt = h2.find_next_sibling("p")
        if nxt:
            out["date"] = clean(nxt.get_text(" ")) or None
    div = s.find("div", class_="styled_txt")
    if div:
        out["html"] = sanitize(div, out["notes"])
    th = s.find("th", string=re.compile("Full-text|Толық|Полнотекст", re.I))
    if th:
        for a in th.find_parent("table").find_all("a", href=True):
            out["fulltext"].append({"href": a["href"], "label": clean(a.get_text(" "))})
    return out


def parse_gallery(html: str):
    s = center(html)
    items = []
    big = s.find("div", id="divImg")
    if big and big.find("a", href=True):
        m = re.search(r"fn=([^&\"']+)", big.a["href"])
        im = big.find("img")
        if m:
            items.append((m.group(1), clean(im.get("title") if im else "")))
    for im in s.find_all("img", onclick=True):
        m = re.search(r"showDivImg\('([^']+)'\s*,\s*'((?:[^'\\]|\\.)*)'", im["onclick"])
        if m:
            items.append((m.group(1), clean(m.group(2))))
        thumb = im.get("src")
        if m and thumb:
            items[-1] = (*items[-1], thumb)
    pages = sorted({int(qd(a["href"]).get("curi")) for a in s.find_all("a", href=True)
                    if "curi=" in a["href"] and qd(a["href"]).get("curi", "").isdigit()})
    return items, pages, header_name(s)


def parse_text_headings(html: str):
    """Face/side headings in the Texts table: list of (index_of_next_line, heading)."""
    s = center(html)
    table = None
    for th in s.find_all("th"):
        t = th.find_parent("table")
        if t is not None and t.find("img", src=re.compile(r"\?text=")):
            table = t
            break
    if table is None:
        return [], None
    heads, n = [], 0
    for tr in table.find_all("tr", recursive=False):
        th = tr.find("th")
        if th is not None:
            heads.append((n, clean(th.get_text(" "))))
            continue
        tds = tr.find_all("td", recursive=False)
        if len(tds) >= 2 and tds[1].find("img", src=re.compile(r"\?text=")):
            n += 1
    return heads, header_name(s)


# ---------------------------------------------------------------- main
def run():
    con = connect()
    pidx = page_index()
    iidx = image_index()
    by_oid = defaultdict(dict)
    for (oid, m, lang, curi), rec in pidx.items():
        by_oid[oid][(m, lang, curi)] = rec
    works = {w: (t, json.loads(md or "{}")) for w, t, md in
             con.execute("select work_id, title, metadata from works where source_id='bitig'")}
    objects, missing_imgs = {}, []
    for wid, (dbtitle, meta) in sorted(works.items(), key=lambda kv: int(kv[0].split("oid")[1])):
        oid = wid.split("oid")[1]
        pages = by_oid.get(oid, {})
        o = {"oid": int(oid), "work_id": wid, "section": meta.get("section"), "tid": meta.get("tid"),
             "names": {}, "dates": {}, "definition": {}, "galleries": {"pictures": [], "copies": [], "sizes": []},
             "text_headings": {}, "pages": {}, "fulltext": []}
        for (m, lang, curi), rec in sorted(pages.items()):
            L = LANGS[lang]
            try:
                html = read_html(rec["raw_path"])
            except (OSError, RuntimeError):
                continue
            if ERROR_MARK not in html:
                continue
            o["pages"][f"m{m}:{L}" + (f":curi{curi}" if curi != "0" else "")] = {
                "raw_path": rec["raw_path"], "url": rec["url"], "provenance": rec["provenance"]}
            tab = TABS.get(m)
            if tab == "definition" and curi == "0":
                d = parse_definition(html)
                o["names"][L] = d["title"] or d["name"]
                if d["date"]:
                    o["dates"][L] = d["date"]
                o["definition"][L] = {"html": d["html"], "notes": d["notes"], "raw_path": rec["raw_path"],
                                      "url": rec["url"], "provenance": rec["provenance"]}
                if d["fulltext"] and not o["fulltext"]:
                    o["fulltext"] = d["fulltext"]
                o["names"].setdefault("header_" + L, d["name"])
            elif tab == "texts" and curi == "0":
                heads, name = parse_text_headings(html)
                if heads:
                    o["text_headings"][L] = heads
                if name:
                    o["names"].setdefault("header_" + L, name)
            elif tab in ("pictures", "copies", "sizes"):
                items, _, name = parse_gallery(html)
                if name:
                    o["names"].setdefault("header_" + L, name)
                gal = o["galleries"][tab]
                for it in items:
                    src, cap = it[0], it[1]
                    key = norm_img(src)
                    g = next((x for x in gal if x["key"] == key), None)
                    if g is None:
                        g = {"key": key, "src": src, "captions": {}, "pages": [], "thumb": None}
                        gal.append(g)
                    if cap and L not in g["captions"]:
                        g["captions"][L] = cap
                    if len(it) > 2 and not g["thumb"]:
                        g["thumb"] = norm_img(it[2])
                    pg = rec["raw_path"]
                    if pg not in g["pages"]:
                        g["pages"].append(pg)
        # resolve image files
        for tab, gal in o["galleries"].items():
            for g in gal:
                f = iidx.get(g["key"])
                g["file"] = f
                if g["thumb"]:
                    g["thumb_file"] = iidx.get(g["thumb"])
                if not f:
                    missing_imgs.append({"oid": int(oid), "tab": tab, "key": g["key"]})
            gal.sort(key=lambda g: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", g["key"])])
        objects[oid] = o
    # full-text PDFs referenced from definitions
    for o in objects.values():
        for ft in o["fulltext"]:
            ft["file"] = iidx.get(norm_img(ft["href"]))
    dump_json(CACHE / "bitig_objects.json", {"objects": objects, "missing_images": missing_imgs})
    n_img = sum(len(g) for o in objects.values() for g in o["galleries"].values())
    print(f"objects {len(objects)}, gallery items {n_img}, unresolved images {len(missing_imgs)}")
    return objects


if __name__ == "__main__":
    run()
