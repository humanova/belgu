"""Font-encoded runic (bitig.kz `turik.ttf` / Turkic Academy *TurikBitik*) -> Unicode Old Turkic.

The mapping is DERIVED (written to site/derived/runic_map.json); stored strings are never altered.

Evidence used for each key (all from the corpus):
  1. bitig.kz "Signs" page (mod=1&tid=20, one page per key `dt=<key>`): the sign table groups keys as
     back/front vowels and consonants, and each key page shows regional variant GIFs whose file
     names carry the sound value (e.g. dt=d -> orhon/orhon_de.gif = d²).
  2. Türk Bitig Yazıtları Kataloğu vol. I/1, PDF page index 20 ("Damga-Harflerinin Fonolojik-Morfolojik
     Yapısı"): the TurikBitik font uses the SAME key encoding; the table gives syllabic values.
  3. runiform (Uppsala) "Glyphs by phonemic value": phonemic values / transliteration conventions.
  4. Glyph shapes: turik.ttf glyphs rendered next to Noto Sans Old Turkic (U+10C00-10C48) and matched
     by eye (see site/derived/glyph_check.png, produced by `python site/build/runic.py --check`).

Encoding facts (checked on Kül Tegin E1 against its transcription):
  * the font draws left-to-right, so each `?text=` chunk is stored in VISUAL order: reversing a chunk
    gives logical (reading) order; chunks are in reading order (bitig.py joins them with " / ");
  * the font draws SPACE as the two-dot word divider; ':' is also the divider; '.' is a small dot used
    for damaged / illegible signs.
"""
from __future__ import annotations

import re
import sys
import unicodedata

if __package__ in (None, ""):
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from common import DERIVED, MIRROR_REL, dump_json  # noqa: E402

SIGNS_PAGE = "bitig.kz Signs page (?lang=e&mod=1&tid=20&dt=<key>), regional GIF file names"
CAT_TABLE = "Türk Bitig Yazıtları Kataloğu I/1, PDF page index 20 (sign table, TurikBitik font)"
RUNIFORM = "runiform: wiki/Glyphs_by_phonemic_value"

