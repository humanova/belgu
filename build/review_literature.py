"""Check every entry on the built Literature page with Claude Haiku 5.5 (Anthropic API) for data bugs.
Usage: uv run --with anthropic python site/build/review_literature.py [limit]   (ANTHROPIC_API_KEY in the environment)
Writes build/vendor/reviews/literature_haiku.json. Reads the built dist/en/literature/index.html only."""
import html, json, re, sys, unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent / "vendor" / "reviews"
PAGE = Path(__file__).resolve().parent.parent / "dist" / "en" / "literature" / "index.html"
OUT = HERE / "literature_haiku.json"
MODEL, PRICE = "claude-haiku-5-5", (0.10, 0.50)
BATCH = 40

SYSTEM = """You check a bibliography page for data bugs. The page lists publications about Old Turkic runic inscriptions.
Entries were extracted automatically from reference lists in catalogues (mostly the Turkic Academy's Türk Bitig Yazıtları
Kataloğu), a runic-finds register, the Uppsala runiform database and Erhan Aydın's bibliography supplements. Each entry has
a year column, the reference text, and N (how many inscriptions cite it).

Report only real extraction or data errors, one per entry at most (pick the most serious):
- merged: the text holds two or more separate references run together (a second author list + title starts after the
  first reference ends). Set n_refs to how many references it holds and list their first words in detail.
- junk: non-bibliographic text is attached (headings, lists of inscription names, table text, notes).
- truncated: the reference is cut off mid-way (ends mid-word or mid-title with nothing after).
- year: the year column contradicts the publication year in the text (not reprint/edition differences).
- encoding: mojibake, replacement characters, font-shifted or garbled script.
- malformed: no recognisable title or author, stray fragments, or a reference split in the wrong place so it starts
  mid-reference.
- other: any other clear error; explain.

Normal and NOT errors: references in Turkish, Russian, Mongolian, Kazakh, Kyrgyz, German, Chinese, Japanese etc.; mixed
citation styles; missing pages or publisher; abbreviations; long but single references (e.g. conference proceedings with
editors); a translated title after the original. Do not report style issues. If an entry is fine, do not list it.
Reply in JSON matching the schema; detail is one short English sentence."""

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["items"], "properties": {"items": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["i", "problem", "detail", "n_refs"],
    "properties": {"i": {"type": "integer"}, "problem": {"type": "string", "enum": ["merged", "junk", "truncated", "year", "encoding", "malformed", "other"]},
                   "detail": {"type": "string"}, "n_refs": {"type": "integer"}}}}}}


def parse():
    s = PAGE.read_text(encoding="utf-8")
    tb = s[s.index("<tbody>"):s.index("</tbody>")]
    rows = []
    for i, tr in enumerate(re.findall(r"<tr[^>]*>(.*?)</tr>", tb, flags=re.S)):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S)
        txt = lambda x: html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", x))).strip()
        rows.append({"i": i, "year": txt(tds[0]), "ref": txt(tds[1]), "n": txt(tds[2]), "cited": txt(tds[3])[:80]})
    return rows


def norm(s):
    s = unicodedata.normalize("NFKD", s.lower())
    return re.sub(r"[\W_]+", "", "".join(c for c in s if not unicodedata.combining(c)))


def call(batch):
    import anthropic
    client = anthropic.Anthropic()
    items = [{"i": r["i"], "year": r["year"], "ref": r["ref"], "n": r["n"]} for r in batch]
    r = client.messages.create(
        model=MODEL, max_tokens=16000,
        system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": json.dumps({"entries": items}, ensure_ascii=False)}])
    if r.stop_reason != "end_turn":
        raise RuntimeError(f"stop_reason {r.stop_reason}")
    u = r.usage
    cost = (u.input_tokens * PRICE[0] + (u.cache_creation_input_tokens or 0) * PRICE[0] * 1.25
            + (u.cache_read_input_tokens or 0) * PRICE[0] * 0.1 + u.output_tokens * PRICE[1]) / 1e6
    return json.loads(next(b.text for b in r.content if b.type == "text"))["items"], cost


def main():
    rows = parse()
    if len(sys.argv) > 1:
        rows = rows[:int(sys.argv[1])]
    # local checks: duplicates by normalised text, empty/short refs
    dup = defaultdict(list)
    for r in rows:
        dup[norm(r["ref"])[:160]].append(r["i"])
    local = [{"i": v[0], "problem": "duplicate", "detail": f"same text as rows {v[1:]}", "n_refs": 0} for v in dup.values() if len(v) > 1]
    local += [{"i": r["i"], "problem": "malformed", "detail": "very short reference", "n_refs": 0} for r in rows if len(r["ref"]) < 25]
    batches = [rows[k:k + BATCH] for k in range(0, len(rows), BATCH)]
    found, total = [], 0.0
    with ThreadPoolExecutor(4) as ex:
        for k, res in enumerate(ex.map(call, batches)):
            items, cost = res
            found += items
            total += cost
            print(f"batch {k + 1}/{len(batches)}: {len(items)} flagged, ${total:.4f}", flush=True)
    by = {r["i"]: r for r in rows}
    for f in found + local:
        f["ref"], f["year_col"], f["N"] = by[f["i"]]["ref"], by[f["i"]]["year"], by[f["i"]]["n"]
    OUT.write_text(json.dumps({"rows": len(rows), "cost_usd": round(total, 4), "model": MODEL, "flagged": found, "local": local},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    from collections import Counter
    print("rows", len(rows), "flagged", len(found), Counter(f["problem"] for f in found), "local", Counter(f["problem"] for f in local),
          f"cost ${total:.4f}")


if __name__ == "__main__":
    main()
