"""Component base class and the lazy-op mechanism.

Ops never call scene.play. An op call returns an Op; the scene builds the animation
right before playing it, so every op sees the state left by the ops played before it.
"""
import functools
import inspect

from manim import VGroup

from cinelearn.layout import Box
from cinelearn.lib import theme

RUN_TIME = {"short": 0.6, "long": 1.0, "show": 0.6}
MAX_UP = 1.5      # fit() may enlarge small content up to this factor ...
FILL = 0.9        # ... until it fills this share of its slot (a margin stays free)


class LayoutError(Exception):
    pass


# Ops created by a component call and not yet given to self.beat(...). A bare call such as
# `arr.set_state(i=0, state="found")` is played as its own beat, in the order it was written.
UNUSED = []


class Op:
    def __init__(self, build, kind="short", meta=None):
        self._build = build
        self.kind = kind
        self.meta = meta      # {"comp", "obj", "op", "args"} for the preflight report; None for show/hide

    def build(self):
        result = self._build()
        if result is None:
            return []
        if isinstance(result, (list, tuple)):
            return list(result)
        return [result]


def op(kind="short"):
    def deco(f):
        sig = inspect.signature(f)

        params = [p for p in sig.parameters if p != "self"]

        @functools.wraps(f)
        def wrapper(self, *args, **kwargs):
            name = f"{type(self).__name__}.{f.__name__}({', '.join(params)})"
            try:
                bound = sig.bind(self, *args, **kwargs)
            except TypeError as e:
                raise TypeError(f"{name}: {e}") from None
            if self.box is None and getattr(self, "_queued", False):
                # placed, but the automatic layout runs only when the first step starts
                init = [p for p in inspect.signature(type(self).__init__).parameters if p != "self"]
                raise LayoutError(
                    f"{name} is called before the first self.step(...). The screen is arranged when the "
                    f"first step starts, so a component can change only inside a step. Give its starting "
                    f"state in the constructor ({type(self).__name__}({', '.join(init)})), or make this "
                    f"change a beat inside the first step")
            if self.box is None:
                raise LayoutError(f"{name}: the {type(self).__name__} was never placed; create it with "
                                  f"name = self.place({type(self).__name__}(...), \"<slot>\") first")
            meta = {"comp": type(self).__name__, "obj": id(self), "op": f.__name__,
                    "args": {k: v for k, v in bound.arguments.items() if k != "self"}}
            errs = _op_problems(self, f.__name__, meta["args"])
            if errs:
                raise ValueError(f"{name}: " + "; ".join(errs))
            o = Op(lambda: f(self, *args, **kwargs), kind, meta)
            UNUSED.append(o)
            return o
        wrapper.is_op = True
        return wrapper
    return deco


def _slots_that_fit(w, h):
    """Which layout slots are big enough for a component that needs w x h, for the fit error."""
    from cinelearn import layout
    ok = [f"{name} slot '{s}' ({b.w:.1f} x {b.h:.1f})" for name, slots in layout.PRESETS.items()
          for s, b in slots.items() if b.w >= w - 1e-6 and b.h >= h - 1e-6]
    if not ok:
        return "No slot is that big: use less content (fewer items, nodes or shorter text)."
    return "Slots big enough: " + ", ".join(ok) + " (change layout_name if needed), or use less content."


# These change size while the scene runs and check their ops against their live state themselves.
_LIVE_CHECKED = {"SequenceView", "HashTableView"}


def _op_problems(comp, op_name, args):
    """Registry checks for one op call (arg types, indices in range, known names), as in the spec path."""
    from cinelearn import registry
    ctype = type(comp).__name__
    spec = registry.REGISTRY.get(ctype)
    init = getattr(comp, "_init_args", None)
    if spec is None or init is None or op_name not in spec["ops"]:
        return []
    kinds = spec["ops"][op_name]
    errs = [(f"{k} must be another ArrayRow placed in the scene (or left out), got {args[k]!r}" if kind == "row"
             else f"{k} must be {kind}, got {args[k]!r}"
            + (f"; {registry.LIST_HINT}" if kind == "scalar" and isinstance(args[k], (list, tuple, set, dict)) else "")
            ) for k, kind in kinds.items()
            if k in args and not registry.type_ok(kind, args[k])]
    # an argument that is another component (copy's target row): it must be placed, and the
    # registry checks it by its own constructor args
    for k, v in list(args.items()):
        if isinstance(v, Component):
            if v.box is None:
                errs.append(f"{k}: that {type(v).__name__} was never placed; place it with self.place(...) first")
            args = {**args, k: getattr(v, "_init_args", None)}
    if errs or ctype in _LIVE_CHECKED:
        return errs
    return [e.split(": ", 1)[-1] if e.startswith(op_name + ":") else e
            for e in registry.check_op(ctype, init, op_name, args)]


