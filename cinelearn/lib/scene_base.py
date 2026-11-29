"""CineScene: the base class every compiled scene inherits from.

A step = one narration line. Inside a step, self.beat(op, op, ...) queues one beat; at the
end of the step the beats are spread evenly over the narration and played in order.

Env vars:
  CINELEARN_PREFLIGHT=1   no TTS (duration estimated from word count); use with manim --dry_run
  CINELEARN_REPORT=path   write layout checks + warnings for this scene as JSON
"""
import json
import os
import sys
from contextlib import contextmanager

from manim import FadeIn, FadeOut
from manim.animation.animation import prepare_animation
from manim_voiceover import VoiceoverScene

from cinelearn import layout
from cinelearn.narration import normalize_narration
from cinelearn.lib import theme
from cinelearn.lib import component as _component
from cinelearn.lib.component import RUN_TIME, Component, LayoutError, Op
from cinelearn.lib.components.text import WARNINGS, TitleText

PREFLIGHT = os.environ.get("CINELEARN_PREFLIGHT") == "1"
WORDS_PER_SEC = 2.6
TOL = 0.02
AUTO_TRIALS = 4      # automatic layout: how many top-ranked arrangements get a real trial fit


def _anim_family(anim):
    """ids of every mobject an animation writes to (groups are opened)."""
    subs = getattr(anim, "animations", None)
    if subs is not None:
        return set().union(*[_anim_family(a) for a in subs]) if subs else set()
    mob = getattr(anim, "mobject", None)
    return {id(m) for m in mob.get_family()} if mob is not None else set()


def op_label(o):
    if o.meta is None:
        return "show/hide"
    args = ", ".join(f"{k}={v!r}" for k, v in o.meta["args"].items())
    return f"{o.meta['comp']}.{o.meta['op']}({args})"


def conflict_pairs(per_op):
    """per_op: [(Op, [built animations])] for one beat. Index pairs (a, b) of ops that animate the
    same mobject (or a group holding it): manim keeps only the last one, the other change is lost.
    Generic: it looks at the real animations, so it needs nothing per component."""
    fams = [set().union(*[_anim_family(a) for a in anims]) if anims else set() for _, anims in per_op]
    return [(a, b) for a in range(len(fams)) for b in range(a + 1, len(fams)) if fams[a] & fams[b]]


def beat_conflicts(per_op):
    return [f"{op_label(per_op[a][0])} and {op_label(per_op[b][0])} change the same element in one "
            f"self.beat(...); manim would play only the last one and the other change is lost. "
            f"Put them in two separate self.beat(...) calls (one change per element per beat)"
            for a, b in conflict_pairs(per_op)]


class Beat(list):
    """The ops of one beat, in the order given to self.beat(...), and the scene line that gave them
    (None for show/hide and bare op calls). The line lets the pipeline split a conflicting beat."""
    def __init__(self, ops, line=None):
        super().__init__(ops)
        self.line = line


