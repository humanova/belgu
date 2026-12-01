"""Fetch the figures shown on each inscription page of A Database of Turkic Runiform Inscriptions (Uppsala),
https://www.runiform.lingfil.uu.se/, for the Uppsala works in the corpus.

Writes site/build/vendor/runiform/manifest.json (committed) and the image files to
site/build/vendor/runiform/files/ (not committed; re-run this script to restore them; sha256 in the manifest).

Uses the wiki's MediaWiki API: action=parse&prop=images per page, then imageinfo for each file. Glyph SVGs and the
site logo are skipped. Files wider than 1400 px are fetched as the wiki's own 1400 px rendering (thumburl).
One request per second.

    uv run python site/build/fetch_runiform.py
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import sqlite3
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "vendor" / "runiform"
FILES = OUT / "files"
BASE = "https://www.runiform.lingfil.uu.se"
API = BASE + "/w/api.php?"
UA = "Mozilla/5.0 (compatible; kam-archive research edition)"
WIDTH = 1400


def _get(url, as_json=True):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    time.sleep(1)
    return json.loads(data) if as_json else data


def api(**q):
    q["format"] = "json"
    return _get(API + urllib.parse.urlencode(q))


def local_name(title):
    stem = title.split(":", 1)[1]
    base, ext = stem.rsplit(".", 1)
    h = hashlib.sha1(stem.encode()).hexdigest()[:8]
    safe = re.sub(r"[^A-Za-z0-9]+", "_", base).strip("_")[:40] or "img"
    return f"{safe}_{h}.{ext.lower()}"


def main():
    db = sqlite3.connect(f"file:{ROOT / 'corpus' / 'corpus.sqlite'}?mode=ro", uri=True)
    works = [w for (w,) in db.execute("select work_id from works where work_id like 'runiform:%' order by work_id")]
    FILES.mkdir(parents=True, exist_ok=True)
    old = {}
    if (OUT / "manifest.json").exists():
        for fs in json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))["works"].values():
            for f in fs:
                old[f["title"]] = f
    man = {}
    for w in works:
        slug = w.split(":", 1)[1]
        imgs = api(action="parse", page=slug, prop="images")["parse"]["images"]
        imgs = [i for i in imgs if not i.lower().endswith(".svg") and i != "SiteLogo.png"]
        rows = []
        if imgs:
            r = api(action="query", prop="imageinfo", iiprop="url|size|sha1|user|timestamp|mime",
                    iiurlwidth=str(WIDTH), titles="|".join("File:" + i for i in imgs))
            for p in r["query"]["pages"].values():
                ii = (p.get("imageinfo") or [{}])[0]
                if not ii.get("url"):
                    continue
                src = ii["thumburl"] if ii.get("width", 0) > WIDTH and ii.get("thumburl") else ii["url"]
                name = local_name(p["title"])
                dst = FILES / name
                o = old.get(p["title"])
                if not (dst.exists() and o and o.get("sha1") == ii["sha1"] and o.get("fetched_url") == src):
                    dst.write_bytes(_get(src, as_json=False))
                    fetched_at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
                else:
                    fetched_at = o["fetched_at"]
                b = dst.read_bytes()
                rows.append({"title": p["title"], "file": name, "page_url": f"{BASE}/wiki/{slug}",
                             "file_page": ii["descriptionurl"], "original_url": ii["url"], "fetched_url": src,
                             "width": ii["width"], "height": ii["height"], "sha1": ii["sha1"], "uploader": ii.get("user"),
                             "uploaded": ii.get("timestamp"), "fetched_at": fetched_at, "bytes": len(b),
                             "sha256": hashlib.sha256(b).hexdigest()})
        rows.sort(key=lambda x: x["title"])
        man[w] = rows
        print(w, len(rows))
    (OUT / "manifest.json").write_text(json.dumps({
        "source": "A Database of Turkic Runiform Inscriptions, Uppsala University", "site": BASE,
        "licence": "CC BY-NC-SA 4.0", "licence_url": "https://creativecommons.org/licenses/by-nc-sa/4.0/",
        "works": man}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
