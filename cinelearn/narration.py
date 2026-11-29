"""Narration normaliser: symbols the voice would read badly become words.

Used by the spec validator and by CineScene.step, so every scene speaks normalised text.
"""
import re

# Multi-character operators first; + - * / only when written with spaces around them.
SPOKEN = [
    (r"\s*<=\s*", " is at most "), (r"\s*>=\s*", " is at least "), (r"\s*!=\s*", " is not equal to "),
    (r"\s*==\s*", " equals "), (r"\s*//\s*", " divided by "), (r"\s*->\s*", " becomes "),
    (r"\s*\*\*\s*", " to the power of "), (r"\s*=\s*", " equals "), (r"\s*<\s*", " is less than "),
    (r"\s*>\s*", " is greater than "), (r"\s+\+\s+", " plus "), (r"\s+-\s+", " minus "),
    (r"\s+\*\s+", " times "), (r"\s+/\s+", " divided by "),
]


def normalize_narration(text: str) -> str:
    for pat, words in SPOKEN:
        text = re.sub(pat, words, text)
    return re.sub(r"\s{2,}", " ", text).strip()


# ---- speech form (voice only; subtitles keep the written math) ------------------------------------
# The voice engine reads symbols literally: "2*0+1" -> "two asterisk zero plus one", "(1-1)/2" ->
# "one dash one slash two", "i-1" -> "i one" (the minus is lost), "O(n^2)" -> "O n two".


def _big_o(m):
    return "big O of " + m.group(1)


def speakable(text: str) -> str:
    """Rewrite math in a narration sentence the way a teacher says it."""
    s = text.replace("∞", " infinity ").replace("←", " becomes ")
    s = re.sub(r"\binf\b", "infinity", s)
    s = s.replace("!=", " is not equal to ").replace("==", " equals ")
    s = s.replace("≤", " less than or equal to ").replace("≥", " greater than or equal to ")
    s = re.sub(r"\blog_?2\s*\(([^()]+)\)", r"log base 2 of \1", s)
    s = re.sub(r"\blog\s*\(([^()]+)\)", r"log of \1", s)
    s = re.sub(r"\b(floor|ceil|max|min)\s*\(", r"\1 of (", s)
    s = re.sub(r"\bO\(([^()]*(?:\([^()]*\)[^()]*)*)\)", _big_o, s)
    s = re.sub(r"(\w)\s*\^\s*2\b", r"\1 squared", s)
    s = re.sub(r"(\w)\s*\^\s*3\b", r"\1 cubed", s)
    s = re.sub(r"(\w)\s*\^\s*(\w+)", r"\1 to the power \2", s)
    s = re.sub(r"\s*\*\s*", " times ", s)
    # a number, a single letter or ")" on the left: "(1-1)/2", "n/2"; "and/or" stays
    s = re.sub(r"(\d|\b[a-zA-Z]|\))\s*/\s*(?=\d|\(|\b[a-zA-Z]\b)", r"\1 divided by ", s)
    # minus: a single letter on one side (i-1, n-k, 2-i), a number pair inside brackets ((1-1)),
    # or spaced between numbers (5 - 3). "2-4" alone stays (often a range), "Min-Heap" stays.
    s = re.sub(r"\b([a-zA-Z])\s*-\s*(\d+|[a-zA-Z])\b", r"\1 minus \2", s)
    s = re.sub(r"\b(\d+)\s*-\s*([a-zA-Z])\b", r"\1 minus \2", s)
    s = re.sub(r"\((\d+)\s*-\s*(\d+)\)", r"(\1 minus \2)", s)
    s = re.sub(r"(\d)\s+-\s+(\d)", r"\1 minus \2", s)
    s = re.sub(r"\)\s*-\s*(?=\d|\()", ") minus ", s)
    s = re.sub(r"\b([a-zA-Z]|\d+)\(", r"\1 times (", s)                   # n(n-1) -> n times (n-1)
    s = re.sub(r"\(([^()]+)\)\s*divided by", r"\1, all divided by", s)    # (i-1)/2: say the grouping
    s = s.replace("(", " ").replace(")", " ")
    return re.sub(r"\s+", " ", s).strip()

