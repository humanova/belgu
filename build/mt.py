"""English machine translations of the catalogue's Turkish (made by translate_catalogue.py, cached in
vendor/translations/en.jsonl). Shown only on English pages, always marked, with the Turkish one click away."""
import hashlib
import json
import os
import re
from pathlib import Path

CACHE = Path(__file__).resolve().parent / "vendor" / "translations" / "en.jsonl"
PROSE_FIELDS = {"Yazıtın kısa içeriği"}
_C = None


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def key(kind, field, text):
    return hashlib.sha1(f"{kind}|{field}|{text}".encode()).hexdigest()[:16]


def _cache():
    global _C
    if _C is None:
        _C = {}
        if os.environ.get("KAM_NO_MT"):                  # a build without the machine translations
            return _C
        if CACHE.exists():
            for line in CACHE.read_text(encoding="utf-8").splitlines():
                try:
                    r = json.loads(line)
                except ValueError:                       # a blank or half-written line
                    continue
                _C[r["key"]] = r                         # a later line (a re-run or a fix) wins
    return _C


def get(field, text, kind=None):
    """The cache record {en, model, date, …} for a catalogue value, or None. field: the sheet label, 'arch' or 'reading'."""
    if kind is None:
        kind = "line" if field == "reading" else "prose" if field in PROSE_FIELDS or field == "arch" else "short"
    r = _cache().get(key(kind, field, norm(text)))
    return r if r and r.get("en") else None


def label(r):
    """Shown on the page: what it is and when; the model stays in the cache record (en.jsonl) for traceability."""
    return f'Machine translation from the Turkish · {r["date"]}' + (" · corrected after review" if "corrected" in r.get("model", "") else "")
