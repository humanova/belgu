"""Build the Belgü static site into site/dist/ from the corpus (read-only).

    uv run python site/build/build.py            # full build
    uv run python site/build/build.py --no-media # skip image copying / PDF photo extraction

Steps: runic mapping -> bitig extraction -> cross-links -> media -> pages + search index ->
site/MISSING.md.  Nothing outside site/ is written.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bitig_extract  # noqa: E402
import cards  # noqa: E402
import bwpick  # noqa: E402
import crosslink  # noqa: E402
import finds  # noqa: E402
import geo  # noqa: E402
import glyphs  # noqa: E402
import litfix  # noqa: E402
import mt  # noqa: E402
import names  # noqa: E402
import supplements  # noqa: E402
import whereabouts  # noqa: E402
import wordalign  # noqa: E402
import rowalign  # noqa: E402
import media  # noqa: E402
import records  # noqa: E402
import review_items  # noqa: E402
import runic  # noqa: E402
from common import AUDIT, CACHE, DERIVED, DIST, MIRROR_REL, ROOT, SITE, connect, dump_json, load_json  # noqa: E402
from i18n import (HTML_LANG, LANG_LABEL, LANG_NAMES, LANGS, REGION_ORDER, REGIONS, SHEET_LABELS, SITE_NAME, SITE_RUNIC, t)

SRC = SITE / "src"
BUILD_TIME = time.strftime("%Y-%m-%d")


def esc(s):
    return escape(s or "", quote=True)


HOMO = str.maketrans("аеорсухіїјӏ", "aeopcyxiiji")   # Cyrillic look-alikes that occur inside Latin transcriptions


def fold(s: str) -> str:
    s = (s or "").lower().translate(HOMO).replace("ı", "i").replace("ŋ", "n").replace("γ", "g").replace("ɣ", "g").replace("ä", "a")
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c))


# =============================================================================== data
class Data:
    pass


def load(con, objects, links):
    D = Data()
    D.objects = objects
    D.links = links
    D.sources = {r[0]: {"name": r[1], "url": r[2], "licence": r[3]} for r in
                 con.execute("select source_id, name, url, licence from sources")}
    # bitig lines
    D.lines = defaultdict(list)
    for (rid, wid, loc, seq, orig, tc, tr, trl, extra, raw, rloc, url, ret, ed) in con.execute(
            "select record_id, work_id, locator, seq, original_script, transcription, translation, translation_lang, extra, "
            "raw_path, raw_locator, url, retrieved_at, edition from records where source_id='bitig' and "
            "unit_type='inscription_line' order by work_id, seq"):
        ex = json.loads(extra or "{}")
        u, status, bad, words = runic.convert(orig)
        trs = dict(ex.get("translations") or ({trl: tr} if tr else {}))
        D.lines[wid].append({"rid": rid, "no": (loc or "").replace("line ", ""), "seq": seq, "orig": orig, "tc": finds.latin_tc(tc or ""),
                             "tr": trs, "notes": ex.get("notes") or {},
                             "raw": raw, "url": url, "ret": ret, "edition": ed, "u": u, "status": status, "bad": bad,
                             "words": words, "other_src": ex.get("other_lang_sources") or {}})
    repair_bitig_translations(D)
    for ls in D.lines.values():
        for x in ls:
            if x["tr"].get("en"):
                x["tr"]["en"] = finds.latin_tc(x["tr"]["en"])
            for L in [L for L, v in x["tr"].items() if v and finds.same_text(v, x["tc"])]:
                del x["tr"][L]
    # ethno dictionary
    D.dict = []
    for rid, hw, gloss, raw, url, ret in con.execute(
            "select record_id, headword, gloss, raw_path, url, retrieved_at from records where source_id='bitig' and unit_type='dict_entry'"):
        try:
            g = json.loads(gloss or "{}")
        except json.JSONDecodeError:
            g = {"en": gloss}
        D.dict.append({"rid": rid, "hw": hw or "", "g": g, "raw": raw, "url": url, "ret": ret})
    # linked works
    wids = {l["work_id"] for v in links.values() for l in v}
    D.works, D.wlines = {}, defaultdict(list)
    if wids:
        q = ",".join("?" * len(wids))
        for wid, sid, title, alt, dt, df, dto, place, url, raw, md in con.execute(
                f"select work_id, source_id, title, alt_names, date_text, date_from, date_to, place, url, raw_path, metadata "
                f"from works where work_id in ({q})", list(wids)):
            D.works[wid] = {"work_id": wid, "source": sid, "title": title, "alt": alt, "date_text": dt, "date_from": df,
                            "date_to": dto, "place": place, "url": url, "raw": raw, "meta": json.loads(md or "{}")}
        for (rid, wid, loc, seq, ed, orig, tl, tc, tr, trl, raw, rloc, url, extra) in con.execute(
                f"select record_id, work_id, locator, seq, edition, original_script, transliteration, transcription, translation, "
                f"translation_lang, raw_path, raw_locator, url, extra from records where work_id in ({q}) and "
                f"unit_type in ('inscription_line','text_line') order by work_id, seq", list(wids)):
            D.wlines[wid].append({"rid": rid, "loc": loc or "", "seq": seq, "edition": ed, "orig": orig, "tl": finds.latin_tc(tl), "tc": finds.latin_tc(tc),
                                  "tr": tr, "trl": trl, "raw": raw, "rloc": rloc, "url": url, "extra": json.loads(extra or "{}")})
    return D


# =============================================================================== helpers
FACE_RE = re.compile(r"^\s*((?:[IVX]+\.\s*)?(?:Yüzü|Yüz|Taraf|yüzü)[^)]*\)|[IVX]+\.\s*Yüzü\s*\([^)]*\))\s*")


def line_mt(x):
    """The machine English of a catalogue line's Turkish (not for lines that open with a face heading)."""
    tr = x.get("tr")
    return mt.get("reading", tr) if tr and not strip_face(tr)[0] else None


def strip_face(s):
    """Catalogue cells sometimes start with the face heading ('I. Yüzü (1–41 satırlar)'): split it off for display."""
    if not s:
        return None, s
    m = re.match(r"^\s*([IVX]+\.\s*Yüzü\s*\([^)]*\)|[IVX]+\.\s*Yüzü)\s*", s)
    if m:
        return m.group(1), s[m.end():]
    return None, s


def disp_name(o, lang):
    n = o["names"].get(lang) or o["names"].get("en") or o["names"].get("header_" + lang) or o["names"].get("header_en") \
        or o["names"].get("kk") or o["names"].get("header_kk") or f"Object {o['oid']}"
    n = re.sub(r",\s*The\s*$", "", n).strip()
    n = re.sub(r"\(([eеEЕ])\s*[-–]\s*(\d+)\)", r"(E-\2)", n)
    m = re.match(r"^(\d+(?:-\d+)?)\s*(\D.*)$", n) if o["section"] == "Altai" else None
    return (m.group(2), m.group(1)) if m else (n, None)


ROMAN_N = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10, "XI": 11, "XII": 12}


def _ord(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def fmt_ta_date(txt, lang):
    """Localise the catalogue's Turkish date phrase for tags; None if it does not follow a known pattern.
    The original wording stays in the data sheet and in the tag's title."""
    if not txt:
        return None
    s_ = txt.replace("-", "–")
    qual = ""
    if re.search(r"başı|başları", s_):
        qual = {"en": "early ", "tr": "başı ", "kk": "басы ", "ru": "начало "}[lang]
    elif re.search(r"ikinci yarısı", s_):
        qual = {"en": "2nd half ", "tr": "ikinci yarısı ", "kk": "екінші жартысы ", "ru": "2-я пол. "}[lang]
    m = re.search(r"\b(\d{3,4})\s*[–]\s*(\d{3,4})\b", s_) or re.search(r"\b(\d{3,4})\b", s_)
    if m:
        return "–".join(m.groups()) + {"en": " CE", "tr": "", "kk": " ж.", "ru": " гг." if m.lastindex == 2 else " г."}[lang]
    rs = [r for r in re.findall(r"\b([IVX]{1,4})\b", s_) if r in ROMAN_N]
    if rs:
        a, b = rs[0], rs[-1]
        if lang == "en":
            core = _ord(ROMAN_N[a]) + (f"–{_ord(ROMAN_N[b])}" if b != a else "") + " c."
        elif lang == "tr":
            core = f"{ROMAN_N[a]}." + (f"–{ROMAN_N[b]}." if b != a else "") + " yy."
            return core + (" " + qual.strip() if qual else "")
        else:
            core = a + (f"–{b}" if b != a else "") + (" ғғ." if lang == "kk" else " вв.") if b != a else a + (" ғ." if lang == "kk" else " в.")
        return (qual + core) if lang in ("en", "ru") else (core + (" " + qual.strip() if qual else ""))
    return None


PLURAL = {"lines": {"tr": ("satır", "satır"), "en": ("line", "lines"), "kk": ("жол", "жол"), "ru": ("строка", "строки", "строк")},
          "records": {"ru": ("запись", "записи", "записей")},
          "finds": {"tr": ("yazıt", "yazıt"), "en": ("inscription", "inscriptions"), "kk": ("ескерткіш", "ескерткіш"), "ru": ("надпись", "надписи", "надписей")},
          "articles": {"ru": ("статья", "статьи", "статей")},
          "readings": {"tr": ("diğer okuma", "diğer okuma"), "en": ("other reading", "other readings"), "kk": ("басқа оқылым", "басқа оқылым"),
                       "ru": ("другое чтение", "других чтения", "других чтений")}}


def src_summary(n, lang):
    """"N source records: …" with the Russian noun agreeing with N."""
    if lang == "ru":
        w = plural(n, "records", lang).split(" ", 1)[1]
        return f"{n} {w} источников: файлы, id записей, URL"
    return t("src_summary", lang).replace("{n}", str(n))


def plural(n, key, lang):
    f = PLURAL[key][lang]
    if lang == "ru":
        i = 0 if n % 10 == 1 and n % 100 != 11 else (1 if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else 2)
        return f"{n} {f[i]}"
    return f"{n} {f[0] if n == 1 else f[1]}"


def name(o, lang):
    return disp_name(o, lang)[0]


def odate(o, lang):
    """House-style date for tags, derived from bitig's English date line; None if it has no clear year/century."""
    d = o["dates"].get("en") or o["dates"].get(lang)
    return fmt_ta_date(d, lang) if d else None


def all_names(o):
    s = {v for k, v in o["names"].items() if v}
    return " · ".join(sorted(s))


def rel(depth):
    return "../" * depth


def fn_links(text, notes, prefix):
    """Transcription with [N] footnote refs (where N is a note) turned into links; other brackets kept as editorial marks."""
    out = []
    pos = 0
    for m in re.finditer(r"\[(\d+)\]", text):
        out.append(esc(text[pos:m.start()]))
        n = m.group(1)
        if n in notes:
            out.append(f'<a class="fn" href="#{prefix}-{n}" data-fn="{n}">{n}</a>')
        else:
            out.append(esc(m.group(0)))
        pos = m.end()
    out.append(esc(text[pos:]))
    h = "".join(out)
    h = re.sub(r"(\[|\])", r'<span class="ed">\1</span>', h)
    h = re.sub(r"(…+|\.{3,}|/{2,})", r'<span class="lac">\1</span>', h)
    return h


def nb(s):
    return re.sub(r"\s+:", "\u00a0:", s or "")


def aligned_rune_html(u, sign_word):
    """Unicode runic with each run of signs of one transcription word in a hoverable span (wordalign)."""
    parts, cur, buf = [], None, []

    def flush():
        if buf:
            txt = esc("".join(buf))
            parts.append(f'<span class="w" data-w="{cur}">{txt}</span>' if cur is not None else txt)
            buf.clear()
    for ch, w in zip(u, sign_word):
        if ch in ":⁚":
            flush()
            cur = None
            parts.append('<span class="sep">:</span>')
            continue
        if w != cur:
            flush()
            cur = w
        buf.append(ch)
    flush()
    return f'<p class="rune" lang="otk" dir="rtl">{"".join(parts)}</p>'


def aligned_tc_html(words, notes, prefix="tn"):
    """Transcription tokens from wordalign: words in spans with the same indices as the runic."""
    out = []
    for t_, j in words:
        if j is not None:
            out.append(f'<span class="w" data-w="{j}">{fn_links(t_, notes, prefix)}</span>')
        elif ":" in t_:
            out.append('<span class="sep">\u00a0: </span>')
        elif t_.isspace():
            out.append(" ")
        else:
            out.append(fn_links(t_, notes, prefix))
    return "".join(out)


def rune_html(line, words_attr=False):
    if line["status"] == "unicode":
        parts = []
        for i, w in enumerate(line["u"].split(":")):
            if i:
                parts.append('<span class="sep">:</span>')
            parts.append(f'<span class="w" data-w="{i}">{esc(w)}</span>' if words_attr else esc(w))
        return f'<p class="rune" lang="otk" dir="rtl">{"".join(parts)}</p>'
    # stored chunks are in visual (LTR) order; split them into words (the font draws SPACE as the divider) and lay the
    # words out in reading order inside an RTL paragraph, each word an isolated LTR run -> wraps correctly
    toks = []
    for c in line["orig"].split(runic.JOIN):
        for j, w in enumerate(c.split(" ")[::-1]):
            if j:
                toks.append('<span class="sep">:</span><wbr>')
            if w:
                toks.append(f'<span class="lw">{esc(w)}</span>')
    chunks = "".join(toks)
    return (f'<p class="rune rune--legacy" dir="rtl" aria-label="{esc(line["tc"])}" title="{esc(t("legacy_legend", "en"))}">'
            f'{chunks}</p>')


def badge(code, href=None, cls=""):
    inner = esc(code)
    return f'<a class="badge {cls}" href="{href}">{inner}</a>' if href else f'<span class="badge {cls}">{inner}</span>'


SRC_BADGE = {"bitig": "BITIG", "turkicacademy": "TA", "runiform": "UPPSALA", "vatec": "VATEC", "bbaw": "BBAW"}


def lic_badge(source, lang, depth):
    return ""


def _lic_badge_unused(source, lang, depth):
    href = f"{rel(depth)}{lang}/sources/#src-{source}"
    if source == "bitig":
        return badge(t("rights_not_stated", lang), href, "badge--rust")
    if source == "runiform":
        return badge("CC BY-NC-SA 4.0", href)
    if source == "turkicacademy":
        return badge({"en": "by permission", "tr": "izinle", "kk": "рұқсатпен", "ru": "с разрешения"}[lang], href)
    if source == "bbaw":
        return badge({"en": "by permission", "tr": "izinle", "kk": "рұқсатпен", "ru": "с разрешения"}[lang], href)
    if source == "vatec":
        return badge("© VATEC", href)
    return ""



# =============================================================================== page shell
_D = None          # the loaded data, for the persistent index (set in main)
_IDX = {}
NAV = [("finds/", "finds"), ("map/", "map"), ("dictionary/", "dictionary"), ("signs/", "signs"),
       ("literature/", "literature"), ("sources/", "sources"), ("about/", "about")]
# Our own URL scheme (directory URLs, served as <dir>/index.html):
#   /<lang>/                 home           /<lang>/f/<id>/          a find (id = tb-N | b-<oid> | uppsala-<x> | rf-<x>)
#   /<lang>/finds/ map/ regions/ regions/<slug>/ literature/ signs/ dictionary/ sources/ about/ search/
TRUNC_SIZE = 1048576
PLATES_REVIEW, TA_FLAGS, RU_PHOTOS = [], [], {}
RU_LIC = "CC BY-NC-SA 4.0"
RU_LIC_URL = "https://creativecommons.org/licenses/by-nc-sa/4.0/"
RU_EDS = "László Károly, Julian Rentzsch"          # editors of the Uppsala runiform database, as each record names them
SUPP = {}
GLYPH_V = ""
NGINX_DENY = re.compile(r"/(data|tmp|bin|content-controllers|inc|interfaces|storage-controllers|templates|tools)")


def depth_of(path):
    return 1 + path.count("/")


def region_path(key):
    return f"regions/{REGIONS[key]['slug']}/"


def href(F, lang, depth):
    return f"{rel(depth)}{lang}/{F['href']}"


def index_html(lang, depth, region=None, fid=None):
    D = _D
    key = (lang, depth, region)
    if key not in _IDX:
        r = rel(depth)
        rows = []
        for k in REGION_ORDER:
            Fs = D.by_region.get(k, [])
            R = REGIONS[k]
            head = (f'<a class="ix__r" href="{r}{lang}/regions/{R["slug"]}/" data-region="{R["slug"]}" title="{esc(R["name"][lang])}">'
                    f'<span>{esc(R["short"][lang])}</span><span class="n">{len(Fs)}</span></a>')
            if k == region:
                items = "".join(
                    f'<li><a href="{r}{lang}/{F["href"]}" data-f="{F["fid"]}" data-k="{esc(F["fk"])}" title="{esc(F["name"][lang])}">'
                    f'<span class="ixs">{esc(F["siglum"])}</span><span class="nm">{esc(F["name"][lang])}</span></a></li>' for F in Fs)
                rows.append(f'<li class="is-open">{head}<ul class="ix__f">{items}</ul></li>')
            else:
                rows.append(f"<li>{head}</li>")
        ph = t("filter_n", lang).replace("{n}", str(len(D.F)))
        _IDX[key] = (f'<aside class="ix" id="ix" aria-label="{esc(t("index", lang))}"><div class="ix__in">'
                     f'<form class="ix__q" action="{r}{lang}/finds/" role="search"><label class="vh" for="ixq">{esc(ph)}</label>'
                     f'<input id="ixq" name="q" type="search" placeholder="{esc(ph)}" autocomplete="off"></form>'
                     f'<ul class="ix__regions">{"".join(rows)}</ul></div></aside>')
    h = _IDX[key]
    if fid:
        h = h.replace(f'data-f="{fid}"', f'data-f="{fid}" aria-current="page"', 1)
    return h


# ------------------------------------------------------------------ search engines and link previews
BASE_URL = os.environ.get("KAM_BASE_URL", "https://belgu.org/").rstrip("/") + "/"
GITHUB_REPO = "https://github.com/humanova/belgu"                # source code; releases carry the offline copy
BUNDLE_DOI = "10.5281/zenodo.24792708"                           # build data on Zenodo (all versions: always the newest)
OG_LOCALE = {"en": "en_US", "tr": "tr_TR", "kk": "kk_KZ", "ru": "ru_RU"}
SEO_PAGES = {}        # canonical language-relative path → {lang: dist file}: what the sitemap lists
PAGE_HASH = {}        # dist file → content hash, for the sitemap's lastmod


def canon(lang, path):
    return f"{BASE_URL}{lang}/{'' if path == 'index.html' else path}"


def abs_url(p):
    return BASE_URL + p.lstrip("/")


def ld_json(*items):
    items = [i for i in items if i]
    if not items:
        return ""
    data = items[0] if len(items) == 1 else {"@context": "https://schema.org", "@graph": [{k: v for k, v in i.items() if k != "@context"} for i in items]}
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + "</script>\n"


def crumbs(lang, *pairs):
    """BreadcrumbList: home, then (name, language-relative path) pairs."""
    items = [(SITE_NAME, "index.html")] + list(pairs)
    return {"@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": canon(lang, p)} for i, (n, p) in enumerate(items)]}


def shell(lang, path, title, body, depth, desc="", body_class="", region=None, fid=None,
          canon_path=None, image=None, image_alt="", ld="", og_type="website", noindex=False):
    r = rel(depth)
    desc = desc or t("identity", lang)
    cpath = canon_path or path
    if not noindex and cpath == path:
        SEO_PAGES.setdefault(cpath, {})[lang] = f"{lang}/{path}" + ("index.html" if path.endswith("/") else "")
    alts = "".join(f'<link rel="alternate" hreflang="{HTML_LANG[L]}" href="{canon(L, cpath)}">\n' for L in LANGS)
    img = abs_url(image) if image else abs_url("assets/og.png")
    og_alt = "".join(f'<meta property="og:locale:alternate" content="{OG_LOCALE[L]}">\n' for L in LANGS if L != lang)
    seo = (f'<link rel="canonical" href="{canon(lang, cpath)}">\n{alts}'
           f'<link rel="alternate" hreflang="x-default" href="{canon("en", cpath)}">\n'
           + ('<meta name="robots" content="noindex, follow">\n' if noindex else "")
           + f'<meta property="og:type" content="{og_type}">\n<meta property="og:site_name" content="{SITE_NAME}">\n'
           f'<meta property="og:title" content="{esc(title if title != SITE_NAME else t("corpus_h1", lang))}">\n'
           f'<meta property="og:description" content="{esc(desc)}">\n<meta property="og:url" content="{canon(lang, cpath)}">\n'
           f'<meta property="og:locale" content="{OG_LOCALE[lang]}">\n{og_alt}'
           f'<meta property="og:image" content="{img}">\n'
           + (f'<meta property="og:image:alt" content="{esc(image_alt)}">\n' if image_alt else "")
           + ('<meta property="og:image:width" content="1200">\n<meta property="og:image:height" content="630">\n'
              if not image or image.startswith("img/og/") else "")
           + '<meta name="twitter:card" content="summary_large_image">\n' + ld)
    others = "".join(
        f'<a href="{r}{L}/{path}" hreflang="{L}" lang="{L}"{" aria-current=true class=cur" if L == lang else ""}>{LANG_LABEL[L]}</a>'
        for L in LANGS)
    nav = "".join(f'<a href="{r}{lang}/{p}"{" aria-current=page" if path == p else ""}>{esc(t(k, lang))}</a>' for p, k in NAV)
    full_title = f"{title} · {SITE_NAME}" if title != SITE_NAME else f"{SITE_NAME} — {t('corpus_h1', lang)}"
    return f"""<!doctype html>
<html lang="{HTML_LANG[lang]}" data-lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(full_title)}</title>
<meta name="description" content="{esc(desc)}">
{seo}<link rel="icon" href="{r}assets/favicon.svg" type="image/svg+xml">
<link rel="preload" href="{r}assets/fonts/NotoSansOldTurkic-Regular.ttf" as="font" type="font/ttf" crossorigin>
<link rel="stylesheet" href="{r}assets/site.css?v={ASSET_V}">
<link rel="stylesheet" href="{r}assets/glyphs.css?v={GLYPH_V}">
<script>try{{var th=localStorage.getItem('bt-theme');if(th)document.documentElement.dataset.theme=th;}}catch(e){{}}</script>
</head>
<body class="{body_class}" data-root="{r}" data-lang="{lang}">
<a class="skip" href="#main">Skip to content</a>
<header class="hdr">
  <button class="ixbtn" type="button" aria-controls="ix" aria-expanded="false">{esc(t('index', lang))}</button>
  <a class="mark" href="{r}{lang}/"><span class="mark__lat">{esc(SITE_NAME)}</span><span class="mark__run" lang="otk" dir="rtl" aria-hidden="true">{esc(SITE_RUNIC)}</span></a>
  <nav class="nav" aria-label="Main">{nav}</nav>
  <form class="hsearch" action="{r}{lang}/search/" role="search">
   <label class="vh" for="hq">{esc(t('search', lang))}</label>
   <input id="hq" name="q" type="search" placeholder="{esc(t('search', lang))}" autocomplete="off"><kbd>/</kbd>
  </form>
  <a class="sicon" href="{r}{lang}/search/" aria-label="{esc(t('search', lang))}"><svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true"><circle cx="8.5" cy="8.5" r="5.5" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M13 13l4.5 4.5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg></a>
  <div class="langs" role="group" aria-label="Language">{others}</div>
  <button class="theme" type="button" aria-label="{esc(t('theme', lang))}" title="{esc(t('theme', lang))}"><svg viewBox="0 0 20 20" width="14" height="14" aria-hidden="true"><circle cx="10" cy="10" r="7" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M10 3a7 7 0 0 1 0 14z" fill="currentColor"/></svg></button>
</header>
<div class="shell">
{index_html(lang, depth, region, fid)}
<main id="main" class="main">
{body}
<footer class="ftr">
  <nav class="ftr__nav">{nav}</nav>
  <p class="ftr__meta"><a href="{r}{lang}/sources/">{esc(t('sources', lang))}</a> · <a href="{r}{lang}/about/#missing">{esc(t('missing_title', lang))}</a> · <a href="{GITHUB_REPO}">GitHub</a> · {BUILD_TIME}</p>
</footer>
</main>
</div>
<script src="{r}assets/site.js?v={ASSET_V}" defer></script>
</body>
</html>
"""


WRITTEN = []


# Cloudflare caches files for hours: every link to an image or a full-text file carries ?v=<content hash>
_HASHES, _HASH_CACHE = {}, None
_ASSET_REF = re.compile(r'(?<=")((?:\.\./)*(?:img|files)/[^"?#]+?\.(?:jpe?g|png|gif|webp|svg|pdf|tiff?))(?=")', re.I)


