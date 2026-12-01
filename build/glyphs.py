"""Runic signs of the Turkic Academy catalogue, sign by sign (derived data from kamcorpus/derived_runic.py).

Inputs (read-only):
- corpus.sqlite runic_unicode.extra: "tokens" (reading order: mapped sign / placeholder / divider / space / line number)
  and "as_printed.visual_rows" (rows as drawn, left to right: [family, codes]).
- corpus/derived/runic_glyphs/<family>/<code hex>.svg: one rendering per glyph used (the fonts themselves are never
  published: only these glyph pictures are copied, to img/glyphs/).
- corpus/derived/runic_font_map.json: per-glyph value, confidence, basis and evidence; sign_values per Unicode letter.

Every glyph gets a short stable class name (g0, g1, ...; sorted by glyph id) used both for the CSS mask that draws it
and for the per-sign info shown on hover / tap (idx/glyphs.json).
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from common import ROOT  # noqa: E402
GLYPH_DIR = ROOT / "corpus" / "derived" / "runic_glyphs"
FONT_MAP = ROOT / "corpus" / "derived" / "runic_font_map.json"
MAP_FAMILY = {"CGTimesCyr": "TuRun"}           # font_map family name -> glyph id family
SPACE_CODES = {0x20, 0xA0}

_REG: dict[str, str] = {}                       # glyph id -> class
_INFO: dict[str, dict] = {}                     # class -> info
_SIGN_VALUES: dict[str, str] = {}


def gid_parts(gid):
    fam, code = gid.split(":", 1)
    return fam, int(code, 16)


def svg_path(gid):
    fam, code = gid_parts(gid)
    return GLYPH_DIR / fam / f"{code:04X}.svg"


def load():
    """Registers every glyph that has a rendering, plus evidence. Idempotent."""
    if _REG:
        return
    fm = json.loads(FONT_MAP.read_text(encoding="utf-8")) if FONT_MAP.exists() else {}
    _SIGN_VALUES.update(fm.get("sign_values") or {})
    ev = {}
    for fam, d in (fm.get("fonts") or {}).items():
        for g in (d.get("glyphs") or {}).values():
            ev[g["glyph_id"]] = g
    gids = set()
    if GLYPH_DIR.exists():
        for p in GLYPH_DIR.glob("*/*.svg"):
            gids.add(f"{p.parent.name}:0x{int(p.stem, 16):X}")
    for i, gid in enumerate(sorted(gids, key=lambda g: (gid_parts(g)[0], gid_parts(g)[1]))):
        cls = f"g{i}"
        _REG[gid] = cls
        e = ev.get(gid) or {}
        _INFO[cls] = {"id": gid, "u": e.get("char"), "name": e.get("name"), "v": e.get("value"), "c": e.get("confidence"),
                      "b": e.get("basis"), "dec": e.get("decision"), "fit": e.get("transcription_fit"), "n": e.get("n")}


def cls_of(gid):
    return _REG.get(gid)


def sign_value(u):
    return _SIGN_VALUES.get(u)


def note_token(tok):
    """Fill per-glyph info from a token (TurikBitik glyphs have no font_map entry: value from sign_values)."""
    c = _REG.get(tok.get("g") or "")
    if not c:
        return
    inf = _INFO[c]
    if not inf.get("u") and tok.get("u"):
        inf["u"] = tok["u"]
    if not inf.get("v"):
        inf["v"] = tok.get("value") or (sign_value(tok["u"]) if tok.get("u") else None)
    if not inf.get("c"):
        inf["c"] = tok.get("conf")
    if not inf.get("b"):
        inf["b"] = tok.get("basis") or ("bitig key chart" if gid_parts(tok["g"])[0] == "TurikBitik" else None)
    if gid_parts(tok["g"])[0] == "TurikBitik" and not inf.get("dec"):
        inf["dec"] = "turik.ttf key → Unicode by shape (site/derived/runic_map.json)"


_NUM = re.compile(r"[MLCQHVZmlcqhvz]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_USE = re.compile(r'<use[^>]*transform="matrix\(([-\d.]+),0,0,([-\d.]+),([-\d.]+),([-\d.]+)\)"')


def _bbox(svg):
    """Bounding box of the glyph in the SVG's own coordinates (absolute path commands, one <use> with a matrix)."""
    m = _USE.search(svg)
    if not m:
        return None
    a, d, e, f = map(float, m.groups())
    xs, ys = [], []
    for path in re.findall(r'\sd="([^"]+)"', svg):
        cmd, buf = None, []
        for tk in _NUM.findall(path):
            if tk.isalpha():
                cmd, buf = tk.upper(), []
                continue
            buf.append(float(tk))
            if cmd == "H":
                xs.append(buf.pop())
            elif cmd == "V":
                ys.append(buf.pop())
            elif len(buf) == 2:
                xs.append(buf[0]); ys.append(buf[1]); buf = []
    if not xs or not ys:
        return None
    x0, x1 = sorted((a * min(xs) + e, a * max(xs) + e))
    y0, y1 = sorted((d * min(ys) + f, d * max(ys) + f))
    return x0, y0, x1, y1


