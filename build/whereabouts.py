"""Sources that disagree about where an object is (sources/whereabouts.json).

Nothing on the page is rewritten. Next to each statement the sources disagree on, a small "≠" button opens one popup
per page: the dated statements, newest first, each with its source and a link. Belgü does not decide between them.
RSSDA 3D models matched with confidence "strong" also become a "3D" link (top strip, a text-only tile in Images,
a row in Sources); models are linked, never copied. A "probable" match stays inside the popup.
Study and mockups: corpus/research/rssda_3d_2026-12/CONTRADICTIONS.md.
"""
import html
import json
from pathlib import Path

FILE = Path(__file__).resolve().parent / "sources" / "whereabouts.json"
REL = "site/build/sources/whereabouts.json"
esc = html.escape
BITIG_LANG = {"en": "e", "tr": "e", "kk": "k", "ru": "r"}

T = {
    "title": {"en": "Sources differ", "tr": "Kaynaklar farklı", "kk": "Дереккөздер әртүрлі", "ru": "Источники расходятся"},
    "foot": {"en": "Newest first. Belgü does not decide between its sources.",
             "tr": "En yeniden en eskiye. Belgü kaynakları arasında seçim yapmaz.",
             "kk": "Ең жаңасынан бастап. Belgü дереккөздер арасынан таңдамайды.",
             "ru": "От новых к старым. Belgü не выбирает между источниками."},
    "btn": {"en": "Sources differ here: show them", "tr": "Kaynaklar burada farklı: göster",
            "kk": "Мұнда дереккөздер әртүрлі: көрсету", "ru": "Здесь источники расходятся: показать"},
    "close": {"en": "Close", "tr": "Kapat", "kk": "Жабу", "ru": "Закрыть"},
    "lost": {"en": "lost", "tr": "kayıp", "kk": "жоғалған", "ru": "утрачен"},
    "not_located": {"en": "not found in the museum", "tr": "müzede bulunamamış", "kk": "музейден табылмаған", "ru": "в музее не обнаружен"},
    "documented": {"en": "3D model made at {place}", "tr": "3B modeli yapılmış: {place}", "kk": "3D үлгісі жасалған: {place}", "ru": "3D-модель снята: {place}"},
    "exhibition": {"en": "exhibition hall", "tr": "sergi salonu", "kk": "көрме залы", "ru": "экспозиция"},
    "inv": {"en": "inv.", "tr": "env.", "kk": "инв.", "ru": "инв."},
    "after": {"en": "after {c}", "tr": "{c} kaynağına göre", "kk": "{c} бойынша", "ru": "по {c}"},
    "m_strong": {"en": "matched to this find by Belgü", "tr": "bu buluntuyla Belgü eşleştirdi", "kk": "Belgü сәйкестендірген", "ru": "сопоставлено Belgü"},
    "m_probable": {"en": "probably this object (matched by Belgü, not confirmed)", "tr": "muhtemelen bu eser (Belgü eşleştirmesi, doğrulanmadı)",
                   "kk": "сірә, осы ескерткіш (Belgü сәйкестендірген, расталмаған)", "ru": "вероятно, этот памятник (сопоставлено Belgü, не подтверждено)"},
    "y_copy_date": {"en": "undated; bitig.kz as copied in 2020", "tr": "tarihsiz; bitig.kz'nin 2020 kopyası", "kk": "күні жоқ; bitig.kz 2020 жылғы көшірмесі", "ru": "без даты; bitig.kz в копии 2020 г."},
    "y_publication": {"en": "year of publication", "tr": "yayın yılı", "kk": "жарияланған жылы", "ru": "год публикации"},
    "y_capture": {"en": "year of capture", "tr": "çekim yılı", "kk": "түсірілген жылы", "ru": "год съёмки"},
    "y_observation": {"en": "year(s) the source reports", "tr": "kaynağın bildirdiği yıl(lar)", "kk": "дереккөз көрсеткен жыл(дар)", "ru": "год(ы) по данным источника"},
    "3d_h": {"en": "3D model", "tr": "3B model", "kk": "3D үлгі", "ru": "3D-модель"},
    "3d_open": {"en": "opens on rssda.su", "tr": "rssda.su'da açılır", "kk": "rssda.su сайтында ашылады", "ru": "открывается на rssda.su"},
    "3d_credit": {"en": "{museum}, storage {y}; RSSDA, modelling 2026", "tr": "{museum}, depolama {y}; RSSDA, modelleme 2026",
                  "kk": "{museum}, сақтау {y}; RSSDA, модельдеу 2026", "ru": "{museum}, хранение, {y}; RSSDA, моделирование, 2026"},
    "3d_match": {"en": "matched to this find by Belgü (find place, finder, year)", "tr": "bu buluntuyla Belgü eşleştirdi (buluntu yeri, bulan, yıl)",
                 "kk": "Belgü сәйкестендірген (табылған жері, тапқан адам, жылы)", "ru": "сопоставлено Belgü (место находки, кто нашёл, год)"},
}
CITES = {"vasilyev1983": {"en": "Vasilyev 1983", "tr": "Vasilyev 1983", "kk": "Васильев 1983", "ru": "Васильеву 1983"}}