def asset_hash(rel_dist):
    """First 10 hex of the sha256 of DIST/rel_dist (cached on size + mtime); None if the file is missing."""
    global _HASH_CACHE
    if rel_dist in _HASHES:
        return _HASHES[rel_dist]
    if _HASH_CACHE is None:
        cp = CACHE / "asset_hashes.json"
        _HASH_CACHE = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else {}
    p = DIST / rel_dist
    h = None
    if p.is_file():
        st = p.stat()
        c = _HASH_CACHE.get(rel_dist)
        if c and c[0] == st.st_size and c[1] == st.st_mtime_ns:
            h = c[2]
        else:
            d = hashlib.sha256()
            with open(p, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    d.update(chunk)
            h = d.hexdigest()[:10]
            _HASH_CACHE[rel_dist] = [st.st_size, st.st_mtime_ns, h]
    _HASHES[rel_dist] = h
    return h


def save_asset_hashes():
    if _HASH_CACHE is not None:
        dump_json(CACHE / "asset_hashes.json", _HASH_CACHE)


def vurl(rel_dist):
    h = asset_hash(rel_dist)
    return f"{rel_dist}?v={h}" if h else rel_dist


def version_refs(html, page_dir):
    """Append ?v=<hash> to relative img/ and files/ references in a page written at DIST/page_dir."""
    def sub(m):
        target = os.path.normpath(os.path.join(page_dir, m.group(1)))
        h = asset_hash(target)
        return f"{m.group(1)}?v={h}" if h else m.group(1)
    return _ASSET_REF.sub(sub, html)


EXT_A = re.compile(r'<a (?![^>]*\btarget=)([^>]*\bhref="https?://[^"]*"[^>]*)>')


def ext_blank(m):
    """Links to other sites (sources, DOIs, archives, catalogues) open in a new tab."""
    a = m.group(1)
    return f'<a {a} target="_blank">' if "noopener" in a else f'<a {a} target="_blank" rel="noopener">'


def write(lang, path, html):
    if path.endswith("/"):
        path += "index.html"
    WRITTEN.append(f"{lang}/{path}")
    p = DIST / lang / path
    p.parent.mkdir(parents=True, exist_ok=True)
    html = version_refs(html, os.path.dirname(f"{lang}/{path}"))
    html = EXT_A.sub(ext_blank, html)
    PAGE_HASH[f"{lang}/{path}"] = hashlib.sha1(re.sub(r"\?v=[0-9a-f]+", "", html).encode()).hexdigest()[:16]
    p.write_text(html, encoding="utf-8")


def mono(s, cls="m"):
    return f'<span class="{cls}">{esc(s)}</span>'


# =============================================================================== map
_SEC = r"(?:\s*(\d{1,2}(?:[.,]\d+)?)\s*(?:´´|''|″|\"|[´'′’`]{2}))?"
COORD_RE = re.compile(r"N\s*(\d{2})\s*[º°˚]\s*(\d{1,2})?\s*[´'′’`]?" + _SEC + r"[^E]{0,25}?E\s*(\d{2,3})\s*[º°˚]\s*(\d{1,2})?\s*[´'′’`]?" + _SEC)


def coords(o):
    """(lon, lat, text, level) from a bitig description's 'N48º47´54´´ – E102º00´45´´'. Seconds count when they are
    below 60; a position given in whole degrees (no minutes) is only province-level, not exact."""
    for L in ("en", "ru", "kk"):
        h = re.sub(r"<[^>]+>", " ", o["definition"].get(L, {}).get("html", ""))
        m = COORD_RE.search(h)
        if m:
            def part(d, mi, se):
                s = float(se.replace(",", ".")) if se else 0
                return int(d) + int(mi or 0) / 60 + (s / 3600 if s < 60 else 0)
            lat, lon = part(m.group(1), m.group(2), m.group(3)), part(m.group(4), m.group(5), m.group(6))
            if 30 < lat < 63 and 14 < lon < 125:
                return lon, lat, m.group(0), "exact" if m.group(2) and m.group(5) else "province"
    return None


REGION_LABEL_POS = {"Orhon": (104.5, 49.9), "Baikal": (108.5, 56.8), "Yenisei": (89.0, 55.6), "Altai": (80.5, 47.6),
                    "Turfan": (90.5, 38.2), "Kazakstan": (69.0, 49.6), "Talas": (66.5, 41.2), "Fergana": (64.0, 37.6),
                    "Europe": (25.0, 50.5)}


# homepage overview: hand-placed labels where "above the region's topmost point" lands away from the points or on a neighbour
# (lon, lat, anchor)
HOME_LABEL_POS = {"Europe": (34.5, 53.6, "middle"), "Baikal": (110.5, 55.2, "start"), "Fergana": (69.5, 37.5, "middle"),
                  "Altai": (84.5, 54.2, "end"), "Kazakstan": (67.5, 46.4, "middle")}


def map_svg(lang, depth, Fs, box=None, cls="", sel=None, region_labels=True, water_labels=True, aria="", disp=1170, counts=True,
            overview=False):
    """overview (homepage): stacked points grow with how many inscriptions they hold, every point gets a finger-sized
    invisible hit area, and labels use HOME_LABEL_POS."""
    r = rel(depth)
    if box:                 # projected view box (x, y, w, h)
        vb, vbw = geo.vb_str(box), box[2]
    else:
        vb, vbw = f"0 0 {geo.W} {geo.H}", geo.W
    k = vbw / disp        # user units per screen pixel: keeps markers and labels the same size on every map
    parts = [f'<svg class="map {cls}" viewBox="{vb}" role="img" aria-label="{esc(aria or t("map", lang))}" style="--k:{k:.3f}">',
             geo.basemap(labels=water_labels, box=box, fine="map--app" in cls, disp=disp)]
    approx = defaultdict(list)
    exact = []
    for F in Fs:
        lv = F["loc"]["level"]
        if lv in ("none", "region", "country"):          # no coordinates: never drawn (listed by region only)
            continue
        (exact if lv == "exact" else approx[(round(F["loc"]["lon"], 2), round(F["loc"]["lat"], 2))]).append(F)
    pts = []
    for (lon, lat), group in approx.items():
        x, y = geo.xy(lon, lat)
        is_sel = sel is not None and any(F["fid"] == sel for F in group)
        tip = "; ".join(f'{F["siglum"]} {F["name"][lang]}' for F in group[:14]) + (" …" if len(group) > 14 else "")
        tgt = href(group[0], lang, depth) if len(group) == 1 else f'{r}{lang}/{region_path(group[0]["region"])}'
        fids = " ".join(F["fid"] for F in group)
        cnt = f'<text class="pt__n" x="{x + 4 * k:.1f}" y="{y + 3 * k:.1f}" style="font-size:{9 * k:.2f}px">{len(group)}</text>' if counts and len(group) >= 3 else ""
        site = group[0]["loc"]["level"] == "site"
        rr = (4.5 if is_sel else (2 if site else 3)) * k
        if overview and len(group) > 1:
            rr *= min(len(group), 25) ** .5 / (1.6 if site else 1.9)
            rr = max(rr, (2 if site else 3) * k)
        hit = f'<circle class="hit" cx="{x:.1f}" cy="{y:.1f}" r="{max(rr, 7 * k):.2f}"/>' if overview else ""
        card = card_attrs(group, lang, depth) if overview else ""
        pts.append((0, f'<a class="pt {"pt--s" if site else "pt--a"}{" is-sel" if is_sel else ""}" href="{tgt}" data-fids="{fids}"{card}>{hit}<circle cx="{x:.1f}" cy="{y:.1f}" '
                       f'r="{rr:.2f}" stroke-width="{k:.2f}"/>{cnt}<title>{esc(tip)}</title></a>'))
    for F in exact:
        x, y = geo.xy(F["loc"]["lon"], F["loc"]["lat"])
        is_sel = F["fid"] == sel
        hit = f'<circle class="hit" cx="{x:.1f}" cy="{y:.1f}" r="{7 * k:.2f}"/>' if overview else ""
        card = card_attrs([F], lang, depth) if overview else ""
        pts.append((1, f'<a class="pt pt--e{" is-sel" if is_sel else ""}" href="{href(F, lang, depth)}" data-fids="{F["fid"]}"{card}>{hit}'
                       f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{(4 if is_sel else (3 if overview else 2.5)) * k:.2f}"/><title>{esc(F["siglum"])} {esc(F["name"][lang])}</title></a>'))
    pts.sort(key=lambda p: (p[0], "is-sel" in p[1]))
    parts += [p for _, p in pts]
    if region_labels:
        cnt = Counter(F["region"] for F in Fs)
        for key, n in cnt.items():
            # label just above the region's own points (centred), so it never sits on them
            ps = [geo.xy(F["loc"]["lon"], F["loc"]["lat"]) for F in Fs if F["region"] == key and F["loc"]["level"] not in ("none", "region", "country")]
            anchor = "middle"
            if overview and key in HOME_LABEL_POS:
                lon, lat, anchor = HOME_LABEL_POS[key]
                x, y = geo.xy(lon, lat)
            elif ps:
                xs = sorted(p[0] for p in ps)
                x, y = xs[len(xs) // 2], min(p[1] for p in ps) - 7 * k
            else:
                x, y = geo.xy(*REGION_LABEL_POS.get(key, (REGIONS[key]["lon"], REGIONS[key]["lat"])))
            parts.append(f'<a class="rlbl" href="{r}{lang}/{region_path(key)}" data-region="{REGIONS[key]["slug"]}">'
                         f'<text x="{x:.0f}" y="{y:.0f}" text-anchor="{anchor}" style="font-size:{11 * k:.2f}px">{esc(REGIONS[key]["short"][lang].upper())} '
                         f'<tspan class="rlbl__n">{n}</tspan></text></a>')
    parts.append("</svg>")
    return "".join(parts)


def card_attrs(group, lang, depth):
    """Home map: what the hover card shows for a point (the longest text there, and how many more share the spot)."""
    F = max(group, key=lambda F: (F["nlines"], bool(F["lead"])))
    img = f' data-img="{rel(depth)}{F["lead"]["thumb"]}"' if F["lead"] else ""
    return f' data-name="{esc(F["name"][lang])}" data-sig="{esc(F["siglum"])}" data-n="{len(group)}"{img}'


def map_counts(Fs):
    e = sum(1 for F in Fs if F["loc"]["level"] == "exact")
    n = sum(1 for F in Fs if F["loc"]["level"] in ("none", "region", "country"))
    return e, len(Fs) - e - n


def plotted(Fs):
    return [F for F in Fs if F["loc"]["level"] not in ("none", "region", "country")]


def map_legend(Fs, lang, more=""):
    """Three keys drawn like the map's own markers; counts stay in the tables, the base-map credit on the Sources page.
    more: optional href for a right-aligned link to the full map."""
    keys = [("e", "lg_exact"), ("s", "lg_approx"), ("a", "lg_centre")]
    link = f'<a class="maplegend__more" href="{more}">{esc(t("open_map", lang))} →</a>' if more else ""
    return '<p class="maplegend">' + "".join(f'<span class="lg lg--{c}">{esc(t(k, lang))}</span>' for c, k in keys) + link + '</p>'


def bbox(Fs, aspect=2.2):
    return geo.vb_around([geo.xy(F["loc"]["lon"], F["loc"]["lat"]) for F in Fs], aspect=aspect)


def locator_box(F, w=150.0, aspect=19 / 8):
    x, y = geo.xy(F["loc"]["lon"], F["loc"]["lat"])
    h = w / aspect
    return x - w / 2, y - h / 2, w, h


def in_box(F, box):
    x, y = geo.xy(F["loc"]["lon"], F["loc"]["lat"])
    return box[0] <= x <= box[0] + box[2] and box[1] <= y <= box[1] + box[3]


def coord_cell(F, lang, long=False):
    """Coordinates for the details box (long: linked to Google Maps, with the precision level) or a table cell."""
    L = F["loc"]
    if L["level"] in ("none", "region", "country"):
        return f'<span class="co co--n" title="{esc(t("no_coords", lang))}">—</span>'
    lat, lon = L["lat"], L["lon"]
    exact = L["level"] == "exact"
    txt = f"{lat:.4f}, {lon:.4f}" if exact else f"≈ {lat:.1f}, {lon:.1f}"
    if long:
        url = f"https://www.google.com/maps/search/?api=1&amp;query={lat:.5f},{lon:.5f}"
        txt = f'<a class="m" href="{url}" target="_blank" rel="noopener" title="Google Maps">{txt} ↗</a>'
    else:
        txt = f'<span class="m">{txt}</span>'
    if exact:
        return f'{txt} <span class="co co--e" title="{esc(t("exact", lang))}">●</span>'
    lvl = t("lvl_" + L["level"], lang)
    return (f'{txt} <span class="co co--a" title="{esc(t("approx", lang))}: {esc(lvl)}">○</span>'
            + (f' <span class="muted">{esc(lvl)}</span>' if long else ""))


# =============================================================================== tables
LAYER_SLOTS = ["R", "T", "en", "kk", "ru", "tr"]
CO_MARK = {"exact": "●", "none": "–", "region": "–"}
CO_SORT = {"exact": 0, "site": 1, "none": 3, "region": 3}
STATUS_CLS = {"disputed": "rust", "rejected": "rust", "unclear": "muted"}


STATUS_KEY = {"accepted (catalogued)": "acc", "accepted": "acc", "unclear": "unc", "disputed": "dis", "rejected": "rej", "bitig.kz": "bitig"}
CUR_LANG = "en"


def st_label(st, lang=None):
    k = STATUS_KEY.get(st or "")
    return t("sw_" + k, lang or CUR_LANG) if k else (st or "")


_INTERNAL = re.compile(r"\s*\(?\b(?:scratchpad|corpus/curation|raw|kamcorpus|site/build)/[^\s);]*\)?|\s*\bweb research \d{4}-\d{2}-\d{2}\b")


_WORKNOTE = re.compile(r"(?i)\br\d\s+agent\b|\bscript_variety\b|search snippets?\b|\bcheck the mapping\b|\bvenue not confirmed\b|"
                       r"PDF text (?:could not|was not) (?:be )?extract|\bnot in TB\b|\bcheck(?:\.|\s+(?:overlap|before|against))|"
                       r"\bregion set generically\b|\brow above\b|\bmapping uncertain\b|\bnot verified\b|--\s*unverified|"
                       r"\bstill to be checked\b|\bcould not be verified\b|\bone row for the group\b|\breturned 403\b|"
                       r"\bmis-placed\b|\bnot stated in (?:the )?source\b|\bTB has (?:a single|two|no)\b|\bexact title not captured\b")


def public_text(s):
    """Register notes without internal file paths, pipeline dates or the researchers' working notes ("r2 agent: …",
    "check the mapping", "details come from search snippets"): those stay in the register, not on the page."""
    s = _INTERNAL.sub("", s or "")
    s = re.sub(r"\s*\([^()]*\)", lambda m: "" if _WORKNOTE.search(m.group(0)) else m.group(0), s)
    if _WORKNOTE.search(s):
        s = " ".join(seg for seg in re.split(r"(?<=[.;])\s+", s) if not _WORKNOTE.search(seg))
    return re.sub(r"\s{2,}", " ", s).strip(" ;,·")


def disp_rf(rid, F=None):
    """Register ids: RF-NEW-<long_slug> -> RF-<siglum> (the long id stays in the title for traceability)."""
    if rid.startswith("RF-NEW-") and F is not None:
        return f"RF-{F['siglum']}"
    return rid


def status_word(F):
    st = (F.get("status") or "").strip()
    if not st:
        return None
    if st.startswith("in bitig.kz"):
        return "bitig.kz"
    return st


def status_badge(F):
    st = status_word(F)
    if st in STATUS_CLS:
        return f' <span class="badge{" badge--rust" if STATUS_CLS[st] == "rust" else ""}">{esc(st_label(st))}</span>'
    return ""


SRC_SLOTS = [("BITIG", "B"), ("TA", "T"), ("UPPSALA", "U"), ("REG", "R")]


def src_cell(srcs):
    """Sources as fixed mono letter slots (absent ones dimmed): B bitig.kz · T Turkic Academy · U Uppsala · R register."""
    have = set(srcs)
    return ('<span class="ly sl">' + "".join(f'<i class="{"on" if k in have else ""}" title="{k}">{c}</i>' for k, c in SRC_SLOTS)
            + "</span>")


def layers_cell(F):
    return "".join(f'<i class="{"on" if s in F["layers"] else ""}">{s}</i>' for s in LAYER_SLOTS)


def flags(F):
    f = []
    if F["nlines"]:
        f.append("t")
    if "R" in F["layers"]:
        f.append("r")
    if F["lead"] and F["lead"].get("drawing"):
        f.append("d")
    if F["loc"]["level"] == "exact":
        f.append("x")
    return " ".join(f)


def thumb_html(F, depth, cls="th"):
    L = F["lead"]
    if not L:
        return ""
    gray = "" if (L.get("drawing") or L.get("bw")) else " is-gray"
    return (f'<span class="{cls}{" th--paper" if L.get("drawing") else ""}{gray}"><img src="{rel(depth)}{L["thumb"]}" alt="" loading="lazy" '
            f'decoding="async"></span>')


def sig_sort(s):
    m = re.match(r"([A-Za-z]+)-?(\d+)", s or "")
    return f"{m.group(1)}{int(m.group(2)):05d}" if m else (s or "")


def finds_table(Fs, lang, depth, tid="ft", show_region=False):
    heads = [("n", "#", "num"), ("sig", t("c_siglum", lang), ""), ("th", "", "nosort"), ("name", t("c_name", lang), ""),
             ("place", t("c_region", lang) if show_region else t("c_place", lang), ""), ("date", t("c_date", lang), ""),
             ("ln", t("c_ln", lang), "num"), ("ly", t("c_layers", lang), "nosort"), ("img", t("c_img", lang), "num"),
             ("co", t("c_coord", lang), ""), ("src", t("c_src", lang), "nosort")]
    th = "".join(f'<th class="c-{k} {c}" data-k="{k}" scope="col">{esc(h)}</th>' for k, h, c in heads)
    rows = []
    for i, F in enumerate(Fs):
        place = REGIONS[F["region"]]["short"][lang] if show_region else F["place"]
        d = F["date"].get(lang) or ""
        rows.append(
            f'<tr data-k="{esc(F["fk"])}" data-f="{flags(F)}" data-src="{" ".join(F["src"])}" data-fid="{F["fid"]}">'
            f'<td class="c-n num" data-v="{i + 1}">{i + 1}</td>'
            f'<td class="c-sig" data-v="{esc(sig_sort(F["siglum"]))}"><span class="m">{esc(F["siglum"])}</span></td>'
            f'<td class="c-th">{thumb_html(F, depth)}</td>'
            f'<td class="c-name" data-v="{esc(fold(F["name"][lang]))}"><a href="{href(F, lang, depth)}">{esc(F["name"][lang])}{status_badge(F)}</a>'
            + (f'<span class="tc1" lang="otk-Latn">{esc(F["tc1"][:120])}</span>' if F["tc1"] else "") + '</td>'
            f'<td class="c-place" data-v="{esc(fold(place))}" title="{esc(place)}">{esc(place)}</td>'
            f'<td class="c-date" data-v="{F["dsort"]}"><span class="m">{esc(d)}</span></td>'
            f'<td class="c-ln num" data-v="{F["nlines"]}" data-u="{esc(t("lines", lang))}">{F["nlines"] or ""}</td>'
            f'<td class="c-ly"><span class="ly">{layers_cell(F)}</span></td>'
            f'<td class="c-img num" data-v="{F["nimg"]}">{F["nimg"] or ""}</td>'
            f'<td class="c-co" data-v="{CO_SORT.get(F["loc"]["level"], 2)}">{CO_MARK.get(F["loc"]["level"], "○")}</td>'
            f'<td class="c-src">{src_cell(F["src"])}</td></tr>')
    return (f'<div class="tblwrap"><table class="ftab" id="{tid}"><thead><tr>{th}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def plates_html(Fs, lang, depth):
    items = [F for F in Fs if F["lead"] and F["lead"].get("drawing")]
    lis = "".join(f'<li data-fid="{F["fid"]}"><a href="{href(F, lang, depth)}"><span class="slip"><img src="{rel(depth)}{F["lead"]["thumb"]}" '
                  f'alt="" loading="lazy" decoding="async"></span><span class="m">{esc(F["siglum"])}</span>'
                  f'<span class="pl__n">{esc(F["name"][lang])}</span></a></li>' for F in items)
    note = t("plates_note", lang).replace("{a}", str(len(items))).replace("{b}", str(len(Fs)))
    return f'<div class="plates" hidden><p class="muted small">{esc(note)}</p><ul>{lis}</ul></div>'


def toolbar(lang, n):
    chips = "".join(f'<button type="button" class="chip" data-flag="{k}" aria-pressed="false">{esc(t("f_" + v, lang))}</button>'
                    for k, v in (("t", "text"), ("r", "runic"), ("d", "drawing"), ("x", "exact")))
    srcs = "".join(f'<button type="button" class="chip" data-srcf="{s}" aria-pressed="false">{s}</button>' for s in ("BITIG", "TA", "UPPSALA", "REG"))
    return (f'<div class="tbars"><div class="tbar tbar--q" role="search"><label class="vh" for="flt">{esc(t("filter", lang))}</label>'
            f'<input id="flt" type="search" placeholder="{esc(t("filter", lang))}" autocomplete="off">'
            f'<span class="m cnt" id="cnt">{n} / {n}</span></div>'
            f'<div class="tbar tbar--f" role="toolbar"><span class="chips">{chips}</span><span class="chips">{srcs}</span>'
            f'<span class="seg" role="group"><button type="button" data-view="table" aria-pressed="true">{esc(t("table", lang))}</button>'
            f'<button type="button" data-view="plates" aria-pressed="false">{esc(t("plates", lang))}</button></span></div></div>')


# =============================================================================== record page parts
def pad(no, width):
    return no.zfill(width) if no.isdigit() else no


CONF_MARK = {"high": "", "medium": "~", "low": "?", "shape": "◇", "none": "", None: ""}


def sign_legend(lang):
    """Live samples of the per-sign marks (same classes as the text)."""
    return (f'<p class="slegend small muted"><span class="rune rune--tok"><b class="md">𐰀</b></span> {esc(t("lg_md", lang))} · '
            f'<span class="rune rune--tok"><b class="lo">𐰀</b></span> {esc(t("lg_lo", lang))} · '
            f'<span class="rune rune--tok"><i class="gx ph"></i></span> {esc(t("lg_ph", lang))}</p>')


def reader_bar(lang, n_marked, with_tl=True, printed=False):
    seg = ""
    if with_tl:
        seg = "".join(f'<button type="button" data-tl="{L}" aria-pressed="{"true" if L == lang else "false"}">{LANG_LABEL[L]}</button>'
                      for L in LANGS) + f'<button type="button" data-tl="all" aria-pressed="false">{esc(t("all", lang))}</button>'
        seg = f'<div class="seg" role="group" aria-label="{esc(t("translation", lang))}">{seg}</div>'
    return (f'<div class="rbar" role="toolbar" aria-label="Reader">'
            f'<div class="chips">'
            + (f'<button type="button" class="chip" data-layer="ap" aria-pressed="true">{esc(t("printed", lang))}</button>' if printed else "")
            + f'<button type="button" class="chip" data-layer="rune" aria-pressed="true">{esc(t("runic", lang))}</button>'
            f'<button type="button" class="chip" data-layer="tc" aria-pressed="true">{esc(t("transcription", lang))}</button>'
            f'<button type="button" class="chip" data-layer="tr" aria-pressed="true">{esc(t("translation", lang))}</button></div>'
            f'{seg}<div class="seg size" role="group" aria-label="{esc(t("text_size", lang))}"><button type="button" data-size="-1">A−</button>'
            f'<button type="button" data-size="1">A+</button></div>{keys_hint(lang)}'
            + (f'<p class="legend">{esc(t("conf_legend", lang))}</p>' if n_marked else "") + '</div>'
            + (sign_legend(lang) if printed else ""))


def reader_html(D, o, lang, depth):
    lines = D.lines.get(o["work_id"], [])
    if not lines:
        return ""
    heads = {}
    for i, h in (o["text_headings"].get(lang) or o["text_headings"].get("en") or []):
        heads.setdefault(i, []).append(h)
    width = len(str(max((int(l["no"]) for l in lines if l["no"].isdigit()), default=len(lines))))
    lis, notes_all = [], {}
    for i, ln in enumerate(lines):
        for h in heads.get(i, []):
            lis.append(f'<li class="ln-head"><span>{esc(h)}</span></li>')
        notes_all.update(ln["notes"])
        tcw = [w.strip() for w in ln["tc"].split(":") if w.strip()]
        words_ok = ln["status"] == "unicode" and len(tcw) == len(ln["words"]) and len(tcw) > 1
        if words_ok:
            tc_html = '<span class="sep"> : </span>'.join(
                f'<span class="w" data-w="{k}">{fn_links(w, ln["notes"], "tn")}</span>' for k, w in enumerate(tcw))
        else:
            tc_html = fn_links(nb(ln["tc"]), ln["notes"], "tn")
        legacy = ln["status"] != "unicode"
        trs = "".join(f'<p lang="{L}" data-tl="{L}"><span class="tl">{L}</span>{esc(ln["tr"].get(L, ""))}</p>'
                      for L in LANGS if ln["tr"].get(L))
        no = pad(ln["no"] or str(i + 1), width)
        lis.append(
            f'<li class="ln{" ln--legacy" if legacy else ""}" id="l{i + 1}" data-rid="{esc(ln["rid"])}" tabindex="-1">'
            f'<a class="ln-no" href="#l{i + 1}" title="{esc(ln["rid"])}">{esc(no)}<span class="cf">{"◇" if legacy else ""}</span></a>'
            f'<div class="ln-orig">{rune_html(ln, words_ok)}'
            f'<p class="ln-tc" lang="otk-Latn">{tc_html}</p>'
            + (f'<button class="cp" type="button" data-copy="{esc(ln["tc"])}">{esc(t("copy_tr", lang))}</button>' if legacy else "")
            + f'</div><div class="ln-tr">{trs}</div></li>')
    n_legacy = sum(1 for l in lines if l["status"] != "unicode")
    notes = ""
    if notes_all:
        notes = (f'<details class="notes"><summary>{esc(t("notes", lang))} <span class="m">{len(notes_all)}</span></summary><ol class="fnlist">'
                 + "".join(f'<li id="tn-{k}" value="{k}">{esc(v)} <a href="#" class="fnback" aria-label="back">↩</a></li>'
                           for k, v in sorted(notes_all.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0))
                 + "</ol></details>")
    return (f'{reader_bar(lang, n_legacy)}<ol class="reader" data-tl="{lang}" aria-label="{esc(t("sec_text", lang))}">{"".join(lis)}</ol>'
            f'{notes}')


def _line_parts(x, i):
    """(block label, line number) of an edition line: catalogue 'I. Yüzü (1-40. satırlar), line 7' / 'B-2, line 3',
    bitig 'no', Uppsala 'line N'."""
    loc = x.get("loc") or ""
    m = re.match(r"^\s*(.*?)\s*,\s*line\s*(\S+)\s*$", loc)
    if m:
        return m.group(1), m.group(2)
    raw = x.get("no") or re.sub(r"^line\s*", "", loc)
    return "", (raw.strip() if raw else str(i + 1))


def edition_keys(e):
    """Row keys for an edition. Numbers that run on across blocks (faces) are keys by themselves; numbering that restarts
    (bitig sections, catalogue blocks B-1, B-2 …) is keyed by block from the second block on, so line 1 of the first
    block can still meet line 1 of another edition. Returns [(key, number, block label)]."""
    heads = {}
    o = e.get("o")
    if o:
        for i, h in (o["text_headings"].get("en") or []):
            heads.setdefault(i, h)
    out, block, prev, lab = [], 0, None, ""
    for i, x in enumerate(e["lines"]):
        b, n = _line_parts(x, i)
        if i in heads:
            lab = heads[i]
        if b:
            lab = b
        num = int(n) if n.isdigit() else None
        if prev is not None and num is not None and prev is not None and num <= prev:
            block += 1
        if num is not None:
            prev = num
        out.append((n if block == 0 else f"{block}:{n}", n, lab))
    seen = Counter()
    res = []
    for k, n, lab in out:
        seen[k] += 1
        res.append((k if seen[k] == 1 else f"{k}·{seen[k]}", n, lab))
    return res


# Who made each reading / translation, as the sources state it (short label for the reader, full citation on hover).
# bitig.kz names no translator per object; its Contact page names the project (Abai Kazakh National Pedagogical
# University, 2007–2008; main executors N. Bazylkhan and G. Serzhan) and its basis for Orkhon, Yenisei and Talas:
# N. Bazylkhan 2005 (raw/bitig/scrape_copy/turkbitig/turkbitig/bitig.kz/indexca7d.html).
BITIG_PROJECT = ("bitig.kz (Türik Bitig), Abai Kazakh National Pedagogical University, 2007–2008; "
                 "main executors N. Bazylkhan, G. Serzhan")
BAZYLKHAN_2005 = ("N. Bazylkhan, Көне түрік бітіктастары мен ескерткіштері (Орхон, Енисей, Талас). "
                  "Қазақстан тарихы туралы түркі деректемелері, vol. 2. Almaty: Daik-Press, 2005")
TBYK_VOL = {"i-cilt-i-bolum": ("I/1", 2025), "i-cilt-ii-bolum": ("I/2", 2025), "ii-cilt": ("II", 2025),
            "iii-cilt-i-bolum": ("III/1", 2026), "iii-cilt-ii-bolum": ("III/2", 2026)}


def _surnames_ru(names):
    """'András, Anita, Károly, László' -> 'András & Károly'."""
    parts = [x.strip() for x in names.split(",")]
    sur = parts[0::2]
    return " & ".join(sur) if len(sur) <= 2 else f"{sur[0]} et al."


def edition_credit(kind, edition, section=None, entry=None):
    """(name, via, full citation) for one reading: name = who made it (author and year, or the catalogue volume),
    via = the database or book it reached this edition through."""
    ed = edition or ""
    if kind == "bitig":
        if section in ("Orhon", "Yenisei", "Talas"):
            return ("Bazylkhan 2005", "bitig.kz",
                    f"{BAZYLKHAN_2005}: named by bitig.kz as the basis of its edition ({BITIG_PROJECT}). "
                    "The translator of each language version is not named.")
        return "bitig.kz 2008", "bitig.kz", f"{BITIG_PROJECT}. The translator of each language version is not named."
    if kind == "runiform":
        m = re.search(r"\((.+?) (\d{4}), [^.]*\.(.*)\)\s*$", ed)
        if m:
            return f"{_surnames_ru(m.group(1))} {m.group(2)}", "Uppsala runiform database", ed[ed.index("(") + 1:-1]
        return "Uppsala", "Uppsala runiform database", ed
    if kind == "turkicacademy":
        m = re.search(r"Katalogu \(([a-z-]+)\)", ed)
        vol, yr = TBYK_VOL.get(m.group(1), ("?", "")) if m else ("?", "")
        tbyk = f"TBYK {vol} {yr}".strip()
        full = f"Türk Bitig Yazıtları Kataloğu (TBYK) {vol}, ed. Ş. Mustafayev. Astana: Uluslararası Türk Akademisi, {yr}"
        via = "Turkic Academy catalogue" + (f", {entry}" if entry else "")
        who = re.match(r"^(.+?) \((?:in|as cited in) Türk Bitig", ed)
        if who:
            w = who.group(1).strip()
            y = re.search(r"\b(1[89]\d\d|20\d\d)$", w)
            nm = w[:y.start()].strip() if y else w
            if len(nm.split()) <= 5 and "‘" not in nm and "'" not in nm:     # a scholar's name, not a description
                sur = " & ".join(re.sub(r"^(?:[A-ZÇŞÖÜİĞ][a-zçşöüığ]?\.\s*)+", "", x.split()[-1]) or x.split()[-1]
                                 for x in re.split(r"\s+(?:ve|and|&|,)\s+", nm))
                return f"{sur}{' ' + y.group(1) if y else ''}", f"{tbyk}" + (f", {entry}" if entry else ""), f"{w}, as given in {full}"
            return tbyk, via, f"{w}, in {full}"
        return tbyk, via, full
    if kind == "vatec":
        return ("VATEC 1999–2003", "VATEC",
                "VATEC – Vorislamische Alttürkische Texte: Elektronisches Corpus (M. Erdal, J. Gippert, K. Röhrborn, P. Zieme), texts entered 1999–2003")
    return ed or kind, kind, ed


def sig_of(name):
    """A short tag for an edition, used on lines that come from another edition than their column: 'Baz05', 'Kár23'."""
    m = re.match(r"TBYK ([IV]+(?:/\d)?)", name)
    if m:
        return "TBYK " + m.group(1)
    if name.startswith("VATEC"):
        return "VATEC"
    if name.startswith("bitig.kz"):
        return "bitig"
    m = re.match(r"([^\s&,]+)(?:.*?(\d{4}))?", name)
    return (m.group(1)[:3] + (m.group(2)[2:] if m.group(2) else "")) if m else name[:4]


def _main_edition(lines):
    from collections import Counter
    c = Counter(x.get("edition") or "" for x in lines if x.get("tr"))
    return (c.most_common(1)[0][0] if c else (lines[0].get("edition") if lines else "")) or ""


def editions_of(D, F):
    """Every reading of a find: bitig.kz, each linked catalogue (TA) entry, Uppsala, VATEC. [(id, label, kind, lines)]"""
    eds = []
    o = F.get("o")
    if o and D.lines.get(o["work_id"]):
        cr, via, ci = edition_credit("bitig", "", o.get("section"))
        eds.append({"id": "b", "label": "bitig.kz", "short": "B", "kind": "bitig", "lines": D.lines[o["work_id"]], "o": o,
                    "credit": cr, "via": via, "cite": ci, "edition": ci})
    seen = set()

    def add(wid, src):
        if wid in seen:
            return
        seen.add(wid)
        lines = (_ALL_TB.get(wid) or _ALL_RU.get(wid) or {}).get("lines") or D.wlines.get(wid, [])
        if not lines:
            return
        if any(x.get("by") for x in lines):         # several scholars' readings printed for one line: one edition each
            groups = {}
            for x in lines:
                groups.setdefault(x.get("by") or "", []).append(x)
            for by, ls in groups.items():
                addgroup(wid, src, ls)
            return
        addgroup(wid, src, lines)

    def addgroup(wid, src, lines):
        n = sum(1 for e in eds if e["kind"] == src) + 1
        if src == "turkicacademy":
            lab, short = f'TA {wid.rsplit(":", 1)[-1]}', "T"
        elif src == "runiform":
            lab, short = "Uppsala " + wid.split(":", 1)[1].replace("_", " "), "U"
        else:
            lab, short = (D.works.get(wid) or {}).get("title") or src, SRC_BADGE.get(src, src)[:1]
        main = _main_edition(lines)
        cr, via, ci = edition_credit(src, main, entry=wid.rsplit(":", 1)[-1] if src == "turkicacademy" else None)
        eds.append({"id": f"{short.lower()}{n}", "label": lab, "short": short, "kind": src, "lines": lines, "wid": wid,
                    "edition": main, "credit": cr, "via": via, "cite": ci})
    if o:
        for l in D.links.get(F["oid"], []):
            w = D.works.get(l["work_id"])
            if w:
                add(l["work_id"], w["source"])
    elif F["kind"] in ("tb", "u") and F.get("f"):
        add(F["f"]["work_id"], "turkicacademy" if F["kind"] == "tb" else "runiform")
    from collections import Counter
    dup = Counter(e["credit"] for e in eds)
    for e in eds:                      # two catalogue entries from one volume: add the entry number
        if dup[e["credit"]] > 1 and e.get("wid"):
            e["credit"] += f' ({e["wid"].rsplit(":", 1)[-1].replace("_", " ")})'
        e["sig"] = sig_of(e["credit"])
    dup = Counter(e["sig"] for e in eds)
    for e in eds:
        if dup[e["sig"]] > 1 and e.get("wid"):
            e["sig"] += " " + e["wid"].rsplit(":", 1)[-1].replace("TB-", "")
    return eds


DESC_HEADS = {"Names": {"tr": "Adları", "kk": "Атаулары", "ru": "Названия"}, "Location": {"tr": "Yeri", "kk": "Орны", "ru": "Местонахождение"},
              "Specification": {"tr": "Özellikleri", "kk": "Сипаттамасы", "ru": "Описание"}, "Size": {"tr": "Boyutları", "kk": "Өлшемі", "ru": "Размеры"},
              "Researches": {"tr": "Araştırmalar", "kk": "Зерттеулер", "ru": "Исследования"},
              "Historical definition": {"tr": "Tarihî tanım", "kk": "Тарихи анықтама", "ru": "Историческая справка"},
              "Additional information": {"tr": "Ek bilgi", "kk": "Қосымша мәлімет", "ru": "Дополнительно"}}


def desc_heads(html, lang):
    """bitig's English section headings in the page language (the text itself stays as bitig wrote it)."""
    if lang == "en":
        return html
    return re.sub(r"<h3>([^<]+)</h3>", lambda m: f'<h3 lang="{lang}">{esc(DESC_HEADS.get(m.group(1).strip(), {}).get(lang, m.group(1)))}</h3>', html)


def repair_bitig_translations(D):
    """bitig.kz objects whose faces each restart at line 1: the corpus extractor gave every line the translation of the
    first line with its number (kamcorpus/sources/bitig.py, `x["no"] == ln["no"]`), so the second and later faces carry
    the first face's translations, in every language. Re-pair them by position from the raw texts pages the records
    already cite (other_lang_sources: en / ru / kk), where the page has exactly the corpus's lines in order."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from kamcorpus.sources.bitig import parse_texts, read_html
    fixed = []
    for wid, ls in D.lines.items():
        nos = [x["no"] for x in ls]
        if len(set(nos)) == len(nos):
            continue
        for L, path in (ls[0]["other_src"] or {}).items():
            if not (ROOT / path).is_file():
                continue
            _, pl = parse_texts(read_html(path))
            if [y["no"] for y in pl] != nos:
                continue
            for x, y in zip(ls, pl):
                if y.get("translation"):
                    x["tr"][L] = y["translation"]
                else:
                    x["tr"].pop(L, None)
            fixed.append(f"{wid}:{L}")
    print(f"  bitig translations re-paired by position: {len(fixed)} pages", flush=True)


def multi_reader_html(D, F, lang, depth):
    """One reader for every edition: rows aligned by content (rowalign); the runic and transcription come from a chosen
    edition, and any number of translation columns each show a chosen edition + language (JS; defaults are static)."""
    eds = editions_of(D, F)
    if not eds:
        return "", 0
    # rows: the longest edition's lines; every other edition aligned to them by what its lines say (rowalign: editions
    # number and divide lines differently), its unmatched lines getting rows of their own in its order
    order, slot, num_of, blk_of, sk_of = [], {}, {}, {}, {}
    for e in sorted(eds, key=lambda e: -len(e["lines"])):
        keys = edition_keys(e)
        sks = [rowalign.skeleton(x.get("tc") or x.get("tl") or "") for x in e["lines"]]
        if order:
            seq = rowalign.align([(k, sk_of[k]) for k in order], [(k, sk) for (k, _, _), sk in zip(keys, sks)])
        else:
            seq = [("l", None, i) for i in range(len(keys))]
        new = []
        for op, j, i in seq:
            if op == "r":
                new.append(order[j])
                continue
            (lk, n, lab), x = keys[i], e["lines"][i]
            if op == "m":
                k = order[j]
            else:
                k, c = lk, 1
                while k in slot:                     # the number is taken by a row this line does not belong to
                    c += 1
                    k = f"{lk}·{e['id']}{'' if c == 2 else c}"
                slot[k], num_of[k], sk_of[k] = {}, n, []
            new.append(k)
            slot[k][e["id"]] = x
            blk_of.setdefault(k, {})[e["id"]] = lab
            sk_of[k].append(sks[i])
        order = new
    # options
    LN = {L: t("ln_" + L, lang) for L in ("en", "kk", "ru", "tr", "de")}
    tr_opts, run_opts, tc_opts, mt_ids = [], [], [], set()
    for e in eds:
        if e["kind"] == "bitig":
            run_opts.append((e["id"], e["credit"]))
            for L in LANGS:
                if any(x["tr"].get(L) for x in e["lines"]):
                    tr_opts.append((f'{e["id"]}-{L}', f'{LN.get(L, L)} · {e["credit"]}', L))
        else:
            if any(x.get("tok") or x.get("u") for x in e["lines"]):
                run_opts.append((e["id"], e["credit"]))
            trl = next((x.get("trl") for x in e["lines"] if x.get("trl")), None) or ("tr" if e["kind"] == "turkicacademy" else "en")
            if any(x.get("tr") for x in e["lines"]):
                tr_opts.append((f'{e["id"]}-x', f'{LN.get(trl, trl)} · {e["credit"]}', trl))
            if e["kind"] == "turkicacademy" and any(line_mt(x) for x in e["lines"]):
                tr_opts.append((f'{e["id"]}-m', f'{LN["en"]} ({t("mt_short", lang)}) · {e["credit"]}', "en"))
                mt_ids.add(f'{e["id"]}-m')
        if any((x.get("tc") or x.get("tl")) for x in e["lines"]):
            tc_opts.append((e["id"], e["credit"]))
    run_def = run_opts[0][0] if run_opts else None
    tc_def = run_def if any(i == run_def for i, _ in tc_opts) else (tc_opts[0][0] if tc_opts else None)
    # a published translation first; the machine English is the default only on English pages with no human English
    hum = [o for o in tr_opts if o[0] not in mt_ids]
    pref = ([o for o in hum if o[2] == lang] or (([o for o in tr_opts if o[0] in mt_ids]) if lang == "en" else [])
            or [o for o in hum if o[2] == "en"] or hum or tr_opts)
    tr_def = [pref[0][0]] if pref else []
    # rows
    notes_all, lis, marked, cur_lab, extra_eds = {}, [], 0, "", {}
    cur_omen, lnw = "", 0
    width = max((len(k) for k in order if k.isdigit()), default=2)
    for ri, k in enumerate(order):
        cells = slot[k]
        runs, tcs, trs = [], [], []
        for e in eds:
            x = cells.get(e["id"])
            if x is None:
                continue
            hid = lambda on: "" if on else " hidden"
            if e["kind"] == "bitig":
                notes_all.update(x["notes"])
                tcw = [w.strip() for w in x["tc"].split(":") if w.strip()]
                words_ok = x["status"] == "unicode" and len(tcw) == len(x["words"]) and len(tcw) > 1
                al = None if words_ok or x["status"] != "unicode" else wordalign.align(x["u"], x["tc"])
                if al:
                    tc_html, rune_ = aligned_tc_html(al[1], x["notes"]), aligned_rune_html(x["u"], al[0])
                else:
                    tc_html = ('<span class="sep"> : </span>'.join(f'<span class="w" data-w="{j}">{fn_links(w, x["notes"], "tn")}</span>'
                                                                    for j, w in enumerate(tcw)) if words_ok else fn_links(nb(x["tc"]), x["notes"], "tn"))
                    rune_ = rune_html(x, words_ok)
                runs.append(f'<div class="rx" data-sig="{esc(e["sig"])}" data-ed="{e["id"]}"{hid(e["id"] == run_def)}>{rune_}'
                            + (f'<button class="cp" type="button" data-copy="{esc(x["tc"])}">{esc(t("copy_tr", lang))}</button>'
                               if x["status"] != "unicode" else "") + '</div>')
                tcs.append(f'<p class="ln-tc" lang="otk-Latn" data-sig="{esc(e["sig"])}" data-ed="{e["id"]}"{hid(e["id"] == tc_def)}>{tc_html}</p>')
                for L in LANGS:
                    if x["tr"].get(L):
                        o_ = f'{e["id"]}-{L}'
                        trs.append(f'<p class="tx{" c1" if o_ in tr_def else ""}" data-o="{o_}" data-sig="{esc(e["sig"])}" lang="{L}" title="{esc(e["credit"])}"{hid(o_ in tr_def)}>{esc(x["tr"][L])}</p>')
            else:
                f1, tc = strip_face(x.get("tc"))
                f2, tr = strip_face(x.get("tr"))
                tc = tc or x.get("tl") or ""
                rune, tc_al = "", None
                if x.get("tok"):
                    chars = [" " if "sp" in k else "#" if "num" in k else (k.get("u") or "?") for k in x["tok"]]
                    al = wordalign.align("".join(chars), tc) if tc and all(len(c_) == 1 for c_ in chars) else None
                    rune = glyphs.unicode_html(x["tok"], al[0] if al else None) + glyphs.printed_html(x.get("ap"), t("printed", lang).lower())
                    tc_al = al[1] if al else None
                    marked += x.get("conf") not in ("high", None)
                elif x.get("u"):
                    al = wordalign.align(x["u"], tc) if tc else None
                    rh = aligned_rune_html(x["u"], al[0]) if al else rune_html({"status": "unicode", "u": x["u"]})
                    rune = rh.replace('class="rune"', f'class="rune{" rune--dim" if x.get("conf") in ("low", "shape") else ""}"', 1)
                    tc_al = al[1] if al else None
                if rune:
                    runs.append(f'<div class="rx" data-sig="{esc(e["sig"])}" data-ed="{e["id"]}"{hid(e["id"] == run_def)}>{rune}</div>')
                if tc:
                    tcs.append(f'<p class="ln-tc" lang="otk-Latn" data-sig="{esc(e["sig"])}" data-ed="{e["id"]}"{hid(e["id"] == tc_def)}>'
                               f'{aligned_tc_html(tc_al, {}) if tc_al else esc(nb(tc))}</p>')
                if tr:
                    o_ = f'{e["id"]}-x'
                    trl = x.get("trl") or ("tr" if e["kind"] == "turkicacademy" else "en")
                    alt = (x.get("edition") or "") != e["edition"]     # a line from another reading than the column's
                    if alt:
                        lc, _v, ci_ = edition_credit(e["kind"], x.get("edition"), entry=e.get("wid", "").rsplit(":", 1)[-1] if e["kind"] == "turkicacademy" else None)
                        extra_eds[lc] = ci_
                    else:
                        lc = e["credit"]
                    trs.append(f'<p class="tx{" c1" if o_ in tr_def else ""}{" alt" if alt else ""}" data-o="{o_}" '
                               f'data-sig="{esc(sig_of(lc) if alt else e["sig"])}" lang="{esc(trl)}" title="{esc(lc)}"{hid(o_ in tr_def)}>{esc(tr)}</p>')
                    m_ = line_mt(x) if e["kind"] == "turkicacademy" else None
                    if m_:
                        o_ = f'{e["id"]}-m'
                        trs.append(f'<p class="tx{" c1" if o_ in tr_def else ""}" data-o="{o_}" data-sig="{esc(e["sig"])}" lang="en" '
                                   f'title="{esc(mt.label(m_))}"{hid(o_ in tr_def)}>{esc(m_["en"])}</p>')
        # a line missing from the chosen edition shows another edition's text, marked
        def fallback(items, marker):
            if items and not any(marker in it for it in items):
                items[0] = items[0].replace(" hidden>", ">", 1).replace('class="', 'class="fb ', 1)
        fallback(runs, f'data-ed="{run_def}">')
        fallback(tcs, f'data-ed="{tc_def}">')
        if tr_def and trs and not any(' c1"' in x for x in trs):
            trs[0] = trs[0].replace(" hidden>", ">", 1).replace('class="tx', 'class="tx c1 fb', 1)
        lab = next((blk_of[k][e["id"]] for e in eds if e["id"] in cells and blk_of[k].get(e["id"])), "")
        if lab and lab != cur_lab:
            lis.append(f'<li class="ln-head"><span>{esc(lab)}</span></li>')
        cur_lab = lab or cur_lab
        rids = " ".join(x["rid"] for x in cells.values())
        n_ = num_of.get(k, k)
        no = n_.zfill(width) if n_.isdigit() else n_
        irk = re.match(r"^(Irk ?\d+(?:\+Conclusion)?): (\d+)\((r|l)\):(\d+)$", no)   # VATEC Irk Bitig: omen, page(side), line
        if irk:
            omen = re.sub(r"^Irk ?", "Irk ", irk.group(1)).replace("+", " + ")
            if omen != cur_omen:
                lis.append(f'<li class="ln-head"><span>{esc(omen)}</span></li>')
                cur_omen = omen
            no = f"{irk.group(2)}{irk.group(3)}:{irk.group(4)}"
        lnw = max(lnw, len(no))
        have = "".join(dict.fromkeys(e["short"] for e in eds if e["id"] in cells))
        lis.append(f'<li class="ln" id="l{ri + 1}" data-rid="{esc(rids)}" data-have="{have}" tabindex="-1">'
                   f'<a class="ln-no" href="#l{ri + 1}" title="{esc(rids)}">{esc(no)}' + (f'<span class="ln-eds m" title="{esc(", ".join(e["credit"] for e in eds if e["id"] in cells))}">{have}</span>' if len(eds) > 1 else "") + '</a>'
                   f'<div class="ln-orig">{"".join(runs)}{"".join(tcs)}</div>{"".join(trs)}</li>')
    # toolbar: layers, sources, translation columns
    opt = lambda opts, sel: "".join(f'<option value="{esc(v)}"{" selected" if v == sel else ""}>{esc(lb)}</option>' for v, lb, *_ in opts)
    printed = any(x.get("ap") for e in eds for x in e["lines"])
    bar = (f'<div class="rbar mrbar" role="toolbar" aria-label="Reader"><div class="chips">'
           + (f'<button type="button" class="chip" data-layer="ap" aria-pressed="true">{esc(t("printed", lang))}</button>' if printed else "")
           + f'<button type="button" class="chip" data-layer="rune" aria-pressed="true">{esc(t("runic", lang))}</button>'
           f'<button type="button" class="chip" data-layer="tc" aria-pressed="true">{esc(t("transcription", lang))}</button>'
           f'<button type="button" class="chip" data-layer="tr" aria-pressed="true">{esc(t("translation", lang))}</button></div>'
           + f'<div class="seg size" role="group" aria-label="{esc(t("text_size", lang))}"><button type="button" data-size="-1">A−</button>'
           f'<button type="button" data-size="1">A+</button></div>{keys_hint(lang)}</div>'
           + (sign_legend(lang) if marked or printed else ""))
    # column header: each column names its edition where it is read (pickers when there is a choice)
    def picker(key, pick, opts, sel):
        lab = f'<span class="colh__l">{esc(t(key, lang))}</span>'
        if len(opts) > 1:
            return f'<label class="colh">{lab}<select data-pick="{pick}">{opt(opts, sel)}</select></label>'
        return f'<span class="colh">{lab}<span class="colh__n">{esc(opts[0][1])}</span></span>' if opts else ""
    add_btn = (f'<button type="button" class="trc__add" title="{esc(t("add_col", lang))}" aria-label="{esc(t("add_col", lang))}">+</button>'
               if len(tr_opts) > 1 else "")
    trcs = "".join(f'<label class="sel trc"><select data-col="{j}">{opt(tr_opts, d)}</select>'
                   + (add_btn if j == len(tr_def) - 1 else "") + '</label>' for j, d in enumerate(tr_def))
    head = (f'<div class="ln ln-cols trcols" data-opts=\'{esc(json.dumps([[v, lb] for v, lb, _ in tr_opts], ensure_ascii=False))}\' '
            f'data-def="{esc(" ".join(tr_def))}" data-add="{esc(t("add_col", lang))}" data-hide="{esc(t("hide_col", lang))}">'
            f'<span class="ln-no"></span><div class="colh-orig">{picker("runic", "rx", run_opts, run_def)}{picker("transcription", "tc", tc_opts, tc_def)}</div>'
            f'{trcs}</div>')
    ta_l = []
    for e in eds:
        f_ = _ALL_TB.get(e.get("wid") or "") if e["kind"] == "turkicacademy" else None
        lk = tbyk_link(f_["volume"], f_["pdf_page"], f_.get("url"), f_.get("raw"), lang) if f_ else ""
        if lk and lk not in ta_l:
            ta_l.append(lk)
    ta_pages = f'<p class="small muted">{esc(t("pg_as_given", lang))} {" · ".join(ta_l)}</p>' if ta_l else ""
    # key: every edition shown, with its tag, full citation and where it came from
    key_rows = [(e["sig"], e["credit"], e["cite"], f'{e["via"]} · {plural(len(e["lines"]), "lines", lang)}') for e in eds]
    key_rows += [(sig_of(nm), nm, ci, "") for nm, ci in extra_eds.items() if nm not in {e["credit"] for e in eds}]
    key = (f'<details class="edkey"><summary>{esc(t("editions", lang))} <span class="m">{len(key_rows)}</span></summary><dl>'
           + "".join(f'<div><dt><span class="sig m">{esc(sg)}</span> {esc(nm)}</dt><dd>{esc(ci)}'
                     + (f' <span class="muted">— {esc(vi)}</span>' if vi else "") + '</dd></div>' for sg, nm, ci, vi in key_rows)
           + '</dl>' + ta_pages + '</details>')
    notes = ""
    if notes_all:
        notes = (f'<details class="notes"><summary>{esc(t("notes", lang))} <span class="m">{len(notes_all)}</span></summary><ol class="fnlist">'
                 + "".join(f'<li id="tn-{k}" value="{k}">{esc(v)} <a href="#" class="fnback" aria-label="back">↩</a></li>'
                           for k, v in sorted(notes_all.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0))
                 + "</ol></details>")
    html = (f'{bar}<div class="mrw" style="--ntr:{max(1, len(tr_def))}">{head}'
            f'<ol class="reader reader--multi"{f' style="--lnw: {lnw + 2}ch"' if lnw > 4 else ""} aria-label="{esc(t("sec_text", lang))}">{"".join(lis)}</ol></div>'
            f'{detached_html(eds, lang)}{key}{notes}')
    return html, len(order)


TR_SEP = {"en": ("Translation printed separately", "The catalogue prints this translation apart from the text; its lines do not match the text's line numbers, so it is shown here as printed."),
          "tr": ("Ayrı basılmış çeviri", "Katalog bu çeviriyi metinden ayrı basar; satırları metnin satır numaralarına denk gelmediği için burada basıldığı gibi verilir."),
          "kk": ("Бөлек басылған аударма", "Каталог бұл аударманы мәтіннен бөлек басқан; оның жолдары мәтін жолдарының нөмірлеріне сәйкес келмейді, сондықтан мұнда басылғандай беріледі."),
          "ru": ("Перевод, напечатанный отдельно", "Каталог печатает этот перевод отдельно от текста; его строки не совпадают с нумерацией строк текста, поэтому он дан здесь так, как напечатан.")}


def detached_html(eds, lang):
    """Translations a catalogue entry prints as a block of their own (finds.tidy_catalogue_lines): shown as printed,
    under the reader, each line with its record id."""
    out = []
    for e in eds:
        det = (_ALL_TB.get(e.get("wid") or "") or {}).get("detached") if e["kind"] == "turkicacademy" else None
        if not det:
            continue
        h, note = TR_SEP[lang]
        trl = next((x.get("trl") for x in det if x.get("trl")), None) or "tr"
        items = "".join(f'<li data-rid="{esc(x["rid"])}"><span class="m ln-no" title="{esc(x["rid"])}">{esc(_line_parts(x, i)[1])}</span>'
                        f'<span lang="{esc(trl)}">{esc(x["tr"])}</span></li>' for i, x in enumerate(det))
        out.append(f'<details class="trsep"><summary>{esc(h)} <span class="sig m">{esc(e["sig"])}</span> <span class="m">{len(det)}</span></summary>'
                   f'<p class="muted small">{esc(note)}</p><ol>{items}</ol></details>')
    return "".join(out)


def cat_lines_html(lines, lang, prefix="l", tr_label="TR"):
    """Reader rows for catalogue / runiform lines (runic from runic_unicode, transcription, translation)."""
    nums = [re.sub(r"^line\s*", "", x["loc"]) for x in lines]
    width = len(str(max((int(n) for n in nums if n.isdigit()), default=len(lines))))
    lis, face, na_said = [], None, False
    for i, x in enumerate(lines):
        f1, tc = strip_face(x.get("tc"))
        f2, tr = strip_face(x.get("tr"))
        f = f1 or f2
        if f and f != face:
            lis.append(f'<li class="ln-head"><span>{esc(f)}</span></li>')
            face = f
        tc = tc or x.get("tl") or ""
        u = x.get("u")
        conf = x.get("conf")
        rune = ""
        tok = x.get("tok")
        if tok:                                              # sign by sign: as printed + Unicode with per-sign info
            rune = glyphs.unicode_html(tok) + glyphs.printed_html(x.get("ap"), t("printed", lang).lower())
            u = None
        elif not u and x.get("u_hidden") and not na_said:      # said once per reading, not on every line
            lis.append(f'<li class="ln-na"><span class="rune-na">{esc(t("runic_na", lang))}</span></li>')
            na_said = True
        if u:
            dim = conf in ("low", "shape")
            rune = rune_html({"status": "unicode", "u": u}).replace('class="rune"', f'class="rune{" rune--dim" if dim else ""}"', 1)
        tl_ = x.get("trl") or ("tr" if tr_label == "TR" else "en")
        no = pad(nums[i] or str(i + 1), width)
        lis.append(
            f'<li class="ln" id="{prefix}{i + 1}" data-rid="{esc(x["rid"])}" tabindex="-1">'
            f'<a class="ln-no" href="#{prefix}{i + 1}" title="{esc(x["rid"])}{(" · runic: " + conf) if conf and (u or tok) else ""}">{esc(no)}'
            f'<span class="cf">{CONF_MARK.get(conf, "") if (u or tok) else ""}</span></a>'
            f'<div class="ln-orig">{rune}<p class="ln-tc" lang="otk-Latn">{esc(nb(tc))}</p></div>'
            f'<div class="ln-tr">' + (f'<p lang="{esc(tl_)}" data-tl="{esc(tl_)}" class="tl-any"><span class="tl">{esc(tl_)}</span>{esc(tr)}</p>' if tr else "")
            + '</div></li>')
    return "".join(lis)


def cat_reader_html(lines, lang, tr_label="TR"):
    marked = sum(1 for x in lines if (x.get("u") or x.get("tok")) and x.get("conf") not in ("high", None))
    printed = any(x.get("ap") for x in lines)
    return (f'{reader_bar(lang, marked, with_tl=False, printed=printed)}<ol class="reader reader--cat" aria-label="{esc(t("sec_text", lang))}">'
            f'{cat_lines_html(lines, lang, "l", tr_label)}</ol>')


def tiles(items, depth, lang):
    lis = []
    for it in items:
        if it.get("ext"):
            cap = f'{it["author"]} · {it["licence"]}'
            lis.append(f'<li><a class="tile ph tile--ext" href="{esc(it["page"])}" rel="noopener" title="{esc(it["title"])} — {esc(cap)}">'
                       f'<img src="{esc(it["thumb"])}" alt="{esc(it["title"])}" loading="lazy" decoding="async" referrerpolicy="no-referrer"></a>'
                       f'<span class="tile__cap" title="{esc(cap)}">{esc(cap)}</span></li>')
            continue
        cls = "slip" if it["paper"] else "ph"
        lis.append(f'<li><a class="tile {cls}" href="{rel(depth)}{it["full"]}" data-lb="{it["lb"]}" data-cap="{esc(it["cap"])}" '
                   f'data-src="{it["src"]}" data-raw="{esc(it["raw"])}" data-w="{it["w"]}" data-h="{it["h"]}" '
                   + (f'data-orig="{esc(it["orig"])}" ' if it.get("orig") else "")
                   + (f'data-pdf="{esc(it["pdf"])}" data-pdfl="{esc(it["pdfl"])}" ' if it.get("pdf") else "")
                   + f'id="{it["id"]}"><img src="{rel(depth)}{it["thumb"]}" alt="{esc(it["cap"])}" loading="lazy" decoding="async"></a>'
                   f'<span class="tile__cap"><span class="m">{esc(it["label"])}</span></span></li>')
    return "".join(lis)


def gallery_items(D, F, lang, ta_photos):
    """All images of a find, grouped: [(group label, [items])]; drawings first."""
    groups = []
    kind_lbl = {"pictures": {"en": "Photo", "tr": "Fotoğraf", "kk": "Фото", "ru": "Фото"}, "copies": {"en": "Copy", "tr": "Kopya", "kk": "Көшірме", "ru": "Копия"},
                "sizes": {"en": "Drawing", "tr": "Çizim", "kk": "Сызба", "ru": "Обмер"}}
    labels = {"pictures": t("photos", lang), "copies": t("copies", lang), "sizes": t("sizes", lang)}
    notes = []
    o = F.get("o")
    if o:
        bitig_lic = D.sources["bitig"]["licence"]
        for tab in ("copies", "sizes", "pictures"):
            items = []
            gal = o["galleries"][tab]
            ok = [g for g in gal if g.get("img")]
            for i, g in enumerate(ok):
                f = g["file"]
                ext = bool(f.get("external"))
                cap = g["captions"].get(lang) or g["captions"].get("en") or next(iter(g["captions"].values()), "")
                items.append({"full": g["img"]["full"], "thumb": g["img"]["thumb"], "w": g["img"]["w"], "h": g["img"]["h"],
                              "lb": tab, "cap": cap, "src": "BBAW" if ext else "BITIG", "lic": f.get("licence") if ext else bitig_lic,
                              "raw": f"{f['raw_path']} ({f['provenance']})", "id": f"img-{tab}-{i + 1}",
                              "label": f"{i + 1:02d}", "paper": tab != "pictures"})
            missing = [g for g in gal if not g.get("img") and not g.get("withheld")]
            withheld = [g for g in gal if g.get("withheld")]
            if missing:
                keys = ", ".join(g["key"] for g in missing)
                notes.append(f'<span title="{esc(keys)}">' + (t("img_lost", lang).replace("{n}", str(len(missing))) if not (lang == "en" and len(missing) == 1) else "1 more image on bitig.kz was not kept in the 2020 copy.") + '</span>')
            if withheld:
                notes.append(f'{len(withheld)} ' + {"en": "image(s) from the Digital Turfan Archive (BBAW), viewable at the archive:", "tr": "görsel Dijital Turfan Arşivi'nde (BBAW) görülebilir:",
                                                     "kk": "сурет Турфан цифрлық мұрағатында (BBAW):", "ru": "изобр. в Цифровом Турфанском архиве (BBAW):"}[lang]
                             + " " + ", ".join(f'<a href="{esc(g["withheld"])}" rel="noopener">{esc(g["withheld"].rsplit("/", 1)[-1])}</a>' for g in withheld))
            if items:
                groups.append((labels[tab], items))
    wids = F.get("tbs") or ([F["f"]["work_id"]] if F.get("kind") == "tb" else [])
    ta_lic = D.sources["turkicacademy"]["licence"]
    dr, ph, k = [], [], 0
    for wid in wids:
        tb = wid.rsplit(":", 1)[-1]
        title = (_ALL_TB.get(wid) or {}).get("title", "")
        tbf = _ALL_TB.get(wid) or {}
        for it in ta_photos.get(wid, []):
            k += 1
            off = finds.PAGE_OFF.get(it["raw_path"])
            pp = it["pdf_page_index"] - off if off is not None else None
            v_ = TBYK_VOL.get(tbf.get("volume"), (tbf.get("volume"), ""))[0]
            st = bwpick.stats([it["thumb"]]).get(it["thumb"])
            draw = bwpick.is_drawing(st)
            plate = (f' · plate: “{it["caption"]}”' if it.get("plate") else "")
            item = {"full": it["full"], "thumb": it["thumb"], "w": it["w"], "h": it["h"], "lb": "ta",
                    "cap": f"Türk Bitig Yazıtları Kataloğu, {tb} — {title}{plate}" + (f" (photo: {it['credit']})" if it.get("credit") else ""), "src": "TA", "lic": ta_lic,
                    "raw": f"{it['raw_path']}, PDF page index {it['pdf_page_index']}, image xref {it['xref']}", "id": f"img-ta-{k}",
                    "label": (f"{tb} p.{pp}" if pp and pp > 0 else f"{tb} PDF {it['pdf_page_index'] + 1}") + (" · plate" if it.get("plate") else "") + (f" · {it['credit']}" if it.get("credit") else ""), "paper": draw,
                    "pdf": f"{tbf['url']}#page={it['pdf_page_index'] + 1}" if tbf.get("url") else "",
                    "pdfl": f"TBYK {v_}, p. {pp}" if pp and pp > 0 else f"TBYK {v_}, PDF {it['pdf_page_index'] + 1}"}
            (dr if draw else ph).append(item)
    if dr:
        groups.insert(sum(1 for g in groups if g[0] in (labels["copies"], labels["sizes"])),
                      (f'{t("drawing", lang)} · TA', dr))
    if ph:
        groups.append((f'{t("photo", lang)} · TA', ph))
    ru_ids = F.get("rus") or ([F["f"]["work_id"]] if F.get("kind") == "u" else [])
    ru, k = [], 0
    for wid in ru_ids:              # figures on the Uppsala wiki page (each from a publication named in its file name)
        slug = wid.split(":", 1)[1].replace("_", " ")
        for it in RU_PHOTOS.get(wid, []):
            k += 1
            ru.append({"full": it["full"], "thumb": it["thumb"], "w": it["w"], "h": it["h"], "lb": "ru",
                       "cap": f"{it['credit']} — {slug}, A Database of Turkic Runiform Inscriptions (Uppsala), {RU_LIC}",
                       "src": "UPPSALA", "lic": RU_LIC, "id": f"img-ru-{k}", "label": it["credit"],
                       "raw": f"{it['raw_path']} ← {it['file_page']}", "orig": it["file_page"],
                       "paper": it["credit"] != "3D model"})
    if ru:
        groups.append(({"en": "Uppsala figures", "tr": "Uppsala görselleri", "kk": "Уппсала суреттері", "ru": "Иллюстрации Уппсалы"}[lang], ru))
    if F.get("commons"):        # openly licensed photos on Wikimedia Commons (shown from Commons, with author and licence)
        groups.append(("Wikimedia Commons", [dict(c, ext=True) for c in F["commons"]]))
    return groups, notes


def gallery_html(groups, notes, depth, lang):
    out = []
    # compact catalogue: every image visible; one row per group, label in a narrow column, small fixed-height tiles
    for label, items in groups:
        out.append(f'<div class="cg"><p class="cg__h">{esc(label)} <span class="m n">{len(items)}</span></p><ul class="gal gal--c">{tiles(items, depth, lang)}</ul></div>')
    if notes:
        out.append("".join(f'<p class="muted small">{n}</p>' for n in notes))
    return f'<div class="cat">{"".join(out)}</div>'


_RU_AUTH = re.compile(r"^(?P<who>.+?) (?P<yr>\d{4}), (?P<day>[^.]+)\. ‘(?P<title>.+?)’, in (?P<eds>.+?) \(eds\) (?P<db>.+?) ?, "
                      r"(?P<place>[^:]+): (?P<pub>.+?)\. URL: .*?\(accessed (?P<acc>[^)]+)\)\s*$")


def ru_cite(meta, url, lang):
    """Under an Uppsala data sheet: the citation the record itself asks for (its authorship line, from the saved page),
    set as a reference with the editors, the record's address and the database's licence (CC BY-NC-SA: attribution required)."""
    a = re.sub(r"\s+", " ", (meta or {}).get("authorship") or "").strip()
    m = _RU_AUTH.match(a)
    k = {"en": "Cite this record", "tr": "Kaydın künyesi", "kk": "Жазбаға сілтеме", "ru": "Как цитировать запись"}[lang]
    lic = {"en": "Licence", "tr": "Lisans", "kk": "Лицензия", "ru": "Лицензия"}[lang]
    if m:
        p = [x.strip() for x in m["who"].split(",")]
        who = " & ".join(f"{p[i]}, {p[i + 1]}" if i + 1 < len(p) else p[i] for i in range(0, len(p), 2))
        eds = " & ".join(x.strip() for x in m["eds"].split(","))
        ref = (f'{esc(who)} {m["yr"]}, {esc(m["day"])}. ‘{esc(m["title"])}’, in {esc(eds)} (eds), <i>{esc(m["db"].strip())}</i>. '
               f'{esc(m["place"])}: {esc(m["pub"])}. <a href="{esc(url)}" rel="noopener">{esc(url.split("//", 1)[-1])}</a> (accessed {esc(m["acc"])}).')
    elif a:
        ref = esc(a)
    else:
        ref = (f'‘{esc(url.rsplit("/", 1)[-1].replace("_", " "))}’, in {esc(RU_EDS.replace(", ", " & "))} (eds), '
               f'<i>A Database of Turkic Runiform Inscriptions</i>. <a href="{esc(url)}" rel="noopener">{esc(url.split("//", 1)[-1])}</a>.')
    return (f'<p class="cite"><span class="cite__k">{k}</span> <span class="cite__r">{ref}</span> '
            f'<span class="cite__l">{lic}: <a href="{RU_LIC_URL}" rel="license noopener">{RU_LIC}</a></span></p>')


def kv_table(rows, src_badge=None, cls=""):
    """rows: [(key, value, lang)] or [(key, value, lang, machine-translation record)]"""
    def td(v, lg, m=None):
        if not m:
            return f'<td lang="{lg}">{esc(v)}</td>'
        return f'<td><span class="mt" lang="en" title="{esc(mt.label(m))}">{esc(m["en"])}</span><span class="og" lang="{lg}">{esc(v)}</span></td>'
    trs = "".join(f'<tr><th scope="row">{esc(r[0])}</th>{td(*r[1:])}</tr>' for r in rows)
    return f'<table class="kv {cls}"><tbody>{trs}</tbody></table>'


def trmark(lang):
    """The small TR box that marks Turkish text quoted from the catalogue; pointless on Turkish pages."""
    return "" if lang == "tr" else ' <span class="tlm">TR</span>'


def tb_values(rows, lang):
    """The note over a catalogue data sheet and its table: on English pages the values show in machine English,
    with one button that puts the catalogue's Turkish back."""
    tab = kv_table(rows, cls="kv--2")
    if not any(len(r) > 3 and r[3] for r in rows):
        return tab if lang == "tr" else f'<p class="small muted">{esc(t("values_tr", lang))}</p>{tab}'
    return (f'<div class="mtw"><p class="small muted mtn">{esc(t("mt_note", lang))} '
            f'<button type="button" class="mtb" aria-pressed="false" data-on="{esc(t("mt_show_en", lang))}">{esc(t("mt_show_tr", lang))}</button></p>{tab}</div>')


def tb_sheet_rows(sheet, lang):
    # some entries' sheets swallowed text lines as keys: keep only real field labels
    return [(SHEET_LABELS.get(k, {}).get(lang, k), v, "tr", mt.get(k, v) if lang == "en" else None) for k, v in sheet.items()
            if v and v.strip() not in ("–", "-", "") and (k in SHEET_LABELS or k.startswith("Yazıt"))]


def sheet_html(D, F, lang, depth):
    blocks = []
    o = F.get("o")
    if o:
        links = D.links.get(F["oid"], [])
        if links:
            lis = []
            for l in links:
                w = D.works.get(l["work_id"], {})
                code = SRC_BADGE.get(l["source"], l["source"])
                meth = {"code": t("match_code", lang), "name": t("match_name", lang), "manual": t("match_manual", lang)}[l["method"]]
                ident = l["work_id"].rsplit(":", 1)[-1]
                lis.append(f'<tr><td>{badge(code)}</td><td class="m">{esc(ident)}</td><td>{esc(l["title"])}'
                           + (f' <span class="muted">· {esc(w.get("date_text"))}</span>' if w.get("date_text") else "")
                           + f'</td><td class="muted small" title="{esc(l["evidence"])}">{esc(meth)}</td></tr>')
            blocks.append(f'<h3 class="sub">{esc(t("same_monument", lang))} <span class="m n">{len(links)}</span></h3>'
                          f'<div class="tblwrap"><table class="stab"><tbody>{"".join(lis)}</tbody></table></div>')
        dl = lang if o["dates"].get(lang) else ("en" if o["dates"].get("en") else next(iter(o["dates"]), None))
        rows = [(t("date", lang) + (f" ({dl.upper()})" if dl != lang else ""), o["dates"][dl], dl)] if dl else []
        if rows:
            blocks.append(f'<h3 class="sub">Türik Bitig (bitig.kz) {badge("BITIG")}</h3>{kv_table(rows)}')
        for l in links:
            w = D.works.get(l["work_id"])
            if not w:
                continue
            if w["source"] == "turkicacademy":
                tb = l["work_id"].rsplit(":", 1)[-1]
                blocks.append(f'<h3 class="sub">Türk Bitig Yazıtları Kataloğu · <span class="m">{esc(tb)}</span> {badge("TA")} '
                              f'<span class="pgref">{tbyk_link(w["meta"].get("volume"), w["meta"].get("pdf_page_index"), w.get("url"), w.get("raw"), lang, True)}</span></h3>'
                              f'{tb_values(tb_sheet_rows(w["meta"].get("sheet", {}), lang), lang)}')
            elif w["source"] == "runiform":
                ds = w["meta"].get("datasheet", {})
                blocks.append(f'<h3 class="sub">Runiform (Uppsala) · {esc(w["title"])} {badge("UPPSALA")}</h3>'
                              f'{kv_table([(k, v, "en") for k, v in ds.items() if v], cls="kv--2")}{ru_cite(w["meta"], w["url"], lang)}')
    elif F["kind"] == "tb":
        f = F["f"]
        rows = tb_sheet_rows(f["sheet"], lang)
        for k, v in (f["meta"].get("other_sections") or {}).items():
            if re.search(r"Arkeolojik", k) and v:
                rows.append((t("context", lang), re.sub(r"\s+", " ", v), "tr", mt.get("arch", v) if lang == "en" else None))
        blocks.append(f'<h3 class="sub">Türk Bitig Yazıtları Kataloğu · <span class="m">{esc(f["id"])}</span> {badge("TA")} '
                      f'<span class="pgref">{tbyk_link(f["volume"], f["pdf_page"], f.get("url"), f.get("raw"), lang, True)}</span></h3>'
                      f'{tb_values(rows, lang)}')
    else:
        f = F["f"]
        blocks.append(f'<h3 class="sub">Runiform (Uppsala) · {esc(f["title"])} {badge("UPPSALA")}</h3>'
                      f'{kv_table([(k, v, "en") for k, v in f["datasheet"].items() if v], cls="kv--2")}{ru_cite(f["meta"], f["url"], lang)}')
    return "".join(blocks), sum(b.count("<tr>") for b in blocks)


REG_PRECISION = {"exact": "exact", "site": "lvl_site", "settlement": "lvl_site", "admin-unit": "lvl_district", "region": "lvl_region"}


def reg_coord(rg, lang):
    """The register's coordinates with how precise they are ("—" with the level when it gives the level only)."""
    p = (rg.get("geo_precision") or "").split(" (")[0].strip()
    if p in ("", "none"):
        return ""
    c = f'{float(rg["lat"]):.4f}, {float(rg["lon"]):.4f}' if rg.get("lat") and rg.get("lon") else "—"
    return f'{c} ({t(REG_PRECISION[p], lang) if p in REG_PRECISION else p})'


def register_sheet(F, lang):
    rg = F["reg"]

    def val(k):
        if k == "status":
            return st_label(rg[k], lang)
        if k == "geo_precision":
            return reg_coord(rg, lang)
        if k == "other_names" and rg[k].strip().lower() in ("no", "none", "-", "–"):
            return ""
        if k == "status_source" and public_text(rg[k]) == public_text(rg.get("source") or ""):
            return ""                       # the same citation as the source row below
        return public_text(rg[k]) if k in ("status_source", "source", "notes", "site", "other_names") else rg[k]
    rows = [(t(lbl, lang), val(key), lang if key in ("status", "geo_precision") else "en") for key, lbl in (
        ("name", "c_name"), ("other_names", "k_other_names"), ("region", "c_region"), ("country", "k_country"), ("site", "k_site"),
        ("geo_precision", "k_coord"), ("object_type", "k_object"), ("script_variety", "k_script"), ("date_text", "c_date"),
        ("first_published", "k_first_pub"), ("status", "status"), ("status_source", "status_note"), ("source", "k_source"))
        if rg.get(key) and val(key)]
    return (f'<h3 class="sub">{esc(t("reg_h", lang))} · <span class="m" title="{esc(rg["find_id"])}">{esc(disp_rf(rg["find_id"], F))}</span></h3>'
            f'{kv_table(rows, cls="kv--2")}', len(rows))


def signs_html(lines, lang):
    """Per-inscription sign inventory as a compact grid: each glyph drawn, its Unicode letter, value and count;
    confidence by colour; basis, evidence and glyph id on hover / tap (the sign popover) and in the tile's title."""
    inv = glyphs.inventory(lines)
    if not inv:
        return "", 0
    info = glyphs.info_json()
    lis, nlo = [], 0
    for gid, n, tok in inv:
        c = glyphs.cls_of(gid)
        inf = info.get(c, {}) if c else {}
        u = tok.get("u") or ""
        uv = tok.get("u_by_value")
        val = tok.get("value") or inf.get("v") or (glyphs.sign_value(u) if u else None)
        conf = tok.get("conf") or inf.get("c") or ""
        basis = tok.get("basis") or inf.get("b") or ""
        ev = " · ".join(x for x in (inf.get("dec"), f'fit {inf["fit"]}' if inf.get("fit") else "") if x)
        lo = conf in ("low", "none")
        nlo += lo
        tip = " · ".join(x for x in (f'{val or "?"}', t("cw_" + conf, lang) if conf else "", basis, ev, gid) if x)
        uc = (f'<span class="sgi__u" lang="otk">{esc(u)}</span>' if u else
              f'<span class="sgi__u sgi__u--by" lang="otk" title="≈">{esc(uv)}</span>' if uv else '<span class="sgi__u sgi__u--none">—</span>')
        lis.append(f'<li class="sgi{" " + c if c else ""}{" lo" if lo else " md" if conf == "medium" else ""}" tabindex="0" title="{esc(tip)}">'
                   + (f'<i class="{c}"></i>' if c else '<i class="gx"></i>')
                   + f'{uc}<span class="sgi__v m">{esc(val or "?")}</span><span class="sgi__n m">{n}</span></li>')
    legend = (f'<span class="sg-k"><span class="sg-k__s md"></span>{esc(t("cw_medium", lang))}</span>'
              f'<span class="sg-k"><span class="sg-k__s lo"></span>{esc(t("cw_low", lang))}</span>')
    return (f'<p class="muted small sg-note">{esc(t("signs_note", lang))} {legend}</p>'
            f'<ul class="inv sgi-grid">{"".join(lis)}</ul>'), len(inv)


def readings_html(D, F, lang, depth):
    blocks = []
    for l in D.links.get(F["oid"], []):
        w = D.works.get(l["work_id"])
        src_lines = (_ALL_TB.get(l["work_id"]) or _ALL_RU.get(l["work_id"]) or {}).get("lines") or D.wlines.get(l["work_id"], [])
        if not w or not src_lines:
            continue
        code = SRC_BADGE.get(w["source"], w["source"])
        ed = src_lines[0].get("edition") or ""
        ident = l["work_id"].rsplit(":", 1)[-1] if w["source"] == "turkicacademy" else w["title"]
        rid = re.sub(r"[^A-Za-z0-9_-]", "_", l["work_id"])
        body = ((sign_legend(lang) if any(x.get("tok") for x in src_lines) else "")
                + f'<ol class="reader reader--cat reader--mini">{cat_lines_html(src_lines, lang, "r" + rid[-12:] + "-", "TR" if w["source"] == "turkicacademy" else "EN")}</ol>')
        openattr = " open" if len(src_lines) <= 5 else ""
        blocks.append(
            f'<details class="reading" id="rd-{esc(rid)}"{openattr}><summary>{badge(code)} <span class="m">{esc(ident)}</span> '
            f'{esc(w["title"] if w["source"] == "turkicacademy" else "")} <span class="muted small">· {esc(ed)} · {plural(len(src_lines), "lines", lang)}</span> '
            f'{lic_badge(w["source"], lang, depth)}</summary>{body}</details>')
    return "".join(blocks), len(blocks)


def _litkey(authors, title, year):
    return (re.sub(r"\W+", "", fold(authors or "")), re.sub(r"\W+", "", fold(title or "")), str(year or "")[:4])


_LL = load_json(SITE / "build" / "vendor" / "litlinks" / "litlinks.json", {}) or {}
LITLINKS = {_litkey(e["authors"], e["title"], e["year"]): e for e in _LL.get("entries", [])}
SAME_WORK = {}
for _g in _LL.get("same_work", []):
    _ks = [_litkey(x["authors"], x["title"], x["year"]) for x in _g]
    for _k in _ks:
        SAME_WORK[_k] = _ks[0]
LL_CHECKED = _LL.get("checked", "")


_MB = {}


def tbyk_link(vol, idx, url, raw, lang, full=False):
    """'TBYK II, p. 337 ↗': the printed page (what scholars cite), linking the Turkic Academy's own PDF at that page
    (PDF page = index + 1); full=True adds a desktop-only preview button."""
    if idx is None or not url:
        return ""
    off = finds.PAGE_OFF.get(raw)
    printed, pdf1 = (idx - off if off is not None else None), idx + 1
    v = TBYK_VOL.get(vol, (vol, ""))[0]
    if raw not in _MB:
        p_ = ROOT / (raw or "")       # cached with the other PDF values: a build bundle has no PDFs
        _MB[raw] = finds._pdf_cached("size", raw, (), lambda: f"{round(p_.stat().st_size / 1e6)} MB") or ""
    size = _MB[raw]
    href_ = f"{url}#page={pdf1}"
    lbl = f"TBYK {v}, p. {printed}" if printed and printed > 0 else f"TBYK {v}, PDF {pdf1}"
    a = (f'<a class="ext pg" href="{esc(href_)}" target="_blank" rel="noopener" '
         f'title="{esc(t("pg_open", lang))} · turkicacademy.org{" · " + size if size else ""}">{esc(lbl)} ↗</a>')
    if not full:
        return a
    return (a + f' <button type="button" class="pgv" data-src="{esc(href_)}&amp;view=FitH" data-open="{esc(t("pg_preview", lang))}" '
                f'data-close="{esc(t("pg_close", lang))}" data-size="{esc(size)}" aria-expanded="false">{esc(t("pg_preview", lang))}</button>')


def pub_html(p):
    au = p.get("authors") or ""
    yr = p.get("year") or ""
    ti = re.sub(r";\s*exact title not captured(?=\])", "", p.get("title") or "")      # a placeholder title keeps its bracket, not the note
    ve = public_text(" ".join(x for x in (p.get("venue"), p.get("volume_pages")) if x))
    if not ti:
        raw_ = public_text(p.get("citation_raw") or "")
        h = esc(raw_) if len(raw_) < 360 else f'<span class="clamp3" title="{esc(raw_[:1500])}">{esc(raw_)}</span>'
    else:
        h = (f'<span class="au">{esc(au)}</span> {esc(yr)}. <span class="ti">{esc(ti)}</span>' + (f". {esc(ve)}" if ve else ""))
    ll = LITLINKS.get(_litkey(au, ti, yr)) or {}
    dead = {d["url"] for d in ll.get("dead", [])}
    url = re.sub(r"\s*\(404 when fetched\)\s*$", "", p.get("doi_url") or "")
    if url:
        full = url if url.startswith("http") else "https://doi.org/" + url
        lbl = "doi ↗" if "doi.org/" in full or re.match(r"10\.\d{4,}/", url) else (re.sub(r"^https?://(www\.)?", "", full).split("/")[0] + " ↗")
        if full in dead or url in dead:     # the register's link did not load when checked: say so, offer the Wayback Machine
            h += (f' <a class="ext ext--dead" href="{esc(full)}" rel="noopener" title="{esc(full)} — did not load when checked on {esc(LL_CHECKED)}">{esc(lbl)}</a>'
                  f' <a class="ext" href="https://web.archive.org/web/*/{esc(full)}" rel="noopener" title="Wayback Machine: archived copies of this link">archive ↗</a>')
        else:
            h += f' <a class="ext" href="{esc(full)}" rel="noopener" title="{esc(full)}">{esc(lbl)}</a>'
    for a in ll.get("add", []):              # links the register does not give, found by a link check (source on hover)
        lbl = {"doi": "doi ↗", "pdf": "pdf ↗"}.get(a["kind"]) or (re.sub(r"^https?://(www\.)?", "", a["url"]).split("/")[0] + " ↗")
        h += (f' <a class="ext ext--add" href="{esc(a["url"])}" rel="noopener" '
              f'title="{esc(a["url"])} — not in the register; found via {esc(a["via"])}, checked {esc(a["checked"])}">{esc(lbl)}</a>')
    if (p.get("open_access") or "") == "yes":
        h += ' <span class="badge">OA</span>'
    if "derived" in (p.get("parse_method") or ""):
        h += ' <span class="muted small" title="parsed automatically from the catalogue bibliography">◦</span>'
    return h


def lit_items(F):
    """[(html, source code, find-level label)] for a record: register publications, else the catalogue list."""
    if F.get("pubs"):
        return [(pub_html(p), "REG", p["pub_id"]) for p in F["pubs"]]
    out = []
    if F["kind"] == "bitig":
        for w in F["tbs"]:
            tb = _ALL_TB.get(w)
            if tb:
                out += [(r, "TA", tb["id"]) for r in tb["lit"]]
    elif F["kind"] == "tb":
        out += [(r, "TA", F["f"]["id"]) for r in F["f"]["lit"]]
    for key in [F["siglum"], F.get("fid")] + [w.rsplit(":", 1)[-1] for w in F.get("tbs") or []]:
        for row in _REG_LIT.get(key, []):
            out.append((row.get("reference") or row.get("citation") or "", "REG", key))
    seen, uniq = set(), []
    for r, s, k in out:
        kk = fold(r)[:140]
        if kk not in seen:
            seen.add(kk)
            uniq.append((esc(r), s, k))
    return uniq


def literature_html(items, lang):
    reg = items and items[0][1] == "REG"
    lis = "".join(f'<li><span class="m ref__n">[{i + 1:02d}]</span><span class="ref">{r}</span></li>' for i, (r, s, k) in enumerate(items))
    note = (f'<p class="muted small">{esc(t("reg_h", lang))} (◦ {esc(t("lit_auto", lang))}; OA = {esc(t("oa", lang))}).</p>' if reg else
            f'<p class="muted small">{badge("TA")} Türk Bitig Yazıtları Kataloğu — “Yazıt Üzerinde Yapılan Çalışmalar”.</p>')
    return f'<ol class="lit">{lis}</ol>{note}'


def sources_table(D, F, lang, depth, ta_photos):
    rows = []
    o = F.get("o")

    def row(item, rec, raw, src, url="", link=""):
        u = link or (f'<a href="{esc(url)}" rel="noopener">{esc(url)}</a>' if url.startswith("http") else esc(url))
        rows.append(f'<tr><td>{item}</td><td class="m small">{rec}</td><td class="m small raw">{esc(raw)}</td><td class="small">{u}</td></tr>')
    if o:
        lines = D.lines.get(o["work_id"], [])
        eds = sorted({l["edition"] for l in lines if l["edition"]})
        if lines:
            row(f'{badge("BITIG")} {esc(t("reading_by", lang))} + {esc(t("translation", lang))}: {esc("; ".join(eds))}. N. Bazylkhan (2005), '
                f'eds M. Abuseitova, B. Bukhatuly', f'{esc(lines[0]["rid"])} … {esc(lines[-1]["rid"])}', lines[0]["raw"], "bitig")
        lis = []
        for key, pg in sorted(o["pages"].items()):
            tab, L, *rest = key.split(":")
            tabn = {"m0": "Definition", "m1": "Texts", "m2": "Pictures", "m3": "Copies", "m4": "Sizes"}.get(tab, tab)
            lis.append(f'<li>{esc(tabn)} ({L}{" " + rest[0] if rest else ""}) · <a href="{esc(pg["url"])}" rel="noopener">{esc(pg["url"])}</a> · '
                       f'<span class="m small muted">{esc(pg["raw_path"])} · {esc(pg["provenance"])}</span></li>')
        main_url = next((pg["url"] for k, pg in sorted(o["pages"].items()) if k.startswith("m0:en")), None) or \
            f"https://bitig.kz/?mod=1&tid=1&oid={F['oid']}&lang=e"
        wb = "https://web.archive.org/web/2020/" + main_url
        rows.append(f'<tr><td colspan="4">{badge("BITIG")} <b>bitig.kz scrape (2020)</b> — <a href="{esc(wb)}" rel="noopener">'
                    f'{esc(main_url.replace("https://", ""))}</a> <span class="muted small">(Wayback Machine; bitig.kz is offline)</span>'
                    f'<details class="pgs"><summary>{len(lis)} pages</summary><ul class="pglist">{"".join(lis)}</ul></details></td></tr>')
        for l in D.links.get(F["oid"], []):
            w = D.works.get(l["work_id"])
            if not w:
                continue
            wl = (_ALL_TB.get(l["work_id"]) or {}).get("lines") or D.wlines.get(l["work_id"], [])
            ed = (wl[0]["edition"] if wl else None) or w["source"]
            row(f'{badge(SRC_BADGE.get(w["source"], w["source"]))} {esc(ed)}', esc(l["work_id"]),
                (w["raw"] or "") + (f', PDF page index {w["meta"].get("pdf_page_index")}' if w["source"] == "turkicacademy" else ""), w["source"], w.get("url") or "",
                tbyk_link(w["meta"].get("volume"), w["meta"].get("pdf_page_index"), w.get("url"), w.get("raw"), lang) if w["source"] == "turkicacademy" else "")
    elif F["kind"] == "x":
        rg = F["reg"]
        row(f'{badge("REG")} {esc(t("reg_h", lang))}', esc(rg["find_id"]), "corpus/curation/runic_finds_register.csv", "", rg.get("source") or "")
    else:
        f = F["f"]
        src = "turkicacademy" if F["kind"] == "tb" else "runiform"
        ed = (f["lines"][0]["edition"] if f["lines"] else None) or ("Türk Bitig Yazıtları Kataloğu, Turkic Academy" if src == "turkicacademy" else "runiform DB")
        rec = f'{esc(f["work_id"])}' + (f'<br>{esc(f["lines"][0]["rid"])} … {esc(f["lines"][-1]["rid"])}' if f["lines"] else "")
        row(f'{badge(SRC_BADGE[src])} {esc(ed)}', rec, (f["raw"] or "") + (f', PDF page index {f["pdf_page"]}' if src == "turkicacademy" else ""), src, f.get("url") or "",
            tbyk_link(f["volume"], f["pdf_page"], f.get("url"), f.get("raw"), lang) if src == "turkicacademy" else "")
        if any(x.get("u") for x in f["lines"]):
            m = next(x["method"] for x in f["lines"] if x.get("u"))
            row(f'{esc(t("runic", lang))} → Unicode ({ {"en": "derived", "tr": "türetilmiş", "kk": "туынды", "ru": "производное"}[lang]})', esc(m), "corpus.sqlite: runic_unicode (kamcorpus/derived_runic.py)", src)
    L = F["loc"]
    if F.get("regs") and F["kind"] != "x":
        row(f'{badge("REG")} {esc(t("reg_h", lang))}', " ".join(esc(r["find_id"]) for r in F["regs"]), "corpus/curation/runic_finds_register.csv", "")
    for x in F.get("ext") or []:
        if x["src"] == "ALTAI":
            row(f'Runic Monuments of Gorno-Altai (Tybykova &amp; Nevskaya) · {esc(x["id"])}' + (f' · {x["imgs"]} photos / drawings at the source' if x.get("imgs") else ""),
                esc(x["id"]), "site/build/sources/altai_frankfurt.json", "", x["url"])
        else:
            row(esc(x["label"]) + (f' · <span class="muted">{esc(x["rights"])}</span>' if x.get("rights") else ""), esc(x["id"]),
                x.get("file") or "site/build/sources/manuscripts_3d_commons.json", "", x["url"])
    for c in F.get("commons") or []:
        row(f'Wikimedia Commons · {esc(c["title"])} · {esc(c["author"])} · {esc(c["licence"])}', "", "site/build/sources/manuscripts_3d_commons.json", "", c["page"])
    if F.get("wb"):                                  # the ≠ popup's statements, each with its own record
        row(f'≠ {esc(whereabouts.t("title", lang))}', "<br>".join(esc(c["source"]["record"]) for c in F["wb"] if c["kind"] != "moved"),
            whereabouts.REL, "", "")
    row(f'{esc(t("k_coord", lang))}: {coord_cell(F, lang, True)}', esc(L.get("via") or ""),
        "site/build/gazetteer.json" if L["level"] not in ("exact", "none", "region") and "register" not in (L.get("via") or "") else (L.get("label") or ""), "")
    head = f'<thead><tr><th>{esc(t("item", lang))}</th><th>{esc(t("record", lang))}</th><th>{esc(t("raw_file", lang))}</th><th>URL</th></tr></thead>'
    ft = ""
    if o and o["fulltext"]:
        lis = []
        for f in o["fulltext"]:
            fl = f.get("file") or {}
            lost = fl.get("truncated")
            h = f"{rel(depth)}files/{fl['raw_path'].rsplit('/', 1)[-1]}" if fl and not lost else None
            wb = "https://web.archive.org/web/2020/http://bitig.kz/" + f["href"].lstrip("/")
            if lost:
                extra = (f' <span class="small muted">— {esc(t("ft_lost", lang))} · <a href="{esc(wb)}" rel="noopener">Wayback Machine</a> · '
                         f'<span class="m">{esc(fl["raw_path"])}</span></span>')
            elif fl.get("fix"):
                extra = (f' <span class="small muted m">{esc(fl["fix"]["raw_path"])} (Wayback {esc(str(fl["fix"].get("ts", "")))}; '
                         f'2020 mirror copy cut off: {esc(fl["raw_path"])})</span>')
            elif fl:
                extra = f' <span class="small muted m">{esc(fl["raw_path"])}</span>'
            else:
                extra = f' <span class="small muted">({esc(f["href"])} — not in corpus)</span>'
            lis.append('<li>' + (f'<a href="{h}">{esc(f["label"])}</a>' if h else esc(f["label"])) + extra + "</li>")
        ft = f'<h3 class="sub">{esc(t("fulltext", lang))}</h3><ul class="pubs">{"".join(lis)}</ul>'
    return f'<div class="tblwrap"><table class="stab stab--src">{head}<tbody>{"".join(rows)}</tbody></table></div>{ft}', len(rows)


def keys_hint(lang):
    """Keyboard shortcuts as a tooltip on the reader toolbar, not a line of text under the reading."""
    k = esc(t("keys", lang))
    return f'<span class="khint" tabindex="0" role="img" title="{k}" aria-label="{k}">?</span>'


def idstrip(D, F, lang, depth):
    r = rel(depth)
    cells = [(t("k_siglum", lang), f'<span class="m">{esc(F["siglum"])}</span>')]
    EXT_LBL = {"ALTAI": "Gorno-Altai", "BL": "British Library", "3D": "3D"}
    for x in F.get("ext") or []:
        cells.append((EXT_LBL.get(x["src"], x["src"]), f'<a href="{esc(x["url"])}" rel="noopener" title="{esc(x["label"])}">{esc(x.get("text") or (x["id"] if x["src"] != "3D" else "Sketchfab"))} ↗</a>'))
    if F.get("regs"):
        cells.append((t("k_register", lang), " ".join(f'<span class="m" title="{esc(r["find_id"])}">{esc(disp_rf(r["find_id"], F))}</span>' for r in F["regs"][:3])))
    rus = F.get("rus") or ([F["f"]["work_id"]] if F["kind"] == "u" else [])
    if rus:
        cells.append((t("k_uppsala", lang), " ".join(f'<span class="m">{esc(w.split(":", 1)[1].replace("_", " "))}</span>' for w in rus)))
    R = REGIONS[F["region"]]
    cells.append((t("k_region", lang), f'<a href="{r}{lang}/{region_path(F["region"])}">{esc(R["name"][lang])}</a>'))
    if F["date"].get(lang):
        cells.append((t("k_date", lang), f'<span class="m">{esc(F["date"][lang])}</span>'))
    if F["place"]:
        cells.append((t("k_place", lang), esc(F["place"])))
    cells.append((t("k_coord", lang), coord_cell(F, lang, True)))
    if F["nlines"]:
        cells.append((t("k_lines", lang), f'<span class="m">{F["nlines"]}</span>'))
    sh = {}
    if F["kind"] == "tb":
        sh = F["f"]["sheet"]
    elif F.get("tbs") and _ALL_TB.get(F["tbs"][0]):
        sh = _ALL_TB[F["tbs"][0]]["sheet"]
    for key, lbl in (("Yazıtın materyali", "k_material"), ("Yazıtın bugünkü yeri ve adresi", "k_held")):
        v = (sh.get(key) or "").strip()
        m = mt.get(key, v) if lang == "en" and v else None
        wb = whereabouts.btn(F, lang) if lbl == "k_held" else ""      # first, so the 2-line clamp never hides it
        if m:
            cells.append((t(lbl, lang), f'{wb}<span lang="en" title="{esc(v)} — {esc(mt.label(m))}">{esc(m["en"])}</span>', "clamp"))
        elif v and v not in ("–", "-"):
            cells.append((t(lbl, lang) + trmark(lang), f'{wb}<span lang="tr" title="{esc(v)}">{esc(v)}</span>', "clamp"))
    st = status_word(F)
    if st:
        rg = F["regs"][0]
        cells.append((t("status", lang), f'<span class="{"st--" + STATUS_CLS.get(st, "ok")}" title="{esc(public_text(rg.get("status_source") or "") or st)}">{esc(st_label(st, lang))}</span>'))
    if F["kind"] == "x":
        rg = F["reg"]
        for key, lbl in (("object_type", "k_object"), ("script_variety", "k_script"), ("country", "k_country")):
            if rg.get(key):
                cells.append((t(lbl, lang), esc(rg[key])))
    cells.append((t("k_sources", lang), "".join(badge(s) for s in F["src"])))
    # what the object is comes first (where, when, what of, where it is now), then coordinates and sources, then the
    # catalogue numbers (the siglum is already above the title); unknown labels (external ids) sort with the numbers
    bare = lambda k: re.sub(r"\s*<[^>]+>.*$", "", k)
    order = [t(x, lang) for x in ("k_region", "k_date", "k_place", "k_material", "k_held", "k_object", "k_script", "k_country",
                                  "k_lines", "status", "k_coord", "k_sources", "k_siglum")]
    rank = lambda c: order.index(bare(c[0])) if bare(c[0]) in order else len(order)
    cells.sort(key=rank)
    # on a phone only the key cells show; the rest open with "More"
    key = {t(x, lang) for x in ("k_region", "k_date", "k_place", "k_material", "k_lines")}
    out, n_more = [], 0
    for c in cells:
        k, v = c[0], c[1]
        kh = k if "tlm" in k else esc(k)
        more = bare(k) not in key
        n_more += more
        out.append(f'<div{" class=ids-x" if more else ""}><dt>{kh}</dt><dd class=clamp>{v}</dd></div>')
    if n_more:
        out.append(f'<div class="ids-more"><button type="button" aria-expanded="false">{esc(t("more", lang))} '
                   f'<span class="m">{n_more}</span></button></div>')
    return '<dl class="ids">' + "".join(out) + "</dl>"


def overview_svg():
    """The whole map's coastlines, lakes and borders as one small shared file, used as a CSS mask by the wide
    'where in Eurasia' map on find pages (the page draws the colour, so it follows the theme)."""
    base = geo.basemap(labels=False, box=None, fine=False, disp=360)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {geo.W} {geo.H}"><style>'
            '.grat,.river{display:none}path{fill:none;stroke:#000;stroke-width:4;stroke-linejoin:round;stroke-linecap:round}'
            '.lake{fill:#000;stroke-width:2}.border{stroke-width:2.2;opacity:.5}</style>'
            f'{base}</svg>')


def overview_html(F, lang, depth, box=None):
    """Wide map: the find's place in Eurasia (a dot; a ring when only the region is known) and the frame of the
    close-up map. Shared outline + a few positioned spans: about 300 bytes per page."""
    L = F["loc"]
    x, y = geo.xy(L["lon"], L["lat"])
    pct = lambda v, tot: f"{100 * v / tot:.2f}%"
    rough = L["level"] in ("none", "region", "country")
    fr = (f'<span class="ovw__box" style="left:{pct(box[0], geo.W)};top:{pct(box[1], geo.H)};width:{pct(box[2], geo.W)};'
          f'height:{pct(box[3], geo.H)}"></span>') if box else ""
    R = REGIONS[F["region"]]
    return (f'<figure class="ovw" role="img" aria-label="{esc(t("map", lang))}: {esc(R["name"][lang])}">'
            f'<a class="ovw__map" href="{rel(depth)}{lang}/{region_path(F["region"])}" title="{esc(R["name"][lang])}">'
            f'<span class="ovw__base"></span>{fr}<span class="ovw__pt{" ovw__pt--rough" if rough else ""}" '
            f'style="left:{pct(x, geo.W)};top:{pct(y, geo.H)}"></span></a></figure>')


def region_overview_html(key, lang, box):
    """Wide map for a region page: Eurasia with the frame of the region's close-up map (same markup as find pages)."""
    pct = lambda v, tot: f"{100 * v / tot:.2f}%"
    fr = (f'<span class="ovw__box" style="left:{pct(box[0], geo.W)};top:{pct(box[1], geo.H)};width:{pct(box[2], geo.W)};'
          f'height:{pct(box[3], geo.H)}"></span>')
    return (f'<figure class="ovw" role="img" aria-label="{esc(t("map", lang))}: {esc(REGIONS[key]["name"][lang])}">'
            f'<span class="ovw__map"><span class="ovw__base"></span>{fr}</span></figure>')


def rail_html(D, F, lang, depth, groups):
    r = rel(depth)
    out = []
    L = F["lead"]
    flat = [it for _, items in groups for it in items if not it.get("ext")]
    if L:
        it = next((x for x in flat if x["full"] == L["full"]), None)
        cap = (it["label"] + " · ") if it else ""
        src = it["src"] if it else ""
        out.append(f'<figure class="lead"><a class="{"slip" if L.get("drawing") else "ph"}" href="{r}{L["full"]}" data-open-href="{r}{L["full"]}">'
                   f'<img src="{r}{L["thumb"]}" alt="{esc(F["siglum"] + " " + F["name"][lang])}"></a><figcaption class="small muted"><span class="m">{esc(cap)}</span>{badge(src) if src else ""}</figcaption></figure>')
        rest = [x for x in flat if x["full"] != L["full"]][:4]
        if rest:
            out.append('<ul class="strip">' + "".join(
                f'<li><a class="{"slip" if x["paper"] else "ph"}" href="{r}{x["full"]}" data-open-href="{r}{x["full"]}"><img src="{r}{x["thumb"]}" alt="" loading="lazy"></a></li>'
                for x in rest) + "</ul>")
        if len(flat) > 1:
            out.append(f'<p class="small"><a href="#images">{esc(t("all_images", lang).replace("{n}", str(len(flat))))} →</a></p>')
    # two maps with one job each: where in Eurasia (wide), and what is around it (close-up, with the neighbours)
    if F["loc"]["level"] in ("none", "region", "country"):
        out.append(f'<div class="maps maps--one">{overview_html(F, lang, depth)}</div>'
                   f'<p class="small muted">{esc(t("region_only", lang))}</p>')
        return f'<aside class="rail">{"".join(out)}</aside>'
    others = [G for G in D.by_region.get(F["region"], [])]
    box = locator_box(F)
    near = [G for G in others if in_box(G, box)]
    out.append(f'<div class="maps">{overview_html(F, lang, depth, box)}'
               f'<figure class="locator">{map_svg(lang, depth, near, box=box, cls="map--loc", sel=F["fid"], region_labels=False, water_labels=False, disp=300, counts=False)}</figure></div>')
    return f'<aside class="rail">{"".join(out)}</aside>'


def record_page(D, F, lang, ta_photos):
    depth = 3
    r = rel(depth)
    nm = F["name"][lang]
    o = F.get("o")
    alts = []
    if o:
        alts = sorted({disp_name(o, L)[0] for L in LANGS} - {nm})
    elif F["kind"] == "tb" and F["f"]["title"] != nm:
        alts = [F["f"]["title"]] + ([F["f"]["alt"]] if F["f"]["alt"] else [])
    elif F["kind"] == "u" and F["f"]["alt"]:
        alts = [F["f"]["alt"]]
    if F.get("name_src") and F["name_src"][1] != nm and not any(F["name_src"][1] in a_ for a_ in alts):   # the source's own name, when the title is translated
        alts = [F["name_src"][1]] + alts
    groups, gnotes = gallery_items(D, F, lang, ta_photos) if F["kind"] != "x" else ([], [])
    nimg = sum(len(x) for _, x in groups)
    secs = []
    if F["kind"] == "x":
        rg = F["reg"]
        parts = [f'<p class="warn">{esc(t("not_in_corpus", lang))}</p>']
        if rg.get("notes"):
            parts.append(f'<div class="prose" lang="en"><p>{esc(public_text(rg["notes"]))}</p></div>')
        if rg.get("possible_same_as"):
            links_ = []
            for rf in rg["possible_same_as"].split():
                G = D.rf2rec.get(rf)
                links_.append(f'<a href="{href(G, lang, depth)}">{esc(G["siglum"])} {esc(G["name"][lang])}</a>' if G else esc(rf))
            parts.append(f'<p>{esc(t("possible_same", lang))}: {", ".join(links_)}</p>')
        secs.append((2, "description", t("sec_desc", lang), None, "".join(parts)))
    elif o:
        mr, nmr = multi_reader_html(D, F, lang, depth)
        if mr:
            secs.append((1, "text", t("sec_text", lang), nmr, mr))
        defn = o["definition"].get(lang) or o["definition"].get("en") or next(iter(o["definition"].values()), None)
        if defn and defn["html"]:
            dlang = lang if o["definition"].get(lang) else ("en" if o["definition"].get("en") else "kk")
            fl = "".join(f'<li id="fn-{k}" value="{k}">{esc(v)} <a href="#" class="fnback" aria-label="back">↩</a></li>'
                         for k, v in sorted(defn["notes"].items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0))
            secs.append((2, "description", t("sec_desc", lang), None,
                         f'<div class="prose prose--desc" lang="{dlang}">{whereabouts.mark_desc(desc_heads(defn["html"], lang), F, lang)}</div>'
                         + (f'<h3 class="sub">{esc(t("notes", lang))}</h3><ol class="fnlist">{fl}</ol>' if fl else "")
                         ))
    else:
        f = F["f"]
        mr, nmr = multi_reader_html(D, F, lang, depth)
        if mr:
            secs.append((1, "text", t("sec_text", lang), nmr, mr))
        elif F["kind"] == "tb":
            nrow = (f["sheet"].get("Yazıtın satır sayısı") or "").strip()
            why = re.sub(r"\s+", " ", f["sheet"].get("Yazıtın türü") or "").strip()     # the catalogue often says why
            secs.append((1, "text", t("sec_text", lang), 0,
                         f'<p class="muted">{esc(t("no_reading", lang))}'
                         + (f' {esc(t("lines_on_object", lang).replace("{n}", nrow))}' if nrow and nrow not in ("–", "-") else "")
                         + (f' <a href="#images">{esc(t("see_drawing", lang))}</a>' if F.get("nimg") else "") + '</p>'
                         + (f'<blockquote class="small" lang="tr">“{esc(why)}”{trmark(lang)} <span class="muted">— TBYK, {esc(f["id"])}</span></blockquote>'
                            if re.search(r"okun|okum|okuma", why, re.I) else "")))
        if False:
            parts = []
            summ = (f["sheet"].get("Yazıtın kısa içeriği") or "").strip()
            if summ and summ not in ("–", "-"):
                parts.append(f'<h3 class="sub">{esc(t("summary", lang))}{trmark(lang)}</h3><p class="prose" lang="tr">{esc(summ)}</p>')
            for k, v in (f["meta"].get("other_sections") or {}).items():
                if re.search(r"Arkeolojik", k) and v:
                    parts.append(f'<h3 class="sub">{esc(t("context", lang))}{trmark(lang)}</h3><p class="prose" lang="tr">{esc(v)}</p>')
            if parts:
                secs.append((2, "description", t("sec_desc", lang), None, "".join(parts)
                             + f'<p class="small muted">{badge("TA")} {esc(f["volume"] or "")}, PDF p. {f["pdf_page"]}</p>'))
    t3d = whereabouts.tile(F, lang)                  # RSSDA 3D model: a link tile first in Images
    if groups or gnotes or t3d:
        secs.append((3, "images", t("sec_images", lang), nimg, gallery_html(groups, gnotes, depth, lang).replace('<div class="cat">', '<div class="cat">' + t3d, 1)))
    sh, nsh = sheet_html(D, F, lang, depth) if F["kind"] != "x" else register_sheet(F, lang)
    sh = whereabouts.mark_row(sh, F, lang, SHEET_LABELS["Yazıtın bugünkü yeri ve adresi"].get(lang, "Yazıtın bugünkü yeri ve adresi"))
    if sh:
        secs.append((4, "sheet", t("sec_sheet", lang), nsh or None, sh))
    # every reading of the find is a column choice in the one reader (no separate "Other readings")
    sign_lines = list(F["f"]["lines"]) if F.get("f") and F["f"].get("lines") else []
    if F.get("oid"):
        for l in D.links.get(F["oid"], []):
            sign_lines += (_ALL_TB.get(l["work_id"]) or {}).get("lines") or []
    sg, nsg = signs_html(sign_lines, lang)
    if sg:
        secs.append((0, "signs", t("sec_signs", lang), nsg, sg))
    lit = lit_items(F)
    if lit:
        secs.append((6, "literature", t("sec_lit", lang), len(lit), literature_html(lit, lang)))
    st, nst = sources_table(D, F, lang, depth, ta_photos)
    secs.append((7, "sources", t("sec_sources", lang), nst,
                 f'<details class="srcd"><summary>{esc(src_summary(nst, lang))}</summary>{st}</details>'))
    secs = [(i + 1, k, v, c, h) for i, (_, k, v, c, h) in enumerate(secs)]
    snav = "".join(f'<a href="#{k}">{esc(v)}' + (f'<span class="m n">{c}</span>' if c else "") + '</a>'
                   for n, k, v, c, _ in secs)
    body_secs = "".join(f'<section class="osec" id="{k}" aria-labelledby="h-{k}"><h2 id="h-{k}"><span class="m">{n}</span> {esc(v)}'
                        + (f'<span class="m n">{c}</span>' if c else "") + f'</h2>{h}</section>' for n, k, v, c, h in secs)
    nm_title = f' title="{esc(names.label(F["name_mt"], lang))}"' if F.get("name_mt") and F["name_src"][0] != lang else ""
    head = (f'<header class="rhead"><div class="rhead__t"><span class="m sig">{esc(F["siglum"])}</span> <h1>{f'<span{nm_title}>{esc(nm)}</span>' if nm_title else esc(nm)}</h1></div>'
            + (f'<p class="alts">{esc(" · ".join(alts))}</p>' if alts else "") + idstrip(D, F, lang, depth) + '</header>')
    st = status_word(F)
    if st in STATUS_CLS:
        rg = F["regs"][0]
        src_ = public_text(rg.get("status_source") or "")
        head += (f'<p class="warn warn--{STATUS_CLS[st]}"><b>{esc(t("status", lang))}: {esc(st_label(st, lang))}.</b> {esc(t("warn_" + st, lang))}'
                 + (f' <span class="small muted">{esc(src_)}</span>' if src_ else "") + '</p>')
    elif F.get("regs") and F["kind"] != "x" and F["regs"][0].get("status") == "accepted" and F["regs"][0].get("notes"):
        note = F["regs"][0]["notes"]
        note = re.split(r"(?i)\bstatus note:\s*", note, 1)[-1]                        # the status part, not the data-sheet GPS before it
        note = re.sub(r"^CORPUS FIND [\w-]+\.\s*", "", note)                          # the register's own tag
        note = public_text(re.sub(r"[;.\s]*=\s*runiform\b.*$", ".", note))           # "= runiform '…'": an internal cross-reference
        if len(note) > 420:
            note = note[:420].rsplit(" ", 1)[0].rstrip(" ,;:") + " …"
        head += f'<p class="warn"><b>{esc(t("status", lang))}:</b> {esc(note)}</p>'
    rail = rail_html(D, F, lang, depth, groups)
    if "<img" not in rail and "<svg" not in rail:
        rail = ""
    body = (f'<div class="rec{"" if rail else " rec--norail"}"><div class="rec__body">{head}<nav class="snav" aria-label="Sections">{snav}</nav>{body_secs}'
            f'{whereabouts.popup(F, lang)}</div>{rail}</div>')
    R = REGIONS[F["region"]]
    desc, ld, image = record_seo(F, nm, alts, lang, nimg)
    return shell(lang, F["href"], f'{nm} ({F["siglum"]})', body, depth, desc=desc, body_class="page-record", region=F["region"], fid=F["fid"],
                 image=image, image_alt=f'{F["siglum"]} {nm}' if image else "", ld=ld, og_type="article")


CARDS = {}          # '<lang>/<slug>' → link-preview card (cards.py)
SEO_DESC = None     # href → {lang: summary}: written by Claude from the page text (seo_desc.py)


def runic_lines(D, F):
    o = F.get("o")
    if o:
        return [l["u"] for l in D.lines.get(o["work_id"], []) if l.get("status") == "unicode" and l.get("u")]
    return [x["u"] for x in ((F.get("f") or {}).get("lines") or []) if x.get("u")]


def make_cards(D):
    specs = []
    for F in D.F:
        L = F["lead"]
        img = L["full"] if L and L.get("full") and "/bbaw/" not in L["full"] else None
        ru = " ".join(runic_lines(D, F)[:2])
        for lang in LANGS:
            R = REGIONS[F["region"]]
            specs.append({"key": f'{lang}/{F["href"].strip("/").split("/")[-1]}', "siglum": F["siglum"], "name": F["name"][lang],
                          "sub": R["name"][lang] + (f' · {F["date"][lang]}' if F["date"].get(lang) else ""), "runes": ru, "image": img})
    CARDS.update(cards.make(specs, DIST, SRC / "fonts", CACHE / "og_cards.json"))


def record_seo(F, nm, alts, lang, nimg):
    """Meta description, structured data and preview image of a record page."""
    global SEO_DESC
    if SEO_DESC is None:
        SEO_DESC = load_json(CACHE / "seo_desc.json", {})
    R = REGIONS[F["region"]]
    date = F["date"].get(lang) or ""
    head = (f'{F["siglum"]} {nm}: {t("seo_kind", lang)}, {R["name"][lang]}' + (f", {date}" if date else "")).rstrip(".") + "."
    parts = []
    if F["nlines"]:
        what = ([t("seo_R", lang)] if "R" in F["layers"] else []) + ([t("seo_T", lang)] if "T" in F["layers"] else [])
        tl = [L for L in LANGS if L in F["layers"]]
        if tl:
            what.append(f'{t("seo_trans", lang)} ({", ".join(LANG_NAMES[lang][L] for L in tl)})')
        n_l = plural(F["nlines"], "lines", lang) if lang != "ru" else t("seo_lines", lang).replace("{n}", str(F["nlines"]))
        parts.append(n_l + (" — " + ", ".join(what) if what else "") + ".")
    if nimg:
        parts.append((t("seo_imgs", lang).replace("{n}", str(nimg)) if not (lang == "en" and nimg == 1) else "1 image") + ".")
    desc = (SEO_DESC.get(F["href"]) or {}).get(lang) or " ".join([head] + parts)
    L = F["lead"]
    card = CARDS.get(f'{lang}/{F["href"].strip("/").split("/")[-1]}')
    image = card or (L["full"] if L and L.get("full") and "/bbaw/" not in L["full"] else None)
    loc = F["loc"]
    place = {"@type": "Place", "name": F["place"] or R["name"][lang]}
    if loc["level"] not in ("none", "region", "country"):
        place["geo"] = {"@type": "GeoCoordinates", "latitude": round(loc["lat"], 4 if loc["level"] == "exact" else 1),
                        "longitude": round(loc["lon"], 4 if loc["level"] == "exact" else 1)}
    work = {"@context": "https://schema.org", "@type": "CreativeWork", "@id": canon(lang, F["href"]) + "#inscription",
            "name": nm, "alternateName": [F["siglum"]] + [a for a in alts if a and a != nm][:6], "description": desc,
            "url": canon(lang, F["href"]), "inLanguage": "otk", "genre": t("seo_kind", lang), "spatialCoverage": place,
            "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": BASE_URL}}
    if date:
        work["temporalCoverage"] = date
    if image:
        work["image"] = abs_url(image)
    return desc, ld_json(crumbs(lang, (R["name"][lang], region_path(F["region"])), (f'{F["siglum"]} {nm}', F["href"])), work), image


def write_root_pages(D):
    """Root language chooser, 404 page, sitemap.xml and robots.txt."""
    names_ = {"en": "English", "tr": "Türkçe", "kk": "Қазақша", "ru": "Русский"}
    alts = "".join(f'<link rel="alternate" hreflang="{HTML_LANG[L]}" href="{canon(L, "index.html")}">' for L in LANGS)
    # the visitor's browser language picks the edition; crawlers and browsers without scripts get English
    (DIST / "index.html").write_text(
        f'<!doctype html><html lang="en"><meta charset="utf-8"><title>{SITE_NAME} — {t("corpus_h1", "en")}</title>'
        f'<meta name="description" content="{esc(t("identity", "en"))}"><link rel="canonical" href="{canon("en", "index.html")}">{alts}'
        f'<link rel="alternate" hreflang="x-default" href="{canon("en", "index.html")}">'
        '<script>var l=(navigator.languages||[navigator.language||""]).map(function(x){return (x||"").slice(0,2).toLowerCase()})'
        '.filter(function(x){return ["en","tr","kk","ru"].indexOf(x)>=0})[0]||"en";location.replace(l+"/")</script>'
        '<meta http-equiv="refresh" content="1; url=en/">'
        + " · ".join(f'<a href="{L}/" hreflang="{L}" lang="{L}">{names_[L]}</a>' for L in LANGS), encoding="utf-8")
    # 404: served by nginx for any missing path, so its links are absolute from the site root
    body = (f'<div class="pg"><div class="titlerow"><h1>{esc(t("nf_h", "en"))}</h1></div><div class="prose">'
            + "".join(f'<p lang="{L}">{esc(t("nf_p", L))} <a href="/{L}/">{SITE_NAME} · {names_[L]}</a></p>' for L in LANGS) + '</div></div>')
    html = shell("en", "404.html", t("nf_h", "en"), body, 0, noindex=True)
    html = re.sub(r'(href|src|action|data-root)="(?!https?:|/|#|mailto:)([^"]*)"', lambda m: f'{m.group(1)}="/{m.group(2)}"', html)
    html = re.sub(r'<link rel="(canonical|alternate)"[^>]*>\n|<meta property="og:(url|locale:alternate)"[^>]*>\n', "", html)
    html = re.sub(r'href="/(en|tr|kk|ru)/404\.html"', r'href="/\1/"', html)          # language switcher: each edition's home
    (DIST / "404.html").write_text(html, encoding="utf-8")
    SEO_PAGES.pop("404.html", None)
    # sitemap: one entry per page and language, with its language versions; lastmod is the build date when the page changed
    lm_file = CACHE / "sitemap_lastmod.json"
    lm = load_json(lm_file) if lm_file.exists() else {}
    today = time.strftime("%Y-%m-%d")
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for path in sorted(SEO_PAGES, key=lambda p: (p != "index.html", p.count("/"), p)):
        langs = SEO_PAGES[path]
        links = "".join(f'<xhtml:link rel="alternate" hreflang="{HTML_LANG[L]}" href="{canon(L, path)}"/>' for L in LANGS if L in langs)
        links += f'<xhtml:link rel="alternate" hreflang="x-default" href="{canon("en", path)}"/>' if "en" in langs else ""
        for L in LANGS:
            if L not in langs:
                continue
            u, h = canon(L, path), PAGE_HASH.get(langs[L], "")
            if lm.get(u, [None])[0] != h:
                lm[u] = [h, today]
            out.append(f"<url><loc>{u}</loc><lastmod>{lm[u][1]}</lastmod>{links}</url>")
    out.append("</urlset>")
    (DIST / "sitemap.xml").write_text("\n".join(out) + "\n", encoding="utf-8")
    dump_json(lm_file, lm)
    (DIST / "robots.txt").write_text(
        "User-agent: *\nAllow: /\nDisallow: /*/search/?\n\n"
        f"Sitemap: {abs_url('sitemap.xml')}\n", encoding="utf-8")
    reg_lines = [
        f'- [{REGIONS[k]["name"]["en"]}]({canon("en", region_path(k))}): '
        f'{len(D.by_region.get(k, []))} inscriptions, {REGIONS[k]["span"]["en"]}. {REGIONS[k]["desc"]["en"].replace(" — ", "; ")}'
        for k in REGION_ORDER
    ]
    by_sig = {F["siglum"]: F for F in D.F}
    key_lines = [f'- [{label} ({sig})]({canon("en", by_sig[sig]["href"])}): {what}; {by_sig[sig]["nlines"]} lines.'
                 for sig, label, what in LLMS_KEY if sig in by_sig]
    n = len(D.F)
    llms = [
        f"# {SITE_NAME}",
        "",
        f"> A catalogue of Old Turkic runic inscriptions in English, Turkish, Kazakh and Russian. It brings together {n} inscriptions and shows the published editions of each side by side, line by line: runic text in Unicode (Old Turkic block, U+10C00–10C48), transcription and translation.",
        "",
        "Belgü offers no readings of its own. Every reading, transcription and translation belongs to the edition it comes from, and each inscription page names that edition and links to it. The main sources are Türik Bitig (bitig.kz), the Turkic Academy's catalogue Türk Bitig Yazıtları Kataloğu, Uppsala University's Database of Turkic Runiform Inscriptions, the Gorno-Altai catalogue (Tybykova & Nevskaya), VATEC (the Irk Bitig) and the British Library's runic manuscripts.",
        "",
        f"The site is made by Emir Erbasan (humanova). It is also reachable at oldturkic.org, which redirects here.",
        "",
        "## Using the site",
        "",
        "- Each inscription has a page at `https://belgu.org/<lang>/f/<slug>/`, where `<lang>` is `en`, `tr`, `kk` or `ru`. Slugs mostly follow the siglum (TB-8 is `/f/tb-8/`) but not always; the catalogue index below gives the slug for every siglum.",
        "- Each inscription has a status: accepted, unclear, disputed or rejected. Report it with anything you say about the inscription; the page states the status and the source for it.",
        "- Some text was translated by machine, and every such item is labelled on the page: many inscription names, some catalogue fields (material, find place and the like), and some translation columns, such as \"English (machine translation)\" made from the Turkish catalogue's translation. Do not quote these as a scholar's words; quote the original instead.",
        "- To quote a reading or a translation, cite the edition it comes from. To refer to Belgü, give the page's address and the date you used it.",
        "",
        "## Key inscriptions",
        "",
        *key_lines,
        "",
        "## Data",
        "",
        f"- [Catalogue index (JSON)]({abs_url('idx/finds.json')}): All {n} inscriptions with siglum, name, page slug, region, coordinates and their precision, sources, status and line count. It is the site's own index, not a versioned API; its fields may change.",
        f"- [Build dataset (Zenodo)](https://doi.org/{BUNDLE_DOI}): The archived, versioned data behind the site, with a DOI. Use this for anything that has to stay reproducible.",
        "",
        "## Languages",
        "",
        f'- [English]({canon("en", "index.html")})',
        f'- [Türkçe]({canon("tr", "index.html")})',
        f'- [Қазақша]({canon("kk", "index.html")})',
        f'- [Русский]({canon("ru", "index.html")})',
        "",
        "## Sections",
        "",
        f'- [Inscriptions]({canon("en", "finds/")}): The full catalogue of {n} inscriptions.',
        f'- [Map]({canon("en", "map/")}): Interactive map of the find sites.',
        f'- [Regions]({canon("en", "regions/")}): The {len(REGION_ORDER)} regions, with an overview of each.',
        f'- [Dictionary]({canon("en", "dictionary/")}): Names, titles, peoples and places in the inscriptions.',
        f'- [Signs]({canon("en", "signs/")}): The runic signs and their Unicode characters.',
        f'- [Literature]({canon("en", "literature/")}): Bibliography of editions and studies.',
        f'- [Sources]({canon("en", "sources/")}): The source editions, their licences and how each record is traced back to them.',
        f'- [About]({canon("en", "about/")}): What the site is, how it was made and how to cite it.',
        "",
        "## Regions",
        "",
        *reg_lines,
        "",
        "## Optional",
        "",
        f"- [Source code and offline copies]({GITHUB_REPO}): The site's code (MIT licence) and offline snapshots of the whole site to download.",
        f"- [Sitemap]({abs_url('sitemap.xml')}): Every page in all four languages.",
        "- [Author](https://humanova.space/): Emir Erbasan (humanova).",
    ]
    (DIST / "llms.txt").write_text("\n".join(llms) + "\n", encoding="utf-8")


def redirect_page(target_rel, keep_hash=False):
    js = (f'<script>location.replace({json.dumps(target_rel)}+location.hash)</script>' if keep_hash else
          f'<script>location.replace({json.dumps(target_rel)}+(location.hash||""))</script>')
    return (f'<!doctype html><meta charset="utf-8"><meta name="robots" content="noindex">{js}'
            f'<meta http-equiv="refresh" content="0; url={target_rel}">'
            f'<link rel="canonical" href="{target_rel}"><title>→</title><a href="{target_rel}">{target_rel}</a>')


def old_urls(D, linked_tb, linked_ru):
    """(old path, new path) for every page of the bitig-style scheme (o/N.html, tb/, u/, x/, r/, *.html)."""
    out = [(f"{p}.html", f"{p}/") for p in ("finds", "map", "regions", "dictionary", "search", "signs", "literature", "sources", "about")]
    for k in REGION_ORDER:
        out.append((f"r/{REGIONS[k]['slug']}.html", region_path(k)))
    for F in D.F:
        if F["kind"] == "bitig":
            out.append((f"o/{F['oid']}.html", F["href"]))
        elif F["kind"] == "tb":
            out.append((f"tb/{F['fid']}.html", F["href"]))
        elif F["kind"] == "u":
            out.append((f"u/{F['f']['id']}.html", F["href"]))
        elif F["kind"] == "x":
            out.append((f"x/{F['fid'][2:]}.html", F["href"]))
    for w, F in linked_tb.items():
        out.append((f"tb/{w.rsplit(':', 1)[-1]}.html", F["href"]))
    for w, F in linked_ru.items():
        out.append((f"u/{w.split(':', 1)[1]}.html", F["href"]))
    seen, uniq = set(), []
    for o, n in out:
        if o not in seen:
            seen.add(o)
            uniq.append((o, n))
    return uniq


# =============================================================================== list pages
def stats_strip(D, lang):
    Fs = D.F
    nl = sum(F["nlines"] for F in Fs)
    nr = sum(F["runic_lines"] for F in Fs)
    cells = [(len(Fs), "st_finds"), (sum(1 for F in Fs if F["nlines"]), "st_text"), (nl, "st_lines"), (nr, "st_runic"),
             (sum(1 for F in Fs if F["lead"] and F["lead"].get("drawing")), "st_drawing"), (sum(F["nimg"] for F in Fs), "st_images"),
             (len(D.biblio), "st_lit"), (map_counts(Fs)[0], "st_exact")]
    return '<dl class="stats">' + "".join(f'<div><dd class="m">{v:,}</dd><dt>{esc(t(k, lang))}</dt></div>'.replace(",", " ") for v, k in cells) + "</dl>"


def regions_table(D, lang, depth):
    r = rel(depth)
    rows = []
    tot = Counter()
    for k in REGION_ORDER:
        Fs = D.by_region.get(k, [])
        R = REGIONS[k]
        e, a = map_counts(Fs)
        v = {"n": len(Fs), "t": sum(1 for F in Fs if F["nlines"]), "l": sum(F["nlines"] for F in Fs),
             "d": sum(1 for F in Fs if F["lead"] and F["lead"].get("drawing")), "e": e, "a": a}
        tot.update(v)
        srcs = sorted({s for F in Fs for s in F["src"]}, key=["BITIG", "TA", "UPPSALA", "VATEC", "REG"].index)
        rows.append(f'<tr data-region="{R["slug"]}"><td><a href="{r}{lang}/{region_path(k)}">{esc(R["name"][lang])}</a></td>'
                    f'<td class="m">{esc(R["span"][lang])}</td><td class="num">{v["n"]}</td><td class="num">{v["t"]}</td><td class="num">{v["l"]}</td>'
                    f'<td class="num">{v["d"]}</td><td class="num">{v["e"]} / {v["a"]}</td><td>{src_cell(srcs)}</td></tr>')
    rows.append(f'<tr class="tot"><td>{esc(t("total", lang))}</td><td></td><td class="num">{tot["n"]}</td><td class="num">{tot["t"]}</td>'
                f'<td class="num">{tot["l"]}</td><td class="num">{tot["d"]}</td><td class="num">{tot["e"]} / {tot["a"]}</td><td></td></tr>')
    th = "".join(f'<th{" class=num" if i in (2, 3, 4, 5, 6) else ""}>{esc(t(k, lang))}</th>' for i, k in
                 enumerate(["c_region", "c_span", "st_finds", "st_text", "c_ln", "c_drawings", "c_exact_approx", "c_src"]))
    return f'<div class="tblwrap"><table class="stab rtab"><thead><tr>{th}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


HOME_PICKS = ("TB-8", "TB-12", "TB-170", "E-1", "TB-447", "TB-295", "TB-367")   # well-known texts from across the regions


def home_start(D, lang, depth):
    """A short list of well-known inscriptions beside the home map; pointing at one pins it on the map (site.js)."""
    by = {F["siglum"]: F for F in D.F}
    lis = []
    for sig in HOME_PICKS:
        F = by.get(sig)
        if not F or F["loc"]["level"] in ("none", "region", "country"):
            continue
        meta = REGIONS[F["region"]]["short"][lang] + (f' · {plural(F["nlines"], "lines", lang)}' if F["nlines"] else "")
        lis.append(f'<li><a href="{href(F, lang, depth)}" data-fid="{F["fid"]}">{thumb_html(F, depth, cls="hs__th")}'
                   f'<span class="hs__n">{esc(F["name"][lang])}</span><span class="hs__m">{esc(meta)}</span></a></li>')
    return (f'<aside class="hs"><h2 class="hs__h">{esc(t("home_start", lang))}</h2><ol>{"".join(lis)}</ol>'
            f'<a class="hs__all" href="{rel(depth)}{lang}/finds/">{esc(t("all_finds", lang))} →</a></aside>')


def home_page(D, lang):
    depth = 1
    r = rel(depth)
    longest = sorted(D.F, key=lambda F: -F["nlines"])[:10]
    body = (f'<div class="pg home"><div class="titlerow"><h1>{esc(t("corpus_h1", lang))}</h1><p class="muted">{esc(t("identity", lang))} '
            f'<a href="{r}{lang}/about/">{esc(t("learn_more", lang))} →</a></p></div>'
            f'{stats_strip(D, lang)}'
            f'<figure class="mapstrip mapstrip--home"><div class="mapstrip__map" data-more="{esc(t("home_more", lang))}">'
            f'<p class="mapstrip__hint">{esc(t("home_hint", lang))}</p>'
            f'{map_svg(lang, depth, D.F, box=bbox(plotted(D.F), aspect=1.75), counts=False, water_labels=False, overview=True, disp=760)}</div>'
            f'{map_legend(D.F, lang, more=f"{r}{lang}/map/")}{home_start(D, lang, depth)}</figure>'
            f'<h2 class="h2"><span>{esc(t("regions", lang))}</span><span class="m n">{len(REGION_ORDER)}</span></h2>{regions_table(D, lang, depth)}'
            f'<h2 class="h2"><span>{esc(t("longest", lang))}</span>'
            f'<a href="{r}{lang}/finds/">{esc(t("all_finds", lang))} →</a></h2>{finds_table(longest, lang, depth, "lt", show_region=True)}</div>')
    site = {"@context": "https://schema.org", "@type": "WebSite", "@id": BASE_URL + "#site", "name": SITE_NAME, "alternateName": ["Belgu", t("corpus_h1", lang)],
            "url": canon(lang, "index.html"), "inLanguage": HTML_LANG[lang], "description": t("identity", lang),
            "author": {"@type": "Person", "name": "Emir Erbasan"}}
    data = {"@context": "https://schema.org", "@type": "Dataset", "name": f'{SITE_NAME} — {t("corpus_h1", lang)}', "description": t("identity", lang),
            "url": canon(lang, "index.html"), "creator": {"@type": "Person", "name": "Emir Erbasan"}, "inLanguage": ["otk", HTML_LANG[lang]],
            "keywords": [t("corpus_h1", lang), "Old Turkic", "Orkhon inscriptions", "Yenisei inscriptions", "runiform script"],
            "spatialCoverage": {"@type": "Place", "name": "Central Asia, Mongolia, Siberia, Eastern Europe"}, "temporalCoverage": "0600/1100",
            "variableMeasured": ["text", "translation", "find-place", "image"]}
    return shell(lang, "index.html", SITE_NAME, body, depth, body_class="page-home", ld=ld_json(site, data))


def list_body(Fs, lang, depth, show_region=False):
    return (f'{toolbar(lang, len(Fs))}<div class="tview">{finds_table(Fs, lang, depth, "ft", show_region)}</div>{plates_html(Fs, lang, depth)}'
            f'<p class="muted empty" hidden>{esc(t("no_match", lang))}</p>')


def finds_page(D, lang):
    depth = 2
    body = (f'<div class="pg"><div class="titlerow"><h1>{esc(t("all_finds", lang))} <span class="m n">{len(D.F)}</span></h1>'
            f'<p class="muted">{esc(t("identity", lang))}</p></div>{list_body(D.F, lang, depth, show_region=True)}</div>')
    return shell(lang, "finds/", t("finds", lang), body, depth, body_class="page-list",
                 desc=t("seo_finds", lang).replace("{n}", str(len(D.F))), ld=ld_json(crumbs(lang, (t("finds", lang), "finds/"))))


def region_page(D, key, lang):
    depth = 3
    R = REGIONS[key]
    Fs = D.by_region.get(key, [])
    P = plotted(Fs)
    box = bbox(P) if P else None
    mini = map_svg(lang, depth, P, box=box, cls="map--mini", region_labels=False, water_labels=False, disp=290, counts=False) if P else ""
    body = (f'<div class="pg"><div class="rgh"><div><h1>{esc(R["name"][lang])} <span class="m n">{len(Fs)}</span></h1>'
            f'<p class="muted">{esc(R["desc"][lang])} <span class="m">{esc(R["span"][lang])}</span></p></div>'
            + (f'<div class="maps rgh__maps">{region_overview_html(key, lang, box)}<figure class="rgh__map">{mini}</figure></div>' if P else "")
            + f'</div>{list_body(Fs, lang, depth)}</div>')
    desc = t("seo_region", lang).replace("{n}", str(len(Fs))).replace("{span}", R["span"][lang].rstrip(".")) + " " + R["desc"][lang]
    return shell(lang, region_path(key), R["name"][lang], body, depth, body_class="page-list", region=key, desc=desc,
                 ld=ld_json(crumbs(lang, (R["name"][lang], region_path(key)))))


def map_page(D, lang, path="map/"):
    depth = 2
    r = rel(depth)
    regs = "".join(f'<option value="{k}">{esc(REGIONS[k]["name"][lang])}</option>' for k in REGION_ORDER)
    svs = sorted({F.get("sv") for F in D.F if F.get("sv")})
    sv_opts = "".join(f'<option value="{esc(v)}">{esc(v)}</option>' for v in svs)
    sts = "".join(f'<button type="button" class="chip" data-st="{k}" aria-pressed="false">{esc(k)}</button>'
                  for k in ("accepted", "unclear", "disputed", "rejected"))
    sts = sts.replace(">accepted<", f">{esc(st_label('accepted', lang))}<").replace(">unclear<", f">{esc(st_label('unclear', lang))}<").replace(
        ">disputed<", f">{esc(st_label('disputed', lang))}<").replace(">rejected<", f">{esc(st_label('rejected', lang))}<")
    nopos = [F for F in D.F if F["loc"]["level"] in ("none", "region", "country")]
    nolis = "".join(f'<li data-fid="{F["fid"]}"><a href="{href(F, lang, depth)}"><span class="m">{esc(F["siglum"])}</span> {esc(F["name"][lang])}</a>'
                    f' <span class="muted small">{esc(REGIONS[F["region"]]["short"][lang])}</span>{status_badge(F)}</li>' for F in nopos)
    approx = "" if geo.has_natural_earth() else f' {esc(t("base_approx", lang))}'
    body = (f'<div class="pg mapapp" data-src="{r}idx/map-{lang}.json" data-w="{geo.W}" data-h="{geo.H}">'
            f'<div class="titlerow"><h1>{esc(t("map", lang))} <span class="m n">{len(D.F)}</span></h1>'
            f'<p class="muted">{esc(t("map_help", lang))}{approx}</p></div>'
            f'<details class="mapfilt" open><summary>{esc(t("filters", lang))} <span class="m" id="mcnt-s"></span></summary>'
            f'<div class="tbar mapapp__bar" role="toolbar" aria-label="{esc(t("filters", lang))}">'
            f'<label class="sel">{esc(t("c_region", lang))} <select id="mf-region"><option value="">—</option>{regs}</select></label>'
            f'<label class="sel">{esc(t("k_script", lang))} <select id="mf-sv"><option value="">—</option>{sv_opts}</select></label>'
            f'<label class="sel">{esc(t("c_date", lang))} <input id="mf-d0" type="number" min="400" max="1300" step="50" placeholder="400"> – '
            f'<input id="mf-d1" type="number" min="400" max="1300" step="50" placeholder="1300"></label>'
            f'<span class="sel">{esc(t("status", lang))}</span><span class="chips">{sts}</span>'
            f'<span class="chips"><button type="button" class="chip" data-mf="t" aria-pressed="false">{esc(t("f_text", lang))}</button>'
            f'<button type="button" class="chip" data-mf="d" aria-pressed="false">{esc(t("f_drawing", lang))}</button>'
            f'<button type="button" class="chip" data-mf="x" aria-pressed="false">{esc(t("f_exact", lang))}</button></span>'
            f'<button type="button" class="chip" id="mf-reset">{esc(t("reset", lang))}</button>'
            f'<span class="m cnt" id="mcnt"></span></div></details>'
            f'<div class="mapapp__main"><div class="mapapp__map">'
            f'{map_svg(lang, depth, D.F, cls="map--app", region_labels=True)}'
            f'<div class="mapctl"><button type="button" data-z="1" aria-label="zoom in">+</button><button type="button" data-z="-1" aria-label="zoom out">−</button>'
            f'<button type="button" data-z="0" aria-label="reset view">⟲</button></div><div class="maptip" hidden></div>'
            f'{map_legend(D.F, lang)}</div>'
            f'<aside class="mapapp__list"><h2 class="h2"><span>{esc(t("in_view", lang))}</span><span class="m n" id="nview"></span></h2>'
            f'<ol class="vlist" id="vlist"></ol></aside></div>'
            f'<details class="nopos" id="nopos"><summary><b>{esc(t("no_pos_h", lang))}</b> <span class="m n">{len(nopos)}</span> — '
            f'<span class="muted">{esc(t("no_coords", lang))}</span></summary><ul>{nolis}</ul></details>'
            f'<h2 class="h2"><span>{esc(t("regions", lang))}</span></h2>{regions_table(D, lang, depth)}</div>'
            f'<script src="{r}assets/map.js?v={ASSET_V}" defer></script>')
    return shell(lang, path, t("map", lang), body, depth, body_class="page-map", canon_path="map/",
                 desc=t("seo_map", lang).replace("{n}", str(len(D.F))))


def preview_fields(F, lang):
    """Map page preview: a picture and the opening of the text, so a find can be looked at without leaving the map.
    The translation is the reader's language when the source has it, else the source's own, tagged with its language."""
    tr = F.get("tr1") or {}
    tl = lang if tr.get(lang) else next((L for L in (lang, "en", "tr", "ru", "kk") if tr.get(L)), "")
    clip = lambda s, n: (s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " …") if s else ""
    out = {"im": vurl(F["lead"]["thumb"]) if F["lead"] and F["lead"].get("thumb") else None, "ln": F["nlines"],
           "r1": (F.get("ru1") or "")[:70], "c1": clip(re.sub(r"\s+", " ", F.get("tc1") or ""), 110)}
    if tl:
        out["t1"] = clip(re.sub(r"\s+", " ", tr[tl]), 160)
        if tl != lang:
            out["tl"] = tl
    return out


def map_data(D, lang):
    out = []
    for F in D.F:
        L = F["loc"]
        pos = L["level"] not in ("none", "region", "country")
        x, y = geo.xy(L["lon"], L["lat"]) if pos else (None, None)
        out.append({"id": F["fid"], "h": F["href"], "s": F["siglum"], "n": F["name"][lang], "r": F["region"],
                    "x": round(x, 1) if pos else None, "y": round(y, 1) if pos else None, "lv": L["level"],
                    "lon": round(L["lon"], 3) if pos else None, "lat": round(L["lat"], 3) if pos else None,
                    "sv": F.get("sv") or "", "d0": F.get("d0"), "d1": F.get("d1"), "dt": F["date"].get(lang) or "",
                    "st": (status_word(F) or "").split(" ")[0] if status_word(F) not in (None, "bitig.kz") else "accepted",
                    "t": 1 if F["nlines"] else 0, "d": 1 if F["lead"] and F["lead"].get("drawing") else 0,
                    "p": F["place"], "th": vurl(F["lead"]["thumb"]) if F["lead"] and F["lead"].get("drawing") and F["lead"].get("thumb") else None,
                    **preview_fields(F, lang)})
    ui = {"exact": t("exact", lang), "approx": t("approx", lang), "finds": t("st_finds", lang), "zoom": t("zoom_in", lang),
          **{k: t("pv_" + k, lang) for k in ("open", "back", "group", "all", "prev", "next", "close")},
          "fw": list(PLURAL["finds"][lang]),
          **{f"lvl_{k}": t("lvl_" + k, lang) for k in ("site", "district", "province", "country", "region")}}
    return {"ui": ui, "finds": out, "w": geo.W, "h": geo.H}


def build_biblio(D):
    if D.pubs:
        out, by_work = [], {}
        for p in D.pubs:
            fs = [D.rf2rec[rf] for rf in (p.get("finds") or "").split() if rf in D.rf2rec]
            uniq = []
            for F in fs:
                if F not in uniq:
                    uniq.append(F)
            y = re.match(r"\d{4}", p.get("year") or "")
            wk = _litkey(p.get("authors"), p.get("title"), p.get("year")) if p.get("title") else None
            wk = SAME_WORK.get(wk, wk)
            prev = by_work.get(wk) if wk else None
            if prev is not None:
                prev["finds"] += [F for F in uniq if F not in prev["finds"]]
                prev["merged"] += 1
                continue
            e = {"ref": pub_html(p), "key": fold(" ".join(filter(None, [p.get("authors"), p.get("title"), public_text(p.get("venue") or ""), public_text(p.get("citation_raw") or "")]))),
                 "year": int(y.group(0)) if y else None, "finds": uniq, "sortkey": fold(p.get("authors") or p.get("citation_raw") or ""), "merged": 0}
            out.append(e)
            if wk:
                by_work[wk] = e
        return sorted(out, key=lambda e: e["sortkey"])
    refs = {}
    for F in D.F:
        for ref, src, key in lit_items(F):
            k = fold(ref)[:140]
            e = refs.setdefault(k, {"ref": ref, "src": src, "finds": []})
            if F not in e["finds"]:
                e["finds"].append(F)
    for e in refs.values():
        ys = re.findall(r"\b(1[789]\d\d|20[0-2]\d)\b", e["ref"])
        e["year"] = int(ys[-1]) if ys else None
    return sorted(refs.values(), key=lambda e: fold(e["ref"]))


def literature_page(D, lang):
    depth = 2
    rows = []
    # default order: most-cited first (N), then alphabetical; the column headers re-sort in the page
    bib = sorted(D.biblio, key=lambda e: (-len(e["finds"]), fold(re.sub(r"<[^>]+>", "", e["ref"]))))
    for i, e in enumerate(bib):
        fl = " ".join(f'<a class="m" href="{href(F, lang, depth)}#literature" title="{esc(F["name"][lang])}">{esc(F["siglum"])}</a>' for F in e["finds"][:12])
        if len(e["finds"]) > 12:
            fl += f' <span class="m muted">+{len(e["finds"]) - 12}</span>'
        ref = e["ref"] if e.get("key") else (esc(e["ref"]) if len(e["ref"]) < 360 else f'<span class="clamp3" title="{esc(e["ref"][:1500])}">{esc(e["ref"])}</span>')
        rows.append(f'<tr data-k="{esc((e.get("key") or fold(e["ref"]))[:300])}"><td class="num m" data-v="{e["year"] or ""}">{e["year"] or ""}</td><td class="ref" data-v="{esc(re.sub(r"^[^a-zа-яё\u0400-\u04ff\u00c0-\u024f]+", "", fold(re.sub(r"<[^>]+>", "", e["ref"])).strip())[:80])}">{ref}</td>'
                    f'<td class="num m" data-v="{len(e["finds"])}">{len(e["finds"]) or "—"}</td><td class="fl">{fl}</td></tr>')
    sb = lambda x: f'<button type="button" class="thsort">{esc(x)}</button>'
    th = (f'<th class="num">{sb(t("c_year", lang))}</th><th>{sb(t("c_ref", lang))}</th><th class="num" aria-sort="descending">{sb("N")}</th>'
          f'<th>{esc(t("c_cited", lang))}</th>')
    body = (f'<div class="pg"><div class="titlerow"><h1>{esc(t("literature", lang))} <span class="m n">{len(D.biblio)}</span></h1>'
            f'<p class="muted">{esc(t("lit_intro", lang))}</p></div>'
            f'<div class="tbar"><label class="vh" for="lflt">{esc(t("filter", lang))}</label>'
            f'<input id="lflt" type="search" class="tblfilter" data-table="littab" placeholder="{esc(t("filter", lang))}"></div>'
            f'<div class="tblwrap"><table class="stab littab sortable" id="littab"><thead><tr>{th}</tr></thead><tbody>{"".join(rows)}</tbody></table></div></div>')
    return shell(lang, "literature/", t("literature", lang), body, depth, body_class="page-lit", desc=t("seo_literature", lang))


# =============================================================================== other pages
def dictionary_page(D, lang):
    depth = 2
    r = rel(depth)
    entries = sorted(D.dict, key=lambda e: fold(e["hw"]))
    groups = defaultdict(list)
    for e in entries:
        k = fold(e["hw"])[:1].upper() or "#"
        groups[k if k.isalpha() else "#"].append(e)
    letters = sorted(groups)
    rail = "".join(f'<a href="#L-{esc(k)}">{esc(k)}</a>' for k in letters)
    seg = "".join(f'<button type="button" data-gl="{L}" aria-pressed="{"true" if L == lang else "false"}">{LANG_LABEL[L]}</button>' for L in LANGS)
    out = []
    for k in letters:
        items = []
        for e in groups[k]:
            wi = e["rid"].rsplit(":", 1)[-1]
            gl = "".join(f'<div class="de__g" lang="{L}" data-gl="{L}">{esc(re.sub(r"^\[[^\]]+\]\s*", "", e["g"].get(L, "")))}</div>'
                         for L in LANGS if e["g"].get(L))
            items.append(f'<div class="de" id="d-{wi}" data-k="{esc(fold(e["hw"]))} {esc(fold(" ".join(e["g"].values()))[:400])}">'
                         f'<dt lang="otk-Latn"><a href="{r}{lang}/search/#q={esc(e["hw"])}" title="{esc(t("search", lang))}: {esc(e["hw"])} · {esc(e["rid"])}">'
                         f'{esc(e["hw"])}</a></dt><dd class="de__b">{gl}</dd></div>')
        out.append(f'<section class="dgrp" id="L-{esc(k)}"><h2>{esc(k)}</h2><dl>{"".join(items)}</dl></section>')
    body = (f'<div class="wrap dict"><aside class="dict__side"><h1>{esc(t("dictionary", lang))}</h1><p class="small muted">{esc(t("dict_intro", lang))}</p>'
            f'<label class="vh" for="dq">{esc(t("dict_filter", lang))}</label><input id="dq" type="search" placeholder="{esc(t("dict_filter", lang))}">'
            f'<div class="seg" role="group" aria-label="{esc(t("gloss_lang", lang))}">{seg}</div><nav class="rail">{rail}</nav>'
            f'<p class="small muted">{badge("BITIG")} {lic_badge("bitig", lang, depth)} · {len(entries)}</p></aside>'
            f'<div class="dict__main" data-gl="{lang}">{"".join(out)}<p class="muted empty" hidden>{esc(t("no_match", lang))}</p></div></div>')
    return shell(lang, "dictionary/", t("dictionary", lang), body, depth, body_class="page-dict", desc=t("seo_dictionary", lang))


def search_page(D, lang):
    depth = 2
    r = rel(depth)
    ex = ["teŋri", "Kül Tegin" if lang == "en" else ("Күлтегін" if lang == "kk" else "Кюль-тегин"), "тас", "qaγan"]
    body = (f'<div class="wrap search"><h1>{esc(t("search", lang))}</h1>'
            f'<form class="bigsearch" id="sform" role="search"><label class="vh" for="sq">{esc(t("search", lang))}</label>'
            f'<input id="sq" name="q" type="search" placeholder="{esc(t("search_ph", lang))}" autofocus><button type="submit">{esc(t("search", lang))}</button></form>'
            f'<p class="muted small">{esc(t("search_examples", lang))}: ' + " · ".join(f'<a href="?q={esc(x)}">{esc(x)}</a>' for x in ex) + '</p>'
            f'<noscript><p>{esc(t("needs_js", lang))}</p></noscript>'
            f'<div id="results" data-index="{r}idx/search-{lang}.json" aria-live="polite"></div></div>')
    return shell(lang, "search/", t("search", lang), body, depth, body_class="page-search", desc=t("seo_search", lang), noindex=True)


def signs_page(D, lang):
    depth = 2
    groups = [("vowels", [("a",), ("i",), ("U",), ("u",)]),
              ("pairs", [("B", "b"), ("G", "g"), ("D", "d"), ("J", "j"), ("Q", "K"), ("x", "q"), ("k", "X"), ("L", "l"),
                         ("N", "n"), ("R", "r"), ("S", "s"), ("T", "t")]),
              ("neutral", [("m",), ("z",), ("C",), ("y",), ("F",), ("Y",), ("c",), ("p",), ("O",), ("W",), ("w",), ("V",)])]
    usage = Counter()
    for ls in D.lines.values():
        for l in ls:
            usage.update(l["orig"] or "")
    conf_lbl = {"high": t("conf_high", lang), "shape": t("conf_shape", lang), "medium": t("conf_medium", lang),
                "low": t("conf_shape", lang)}

    L_ = {"key": {"en": "Font key", "tr": "Yazı tipi tuşu", "kk": "Қаріп пернесі", "ru": "Клавиша шрифта"},
          "cp": {"en": "Code point", "tr": "Kod noktası", "kk": "Код", "ru": "Код"},
          "nm": {"en": "Unicode name", "tr": "Unicode adı", "kk": "Unicode атауы", "ru": "Имя Unicode"},
          "n": {"en": "Occurrences", "tr": "Geçiş sayısı", "kk": "Кездесуі", "ru": "Вхождений"}}

    def cell(k):
        cp, bv, cv, rv, conf, note = runic.TABLE[k]
        ch = chr(cp)
        val = re.sub(r"\s*\(.*\)$", "", bv)
        return (f'<div class="sg sg--{conf}"><div class="sg__u" lang="otk"><a href="../search/#q={esc(ch)}" title="{esc(t("search", lang))}">{ch}</a></div>'
                f'<div class="sg__l" aria-hidden="true">{esc(k)}</div><div class="sg__v" lang="otk-Latn">{esc(val)}</div>'
                f'<dl class="sg__d"><div><dt>{esc(L_["key"][lang])}</dt><dd><code>{esc(k)}</code></dd></div>'
                f'<div><dt>{esc(L_["cp"][lang])}</dt><dd><code>U+{cp:05X}</code></dd></div>'
                f'<div><dt>{esc(L_["nm"][lang])}</dt><dd>{esc(unicodedata.name(ch).replace("OLD TURKIC LETTER ", ""))}</dd></div>'
                f'<div><dt>bitig</dt><dd title="{esc(bv)}">{esc(val)}</dd></div><div><dt>TA</dt><dd>{esc(cv)}</dd></div><div><dt>Uppsala</dt><dd>{esc(rv)}</dd></div>'
                f'<div><dt>{esc(t("confidence", lang))}</dt><dd class="conf">{esc(conf_lbl[conf])}</dd></div>'
                f'<div><dt>{esc(L_["n"][lang])}</dt><dd>{usage.get(k, 0)}</dd></div></dl>'
                + (f'<p class="small muted">{esc(note)}</p>' if note and not note.startswith("checked:") else "") + '</div>')

    secs = []
    for g, items in groups:
        if g == "pairs":
            rows = "".join(f'<div class="sgrow sgrow--pair">{"".join(cell(k) for k in it)}</div>' for it in items)
        else:
            rows = f'<div class="sgrow">{"".join(cell(it[0]) for it in items)}</div>'
        secs.append(f'<section><h2>{esc(t(g, lang))}</h2><div class="sgrid">{rows}</div></section>')
    marks = "".join(f'<tr><td><code>{esc(repr(k))}</code></td><td class="sg__l" aria-hidden="true">{esc(k) if k != " " else "&nbsp;"}</td>'
                    f'<td>{esc(v[0])}</td><td>{esc(v[1])}</td><td>{esc(conf_lbl.get(v[2], v[2]))}</td><td>{usage.get(k, 0)}</td></tr>'
                    for k, v in runic.MARKS.items())
    secs.append(f'<section><h2>{esc(t("marks", lang))}</h2><div class="tblwrap"><table class="stab"><thead><tr><th>key</th><th>font</th>'
                f'<th>→</th><th></th><th>{esc(t("confidence", lang))}</th><th>n</th></tr></thead><tbody>{marks}</tbody></table></div></section>')
    n_u = sum(1 for ls in D.lines.values() for l in ls if l["status"] == "unicode")
    n_all = sum(len(ls) for ls in D.lines.values())
    body = (f'<div class="wrap signs"><h1>{esc(t("signs", lang))}</h1><p class="lede">{esc(t("signs_intro", lang))}</p>'
            f'<p class="small muted">{n_u} / {n_all} {esc(t("lines", lang))} → Unicode; {n_all - n_u} ◇. '
            f'<a href="{rel(depth)}derived/runic_map.json">runic_map.json</a> · '
            f'Sources: Türk Bitig Yazıtları Kataloğu I/1 p. 19 table; runiform “Glyphs by phonemic value”; bitig.kz Signs page.</p>'
            f'{"".join(secs)}</div>')
    return shell(lang, "signs/", t("signs", lang), body, depth, desc=t("seo_signs", lang))


def sources_page(D, lang, ta_photos, ext_map):
    depth = 2
    r = rel(depth)
    S = D.sources
    dta_lic = next((v.get("licence") for v in ext_map.values() if v.get("licence") and "Turfan" in v.get("licence", "")), "")
    n_tb = sum(1 for F in D.F if F["kind"] == "tb")
    srcs = [
        ("bitig", "Türik Bitig (bitig.kz)", S["bitig"]["licence"],
         {"tr": "301 nesne: tanımlar, satır metinleri (Köktürkçe metin, okunuş, İngilizce/Kazakça/Rusça çeviriler), fotoğraflar, kopyalar, ölçülü çizimler, etno-kültürel sözlük. 2020 HTTrack kopyasından ve Wayback Machine'den alındı (canlı sitenin sertifikası Ekim 2026'da sona erdi). bitig.kz metin tabanını N. Bazılhan'a (2005) dayandırır; editörler M. Abuseitova, B. Buhatulı. © Abay Kazak Ulusal Pedagoji Üniversitesi; KC Kültür ve Enformasyon Bakanlığı Dil Komitesi için hazırlandı.",
          "en": "301 objects: definitions, line texts (runic, transcription, en/kk/ru translations), photos, copies, measured drawings, ethno-cultural dictionary. Copied from the 2020 HTTrack mirror and the Wayback Machine (the live site's certificate expired in Oct 2026). Text base credited by bitig.kz to N. Bazylkhan (2005), eds M. Abuseitova, B. Bukhatuly. © Abai Kazakh National Pedagogical University; made for the Language Committee of the Ministry of Culture and Information of RK.",
          "kk": "301 нысан: сипаттамалар, мәтіндер, суреттер, көшірмелер, өлшемдер, этномәдени сөздік. 2020 жылғы HTTrack көшірмесі мен Wayback Machine-нен.",
          "ru": "301 объект: описания, тексты, фото, копии, обмеры, этнокультурный словарь. Из копии HTTrack 2020 г. и Wayback Machine."}),
        ("turkicacademy", "Türk Bitig Yazıtları Kataloğu (Turkic Academy, 2023–2025)", S["turkicacademy"]["licence"],
         {"tr": f"688 katalog kaydı: tarihler, künyeler, okunuşlar ve Türkçe tercümeler, literatür listeleri, katalog PDF'lerinden çıkarılan fotoğraf ve çizimler. bitig nesnesi olmayan {n_tb} kaydın kendi sayfası var; diğerleri anlattıkları bitig nesnesinde gösterilir.",
          "en": f"688 catalogue entries: dates, data sheets, readings (Okunuşu) and Turkish translations (Tercümesi), literature lists, photographs and drawings extracted from the catalogue PDFs. {n_tb} entries that are not bitig objects have their own pages; the rest are shown on the bitig object they describe.",
          "kk": f"688 каталог жазбасы: мерзімдер, деректер, оқылымдар, түрікше аудармалар, әдебиет, PDF-тен алынған суреттер. {n_tb} жазбаның өз беті бар.",
          "ru": f"688 статей каталога: датировки, паспорта, чтения, турецкие переводы, литература, фото и прорисовки из PDF. {n_tb} {plural(n_tb, "articles", "ru").split(" ", 1)[1]}, не совпадающих с объектами bitig, имеют свои страницы."}),
        ("runiform", "A Database of Turkic Runiform Inscriptions (Uppsala)", S["runiform"]["licence"],
         {"tr": "Editörler: László Károly ve Julian Rentzsch (Uppsala Üniversitesi, Dilbilim ve Filoloji Bölümü). Her kaydın kendi yazarları vardır; kaydın künyesi yazıt sayfasında veri tablosunun altında verilir. 23 yazıtın (Yenisey ve Avar kemik levhaları) harf çevirisi, okunuşu, İngilizce çevirisi ve künyesi; yayımlar her kayıtta belirtildiği gibi. Unicode Köktürkçe metin, harf çevirisinden ve yazıtın glif envanterinden türetildi. Her yazıt sayfasındaki görseller (dosya adlarında belirtilen yayımlardan çizim ve fotoğraflar, 3B görüntüler) wiki'nin lisansıyla, CC BY-NC-SA 4.0, yazıt sayfalarında gösterilir; her biri kendi dosya sayfasına bağlıdır.",
          "en": "Edited by László Károly and Julian Rentzsch (Department of Linguistics and Philology, Uppsala University). Each record has its own authors; its citation is given under the data sheet on the find page. Transliteration, transcription, English translation and data sheets of 23 inscriptions (Yenisei and the Avar bone plates); editions as cited on each record. Unicode runic derived from the transliteration and the inscription's glyph inventory. The figures on each inscription page (drawings and photos from the publications named in their file names, and 3D renders) are shown on the find pages under the wiki's licence, CC BY-NC-SA 4.0, each linked to its file page.",
          "kk": "Редакторлары: Ласло Карой (László Károly) мен Юлиан Ренцш (Julian Rentzsch), Уппсала университеті. Әр жазбаның өз авторлары бар; оның библиографиялық сілтемесі жәдігер бетінде деректер кестесінің астында берілген. 23 жазбаның транслитерациясы, транскрипциясы, ағылшынша аудармасы.",
          "ru": "Редакторы: Ласло Карой (László Károly) и Юлиан Ренч (Julian Rentzsch), Уппсальский университет. У каждой записи свои авторы; её библиографическая ссылка дана на странице находки под паспортом. Транслитерация, транскрипция, английский перевод 23 надписей."}),
        ("vatec", "VATEC — Vorislamische Alttürkische Texte", S["vatec"]["licence"],
         {"tr": "Irk Bitig satır arası metni (harf çevirisi, okunuş, İngilizce çeviri); bitig'in Irk Bitig nesnesiyle birlikte gösterilir.",
          "en": "Irk Bitig interlinear text (transliteration, transcription, English translation), shown with the bitig Irk Bitig object.",
          "kk": "Ырық бітіг мәтіні (VATEC).", "ru": "Текст Ирк битиг (VATEC)."}),
        ("bbaw", "Digital Turfan Archive, Berlin-Brandenburg Academy (BBAW)", dta_lic,
         {"tr": "bitig.kz'nin DTA sunucusundan gösterdiği Turfan'daki Köktürkçe harfli el yazmalarının fotoğrafları. Herkese açık yayıma kopyalanmadı; arşivde bağlantılı.",
          "en": "Photographs of Turfan runic manuscripts that bitig.kz showed from the DTA server. Not copied to the public edition; linked at the archive.",
          "kk": "bitig.kz көрсеткен Тұрпан қолжазбаларының фотосуреттері; мұрағатқа сілтеме.", "ru": "Фотографии турфанских рукописей; ссылки на архив."}),
    ]
    blocks = []
    for sid, title, lic, what in srcs:
        blocks.append(f'<section class="src" id="src-{sid}"><h2 class="h2"><span>{badge(SRC_BADGE[sid])} {esc(title)}</span></h2><p>{esc(what[lang])}</p>'
                      '</section>')
    NE = '<a href="https://www.naturalearthdata.com/" rel="noopener">Natural Earth</a>'
    geo_t = {
        "en": ("Coordinates", f"Exact coordinates come from the bitig.kz descriptions or the Uppsala data sheets. All others are geocoded from the catalogue’s find-place text with a hand-made gazetteer to a locality, district or province centre and drawn as hollow rings.",
               f"Base map: {NE} 1:50m coastlines, lakes, rivers and land borders (public domain), Albers equal-area projection.",
               "The base map is drawn by hand and approximate.",
               "Fonts", "Noto Sans Old Turkic (SIL Open Font License 1.1). Original-rendering font: bitig.kz’s own runic font, shown here as “Bengu Legacy”. Text fonts are the reader’s system fonts."),
        "tr": ("Koordinatlar", f"Kesin koordinatlar bitig.kz tanımlarından veya Uppsala veri sayfalarından gelir. Diğerleri, katalogdaki buluntu yeri metninden elle hazırlanmış bir yer adları dizini ile bir yerleşime, ilçe ya da il merkezine göre konumlandırılır ve içi boş halkalarla gösterilir.",
               f"Altlık harita: {NE} 1:50m kıyı çizgileri, göller, nehirler ve kara sınırları (kamu malı), Albers eş alanlı izdüşümü.",
               "Altlık harita elle çizilmiştir ve yaklaşıktır.",
               "Yazı tipleri", "Noto Sans Old Turkic (SIL Open Font License 1.1). Özgün görünüm yazı tipi: bitig.kz'nin kendi runik yazı tipi, burada “Bengu Legacy” adıyla gösterilir. Metin yazı tipleri okuyucunun sistem yazı tipleridir."),
        "kk": ("Координаттар", f"Дәл координаттар bitig.kz сипаттамаларынан немесе Уппсала деректер кестелерінен алынған. Қалғандары каталогтағы табылған жер мәтіні бойынша қолмен жасалған жер атаулары тізімі арқылы елді мекенге, аудан немесе облыс орталығына дейін анықталып, іші бос шеңбермен көрсетіледі.",
               f"Негізгі карта: {NE} 1:50m жағалау сызықтары, көлдер, өзендер мен құрлық шекаралары (қоғамдық игілік), Альберстің тең аумақты проекциясы.",
               "Негізгі карта қолмен сызылған және шамамен берілген.",
               "Қаріптер", "Noto Sans Old Turkic (SIL Open Font License 1.1). Түпнұсқа көрінісінің қаріпі: bitig.kz сайтының өз бітік қаріпі, мұнда «Bengu Legacy» деген атпен көрсетіледі. Мәтін үшін оқырманның жүйелік қаріптері қолданылады."),
        "ru": ("Координаты", f"Точные координаты взяты из описаний bitig.kz или паспортов Уппсальской базы. Остальные определены по тексту каталога о месте находки с помощью составленного вручную справочника с точностью до местности, центра района или области и показаны полыми кружками.",
               f"Основа карты: береговые линии, озёра, реки и сухопутные границы {NE} 1:50m (общественное достояние), равновеликая проекция Альберса.",
               "Основа карты нарисована вручную и приблизительна.",
               "Шрифты", "Noto Sans Old Turkic (SIL Open Font License 1.1). Шрифт исходного отображения: собственный рунический шрифт bitig.kz, здесь показан как «Bengu Legacy». Для текста используются системные шрифты читателя."),
    }
    g_h, g_p, g_ne, g_hand, f_h, f_p = geo_t[lang]
    blocks.append(f'<section class="src" id="src-geo"><h2 class="h2"><span>{g_h}</span></h2><p>{g_p}</p><p>{g_ne if geo.has_natural_earth() else g_hand}</p></section>')
    blocks.append(f'<section class="src" id="src-fonts"><h2 class="h2"><span>{f_h}</span></h2><p>{f_p}</p></section>')
    rows = []
    for F in D.F:
        rows.append(f'<tr data-k="{esc(F["fk"])}"><td class="m">{esc(F["siglum"])}</td><td><a href="{href(F, lang, depth)}">{esc(F["name"][lang])}</a></td>'
                    f'<td>{esc(REGIONS[F["region"]]["short"][lang])}</td><td class="num">{F["nlines"] or ""}</td><td class="num">{F["nimg"] or ""}</td>'
                    f'<td>{"".join(badge(s) for s in F["src"])}</td></tr>')
    table = (f'<section><h2 class="h2"><span>{esc(t("finds", lang))}</span><span class="m n">{len(D.F)}</span></h2>'
             f'<div class="tbar"><label class="vh" for="sflt">{esc(t("filter", lang))}</label>'
             f'<input id="sflt" type="search" placeholder="{esc(t("filter", lang))}" class="tblfilter" data-table="stab-all"></div>'
             f'<div class="tblwrap"><table class="stab" id="stab-all"><thead><tr><th>{esc(t("c_siglum", lang))}</th><th>{esc(t("c_name", lang))}</th>'
             f'<th>{esc(t("c_region", lang))}</th><th class="num">{esc(t("c_ln", lang))}</th><th class="num">{esc(t("c_img", lang))}</th><th>{esc(t("c_src", lang))}</th></tr></thead>'
             f'<tbody>{"".join(rows)}</tbody></table></div></section>')
    intro = {"tr": "Okumalar, çeviriler ve görseller aşağıdaki kaynaklardan gelir; Unicode Köktürkçe metin, birleştirilmiş kayıtlar, harita ve makine çevirileri bu yayımın kendi işidir. Her buluntu sayfası, öğe öğe, derlem kayıt kimliklerini ve geldikleri ham dosyaları listeler; her görsel kaynağını görüntüleyicide gösterir.",
             "en": "The readings, translations and images come from the sources below; the Unicode runic, the merged records, the map and the machine translations are this edition’s own work. Each find page lists, item by item, the corpus record ids and the raw files they come from; each image shows its source in the viewer.",
             "kk": "Оқылымдар, аудармалар мен суреттер төмендегі дереккөздерден алынған; Unicode бітік жазуы, біріктірілген жазбалар мен карта — осы басылымның өз жұмысы. Әр олжа бетінде жазба нөмірлері мен бастапқы файлдар көрсетілген.",
             "ru": "Чтения, переводы и изображения взяты из источников ниже; рунический Unicode, объединённые записи и карта — собственная работа этого издания. На странице находки указаны идентификаторы записей и исходные файлы."}
    body = (f'<div class="pg sources"><div class="titlerow"><h1>{esc(t("sources", lang))}</h1><p class="muted">{esc(intro[lang])}</p></div>'
            f'<p>{esc({"tr": "Bu site bağımsız bir yayımdır; bitig.kz, Abay KazNPU, Türk Akademisi, Uppsala Üniversitesi, VATEC ya da BBAW ile bağı yoktur.", "en": "This site is an independent edition and is not affiliated with bitig.kz, Abai KazNPU, the Turkic Academy, Uppsala University, VATEC or the BBAW.", "kk": "Бұл сайт тәуелсіз басылым; bitig.kz, ҚазҰПУ, Түркі академиясы, Уппсала, VATEC, BBAW-пен байланысы жоқ.", "ru": "Сайт — независимое издание, не связанное с bitig.kz, КазНПУ, Тюркской академией, Уппсалой, VATEC и BBAW."}[lang])}</p>'
            f'{"".join(blocks)}{table}<p class="small muted"><a href="{r}idx/images.json">images.json</a> — '
            f'{esc({"tr": "her görsel, ham dosyası ve kökeniyle", "en": "every image with its raw file and provenance", "kk": "әр сурет: файл және шығу тегі", "ru": "каждое изображение: файл и происхождение"}[lang])}.</p></div>')
    return shell(lang, "sources/", t("sources", lang), body, depth, desc=t("seo_sources", lang))


FAMILY = [("vessel", r"jug|ewer|vase|vessel|bowl|ladle|cup|jar"), ("mirror", r"mirror"), ("coin", r"coin"), ("face", r"head|face"),
          ("rock", r"petroglyph|rock|cliff|boulder"), ("stele", r"stele|stone|slab")]


# picked by hand, shown first and in this order: page -> image (None: the one cool.py rated)
COOL_ADD = {
    "f/tb-6/": None,                                            # the black rubbings
    "f/tb-38/": "img/bitig/copies/347.gif",
    "f/tb-23/": "img/bitig/copies/417.gif",
    "f/tb-37/": "img/bitig/sizes/363.gif",
    "f/tb-128/": "img/ta/TB-128/p95_x319.jpg",
    "f/tb-674/": "img/ta/TB-674/p448_x2133.jpg",
    "f/uppsala-avar-bone-plates/": "img/runiform/SzalontaiK_roly2013375b_ff32d9dd.jpg",
    "f/tb-19/": "img/bitig/sizes/30.gif",                    # the tortoise base
}
LLMS_KEY = (("TB-8", "Kül Tegin", "The memorial complex of Kül Tegin on the Orkhon, 732"),     # llms.txt: the best-known texts
            ("TB-10", "Bilge Kagan", "The memorial complex of Bilge Kagan, 735"),
            ("TB-12", "Tonyukuk", "The memorial complex of the counsellor Tonyukuk"),
            ("TB-18", "Moyun Chur", "The Uyghur kagan El etmish Bilge (Shine Usu)"),
            ("TB-170", "Irk Bitig", "The Book of Omens, a runic manuscript from Dunhuang"))
COOL_SKIP = ("f/tb-463/", "f/tb-1/", "f/tb-427/",               # strip with printed caption, dimension diagram, graffiti panel
             "f/tb-278/", "f/tb-364/", "f/tb-365/", "f/tb-366/", "f/tb-373/", "f/tb-374/", "f/tb-73/",
             "f/tb-75/", "f/tb-625/", "f/tb-641/", "f/tb-602/", "f/tb-626/", "f/tb-473/",
             "f/tb-631/", "f/tb-215/")   # taken off by hand
COOL_DROP = ("f/tb-300/",)   # taken off by hand after the picks, so nothing moves up into its place


COOL_FIRST = ("f/tb-8/", "f/tb-17/", "f/tb-295/", "f/tb-353/", "f/tb-50/")
COOL_LAST = "f/tb-19/"                                        # closes the wall (site.js keeps it in view)   # open the wall, in this order
COOL_KEEP = ("f/tb-367/",)                                   # the one Nagyszentmiklós vessel shown


def cool_html(D, lang):
    """About page, beside the text on wide screens: a wall of the most striking inscription drawings and objects,
    as rated by cool.py (a few picked by hand), each image once, at most four of a kind, in justified rows that keep
    their proportions. Each links to its inscription; site.js drops the ones that do not fit beside the text."""
    rated = load_json(CACHE / "cool.json", {})
    by_href = {F["href"]: F for F in D.F}
    seen, picks, per = set(), [], Counter()
    hand = [(h, {"score": 10, "kind": "", "hash": h, **rated.get(h, {}), **({"image": img, "hash": img} if img else {})}) for h, img in COOL_ADD.items()]
    order = hand + sorted(((h, v) for h, v in rated.items() if h not in COOL_ADD),
                          key=lambda kv: (-kv[1]["score"], sig_sort(by_href.get(kv[0], {}).get("siglum", ""))))
    for href, v in order:
        F = by_href.get(href)
        if not F or href in COOL_SKIP or not (DIST / v["image"]).exists() or "/bbaw/" in v["image"]:
            continue
        if href not in COOL_KEEP and "Nagyszentmiklós" in F["name"]["en"]:      # one vessel of the treasure is enough
            continue
        if href not in COOL_ADD and (v["score"] < 6 or v["hash"] in seen):
            continue
        fam = next((f for f, rx in FAMILY if re.search(rx, v["kind"], re.I)), v["kind"])
        if href not in COOL_ADD and per[fam] >= (6 if fam in ("rock", "stele") else 4):
            continue
        seen.add(v["hash"])
        per[fam] += 1
        picks.append((fam, F, v))
        if len(picks) == 60:
            break
    picks = [p for p in picks if p[1]["href"] not in COOL_DROP]
    if not picks:
        return ""
    # a calm rhythm: take the kinds in turn (best first in each) instead of all vessels, then all mirrors
    queues = defaultdict(list)
    for fam, F, v in picks:
        queues[fam].append((F, v))
    mixed = []
    while any(queues.values()):
        for fam in list(queues):
            if queues[fam]:
                mixed.append(queues[fam].pop(0))
    lead = {h: k for k, h in enumerate(COOL_FIRST)}
    mixed.sort(key=lambda Fv: len(lead) + 1 if Fv[0]["href"] == COOL_LAST else lead.get(Fv[0]["href"], len(lead)))   # stable: the rest keep their rhythm
    dims = media._dims([DIST / v["image"] for _, v in mixed])
    figs = []
    for F, v in mixed:
        w, h = dims.get(DIST / v["image"]) or (4, 3)
        ar = min(2.6, max(0.4, w / h))
        lbl = f'{F["siglum"]} {F["name"][lang]}'
        figs.append(f'<a class="cool__f" href="../{F["href"]}" title="{esc(lbl)}" style="--ar:{ar:.3f}">'
                    f'<img src="../../{v["image"]}" alt="{esc(lbl)}" width="{w}" height="{h}" loading="lazy" decoding="async"></a>')
    return f'<aside class="cool" aria-label="{esc(t("finds", lang))}"><div class="cool__in">{"".join(figs)}</div></aside>'


def about_page(D, lang, missing_html):
    depth = 2
    r = rel(depth)
    n_tb = sum(1 for F in D.F if F["kind"] == "tb")
    n_u = sum(1 for F in D.F if F["kind"] == "u")
    n_x = sum(1 for F in D.F if F["kind"] == "x")
    # totals per source as each counts them (records overlap; merged on the site)
    t_bitig, t_tb, t_ru, t_reg = len(D.objects), len(_ALL_TB), len(_ALL_RU), len(D.rf2rec)
    t_alt, t_bl, t_lit, t_ay = SUPP.get("altai_matched", 0), SUPP.get("ms_linked", 0), len(D.biblio), SUPP.get("aydin", 0)
    n_all = len(D.F)
    ay = supplements._load("aydin_bibliography.json") or {}
    ay_links = ", ".join(f'<a class="ext" href="https://doi.org/{x["doi"]}" rel="noopener">{esc(re.sub(r"[^0-9]", "", x["label"]))}</a>'
                         for x in ay.get("supplements") or [] if x.get("doi"))
    book = ('Н. Базылхан, <i lang="kk">Көне түрік бітіктастары мен ескерткіштері (Орхон, Енисей, Талас)</i>. Алматы: Дайк-Пресс, 2005. '
            '252 б. + 144 б. жапсырма. <span lang="kk">«Қазақстан тарихы туралы түркі деректемелері»</span>, 2')
    cred = {
        "en": ("Credits of Türik Bitig (bitig.kz)", [
            ("Site", "Abai Kazakh National Pedagogical University, within the project “Historical and cultural information sources of the Kazakh language from written and ethno-archaeological sources”, commissioned by the Language Committee of the Ministry of Culture and Information of the Republic of Kazakhstan"),
            ("Based on", book + ". Published by the Oriental Studies Section of the R. B. Suleimenov Institute of Oriental Studies under the state programme “Cultural Heritage”"),
            ("Scholarly editors", "Prof. M. K. Abuseitova, Prof. B. Bukhatuly"),
            ("Thanks", "Prof. Meruert Abuseitova, Director of the R. B. Suleimenov Institute of Oriental Studies"),
            ("Copy used here", "saved in July 2020")]),
        "tr": ("Türik Bitig (bitig.kz) künyesi", [
            ("Site", "Abay Kazak Ulusal Pedagoji Üniversitesi; Kazakistan Cumhuriyeti Kültür ve Enformasyon Bakanlığı Dil Komitesi’nin siparişiyle yürütülen “Yazılı ve etnoarkeolojik kaynaklara dayalı Kazak dilinin tarihî-kültürel bilgi kaynakları” çalışması kapsamında"),
            ("Dayandığı eser", book + ". R. B. Süleymenov Şarkiyat Enstitüsü Şarkiyat Bölümü tarafından “Kültürel Miras” devlet programı kapsamında yayımlanmıştır"),
            ("Bilimsel editörler", "Prof. M. K. Abuseitova, Prof. B. Buhatulı"),
            ("Teşekkür", "R. B. Süleymenov Şarkiyat Enstitüsü Müdürü Prof. Meruert Abuseitova"),
            ("Burada kullanılan kopya", "Temmuz 2020’de alındı")]),
        "kk": ("Түрік бітік (bitig.kz) сайтының авторлары мен шығу деректері", [
            ("Сайт", "Абай атындағы Қазақ Ұлттық педагогикалық университеті; Қазақстан Республикасы Мәдениет және ақпарат министрлігінің Тіл комитеті тапсырысы бойынша жүргізілген «Жазба және этноархеологиялық деректемелер бойынша қазақ тілінің тарихи-мәдени ақпарат көздерін жасау» жұмысы шеңберінде"),
            ("Негізі", book + ". «Мәдени мұра» мемлекеттік бағдарламасы аясында Р. Б. Сүлейменов атындағы Шығыстану институтының Шығыстану секциясы жариялаған"),
            ("Ғылыми редакторлары", "т.ғ.д., проф. М. Қ. Әбусейтова, ф.ғ.д., проф. Б. Бұхатұлы"),
            ("Алғыс", "Р. Б. Сүлейменов атындағы Шығыстану институтының директоры, т.ғ.д., проф. Меруерт Қуатқызы Әбусейтова"),
            ("Мұнда пайдаланылған көшірме", "2020 жылғы шілдеде сақталған")]),
        "ru": ("Выходные данные Türik Bitig (bitig.kz)", [
            ("Сайт", "Казахский национальный педагогический университет им. Абая, в рамках работы «Создание историко-культурных источников информации казахского языка по письменным и этноархеологическим данным» по заказу Комитета по языкам Министерства культуры и информации Республики Казахстан"),
            ("Основа", book + ". Издано Секцией востоковедения Института востоковедения им. Р. Б. Сулейменова по государственной программе «Культурное наследие»"),
            ("Научные редакторы", "д.и.н., проф. М. К. Абусеитова, д.ф.н., проф. Б. Бухатулы"),
            ("Благодарность", "директору Института востоковедения им. Р. Б. Сулейменова, д.и.н., проф. Меруерт Абусеитовой"),
            ("Копия, использованная здесь", "сохранена в июле 2020 г.")]),
    }[lang]
    bitig_btn = f'<button type="button" class="credbtn" popovertarget="bitig-credits" title="{esc(cred[0])}">bitig.kz</button>'
    bitig_pop = (f'<div id="bitig-credits" class="credpop" popover><p class="credpop__h"><b>{esc(cred[0])}</b>'
                 f'<button type="button" class="credpop__x" popovertarget="bitig-credits" popovertargetaction="hide" aria-label="close">×</button></p><dl>'
                 + "".join(f"<dt>{esc(k)}</dt><dd>{v}</dd>" for k, v in cred[1]) + "</dl></div>")
    txt = {
        "en": f"""<p>{SITE_NAME} is a catalogue and reading edition of Old Turkic runic inscriptions. It brings together the major editions, catalogues and online databases, and shows the editions of each inscription side by side.</p>
<p><b>Türik Bitig (bitig.kz)</b>, the site of Abai Kazakh National Pedagogical University, was one of the few places where many inscriptions could be found together with their translations and photographs. This project began when I noticed that the site had gone offline. Its material survives because I had saved a copy of the site in July 2020. It is one of the sources combined here and is credited wherever it is used.</p>
<p>The catalogue combines the sources below. Many of them describe the same monuments, so their records are merged here into {n_all}.</p>
<ul><li>{t_bitig} objects from bitig.kz</li><li>{t_tb} entries from the Turkic Academy’s <i>Türk Bitig Yazıtları Kataloğu</i></li><li>{t_ru} inscriptions from <i>A Database of Turkic Runiform Inscriptions</i> (Uppsala), edited by László Károly and Julian Rentzsch</li><li>{t_alt} monuments from the catalogue of runic monuments of Gorno-Altai</li><li>The Irk Bitig from VATEC</li><li>{t_bl} runic manuscripts in the British Library</li><li>{t_lit} references, {t_ay} of them from Erhan Aydın’s supplements to the <i>Türk Runik Bibliyografyası</i> ({ay_links})</li></ul>
<h2>How to cite</h2><p>For readings and translations, cite the edition named on the inscription page (for {bitig_btn} texts, Bazylkhan 2005). To cite the site itself, give the author, the title, the page URL and the date you consulted it, for example</p>{bitig_pop}
<p class="cite">Erbasan, Emir. 2026. <i>{SITE_NAME} — Old Turkic runic inscriptions</i>. [page URL], accessed [date].</p>""",
        "tr": f"""<p>{SITE_NAME}, Eski Türk runik yazıtlarının kataloğudur. Başlıca neşirleri, katalogları ve çevrim içi veri tabanlarını bir araya getirir; her yazıtın neşirlerini yan yana gösterir.</p>
<p>Abay Kazak Ulusal Pedagoji Üniversitesi'nin hazırladığı <b>Türik Bitig (bitig.kz)</b>, pek çok yazıtın çevirisi ve fotoğrafıyla tek bir yerde bulunabildiği nadir sitelerden biriydi. Bu proje, sitenin kapandığını fark etmemle başladı. Temmuz 2020'de aldığım kopya sayesinde sitenin içeriği kaybolmadı. Türik Bitig bu kataloğun kaynaklarından biridir ve kullanıldığı her yerde anılır.</p>
<p>Katalog aşağıdaki kaynaklara dayanır. Kaynakların çoğu aynı anıtları ele aldığından girişler birleştirildi; katalogda toplam {n_all} yazıt yer alıyor.</p>
<ul><li>bitig.kz: {t_bitig} kayıt</li><li>Türk Akademisi'nin <i>Türk Bitig Yazıtları Kataloğu</i>: {t_tb} kayıt</li><li>Uppsala'daki <i>A Database of Turkic Runiform Inscriptions</i> (ed. László Károly ve Julian Rentzsch): {t_ru} kayıt</li><li>Dağlık Altay runik anıtları kataloğu: {t_alt} kayıt</li><li>British Library'deki runik el yazmaları: {t_bl} kayıt</li><li>VATEC: Irk Bitig</li><li>Literatür: {t_lit} yayın, bunların {t_ay} tanesi Erhan Aydın'ın <i>Türk Runik Bibliyografyası</i> eklerinden ({ay_links})</li></ul>
<h2>Nasıl kaynak gösterilir</h2><p>Okuma ve çeviriler için yazıt sayfasında belirtilen neşri kaynak gösterin; {bitig_btn} metinlerinde bu neşir Bazylkhan 2005'tir. Sitenin kendisini kaynak gösterirken yazarı, site adını, sayfa adresini ve erişim tarihini belirtin; örneğin:</p>{bitig_pop}
<p class="cite">Erbasan, Emir. 2026. <i>{SITE_NAME} — Eski Türk Yazıtları</i>. [sayfa adresi], erişim tarihi [tarih].</p>""",
        "kk": f"""<p>{SITE_NAME} — көне түрік бітік жазуы ескерткіштерінің каталогы және оқу басылымы. Ол негізгі басылымдарды, каталогтарды және онлайн дерекқорларды біріктіріп, әр жазбаның басылымдарын қатар көрсетеді.</p>
<p>Абай атындағы ҚазҰПУ жасаған <b>Түрік бітік (bitig.kz)</b> сайты көптеген жазбаны аудармасымен және суретімен бір жерден табуға болатын сирек орындардың бірі еді. Бұл жоба сайттың жабылғанын байқағанымда басталды. Сайттың материалы 2020 жылғы шілдеде оның көшірмесін сақтап қойғандықтан бүгін де бар. Ол мұнда біріктірілген дереккөздердің бірі және пайдаланылған жердің бәрінде көрсетіледі.</p>
<p>Каталог төмендегі дереккөздерге сүйенеді. Олардың көбі бір ескерткіштерді сипаттайтындықтан, жазбалар біріктіріліп, барлығы {n_all} жазба болды.</p>
<ul><li>bitig.kz сайтынан {t_bitig} нысан</li><li>Түркі академиясының каталогынан {t_tb} жазба</li><li>Л. Карой мен Ю. Ренцш редакциялаған Уппсаланың runiform дерекқорынан (<i>A Database of Turkic Runiform Inscriptions</i>) {t_ru} жазба</li><li>Таулы Алтайдың бітік ескерткіштері каталогынан {t_alt} ескерткіш</li><li>VATEC-тен Ырық бітіг</li><li>Британ кітапханасындағы {t_bl} қолжазба</li><li>{t_lit} әдебиет, оның {t_ay} — Э. Айдынның руна библиографиясына қосымшалардан ({ay_links})</li></ul>
<h2>Қалай сілтеме жасау керек</h2><p>Оқылымдар мен аудармалар үшін ескерткіш бетінде аталған басылымға сілтеме жасаңыз ({bitig_btn} мәтіндері үшін Bazylkhan 2005). Сайттың өзіне сілтеме жасағанда авторды, атауын, бет мекенжайын және қаралған күнін көрсетіңіз, мысалы</p>{bitig_pop}
<p class="cite">Erbasan, Emir. 2026. <i>{SITE_NAME} — Көне түрік жазба ескерткіштері</i>. [бет мекенжайы], қаралған күні [күні].</p>""",
        "ru": f"""<p>{SITE_NAME} — каталог и издание древнетюркских рунических надписей. Он объединяет основные издания, каталоги и онлайн-базы данных и показывает издания каждой надписи рядом.</p>
<p>Сайт <b>Türik Bitig (bitig.kz)</b>, созданный КазНПУ им. Абая, был одним из немногих мест, где многие надписи были собраны вместе, с переводами и фотографиями. Этот проект начался, когда я заметил, что сайт закрылся. Его материалы сохранились, потому что в июле 2020 г. я сделал копию сайта. Это один из источников, объединённых здесь, и он указывается везде, где используется.</p>
<p>Каталог опирается на перечисленные ниже источники. Многие из них описывают одни и те же памятники, поэтому записи объединены (всего после объединения — {n_all}).</p>
<ul><li>bitig.kz (объектов — {t_bitig})</li><li>Каталог Тюркской академии (статей — {t_tb})</li><li>База runiform, Уппсала (<i>A Database of Turkic Runiform Inscriptions</i>, ред. Л. Карой и Ю. Ренч; надписей — {t_ru})</li><li>Каталог рунических памятников Горного Алтая (номеров — {t_alt})</li><li>Ирк битиг из VATEC</li><li>Рунические рукописи Британской библиотеки (фрагментов — {t_bl})</li><li>Библиография (работ — {t_lit}, из них {t_ay} — из дополнений Э. Айдына к рунической библиографии; {ay_links})</li></ul>
<h2>Как цитировать</h2><p>Чтения и переводы цитируйте по изданию, указанному на странице надписи (для текстов {bitig_btn} — Bazylkhan 2005). При ссылке на сам сайт укажите автора, название, адрес страницы и дату обращения, например</p>{bitig_pop}
<p class="cite">Erbasan, Emir. 2026. <i>{SITE_NAME} — Древнетюркские рунические надписи</i>. [адрес страницы], дата обращения [дата].</p>""",
    }[lang]
    made = {
        "en": """<h2>How it was made</h2>
<p>Claude was used to build the website and the tooling. The tools collect the sources, extract texts and images from the catalogue PDFs, match records that describe the same monument and place finds on the map. The work ran in many separate sessions, each with one task and a fixed set of rules.</p>
<p>Descriptions that exist only in Turkish were machine-translated, and so were the Kazakh and Russian names of records named in only one language. Every such text is labelled as a machine translation.</p>
<p>Uncertain matches, such as catalogue photo plates or records with similar names, were checked by an AI model against the sources. Only confident decisions were applied, and the rest are listed under Missing and uncertain.</p>
<p>The readings, transcriptions and translations of the inscriptions come from the published editions, quoted as printed and credited line by line.</p>
<h2>My part</h2><ul>
<li>Saved bitig.kz in 2020, which is why its texts survive here.</li>
<li>Decided what the catalogue should include and what each page should hold.</li>
<li>Set the rules for the AI agents working in parallel. Nothing in a source is corrected, nothing is shown that cannot be traced back to its record and file, and machine output is always labelled.</li>
<li>Reviewed the results page by page, on desktop and phone, and sent back what was wrong, from mistranslated names to merged records.</li>
<li>Made the editorial calls on names, labels, and what to show.</li></ul>""",
        "tr": """<h2>Nasıl yapıldı</h2>
<p>Sitenin ve araçlarının yapımında Claude kullanıldı. Bu araçlar kaynakları topladı, katalog PDF'lerinden metinleri ve görselleri çıkardı, aynı anıta ait kayıtları eşleştirdi ve buluntuları haritaya yerleştirdi. Çalışma, her biri tek bir göreve ve sabit kurallara bağlı çok sayıda ayrı oturumda yürüdü.</p>
<p>İki tür metin makine çevirisiyle hazırlandı: yalnızca Türkçesi bulunan açıklamalar ve tek dilde adı olan kayıtların Kazakça ve Rusça adları. Bu metinlerin her biri sitede makine çevirisi olarak işaretlidir.</p>
<p>Katalogdaki fotoğraf levhaları ya da adları birbirine benzeyen kayıtlar gibi kesinleştirilemeyen eşleşmeler, bir yapay zekâ modeliyle kaynaklarıyla karşılaştırılarak denetlendi. Yalnızca güvenilirliği yüksek eşleşmeler uygulandı; geri kalanlar aşağıdaki “Eksik ve belirsiz” bölümünde listelendi.</p>
<p>Yazıtların okunuşları ve çevirileri neşirlerden basıldıkları gibi alındı; her satırın kaynağı gösterildi.</p>
<h2>Katkım</h2><ul>
<li>bitig.kz'nin 2020'de bir kopyasını aldım; sitenin metinleri bu kopya sayesinde burada korunuyor.</li>
<li>Kataloğa nelerin gireceğine ve bir yazıt sayfasında neler yer alacağına karar verdim.</li>
<li>Paralel çalışan yapay zekâ ajanları için kuralları belirledim: kaynaktaki hiçbir şey düzeltilmeyecek, kaydı ve dosyası belirtilemeyen hiçbir şey sitede yer almayacak, makinenin ürettiği her şey işaretlenecek.</li>
<li>Sonuçları bilgisayarda ve telefonda sayfa sayfa inceledim; yanlış çevrilmiş adlardan hatalı birleştirilmiş kayıtlara kadar her hatayı düzeltilmek üzere geri gönderdim.</li>
<li>Adlar, etiketler ve neyin gösterileceği konusundaki editoryel kararları verdim.</li></ul>""",
        "kk": """<h2>Қалай жасалды</h2>
<p>Сайт пен оның құралдарын жасауда Claude қолданылды. Құралдар дереккөздерді жинайды, каталог PDF-терінен мәтін мен суреттерді алады, бір ескерткішті сипаттайтын жазбаларды сәйкестендіреді және олжаларды картаға орналастырады. Жұмыс әрқайсысына бір тапсырма мен тұрақты ережелер берілген көптеген бөлек сессияларда жүрді.</p>
<p>Тек түрік тілінде бар сипаттамалар машиналық аудармамен аударылды, бір ғана тілде аталған жазбалардың қазақша және орысша атаулары да солай. Мұндай әр мәтін машиналық аударма деп белгіленген.</p>
<p>Күмәнді сәйкестіктерді (каталогтың фото кестелері, атаулары ұқсас жазбалар) жасанды интеллект моделі дереккөздермен салыстырып тексерді. Тек нақты шешімдер қолданылды, қалғандары «Жетіспейтін және күмәнді» бөлімінде көрсетілген.</p>
<p>Жазбалардың оқылымдары, транскрипциялары мен аудармалары жарияланған басылымдардан басылған күйінде алынып, жол-жолымен сілтеме беріледі.</p>
<h2>Менің үлесім</h2><ul>
<li>2020 жылы bitig.kz сайтын сақтап қойдым, сондықтан оның мәтіндері осында сақталды.</li>
<li>Каталогқа не кіретінін және әр бетте не болатынын шештім.</li>
<li>Қатар жұмыс істейтін жасанды интеллект агенттері ұстанатын ережелерді белгіледім. Дереккөздегі ештеңе түзетілмейді, жазбасы мен файлына дейін ізделмейтін ештеңе көрсетілмейді, машина жасағанның бәрі белгіленеді.</li>
<li>Нәтижелерді компьютерде және телефонда бет-бетімен қарап шығып, қате аударылған атаулардан бір-біріне қосылып кеткен жазбаларға дейін қателерді қайтардым.</li>
<li>Атаулар, белгілер және не көрсетілетіні туралы редакциялық шешімдерді қабылдадым.</li></ul>""",
        "ru": """<h2>Как это сделано</h2>
<p>Сайт и инструменты к нему созданы с помощью Claude. Инструменты собирают источники, извлекают тексты и изображения из PDF каталога, сопоставляют записи об одном и том же памятнике и наносят находки на карту. Работа шла во множестве отдельных сессий, каждой из которых давались одна задача и неизменные правила.</p>
<p>Описания, существующие только на турецком, переведены машинным переводом; так же переведены казахские и русские названия записей, у которых название было лишь на одном языке. Каждый такой текст помечен как машинный перевод.</p>
<p>Спорные сопоставления (фототаблицы каталога, записи с похожими названиями) проверены моделью ИИ по источникам. Применены только уверенные решения, остальные перечислены в разделе «Недостающее и спорное».</p>
<p>Чтения, транскрипции и переводы надписей взяты из опубликованных изданий в напечатанном виде, со ссылкой на источник для каждой строки.</p>
<h2>Моя часть</h2><ul>
<li>Сохранил bitig.kz в 2020 году, поэтому его тексты дожили до этого сайта.</li>
<li>Решил, что войдёт в каталог и что будет на каждой странице.</li>
<li>Задал правила для ИИ-агентов, работающих параллельно. Ничего в источнике не исправляется, не показывается ничего, что нельзя проследить до записи и файла, а всё созданное машиной всегда помечено.</li>
<li>Проверял результаты страница за страницей, на компьютере и телефоне, и возвращал ошибки, от неверно переведённых названий до слившихся записей.</li>
<li>Принимал редакторские решения о названиях, подписях и о том, что показывать.</li></ul>""",
    }[lang]
    c_lbl = {"en": "Contact", "tr": "İletişim", "kk": "Байланыс", "ru": "Контакты"}[lang]
    # contact closes the page text, after "My part"
    em = '<span class="m small">emir [at] erbasan [dot] me</span>'
    xa = '<a href="https://x.com/humanova" target="_blank" rel="noopener">@humanova</a>'
    xl = {"en": f"{xa} on X", "tr": f"X’te {xa}", "kk": f"X желісінде {xa}", "ru": f"{xa} в X"}[lang]
    who, reach = {"en": ("", "For corrections, suggestions or collaboration:"),
                  "tr": ("", "Düzeltme, öneri ya da iş birliği için:"),
                  "kk": ("", "Түзету, ұсыныс немесе бірлескен жұмыс үшін:"),
                  "ru": ("", "Для исправлений, предложений и сотрудничества:")}[lang]
    contact = f'<h2>{c_lbl}</h2>{f"<p>{who}</p>" if who else ""}<p>{reach}<br>{em}<br>{xl}</p>'
    code_h, code_li, dl_li, data_li = {
        "en": ("Source code and downloads", "<a href=\"{repo}\">Source code</a> on GitHub",
               "<a href=\"{rel}\">Download the offline copy</a>: the whole site in one zip file (~760 MB)",
               "<a href=\"{doi}\">Build data</a> on Zenodo: the source data (~920 MB)"),
        "tr": ("Kaynak kodu ve indirmeler", "<a href=\"{repo}\">Kaynak kodu</a> GitHub’da",
               "<a href=\"{rel}\">Çevrim dışı kopyayı indirin</a>: sitenin tamamı tek bir zip dosyasında (~760 MB)",
               "<a href=\"{doi}\">Derleme verileri</a> Zenodo’da: kaynak veriler (~920 MB)"),
        "kk": ("Бастапқы код және жүктеулер", "<a href=\"{repo}\">Бастапқы код</a> GitHub-та",
               "<a href=\"{rel}\">Офлайн нұсқаны жүктеп алу</a>: бүкіл сайт бір zip файлында (~760 МБ)",
               "<a href=\"{doi}\">Құрастыру деректері</a> Zenodo-да: бастапқы деректер (~920 МБ)"),
        "ru": ("Исходный код и загрузки", "<a href=\"{repo}\">Исходный код</a> на GitHub",
               "<a href=\"{rel}\">Скачать офлайн-копию</a>: весь сайт в одном zip-файле (~760 МБ)",
               "<a href=\"{doi}\">Данные для сборки</a> на Zenodo: исходные данные (~920 МБ)"),
    }[lang]
    code = (f'<h2>{code_h}</h2><ul><li>{code_li.format(repo=GITHUB_REPO)}</li>'
            f'<li>{dl_li.format(rel=GITHUB_REPO + "/releases/latest")}</li>'
            f'<li>{data_li.format(doi="https://doi.org/" + BUNDLE_DOI)}</li></ul>')
    body = (f'<div class="pg about"><div class="titlerow"><h1>{esc(t("about", lang))}</h1></div>'
            f'<div class="prose">{txt}{made}{code}{contact}</div>{cool_html(D, lang)}<section id="missing"><h2 class="h2"><span>{esc(t("missing_title", lang))}</span></h2>'
            + (f'<p class="muted small">{esc(t("report_en", lang))}</p>' if lang != "en" else "") + f'<div lang="en">{missing_html}</div></section></div>')
    return shell(lang, "about/", t("about", lang), body, depth)


# =============================================================================== search index
def search_index(D, lang):
    docs = []
    for F in D.F:
        docs.append({"t": "o", "h": F["href"], "s": F["siglum"], "n": F["name"][lang], "r": REGIONS[F["region"]]["name"][lang],
                     "x": " ".join(filter(None, [F["fk"], F["place"], (F.get("reg") or {}).get("other_names")]))})
        o = F.get("o")
        if o:
            defn = o["definition"].get(lang) or o["definition"].get("en")
            if defn:
                txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r'<a class="fn"[^>]*>\d+</a>', "", defn["html"]))).strip()
                docs.append({"t": "p", "h": F["href"] + "#description", "s": F["siglum"], "n": F["name"][lang], "x": txt})
            for i, l in enumerate(D.lines.get(o["work_id"], [])):
                d = {"t": "l", "h": f'{F["href"]}#l{i + 1}', "s": F["siglum"], "no": l["no"], "n": F["name"][lang],
                     "tc": re.sub(r"\[\d+\]", "", l["tc"]), "tr": l["tr"].get(lang) or l["tr"].get("en") or "",
                     "x": " ".join(v for k, v in l["tr"].items() if k != lang and v)}
                if l["status"] == "unicode":
                    d["u"] = l["u"]
                docs.append(d)
            for l in D.links.get(F["oid"], []):
                src = (_ALL_TB.get(l["work_id"]) or _ALL_RU.get(l["work_id"]) or {}).get("lines") or D.wlines.get(l["work_id"], [])
                for x in src:
                    _, tc = strip_face(x.get("tc"))
                    _, tr = strip_face(x.get("tr"))
                    if tc or tr or x.get("tl"):
                        d = {"t": "r", "h": F["href"] + "#readings", "s": F["siglum"], "n": F["name"][lang],
                             "w": SRC_BADGE.get(l["source"], "") + " " + (l["work_id"].rsplit(":", 1)[-1] if l["source"] == "turkicacademy" else l["title"]),
                             "loc": x["loc"], "tc": tc or x.get("tl") or "", "tr": tr or ""}
                        if x.get("u"):
                            d["u"] = x["u"]
                        docs.append(d)
        elif F["kind"] == "x":
            if F["reg"].get("notes"):
                docs.append({"t": "p", "h": F["href"] + "#description", "s": F["siglum"], "n": F["name"][lang], "x": public_text(F["reg"]["notes"])})
        else:
            for i, x in enumerate(F["f"]["lines"]):
                _, tc = strip_face(x.get("tc"))
                _, tr = strip_face(x.get("tr"))
                d = {"t": "l", "h": f'{F["href"]}#l{i + 1}', "s": F["siglum"], "no": re.sub(r"^line\s*", "", x["loc"]), "n": F["name"][lang],
                     "tc": tc or x.get("tl") or "", "tr": tr or ""}
                if x.get("u"):
                    d["u"] = x["u"]
                docs.append(d)
    for e in D.dict:
        wi = e["rid"].rsplit(":", 1)[-1]
        docs.append({"t": "d", "a": wi, "n": e["hw"], "g": re.sub(r"^\[[^\]]+\]\s*", "", e["g"].get(lang) or e["g"].get("en") or ""),
                     "x": " ".join(e["g"].values())})
    ui = {k: t(k, lang) for k in ("res_objects", "res_lines", "res_dict", "res_desc", "res_other", "no_match", "line")}
    return {"ui": ui, "lang": lang, "docs": docs}


