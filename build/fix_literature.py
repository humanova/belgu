"""Corrections for literature entries the Haiku review flagged (vendor/reviews/literature_haiku_*.json): merged references
split apart, attached non-bibliographic text removed, split-off fragments joined to the entry they belong to, look-alike
letters and obvious year typos fixed. Claude Haiku 5.5 proposes each correction; a correction is kept only if every word
in it comes from the entry itself (or, for a join, the neighbouring entry), so nothing is invented. Kept corrections go to
vendor/reviews/literature_fixes.json, which litfix.py applies when the register loads. The corpus is never modified.

Usage (from the repo root): uv run --with anthropic python site/build/fix_literature.py   (ANTHROPIC_API_KEY set)"""
import html, json, re, sys, unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import finds, supplements  # noqa: E402

REVIEW = sorted((HERE / "vendor" / "reviews").glob("literature_haiku_*.json"))[-1]
OUT = HERE / "vendor" / "reviews" / "literature_fixes.json"
MODEL, PRICE = "claude-haiku-5-5", (0.10, 0.50)

SYSTEM = """You repair bibliography entries that were split automatically, and badly, from reference lists in a catalogue
of Old Turkic runic inscriptions. Each item gives one entry (its fields and raw citation), the problem a reviewer found,
and the entries just before and after it in the same list.

Return one decision per item:
- split: the entry holds several references run together. Return each reference separately, in order.
- clean: one reference with non-bibliographic text attached (headings, lists of inscription names, notes). Return the
  reference without the junk.
- join_prev / join_next: the entry is a fragment that belongs to the previous / next entry (e.g. it starts with
  "Выпуск I." or "Cilt II." and the neighbour lacks it). Return the single combined reference (neighbour + fragment, in
  the right order).
- fix: one reference with look-alike letters from the wrong alphabet (Cyrillic "а" in a Latin word or the reverse), an
  OCR slip like "Preuftischen" for "Preußischen", or a year typo that the text itself proves. Return the corrected reference.
- keep: the reviewer was wrong or nothing safe can be done (e.g. truncated text you cannot complete). Return no refs.

Rules: use only words that are in the entry (or the neighbour you join). Never invent missing years, pages or titles;
never translate. For each reference give text (the full citation as it should read), and parsed authors, year (4 digits
or ""), title, venue (everything after the title). Keep the original wording, spelling and punctuation otherwise."""

REF = {"type": "object", "additionalProperties": False, "required": ["text", "authors", "year", "title", "venue"],
       "properties": {k: {"type": "string"} for k in ("text", "authors", "year", "title", "venue")}}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["items"], "properties": {"items": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["pub_id", "action", "refs", "why"],
    "properties": {"pub_id": {"type": "string"}, "action": {"type": "string", "enum": ["split", "clean", "join_prev", "join_next", "fix", "keep"]},
                   "refs": {"type": "array", "items": REF}, "why": {"type": "string"}}}}}}

# letters that look alike in Latin and Cyrillic: folded together before comparing words
_HOMO = str.maketrans("аеорсухіјкмтнвАЕОРСУХІЈКМТНВ", "aeopcyxijkmthbAEOPCYXIJKMTHB")


def plain(p):
    if p.get("title"):
        ve = " ".join(x for x in (p.get("venue"), p.get("volume_pages")) if x)
        return f'{p.get("authors") or ""} {p.get("year") or ""}. {p["title"]}' + (f". {ve}" if ve else "")
    return p.get("citation_raw") or ""


def words(s):
    s = unicodedata.normalize("NFKC", s or "").translate(_HOMO).casefold().replace("ß", "ss").replace("ft", "ss")
    return re.findall(r"\w+", s)


def key(s):
    return "".join(words(s))[:90]


def load_pubs():
    reg_rows, pubs = finds.load_register()
    supplements.add_new_finds(reg_rows, pubs)
    supplements.add_aydin(reg_rows, pubs)
    return pubs


def flagged(pubs):
    rev = json.loads(REVIEW.read_text(encoding="utf-8"))
    by = {}
    for i, p in enumerate(pubs):
        by.setdefault(key(plain(p)), i)
        by.setdefault(key(p.get("citation_raw") or ""), i)
    out, miss = {}, []
    for f in rev["flagged"] + rev["local"]:
        ref = re.sub(r"\s+(doi|pdf|archive|WorldCat|Scholar)\s*↗.*$", "", f["ref"]).replace(" ◦", "").replace(" OA", "")
        i = by.get(key(ref))
        if i is None:
            miss.append(f["ref"][:100])
        else:
            out.setdefault(i, f)
    return out, miss


