"""Name each single-language record (catalogue: Turkish; Uppsala and the register: English) in all four page languages.

  uv run python site/build/translate_names.py plan            # count, no API calls (needs a build first: .cache/names_todo.json)
  uv run python site/build/translate_names.py run [N]         # translate what is not cached (GEMINI_API_KEY); N = only the first N
  uv run python site/build/translate_names.py redo <keysfile> # translate those keys again (a later line wins)

bitig's own four-language names (en, tr from the catalogue, kk and ru Cyrillic) are the worked examples in the prompt,
so the new names follow the conventions the site already shows. Kazakh is Cyrillic, as on the rest of the Kazakh pages."""
import concurrent.futures as cf
import datetime
import json
import os
import random
import sys
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import names  # noqa: E402

PROVIDER = os.environ.get("NAMES_PROVIDER", "anthropic")          # "anthropic" (Claude Haiku 5.5) or "gemini"
MODEL = {"anthropic": "claude-haiku-5-5", "gemini": "gemini-3.5-flash"}[PROVIDER]
PRICE = {"anthropic": (0.10, 0.50), "gemini": (1.5, 9.0)}[PROVIDER]  # $ per million tokens in / out incl. thinking (cap only)
CAP = float(os.environ.get("TR_CAP_USD", "0.5"))
BATCH = 25
PROMPT_VERSION = "n4"

SYSTEM = """You give the names of Old Turkic runic inscriptions and inscribed objects in four languages for a scholarly
catalogue website: English (en), Turkish (tr), Kazakh in Cyrillic script (kk) and Russian (ru).

Each item has a source name in one language (src_lang: "tr" for the Turkic Academy catalogue, "en" for Uppsala's runiform
database and the register of runic finds), plus context (full title, other names, type, place, date, region).
Return the name in all four languages. Return the source-language name exactly as given.

Rules:
- Follow the conventions of the examples (real names from the same website): proper names (places, rivers, mountains,
  persons, titles) are transliterated into each language's usual scholarly form — English romanisation (kh, ch, sh, y),
  Turkish orthography (ç, ş, ğ, ı, ö, ü), Kazakh Cyrillic (with ә, ғ, қ, ң, ө, ұ, ү, һ, і), Russian Cyrillic.
- For well-known monuments and places use the established form in that language (e.g. Tonyukuk / Тоньюкук / Тоныкөк,
  Kültigin / Кюль-тегин / Күлтегін, Orkhon / Орхон, Yenisei / Енисей, Talas / Талас, Turfan / Турфан / Тұрпан,
  Irtysh / Иртыш / Ертіс, Shine Usu / Шине-Усу).
- Ordinary words that name the object or its kind are translated: Yazıtı/Yazıtları/Bitigtaşı (inscription, stele),
  El Yazması (manuscript), Ayna (mirror), Sikke (coin), Kap (vessel), Kemer Tokası (belt buckle), Kaya (rock), Taş (stone),
  Kurgan, Mezar (grave), Mağara (cave), Tamga. Keep it short, like the examples: the website's titles drop a bare
  "inscription" when the name is only "<place> Yazıtı" in Turkish (Çaa Hol I Yazıtı -> en "Chaa-Khol I", ru "Чаа-Хол I",
  kk "Чаа-Қол I", without "надпись"), but keep the object word when it is part of the name (Ayna V -> "Mirror V", "Зеркало V",
  "Айна V" in Kazakh since айна is the Kazakh word; Kuva Sikke I -> "Kuva coin I", "Монета из Кувы I", "Қува теңгесі I").
- Transliterate every letter of a proper name; never drop or merge syllables (Hirgisiin -> Khirgisiin / Хиргисийн,
  Hanangiin -> Khanangiin / Ханангийн).
- Every word of a proper name is capitalised (Хиргисин Овоо, Талийн Хөшөө, Иссык-Куль), but ordinary nouns stay lower case
  in all four languages, as in normal prose: Пещера Кумтура, Кумтура үңгірі, Хотанская палочка, Кутлуг-каган, Құтлық қаған.
  Russian puts the noun first when it is the head (Пещера Кумтура, Надпись на …), or uses an adjective (Турфанская рукопись I).
- Kazakh names use Kazakh words only (тас, жартас, қыш, ыдыс, теңге, айна, тұсау…), never Russian ones (черепица, путо).
- Russian names use the Russian alphabet only — never ө, ү, ә, ғ, қ, ң, ұ, һ, і. Write Mongolian ө as о/ё/е and ү as у/ю,
  as Russian publications do (Хөшөө Цайдам -> Хушо-Цайдам).
- Object words are translated even when the catalogue capitalises them like a name: Gümüş Tas I -> Silver Bowl I /
  Серебряная чаша I / Күміс тостаған I; Altın Kap -> gold vessel; Kemer Tokası -> belt buckle. English word order:
  "Inscription on a gold coin", not "Gold coin inscription".
- Titles stay short. Add a word for the monument's kind only when the source name has one other than a bare
  Yazıtı (Bitigtaşları -> stelae / стелы / бітіктастары); never add "Письменный памятник (стела)", "бітіктасы", "stele".
- Established forms: Kutlug -> Құтлық (kk), Кутлуг (ru); Tonyukuk / Tonıkuk -> Tonyukuk / Тоньюкук / Тоныкөк.
- Keep Roman and Arabic numerals, sigla and shelf marks exactly (E-45, TB-12, Or.8212 (76), U 5 (TM 342), Mainz 171, T II D 67).
- Do not invent places, persons or dates; do not add explanations, quotes or brackets that are not in the source.
- If a name is a description (as in the register: "Mingachevir 'runic' marks"), translate it as a description.

Output JSON only: {"items": [{"id": "...", "en": "...", "tr": "...", "kk": "...", "ru": "..."}]}"""