# =============================================================================== missing report
def missing_report(D, objects, missing_imgs, ta_photos):
    a = load_json(AUDIT, {}) or {}
    unc = [(o["oid"], name(o, "en"), sum(1 for l in D.lines.get(o["work_id"], []) if l["status"] != "unicode"),
            sorted({c for l in D.lines.get(o["work_id"], []) if l["status"] != "unicode" for c in l["orig"] if c in runic.UNCERTAIN}))
           for o in objects.values()]
    unc = [u for u in unc if u[2]]
    unlinked = [(o["oid"], o["section"], name(o, "en")) for o in objects.values() if not D.links.get(str(o["oid"]))]
    notext = [F for F in D.F if not F["nlines"]]
    nodef = [(o["oid"], o["section"], sorted(set(LANGS) - set(o["definition"]))) for o in objects.values() if set(LANGS) - set(o["definition"])]
    by_tab = Counter(m["tab"] for m in missing_imgs)
    name_links = [(oid, l["work_id"].rsplit(":", 1)[-1], l["score"], l["evidence"]) for oid, ls in D.links.items() for l in ls if l["method"] == "name" and not l.get("reviewed")]
    n_lines = sum(len(v) for v in D.lines.values())
    n_unc = sum(u[2] for u in unc)
    lv = Counter(F["loc"]["level"] for F in D.F)
    conf = Counter(x.get("conf") or "none" for F in D.F if F["kind"] in ("tb", "u") for x in F["f"]["lines"]
                   if not (x.get("split") and not x["rid"].endswith("#1")))     # one runic line per split record
    nolead = [F for F in D.F if not F["lead"]]
    photo_lead = [F for F in D.F if F["lead"] and not F["lead"].get("drawing")]
    kinds = Counter(F["kind"] for F in D.F)
    md = [f"# Missing and uncertain (generated {BUILD_TIME} by site/build/build.py)\n",
          "## Finds",
          f"- {len(D.F)} finds: {kinds['bitig']} bitig objects, {kinds['tb']} catalogue-only entries (TB), {kinds['u']} Uppsala-only inscriptions. Catalogue entries describing a bitig object are merged into that object ({sum(len(F['tbs']) for F in D.F if F['kind'] == 'bitig')} links).",
          f"- {len(notext)} finds have no text lines in the corpus.",
          f"- Region of catalogue-only finds comes from the gazetteer; {sum(1 for F in D.F if F['kind'] in ('tb', 'u') and not F['f'].get('region'))} fell back to a rule by catalogue volume.",
          "", "## Coordinates",
          f"- exact {lv['exact']} (bitig description or Uppsala data sheet), site {lv['site']}, district {lv['district']}, province {lv['province']}, country {lv['country']}, region centre only {lv['region']}.",
          "- Geocoding uses the hand-made gazetteer `site/build/gazetteer.json` (coordinates from general geographic knowledge, not surveyed); approximate points are drawn as hollow rings and collapsed per shared centre.",
          "", "## Lead images",
          f"- {sum(1 for F in D.F if F['lead'] and F['lead'].get('drawing'))} finds lead with a black-and-white drawing / copy / estampage; {len(photo_lead)} with a photo (no drawing available); {len(nolead)} without a lead image (no image, or only poor ones such as maps or book pages).",
          "- Choice is automatic (`site/build/bwpick.py`: greyscale, paper-white share, contrast, size); overrides in `site/build/lead_override.json`.",
          "", "## Runic → Unicode",
          f"- bitig: {n_lines - n_unc} of {n_lines} lines as Unicode; **{n_unc} lines in {len(unc)} objects** shown in the original bitig font (◇): they contain `k` (◁) or `c` (□), whose sound values the sources dispute.",
          "- Catalogue and Uppsala lines (corpus table `runic_unicode`): " + ", ".join(f"{k} {v}" for k, v in conf.most_common()) + ". Low / shape lines are shown dimmed with ? / ◇.",
          "", "Objects with ◇ lines: " + ", ".join(f"{u[0]} ({u[2]})" for u in unc), "",
          "## Cross-links",
          f"- {len(objects) - len(unlinked)} of {len(objects)} bitig objects linked to at least one other source; {len(unlinked)} without a link:",
          *[f"  - oid {u[0]} ({u[1]}): {u[2]}" for u in unlinked],
          f"- {len(name_links)} links rest on name similarity only; worth a spot check. Manual links and vetoes: `site/build/crosslinks_manual.json`.",
          "", "## Register",
          f"- Runic finds register: {sum(1 for F in D.F if F.get('regs'))} finds matched; {sum(1 for F in D.F if F['kind'] == 'x')} finds outside the corpus have pages without readings. Status: " + ", ".join(f"{k} {v}" for k, v in Counter(F.get('status') or '—' for F in D.F).most_common()) + ".",
          f"- {sum(1 for F in D.F if F['loc']['level'] in ('none', 'region'))} finds have no coordinates and are not drawn on the map (listed by region).",
          f"- {len(D.excluded)} register finds left out (`site/build/excluded_finds.json`): claims the literature does not support, or signs that are not Turkic runic:",
          *[f"  - {k}: {v}" for k, v in D.excluded.items()],
          *whereabouts.missing_lines(D.F),
          "", "## Literature",
          f"- {len(D.biblio)} references in the bibliography" + (" (from `corpus/curation/runic_literature.csv`; catalogue-derived items were split automatically and may be merged or split wrongly)." if D.pubs else ", split automatically from the catalogue lists."),
          f"- {sum(1 for F in D.F if F.get('pubs'))} finds list register publications; {sum(1 for F in D.F if not F.get('pubs') and lit_items(F))} fall back to the catalogue’s own list.",
          "", "## Images",
          f"- {len(missing_imgs)} gallery images referenced by bitig pages are not in the corpus copy (mirror + Wayback): " + ", ".join(f"{k} {v}" for k, v in by_tab.items()) + ".",
          f"- audit.json: {len(a.get('missing_bitig_files', []))} bitig files missing in total (incl. thumbnails), {len(a.get('external_files', []))} external references.",
          f"- Catalogue images: {sum(len(v) for v in ta_photos.values())} extracted for {sum(1 for v in ta_photos.values() if v)} entries.",
          "", "## Texts and descriptions",
          f"- {len(nodef)} bitig objects lack a Definition in some language: " + "; ".join(f"{x[0]} (missing {', '.join(x[2])})" for x in nodef),
          "- Catalogue-only finds have Turkish translations only (the catalogue’s Tercümesi).",
          "", "## Name-only links (for review)", *[f"- oid {a_} → {b} ({c}): {d}" for a_, b, c, d in name_links]]
    return "\n".join(md)


