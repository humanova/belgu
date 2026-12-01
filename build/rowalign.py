"""Align the lines of several editions of one inscription into reader rows by what they say, not by their numbers.

Editions number and divide lines differently (Uppsala may print bitig.kz lines 1-2 as its line 1; the catalogue may
swap two lines or leave some out), so joining rows by line number puts different passages side by side. Each further
edition is aligned to the rows built so far with a monotone one-to-one alignment (Needleman-Wunsch) scored by how
alike the transcriptions are (consonant-skeleton bigrams, so vowel and spelling conventions matter little); the same
line number adds a bonus, so that differing readings of one line (several scholars) and lines without a transcription
still meet. Lines that match no row get a row of their own, in their edition's order."""
import re
import unicodedata
from collections import Counter

_MAP = str.maketrans({"ɣ": "g", "γ": "g", "ŋ": "n", "ǰ": "c", "č": "c", "ç": "c", "š": "s", "ş": "s", "ï": "i", "ı": "i",
                      "q": "k", "ä": "e", "ö": "o", "ü": "u", "δ": "d", "ð": "d", "j": "y", "ʲ": "", "ʼ": "",
                      # Cyrillic look-alikes that occur in bitig.kz transcriptions
                      "а": "a", "е": "e", "і": "i", "о": "o", "с": "c", "р": "p", "х": "x", "у": "y", "к": "k", "т": "t",
                      "м": "m", "н": "n", "в": "b"})
_VOW = set("aeiouy")

# score of a match: similarity above this counts for, below it against
THRESH = 0.45
# same line number (and block): enough to pair two unlike readings of one line, not to outweigh a clear content match
KEY_BONUS = 0.35


def skeleton(tc):
    s = unicodedata.normalize("NFKD", (tc or "").lower().translate(_MAP))
    s = "".join(c for c in s if not unicodedata.combining(c)).translate(_MAP)
    s = re.sub(r"\[\d+\]", "", s)
    return "".join(c for c in s if "a" <= c <= "z" and c not in _VOW)


def _bigrams(sk):
    return Counter(sk[i:i + 2] for i in range(len(sk) - 1))


def similarity(a, b):
    """Dice overlap of consonant bigrams, or None when either side has too little transcription to judge."""
    if len(a) < 2 or len(b) < 2:
        return None
    A, B = _bigrams(a), _bigrams(b)
    return 2 * sum((A & B).values()) / (sum(A.values()) + sum(B.values()))


def align(rows, lines):
    """rows: [(key, [skeleton, …])] in order; lines: [(key, skeleton)] of one edition, in its order.
    Returns a merge sequence of ("m", row_index, line_index) / ("r", row_index, None) / ("l", None, line_index)."""
    n, m = len(rows), len(lines)

    def score(j, i):
        rk, rsk = rows[j]
        lk, lsk = lines[i]
        sims = [s for s in (similarity(x, lsk) for x in rsk) if s is not None]
        sc = (max(sims) - THRESH) if sims else -0.05
        # the same number pairs unlike readings of a short line, not two long lines that share almost nothing (the
        # editions order their lines differently there)
        unlike_long = sims and max(sims) < 0.2 and len(lsk) >= 20 and any(len(x) >= 20 for x in rsk)
        if rk == lk and not unlike_long:
            sc += KEY_BONUS
        return sc

    NEG = float("-inf")
    dp = [[0.0] * (m + 1) for _ in range(n + 1)]
    bk = [[None] * (m + 1) for _ in range(n + 1)]
    for j in range(n + 1):
        for i in range(m + 1):
            if j == 0 and i == 0:
                continue
            best, op = NEG, None
            if j > 0 and dp[j - 1][i] > best:
                best, op = dp[j - 1][i], "r"
            if i > 0 and dp[j][i - 1] > best:
                best, op = dp[j][i - 1], "l"
            if j > 0 and i > 0:
                sc = score(j - 1, i - 1)
                if sc > 0 and dp[j - 1][i - 1] + sc > best:
                    best, op = dp[j - 1][i - 1] + sc, "m"
            dp[j][i], bk[j][i] = best, op
    seq, j, i = [], n, m
    while j or i:
        op = bk[j][i]
        if op == "m":
            seq.append(("m", j - 1, i - 1))
            j, i = j - 1, i - 1
        elif op == "r":
            seq.append(("r", j - 1, None))
            j -= 1
        else:
            seq.append(("l", None, i - 1))
            i -= 1
    seq.reverse()
    # an unmatched line goes after the rows that come before its edition's previous match, not after every unmatched
    # row of the reference: keep "l" before the run of "r" that precedes the next match
    out, pend_r = [], []
    for op in seq:
        if op[0] == "r":
            pend_r.append(op)
        elif op[0] == "l":
            out.append(op)
        else:
            out += pend_r + [op]
            pend_r = []
    return out + pend_r