_FAMILY_Y: dict[str, tuple] = {}


def prepared_svg(gid):
    """The glyph SVG cropped to its own width and to its family's common height (signs keep their relative size).
    Returns (svg text, width/height ratio)."""
    src = svg_path(gid).read_text(encoding="utf-8")
    fam = gid_parts(gid)[0]
    if fam not in _FAMILY_Y:
        ys = [b for b in (_bbox(p.read_text(encoding="utf-8")) for p in (GLYPH_DIR / fam).glob("*.svg")) if b]
        _FAMILY_Y[fam] = (min(b[1] for b in ys), max(b[3] for b in ys)) if ys else (0, 120)
    b = _bbox(src)
    if not b:
        return src, 0.6
    y0, y1 = _FAMILY_Y[fam]
    pad = (y1 - y0) * 0.06
    x0, x1 = b[0] - pad, b[2] + pad
    y0, y1 = y0 - pad, y1 + pad
    w, h = x1 - x0, y1 - y0
    out = re.sub(r'width="[^"]*" height="[^"]*" viewBox="[^"]*"', f'width="{w:.2f}" height="{h:.2f}" viewBox="{x0:.2f} {y0:.2f} {w:.2f} {h:.2f}"', src, count=1)
    return out, w / h


def info_json():
    return _INFO


def css(href_for, ratios):
    """CSS drawing each glyph as a mask (so it takes the text colour in both themes). href_for(gid) -> URL;
    ratios[gid] = width / height, exposed as --gw for layouts that follow each sign's own width."""
    rules = []
    for gid, c in _REG.items():
        u = href_for(gid)
        rules.append(f"i.{c}{{--gw:{ratios.get(gid, .6):.3f};-webkit-mask-image:url({u});mask-image:url({u})}}")
    return "\n".join(rules) + "\n"


def used_glyphs():
    return list(_REG)


# ------------------------------------------------------------------ html
def _esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


_PUA = re.compile("[-\U000f0000-\U0010ffff�]")


def printed_html(visual_rows, label="as printed"):
    """The line as printed: each glyph drawn from its SVG, rows left to right as on the page."""
    rows = []
    for row in visual_rows or []:
        parts = []
        for fam, codes in row:
            if fam == "text":
                parts.append(f'<span class="apt">{_esc(_PUA.sub("", codes))}</span>')
                continue
            for ch in codes:
                code = ord(ch)
                if code in SPACE_CODES:
                    parts.append('<span class="aps"> </span>')
                    continue
                gid = f"{fam}:0x{code:X}"
                c = _REG.get(gid)
                parts.append(f'<i class="{c}"></i>' if c else f'<i class="gx" title="{_esc(gid)}: no glyph rendering"></i>')
        rows.append(f'<span class="apr">{"".join(parts)}</span>')
    return f'<p class="ap" dir="ltr" aria-hidden="true" data-l="{_esc(label)}">{"".join(rows)}</p>' if rows else ""


def unicode_html(tokens, wmap=None):
    """Unicode Old Turkic in reading order; every sign carries its glyph class (hover / tap info); placeholders drawn
    from their glyph with a dotted outline; low confidence marked. wmap (one transcription word index per token, from
    wordalign) groups the signs of each word into a hoverable span."""
    out, ws = [], []
    for ti, tok in enumerate(tokens):
        ws.append(wmap[ti] if wmap else None)
        if "sp" in tok:
            out.append(" ")
            ws[-1] = None
            continue
        if "num" in tok:
            out.append("")
            continue
        g, u, conf = tok.get("g"), tok.get("u"), tok.get("conf")
        mark = " lo" if conf in ("low", "none") else " md" if conf == "medium" else ""
        if not g:
            out.append('<span class="sep">:</span>' if u == ":" else _esc(u or ""))
            continue
        c = _REG.get(g) or "gx"
        if u:
            out.append(f'<b class="{c}{mark}">{_esc(u)}</b>')
        else:
            out.append(f'<i class="{c} ph{mark}" role="img" aria-label="{_esc(tok.get("value") or "?")}"></i>')
    if wmap:
        grouped, cur, buf = [], None, []
        for part, w in zip(out, ws):
            if w != cur:
                if buf:
                    grouped.append(f'<span class="w" data-w="{cur}">{"".join(buf)}</span>' if cur is not None else "".join(buf))
                cur, buf = w, []
            buf.append(part)
        if buf:
            grouped.append(f'<span class="w" data-w="{cur}">{"".join(buf)}</span>' if cur is not None else "".join(buf))
        out = grouped
    return f'<p class="rune rune--tok" lang="otk" dir="rtl">{"".join(out)}</p>'


def inventory(lines):
    """[(glyph id, count, token)] over all lines with tokens, most frequent first."""
    cnt, first = Counter(), {}
    for ln in lines:
        for tok in ln.get("tok") or []:
            g = tok.get("g")
            if g:
                cnt[g] += 1
                first.setdefault(g, tok)
    return [(g, n, first[g]) for g, n in cnt.most_common()]
