"""Machine-translate the Turkic Academy catalogue's Turkish into English (cached; the Turkish stays the source of record).

  uv run python site/build/translate_catalogue.py plan          # count segments and estimate cost, no API calls
  uv run python site/build/translate_catalogue.py run           # translate what is not cached yet (GEMINI_API_KEY)

Segments come from the site's own loader (finds.load), so they match what the pages show:
  short  data-sheet values (material, type, places, holder …)           -> gemini-3.5-flash-lite (tested: as good as Pro)
  prose  content summary, archaeological setting                         -> gemini-3.5-flash
  line   Turkish translation of an inscription line, only for catalogue
         entries with no bitig.kz reading (bitig gives English)          -> gemini-3.5-flash
  (The first runs used gemini-3.1-pro-preview for prose and lines; the blind holdout scored it 4.79/5 against Flash's
  4.82 at about twice Flash's cost, mostly thinking tokens, so the rest uses Flash. Each cached line keeps its model.)
Not translated: the bibliography ("Yazıt Üzerinde Yapılan Çalışmalar"), names-only fields, numbers.
Cache: build/vendor/translations/en.jsonl, one line per segment: key, kind, field, tr, en, model, prompt, date.
Prompt and checks: translate_eval.py (prompt v2 tested blind on a holdout: Flash 4.82/5, Pro 4.79, Flash-Lite 4.60; v3 adds the
  fixes from a Haiku review of every entry: wife/khan by text type, barq, bediz, names kept, garbled figures)."""
import concurrent.futures as cf
import datetime
import hashlib
import json
import os
import re
import sys
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import translate_eval as te  # noqa: E402

CACHE = HERE / "vendor" / "translations" / "en.jsonl"
MODELS = {"short": "gemini-3.5-flash-lite", "prose": "gemini-3.5-flash", "line": "gemini-3.5-flash"}
BATCH = {"short": 20, "prose": 6, "line": 8}
# rough prices per million tokens (input, output incl. thinking), for the spending cap only
PRICE = {"gemini-3.5-flash-lite": (0.30, 2.5), "gemini-3.5-flash": (1.5, 9.0), "gemini-3.1-pro-preview": (2.0, 12.0)}
CAP = float(os.environ.get("TR_CAP_USD", "6"))
SKIP_FIELDS = {"Yazıtın katalog numarası", "Yazıtın yerel katalog numarası", "Yazıtın kısaltması", "Yazıtın satır sayısı",
               "Yazıtın bulunma tarihi", "Yazıt Üzerinde Yapılan Çalışmalar", "Yazıt Üzerine Yapılan Çalışmalar"}
PROSE_FIELDS = {"Yazıtın kısa içeriği"}


def key(kind, field, text):
    return hashlib.sha1(f"{kind}|{field}|{text}".encode()).hexdigest()[:16]


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def segments():
    """[{key, kind, field, field_en, tr, find}] from the site's loader, unique per (kind, field, text)."""
    import finds
    from common import DERIVED, connect, load_json
    links = load_json(DERIVED / "crosslinks.json", {})
    _, all_tb, _, _ = finds.load(connect(), links)
    with_bitig = {l["work_id"] for v in links.values() for l in v if l["source"] == "turkicacademy"}
    out, seen = [], set()

    def add(kind, field, text, f):
        t = norm(text)
        if not t or t in ("–", "-") or not re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]{3,}", t):
            return
        k = key(kind, field, t)
        if k in seen:
            return
        seen.add(k)
        sh = f.get("sheet") or {}
        out.append({"key": k, "kind": kind, "field": field, "field_en": te.FIELD_EN.get(field, field), "tr": t,
                    "find": {"siglum": f["id"], "name": sh.get("Yazıtın adı") or f.get("title") or "",
                             "date": sh.get("Yazıtın dikildiği tarih") or "", "type": sh.get("Yazıtın türü") or ""}})
    for wid, f in sorted(all_tb.items()):
        for fld, v in (f.get("sheet") or {}).items():
            if fld in SKIP_FIELDS or not isinstance(v, str):
                continue
            add("prose" if fld in PROSE_FIELDS else "short", fld, v, f)
        for fld, v in ((f.get("meta") or {}).get("other_sections") or {}).items():
            if fld.startswith("Yazıtın Bulunduğu Arkeolojik") and isinstance(v, str):
                add("prose", "arch", v, f)
        if wid not in with_bitig:
            for ln in f.get("lines") or []:
                if ln.get("tr"):
                    add("line", "reading", ln["tr"], f)
    return out


