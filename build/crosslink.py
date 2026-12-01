"""Cross-link bitig objects to the same monuments in other corpus sources.

Targets: Turkic Academy catalogue works (`turkicacademy:katalog:*`), runiform works, VATEC works.
Methods, in order of trust:
  manual   - site/build/crosslinks_manual.json (checked by hand; can also veto auto links)
  code     - shared identifier: Yenisei E-number, Turfan shelf mark (Mainz/U/Or.8212/TM), Talas number
  name     - normalised-name match (same roman numeral, compatible region, similarity >= threshold)
Output: site/derived/crosslinks.json  {oid: [{work_id, source, method, score, evidence}]}
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher

if __package__ in (None, ""):
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from common import CACHE, DERIVED, SITE, connect, dump_json, load_json  # noqa: E402

MANUAL = SITE / "build" / "crosslinks_manual.json"

CYR = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюяәғқңөұүһі",
               ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t", "u", "f",
                "kh", "ts", "ch", "sh", "shch", "", "y", "", "e", "yu", "ya", "a", "g", "k", "ng", "o", "u", "u", "h", "i"]))
LAT = {"ç": "ch", "č": "ch", "ş": "sh", "š": "sh", "ı": "y", "ï": "y", "ğ": "g", "γ": "g", "ŋ": "ng", "ö": "o", "ü": "u",
       "ä": "a", "â": "a", "é": "e", "ž": "zh", "j": "y", "w": "v", "q": "k"}
STOP = set("""the a of and in on inscription inscriptions text texts runic memorial complex stele stela stone rock yazit yazitlari
yazitlar yaziti bitigtas bitigtasi bitigtaslari bitigi bitig turik turk turkic old monument monuments complex kesheni keshen
gurypyk ghuryptyk nadpis nadpisi pamyatnik kompleks pominalnyy translation perevod side face lines line kazakh tilinde
sozbe soz salystyrmasy matini mateni tasy tas sandyktas kultik kultu el yazmasi elyazmasi manuscript fragment seite vorderseite
rueckseite recto verso kaya kayadaki uzerindeki""".split())
ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10, "xi": 11, "xii": 12,
         "xiii": 13, "xiv": 14, "xv": 15, "xvi": 16, "xvii": 17, "xviii": 18, "xix": 19, "xx": 20, "xxi": 21, "xxii": 22,
         "xxiii": 23, "xxiv": 24, "xxv": 25, "xxvi": 26, "xxvii": 27, "xxviii": 28, "xxix": 29, "xxx": 30, "xxxi": 31}
# catalogue volume -> compatible bitig sections
VOL_REGIONS = {"i-cilt-i-bolum": {"Orhon"}, "i-cilt-ii-bolum": {"Orhon", "Turfan"},
               "ii-cilt": {"Talas", "Kazakstan", "Fergana", "Altai"}, "iii-cilt-i-bolum": {"Altai", "Yenisei"},
               "iii-cilt-ii-bolum": {"Yenisei"}}
RUNIFORM_REGIONS = {"Yenisei"}


def translit(s: str) -> str:
    # roman numerals typed with Cyrillic look-alikes (ХІV) -> Latin before lowercasing
    s = re.sub(r"\b[IVXІХ]+\b", lambda m: m.group(0).replace("Х", "X").replace("І", "I"), s or "")
    s = s.lower()
    s = "".join(CYR.get(ch, ch) for ch in s)
    s = "".join(LAT.get(ch, ch) for ch in s)
    s = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in s if not unicodedata.combining(ch))


STOP |= {translit(x) for x in """yazıtı yazıtları yazıtlar yazıt bitigtaşı bitigtaşları bitigtaş kaya kayadaki el yazması
anıt külliyesi külliye taşı üzerindeki надпись надписи памятник стела бітіктасы бітіктас жартастағы мәтін мәтіні жазуы""".split()}
SYN = {"jalbak": "kalbak", "yalbak": "kalbak", "zhalpak": "kalbak", "yalpak": "kalbak", "kalbaktash": "kalbak",
       "bichiktoo": "bichiktu", "bichikty": "bichiktu", "bichigt": "bichigt", "bum": "boom", "bom": "boom", "mendur": "mondur",
       "myondyur": "mondur", "mondyur": "mondur", "tash": "tas", "dash": "tas", "khol": "hol", "chaa": "chaa", "uyk": "uyuk",
       "kultegin": "kultegin", "kul": "kul", "tonyukuk": "tonykuk", "tonykuk": "tonykuk", "tunyukuk": "tonykuk",
       "khoyto": "hoyto", "khar": "har", "khanui": "hanuy", "khanuy": "hanuy", "kh": "h"}


def tokens(s: str):
    s = re.sub(r"^\s*\d+\s+(?=\D)", "", s or "")       # bitig Altai names start with a list number
    t = re.findall(r"[a-z]+|\d+", translit(s))
    t = [SYN.get(x, x) for x in t]
    t = [("h" + x[2:]) if x.startswith("kh") else x for x in t]
    return [x for x in t if x not in STOP]


def romans(toks):
    """Numbers in a name (roman or arabic), e.g. 'Uybat III' -> {3}."""
    return {ROMAN[t] if t in ROMAN else int(t) for t in toks if t in ROMAN or (t.isdigit() and len(t) <= 2)}


def stem(toks):
    return " ".join(t for t in toks if t not in ROMAN and not t.isdigit())


# ------------------------------------------------------------------ identifiers
def e_numbers(s: str):
    return {int(n) for n in re.findall(r"(?<![A-Za-zА-Яа-яё])[EЕeе]\s*[-–‑]?\s*(\d{1,3})(?![\d.,])", s or "")}


def shelfmarks(s: str):
    s = s or ""
    out = set()
    out |= {f"mainz{int(n)}" for n in re.findall(r"Mainz\s*0*(\d+)", s, re.I)}
    out |= {f"u{int(n)}" for n in re.findall(r"(?<![A-Za-z])U\s*0*(\d{2,4})(?!\d)", s)}
    out |= {f"or8212/{int(n)}" for n in re.findall(r"Or\.?\s*8212\s*[/(]\s*(\d+)", s, re.I)}
    out |= {f"tm{int(n)}" for n in re.findall(r"\bTM\s*(\d+)", s)}
    return out


def talas_no(s: str):
    s = s or ""
    out = {ROMAN[r.lower()] for r in re.findall(r"Talas\s+([IVX]+)\b", s, re.I) if r.lower() in ROMAN}
    out |= {ROMAN[r.lower()] for r in re.findall(r"Талас\s+([IVX]+)\b", s) if r.lower() in ROMAN}
    return out


def bitig_names(o: dict, dbtitle: str):
    names = [v for k, v in o["names"].items() if v]
    for L, d in o["definition"].items():
        m = re.search(r"<h3>(?:Names|Атаулары|Атауы|Названия|Название)</h3><p>(.*?)</p>", d["html"])
        if m:
            names.append(re.sub(r"<[^>]+>|\d+(?=</a>)", "", m.group(1)))
    names.append(dbtitle or "")
    return names


def run():
    con = connect()
    objs = load_json(CACHE / "bitig_objects.json")["objects"]
    titles = dict(con.execute("select work_id, title from works where source_id='bitig'"))
    cat = []
    for wid, title, alt, md in con.execute(
            "select work_id, title, alt_names, metadata from works where work_id like 'turkicacademy:katalog:%'"):
        m = json.loads(md or "{}")
        sh = m.get("sheet", {})
        idtext = " ; ".join(x for x in [title, alt, sh.get("Yazıtın kısaltması"), sh.get("Yazıtın yerel katalog numarası"),
                                        sh.get("Yazıtın katalog numarası")] if x)
        cat.append({"work_id": wid, "source": "turkicacademy", "vol": m.get("volume"), "title": title, "alt": alt,
                    "names": [x for x in [title, alt] if x], "idtext": idtext,
                    "e": {int(n) for n in re.findall(r"(?<![A-Za-z])E\s*[-–]?\s*(\d{1,3})(?!\d)",
                                                      " ".join(x for x in [sh.get("Yazıtın yerel katalog numarası"),
                                                                           sh.get("Yazıtın katalog numarası"), alt or ""] if x))},
                    "shelf": shelfmarks(idtext), "talas": talas_no(title) | {
                        int(n) for n in re.findall(r"^[TТ]\s*(\d+)$", (sh.get("Yazıtın kısaltması") or "").strip())}})
    runi = []
    for wid, title, alt in con.execute("select work_id, title, alt_names from works where source_id='runiform'"):
        runi.append({"work_id": wid, "source": "runiform", "title": title, "names": [title] + ([alt] if alt else []),
                     "e": {int(n) for n in re.findall(r"E-(\d+)", alt or "")}, "shelf": set(), "talas": set()})
    vatec = [{"work_id": w, "source": "vatec", "title": t} for w, t in con.execute(
        "select work_id, title from works where source_id='vatec'")]

    manual = {k: v for k, v in (load_json(MANUAL, {}) or {}).items() if not k.startswith("_")}
    out, report = {}, defaultdict(list)
    for oid, o in objs.items():
        sec = o["section"]
        names = bitig_names(o, titles.get(o["work_id"]))
        alltext = " ; ".join(names)
        en, sm, tn = e_numbers(" ; ".join(names[:8])), shelfmarks(alltext), talas_no(alltext)
        links = {}

        def add(t, method, score, ev):
            old = links.get(t["work_id"])
            if not old or score > old["score"]:
                links[t["work_id"]] = {"work_id": t["work_id"], "source": t["source"], "title": t["title"],
                                       "method": method, "score": round(score, 2), "evidence": ev}

        for t in cat + runi:
            if t["source"] == "turkicacademy" and sec not in VOL_REGIONS.get(t["vol"], set()):
                continue
            if t["source"] == "runiform" and sec not in RUNIFORM_REGIONS:
                continue
            if sec == "Yenisei" and en and t["e"] & en:
                add(t, "code", 1.0, f"E-number {sorted(t['e'] & en)}")
            if sec == "Turfan" and sm and t["shelf"] & sm:
                add(t, "code", 1.0, f"shelf mark {sorted(t['shelf'] & sm)}")
            if sec == "Talas" and tn and t["talas"] & tn and "talas" in translit(t["title"]):
                add(t, "code", 0.95, f"Talas {sorted(t['talas'] & tn)}")
        # name matching (only if no code link to that source)
        btoks = [tokens(n) for n in names if n]
        cands = []
        for t in cat + runi:
            if t["work_id"] in links:
                continue
            if t["source"] == "turkicacademy" and sec not in VOL_REGIONS.get(t["vol"], set()):
                continue
            if t["source"] == "runiform" and sec not in RUNIFORM_REGIONS:
                continue
            if sec in ("Yenisei", "Turfan") and (en or sm) and (t["e"] or t["shelf"]):
                continue   # both sides have identifiers and they differ
            best = (0, "")
            for tn_ in t["names"]:
                tt = tokens(tn_)
                st = stem(tt)
                if len(st) < 4:
                    continue
                for bt in btoks:
                    sb = stem(bt)
                    if len(sb) < 4 or romans(bt) != romans(tt):
                        continue
                    r = SequenceMatcher(None, sb, st).ratio()
                    if r > best[0]:
                        best = (r, f"name '{' '.join(bt)}' ~ '{' '.join(tt)}'")
            if best[0] >= 0.84:
                cands.append((best[0], t, best[1]))
        # keep only the best name match per source (ties kept)
        for src in ("turkicacademy", "runiform"):
            cs = [c for c in cands if c[1]["source"] == src]
            if cs:
                top = max(c[0] for c in cs)
                for sc, t, ev in cs:
                    if sc >= top - 1e-9:
                        add(t, "name", sc, ev)
        # manual
        man = manual.get(oid, {})
        def resolve(w):
            if w.startswith("TB-"):
                return next((x for x in cat if x["work_id"].endswith(":" + w)), None)
            return next((x for x in cat + runi + vatec if x["work_id"] == w), None)

        for w in man.get("add", []):
            t = resolve(w)
            wid = t["work_id"] if t else w
            if t:
                links[wid] = {"work_id": wid, "source": t["source"], "title": t["title"], "method": "manual", "score": 1.0,
                              "evidence": man.get("note", "checked by hand")}
        for w in man.get("veto", []):
            t = resolve(w)
            if t:
                links.pop(t["work_id"], None)
        out[oid] = sorted(links.values(), key=lambda x: (-x["score"], x["work_id"]))
        report[sec].append((oid, o["names"].get("en") or o["names"].get("kk"), [(l["work_id"].split(":")[-1], l["method"], l["score"]) for l in out[oid]]))
    dump_json(DERIVED / "crosslinks.json", out, indent=1)
    n = sum(1 for v in out.values() if v)
    print(f"objects with >=1 cross-link: {n} / {len(out)}")
    return out, report


if __name__ == "__main__":
    out, report = run()
    if "-v" in sys.argv:
        for sec, rows in report.items():
            print("==", sec)
            for r in rows:
                print(" ", r)
