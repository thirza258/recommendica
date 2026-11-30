"""LaTeX math → Office Math (OMML), for real, editable Word equations.

The converter covers the math people write in papers: fractions, roots,
scripts, big operators, delimiters, accents, matrices, cases, aligned lines,
fonts (\\mathbf, \\mathbb, \\mathcal...), Greek letters and the usual symbols,
and simple macros from the paper's own preamble. Anything else raises
:class:`Unsupported`, and the caller writes that equation as LaTeX text with a
warning instead of producing a wrong one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

M_FONT = '<w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/></w:rPr>'


class Unsupported(ValueError):
    """The LaTeX uses something this converter does not translate."""


SYMBOLS = {
    # Greek
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ϵ", "varepsilon": "ε", "zeta": "ζ", "eta": "η",
    "theta": "θ", "vartheta": "ϑ", "iota": "ι", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ", "pi": "π",
    "varpi": "ϖ", "rho": "ρ", "varrho": "ϱ", "sigma": "σ", "varsigma": "ς", "tau": "τ", "upsilon": "υ", "phi": "ϕ",
    "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω", "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ",
    "Xi": "Ξ", "Pi": "Π", "Sigma": "Σ", "Upsilon": "Υ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
    # Operators and relations
    "pm": "±", "mp": "∓", "times": "×", "div": "÷", "cdot": "⋅", "ast": "∗", "star": "⋆", "circ": "∘", "bullet": "∙",
    "oplus": "⊕", "ominus": "⊖", "otimes": "⊗", "odot": "⊙", "cup": "∪", "cap": "∩", "sqcup": "⊔", "sqcap": "⊓",
    "wedge": "∧", "land": "∧", "vee": "∨", "lor": "∨", "setminus": "∖", "wr": "≀", "dagger": "†", "ddagger": "‡",
    "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "neq": "≠", "ne": "≠", "ll": "≪", "gg": "≫", "approx": "≈",
    "sim": "∼", "simeq": "≃", "cong": "≅", "equiv": "≡", "propto": "∝", "prec": "≺", "succ": "≻", "preceq": "⪯",
    "succeq": "⪰", "doteq": "≐", "asymp": "≍", "models": "⊨", "vdash": "⊢", "dashv": "⊣",
    "in": "∈", "notin": "∉", "ni": "∋", "subset": "⊂", "supset": "⊃", "subseteq": "⊆", "supseteq": "⊇",
    "subsetneq": "⊊", "supsetneq": "⊋", "sqsubseteq": "⊑", "sqsupseteq": "⊒", "perp": "⊥", "parallel": "∥",
    "mid": "∣", "nmid": "∤", "smile": "⌣", "frown": "⌢",
    # Arrows
    "to": "→", "rightarrow": "→", "leftarrow": "←", "gets": "←", "leftrightarrow": "↔", "Rightarrow": "⇒",
    "Leftarrow": "⇐", "Leftrightarrow": "⇔", "implies": "⟹", "impliedby": "⟸", "iff": "⟺", "mapsto": "↦",
    "longrightarrow": "⟶", "longleftarrow": "⟵", "longmapsto": "⟼", "uparrow": "↑", "downarrow": "↓",
    "Uparrow": "⇑", "Downarrow": "⇓", "nearrow": "↗", "searrow": "↘", "hookrightarrow": "↪", "rightharpoonup": "⇀",
    # Misc
    "infty": "∞", "partial": "∂", "nabla": "∇", "forall": "∀", "exists": "∃", "nexists": "∄", "neg": "¬", "lnot": "¬",
    "emptyset": "∅", "varnothing": "∅", "hbar": "ℏ", "ell": "ℓ", "Re": "ℜ", "Im": "ℑ", "aleph": "ℵ", "wp": "℘",
    "prime": "′", "top": "⊤", "bot": "⊥", "angle": "∠", "triangle": "△", "square": "□", "Box": "□", "diamond": "⋄",
    "ldots": "…", "dots": "…", "cdots": "⋯", "vdots": "⋮", "ddots": "⋱", "dotsc": "…", "dotsb": "⋯",
    "langle": "⟨", "rangle": "⟩", "lceil": "⌈", "rceil": "⌉", "lfloor": "⌊", "rfloor": "⌋", "|": "‖", "Vert": "‖",
    "vert": "|", "lvert": "|", "rvert": "|", "lVert": "‖", "rVert": "‖", "backslash": "∖", "degree": "°",
    "checkmark": "✓", "therefore": "∴", "because": "∵", "colon": ":", "{": "{", "}": "}", "#": "#", "$": "$",
    "%": "%", "&": "&", "_": "_",
}

NARY = {
    "sum": ("∑", "undOvr"), "prod": ("∏", "undOvr"), "coprod": ("∐", "undOvr"), "bigcup": ("⋃", "undOvr"),
    "bigcap": ("⋂", "undOvr"), "bigvee": ("⋁", "undOvr"), "bigwedge": ("⋀", "undOvr"), "bigoplus": ("⨁", "undOvr"),
    "bigotimes": ("⨂", "undOvr"), "bigsqcup": ("⨆", "undOvr"), "int": ("∫", "subSup"), "iint": ("∬", "subSup"),
    "iiint": ("∭", "subSup"), "oint": ("∮", "subSup"),
}

FUNCTIONS = {
    "sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan", "sinh", "cosh", "tanh", "coth", "log", "ln",
    "lg", "exp", "max", "min", "sup", "inf", "lim", "liminf", "limsup", "det", "dim", "ker", "hom", "deg", "arg", "gcd",
    "Pr", "mod", "bmod",
}
LIMIT_FUNCTIONS = {"lim", "liminf", "limsup", "max", "min", "sup", "inf", "det", "gcd", "Pr", "argmax", "argmin"}

ACCENTS = {
    "hat": "̂", "widehat": "̂", "bar": "̅", "overline": "̅", "tilde": "̃", "widetilde": "̃", "vec": "⃗",
    "dot": "̇", "ddot": "̈", "check": "̌", "breve": "̆", "acute": "́", "grave": "̀", "overrightarrow": "⃗",
}

STYLES = {
    # command: (m:sty, m:scr)
    "mathbf": ("b", None), "boldsymbol": ("bi", None), "bm": ("bi", None), "mathit": ("i", None),
    "mathrm": ("p", None), "mathsf": ("p", "sans-serif"), "mathtt": ("p", "monospace"),
    "mathbb": ("p", "double-struck"), "mathcal": ("p", "script"), "mathscr": ("p", "script"),
    "mathfrak": ("p", "fraktur"), "operatorname": ("p", None),
}

DELIMITERS = {"(": "(", ")": ")", "[": "[", "]": "]", "\\{": "{", "\\}": "}", "|": "|", "\\|": "‖", ".": "",
              "\\langle": "⟨", "\\rangle": "⟩", "\\lceil": "⌈", "\\rceil": "⌉", "\\lfloor": "⌊", "\\rfloor": "⌋",
              "\\lvert": "|", "\\rvert": "|", "\\lVert": "‖", "\\rVert": "‖", "\\vert": "|", "\\Vert": "‖", "/": "/"}

MATRICES = {"matrix": ("", ""), "pmatrix": ("(", ")"), "bmatrix": ("[", "]"), "Bmatrix": ("{", "}"),
            "vmatrix": ("|", "|"), "Vmatrix": ("‖", "‖"), "smallmatrix": ("", ""), "array": ("", "")}

IGNORED = {"displaystyle", "textstyle", "scriptstyle", "scriptscriptstyle", "limits", "nolimits", "nonumber", "notag",
           "mathstrut", "strut", "left.", "right.", "big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr",
           "biggl", "biggr", "Biggl", "Biggr", "relax", "allowbreak", "nobreak"}

SPACES = {",": "\u2009", ":": "\u205f", ";": "\u2004", "quad": "\u2003", "qquad": "\u2003\u2003", " ": " ", "!": "", "enspace": "\u2002", "thinspace": "\u2009"}


# ── Tokens ──────────────────────────────────────────────────────────────────

_TOKEN = re.compile(r"\\([A-Za-z]+)\*?|\\(.)|([{}^_&~])|(\s+)|(%[^\n]*)|(.)", re.DOTALL)


def tokenize(latex: str) -> list[str]:
    tokens: list[str] = []
    for match in _TOKEN.finditer(latex):
        word, symbol, special, space, comment, char = match.groups()
        if comment is not None:
            continue
        if word is not None:
            tokens.append("\\" + word)
        elif symbol is not None:
            tokens.append("\\" + symbol)
        elif special is not None:
            tokens.append(special)
        elif space is not None:
            tokens.append(" ")
        else:
            tokens.append(char)
    return tokens


# ── Macros from the paper's preamble ────────────────────────────────────────

_NEWCOMMAND = re.compile(r"\\(?:re|provide)?newcommand\*?\s*\{?\\([A-Za-z]+)\}?\s*(?:\[(\d)\])?\s*(?:\[[^\]]*\])?\s*\{")
_DEF = re.compile(r"\\def\s*\\([A-Za-z]+)\s*((?:#\d)*)\s*\{")
_OPERATOR = re.compile(r"\\DeclareMathOperator(\*?)\s*\{\\([A-Za-z]+)\}\s*\{([^{}]*)\}")


def _balanced(text: str, start: int) -> tuple[str, int] | None:
    """The group content from an opening brace at ``start - 1``."""
    depth, index = 1, start
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start:index], index + 1
        index += 1
    return None


def parse_macros(preamble: str) -> dict[str, tuple[int, str]]:
    """``{name: (argument count, body)}`` for simple macros in a preamble."""
    macros: dict[str, tuple[int, str]] = {}
    for match in _NEWCOMMAND.finditer(preamble):
        found = _balanced(preamble, match.end())
        if found:
            macros[match.group(1)] = (int(match.group(2) or 0), found[0])
    for match in _DEF.finditer(preamble):
        found = _balanced(preamble, match.end())
        if found:
            macros[match.group(1)] = (len(match.group(2)) // 2, found[0])
    for match in _OPERATOR.finditer(preamble):
        macros[match.group(2)] = (0, f"\\operatorname{{{match.group(3)}}}")
    return macros


# ── Parsing to a small tree, then writing OMML ──────────────────────────────


@dataclass
class _Parser:
    tokens: list[str]
    macros: dict[str, tuple[int, str]] = field(default_factory=dict)
    position: int = 0
    expansions: int = 0

    def peek(self) -> str | None:
        # Spaces mean nothing in math mode; \text reads them through `raw`.
        while self.position < len(self.tokens) and self.tokens[self.position] == " ":
            self.position += 1
        return self.tokens[self.position] if self.position < len(self.tokens) else None

    def raw(self) -> str:
        if self.position >= len(self.tokens):
            raise Unsupported("The equation ended early.")
        token = self.tokens[self.position]
        self.position += 1
        return token

    def take(self) -> str:
        token = self.peek()
        if token is None:
            raise Unsupported("The equation ended early.")
        self.position += 1
        return token

    def expand(self, name: str) -> bool:
        macro = self.macros.get(name)
        if macro is None:
            return False
        self.expansions += 1
        if self.expansions > 200:
            raise Unsupported("A macro expands without end.")
        count, body = macro
        arguments = [self.argument_tokens() for _ in range(count)]
        expanded = body
        for index, argument in enumerate(arguments, start=1):
            # Spaces keep "\\lVert#1" from fusing into one command name.
            expanded = expanded.replace(f"#{index}", " " + " ".join(argument) + " ")
        self.tokens[self.position:self.position] = tokenize(expanded)
        return True

    def argument_tokens(self) -> list[str]:
        token = self.take()
        if token != "{":
            return [token]
        depth, collected = 1, []
        while True:
            token = self.raw()
            if token == "{":
                depth += 1
            elif token == "}":
                depth -= 1
                if depth == 0:
                    return collected
            collected.append(token)

    # Each parse method returns OMML.
    def sequence(self, stop: set[str]) -> str:
        parts: list[str] = []
        while self.peek() is not None and self.peek() not in stop:
            parts.append(self.scripted())
        return "".join(parts)

    def group(self) -> str:
        """A braced group or a single atom (an argument)."""
        if self.peek() == "{":
            self.take()
            content = self.sequence({"}"})
            self.take()
            return content
        return self.atom()

    def raw_text(self) -> str:
        """The literal content of a braced group (for \\text, \\operatorname)."""
        tokens = self.argument_tokens()
        text = []
        for token in tokens:
            if token.startswith("\\") and len(token) == 2:
                text.append(token[1])
            elif token.startswith("\\"):
                text.append(SYMBOLS.get(token[1:], " " if token[1:] in SPACES else token[1:]))
            elif token == "~":
                text.append("\u00a0")
            elif token in "{}":
                continue
            else:
                text.append(token)
        return re.sub(r"\s+", " ", "".join(text))

    def scripted(self) -> str:
        token = self.peek()
        if token in NARY_COMMANDS:
            return self.nary()
        base = self.atom()
        sub = sup = None
        while self.peek() in {"_", "^"}:
            if self.take() == "_":
                sub = self.group()
            else:
                sup = self.group()
        if sub is None and sup is None:
            return base
        base = base or _run("")
        if sub is not None and sup is not None:
            return f"<m:sSubSup><m:e>{base}</m:e><m:sub>{sub}</m:sub><m:sup>{sup}</m:sup></m:sSubSup>"
        if sub is not None:
            return f"<m:sSub><m:e>{base}</m:e><m:sub>{sub}</m:sub></m:sSub>"
        return f"<m:sSup><m:e>{base}</m:e><m:sup>{sup}</m:sup></m:sSup>"

    def nary(self) -> str:
        name = self.take()[1:]
        char, location = NARY[name]
        sub = sup = ""
        while self.peek() in {"_", "^", "\\limits", "\\nolimits"}:
            token = self.take()
            if token == "_":
                sub = self.group()
            elif token == "^":
                sup = self.group()
        body = self.scripted() if self.peek() not in {None, "}", "&", "\\\\", "\\right"} else _run("")
        props = f'<m:chr m:val="{char}"/><m:limLoc m:val="{location}"/>'
        if not sub:
            props += '<m:subHide m:val="1"/>'
        if not sup:
            props += '<m:supHide m:val="1"/>'
        return f"<m:nary><m:naryPr>{props}</m:naryPr><m:sub>{sub}</m:sub><m:sup>{sup}</m:sup><m:e>{body}</m:e></m:nary>"

    def atom(self) -> str:  # noqa: C901 - one dispatch over LaTeX's vocabulary
        token = self.take()
        if token == "{":
            content = self.sequence({"}"})
            self.take()
            return content
        if token == "~":
            return _run("\u00a0")
        if token in {"}", "&"}:
            raise Unsupported(f"Unexpected “{token}”.")
        if not token.startswith("\\"):
            if token.isalpha():
                return _run(token)
            if token == "'":
                return _run("′")
            if token == "-":
                return _run("−")
            return _run(token)
        name = token[1:]
        if self.expand(name):
            return self.atom() if self.peek() is not None else ""
        if name in SPACES:
            return _run(SPACES[name]) if SPACES[name] else ""
        if name in IGNORED:
            return ""
        if name in SYMBOLS:
            return _run(SYMBOLS[name], plain=not SYMBOLS[name].isalpha() or name in {"hbar", "ell", "Re", "Im", "aleph", "wp"})
        if name in {"frac", "dfrac", "tfrac", "cfrac"}:
            numerator = self.group()
            denominator = self.group()
            return f"<m:f><m:num>{numerator}</m:num><m:den>{denominator}</m:den></m:f>"
        if name in {"binom", "dbinom", "tbinom"}:
            top = self.group()
            bottom = self.group()
            fraction = f'<m:f><m:fPr><m:type m:val="noBar"/></m:fPr><m:num>{top}</m:num><m:den>{bottom}</m:den></m:f>'
            return _delimited("(", ")", fraction)
        if name == "sqrt":
            degree = ""
            if self.peek() == "[":
                self.take()
                degree = self.sequence({"]"})
                self.take()
            radicand = self.group()
            hide = "" if degree else '<m:radPr><m:degHide m:val="1"/></m:radPr>'
            return f"<m:rad>{hide}<m:deg>{degree}</m:deg><m:e>{radicand}</m:e></m:rad>"
        if name in ACCENTS:
            base = self.group()
            if name == "overline":
                return f'<m:bar><m:barPr><m:pos m:val="top"/></m:barPr><m:e>{base}</m:e></m:bar>'
            return f'<m:acc><m:accPr><m:chr m:val="{ACCENTS[name]}"/></m:accPr><m:e>{base}</m:e></m:acc>'
        if name == "underline":
            base = self.group()
            return f'<m:bar><m:barPr><m:pos m:val="bot"/></m:barPr><m:e>{base}</m:e></m:bar>'
        if name in {"text", "textrm", "textnormal", "mbox", "textup", "textsf", "texttt"}:
            return _run(self.raw_text(), normal=True)
        if name in {"textit", "emph"}:
            return _run(self.raw_text(), normal=True, italic=True)
        if name == "textbf":
            return _run(self.raw_text(), normal=True, bold=True)
        if name == "operatorname":
            return _run(self.raw_text(), plain=True)
        if name in STYLES:
            style, script = STYLES[name]
            return _restyle(self.group(), style, script)
        if name in FUNCTIONS:
            if name in LIMIT_FUNCTIONS and self.peek() == "_":
                self.take()
                below = self.group()
                return f"<m:limLow><m:e>{_run(name, plain=True)}</m:e><m:lim>{below}</m:lim></m:limLow>"
            return _run(name, plain=True)
        if name == "left":
            opening = self.delimiter()
            content = self.sequence({"\\right"})
            if self.peek() != "\\right":
                raise Unsupported("\\left without \\right.")
            self.take()
            closing = self.delimiter()
            return _delimited(opening, closing, content)
        if name in {"color", "label", "tag", "hspace", "vspace", "phantom", "hphantom", "vphantom"}:
            self.argument_tokens()
            return ""
        if name == "textcolor":
            self.argument_tokens()
            return self.group()
        if name in {"overset", "stackrel"}:
            top = self.group()
            base = self.group()
            return f'<m:limUpp><m:e>{base}</m:e><m:lim>{top}</m:lim></m:limUpp>'
        if name == "underset":
            bottom = self.group()
            base = self.group()
            return f"<m:limLow><m:e>{base}</m:e><m:lim>{bottom}</m:lim></m:limLow>"
        if name == "begin":
            return self.environment()
        if name == "\\":
            raise Unsupported("Line break outside an aligned environment.")
        raise Unsupported(f"\\{name} has no Word equivalent here.")

    def delimiter(self) -> str:
        token = self.take()
        if token in DELIMITERS:
            return DELIMITERS[token]
        if token.startswith("\\") and token[1:] in SYMBOLS:
            return SYMBOLS[token[1:]]
        raise Unsupported(f"Unknown delimiter {token}.")

    def environment(self) -> str:
        name = "".join(self.argument_tokens())
        if name == "array" and self.peek() == "{":
            self.argument_tokens()
        rows = self.rows(name)
        if name in MATRICES:
            columns = max((len(row) for row in rows), default=1)
            body = "".join("<m:mr>" + "".join(f"<m:e>{cell}</m:e>" for cell in row + [""] * (columns - len(row))) + "</m:mr>" for row in rows)
            matrix = f'<m:m><m:mPr><m:mcs><m:mc><m:mcPr><m:count m:val="{columns}"/><m:mcJc m:val="center"/></m:mcPr></m:mc></m:mcs></m:mPr>{body}</m:m>'
            opening, closing = MATRICES[name]
            return _delimited(opening, closing, matrix) if opening else matrix
        if name in {"cases", "dcases"}:
            array = "<m:eqArr>" + "".join("<m:e>" + "".join(row) + "</m:e>" for row in rows) + "</m:eqArr>"
            return _delimited("{", "", array)
        if name in {"aligned", "align", "align*", "gathered", "gather", "gather*", "split", "multline", "multline*", "eqnarray", "eqnarray*", "alignat", "alignedat", "flalign"}:
            return "<m:eqArr>" + "".join("<m:e>" + "".join(row) + "</m:e>" for row in rows) + "</m:eqArr>"
        raise Unsupported(f"The {name} environment has no Word equivalent here.")

    def rows(self, name: str) -> list[list[str]]:
        rows: list[list[str]] = [[]]
        cell = ""
        while True:
            token = self.peek()
            if token is None:
                raise Unsupported(f"\\begin{{{name}}} without \\end.")
            if token == "\\end":
                self.take()
                self.argument_tokens()
                rows[-1].append(cell)
                break
            if token == "&":
                self.take()
                rows[-1].append(cell)
                cell = ""
            elif token == "\\\\":
                self.take()
                if self.peek() == "[":  # \\[2pt]
                    while self.peek() not in {None, "]"}:
                        self.take()
                    self.take()
                rows[-1].append(cell)
                rows.append([])
                cell = ""
            else:
                cell += self.scripted()
        return [row for row in rows if any(row)] or [[""]]


NARY_COMMANDS = {"\\" + name for name in NARY}


def _run(text: str, *, plain: bool = False, normal: bool = False, italic: bool = False, bold: bool = False) -> str:
    props = []
    if normal:
        props.append("<m:nor/>")
        if italic and bold:
            props.append('<m:sty m:val="bi"/>')
        elif italic:
            props.append('<m:sty m:val="i"/>')
        elif bold:
            props.append('<m:sty m:val="b"/>')
    elif plain:
        props.append('<m:sty m:val="p"/>')
    rpr = f"<m:rPr>{''.join(props)}</m:rPr>" if props else ""
    return f'<m:r>{rpr}{M_FONT}<m:t xml:space="preserve">{escape(text)}</m:t></m:r>'


def _restyle(omml: str, style: str, script: str | None) -> str:
    """Applies a math font (\\mathbf, \\mathbb...) to every run inside."""
    props = f'<m:sty m:val="{style}"/>' + (f'<m:scr m:val="{script}"/>' if script else "")

    def restyle_run(match: re.Match[str]) -> str:
        existing = match.group(1) or ""
        if "<m:nor/>" in existing:
            return match.group(0)
        return f"<m:r><m:rPr>{props}</m:rPr>"

    return re.sub(r"<m:r>(?:<m:rPr>(.*?)</m:rPr>)?", restyle_run, omml)


def _delimited(opening: str, closing: str, content: str) -> str:
    return f'<m:d><m:dPr><m:begChr m:val="{escape(opening)}"/><m:endChr m:val="{escape(closing)}"/></m:dPr><m:e>{content}</m:e></m:d>'


_ADJACENT = re.compile(
    r'(<m:r>(?:<m:rPr>(?:(?!</m:rPr>).)*</m:rPr>)?' + re.escape(M_FONT) + r'<m:t xml:space="preserve">)([^<]*)</m:t></m:r>\1([^<]*)</m:t></m:r>'
)


def _merge_runs(omml: str) -> str:
    """Joins neighbouring runs that look the same ("1" "2" → "12")."""
    while True:
        merged = _ADJACENT.sub(lambda match: f"{match.group(1)}{match.group(2)}{match.group(3)}</m:t></m:r>", omml)
        if merged == omml:
            return merged
        omml = merged


def latex_to_omml(latex: str, macros: dict[str, tuple[int, str]] | None = None) -> str:
    """The ``<m:oMath>`` content for a LaTeX formula. Raises Unsupported."""
    parser = _Parser(tokenize(latex), dict(macros or {}))
    content = parser.sequence(set())
    if parser.peek() is not None:
        raise Unsupported(f"Unexpected “{parser.peek()}”.")
    if not content:
        raise Unsupported("The equation is empty.")
    return _merge_runs(content)


def _top_level_breaks(latex: str) -> bool:
    """Whether ``\\\\`` separates lines of the formula itself, not of a matrix
    or cases environment inside it."""
    depth = 0
    for match in re.finditer(r"\\(begin|end)\{[^}]*\}|\\\\", latex):
        if match.group(1) == "begin":
            depth += 1
        elif match.group(1) == "end":
            depth -= 1
        elif depth == 0:
            return True
    return False


def lines_to_omml(latex: str, macros: dict[str, tuple[int, str]] | None = None) -> str:
    """A display formula that may hold ``\\\\`` line breaks (align, gather)."""
    if not _top_level_breaks(latex):
        return latex_to_omml(latex, macros)
    return latex_to_omml(f"\\begin{{aligned}}{latex}\\end{{aligned}}", macros)
