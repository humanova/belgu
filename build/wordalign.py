"""Word pairing between a runic line (Unicode Old Turkic) and its transcription, by sound.

Runic word dividers do not always match the transcription's words (several words between two dividers, damaged or
missing dividers, inscriptions written without dividers). Instead, every runic sign is aligned with the letters of the
transcription it can stand for (from its Unicode name: ORKHON AB -> b, ORKHON A -> a/e, ...), with unwritten vowels
skipped cheaply (Old Turkic spelling leaves most vowels implicit). The alignment gives each sign the transcription word
it belongs to; consecutive signs of one word become one hoverable unit.

align(runic, transcription) -> (sign_word, words) or None when the match is not clean:
  sign_word: per character of `runic`, the index of its transcription word (None for dividers / spaces / marks);
  words: the transcription split into tokens [(text, word index or None)], separators and notes kept, so it can be
  rendered with the same indices.
"""
from __future__ import annotations

import re
import unicodedata

# consonant letters in a sign's Unicode name -> the transcription letters it can stand for
_CONS = {"B": ["b"], "G": ["γ", "g"], "D": ["d"], "Z": ["z"], "Y": ["y"], "K": ["k"], "L": ["l"], "LT": ["lt", "ld"],
         "M": ["m"], "N": ["n"], "NT": ["nt", "nd"], "NC": ["nč", "nǰ"], "NY": ["ñ", "ny"], "NG": ["ŋ", "ng"],
         "P": ["p"], "C": ["č"], "Q": ["q"], "R": ["r"], "S": ["s", "š"], "SH": ["š"], "T": ["t"], "BASH": ["baš"]}
_VOW = {"A": ["a", "e"], "AE": ["a", "e"], "I": ["ï", "i", "e"], "O": ["o", "u"], "OE": ["ö", "ü"], "E": ["e", "a"]}
VOWELS = set("aeïiouöü")


def _real(ch):
    """Transcription strings a runic character can stand for ([] = not a letter)."""
    try:
        nm = unicodedata.name(ch)
    except ValueError:
        return []
    if not nm.startswith("OLD TURKIC LETTER "):
        return []
    base = re.sub(r"^OLD TURKIC LETTER (ORKHON|YENISEI) ", "", nm)
    if base in _VOW:
        return _VOW[base]
    if base == "BASH":
        return _CONS["BASH"]
    # drop the vowel letters of the name (AB, AEB, OEK, ENT, ESH ...), keep the consonant cluster
    cons = re.sub(r"^(AE|OE|A|E|I|O)", "", base)
    out = _CONS.get(cons)
    if out is None:
        out = []
        for c in cons:
            out += _CONS.get(c, [])
    real = list(out)
    # the q-signs with a vowel in the name (OQ, IQ) and k-signs (OEK) imply that vowel; ič / eč signs
    if base in ("OQ", "IQ", "OEK"):
        real += [v + r for r in out for v in ("o", "u", "ï", "i", "ö", "ü")] + [r + v for r in out for v in ("o", "u", "ï", "i", "ö", "ü")]
    if base in ("IC", "EC"):
        real += ["č", "ič", "eč", "s"]
    return real


_CACHE: dict[str, list] = {}
# sound alternations editors write differently from the sign (voicing, ñ/ŋ/n, s/š): matched at a small cost
_SOFT = {"t": ["d"], "d": ["t"], "k": ["g"], "g": ["k", "q"], "γ": ["q", "g", "k"], "q": ["γ", "k"], "s": ["š", "z"], "š": ["s", "č"],
         "b": ["p", "m"], "p": ["b"], "ñ": ["ŋ", "n", "y"], "ŋ": ["ñ", "n", "g"], "n": ["ñ", "ŋ"], "č": ["š", "s"], "z": ["s"],
         "y": ["ñ"], "nt": ["nd", "t"], "lt": ["ld", "l"], "nč": ["č", "nǰ"]}


def real(ch):
    """[(letters, cost)] a runic character can stand for: its own value(s) at 0, close alternations at 0.35."""
    if ch not in _CACHE:
        own = _real(ch)
        soft = [x for r in own for x in _SOFT.get(r, []) if x not in own]
        _CACHE[ch] = [(r, 0.0) for r in own] + [(r, 0.35) for r in dict.fromkeys(soft)]
    return _CACHE[ch]


# Cyrillic look-alikes that slipped into bitig's Latin transcriptions, and spelling variants
_FOLD = str.maketrans({"а": "a", "е": "e", "о": "o", "і": "i", "у": "y", "р": "r", "с": "s", "к": "k", "т": "t", "н": "n",
                       "м": "m", "х": "x", "в": "b", "ä": "e", "ı": "ï", "ğ": "γ", "ɣ": "γ", "ǰ": "č", "j": "y", "ş": "š",
                       "ç": "č", "ŋ": "ŋ", "ń": "ñ", "ȵ": "ñ", "ś": "s", "ẹ": "e", "é": "e", "ë": "e", "ā": "a", "ū": "u",
                       "ī": "i", "ō": "o", "w": "u", "ɨ": "ï", "ĭ": "i"})
_NOTE = re.compile(r"^\[\d+\]$|^/\?/$|^[\W\d_]+$")


