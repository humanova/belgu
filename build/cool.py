"""Rank the inscription drawings for the About page: Claude looks at each record's lead drawing and rates how striking
and surprising it is to a curious reader. Run after a build:

    uv run --with anthropic --with pillow python site/build/cool.py

Candidates are the records whose lead image is a drawing (dist/idx/map-en.json "th"); the answers are cached in
build/.cache/cool.json (score, kind, reason, model, date, image hash), and only new or changed drawings are sent again.
build.py shows the best ones beside the About text. Needs ANTHROPIC_API_KEY.
"""
from __future__ import annotations

import base64
import datetime
import hashlib
import io
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
DIST = HERE.parent / "dist"
CACHE = HERE / ".cache" / "cool.json"
MODEL = "claude-opus-5-5"

PROMPT = """This is the main drawing of one Old Turkic runic inscription in a scholarly catalogue (a tracing or line \
drawing of a stele, rock face, coin, vessel, mirror, bone plate, manuscript …). The catalogue's About page will show a \
column of the most striking drawings to make a curious reader want to explore.

Rate the drawing's "coolness and surprise": striking imagery (riders, animals, deer, faces, tamgas, scenes), unusual \
objects or shapes (coins, mirrors, jugs, spindle whorls, bone plates, belt plaques), elegant clear line work, a \
composition that holds at a width of about 320 pixels. Rate low: plain rectangles with only a few signs, faint or \
blurred scans, pages with printed text, scale bars, several unrelated objects crowded together, photographs rather \
than drawings, or anything hard to read small.

Answer with JSON only: {"score": 1-10, "kind": "two or three words for the object", "clean": true if it is a clean \
drawing that would look good on its own, "why": "one short sentence"}"""

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["score", "kind", "clean", "why"],
          "properties": {"score": {"type": "integer"}, "kind": {"type": "string"}, "clean": {"type": "boolean"}, "why": {"type": "string"}}}


def candidates():
    m = json.loads((DIST / "idx" / "map-en.json").read_text(encoding="utf-8"))["finds"]
    lead = {x["href"]: x["lead"] for x in json.loads((DIST / "idx" / "finds.json").read_text(encoding="utf-8"))}
    return {x["h"]: lead[x["h"]] for x in m if x.get("th") and lead.get(x["h"])}


def encoded(path: Path):
    im = Image.open(path).convert("RGB")
    im.thumbnail((640, 640))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()


def rate(client, path: Path):
    msg = client.messages.create(
        model=MODEL, max_tokens=2000, output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": encoded(path)}},
            {"type": "text", "text": PROMPT}]}])
    return msg


def main():
    import anthropic
    client = anthropic.Anthropic()
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    todo = []
    for href, img in candidates().items():
        p = DIST / img.split("?")[0]
        if not p.exists():
            continue
        h = hashlib.sha1(p.read_bytes()).hexdigest()[:16]
        if (cache.get(href) or {}).get("hash") != h:
            todo.append((href, img, p, h))
    print(f"{len(todo)} drawings to rate")
    usage = {"in": 0, "out": 0}

    def one(item):
        href, img, p, h = item
        try:
            return item, rate(client, p)
        except Exception as e:  # noqa: BLE001
            return item, e

    with ThreadPoolExecutor(8) as ex:
        for (href, img, p, h), msg in ex.map(one, todo):
            if isinstance(msg, Exception):
                print("  failed", href, msg)
                continue
            usage["in"] += msg.usage.input_tokens
            usage["out"] += msg.usage.output_tokens
            try:
                ans = json.loads(next(b.text for b in msg.content if b.type == "text"))
            except (StopIteration, json.JSONDecodeError):
                print("  no answer", href)
                continue
            cache[href] = {"hash": h, "image": img.split("?")[0], "model": MODEL, "date": datetime.date.today().isoformat(), **ans}
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print(f"rated {len(cache)}; tokens in {usage['in']} out {usage['out']}, about ${(usage['in'] * 4 + usage['out'] * 20) / 1e6:.2f}")


if __name__ == "__main__":
    main()
