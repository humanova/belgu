"""Build bundle: the slice of the research corpus that the public site build reads, so the site can be built from a
plain checkout of this repository (see CONTRIBUTING.md).

    uv run python site/build/bundle.py export      # maintainer, with the full corpus one level above site/

Runs a public build under an audit hook to record every corpus/raw file it opens, then writes
site/offline/belgu-build-bundle-<date>.zip with:

  bundle/corpus/corpus.sqlite   only the tables and rows the build queries (VATEC: the linked texts, other works by title)
  bundle/corpus/curation, bundle/corpus/derived, bundle/raw/bitig*, bundle/kamcorpus/
                                the files the build opened, plus the bitig.kz images and full-text files it copies
  build/.cache/                 values that need material the bundle does not carry: catalogue photos and the
                                readings and page numbers taken from the catalogue PDFs; image sizes
  dist/img/                     ready-made catalogue photos, Uppsala figures, thumbnails and lead images

Never included: the catalogue PDFs, the Digital Turfan Archive images, HTTrack logs and caches.
Contributors unpack it into the repository root (`unzip belgu-build-bundle-<date>.zip`) and build as usual.
"""
from __future__ import annotations

import datetime
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = HERE.parent
FULL = SITE.parent                       # the research checkout (corpus/, raw/, kamcorpus/)
DATE = datetime.date.today().isoformat()
NAME = f"belgu-build-bundle-{DATE}"
STAGE = SITE / "offline" / NAME
NEVER = ("hts-log.txt", "hts-cache", "raw/turkicacademy/", "raw/bbaw_dta/", "/.venv/", "corpus/corpus.sqlite")
CACHE_FILES = ("ta_photos_v2.json", "catalogue_pdf.json", "plates_applied.json", "dims.json", "bwstats.json", "seo_desc.json", "og_cards.json", "cool.json")
IMG_DIRS = ("thumb", "ta", "runiform", "lead", "og")         # img/bitig is copied from bundle/raw by the build itself

README = f"""Belgü build bundle ({DATE})

The source data that builds https://belgu.org/: the part of the research corpus that the public site build reads,
with ready-made images. Get the code from https://github.com/humanova/belgu, unpack this in the repository root:

    unzip {NAME}.zip

then build as described in CONTRIBUTING.md. The build finds bundle/ by itself.

Contents come from these sources: Türik Bitig (bitig.kz, 2020 copy), the Turkic Academy's Türk Bitig Yazıtları
Kataloğu (texts and photos), A Database of Turkic Runiform Inscriptions, ed. László Károly and Julian Rentzsch
(Uppsala; CC BY-NC-SA 4.0), and VATEC (the Irk Bitig text; other works by title only). No Digital Turfan Archive
images. Every record keeps its source, licence note and raw file (bundle/corpus/corpus.sqlite). When you reuse
anything, credit its source as belgu.org does.
"""


# ------------------------------------------------------------------ trace
def trace(out):
    """Run build.py --public in this process and record the corpus files it opens."""
    import runpy
    opened = set()
    root = str(FULL) + "/"

    def hook(ev, args):
        if ev != "open" or isinstance(args[0], int):
            return
        try:
            p = os.fspath(args[0])
            p = p.decode() if isinstance(p, bytes) else p
            p = os.path.normpath(p if os.path.isabs(p) else os.path.join(os.getcwd(), p))
        except Exception:  # noqa: BLE001
            return
        if p.startswith(root) and not p.startswith(str(SITE) + "/") and os.path.isfile(p):
            opened.add(p[len(root):])

    sys.addaudithook(hook)
    sys.argv = ["build.py", "--public"]
    sys.path.insert(0, str(HERE))
    os.chdir(FULL)
    runpy.run_path(str(HERE / "build.py"), run_name="__main__")
    Path(out).write_text(json.dumps(sorted(opened)), encoding="utf-8")