def md_to_html(md):
    out, in_ul = [], False
    for line in md.splitlines():
        if line.startswith("# "):
            continue
        if line.startswith("## "):
            if in_ul:
                out.append("</ul>")
                in_ul = False
            out.append(f'<h3 class="sub">{esc(line[3:])}</h3>')
        elif line.lstrip().startswith("- "):
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            s = esc(line.lstrip()[2:])
            s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
            s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
            out.append(f"<li>{s}</li>")
        elif line.strip():
            if in_ul:
                out.append("</ul>")
                in_ul = False
            out.append(f"<p>{esc(line)}</p>")
    if in_ul:
        out.append("</ul>")
    return "".join(out)


# =============================================================================== main
PUBLIC = "--public" in sys.argv
import hashlib as _hashlib  # noqa: E402
ASSET_V = _hashlib.sha1(b"".join(p.read_bytes() for p in sorted((SRC / "css").glob("*.css")) + sorted((SRC / "js").glob("*.js")))).hexdigest()[:10]
_ALL_TB, _ALL_RU, _REG_LIT = {}, {}, {}


def dta_url(key):
    m = re.search(r"bbaw\.de/forschung/turfanforschung/(dta/.+)$", key)
    return "https://turfan.bbaw.de/" + m.group(1) if m else key