def load_cache():
    c = {}
    if CACHE.exists():
        for line in CACHE.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                c[r["key"]] = r
    return c


def plan():
    segs, cache = segments(), load_cache()
    from collections import Counter
    todo = [s for s in segs if s["key"] not in cache]
    est = 0.0
    for kind in ("short", "prose", "line"):
        ss = [s for s in todo if s["kind"] == kind]
        chars = sum(len(s["tr"]) for s in ss)
        tin = chars / 3.0 + 900 * (len(ss) / BATCH[kind] + 1)       # Turkish ~3 chars/token, + prompt per batch
        tout = chars / 3.2 * (1.0 if MODELS[kind].endswith("-lite") else 4.5)   # Flash and Pro think ~3.5-6x their output
        pi, po = PRICE[MODELS[kind]]
        est += tin / 1e6 * pi + tout / 1e6 * po
        print(f"{kind:6} {len(ss):5} segments  {chars:8,} chars  -> {MODELS[kind]}")
    print(f"total {len(segs)} segments, {len(todo)} not cached; estimated cost ≈ ${est:.2f} (cap ${CAP:.2f})")
    print(Counter(s["field"] for s in todo).most_common(12))
    return segs, todo


def run(redo=None):
    """Translate what is not cached; with redo (a set of keys) translate exactly those again (a later line wins)."""
    keyv = os.environ.get("GEMINI_API_KEY")
    if not keyv:
        sys.exit("GEMINI_API_KEY is not set")
    if redo:
        segs = segments()
        todo = [s for s in segs if s["key"] in redo]
        print(len(todo), "segments to redo")
    else:
        segs, todo = plan()
    lock, spent = threading.Lock(), [0.0]
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    orig = urllib.request.urlopen
    urllib.request.urlopen = lambda req, timeout=None: orig(req, timeout=600)
    today = datetime.date.today().isoformat()

    def work(kind, batch):
        if spent[0] >= CAP:
            return 0
        model = MODELS[kind]
        items = [{"id": s["key"], "field_en": s["field_en"], "find": s["find"], "tr": s["tr"]} for s in batch]
        for attempt in range(5):
            try:
                res, u = te.call_gemini(model, items, keyv)
                break
            except Exception as e:                                   # noqa: BLE001
                print("retry", kind, type(e).__name__, str(e)[:100], flush=True)
                time.sleep(30 * (attempt + 1) if "429" in str(e) else 5)   # rate limit: back off
        else:
            return 0
        pi, po = PRICE[model]
        cost = u.get("promptTokenCount", 0) / 1e6 * pi + (u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0)) / 1e6 * po
        n = 0
        with lock:
            spent[0] += cost
            with CACHE.open("a", encoding="utf-8") as fh:
                for s in batch:
                    en = (res.get(s["key"]) or "").strip()
                    if en:
                        fh.write(json.dumps({"key": s["key"], "kind": kind, "field": s["field"], "tr": s["tr"], "en": en, "model": model,
                                             "prompt": te.PROMPT_VERSION, "date": today}, ensure_ascii=False) + "\n")
                        n += 1
        return n
    jobs = []
    for kind in ("short", "prose", "line"):
        ss = [s for s in todo if s["kind"] == kind]
        jobs += [(kind, ss[i:i + BATCH[kind]]) for i in range(0, len(ss), BATCH[kind])]
    done = 0
    with cf.ThreadPoolExecutor(max_workers=int(os.environ.get("TR_WORKERS", "6"))) as ex:
        for fut in cf.as_completed([ex.submit(work, k, b) for k, b in jobs]):
            done += fut.result()
            if done and done % 100 < BATCH["short"]:
                print(f"  {done} translated, ≈ ${spent[0]:.2f}", flush=True)
    print(f"translated {done} segments this run; ≈ ${spent[0]:.2f} spent (estimate from token counts)")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "plan"
    if cmd == "redo":                                  # redo <file with one key per line>
        run({k.strip() for k in Path(sys.argv[2]).read_text().split() if k.strip()})
    else:
        {"plan": plan, "run": run}[cmd]()
