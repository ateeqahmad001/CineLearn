"""Compile an expanded scene into a Manim scene file, plus TEA-compatible plan files."""
import json


def _call(name, args):
    return f"{name}(" + ", ".join(f"{k}={v!r}" for k, v in args.items()) + ")"


def pointer_order(all_components) -> list:
    """Pointer names across the whole video, in order of first use (one colour per name)."""
    order = []
    for comps in all_components:
        for c in comps:
            for name in c["args"].get("pointers", []):
                if name not in order:
                    order.append(name)
    return order


def compile_scene(scene_n: int, title: str, layout_name: str, components, steps, source: str,
                  pointers=(), auto: bool = False) -> str:
    """auto=True: no layout name or slots in the code (the library arranges the components)."""
    lay = "" if auto else f", layout_name={layout_name!r}"
    out = [
        f"# Compiled by cinelearn.compile from {source}. Edit the spec, not this file.",
        "from cinelearn.lib import *",
        "",
        "",
        f"class Scene{scene_n}(CineScene):",
        "    def construct(self):",
        f"        self.setup_scene(title={title!r}{lay}, pointer_order={list(pointers)!r})",
    ]
    for c in components:
        slot = "" if auto else f", {c['slot']!r}"
        out.append(f"        {c['id']} = self.place({_call(c['type'], c['args'])}{slot})")
    for st in steps:
        out.append(f"        with self.step({st['narration']!r}):")
        body = []
        if st["show"]:
            body.append(f"self.show({', '.join(st['show'])})")
        for beat in st["beats"]:
            body.append("self.beat(" + ", ".join(_call(f"{o['on']}.{o['do']}", o["args"]) for o in beat) + ")")
        if st["hide"]:
            body.append(f"self.hide({', '.join(st['hide'])})")
        out += [f"            {line}" for line in (body or ["pass"])]
    out.append("        self.end_scene()")
    return "\n".join(out) + "\n"


def tea_outline(topic) -> str:
    """Scene outline in TEA's <SCENE_OUTLINE> format, so TEA's combine/status code works."""
    parts = ["<SCENE_OUTLINE>"]
    for s in topic.scenes:
        parts += [f"    <SCENE_{s.n}>", f"    Scene Title: {s.title}", f"    Scene Purpose: {s.goal}",
                  f"    Scene Mode: {s.mode}", f"    </SCENE_{s.n}>", ""]
    parts.append("</SCENE_OUTLINE>")
    return "\n".join(parts) + "\n"


def tea_plan(scene_n: int, scene_json: dict) -> str:
    return f"# Scene {scene_n} Implementation Plan (structured spec)\n\n" + json.dumps(scene_json, indent=1) + "\n"