class CineScene(VoiceoverScene):

    def setup_scene(self, title: str, layout_name: str = None, pointer_order=()):
        # layout_name None (the normal case): the library arranges the components itself when the
        # first step starts (automatic layout); a preset name uses a fixed named-slot layout.
        # pointer_order is the same for every scene of a video, so a name keeps its colour.
        theme.reset_pointer_colors()
        for name in pointer_order:
            theme.pointer_color(name)
        self.camera.background_color = theme.BG
        if not PREFLIGHT:
            from cinelearn.voice import KokoroService
            self.set_speech_service(KokoroService())
        self.auto = layout_name is None
        self.slots = {} if self.auto else layout.slots(layout_name)
        self.pending = []       # automatic layout: components placed, waiting for the first step
        self.laid_out = False
        self.placed = {}        # slot -> component
        self.visible = set()
        self._on_screen = set()     # as the code reads, step by step (visible follows at play time)
        self.report = {"layout": layout_name or "auto", "steps": [], "violations": [], "warnings": WARNINGS}
        self.title = TitleText(title).fit(layout.TITLE_BOX, "title")
        self.play(FadeIn(self.title), run_time=0.6)

    def place(self, comp, slot: str = None):
        if self.auto:
            if self.laid_out:
                raise LayoutError(
                    f"{type(comp).__name__} is placed after the first step; the screen is arranged once, "
                    "when the first step starts: create every component with self.place(...) at the top "
                    "of construct(), before the first self.step(...), and show it later")
            if comp in self.pending:
                raise KeyError(f"this {type(comp).__name__} is already placed")
            self.pending.append(comp)
            comp._queued = True         # placed; its box comes when the first step starts
            return comp
        if slot not in self.slots:
            raise KeyError(f"slot '{slot}' not in layout {sorted(self.slots)}")
        if slot in self.placed:
            raise KeyError(f"slot '{slot}' already holds a {type(self.placed[slot]).__name__}")
        comp.fit(self.slots[slot], slot)
        self.placed[slot] = comp
        self._share_scale(comp)
        return comp

    def _share_scale(self, comp):
        # components of one type share one scale, so equal things look equal (a value copied from one
        # row into another keeps its size); only shrinks, so each stays inside its slot; components
        # already on screen are not changed (no jump)
        same = [c for c in self.placed.values() if type(c) is type(comp)]
        s = min(c.s for c in same)
        for c in same:
            if c.s > s + 1e-9 and c not in self.visible:
                c.scale(s / c.s)
                c.s = s

    # ---- automatic layout --------------------------------------------------
    def _auto_layout(self):
        """Arrange the placed components in the body: try every arrangement of one or two columns /
        rows (layout.arrangements), rank them by the smallest text size they give, check the best
        ones with real fits on copies, and fit the components into the best one that works."""
        self.laid_out = True
        comps = self.pending
        if not comps:
            return
        sizes = [(c.width, c.height) for c in comps]
        ranked = []
        for desc, boxes in layout.arrangements(sizes):
            fonts = [c.est_scale(b) * c.min_font for c, b in zip(comps, boxes)]
            ranked.append(((round(min(fonts), 1), sum(fonts) / len(fonts)), desc, boxes))
        ranked.sort(key=lambda r: r[0], reverse=True)
        best, tried = None, 0
        for _, desc, boxes in ranked:
            if tried >= AUTO_TRIALS and best is not None:
                break
            tried += 1
            try:
                fonts = [c.copy().fit(b).s * c.min_font for c, b in zip(comps, boxes)]
            except LayoutError:
                continue
            score = (round(min(fonts), 1), sum(fonts) / len(fonts))
            if best is None or score > best[0]:
                best = (score, desc, boxes)
            if tried >= 30:
                break
        if best is None:
            for c in comps:         # one component too big for the whole screen: name it
                try:
                    c.copy().fit(layout.BODY_BOX, "the whole screen")
                except LayoutError as e:
                    raise LayoutError(str(e).split(" Slots big enough")[0].split(" No slot is")[0]
                                      + " Use less content in it (fewer values, items or nodes, shorter text).") from None
            names = ", ".join(type(c).__name__ for c in comps)
            raise LayoutError(
                f"the {len(comps)} components of this scene ({names}) do not fit on one screen at a "
                f"readable size in any arrangement: use fewer components in this scene, or less "
                f"content in them (fewer values, items or nodes, shorter text)")
        _, desc, boxes = best
        for k, (c, b) in enumerate(zip(comps, boxes), 1):
            slot = f"area{k}"
            self.slots[slot] = b
            c.fit(b, slot)
            self.placed[slot] = c
            self._share_scale(c)
        self.report["layout"] = f"auto: {desc}"

    # ---- steps and beats ---------------------------------------------------
    def show(self, *comps):
        self._flush_bare()
        comps = [c for c in comps if c not in self._on_screen]
        if comps:
            self._on_screen.update(comps)
            self._beats.append([Op(lambda c=c: self._show(c), "show") for c in comps])

    def hide(self, *comps):
        self._flush_bare()
        self._on_screen.difference_update(comps)
        self._beats.append([Op(lambda c=c: self._hide(c), "show") for c in comps])

    def _show(self, comp):
        self.visible.add(comp)
        return FadeIn(comp)

    def _hide(self, comp):
        self.visible.discard(comp)
        return FadeOut(comp)

    def beat(self, *ops):
        ids = {id(o) for o in ops}
        _component.UNUSED[:] = [o for o in _component.UNUSED if id(o) not in ids]
        self._flush_bare()          # bare op calls written before this beat play first
        caller = sys._getframe(1)       # the scene's line, for llm_code.split_beats (library calls: None)
        line = caller.f_lineno if "cinelearn" + os.sep + "lib" not in caller.f_code.co_filename else None
        self._add_beat(ops, line)

    def _flush_bare(self):
        """Play op calls that were never given to self.beat(...) as one beat each, in written order."""
        pending = list(_component.UNUSED)
        _component.UNUSED.clear()
        for o in pending:
            self.report["warnings"].append(f"{op_label(o)} was called without self.beat(...); "
                                           f"played as its own beat")
            self._add_beat([o])

    def _add_beat(self, ops, line=None):
        # a component used before it was shown is faded in first; otherwise manim would draw only the
        # parts the animation touches (a node but not its edges, a value but not its cell)
        by_id = {id(c): c for c in self.placed.values()}
        used = []
        for o in ops:
            if o.meta is None:
                continue
            for c in [by_id.get(o.meta["obj"])] + [by_id.get(id(v)) for v in o.meta["args"].values()]:
                if c is not None and c not in used:
                    used.append(c)
        self.show(*used)
        self._beats.append(Beat(ops, line))

    @contextmanager
    def step(self, narration: str):
        narration = normalize_narration(narration)
        if self.auto and not self.laid_out:
            self._auto_layout()
        self._beats = []
        _component.UNUSED.clear()
        if PREFLIGHT:
            yield
            self._flush_bare()
            self._play_beats(len(narration.split()) / WORDS_PER_SEC)
        else:
            with self.voiceover(text=narration) as tracker:
                yield
                self._flush_bare()
                self._play_beats(tracker.duration)
        self._check_layout(narration)

    def _play_beats(self, duration):
        beats = self._beats
        if not beats:
            return
        # show/hide beats take a fixed short time; the other beats share the rest evenly.
        fixed = [all(o.kind == "show" for o in ops) for ops in beats]
        n_flex = len(beats) - sum(fixed)
        slot = max(duration - RUN_TIME["show"] * sum(fixed), 0) / max(n_flex, 1)
        for k, ops in enumerate(beats):
            per_op = [(o, [prepare_animation(a) for a in o.build()]) for o in ops]
            for msg in beat_conflicts(per_op):
                self.report["violations"].append(
                    f"step {len(self.report['steps']) + 1}, beat {k + 1}: {msg}")
            pairs = conflict_pairs(per_op)
            if pairs:               # where, for the pipeline's automatic split (llm_code.split_beats)
                self.report.setdefault("beat_conflicts", []).append(
                    {"line": getattr(ops, "line", None), "n_ops": len(ops), "pairs": pairs})
            anims = [a for _, a_list in per_op for a in a_list]
            if fixed[k]:
                self.play(*anims, run_time=RUN_TIME["show"])
                continue
            rt = min(max(RUN_TIME[o.kind] for o in ops), slot)
            if anims and rt > 0.05:
                self.play(*anims, run_time=rt)
            else:
                rt = 0
            rest = slot - rt
            if k < len(beats) - 1 and rest > 0.05:
                self.wait(rest)
        # the voiceover context waits for whatever narration time is left

    def tear_down(self):
        # a scene whose construct() forgot self.end_scene() still fades out and writes its report
        # (otherwise the preflight would have no report to show the model)
        if getattr(self, "title", None) is not None and not getattr(self, "_ended", False):
            self.end_scene()
        super().tear_down()

    def end_scene(self):
        if getattr(self, "_ended", False):
            return
        self._ended = True
        if self.auto and not self.laid_out:
            self._auto_layout()
        self.wait(0.4)
        self.play(*[FadeOut(m) for m in self.mobjects], run_time=0.6)
        self._write_report()

    # ---- checks ------------------------------------------------------------
    def _check_layout(self, narration):
        step_no = len(self.report["steps"]) + 1
        labels = self.__dict__.setdefault("_obj_labels", {})

        def label(obj_id, comp):
            return labels.setdefault(obj_id, f"{comp}#{1 + sum(v.startswith(comp + '#') for v in labels.values())}")
        ops = []
        for beat in self._beats:
            for o in beat:
                if o.meta is None:
                    continue
                # a component passed as an argument (copy's target row) is written as its label
                args = {k: (label(id(v), type(v).__name__) if isinstance(v, Component) else v)
                        for k, v in o.meta["args"].items()}
                ops.append({"obj": label(o.meta["obj"], o.meta["comp"]), "op": o.meta["op"], "args": args})
        # the values every ArrayRow shows at the end of this step (for the shown-state check)
        shown = {label(id(c), "ArrayRow"): list(c.values) for c in self.placed.values()
                 if type(c).__name__ == "ArrayRow"}
        grids = {label(id(c), "GridView"): [list(r) for r in c.values] for c in self.placed.values()
                 if type(c).__name__ == "GridView"}
        on_screen = sorted(label(id(c), type(c).__name__) for c in self.placed.values() if c in self.visible)
        # the values each visible component shows (for the inputs check: is the run's input on screen?)
        values = {label(id(c), type(c).__name__): [str(v) for v in c.on_screen_values()]
                  for c in self.placed.values() if c in self.visible}
        # the items of every visible stack or queue, in order (stack: bottom to top; queue: front to back)
        seqs = {}
        for c in self.placed.values():
            if type(c).__name__ == "SequenceView" and c in self.visible:
                lab = c.__dict__.get("label")
                seqs[label(id(c), "SequenceView")] = {"kind": c.kind, "items": [str(v) for v in c.values],
                                                      "label": lab.text if lab is not None else ""}
        self.report["steps"].append({"n": step_no, "words": len(narration.split()), "narration": narration,
                                     "ops": ops, "shown": shown, "grids": grids, "on_screen": on_screen,
                                     "values": values, "seqs": seqs})
        comps = [(slot, c) for slot, c in self.placed.items() if c in self.visible]
        comps.append(("title", self.title))
        for slot, c in comps:
            box = layout.TITLE_BOX if slot == "title" else self.slots[slot]
            l, r = c.get_left()[0], c.get_right()[0]
            b, t = c.get_bottom()[1], c.get_top()[1]
            if l < box.left - TOL or r > box.right + TOL or b < box.bottom - TOL or t > box.top + TOL:
                self.report["violations"].append(
                    f"step {step_no}: {type(c).__name__} in '{slot}' leaves its slot "
                    f"(x {l:.2f}..{r:.2f} vs {box.left:.2f}..{box.right:.2f}, "
                    f"y {b:.2f}..{t:.2f} vs {box.bottom:.2f}..{box.top:.2f})")

    def _write_report(self):
        # every step needs its own sentence (a repeated sentence tells the viewer nothing new)
        seen = {}
        for st in self.report["steps"]:
            seen.setdefault(st["narration"], []).append(st["n"])
        for text, idx in seen.items():
            if len(idx) > 1:
                self.report["violations"].append(
                    f"the sentence {text!r} is spoken {len(idx)} times (steps {idx}); every step needs its own "
                    f"sentence: say what is different in that step (the values compared, the result, the index)")
        path = os.environ.get("CINELEARN_REPORT")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.report, f, indent=1)