def _init_problems(cls, sig, args, kwargs):
    """Registry checks for constructor args (types, then content limits), as in the spec path."""
    from cinelearn import registry
    spec = registry.REGISTRY.get(cls.__name__)
    if spec is None:
        return [], None
    bound = sig.bind(None, *args, **kwargs).arguments          # TypeError for bad names: Python's own message
    given = {k: (list(v) if isinstance(v, tuple) else v) for k, v in bound.items()
             if k != "self" and k in spec["init"] and v is not None}
    errs = [f"{k} must be {kind}, got {given[k]!r}" for k, (kind, _) in spec["init"].items()
            if k in given and not registry.type_ok(kind, given[k])]
    return (errs or registry.check_init(cls.__name__, given)), given


class Component(VGroup):
    # Smallest natural font size used by the component, for the readability floor.
    min_font = theme.BODY_SIZE
    # Largest scale-up in fit(), so small content fills its slot without becoming huge.
    max_up = MAX_UP

    def __init_subclass__(cls, **kw):
        """Check every registered component's constructor args before building it, so a wrong
        argument gets a clear message instead of a crash deep inside the layout code."""
        super().__init_subclass__(**kw)
        if "__init__" not in cls.__dict__:
            return
        init = cls.__init__
        sig = inspect.signature(init)

        @functools.wraps(init)
        def checked(self, *args, **kwargs):
            given = None
            if type(self) is cls:
                errs, given = _init_problems(cls, sig, args, kwargs)
                if errs:
                    raise ValueError(f"{cls.__name__}(...): " + "; ".join(errs))
            init(self, *args, **kwargs)
            if given is not None:
                self._init_args = given
        cls.__init__ = checked

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.s = 1.0          # scale factor applied by fit()
        self.box = None
        self.slot = None

    def fit(self, box: Box, slot: str = "?"):
        """Scale to fit the box (down as needed, up to MAX_UP so small content fills its slot),
        centre it, enforce the text-size floor."""
        w, h = self.width, self.height
        if w <= 1e-6 or h <= 1e-6:
            raise LayoutError(f"{type(self).__name__} in slot '{slot}' has no visible content "
                              f"(width {w:.2f}, height {h:.2f}); give it text, values or a formula")
        s = min(box.w * FILL / w, box.h * FILL / h, self.max_up)
        if s < 1.0:
            s = min(box.w / w, box.h / h, 1.0)         # shrinking: use the whole slot
        if self.min_font * s < theme.MIN_FONT:
            need = theme.MIN_FONT / self.min_font
            raise LayoutError(
                f"{type(self).__name__} does not fit slot '{slot}': it needs "
                f"{w * need:.1f} x {h * need:.1f} units at readable size, the slot is "
                f"{box.w:.1f} x {box.h:.1f}. {_slots_that_fit(w * need, h * need)}"
            )
        self.scale(s)
        self.move_to([box.cx, box.cy, 0])
        self.s = s
        self.box = box
        self.slot = slot
        return self

    def est_scale(self, box: Box) -> float:
        """The scale fit() would give in this box, without changing anything (automatic layout
        ranks arrangements with it). Components that rearrange themselves in fit() override it."""
        return self._scale_for(self.width, self.height, box)

    def _scale_for(self, w, h, box):
        if w <= 1e-6 or h <= 1e-6:
            return 0.0
        s = min(box.w * FILL / w, box.h * FILL / h, self.max_up)
        return s if s >= 1.0 else min(box.w / w, box.h / h, 1.0)

    def font(self, size):
        """Font size for text created after fit(), so it matches the scaled component."""
        return size * self.s

    def on_screen_values(self):
        """The values this component shows now, as strings (the inputs check reads them). Default: every
        text in it. Components whose texts change by Transform keep their own state and override this."""
        from manim import Text
        return [m.text for m in self.get_family() if isinstance(m, Text) and getattr(m, "text", "").strip()]

    def _caption_text(self):
        cap = self.__dict__.get("caption")
        return [cap.text] if cap is not None and getattr(cap, "text", "") else []
