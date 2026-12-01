"""Search-result summaries (meta descriptions) for the inscription pages, written by Claude from each page's own text.

    uv run --with anthropic python site/build/seo_desc.py submit     # after a build: send pages that are new or changed
    uv run --with anthropic python site/build/seo_desc.py collect    # fetch the finished batch into the cache
    uv run --with anthropic python site/build/seo_desc.py sample N   # N pages, answered at once (to check the prompt)
    uv run --with anthropic python site/build/seo_desc.py now        # all remaining pages at once, full price (retries)

Input is the visible text of the English page plus each language's page title, so a summary can only say what the page
says. Answers are checked (length, no numbers that the page lacks) and cached in build/.cache/seo_desc.json with the
model, the date and a hash of the input; build.py uses them for <meta name="description"> and falls back to its
template where a page has none. Needs ANTHROPIC_API_KEY. Uses the Batches API (half price).
"""
from __future__ import annotations

import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

HERE = Path(__file__).resolve().parent
DIST = HERE.parent / "dist"
CACHE = HERE / ".cache" / "seo_desc.json"
PENDING = HERE / ".cache" / "seo_desc_batch.json"
LANGS = ("en", "tr", "kk", "ru")
MODEL = "claude-opus-5-5"
MAX_TEXT = 7000

SYSTEM = """You write the meta descriptions that search engines show under the title of a page on Belgü, a catalogue \
of Old Turkic runic inscriptions with editions in English, Turkish, Kazakh and Russian.

You get the visible text of one inscription page (English edition) and the page title in each language. Write one \
description per language.

Rules:
- 110 to 150 characters each. Search engines cut anything past about 160, so never go beyond that.
- Use only facts the page text states. Add no dates, places, people, readings, interpretations or numbers of your own. \
If the page says little, write less rather than pad.
- Begin with the inscription's name as that language's title gives it (leave out the siglum such as B-102 or TB-45).
- Copy names, shelf marks and inventory numbers character for character: Latin letters stay Latin in every language \
(MIK III 34b, T II T 20, never Cyrillic look-alikes).
- No adjectives the page does not support (tiny, famous, important …).
- Say what the object is (stele, rock inscription, vessel, coin, manuscript …) and where it was found or is kept, \
when the page says so. A notable point of content (whom it commemorates, a short phrase of the translation) is welcome \
if the page states it. Then say what the page offers, as the page shows it: runic text, transcription, translations, \
images, find-place on the map.
- If the page says the record is doubtful, a forgery or not an inscription, say so.
- Plain, factual register for scholars and interested readers. No marketing words (discover, explore, fascinating, \
unique), no exclamation marks, no quotation longer than eight words.
- Turkish with Turkish letters; Kazakh in Kazakh Cyrillic; Russian in Russian. Use the established scholarly terms of \
each language (e.g. Kazakh "көне түрік бітік жазуы", Russian "древнетюркская руническая надпись", Turkish \
"Eski Türk runik yazıtı")."""

SCHEMA = {"type": "object", "additionalProperties": False, "required": list(LANGS),
          "properties": {L: {"type": "string"} for L in LANGS}}


def page_text(path: Path) -> str:
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "lxml")
    main = soup.select_one("main") or soup.body
    for x in main.select("nav, script, style, .snav, .srcd, .fnlist, .strip, .locator"):
        x.decompose()
    return re.sub(r"\s+", " ", main.get_text(" ", strip=True))[:MAX_TEXT]


def title_of(path: Path) -> str:
    """Siglum and name as the page heading shows them (independent of how <title> is worded)."""
    h = BeautifulSoup(path.read_text(encoding="utf-8"), "lxml").select_one(".rhead__t")
    return re.sub(r"\s+", " ", h.get_text(" ", strip=True)) if h else ""


def pages():
    """href → (input text for the model, hash of it)."""
    out = {}
    for p in sorted((DIST / "en" / "f").glob("*/index.html")):
        href = f"f/{p.parent.name}/"
        titles = {L: title_of(DIST / L / href / "index.html") for L in LANGS if (DIST / L / href / "index.html").exists()}
        text = page_text(p)
        inp = "Titles:\n" + "\n".join(f"{L}: {v}" for L, v in titles.items()) + f"\n\nPage text (English edition):\n{text}"
        out[href] = (inp, hashlib.sha1(inp.encode()).hexdigest()[:16])
    return out


HOMO = str.maketrans("АВЕКМНОРСТХІаеорсхіу", "ABEKMHOPCTXIaeopcxiy")      # Cyrillic letters that look Latin