def check(item, pubs, idx):
    """Keep a decision only if its words come from the entry (plus the joined neighbour)."""
    p = pubs[idx]
    src = (p.get("citation_raw") or "") + " " + plain(p)
    if item["action"] == "join_prev" and idx > 0:
        src += " " + (pubs[idx - 1].get("citation_raw") or "") + " " + plain(pubs[idx - 1])
    if item["action"] == "join_next" and idx + 1 < len(pubs):
        src += " " + (pubs[idx + 1].get("citation_raw") or "") + " " + plain(pubs[idx + 1])
    have = set(words(src))
    if item["action"] == "keep":
        return True, ""
    if not item["refs"] or (item["action"] != "split" and len(item["refs"]) != 1):
        return False, "wrong number of references"
    for r in item["refs"]:
        new = [w for w in words(r["text"]) if w not in have and not (w.isdigit() and len(w) == 4 and item["action"] == "fix")]
        if new:
            return False, f"words not in the source: {new[:5]}"
        tw = " ".join(words(r["text"]))
        for k in ("authors", "title"):
            if r[k] and " ".join(words(r[k])) not in tw:
                return False, f"{k} not in its text"
        if r["year"] and not re.fullmatch(r"\d{4}", r["year"]):
            return False, "bad year"
    return True, ""


def call(batch):
    import anthropic
    client = anthropic.Anthropic()
    r = client.messages.create(
        model=MODEL, max_tokens=16000,
        system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": json.dumps({"items": batch}, ensure_ascii=False)}])
    if r.stop_reason != "end_turn":
        raise RuntimeError(f"stop_reason {r.stop_reason}")
    u = r.usage
    cost = (u.input_tokens * PRICE[0] + (u.cache_creation_input_tokens or 0) * PRICE[0] * 1.25
            + (u.cache_read_input_tokens or 0) * PRICE[0] * 0.1 + u.output_tokens * PRICE[1]) / 1e6
    return json.loads(next(b.text for b in r.content if b.type == "text"))["items"], cost


def item_for(pubs, i, f):
    fields = lambda p: {k: p.get(k) or "" for k in ("pub_id", "authors", "year", "title", "venue", "volume_pages", "citation_raw")}
    ctx = lambda j: {k: v for k, v in fields(pubs[j]).items() if k in ("pub_id", "citation_raw", "title", "authors", "year")} if 0 <= j < len(pubs) else None
    return {"pub_id": pubs[i]["pub_id"], "problem": f["problem"], "reviewer": f["detail"], "entry": fields(pubs[i]),
            "previous": ctx(i - 1), "next": ctx(i + 1)}


def main():
    pubs = load_pubs()
    fl, miss = flagged(pubs)
    idx = {p["pub_id"]: i for i, p in enumerate(pubs)}
    items = [item_for(pubs, i, f) for i, f in sorted(fl.items())]
    batches = [items[k:k + 4] for k in range(0, len(items), 4)]
    failed = []

    def safe(batch):
        """Halve a batch that overflows the output limit; a single entry that still fails is recorded and skipped."""
        try:
            return call(batch)
        except RuntimeError as e:
            if len(batch) == 1:
                failed.append({"pub_id": batch[0]["pub_id"], "error": str(e)})
                return [], 0.0
            h = len(batch) // 2
            (a, ca), (b, cb) = safe(batch[:h]), safe(batch[h:])
            return a + b, ca + cb

    got, total = [], 0.0
    with ThreadPoolExecutor(4) as ex:
        for res, cost in ex.map(safe, batches):
            got += res
            total += cost
    kept, rejected = [], []
    for it in got:
        if it["pub_id"] not in idx:
            rejected.append({**it, "reason": "unknown pub_id"})
            continue
        ok, why = check(it, pubs, idx[it["pub_id"]])
        if ok and it["action"] != "keep":
            src = pubs[idx[it["pub_id"]]]
            kept.append({**it, "original": plain(src), "problem": fl[idx[it["pub_id"]]]["problem"]})
        elif not ok:
            rejected.append({**it, "reason": why})
    OUT.write_text(json.dumps({"model": MODEL, "review": REVIEW.name, "cost_usd": round(total, 4), "unmatched": miss,
                               "fixes": kept, "rejected": rejected, "failed": failed}, ensure_ascii=False, indent=1), encoding="utf-8")
    from collections import Counter
    print(f"{len(items)} flagged entries matched ({len(miss)} not matched); kept {len(kept)} fixes {Counter(k['action'] for k in kept)}; "
          f"kept as is {sum(1 for g in got if g['action'] == 'keep')}; rejected {len(rejected)}; failed {len(failed)}; cost ${total:.4f}")


if __name__ == "__main__":
    main()
