"""Repetition across scenes, from the reports of one tagged run (no model calls).

Measured on what the viewer hears. Each narration sentence becomes a set of tokens (words of 3+
letters, minus common words, plus every number). A sentence REPEATS when an earlier scene has a
sentence with Jaccard similarity >= SIM to it. A passed scene RE-WALKS when it has at least 3
sentences and at least half of them repeat: the viewer hears the same steps again.

    python eval_runs/repeat_check.py results/<tag> [-v]
"""
import json
import os
import re
import sys

SIM = 0.3      # set by reading every narration of 4 runs: no false alarms, but it misses some repeats
STOP = set("""the and for with that this then now are its has have was were from into our not but all
one two three four five six seven eight nine ten each which when what where who will can
let see here there they them their again next first last new value values array list index""".split())


def tokens(sentence):
    """(words, data): content words, and the data the sentence names (numbers, short names like A or X)."""
    words = {w for w in re.findall(r"[a-z]{3,}", sentence.lower()) if w not in STOP}
    data = set(re.findall(r"\d+(?:\.\d+)?", sentence)) | set(re.findall(r"\b[A-Z][A-Z0-9]{0,2}\b", sentence))
    data -= {"A", "I", "O"} & set(re.findall(r"(?:^|[.!?]\s+)([AIO])\s", sentence))   # the words "A", "I"
    return words, data


def jaccard(a, b):
    return len(a & b) / len(a | b) if a | b else 1.0


def same_step(t, e):
    """The same words AND the same data: a sentence about other data (a new run) is not a repeat."""
    return jaccard(t[0], e[0]) >= SIM and jaccard(t[1], e[1]) >= 0.5


def topic_stats(rep, verbose=False):
    earlier, rewalks, ok = [], [], 0
    for name, s in rep["scenes"].items():
        if s["status"] == "failed":
            continue
        ok += 1
        sents = [tokens(x) for x in s.get("narration") or []]
        rep_n = sum(any(same_step(t, e) for e in earlier) for t in sents)
        if verbose:
            print(f"    {name}: {rep_n}/{len(sents)} sentences repeat")
        if len(sents) >= 3 and rep_n * 2 >= len(sents):
            rewalks.append(name)
        earlier += sents
    return ok, rewalks


def main(root, verbose=False):
    tot_ok = tot_scenes = tot_rw = 0
    for slug in sorted(os.listdir(root)):
        p = os.path.join(root, slug, "report.json")
        if not os.path.exists(p):
            continue
        rep = json.load(open(p, encoding="utf-8"))
        if "scenes" not in rep:
            print(f"{slug:<45} no plan")
            continue
        ok, rw = topic_stats(rep, verbose)
        n = len(rep["scenes"])
        tot_ok, tot_scenes, tot_rw = tot_ok + ok, tot_scenes + n, tot_rw + len(rw)
        print(f"{slug:<45} passed {ok}/{n}  re-walks {len(rw)} {rw}")
    print(f"TOTAL passed {tot_ok}/{tot_scenes}  re-walking scenes {tot_rw}")


if __name__ == "__main__":
    main(sys.argv[1], "-v" in sys.argv[2:])
