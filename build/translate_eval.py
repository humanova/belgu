"""Reliability test for machine-translating the Turkic Academy catalogue's Turkish into English.

  uv run python site/build/translate_eval.py sample            # stratified test set -> OUT/sample.json
  uv run python site/build/translate_eval.py run MODEL         # translate the set with a Gemini model (GEMINI_API_KEY)
  uv run python site/build/translate_eval.py check MODEL       # automatic checks -> OUT/check-MODEL.json

The source text is never replaced on the site; this only measures whether a model is good enough to offer an English
rendering next to it. Citations ("Yazıt Üzerinde Yapılan Çalışmalar") are bibliography and are not translated."""
import hashlib
import json
import os
import random
import re
import sqlite3
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(os.environ.get("TR_EVAL_OUT", Path(__file__).resolve().parent / ".cache" / "tr_eval"))
PROMPT_VERSION = "v3"

SHORT = ["Yazıtın materyali", "Yazıtın türü", "Yazıtın yazılış tekniği", "Yazıtın fiziki durumu", "Yazıtın dikildiği tarih",
         "Korunma teklifleri", "Yazıtın ölçütleri", "Harflerin büyüklüğü", "Yazıtın bugünkü yeri ve adresi",
         "Yazıtın ilk bulunduğu yerin adı"]
FIELD_EN = {"Yazıtın materyali": "material", "Yazıtın türü": "type of inscription", "Yazıtın yazılış tekniği": "writing technique",
            "Yazıtın fiziki durumu": "physical condition", "Yazıtın dikildiği tarih": "date of erection",
            "Korunma teklifleri": "protection status", "Yazıtın ölçütleri": "dimensions", "Harflerin büyüklüğü": "letter size",
            "Yazıtın bugünkü yeri ve adresi": "present location and address", "Yazıtın ilk bulunduğu yerin adı": "find place",
            "Yazıtın kısa içeriği": "short summary of the content", "arch": "archaeological-cultural setting",
            "reading": "Turkish translation of an Old Turkic inscription line"}

GLOSSARY = """damga -> tamga; balbal -> balbal; kurgan -> kurgan; anıt-külliye -> memorial complex; yazıt -> inscription;
satır -> line; yüz (of a stone) -> face; harf -> letter (sign); Köktürk harfli -> in Old Turkic runic script;
Eski Türk -> Old Turkic; Yenisey -> Yenisei; Orhon -> Orkhon; Tıva -> Tuva; Hakasya -> Khakassia; Altay -> Altai;
Moğolistan -> Mongolia; Rusya Federasyonu -> Russian Federation; Tabgaç -> Tabgach (China); kağan -> kagan; Kağanlık -> Kaganate;
beğ/bey -> beg; tigin/tegin -> tegin; epitafi -> epitaph; oyma -> carved; dövme -> pecked; çizme -> incised; kazıma -> scratched;
asır/yüzyıl -> century (Arabic ordinals: 8th–9th centuries); Koruma altında -> under protection; merhum -> the deceased;
Koço -> Qocho; Toyok -> Toyuq; Türgeş -> Türgesh; Tanrı (in inscription lines) -> Tengri;
bark / barık / barkın (Old Turkic barq) -> barq (funerary building) — never "bark" or "barkhan";
bediz -> bediz (carved figure, statue) — never "balbal"; kaz ayağı (damgası) -> goose-foot (tamga).
False friends in this corpus: han -> khan (never kagan); er -> man, warrior; er adı -> adult (heroic) name;
yufka -> thin; güvey -> son-in-law; kız gelin -> daughters and daughters-in-law;
doyamadım / bökmedim -> I did not have my fill of (them).
hanım / hatun / eş depend on the text type: in a translation of an inscription line (first person, rendering Old
Turkic qanïm) "hanım" -> my khan and "eşim" -> my companion(s); in descriptive prose and data fields (third person:
hanımı, hanımına, hanımından, "X adlı hanım", eşinden, hatununa) they mean wife / lady / the khatun — never "khan"."""