# key: (codepoint, bitig sound label from GIF names, catalogue value, runiform phonemic value, confidence, note)
# confidence: "high" = shape matches and all sources agree on value;
#             "shape" = shape matches exactly, sources disagree on the sound value (code point still certain by shape);
#             "low"  = uncertain.
TABLE = {
    "a": (0x10C00, "a/e (orhon_ae)", "a, e", "a, ä (A00)", "high", ""),
    "i": (0x10C03, "ï/i (orhon_i)", "ï, i, e", "ï, i (I00)", "high", ""),
    "U": (0x10C06, "o/u (orhon_ou)", "o / u", "o, u (O01 W)", "high", ""),
    "u": (0x10C07, "ö/ü (orhon_uo)", "ö / ü", "ö, ü (OE02 Ẅ)", "high", ""),
    "B": (0x10C09, "b¹ (orhon_ba)", "B, ba / ab", "b (B)", "high", ""),
    "b": (0x10C0B, "b² (orhon_be)", "B, be / eb", "b (b)", "high", ""),
    "G": (0x10C0D, "γ (orhon_ga)", "γ, γa / aγ", "ɣ (G)", "high", ""),
    "g": (0x10C0F, "g² (orhon_ge)", "G, ge / eg", "g (g)", "high", ""),
    "D": (0x10C11, "d¹ (orhon_da)", "D, da / ad", "d (D)", "high", ""),
    "d": (0x10C13, "d² (orhon_de)", "D, de / ed", "d (d)", "high", ""),
    "z": (0x10C14, "z (orhon_z)", "Z, za / az", "z (z)", "high", ""),
    "J": (0x10C16, "j¹ (orhon_ja)", "Y, ya / ay", "y (Y)", "high", ""),
    "j": (0x10C18, "j² (orhon_je)", "J, je / ej", "y (y)", "high", ""),
    "K": (0x10C1A, "k² (orhon_ke0)", "K, ke / ek", "k (k)", "high", ""),
    "q": (0x10C1C, "k² variant (orhon_ke1)", "kö / kü", "k (ẅk)", "high", ""),
    "X": (0x10C1D, "k² variant (orhon_ke2)", "ök / ük", "k (ẅk)", "high",
          "shape is the Unicode YENISEI OEK glyph; value ök/ük agrees"),
    "L": (0x10C1E, "l¹ (orhon_la)", "L, la / al", "l (L)", "high", ""),
    "l": (0x10C20, "l² (orhon_le)", "L, le / el", "l (l)", "high", ""),
    "w": (0x10C21, "lt (orhon_lt)", "aLT", "—", "high", ""),
    "m": (0x10C22, "m (orhon_m)", "M, ma / am", "m (m)", "high", ""),
    "N": (0x10C23, "n¹ (orhon_na)", "N, na / an", "n (N)", "high", ""),
    "n": (0x10C24, "n² (orhon_ne)", "N, ne / en", "n (n)", "high", ""),
    "O": (0x10C26, "nt (orhon_nt)", "aNTa", "nd (ND00)", "high", ""),
    "W": (0x10C28, "nč (orhon_nc)", "aNČa", "nǰ (NJ)", "high", ""),
    "F": (0x10C2A, "ñ (orhon_gn)", "ńï / ŋi", "—", "high", ""),
    "y": (0x10C2D, "ŋ (orhon_ng)", "ŋ, aŋ", "ŋ (ŋ)", "high", ""),
    "p": (0x10C2F, "p (orhon_p)", "P, pa / ap", "p (p)", "high", ""),
    "C": (0x10C32, "č (orhon_ch)", "Č, ča / ač", "č (č)", "high", ""),
    "Q": (0x10C34, "q (orhon_qa0)", "Q, qa / aq", "q (K)", "high", ""),
    "k": (0x10C36, "q variant (orhon_qa1)", "qo / qu", "q (wK)", "shape",
          "glyph ◁ = Unicode ORKHON IQ (ïq); catalogue places it under qo/qu"),
    "x": (0x10C38, "q variant (orhon_qa2)", "oq / uq", "q (wK)", "high", "checked: Kül Tegin E1 qïlïntuqda"),
    "R": (0x10C3A, "r¹ (orhon_ra)", "R, ra / ar", "r (R)", "high", ""),
    "r": (0x10C3C, "r² (orhon_re)", "R, re / er", "r (r)", "high", ""),
    "S": (0x10C3D, "s¹ (orhon_sa0)", "S, sa / as", "s (s)", "high", ""),
    "s": (0x10C3E, "s² (orhon_se)", "S, se / es", "s, š (š)", "high", ""),
    "c": (0x10C3F, "s¹ variant (orhon_sa1)", "eč / ič", "—", "shape",
          "glyph □ = Unicode ORKHON ASH (aš); bitig labels it s, the catalogue eč/ič"),
    "Y": (0x10C41, "š (orhon_sh)", "Š, ša / aš", "š (š)", "high", ""),
    "T": (0x10C43, "t¹ (orhon_ta)", "T, ta / at", "t (Ṭ)", "high", ""),
    "t": (0x10C45, "t² (orhon_te)", "T, te / et", "t (t)", "high", ""),
    "V": (0x10C48, "baš (orhon_bs)", "Bš, baš", "baš (bš)", "high", ""),
}
# separators / marks (not letters)
MARKS = {
    " ": (":", "word divider (the font draws a space as two dots)", "high"),
    ":": (":", "word divider (Signs page: 'Қос нүкте')", "high"),
    ".": ("·", "small dot marking a damaged / illegible sign (font glyph is a low dot; e.g. Kül Tegin line 66 b/eŋgü); "
          "shown as U+00B7, a mark rather than a letter", "medium"),
}
JOIN = " / "          # bitig.py joins the line's image chunks with this
UNCERTAIN = {k for k, v in TABLE.items() if v[4] != "high"} | {k for k, v in MARKS.items() if v[2] == "low"}


