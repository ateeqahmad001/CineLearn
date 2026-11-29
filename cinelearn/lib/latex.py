"""The LaTeX template used by Formula, and the check that compiles each formula once.

Sans-serif without extra packages (a small TinyTeX install has no sansmath/sfmath/cmbright):
Computer Modern Sans (cmss, in every LaTeX) for \\text{}, digits, operators and \\log.
Single italic letters (n, x) stay in the math italic font.
"""
import hashlib
import os
import re
import subprocess
import tempfile

from manim import TexTemplate

PREAMBLE = "\n".join([
    r"\renewcommand{\familydefault}{\sfdefault}",
    r"\DeclareSymbolFont{operators}{OT1}{cmss}{m}{n}",
    r"\SetSymbolFont{operators}{bold}{OT1}{cmss}{bx}{n}",
])


def formula_template() -> TexTemplate:
    t = TexTemplate()
    t.add_to_preamble(PREAMBLE)
    return t


TEMPLATE = formula_template()
ENV = "align*"          # the environment MathTex uses
TIMEOUT_S = 60


def check_formulas(latex_strings, work_dir):
    """Compile each distinct formula with the Formula template; return error messages.

    LaTeX can 'recover' from errors and still produce output, so the log is read for
    '!' lines instead of trusting the exit code alone.
    """
    errs = []
    os.makedirs(work_dir, exist_ok=True)
    for latex in sorted(set(latex_strings)):
        code = TEMPLATE.get_texcode_for_expression_in_env(latex, ENV)
        name = hashlib.md5(code.encode("utf-8")).hexdigest()[:12]
        with tempfile.TemporaryDirectory(dir=work_dir) as tmp:
            tex = os.path.join(tmp, f"{name}.tex")
            with open(tex, "w", encoding="utf-8") as f:
                f.write(code)
            try:
                subprocess.run(["latex", "-interaction=nonstopmode", "-halt-on-error", f"{name}.tex"],
                               cwd=tmp, capture_output=True, text=True, errors="replace", timeout=TIMEOUT_S)
            except subprocess.TimeoutExpired:
                errs.append(f"formula {latex!r}: LaTeX timed out")
                continue
            log_path = os.path.join(tmp, f"{name}.log")
            log = open(log_path, encoding="latin-1").read() if os.path.exists(log_path) else ""
        bangs = [line[2:].strip() for line in log.splitlines() if line.startswith("! ")]
        if bangs or not log:
            first = bangs[0] if bangs else "no log written"
            m = re.search(r"^l\.\d+ (.*)$", log, re.MULTILINE)
            near = f" near '{m.group(1).strip()}'" if m else ""
            errs.append(f"formula {latex!r}: LaTeX error: {first}{near}")
    return errs
