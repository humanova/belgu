"""Import a curated subset of an external link check of the literature page into build/vendor/litlinks/litlinks.json.

Input: a folder (default ~/kam-lit) from a crawl of the published literature page (Nov 2026): lit.csv (the page's rows),
oalex.jsonl (OpenAlex title matches), oa_manifest.csv / oa2_manifest.csv (PDFs found from those links), urlcheck.json
(HTTP status of each URL). Only what can be traced and checked is kept:
  - links the crawl found that the register does not give: OpenAlex matches with title similarity >= 0.88 AND the same
    year (DOI, open-access PDF, landing page), and PDFs linked from the landing page of the register's own link;
    each with where it came from and its HTTP status on the check date; links that failed (404 / no answer) are dropped;
  - the register's own links that failed when checked (marked dead on the site, with a Wayback Machine lookup);
  - groups of entries that are one work (same article transliterated or entered twice).
Shadow-library results (the crawl's "aa" columns) are ignored: the site does not link to unlicensed copies.
Run: uv run python site/build/import_litlinks.py [folder]"""
import csv
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "vendor" / "litlinks" / "litlinks.json"
CHECKED = "2026-11-28"
MIN_SCORE = 0.88
# one work entered more than once (checked by hand: same article, other transliteration or a repeated register row)
SAME_WORK = [[2, 1541], [3, 1540], [114, 344], [245, 297], [246, 247, 248, 316], [351, 352, 1667],
             [354, 355, 356, 357, 358, 359, 360, 361, 362, 363, 1678], [708, 1430, 1431]]


def ok(status):
    s = str(status or "")
    return s.startswith(("2", "3")) or s in ("403", "429")      # 403/429: refused to a script, works in a browser


def src_url(note):
    m = re.search(r"(https?://\S+)$", note or "")
    return m.group(1) if m else ""


def main(folder):
    d = Path(folder).expanduser()
    lit = {r["idx"]: r for r in csv.DictReader(open(d / "lit.csv", encoding="utf-8"))}
    status = json.load(open(d / "urlcheck.json", encoding="utf-8"))
    oalex = {}
    for line in open(d / "oalex.jsonl", encoding="utf-8"):
        r = json.loads(line)
        oalex[r["idx"]] = r
    man = {r["idx"]: r for r in csv.DictReader(open(d / "oa_manifest.csv", encoding="utf-8"))}
    man2 = {r["idx"]: r for r in csv.DictReader(open(d / "oa2_manifest.csv", encoding="utf-8"))}
    entries = {}
    for i, r in lit.items():
        own = [u.strip() for u in (r.get("links") or "").split(";") if u.strip()]
        e = {"authors": r["authors"], "title": r["title"], "year": r["year"], "add": [], "dead": []}
        for u in own:
            st = status.get(u)
            if st is not None and not ok(st):
                e["dead"].append({"url": re.sub(r"\s*\(404 when fetched\)\s*$", "", u), "status": str(st)})
        seen = set(own)

        def add(url, kind, via):
            if url and url not in seen and "openalex.org" not in url and ok(status.get(url, "200")):
                seen.add(url)
                e["add"].append({"url": url, "kind": kind, "via": via, "status": str(status.get(url, "")), "checked": CHECKED})
        x = oalex.get(i) or {}
        if x.get("score", 0) >= MIN_SCORE and str(x.get("oyear")) == str(r["year"]):
            via = f"OpenAlex {x.get('oa_id', '').rsplit('/', 1)[-1]} (title match {x['score']:.2f})"
            add(x.get("doi"), "doi", via)
            if x.get("is_oa"):
                add(x.get("pdf"), "pdf", via)
            if not x.get("doi") and not x.get("pdf"):
                add(x.get("landing"), "page", via)
            if i in man2 and man2[i]["status"] == "pdf":
                add(src_url(man2[i]["note"]), "pdf", via)
        if own and i in man and man[i]["status"] == "pdf":
            add(src_url(man[i]["note"]), "pdf", "linked from the publisher page the register cites")
        if e["add"] or e["dead"]:
            entries[i] = e
    groups = [[{k: lit[str(i)][k] for k in ("authors", "title", "year")} for i in g] for g in SAME_WORK]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    json.dump({"checked": CHECKED, "entries": list(entries.values()), "same_work": groups}, open(OUT, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    n_add = sum(len(e["add"]) for e in entries.values())
    print(f"{len(entries)} entries: {n_add} links added "
          f"({sum(1 for e in entries.values() for a in e['add'] if 'OpenAlex' in a['via'])} via OpenAlex), "
          f"{sum(len(e['dead']) for e in entries.values())} dead register links, {len(groups)} same-work groups -> {OUT}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "~/kam-lit")