def convert(s: str | None):
    """Return (unicode_logical, status, unmapped_chars, words) for a stored bitig/TurikBitik string.

    status: 'unicode' (all keys high-confidence), 'uncertain' (some 'shape'/'low' keys), 'unmapped'
    (chars outside the font).  `words` = list of runic words in logical order (for word alignment).
    """
    if not s:
        return "", "empty", [], []
    out_chunks, bad, unsure = [], set(), False
    for chunk in s.split(JOIN):
        chars = []
        for ch in reversed(chunk):
            if ch in TABLE:
                chars.append(chr(TABLE[ch][0]))
                unsure |= ch in UNCERTAIN
            elif ch in MARKS:
                chars.append(MARKS[ch][0])
                unsure |= ch in UNCERTAIN
            else:
                bad.add(ch)
                chars.append(ch)
        out_chunks.append("".join(chars))
    # chunks are line-breaks of the rendered image and can split a word, so they join without a divider
    u = re.sub(r":{2,}", ":", "".join(out_chunks)).strip(":")
    words = [w for w in u.split(":") if w]
    status = "unmapped" if bad else ("uncertain" if unsure else "unicode")
    return u, status, sorted(bad), words


def mapping_document() -> dict:
    keys = []
    for k, (cp, bitig, cat, runi, conf, note) in TABLE.items():
        keys.append({"key": k, "codepoint": f"U+{cp:05X}", "char": chr(cp), "unicode_name": unicodedata.name(chr(cp)),
                     "bitig_signs_page": bitig, "catalogue_table": cat, "runiform": runi, "confidence": conf, "note": note,
                     "evidence": {"bitig": f"{MIRROR_REL}/ (Signs page dt={k})", "catalogue": CAT_TABLE, "runiform": RUNIFORM}})
    return {
        "about": ("Derived mapping from the bitig.kz runic font (turik.ttf; same key encoding as the Turkic Academy "
                  "TurikBitik font) to Unicode Old Turkic. Stored corpus strings are not altered; this file is used only to "
                  "display Unicode. Chunks are stored in visual (left-to-right) order and must be reversed."),
        "sources": [SIGNS_PAGE, CAT_TABLE, RUNIFORM, "glyph shape comparison with Noto Sans Old Turkic (OFL)"],
        "rules": {"chunk_join": JOIN, "reverse_each_chunk": True,
                  "marks": {k: {"to": v[0], "meaning": v[1], "confidence": v[2]} for k, v in MARKS.items()}},
        "keys": keys,
    }


def write_mapping():
    dump_json(DERIVED / "runic_map.json", mapping_document(), indent=1)


def check_png(path):
    """Render key glyphs (bitig font) next to the mapped Unicode glyph (Noto) for visual checking."""
    import pymupdf
    from common import MIRROR
    tk = str(MIRROR / "fonts" / "turik.ttf")
    noto = "/System/Library/Fonts/Supplemental/NotoSansOldTurkic-Regular.ttf"
    doc = pymupdf.open()
    items = list(TABLE.items())
    page = doc.new_page(width=900, height=40 + ((len(items) + 5) // 6) * 64)
    for i, (k, v) in enumerate(items):
        x, y = 20 + (i % 6) * 145, 46 + (i // 6) * 64
        page.insert_text((x, y), k, fontname="tk", fontfile=tk, fontsize=30)
        page.insert_text((x + 34, y), chr(v[0]), fontname="nt", fontfile=noto, fontsize=30)
        page.insert_text((x + 70, y - 12), f"'{k}' {v[0]:X}", fontsize=8)
        page.insert_text((x + 70, y), v[4], fontsize=8, color=(0.7, 0, 0) if v[4] != "high" else (0, 0, 0))
    page.get_pixmap(dpi=110).save(path)


if __name__ == "__main__":
    write_mapping()
    if "--check" in sys.argv:
        check_png(str(DERIVED / "glyph_check.png"))
    print(convert("LGU isiK aRniK aDxOLiQ rj zGJ aRS iryt KuKazu"))
