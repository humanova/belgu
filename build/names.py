"""Record names in the page language for records whose source names them in one language only
(Turkic Academy catalogue: Turkish; Uppsala and the register: English). bitig objects already have
en/kk/ru names from bitig and the catalogue's Turkish name, so they are left alone and serve as examples.

The build writes the work list (.cache/names_todo.json); translate_names.py fills
vendor/translations/names.jsonl, one line per record: {key, fid, src_lang, src, en, tr, kk, ru, model, date}.
A later line for the same key wins (a re-run or a hand correction). The source name stays visible on the page."""
import hashlib
import json
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = HERE / "vendor" / "translations" / "names.jsonl"
TODO = HERE / ".cache" / "names_todo.json"
LANGS = ("en", "tr", "kk", "ru")
_C = None


def key(fid, src):
    return hashlib.sha1(f"{fid}|{src}".encode()).hexdigest()[:16]


def _cache():
    global _C
    if _C is None:
        _C = {}
        if os.environ.get("KAM_NO_MT") or not CACHE.exists():
            return _C
        for line in CACHE.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            _C[r["key"]] = r
    return _C


def _src(F):
    """(source language, source name, context) for a record named in one language only, else None."""
    if F["kind"] == "tb":
        f = F["f"]
        sh = f.get("sheet") or {}
        return "tr", F["name"]["tr"], {"full_title": f.get("title") or "", "other_names": sh.get("Yazıtın diğer adlandırmaları") or "",
                                        "type": sh.get("Yazıtın türü") or "", "place": f.get("place") or "",
                                        "date": sh.get("Yazıtın dikildiği tarih") or ""}
    if F["kind"] in ("u", "a") or (F["kind"] not in ("bitig", "x") and F.get("f")):
        f = F["f"]
        return "en", F["name"]["en"], {"other_names": f.get("alt") or "", "place": (F.get("loc") or {}).get("label") or "",
                                        "type": (f.get("datasheet") or {}).get("Object type") or ""}
    if F["kind"] == "x":
        row = F.get("reg") or {}
        return "en", F["name"]["en"], {"other_names": row.get("other_names") or "", "place": row.get("site") or "",
                                        "type": row.get("object_type") or "", "date": row.get("date_text") or ""}
    return None


SHELF = re.compile(r"\b(?:Or\.?\s?\d|OR\.\s?\d|U\s?\d|TM\s?\d|Mainz\s?\d|MIK\s|T\s?[IV]+\s?[A-Z])")
MS_PLACE = {"Turfan": ("Turfan", "Тұрпан", "Турфанская"), "Toyok": ("Toyok", "Тойок", "Тойокская"),
            "Dunhuan": ("Dunhuang", "Дунхуан", "Дуньхуанская"), "Dunhuang": ("Dunhuang", "Дунхуан", "Дуньхуанская"),
            "Miran": ("Miran", "Миран", "Миранская"), "Kara Hoca": ("Kara-Khoja", "Қарақожа", "Караходжинская")}


def _shelf_short(en):
    m = re.match(r"^(Mainz \d+|U \d+|MIK III \d+|TM \d+|O[Rr]\.\s?8212\s?\(\d+)", (en or "").strip())
    return (m.group(1) + (")" if "(" in m.group(1) else "")).replace("OR.", "Or.") if m else None


def readable_bitig(recs):
    """bitig manuscripts whose en/kk/ru name is a bare shelf mark ('U 5 (TM 342)') get the catalogue's readable name
    (Turfan El Yazması II -> Turfan manuscript II), translated by rule; the shelf mark stays among the other names."""
    hits = []
    for F in recs:
        if F["kind"] != "bitig":
            continue
        n, tr = F["name"], F["name"].get("tr") or ""
        if not SHELF.search(n.get("en") or ""):
            continue
        m = re.match(r"^(.+?) El Yazması(?: ([IVXL]+))?$", tr.strip())
        if m and m.group(1) in MS_PLACE:
            en_p, kk_p, ru_adj = MS_PLACE[m.group(1)]
            num = f" {m.group(2)}" if m.group(2) else ""
            new = {"en": f"{en_p} manuscript{num}", "kk": f"{kk_p} қолжазбасы{num}", "ru": f"{ru_adj} рукопись{num}"}
        elif tr.strip() == "Irk Bitig Fal Kitabı":
            new = {"en": "Irk Bitig, the Book of Omens", "kk": "«Ырық бітіг» қолжазба кітабы", "ru": "Ирк битиг, Книга гаданий"}
        else:
            continue
        hits.append((F, new, _shelf_short(n.get("en"))))
    seen = {}
    for F, new, sh in hits:
        seen.setdefault(new["en"], []).append(F)
    for F, new, sh in hits:
        if len(seen[new["en"]]) > 1 and sh:          # several manuscripts share the catalogue name: add the shelf mark
            new = {L: f"{v} ({sh})" for L, v in new.items()}
        for L, v in new.items():
            if SHELF.search(F["name"].get(L) or "") or L == "en":
                F["name"][L] = v
    return len(hits)


def apply(recs):
    """Write the work list and put cached names on the records (F['name'][lang], F['name_mt'] = the cache record)."""
    todo, examples, c = [], [], _cache()
    for F in recs:                                  # the sources' own names, for matching (Commons files, search aliases)
        F.setdefault("names_orig", dict(F["name"]))
    n_readable = readable_bitig(recs)
    for F in recs:
        if F["kind"] == "bitig":
            n = F["name"]
            if len({n[L] for L in LANGS}) == 4 and len(examples) < 400:
                examples.append({L: n[L] for L in LANGS})
            continue
        s = _src(F)
        if not s or not s[1]:
            continue
        lang, src, ctx = s
        k = key(F["fid"], src)
        todo.append({"key": k, "fid": F["fid"], "siglum": F["siglum"], "src_lang": lang, "src": src, "region": F["region"],
                     **{a: b for a, b in ctx.items() if b}})
        r = c.get(k)
        if r:
            F["name_src"] = (lang, src)
            F["name_mt"] = r
            for L in LANGS:
                if L != lang and (r.get(L) or "").strip():
                    F["name"][L] = r[L].strip()
    TODO.parent.mkdir(parents=True, exist_ok=True)
    TODO.write_text(json.dumps({"todo": todo, "examples": examples}, ensure_ascii=False, indent=0), encoding="utf-8")
    return sum(1 for F in recs if F.get("name_mt")) + n_readable, len(todo) + n_readable


def label(r, lang):
    """Shown on the page without the model name (it stays in names.jsonl)."""
    sl = r.get("src_lang")
    frm = {"en": {"tr": "from the Turkish", "en": "from the English"}, "tr": {"tr": "Türkçeden", "en": "İngilizceden"},
           "kk": {"tr": "түрік тілінен", "en": "ағылшын тілінен"}, "ru": {"tr": "с турецкого", "en": "с английского"}}[lang].get(sl, sl)
    fix = {"en": " · corrected after review", "tr": " · gözden geçirilerek düzeltildi", "kk": " · тексеріліп түзетілді",
           "ru": " · исправлено после проверки"}[lang] if "corrected" in r.get("model", "") else ""
    return {"en": f"Name translated by machine {frm} · {r['date']}{fix}",
            "tr": f"Ad makine çevirisidir ({frm}) · {r['date']}{fix}",
            "kk": f"Атауы машиналық аударма ({frm}) · {r['date']}{fix}",
            "ru": f"Название — машинный перевод ({frm}) · {r['date']}{fix}"}[lang]


def clean(s):
    return re.sub(r"\s+", " ", s or "").strip()