# ------------------------------------------------------------------ slim database
def slim_db(dst: Path):
    src = sqlite3.connect(f"file:{FULL / 'corpus' / 'corpus.sqlite'}?mode=ro", uri=True)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.unlink(missing_ok=True)
    out = sqlite3.connect(dst)
    for (sql,) in src.execute("select sql from sqlite_master where type='table' and name in ('sources','works','records','runic_unicode')"):
        out.execute(sql)
    # works linked to bitig objects (VATEC, Turfan texts …) are shown with their lines: build.load() reads them by id
    links = json.loads((SITE / "derived" / "crosslinks.json").read_text(encoding="utf-8"))
    linked = sorted({l["work_id"] for v in links.values() for l in v})
    src.execute("create temp table linked (work_id text primary key)")
    src.executemany("insert into linked values (?)", [(w,) for w in linked])
    rec_where = ("(source_id='bitig' and unit_type in ('dict_entry','inscription_line')) "
                 "or (source_id='runiform' and unit_type='inscription_line') "
                 "or (work_id like 'turkicacademy:katalog:%' and unit_type='inscription_line') "
                 "or (work_id in (select work_id from linked) and unit_type in ('inscription_line','text_line'))")
    work_where = "source_id in ('bitig','runiform') or work_id like 'turkicacademy:katalog:%' or work_id in (select work_id from linked)"

    def copy(table, where, cols="*"):
        cur = src.execute(f"select {cols} from {table} where {where}")
        names = [d[0] for d in cur.description]
        rows = cur.fetchall()
        out.executemany(f"insert or ignore into {table} ({','.join(names)}) values ({','.join('?' * len(names))})", rows)
        return len(rows)

    n = {"sources": copy("sources", "1"),
         "works": copy("works", work_where) + copy("works", "source_id='vatec'", "work_id, source_id, title"),   # other VATEC works: titles only
         "records": copy("records", rec_where),
         "runic_unicode": copy("runic_unicode", f"record_id in (select record_id from records where {rec_where})")}
    out.commit()
    out.execute("vacuum")
    out.close()
    return n


# ------------------------------------------------------------------ export
def link(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    os.link(src, dst)


def export():
    if not (FULL / "corpus" / "corpus.sqlite").exists():
        sys.exit("export needs the full corpus next to site/ (corpus/corpus.sqlite)")
    tr = SITE / "offline" / f"{NAME}.trace.json"
    tr.parent.mkdir(parents=True, exist_ok=True)
    print("tracing a public build (about 3 minutes)…")
    subprocess.run([sys.executable, __file__, "_trace", str(tr)], check=True, env={**os.environ, "KAM_DATA": str(FULL)})
    files = set(json.loads(tr.read_text(encoding="utf-8")))
    tr.unlink()
    # compiled kamcorpus modules → their sources
    files = {(str(Path(f).parent.parent / (Path(f).name.split(".")[0] + ".py")) if "__pycache__" in f else f) for f in files}
    # files the build copies with `cp` (not seen by the hook): bitig.kz gallery images and full-text files
    objs = json.loads((HERE / ".cache" / "bitig_objects.json").read_text(encoding="utf-8"))["objects"]
    fixes = json.loads((FULL / "raw/bitig/derived/truncated_fixes.json").read_text(encoding="utf-8"))
    for o in objs.values():
        for gal in o["galleries"].values():
            for g in gal:
                if g.get("file") and not g["file"].get("external"):
                    files.add(g["file"]["raw_path"])
        for f in o["fulltext"]:
            if f.get("file"):
                files.add(f["file"]["raw_path"])
                fx = fixes.get(f["file"]["raw_path"].split("bitig.kz/", 1)[-1]) or fixes.get(f["href"]) or {}
                if fx.get("raw_path"):
                    files.add(fx["raw_path"])
    files = sorted(f for f in files if not any(x in "/" + f for x in NEVER) and (FULL / f).is_file())

    if STAGE.exists():
        shutil.rmtree(STAGE)
    for f in files:
        link(FULL / f, STAGE / "bundle" / f)
    n = slim_db(STAGE / "bundle" / "corpus" / "corpus.sqlite")
    for c in CACHE_FILES:
        if (HERE / ".cache" / c).exists():
            link(HERE / ".cache" / c, STAGE / "build" / ".cache" / c)
    n_img = 0
    for d in IMG_DIRS:
        for p in (SITE / "dist" / "img" / d).rglob("*"):
            rel = p.relative_to(SITE / "dist" / "img")
            if p.is_file() and not str(rel).startswith(("thumb/bbaw", "bbaw")):
                link(p, STAGE / "dist" / "img" / rel)
                n_img += 1
    (STAGE / "bundle" / "README.txt").write_text(README, encoding="utf-8")
    print(f"staged {len(files)} corpus files, database rows {n}, {n_img} ready-made images")

    z = SITE / "offline" / f"{NAME}.zip"
    z.unlink(missing_ok=True)
    subprocess.run(["zip", "-q", "-r", "-n", ".jpg:.jpeg:.png:.pdf:.ttf", str(z), "."], cwd=STAGE, check=True)
    print(f"{z}: {z.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    if sys.argv[1:2] == ["_trace"]:
        trace(sys.argv[2])
    elif sys.argv[1:2] == ["export"]:
        export()
    else:
        sys.exit(__doc__)
