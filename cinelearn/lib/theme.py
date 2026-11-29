"""Colours, semantic states, fonts and sizes. The only place colours are defined."""
import manimpango

BG = "#000000"
TEXT = "#ECEFF1"
MUTED = "#90A4AE"
DIM = "#5F6368"


def _first_font(candidates):
    available = set(manimpango.list_fonts())
    for name in candidates:
        if name in available:
            return name
    return candidates[-1]


# DejaVu on Linux, Segoe UI / Consolas on Windows.
FONT = _first_font(["DejaVu Sans", "Segoe UI", "Arial"])
MONO = _first_font(["DejaVu Sans Mono", "Consolas", "Courier New"])

# Natural font sizes (before a component is scaled to fit its slot).
TITLE_SIZE = 40
BODY_SIZE = 30
CELL_SIZE = 34
SMALL_SIZE = 24
FORMULA_SIZE = 56
# Readability floor: effective font size after fit-scaling (1080p, 8 units high).
MIN_FONT = 18

# Semantic states: fill, stroke, text colour for boxed elements.
STATES = {
    "default":   {"fill": "#1F2A36", "stroke": "#6B7F94", "text": TEXT},
    "active":    {"fill": "#0B3C5D", "stroke": "#4FC3F7", "text": "#FFFFFF"},
    "compare":   {"fill": "#4A3800", "stroke": "#FFC107", "text": "#FFFFFF"},
    "frontier":  {"fill": "#0F3A3A", "stroke": "#26C6DA", "text": "#FFFFFF"},
    "visited":   {"fill": "#1D3B2A", "stroke": "#66BB6A", "text": "#FFFFFF"},
    "done":      {"fill": "#1D3B2A", "stroke": "#66BB6A", "text": "#FFFFFF"},
    "found":     {"fill": "#1B5E20", "stroke": "#A5D6A7", "text": "#FFFFFF"},
    "discarded": {"fill": "#121212", "stroke": "#2E2E2E", "text": DIM},
    "error":     {"fill": "#4A1515", "stroke": "#EF5350", "text": "#FFFFFF"},
}
STATE_NAMES = sorted(STATES)


def text_color(state: str) -> str:
    """Colour for plain-text elements (bullets, panel values, formulas) in a state."""
    if state == "default":
        return TEXT
    if state == "discarded":
        return DIM
    return STATES[state]["stroke"]


# Pointer / variable colours, assigned in order of first use within one scene.
_POINTER_PALETTE = ["#4FC3F7", "#F48FB1", "#FFC107", "#AED581"]
_pointer_colors = {}


def reset_pointer_colors():
    _pointer_colors.clear()


def pointer_color(name: str, assign: bool = True):
    if name not in _pointer_colors:
        if not assign:
            return None
        _pointer_colors[name] = _POINTER_PALETTE[len(_pointer_colors) % len(_POINTER_PALETTE)]
    return _pointer_colors[name]
