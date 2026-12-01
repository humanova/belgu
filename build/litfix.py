"""Apply vendor/reviews/literature_fixes.json (made by fix_literature.py) to the register's literature rows before they
are attached to finds: split merged references, drop attached junk, join split-off fragments to their neighbour, fix
look-alike letters. Every corrected row keeps its finds and source and says in parse_method that it was corrected, so it
stays traceable to the register row (pub_id; split parts get pub_id~2, ~3 …)."""
import json
from pathlib import Path

FIXES = Path(__file__).resolve().parent / "vendor" / "reviews" / "literature_fixes.json"


def _row(base, ref, pid, first):
    r = dict(base)
    r.update({"pub_id": pid, "authors": ref["authors"], "year": ref["year"], "title": ref["title"], "venue": ref["venue"],
              "volume_pages": "", "citation_raw": ref["text"],
              "parse_method": (base.get("parse_method") or "") + "; corrected after review"})
    if not first:
        r["doi_url"], r["open_access"] = "", ""
    return r


def apply(pubs):
    """Mutates pubs in place. Returns (fixes applied, rows before, rows after)."""
    if not FIXES.exists():
        return 0, len(pubs), len(pubs)
    fixes = json.loads(FIXES.read_text(encoding="utf-8"))["fixes"]
    n0 = len(pubs)
    pos = {p["pub_id"]: i for i, p in enumerate(pubs)}
    repl, gone, used = {}, set(), set()
    for f in fixes:
        i = pos.get(f["pub_id"])
        if i is None or i in used:
            continue
        if f["action"] in ("join_prev", "join_next"):
            j = i - 1 if f["action"] == "join_prev" else i + 1
            if not 0 <= j < len(pubs) or j in used:
                continue
            head, tail = min(i, j), max(i, j)
            base = dict(pubs[head])
            fs = (pubs[head].get("finds") or "").split()
            fs += [x for x in (pubs[tail].get("finds") or "").split() if x not in fs]
            base["finds"] = " ".join(fs)
            repl[head] = [_row(base, f["refs"][0], pubs[head]["pub_id"], True)]
            gone.add(tail)
            used |= {i, j}
        else:
            repl[i] = [_row(pubs[i], r, pubs[i]["pub_id"] if k == 0 else f'{pubs[i]["pub_id"]}~{k + 1}', k == 0)
                       for k, r in enumerate(f["refs"])]
            used.add(i)
    out = []
    for i, p in enumerate(pubs):
        if i in gone:
            continue
        out += repl.get(i, [p])
    pubs[:] = out
    return len(repl), n0, len(pubs)
