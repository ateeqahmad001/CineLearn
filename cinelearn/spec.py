"""Spec schema (pydantic) and expansion of a scene spec into concrete steps.

References inside specs:
  "$run.<run>.input.<key>"   value from the topic spec's run inputs
  "[[field]]"                field of the current trace event (inside a walk step)
"""
import keyword
import re
from typing import Dict, List, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from cinelearn import layout, registry

PLACEHOLDER = re.compile(r"\[\[(\w+)\]\]")
ANY_BRACKETS = re.compile(r"\[\[[^\]]*\]\]")
NARRATION_FORBIDDEN = re.compile(r"[$\\^_{}]")
MAX_WORDS = 35
MIN_STEPS = 3
MAX_STEPS = 16

from cinelearn.narration import SPOKEN, normalize_narration  # noqa: E402,F401  (moved; kept importable here)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RunSpec(Strict):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    input: dict


class SceneEntry(Strict):
    n: int = Field(ge=1, le=7)
    title: str = Field(max_length=60)
    goal: str
    checklist: List[str] = []
    mode: Literal["library", "free"] = "library"


class TopicSpec(Strict):
    topic: str
    audience: str
    runs: List[RunSpec] = Field(min_length=1)
    reference_impl: str
    scenes: List[SceneEntry] = Field(min_length=4, max_length=7)


class ComponentSpec(Strict):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,15}$")
    type: Literal[tuple(registry.REGISTRY)]
    slot: str
    args: dict = {}


class OpSpec(Strict):
    on: str
    do: str
    args: dict = {}
    with_prev: bool = False


class LiteralStep(Strict):
    narration: str
    show: List[str] = []
    hide: List[str] = []
    ops: List[OpSpec] = []


class Case(Strict):
    narration: str
    ops: List[OpSpec] = []


class Walk(Strict):
    run: str
    limit: Optional[int] = None


class WalkStep(Strict):
    walk: Walk
    cases: Dict[str, Case] = Field(min_length=1)


class SceneSpec(Strict):
    n: int
    title: str = Field(max_length=60)
    layout: Literal[tuple(layout.PRESETS)]
    components: List[ComponentSpec] = Field(min_length=1)
    steps: List[Union[LiteralStep, WalkStep]] = Field(min_length=1)


class SpecError(Exception):
    def __init__(self, errors):
        self.errors = errors
        super().__init__("\n".join(errors))


