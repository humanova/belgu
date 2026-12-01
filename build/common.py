"""Shared paths and read-only access helpers for the site build.

Everything here READS from the corpus (DB read-only, raw/ files) and writes only under site/.
"""
from __future__ import annotations

import gzip
import json
import os
import re
import sqlite3
import urllib.parse as up
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent          # .../kam/site
# Where corpus/, raw/ and kamcorpus/ live: $KAM_DATA if set, else an unpacked build bundle in site/bundle/
# (see build/bundle.py and CONTRIBUTING.md), else the full research checkout one level up.
ROOT = Path(os.environ["KAM_DATA"]).resolve() if os.environ.get("KAM_DATA") else (
    SITE / "bundle" if (SITE / "bundle" / "corpus" / "corpus.sqlite").exists() else SITE.parent)
RAW = ROOT / "raw"
DB = ROOT / "corpus" / "corpus.sqlite"
MIRROR = RAW / "bitig" / "scrape_copy" / "turkbitig" / "turkbitig" / "bitig.kz"
MIRROR_REL = "raw/bitig/scrape_copy/turkbitig/turkbitig/bitig.kz"
WB_MANIFEST = RAW / "bitig_wayback" / "_manifest.jsonl"
URLMAP = RAW / "bitig" / "derived" / "mirror_urlmap.json"
AUDIT = RAW / "bitig" / "derived" / "audit.json"
EXTERNAL_MAP = RAW / "bitig" / "derived" / "external_map.json"
CACHE = SITE / "build" / ".cache"
DERIVED = SITE / "derived"
DIST = SITE / "dist"

MIRROR_DATE = "2020-07-16 (HTTrack mirror)"
LANGS = {"e": "en", "k": "kk", "r": "ru"}
SECTIONS = {"1": "Orhon", "2": "Yenisei", "3": "Talas", "4": "Turfan", "10": "Altai", "5": "Kazakstan", "11": "Fergana"}

FORBIDDEN = ("hts-log.txt", "hts-cache")


def guard(path: str | Path) -> None:
    """Refuse to touch HTTrack logs/caches (may contain credentials)."""
    s = str(path)
    if any(f in s for f in FORBIDDEN):
        raise RuntimeError(f"refusing to read {s}")


def connect() -> sqlite3.Connection:
    """Open the corpus DB read-only.

    `mode=ro` needs to create the -shm file for a WAL database; where that is not possible
    (sandbox) and no -wal file exists (fully checkpointed), fall back to `immutable=1`.
    """
    try:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        con.execute("select 1 from sources limit 1")
        return con
    except sqlite3.OperationalError:
        wal = DB.with_name(DB.name + "-wal")
        if wal.exists() and wal.stat().st_size:
            raise RuntimeError("DB has an active WAL and cannot be opened read-only here; retry later")
        con = sqlite3.connect(f"file:{DB}?mode=ro&immutable=1", uri=True)
        return con


def read_bytes(rel: str) -> bytes:
    guard(rel)
    b = (ROOT / rel).read_bytes()
    if b[:2] == b"\x1f\x8b":
        b = gzip.decompress(b)
    return b


def read_html(rel: str) -> str:
    return read_bytes(rel).decode("utf-8", "replace")


def qd(u: str) -> dict:
    return {k.lstrip("&").lower(): v for k, v in up.parse_qsl(up.urlsplit("http://" + u.split("://")[-1]).query)}


def clean(t: str | None) -> str:
    return re.sub(r"\s+", " ", t or "").strip()


def load_json(p: Path, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def dump_json(p: Path, obj, indent=None) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=indent), encoding="utf-8")


def wayback_entries():
    """Yield manifest rows of valid Wayback captures: (raw_path, original_url, timestamp, content_type)."""
    if not WB_MANIFEST.exists():
        return
    for line in WB_MANIFEST.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        m = re.search(r"/web/(\d+)id_/(.+)$", r.get("url", ""))
        if m and r.get("status") == 200:
            yield r["path"], m.group(2), m.group(1), (r.get("content_type") or "")