DATA = {"places": {}, "finds": {}}


def t(k, lang, **kw):
    s = T[k][lang]
    return s.format(**kw) if kw else s


def year_key(c):
    a = c["as_of"]
    return (a.get("to") or a.get("from") or 0, a.get("from") or 0)


def year_txt(c):
    a = c["as_of"]
    f, to = a.get("from"), a.get("to")
    if a["basis"] == "copy_date":
        return f"≤{to}"
    if f and to and f != to:
        return f"{f}–{str(to)[-2:]}"
    return str(to or f)


def place_txt(c, lang):
    s = DATA["places"][c["place"]][f"{lang}_short"]
    if c.get("detail"):
        s += ", " + t(c["detail"], lang)
    if c.get("inv"):
        s += f", {t('inv', lang)} {c['inv']}"
    return s


def _strong_3d(F):
    return [c for c in F.get("wb") or [] if c["source"]["src"] == "RSSDA" and (c.get("match") or {}).get("confidence") == "strong"]


def attach(Fs):
    """Give each listed find its claims (F["wb"]) and a 3D link per strong RSSDA match. Returns (finds, 3D links)."""
    global DATA
    DATA = json.loads(FILE.read_text(encoding="utf-8"))
    by = {F["href"]: F for F in Fs}
    n = n3 = 0
    for key, rec in DATA["finds"].items():
        F = by.get(f"f/{key}/")
        if not F:
            print(f"whereabouts: no find page f/{key}/")
            continue
        F["wb"] = sorted(rec["claims"], key=year_key, reverse=True)
        n += 1
        for c in _strong_3d(F):
            s = c["source"]
            museum = DATA["places"][c["place"]]["en"]
            F.setdefault("ext", []).append({
                "src": "3D", "id": s["model"], "text": f"RSSDA {s['model']}", "url": s["url"], "file": REL,
                "label": f"3D model {s['model']} (RSSDA): © {museum}, storage {c['as_of']['from']}; © RSSDA, modelling 2026",
                "rights": "linked, not copied (no licence stated)"})
            n3 += 1
    return n, n3


def btn(F, lang):
    if not F.get("wb"):
        return ""
    return (f'<button type="button" class="wb-btn" popovertarget="wb-pop" title="{esc(t("btn", lang))}" '
            f'aria-label="{esc(t("btn", lang))}">≠</button>')


def _src(c, lang):
    s = c["source"]
    if s["src"] == "TA":
        a = f'<a href="{esc(s["url"])}" target="_blank" rel="noopener" title="{esc(s["record"])}">TA, {esc(s["page"])} ↗</a>'
    elif s["src"] == "BITIG":
        url = f'https://bitig.kz/?lang={BITIG_LANG[lang]}&mod=1&tid=2&oid={s["oid"]}'
        a = f'<a href="{esc(url)}" target="_blank" rel="noopener" title="{esc(s["record"])} · 2020 copy">bitig.kz ↗</a>'
    else:
        a = f'<a href="{esc(s["url"])}" target="_blank" rel="noopener" title="{esc(s["record"])}">RSSDA {esc(s["model"])} ↗</a>'
    if c.get("cites"):
        a += f', {esc(t("after", lang, c=CITES[c["cites"]][lang]))}'
    return a


def _line(c, lang):
    if c["kind"] == "held":
        what = esc(place_txt(c, lang))
    elif c.get("place") and "{place}" in T[c["kind"]][lang]:
        what = t(c["kind"], lang, place=esc(place_txt(c, lang)))
    else:
        what = esc(t(c["kind"], lang))
    q = c["quote"]
    ql = lang if lang in q else ("en" if "en" in q and lang == "tr" else next(iter(q)))
    m = c.get("match")
    tag = f'<span class="wbp-m">{esc(t("m_" + m["confidence"], lang))}</span>' if m else ""
    return (f'<li><span class="wbp-y" title="{esc(t("y_" + c["as_of"]["basis"], lang))}">{esc(year_txt(c))}</span>'
            f'<span class="wbp-w"><span title="{esc(q[ql])}">{what}</span> <span class="wbp-s">— {_src(c, lang)}</span>{tag}</span></li>')