def check(ans: dict, inp: str):
    """The four descriptions, or a reason to reject them."""
    nums_in = set(re.findall(r"\d+", inp))
    latin_words = {w for w in re.findall(r"[A-Za-z0-9][\w.-]*", inp.split("\n\nPage text", 1)[0]) if re.search(r"[A-Z]", w)}
    out = {}
    for L in LANGS:
        d = re.sub(r"\s+", " ", (ans.get(L) or "")).strip()
        if not 60 <= len(d) <= 175:
            return None, f"{L}: length {len(d)}"
        extra = [n for n in re.findall(r"\d+", d) if n not in nums_in]
        if extra:
            return None, f"{L}: numbers not on the page {extra}"
        for w in (x for x in latin_words if len(x) > 1):      # a shelf mark written with Cyrillic look-alikes
            for tok in re.findall(r"[\w.-]+", d):
                if tok != w and tok.translate(HOMO) == w:
                    return None, f"{L}: {tok!r} has Cyrillic letters for {w!r}"
        out[L] = d
    return out, ""


def load():
    return json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}


def save(c):
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(c, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")


def params(inp):
    return {"model": MODEL, "max_tokens": 4000, "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": inp}]}


def text_of(msg):
    return next((b.text for b in msg.content if b.type == "text"), "")


def store(c, href, h, msg, inp, usage):
    for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
        usage[k] = usage.get(k, 0) + (getattr(msg.usage, k, 0) or 0)
    if msg.stop_reason != "end_turn":
        return f"stop {msg.stop_reason}"
    try:
        ans = json.loads(text_of(msg))
    except json.JSONDecodeError:
        return "not JSON"
    d, why = check(ans, inp)
    if not d:
        return why
    c[href] = {"hash": h, "model": MODEL, "date": datetime.date.today().isoformat(), **d}
    return ""


def main():
    import anthropic
    client = anthropic.Anthropic()
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    c, P = load(), pages()
    todo = {h_: v for h_, v in P.items() if (c.get(h_) or {}).get("hash") != v[1]}
    usage = {}
    if cmd == "sample":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 5
        for href, (inp, h) in list(todo.items())[:n]:
            msg = client.messages.create(**params(inp))
            why = store(c, href, h, msg, inp, usage)
            print(href, why or json.dumps({L: c[href][L] for L in LANGS}, ensure_ascii=False, indent=1))
        save(c)
    elif cmd == "now":          # the remaining pages at once, full price (for a handful of retries)
        from concurrent.futures import ThreadPoolExecutor
        items = list(todo.items())
        with ThreadPoolExecutor(8) as ex:
            msgs = list(ex.map(lambda kv: client.messages.create(**params(kv[1][0])), items))
        bad = [(href, why) for (href, (inp, h)), msg in zip(items, msgs) if (why := store(c, href, h, msg, inp, usage))]
        save(c)
        print(f"stored {len(items) - len(bad)}, rejected {len(bad)}")
        for x in bad:
            print("  ", *x)
    elif cmd == "submit":
        if not todo:
            sys.exit("every page has a current summary")
        b = client.messages.batches.create(requests=[{"custom_id": f"p{i}", "params": params(inp)} for i, (inp, _) in enumerate(todo.values())])
        PENDING.write_text(json.dumps({"id": b.id, "ids": {f"p{i}": href for i, href in enumerate(todo)}}), encoding="utf-8")
        print(f"batch {b.id}: {len(todo)} pages")
        return
    elif cmd == "collect":
        pend = json.loads(PENDING.read_text(encoding="utf-8"))
        b = client.messages.batches.retrieve(pend["id"])
        if b.processing_status != "ended":
            sys.exit(f"batch {b.id} still {b.processing_status}: {b.request_counts}")
        bad = []
        for r in client.messages.batches.results(b.id):
            href = pend["ids"][r.custom_id]
            if r.result.type != "succeeded":
                bad.append((href, r.result.type))
                continue
            inp, h = P[href]
            why = store(c, href, h, r.result.message, inp, usage)
            if why:
                bad.append((href, why))
        save(c)
        PENDING.unlink()
        print(f"stored {len(pend['ids']) - len(bad)}, rejected {len(bad)}")
        for x in bad[:30]:
            print("  ", *x)
    else:
        sys.exit(__doc__)
    # Opus 5.5: $4 / $20 per million input / output tokens, cache reads $0.20 (half of each through the batch)
    k = 0.5 if cmd == "collect" else 1.0
    cost = k * (usage.get("input_tokens", 0) * 4 + usage.get("cache_creation_input_tokens", 0) * 5
                + usage.get("cache_read_input_tokens", 0) * 0.2 + usage.get("output_tokens", 0) * 20) / 1e6
    print(f"tokens {usage}, about ${cost:.2f}")


if __name__ == "__main__":
    main()
