"""Exercises every HashTableView op: chaining, open addressing, key|value maps. Render (server):
    CINELEARN_REPORT=<path> manim -ql --media_dir <dir> cinelearn/tests/scenes/test_hash_table_view.py TestHashChaining
    CINELEARN_REPORT=<path> manim -ql --media_dir <dir> cinelearn/tests/scenes/test_hash_table_view.py TestHashProbing
    CINELEARN_REPORT=<path> manim -ql --media_dir <dir> cinelearn/tests/scenes/test_hash_table_view.py TestHashMap
Test data only: the scene computes every bucket (key mod m, linear probing); the component never hashes.
"""
from cinelearn.lib import *

M = 7


class TestHashChaining(CineScene):
    """Separate chaining, m = 7, h = key mod 7. Stress case: a chain of 4 in bucket 1."""
    def construct(self):
        self.setup_scene(title="HashTableView test: chaining", layout_name="main_side")
        h = self.place(HashTableView(M, max_chain=4, label="chaining"), "main")
        v = self.place(VarPanel(["key", "h"]), "side")
        with self.step("Seven empty buckets. Each key goes to bucket key mod seven."):
            self.show(h, v)
        with self.step("Fifteen, twenty two, eight and twenty nine all land in bucket one, so its chain grows."):
            for key in (15, 22, 8, 29):
                self.beat(v.set("key", key), v.set("h", key % M), h.set_bucket_state(key % M, "active"),
                          h.insert(key, key % M))
            self.beat(h.set_bucket_state(1, "default"))
        with self.step("Three and ten both go to bucket three."):
            for key in (3, 10):
                self.beat(v.set("key", key), v.set("h", key % M), h.insert(key, key % M))
        with self.step("To find twenty two, walk the chain of bucket one and compare each key."):
            self.beat(v.set("key", 22), v.set("h", 1), h.set_bucket_state(1, "active"))
            self.beat(h.set_entry_state(15, "compare"))
            self.beat(h.set_entry_state(15, "default"), h.set_entry_state(22, "found"))
        with self.step("Deleting fifteen unlinks it, and the rest of the chain moves up."):
            self.beat(h.set_entry_state(15, "error"))
            self.beat(h.delete(15))
            self.beat(h.set_bucket_state(1, "default"))
        self.end_scene()


class TestHashProbing(CineScene):
    """Open addressing with linear probing, m = 7; a tombstone is skipped by a search and reused by an insert."""
    def construct(self):
        self.setup_scene(title="HashTableView test: open addressing", layout_name="split")
        h = self.place(HashTableView(M, mode="open", label="probing"), "left")
        v = self.place(VarPanel(["key", "probe"]), "right")
        with self.step("Open addressing keeps one key per bucket. Ten goes to bucket three."):
            self.show(h, v)
            self.beat(v.set("key", 10), v.set("probe", 3), h.insert(10, 3))
        with self.step("Seventeen also hashes to three, which is taken, so it moves on to bucket four."):
            self.beat(v.set("key", 17), v.set("probe", 3), h.set_bucket_state(3, "compare"))
            self.beat(v.set("probe", 4), h.set_bucket_state(3, "default"), h.insert(17, 4))
        with self.step("Twenty four probes three and four before it finds bucket five free."):
            self.beat(v.set("key", 24), v.set("probe", 3), h.set_bucket_state(3, "compare"))
            self.beat(v.set("probe", 4), h.set_bucket_state(3, "default"), h.set_bucket_state(4, "compare"))
            self.beat(v.set("probe", 5), h.set_bucket_state(4, "default"), h.insert(24, 5))
        with self.step("Deleting seventeen leaves a marker, so later searches do not stop early."):
            self.beat(h.set_entry_state(17, "error"))
            self.beat(h.delete(17))
        with self.step("A search for twenty four passes the marker in bucket four and finds it in bucket five."):
            self.beat(v.set("key", 24), v.set("probe", 3), h.set_bucket_state(3, "compare"))
            self.beat(v.set("probe", 4), h.set_bucket_state(3, "visited"), h.set_bucket_state(4, "compare"))
            self.beat(v.set("probe", 5), h.set_bucket_state(4, "visited"), h.set_entry_state(24, "found"))
        with self.step("Thirty one hashes to three, and reuses the marked bucket four."):
            self.beat(*[h.set_bucket_state(b, "default") for b in (3, 4)], h.set_entry_state(24, "default"),
                      v.set("key", 31), v.set("probe", 4))
            self.beat(h.insert(31, 4))
        self.end_scene()


WORDS = [("cat", 2), ("dog", 0), ("ant", 3), ("cat", 2), ("bee", 4), ("cat", 2)]


class TestHashMap(CineScene):
    """A key|value map (word counts) under a wide 11-bucket table (row direction)."""
    def construct(self):
        self.setup_scene(title="HashTableView test: map", layout_name="stack")
        wide = self.place(HashTableView(11, max_chain=1, label="11 buckets"), "top")
        mp = self.place(HashTableView(5, max_chain=1, show_values=True, label="word counts"), "bottom")
        with self.step("A wide table with eleven buckets, and a map from words to counts."):
            self.show(wide, mp)
            self.beat(wide.insert(12, 1), wide.insert(30, 8))
            self.beat(wide.insert(21, 10), wide.set_bucket_state(10, "active"))
        with self.step("Each new word is put in with count one; a word seen again gets its count raised."):
            counts = {}
            for word, b in WORDS:
                if word in counts:
                    counts[word] += 1
                    self.beat(mp.set_entry_state(word, "compare"))
                    # one op per entry per beat: set_value and set_entry_state both animate the value text
                    self.beat(mp.set_value(word, counts[word]))
                    self.beat(mp.set_entry_state(word, "default"))
                else:
                    counts[word] = 1
                    self.beat(mp.set_bucket_state(b, "active"), mp.put(word, 1, b))
                    self.beat(mp.set_bucket_state(b, "default"))
        with self.step("Cat is the most frequent word."):
            self.beat(mp.set_entry_state("cat", "found"))
        self.end_scene()