def popup(F, lang):
    """The page's one popup (HTML popover). Moves are history, not whereabouts, so they are left out."""
    if not F.get("wb"):
        return ""
    cs = [c for c in F["wb"] if c["kind"] != "moved"]
    return (f'<div id="wb-pop" class="wbp" popover><div class="wbp-h"><b>{esc(t("title", lang))}</b>'
            f'<button type="button" class="wbp-x" popovertarget="wb-pop" popovertargetaction="hide" aria-label="{esc(t("close", lang))}">×</button></div>'
            f'<ol>' + "".join(_line(c, lang) for c in cs) + f'</ol><p class="wbp-f">{esc(t("foot", lang))}</p></div>')


def mark_desc(h, F, lang):
    """A button after each bitig paragraph that holds a claim (loss, search, holding); bitig's text is unchanged."""
    if not F.get("wb"):
        return h
    for c in F["wb"]:
        if c["source"]["src"] != "BITIG" or c["kind"] == "moved":
            continue
        q = c["quote"].get(lang) or c["quote"].get("en")
        frag = esc(q.rstrip(".").split(". ")[0][:40], quote=False)
        i = h.find(frag)
        if i >= 0:
            j = h.find("</p>", i)
            if j > 0:
                h = h[:j] + btn(F, lang) + h[j:]
    return h


def mark_row(h, F, lang, label):
    """A button at the end of the data-sheet row whose label is `label` (TA's present location)."""
    if not F.get("wb"):
        return h
    k = h.find(f'<th scope="row">{esc(label)}</th>')
    if k < 0:
        return h
    j = h.find("</td></tr>", k)
    return h[:j] + btn(F, lang) + h[j:] if j > 0 else h


def tile(F, lang):
    """Text-only 3D tiles (no thumbnail: RSSDA states no licence), first in Images."""
    out = []
    for c in _strong_3d(F):
        s = c["source"]
        credit = t("3d_credit", lang, museum=DATA["places"][c["place"]][f"{lang}_short"], y=c["as_of"]["from"])
        title = f'RSSDA {s["model"]} · {credit} · {t("3d_match", lang)}'
        out.append(f'<li><a class="tile t3d" href="{esc(s["url"])}" target="_blank" rel="noopener" title="{esc(title)}">'
                   f'<span class="t3d__i">3D</span><span class="t3d__t">RSSDA {esc(s["model"])} ↗</span>'
                   f'<span class="t3d__o">{esc(t("3d_open", lang))}</span></a>'
                   f'<span class="tile__cap t3d__c">© {esc(credit)}</span></li>')
    if not out:
        return ""
    return f'<div class="cg"><p class="cg__h">{esc(t("3d_h", lang))} <span class="m n">{len(out)}</span></p><ul class="gal gal--c">{"".join(out)}</ul></div>'


def missing_lines(Fs):
    """MISSING.md section (also shown on the About page)."""
    rows = []
    for F in Fs:
        if not F.get("wb"):
            continue
        parts = []
        for c in F["wb"]:
            if c["kind"] == "moved":
                continue
            s = c["source"]
            who = {"TA": "Turkic Academy catalogue", "BITIG": "bitig.kz", "RSSDA": f"RSSDA 3D model {s.get('model', '')}"}[s["src"]]
            if c.get("cites"):
                who += f" after {CITES[c['cites']]['en']}"
            what = {"held": "held at {}", "lost": "lost", "not_located": "not found in the museum",
                    "documented": "3D model made at {}"}[c["kind"]]
            what = what.format(place_txt(c, "en")) if "{}" in what else what
            m = (c.get("match") or {}).get("confidence")
            parts.append(f"{year_txt(c)} {what} ({who}{'; probable match' if m == 'probable' else ''})")
        rows.append(f"- {F['siglum']} {F['name']['en']}: " + "; ".join(parts) + ".")
    if not rows:
        return []
    return ["", "## Whereabouts: sources differ",
            f"- {len(rows)} finds whose sources disagree on where the object is. Their pages show the dated statements behind a ≠ button; "
            f"Belgü does not decide between them (`{REL}`).", *rows]