SYSTEM = f"""You translate Turkish text from the scholarly catalogue "Türk Bitig Yazıtları Kataloğu" (Turkic Academy) into
English for an academic website on Old Turkic runic inscriptions (Orkhon, Yenisei, Altai, Talas …).
Rules:
- Translate faithfully and concisely in neutral academic English. Add nothing, omit nothing, do not explain or comment.
- Keep unchanged: personal names, Old Turkic words and transcriptions (letters like ŋ ï γ ɣ č š), sigla (E 11, TB-331),
  numbers, units, dates, Roman numerals, bracket conventions ( ) [ ] / and question marks of the source.
- Names of finds and sites that are also ordinary Turkish words stay as given: "Ayna I Yazıtı" -> Ayna I Inscription,
  "Kemer Toka I", "Köpen Altın Kap II", "Köjeliig Hovu" (never Mirror, Belt Buckle, Golden Gate; never re-transliterate).
- A garbled or incomplete figure in the source is copied as it stands; never complete or correct it.
- Place names: use the established English form if one exists (Minusinsk, Tuva, Abakan), otherwise keep the Turkish
  spelling; translate generic words (nehri -> River, köyü -> village, bölgesi -> region, ilçesi -> district).
- Museum and institution names: translate into their usual English form if obvious, otherwise translate literally.
- Use this glossary: {GLOSSARY}
- Names and titles: strip every Turkish case, possessive or copula suffix and give the bare stem, never a half-stripped
  form: Tabgaç'a -> Tabgach; Tabgaç Kanga -> to the Tabgach Khan; İçrekiyim -> I am İçreki; Tutuk'u -> Tutuk.
  Rejoin words broken by a hyphen at a line break (Tar- kan -> Tarkan). Keep ı ŋ ç ş in names with no English form.
- Syntax: "X'e … yaptırdım / ettirdim" means "I had X do …" (X is the agent made to act, not a beneficiary).
  Translate idioms by sense, not word for word ("canını çok görmemek" -> to hold one's life cheap).
- Brackets are epigraphic markup: reproduce ( ) and [ ] exactly where the source has them, including partial
  restorations (s[avaşa] -> w[ar]); never add bracketed glosses, never move text into or out of brackets; if a fragment
  is unintelligible, translate it literally and leave it fragmentary.
- Translate Turkish descriptive words and quoted glosses too (no Turkish left in the English); render data-sheet noun
  strings as English list items ("El yazma kağıt" -> "Manuscript, paper").
- For a translation of an inscription line, keep its style (first person, laments, ellipses).
Return JSON: {{"items": [{{"id": "...", "en": "..."}}]}} with one item per input id, same ids, nothing else."""


def sample(seed=7, exclude=None):
    con = sqlite3.connect(f"file:{ROOT}/corpus/corpus.sqlite?mode=ro", uri=True)
    rows = con.execute("select work_id, title, metadata from works where work_id like 'turkicacademy:katalog:%'").fetchall()
    rnd = random.Random(seed)
    items, seen = [], set()
    if exclude:                                       # a holdout set: none of the texts used to tune the prompt
        seen |= {i["tr"] for i in json.loads(Path(exclude).read_text(encoding="utf-8"))}

    def ctx(wid, md):
        sh = md.get("sheet") or {}
        return {"siglum": wid.rsplit(":", 1)[-1], "name": sh.get("Yazıtın adı") or "", "date": sh.get("Yazıtın dikildiği tarih") or "",
                "type": sh.get("Yazıtın türü") or ""}

    def add(kind, wid, md, text, ref=None):
        t = re.sub(r"\s+", " ", text or "").strip()
        if not t or t in ("–", "-") or t in seen:
            return False
        seen.add(t)
        items.append({"id": f"s{len(items) + 1:03d}", "field": kind, "field_en": FIELD_EN.get(kind, kind), "find": ctx(wid, md),
                      "tr": t, **({"ref_en": ref} if ref else {})})
        return True
    parsed = [(w, ti, json.loads(m or "{}")) for w, ti, m in rows]
    rnd.shuffle(parsed)
    for f in SHORT:                                   # 3 distinct values of each short field
        n = 0
        for w, ti, md in parsed:
            if n < 3 and add(f, w, md, (md.get("sheet") or {}).get(f)):
                n += 1
    n = 0
    for w, ti, md in parsed:                          # 20 content summaries of varied length
        v = (md.get("sheet") or {}).get("Yazıtın kısa içeriği") or ""
        if n < 20 and 60 < len(v) < 1400 and add("Yazıtın kısa içeriği", w, md, v):
            n += 1
    n = 0
    for w, ti, md in parsed:                          # 8 archaeological settings with real prose
        v = next((x for k, x in (md.get("other_sections") or {}).items() if k.startswith("Yazıtın Bulunduğu Arkeolojik")), "") or ""
        if n < 8 and len(v) > 160 and add("arch", w, md, v):
            n += 1
    # 20 Turkish translations of inscription lines that bitig.kz also translated into English (an independent reference)
    dump = OUT.parent / "qa_after2" / "chunk1.txt"
    pairs = []
    if dump.exists():
        for blk in dump.read_text(encoding="utf-8").split("=== ")[1:]:
            fid = blk.split()[0]
            for r in re.split(r"\n (?=l\d+\n)", blk)[1:]:
                tr = dict(re.findall(r"TR\[(\w+)\] (.*)", r))
                if tr.get("t1") and tr.get("b") and 25 < len(tr["t1"]) < 160 and len(tr["b"]) < 160 and "…" not in tr["t1"][:3]:
                    pairs.append((fid, tr["t1"], tr["b"]))
    rnd.shuffle(pairs)
    n = 0
    for fid, t1, b in pairs:
        if n < 20 and add("reading", f"x:{fid.upper()}", {}, t1, ref=b):
            n += 1
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / os.environ.get("TR_SAMPLE", "sample.json")).write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    from collections import Counter
    print(len(items), "items:", dict(Counter(i["field"] for i in items)))