def tokens(tc):
    """Transcription -> [(text, is_word)] keeping every character (separators, notes) so it can be rebuilt exactly."""
    out = []
    for m in re.finditer(r"[^\s:]+|[\s:]+", tc or ""):
        t = m.group(0)
        out.append((t, not t.strip(" :") == "" and not _NOTE.match(t)))
    return out


def letters(word):
    w = unicodedata.normalize("NFC", word.lower()).translate(_FOLD)
    w = re.sub(r"\[\d+\]|/\?/|[\[\]()<>{}⟨⟩'’‘ʼ`´.,;!?…·*+=_\-–—/\\|\d]", "", w)
    return [c for c in w if c.isalpha()]


def align(runic, tc, max_cost=0.42):
    toks = tokens(tc)
    T, W = [], []                      # transcription letters and their word index
    words = []
    j = 0
    for t, isw in toks:
        if isw:
            ls = letters(t)
            if ls:
                T += ls
                W += [j] * len(ls)
                words.append((t, j))
                j += 1
                continue
        words.append((t, None))
    # signs, and word dividers (which should fall on a word boundary of the transcription)
    R = [(i, ch, "DIV" if ch in ":⁚" else real(ch)) for i, ch in enumerate(runic or "") if ch in ":⁚" or real(ch)]
    while R and R[0][2] == "DIV":
        R.pop(0)
    while R and R[-1][2] == "DIV":
        R.pop()
    n_sig = sum(1 for x in R if x[2] != "DIV")
    if j < 2 or not n_sig or not T:
        return None
    n, m = len(R), len(T)
    INF = 1e9
    # dp[a][b]: cost of aligning R[:a] with T[:b]; back pointers
    dp = [[INF] * (m + 1) for _ in range(n + 1)]
    bk = [[None] * (m + 1) for _ in range(n + 1)]
    dp[0][0] = 0.0
    Ts = "".join(T)
    for a in range(n + 1):
        row, nrow = dp[a], dp[a + 1] if a < n else None
        for b in range(m + 1):
            c = row[b]
            if c >= INF:
                continue
            if b < m:                                     # transcription letter not written in runic
                cc = c + (0.25 if T[b] in VOWELS else 1.6)
                if cc < row[b + 1]:
                    row[b + 1] = cc
                    bk[a][b + 1] = ("t", 1)
            if a < n and R[a][2] == "DIV":                # a divider costs nothing on a word boundary, a little inside a word
                cc = c + (0.0 if b in (0, m) or W[b] != W[b - 1] else 0.45)
                if cc < nrow[b]:
                    nrow[b] = cc
                    bk[a + 1][b] = ("d", 0)
                continue
            if a < n:
                if c + 1.8 < nrow[b]:                     # runic sign with no letter (damage, misreading)
                    nrow[b] = c + 1.8
                    bk[a + 1][b] = ("r", 0)
                for r, rc in R[a][2]:                      # sign stands for these letters
                    k = len(r)
                    if Ts.startswith(r, b) and b + k <= m:
                        cc = c + rc + (0.0 if W[b] == W[b + k - 1] else 0.6)
                        if cc < nrow[b + k]:
                            nrow[b + k] = cc
                            bk[a + 1][b + k] = ("m", k)
    # the transcription may run on past the runic line (words carried over from the next line): whole trailing words
    # can stay unmatched at a small cost per letter, as long as most of the transcription is used
    ends = [b for b in range(m + 1) if b == m or W[b] != W[b - 1]]          # word starts (and the very end)
    best_b, cost = m, dp[n][m]
    for b in ends:
        if b >= 0.6 * m and dp[n][b] < INF:
            cc = dp[n][b] + 0.12 * (m - b)
            if cc < cost:
                best_b, cost = b, cc
    if cost >= INF:
        return None
    j_used = (W[best_b - 1] + 1) if best_b > 0 else 0
    # walk back: each matched sign gets the word of its letters
    sign_word = [None] * len(runic)
    a, b, matched = n, best_b, 0
    while a > 0 or b > 0:
        op, k = bk[a][b]
        if op == "t":
            b -= 1
        elif op in ("r", "d"):
            a -= 1
        else:
            a -= 1
            b -= k
            sign_word[R[a][0]] = W[b]
            matched += 1
    # unmatched signs take the word of their neighbour within the same divider group
    grp, g_ = {}, 0
    for i, _, rl in R:
        if rl == "DIV":
            g_ += 1
        else:
            grp[i] = g_
    idx = list(grp)
    for p, i in enumerate(idx):
        if sign_word[i] is None:
            prev = next((sign_word[idx[q]] for q in range(p - 1, -1, -1)
                         if grp[idx[q]] == grp[i] and sign_word[idx[q]] is not None), None)
            nxt = next((sign_word[idx[q]] for q in range(p + 1, len(idx))
                        if grp[idx[q]] == grp[i] and sign_word[idx[q]] is not None), None)
            sign_word[i] = prev if prev is not None else nxt
    consonants = sum(1 for x in T if x not in VOWELS)
    norm = cost / max(1, consonants)
    seen = {w for w in sign_word if w is not None}
    if norm > max_cost or matched < 0.8 * n_sig or len(seen) < 0.8 * j_used or j_used < 2:
        return None
    return sign_word, words