def pydantic_errors(e: ValidationError, where: str):
    return [f"{where}: {'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in e.errors()]


# ---- reference resolution ----------------------------------------------------
def resolve_refs(value, topic: TopicSpec, event: Optional[dict], errs: list, where: str):
    """Resolve $run refs and [[field]] placeholders recursively in a JSON value."""
    if isinstance(value, list):
        return [resolve_refs(v, topic, event, errs, where) for v in value]
    if isinstance(value, dict):
        return {k: resolve_refs(v, topic, event, errs, where) for k, v in value.items()}
    if not isinstance(value, str):
        return value
    if value.startswith("$run."):
        parts = value.split(".")
        runs = {r.name: r for r in topic.runs}
        if len(parts) < 4 or parts[1] not in runs or parts[2] != "input":
            errs.append(f"{where}: bad reference {value!r}; use $run.<run>.input.<key>, runs: {sorted(runs)}")
            return value
        cur = runs[parts[1]].input
        for key in parts[3:]:
            if not isinstance(cur, dict) or key not in cur:
                errs.append(f"{where}: {value!r}: no key '{key}'")
                return value
            cur = cur[key]
        return cur
    names = PLACEHOLDER.findall(value)
    if not names:
        return value
    if event is None:
        errs.append(f"{where}: placeholder in {value!r} outside a walk step")
        return value
    missing = [n for n in names if n not in event]
    if missing:
        fields = sorted(k for k in event if k not in ("kind", "seq"))
        errs.append(f"{where}: [[{missing[0]}]] is not a field of event '{event['kind']}' (fields: {fields})")
        return value
    full = PLACEHOLDER.fullmatch(value)
    if full:
        return event[full.group(1)]          # keep the type (int stays int)
    return PLACEHOLDER.sub(lambda m: str(event[m.group(1)]), value)


def check_narration(text: str, where: str):
    errs = []
    words = len(text.split())
    if words == 0:
        errs.append(f"{where}: narration is empty")
    if words > MAX_WORDS:
        errs.append(f"{where}: narration has {words} words; max {MAX_WORDS}")
    bad = sorted(set(NARRATION_FORBIDDEN.findall(text)))
    if bad:
        errs.append(f"{where}: narration contains {bad}; write math in words (TTS reads it aloud)")
    return errs


# ---- expansion + validation --------------------------------------------------
def expand_scene(scene: SceneSpec, topic: TopicSpec, trace: dict):
    """Return (components, steps) with everything resolved, or raise SpecError.

    components: list of {id, type, slot, args}
    steps:      list of {narration, show, hide, beats: [[{on, do, args}]]}
    """
    errs = []
    where0 = f"scene {scene.n}"
    slots = layout.slots(scene.layout)

    comps = {}
    for c in scene.components:
        w = f"{where0} component '{c.id}'"
        if c.id in comps:
            errs.append(f"{w}: duplicate id")
        if keyword.iskeyword(c.id) or c.id == "self":
            errs.append(f"{w}: id is a reserved word")
        if c.slot not in slots:
            errs.append(f"{w}: slot '{c.slot}' not in layout '{scene.layout}' (slots: {sorted(slots)})")
        if any(o["slot"] == c.slot for o in comps.values()):
            errs.append(f"{w}: slot '{c.slot}' already used")
        spec = registry.REGISTRY[c.type]["init"]
        args = resolve_refs(c.args, topic, None, errs, w)
        for k, (kind, required) in spec.items():
            if required and k not in args:
                errs.append(f"{w}: missing arg '{k}'")
            elif k in args and not registry.type_ok(kind, args[k]):
                errs.append(f"{w}: arg '{k}' must be {kind}, got {args[k]!r}")
        for k in args:
            if k not in spec:
                errs.append(f"{w}: unknown arg '{k}' (allowed: {sorted(spec)})")
        if not errs:
            errs += [f"{w}: {e}" for e in registry.check_init(c.type, args)]
        comps[c.id] = {"id": c.id, "type": c.type, "slot": c.slot, "args": args}
    if errs:
        raise SpecError(errs)

    # Flatten literal and walk steps into (narration, show, hide, ops, event, where).
    raw = []
    for k, st in enumerate(scene.steps, 1):
        if isinstance(st, LiteralStep):
            raw.append((st.narration, st.show, st.hide, st.ops, None, f"{where0} step {k}"))
            continue
        run = st.walk.run
        if run not in trace:
            errs.append(f"{where0} step {k}: walk run '{run}' not in trace (runs: {sorted(trace)})")
            continue
        kinds = {e["kind"] for e in trace[run]}
        for kind, case in st.cases.items():
            if kind not in kinds:
                errs.append(f"{where0} step {k}: case '{kind}' never occurs in run '{run}' (kinds: {sorted(kinds)})")
                continue
            # numbers in a walk case must come from the event, they change from event to event
            nums = re.findall(r"\d+", ANY_BRACKETS.sub("", case.narration))
            if nums:
                ev = next(e for e in trace[run] if e["kind"] == kind)
                fields = sorted(f for f in ev if f not in ("kind", "seq"))
                errs.append(f"{where0} step {k} case '{kind}': narration has the literal number(s) {nums}; "
                            f"numbers change from event to event, so write them as [[field]] "
                            f"(fields of '{kind}': {fields}); write constant numbers as words, e.g. 'two'")
        events = [e for e in trace[run] if e["kind"] in st.cases][: st.walk.limit]
        for e in events:
            case = st.cases[e["kind"]]
            raw.append((case.narration, [], [], case.ops, e, f"{where0} step {k} (event {e['seq']} '{e['kind']}')"))
    if len(raw) > MAX_STEPS:
        errs.append(f"{where0}: {len(raw)} steps after expanding walks; max {MAX_STEPS}")
    if len(raw) < MIN_STEPS:
        errs.append(f"{where0}: only {len(raw)} step(s) after expanding walks; at least {MIN_STEPS}")

    steps, visible = [], set()
    # components whose ops change their size (SequenceView) are simulated op by op
    sims = {cid: registry.sim_start(c["type"], c["args"]) for cid, c in comps.items()}
    for narration, show, hide, ops, event, w in raw:
        narration = resolve_refs(narration, topic, event, errs, w)
        # [[...]] that is not a plain field name survives resolution and would be read aloud
        left = [m for m in ANY_BRACKETS.findall(narration) if not PLACEHOLDER.fullmatch(m)]
        if left:
            fields = sorted(f for f in (event or {}) if f not in ("kind", "seq"))
            errs.append(f"{w}: narration contains {left}; [[...]] must be exactly one event field name "
                        f"(fields: {fields}); write anything else in words")
        spoken = normalize_narration(narration)
        errs += check_narration(spoken, w)
        raw_narration, narration = narration, spoken
        for cid in show + hide:
            if cid not in comps:
                errs.append(f"{w}: show/hide unknown component '{cid}'")
        visible |= set(show)
        beats, touched = [], set()
        for o in ops:
            ow = f"{w} op {o.on}.{o.do}"
            if o.on not in comps:
                errs.append(f"{ow}: unknown component '{o.on}'")
                continue
            c = comps[o.on]
            opspec = registry.REGISTRY[c["type"]]["ops"].get(o.do)
            if opspec is None:
                errs.append(f"{ow}: {c['type']} has no op '{o.do}' (ops: {sorted(registry.REGISTRY[c['type']]['ops'])})")
                continue
            if o.on not in visible:
                errs.append(f"{ow}: component is not shown yet; add it to 'show' in this or an earlier step")
            args = resolve_refs(o.args, topic, event, errs, ow)
            bad = False
            for k, kind in opspec.items():
                if k not in args:
                    if kind == "row":        # optional target row; the JSON path copies inside one row
                        continue
                    errs.append(f"{ow}: missing arg '{k}'"); bad = True
                elif not registry.type_ok(kind, args[k]):
                    errs.append(f"{ow}: arg '{k}' must be {kind}, got {args[k]!r}"); bad = True
            for k in args:
                if k not in opspec:
                    errs.append(f"{ow}: unknown arg '{k}' (allowed: {sorted(opspec)})"); bad = True
            if bad:
                continue
            content = registry.check_op(c["type"], c["args"], o.do, args, sims[o.on])
            if content:
                errs += [f"{ow}: {e}" for e in content]
                continue
            t = {(o.on,) + x for x in registry.touches(c["type"], c["args"], o.do, args, sims[o.on])}
            registry.sim_apply(c["type"], c["args"], sims[o.on], o.do, args)
            if o.with_prev and beats:
                if t & touched:
                    errs.append(f"{ow}: changes the same element as an op in the same beat; drop with_prev")
                beats[-1].append({"on": o.on, "do": o.do, "args": args})
                touched |= t
            else:
                beats.append([{"on": o.on, "do": o.do, "args": args}])
                touched = t
        visible -= set(hide)
        step = {"narration": narration, "show": list(show), "hide": list(hide), "beats": beats}
        if narration != raw_narration:
            step["narration_before_normalising"] = raw_narration
        steps.append(step)
    # every step needs its own sentence
    seen = {}
    for i, st in enumerate(steps, 1):
        seen.setdefault(st["narration"], []).append(i)
    for text, idx in seen.items():
        if len(idx) > 1:
            errs.append(f"{where0}: the sentence {text!r} is spoken {len(idx)} times (steps {idx}); every step needs "
                        f"its own sentence: in walk cases use [[fields]] so each event says what is different")
    if errs:
        raise SpecError(errs)
    return list(comps.values()), steps