def call_gemini(model, items, key):
    payload = [{"id": i["id"], "field": i["field_en"], "inscription": f'{i["find"]["siglum"]} {i["find"]["name"]}'.strip(),
                "date": i["find"]["date"], "text": i["tr"]} for i in items]
    body = {"systemInstruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"role": "user", "parts": [{"text": json.dumps({"items": payload}, ensure_ascii=False)}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=180) as r:
        data = json.load(r)
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return {x["id"]: x["en"] for x in json.loads(text)["items"]}, data.get("usageMetadata", {})


def run(model):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        sys.exit("GEMINI_API_KEY is not set")
    items = json.loads((OUT / os.environ.get("TR_SAMPLE", "sample.json")).read_text(encoding="utf-8"))
    items = items[:int(os.environ["TR_LIMIT"])] if os.environ.get("TR_LIMIT") else items      # cost probe
    out, usage = {}, []
    for k in range(0, len(items), 12):               # small batches: one field type rarely bleeds into another
        batch = items[k:k + 12]
        for attempt in range(3):
            try:
                res, u = call_gemini(model, batch, key)
                out.update(res)
                usage.append(u)
                break
            except Exception as e:                   # noqa: BLE001
                print("retry", k, type(e).__name__, str(e)[:120])
                time.sleep(5 * (attempt + 1))
    res = [{**i, "en": out.get(i["id"], "")} for i in items]
    (OUT / f"run-{model}{os.environ.get('TR_TAG', '')}.json").write_text(json.dumps({"model": model, "prompt": PROMPT_VERSION,
                                                        "prompt_sha": hashlib.sha1(SYSTEM.encode()).hexdigest()[:10],
                                                        "usage": usage, "items": res}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{model}: {sum(1 for r in res if r['en'])}/{len(res)} translated; tokens in "
          f"{sum(u.get('promptTokenCount', 0) for u in usage)}, out {sum(u.get('candidatesTokenCount', 0) for u in usage)}, "
          f"thinking {sum(u.get('thoughtsTokenCount', 0) for u in usage)}")


TR_LETTERS = re.compile(r"\w*[ğışĞİŞ]\w*")                       # Turkish-only letters (case-sensitive on purpose)
TR_WORDS = re.compile(r"\b(ve|bir|olan|ile|için|yazıt\w*|bulun\w*|tarafından|olarak|değil)\b", re.I)


def check(model):
    d = json.loads((OUT / f"run-{model}{os.environ.get('TR_TAG', '')}.json").read_text(encoding="utf-8"))
    rep = []
    for i in d["items"]:
        src, en, flags = i["tr"], i["en"] or "", []
        if not en:
            flags.append("missing")
        nums_s, nums_e = sorted(re.findall(r"\d+(?:[.,]\d+)?", src)), sorted(re.findall(r"\d+(?:[.,]\d+)?", en))
        if nums_s != nums_e and [n.replace(",", ".") for n in nums_s] != [n.replace(",", ".") for n in nums_e]:
            flags.append(f"numbers {nums_s} -> {nums_e}")
        for pat in (r"\bTB-\d+", r"\bE ?\d+\b", r"\b(?:[IVX]{2,5}|V|X)\b"):     # not a lone "I" (English pronoun)
            if sorted(re.findall(pat, src)) != sorted(re.findall(pat, en)):
                flags.append(f"sigla/roman {pat}")
        for a, b in ("()", "[]"):
            if src.count(a) != en.count(a) or src.count(b) != en.count(b):
                flags.append(f"brackets {a}{b}")
        names = set(re.findall(r"\w*[ğışĞİŞ]\w*", src))                  # names kept from the source are fine
        left = [w for w in TR_LETTERS.findall(en) if w not in names] + TR_WORDS.findall(en)
        if left and i["field"] != "Yazıtın ilk bulunduğu yerin adı" and i["field"] != "Yazıtın bugünkü yeri ve adresi":
            flags.append(f"turkish left: {left[:4]}")
        r = len(en) / max(1, len(src))
        if r < 0.6 or r > 1.8:
            flags.append(f"length ratio {r:.2f}")
        rep.append({"id": i["id"], "field": i["field"], "flags": flags})
    bad = [r for r in rep if r["flags"]]
    (OUT / f"check-{model}.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{model}: {len(rep) - len(bad)}/{len(rep)} pass automatic checks")
    for r in bad:
        print(" ", r["id"], r["field"][:22], "|", "; ".join(r["flags"]))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "sample"
    {"sample": lambda: sample(int(sys.argv[2]) if len(sys.argv) > 2 else 7, sys.argv[3] if len(sys.argv) > 3 else None), "run": lambda: run(sys.argv[2]), "check": lambda: check(sys.argv[2])}[cmd]()