def main():
    global _D, _ALL_TB, _ALL_RU, _REG_LIT
    no_media = "--no-media" in sys.argv
    t0 = time.time()
    runic.write_mapping()
    bitig_extract.run()
    crosslink.run()
    objects = load_json(CACHE / "bitig_objects.json")["objects"]
    missing_imgs = load_json(CACHE / "bitig_objects.json")["missing_images"]
    if PUBLIC:
        # Public edition: images hot-linked by bitig from the BBAW Digital Turfan Archive are not copied
        # (the DTA asks for written notice before publication). Their pages link to the image at the DTA.
        for o in objects.values():
            for gal in o["galleries"].values():
                for g in gal:
                    if g.get("file") and g["file"].get("external"):
                        g["withheld"] = dta_url(g["key"])
                        g["file"] = None
    links = load_json(DERIVED / "crosslinks.json", {})
    REVIEW = review_items.load()        # vendor/reviews/decisions.json: model review of MISSING.md items, high confidence only
    rv_rej, rv_conf = review_items.apply_name_links(links, REVIEW)
    print(f"model review: {rv_rej} name-only links rejected, {rv_conf} confirmed")
    con = connect()
    D = load(con, objects, links)
    fnd, _ALL_TB, _ALL_RU, gaz = finds.load(con, links)
    _REG_LIT = finds.register_literature()
    print(f"data loaded {time.time() - t0:.1f}s; {len(fnd)} further finds")
    for sub in LANGS + ["assets", "data", "idx", "derived"]:
        shutil.rmtree(DIST / sub, ignore_errors=True)
    (DIST / "assets" / "fonts").mkdir(parents=True, exist_ok=True)
    for f in (SRC / "css").glob("*.css"):
        shutil.copy(f, DIST / "assets" / f.name)
    for f in (SRC / "js").glob("*.js"):
        shutil.copy(f, DIST / "assets" / f.name)
    for f in (SRC / "fonts").glob("*"):
        shutil.copy(f, DIST / "assets" / "fonts" / f.name)
    shutil.copy(SRC / "favicon.svg", DIST / "assets" / "favicon.svg")
    shutil.copy(SRC / "og.png", DIST / "assets" / "og.png")      # default link-preview image (1200×630)
    (DIST / "assets" / "overview.svg").write_text(overview_svg(), encoding="utf-8")
    shutil.copy(ROOT / MIRROR_REL / "fonts" / "turik.ttf", DIST / "assets" / "fonts" / "bengu-legacy.ttf")
    shutil.copytree(DERIVED, DIST / "derived", dirs_exist_ok=True)
    if no_media:
        for o in objects.values():
            for gal in o["galleries"].values():
                for g in gal:
                    if g.get("file"):
                        rel_ = ("img/bbaw/" + re.sub(r"[^A-Za-z0-9._-]", "_", g["key"].rsplit("/", 1)[-1])) if g["file"].get("external") else "img/bitig" + g["key"]
                        g["img"] = {"full": rel_, "thumb": "img/thumb/" + rel_[4:].rsplit(".", 1)[0] + ".jpg", "w": 0, "h": 0, "tw": 0, "th": 0}
        ta_photos = {k: v for k, v in (load_json(CACHE / media.TA_CACHE, {}) or {}).items() if k != "_plates_review"}
        ta_photos["_plates_review"] = [r for v in ((load_json(CACHE / media.TA_CACHE, {}) or {}).get("_plates_review") or {}).values() for r in v]
    else:
        n = media.prepare_bitig(objects)
        print(f"bitig images ready: {n} ({time.time() - t0:.1f}s)")
        ta_photos = media.extract_catalogue_photos(con, set(_ALL_TB))
        print(f"catalogue images: {sum(len(v) for v in ta_photos.values())} ({time.time() - t0:.1f}s)")
    global PLATES_REVIEW, TA_FLAGS, RU_PHOTOS
    RU_PHOTOS = media.runiform_photos(no_media)
    records.RU_PHOTOS = RU_PHOTOS
    print(f"Uppsala figures: {sum(len(v) for v in RU_PHOTOS.values())} for {sum(1 for v in RU_PHOTOS.values() if v)} inscriptions")
    PLATES_REVIEW = ta_photos.pop("_plates_review", [])
    if not no_media:                    # reviewed plates go onto their entry; images judged "drop" are removed
        PLATES_REVIEW = review_items.apply_plates(ta_photos, PLATES_REVIEW, REVIEW)
        review_items.apply_catalogue_images(ta_photos, REVIEW)
    TA_FLAGS = []
    for wid, items in ta_photos.items():      # check: no find with a pile of catalogue images or images outside its span
        own = [it for it in items if not it.get("plate")]
        out_of = [it for it in own if it.get("span") and not (it["span"][0] <= it["pdf_page_index"] <= it["span"][1])]
        if len(items) > 8 or out_of:
            TA_FLAGS.append(f"{wid.rsplit(':', 1)[-1]}: {len(items)} catalogue images ({len(items) - len(own)} from plates)"
                            + (f", {len(out_of)} outside its pages" if out_of else ""))
    keep = {it[k] for items in ta_photos.values() for it in items for k in ("full", "thumb")}
    for base in (DIST / "img" / "ta", DIST / "img" / "thumb" / "ta"):   # images from the old, too-wide page windows
        for f in base.rglob("*.jpg") if base.exists() else []:
            if str(f.relative_to(DIST)) not in keep:
                f.unlink()
    print(f"catalogue images: {sum(len(v) for v in ta_photos.values())}, from plates {sum(1 for v in ta_photos.values() for it in v if it.get('plate'))}, "
          f"plates to review {len(PLATES_REVIEW)}, flagged finds {len(TA_FLAGS)}")
    for items in ta_photos.values():          # sips occasionally fails on a JPEG: show the full image instead
        for it in items:
            if not (DIST / it["thumb"]).exists() and (DIST / it["full"]).exists():
                it["thumb"] = it["full"]
    files = DIST / "files"
    files.mkdir(exist_ok=True)
    # the 2020 HTTrack mirror cut every file over 1 MB at exactly 1,048,576 bytes: use a full Wayback copy
    # (raw/bitig/derived/truncated_fixes.json) where one exists, never publish a cut file
    fx_path = ROOT / "raw" / "bitig" / "derived" / "truncated_fixes.json"
    fixes = json.loads(fx_path.read_text(encoding="utf-8")) if fx_path.exists() else {}
    n_fixed = n_lost = 0
    for o in objects.values():
        for f in o["fulltext"]:
            fl = f.get("file")
            if not fl:
                continue
            fx = fixes.get(fl["raw_path"].split("bitig.kz/", 1)[-1]) or fixes.get(f["href"]) or {}
            dst = files / fl["raw_path"].rsplit("/", 1)[-1]
            src = ROOT / fl["raw_path"]
            if fx.get("raw_path") and (ROOT / fx["raw_path"]).exists() and (ROOT / fx["raw_path"]).stat().st_size != TRUNC_SIZE:
                fl["fix"] = fx
                src = ROOT / fx["raw_path"]
                n_fixed += 1
            elif src.exists() and src.stat().st_size == TRUNC_SIZE:
                fl["truncated"] = True
                fl["why"] = fx.get("missing")
                n_lost += 1
                if dst.exists():
                    dst.unlink()
                continue
            if dst.exists() and dst.stat().st_size != src.stat().st_size:
                dst.unlink()
            media._clone(src, dst)
    print(f"full-text files: {n_fixed} restored from Wayback, {n_lost} cut off at 1 MB and not published")
    # runic glyph renderings (pictures only; the extracted fonts are never published) + their mask CSS + per-sign info
    global GLYPH_V
    glyphs.load()
    ratios = {}
    for gid in glyphs.used_glyphs():
        fam, code = glyphs.gid_parts(gid)
        svg, ratios[gid] = glyphs.prepared_svg(gid)
        dst = DIST / "img" / "glyphs" / fam / f"{code:04X}.svg"
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists() or dst.read_text(encoding="utf-8") != svg:
            dst.write_text(svg, encoding="utf-8")
    gcss = glyphs.css(lambda gid: "../" + vurl("img/glyphs/{}/{:04X}.svg".format(*glyphs.gid_parts(gid))), ratios)
    (DIST / "assets").mkdir(parents=True, exist_ok=True)
    (DIST / "assets" / "glyphs.css").write_text(gcss, encoding="utf-8")
    GLYPH_V = _hashlib.sha1(gcss.encode()).hexdigest()[:10]
    dump_json(DIST / "idx" / "glyphs.json", glyphs.info_json())
    # uniform records
    D.F, D.by_region = records.build(D, fnd, _ALL_TB, _ALL_RU, ta_photos, coords, fmt_ta_date, odate, disp_name)
    dump_json(CACHE / "lead_candidates.json", {"picked": {str(F.get("oid") or F["fid"]): (F["lead"] or {}).get("full") for F in D.F},
                                               "cands": records.CAND_LOG})
    reg_rows, D.pubs = finds.load_register()
    global SUPP
    n_nf, new_nf = supplements.add_new_finds(reg_rows, D.pubs)
    n_ay, n_ayl = supplements.add_aydin(reg_rows, D.pubs)
    n_lf, n_l0, n_l1 = litfix.apply(D.pubs)
    print(f"literature corrections: {n_lf} applied, {n_l0} -> {n_l1} rows")
    D.excluded = {k: v for k, v in load_json(SITE / "build" / "excluded_finds.json", {}).items() if not k.startswith("_")}
    D.F, D.rf2rec = records.attach_register(D.F, reg_rows, D.pubs, D.excluded)
    n_nm, n_nt = names.apply(D.F)
    print(f"names in the page language: {n_nm} of {n_nt} single-language records")
    al_m, al_up, al_un = supplements.altai(D.F)
    ms_n, ms_new, m3_n, cm_n = supplements.media_links(D.F)
    n_wb, n_wb3 = whereabouts.attach(D.F)
    print(f"whereabouts: {n_wb} finds where sources differ, {n_wb3} RSSDA 3D links")
    n_, up_, al_un = review_items.apply_altai(D.F, al_un, REVIEW)
    al_m, al_up = al_m + n_, al_up + up_
    n_, ms_new = review_items.apply_bl(D.F, ms_new, REVIEW)
    ms_n += n_
    SUPP = {"new_finds_pubs": n_nf, "new_finds": new_nf, "aydin": n_ay, "aydin_linked": n_ayl, "altai_matched": al_m,
            "altai_coords": al_up, "altai_unmatched": al_un, "ms_linked": ms_n, "ms_new": ms_new, "models": m3_n, "commons": cm_n}
    print(f"supplements: {n_nf} new-find publications, new finds {new_nf}; Aydın {n_ay} entries ({n_ayl} tied to finds); "
          f"Altai Frankfurt {al_m} matched, {al_up} coordinates made exact, {len(al_un)} unmatched; "
          f"BL manuscripts {ms_n} linked ({len(ms_new)} not in the edition), 3D {m3_n}, Commons files {cm_n}")
    D.by_region = records.regroup(D.F)
    D.F = [F for k in REGION_ORDER for F in D.by_region.get(k, [])]
    for F in D.F:
        F.setdefault("regs", [])
        F["sv"] = next((r.get("script_variety") for r in F["regs"] if r.get("script_variety")), "")
        src = F.get("f") or next((_ALL_TB[w] for w in F.get("tbs") or [] if _ALL_TB.get(w) and _ALL_TB[w].get("date_from")), None)
        F["d0"], F["d1"] = ((src or {}).get("date_from"), (src or {}).get("date_to"))
        F["fk"] = fold(" ".join([F["siglum"], *F["name"].values(), F["place"],
                                 *(all_names(F["o"]).split(" · ") if F.get("o") else
                                   [(F.get("f") or {}).get("alt") or (F.get("reg") or {}).get("other_names") or ""])]))
    D.biblio = build_biblio(D)
    _D = D
    print(f"records: {len(D.F)} ({time.time() - t0:.1f}s)")
    ext_map = load_json(ROOT / "raw" / "bitig" / "derived" / "external_map.json", {}) or {}
    md = missing_report(D, objects, missing_imgs, ta_photos)
    md += ("\n## Catalogue plates to review\n\nPhotos in the plates appendix of a catalogue volume whose caption did not match one "
           "catalogue entry exactly. They are not shown on any page.\n\n"
           + "".join(f"- PDF page index {r['pdf_page_index']}, xref {r['xref']}: “{r['caption']}” ({r['why']}; candidates: "
                     f"{', '.join(r['candidates']) or '—'})\n" for r in PLATES_REVIEW)
           + "\n## Gorno-Altai catalogue (Frankfurt) not matched\n\nA-numbers of the Runic Monuments of Gorno-Altai site whose name matched no Altai find exactly (or several):\n\n"
           + ("".join(f"- {x}\n" for x in SUPP.get("altai_unmatched", [])) or "- none\n")
           + "\n## Runic manuscripts in the British Library not in the edition\n\n" + ("".join(f"- {x}\n" for x in SUPP.get("ms_new", [])) or "- none\n")
           + "\n## Catalogue image checks\n\nFinds with more than 8 catalogue images or with images outside their entry's pages:\n\n"
           + ("".join(f"- {x}\n" for x in TA_FLAGS) or "- none\n"))
    (SITE / "MISSING.md").write_text(md, encoding="utf-8")
    # MISSING.md keeps every section (review_items.py reads it); the About page leaves out the internal checks
    shown = re.sub(r"## Lead images\n.*?\n\n", "", md, flags=re.S)
    shown = re.sub(r"^- \d+ bitig objects lack a Definition in some language:.*\n", "", shown, flags=re.M)
    shown = re.sub(r"\n## Runic manuscripts in the British Library not in the edition\n\n(?:- .*\n)+", "\n", shown)
    missing_html = md_to_html(shown)
    linked_tb = {w: F for F in D.F if F["kind"] == "bitig" for w in F["tbs"]}
    linked_ru = {w: F for F in D.F if F["kind"] == "bitig" for w in F["rus"]}
    make_cards(D)
    global CUR_LANG
    for lang in LANGS:
        CUR_LANG = lang
        write(lang, "index.html", home_page(D, lang))
        write(lang, "finds/", finds_page(D, lang))
        write(lang, "map/", map_page(D, lang))
        write(lang, "regions/", map_page(D, lang, "regions/"))
        for key in REGION_ORDER:
            write(lang, region_path(key), region_page(D, key, lang))
        for F in D.F:
            write(lang, F["href"], record_page(D, F, lang, ta_photos))
        write(lang, "dictionary/", dictionary_page(D, lang))
        write(lang, "search/", search_page(D, lang))
        write(lang, "signs/", signs_page(D, lang))
        write(lang, "literature/", literature_page(D, lang))
        write(lang, "sources/", sources_page(D, lang, ta_photos, ext_map))
        write(lang, "about/", about_page(D, lang, missing_html))
        # redirect stubs for every URL of the previous schemes (links may have been shared)
        for old, new in (old_urls(D, linked_tb, linked_ru) if lang != "tr" else []):   # Turkish pages are new: no old URLs
            write(lang, old, redirect_page("../" * old.count("/") + new, keep_hash=old == "search.html"))
        dump_json(DIST / "idx" / f"search-{lang}.json", search_index(D, lang))
        dump_json(DIST / "idx" / f"map-{lang}.json", map_data(D, lang))
        print(f"{lang} pages written ({time.time() - t0:.1f}s)")
    man = []
    for o in objects.values():
        for tab, gal in o["galleries"].items():
            for g in gal:
                man.append({"oid": o["oid"], "tab": tab, "bitig_path": g["key"], "site_file": (g.get("img") or {}).get("full"),
                            "raw_path": (g.get("file") or {}).get("raw_path"), "provenance": (g.get("file") or {}).get("provenance"),
                            "licence": (g.get("file") or {}).get("licence") or D.sources["bitig"]["licence"], "captions": g["captions"],
                            "referenced_by": g["pages"][:3]})
    for wid, items in ta_photos.items():
        for it in items:
            man.append({"catalogue_work": wid, "site_file": it["full"], "raw_path": it["raw_path"], "pdf_page_index": it["pdf_page_index"],
                        "xref": it["xref"], "licence": D.sources["turkicacademy"]["licence"]})
    for wid, items in RU_PHOTOS.items():
        for it in items:
            man.append({"runiform_work": wid, "site_file": it["full"], "raw_path": it["raw_path"], "source_file": it["file_page"],
                        "original_url": it["original_url"], "sha256": it["sha256"], "credit": it["credit"], "licence": RU_LIC})
    dump_json(DIST / "idx" / "images.json", man)
    dump_json(DIST / "idx" / "finds.json", [{"fid": F["fid"], "siglum": F["siglum"], "name": F["name"]["en"], "region": F["region"],
                                             "href": F["href"], "lon": round(F["loc"]["lon"], 4), "lat": round(F["loc"]["lat"], 4),
                                             "coord_level": F["loc"]["level"], "coord_via": F["loc"].get("via"), "lines": F["nlines"],
                                             "lead": (F["lead"] or {}).get("full"), "sources": F["src"], "status": F.get("status"),
                                             "register": [r["find_id"] for r in F.get("regs") or []]} for F in D.F])
    write_root_pages(D)
    # the server denies URLs containing /data, /bin, /inc, /tools … anywhere: no generated path may match
    bad = [q for q in (str(x.relative_to(DIST)) for x in DIST.rglob("*")) if NGINX_DENY.search("/kam/" + q)]
    if bad:
        raise SystemExit(f"paths blocked by the server's deny rule: {bad[:10]}")
    cut = [str(x.relative_to(DIST)) for x in DIST.rglob("*") if x.is_file() and x.stat().st_size == TRUNC_SIZE]
    if cut:          # 1,048,576 bytes exactly = a file cut off by the 2020 mirror
        raise SystemExit(f"files of exactly 1,048,576 bytes (truncated by the mirror) in dist: {cut[:10]}")
    save_asset_hashes()
    print(f"done in {time.time() - t0:.1f}s → {DIST}")


if __name__ == "__main__":
    main()