def examples(ex, n=60):
    random.Random(7).shuffle(ex)
    return ex[:n]


SCHEMA = {"type": "object", "additionalProperties": False, "required": ["items"],
          "properties": {"items": {"type": "array", "items": {
              "type": "object", "additionalProperties": False, "required": ["id", "en", "tr", "kk", "ru"],
              "properties": {k: {"type": "string"} for k in ("id", "en", "tr", "kk", "ru")}}}}}


def call_claude(items, ex):
    """Claude Haiku 5.5 through the Anthropic SDK (ANTHROPIC_API_KEY); rules and examples cached, JSON by schema."""
    import anthropic
    client = anthropic.Anthropic()
    r = client.messages.create(
        model=MODEL, max_tokens=16000,
        system=[{"type": "text", "text": SYSTEM},
                {"type": "text", "text": "Examples (real names from the website, en/tr/kk/ru):\n" + json.dumps(ex, ensure_ascii=False),
                 "cache_control": {"type": "ephemeral"}}],
        output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": json.dumps({"items": items}, ensure_ascii=False)}])
    if r.stop_reason != "end_turn":
        raise RuntimeError(f"stop_reason {r.stop_reason}")
    text = next(b.text for b in r.content if b.type == "text")
    u = r.usage
    cost = (u.input_tokens * PRICE[0] + (u.cache_creation_input_tokens or 0) * PRICE[0] * 1.25
            + (u.cache_read_input_tokens or 0) * PRICE[0] * 0.1 + u.output_tokens * PRICE[1]) / 1e6
    return {x["id"]: x for x in json.loads(text)["items"]}, cost


def call(items, ex, key):
    if PROVIDER == "anthropic":
        return call_claude(items, ex)
    body = {"systemInstruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"role": "user", "parts": [{"text": json.dumps({"examples": ex, "items": items}, ensure_ascii=False)}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=600) as r:
        data = json.load(r)
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    u = data.get("usageMetadata", {})
    cost = (u.get("promptTokenCount", 0) * PRICE[0] + (u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0)) * PRICE[1]) / 1e6
    return {x["id"]: x for x in json.loads(text)["items"]}, cost


def load():
    d = json.loads(names.TODO.read_text(encoding="utf-8"))
    return d["todo"], examples(d["examples"])


def plan():
    todo, ex = load()
    c = names._cache()
    left = [t for t in todo if t["key"] not in c]
    from collections import Counter
    print(f"{len(todo)} single-language records, {len(left)} not named yet; {len(ex)} bitig examples")
    print(Counter(t["src_lang"] for t in left))
    return todo, left, ex


def run(redo=None, limit=None):
    key = os.environ.get("GEMINI_API_KEY" if PROVIDER == "gemini" else "ANTHROPIC_API_KEY")
    if not key:
        sys.exit(("GEMINI_API_KEY" if PROVIDER == "gemini" else "ANTHROPIC_API_KEY") + " is not set")
    todo, left, ex = plan()
    if redo:
        left = [t for t in todo if t["key"] in redo]
    out_path = Path(os.environ["NAMES_OUT"]) if os.environ.get("NAMES_OUT") else names.CACHE   # a trial run writes elsewhere
    if limit:
        left = left[:limit]
    today = datetime.date.today().isoformat()
    lock, spent, done = threading.Lock(), [0.0], [0]
    names.CACHE.parent.mkdir(parents=True, exist_ok=True)

    def work(batch):
        if spent[0] >= CAP:
            return
        items = [{"id": t["key"], **{k: v for k, v in t.items() if k not in ("key", "fid")}} for t in batch]
        for attempt in range(5):
            try:
                res, cost = call(items, ex, key)
                break
            except Exception as e:                       # noqa: BLE001
                print("retry", type(e).__name__, str(e)[:100], flush=True)
                time.sleep(30 * (attempt + 1) if "429" in str(e) else 5)
        else:
            return
        with lock:
            spent[0] += cost
            with out_path.open("a", encoding="utf-8") as fh:
                for t in batch:
                    r = res.get(t["key"])
                    if not r or not all((r.get(L) or "").strip() for L in names.LANGS):
                        continue
                    out = {L: names.clean(r[L]) for L in names.LANGS}
                    out[t["src_lang"]] = t["src"]                 # the source name stays exactly as the source gives it
                    fh.write(json.dumps({"key": t["key"], "fid": t["fid"], "src_lang": t["src_lang"], "src": t["src"], **out,
                                         "model": MODEL, "prompt": PROMPT_VERSION, "date": today}, ensure_ascii=False) + "\n")
                    done[0] += 1
    batches = [left[i:i + BATCH] for i in range(0, len(left), BATCH)]
    with cf.ThreadPoolExecutor(max_workers=int(os.environ.get("TR_WORKERS", "4"))) as exr:
        list(exr.map(work, batches))
    print(f"named {done[0]} of {len(left)}; ≈ ${spent[0]:.2f} spent (estimate from token counts)")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "plan"
    if cmd == "run":
        run(limit=int(sys.argv[2]) if len(sys.argv) > 2 else None)
    elif cmd == "redo":
        run(redo={k.strip() for k in Path(sys.argv[2]).read_text().split() if k.strip()})
    else:
        plan()
