from __future__ import annotations

import base64
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# A 2×1 PNG (red, blue).
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAIAAAABCAIAAAB7QOjdAAAAEElEQVR4nGP4z8DAwMDAAAAZ/wH/Y8RmPgAAAABJRU5ErkJggg=="
)

BIB = r"""@string{psy = "Psychological Science"}
@article{roediger2006,
  author = {Roediger, Henry L. and Karpicke, Jeffrey D.},
  title = {Test-Enhanced Learning: Taking Memory Tests Improves Long-Term Retention},
  journal = psy,
  year = 2006,
  volume = {17},
  number = {3},
  pages = {249--255},
  doi = {10.1111/j.1467-9280.2006.01693.x}
}
@inproceedings{lewis2020,
  author = {Patrick Lewis and Ethan Perez and others},
  title = {Retrieval-Augmented Generation for Knowledge-Intensive {NLP} Tasks},
  booktitle = {Advances in Neural Information Processing Systems},
  year = {2020}
}
"""


def text(value: str, *marks: str) -> dict:
    node = {"type": "text", "text": value}
    if marks:
        node["marks"] = [{"type": mark} for mark in marks]
    return node


def paragraph(*content: dict) -> dict:
    return {"type": "paragraph", "content": list(content)}


def visual_paper() -> dict:
    """Editor JSON for a small paper using every node the desktop maps."""
    return {
        "type": "doc",
        "content": [
            {"type": "paperTitle", "content": [text("Retrieval Practice in Introductory Courses")]},
            {"type": "paperAuthors", "content": [text("A. Researcher"), {"type": "hardBreak"}, text("University of Somewhere")]},
            {"type": "paperAbstract", "content": [paragraph(text("We study weekly quizzes."))]},
            {"type": "paperKeywords", "content": [text("retrieval practice, quizzes")]},
            {"type": "heading", "attrs": {"level": 1, "numbered": True, "id": "h-intro", "label": "sec:intro"}, "content": [text("Introduction")]},
            paragraph(
                text("Retrieval practice "),
                text("improves", "bold"),
                text(" recall "),
                {"type": "citation", "attrs": {"keys": ["roediger2006", "lewis2020"]}},
                text(". See "),
                {"type": "crossRef", "attrs": {"target": "eq-model"}},
                text(" and "),
                {"type": "crossRef", "attrs": {"target": "tab-scores", "command": "ref"}},
                text(", where "),
                {"type": "mathInline", "attrs": {"latex": r"\alpha^2 + \frac{1}{n}"}},
                text(" holds."),
                {"type": "footnote", "attrs": {"text": "Quizzes were optional."}},
            ),
            {"type": "mathBlock", "attrs": {"latex": r"y_i = \beta_0 + \beta_1 q_i + \varepsilon_i", "numbered": True, "id": "eq-model", "label": "eq:model"}},
            {"type": "heading", "attrs": {"level": 2, "numbered": True, "id": "h-method"}, "content": [text("Method")]},
            {"type": "bulletList", "content": [{"type": "listItem", "content": [paragraph(text("first point"))]}, {"type": "listItem", "content": [paragraph(text("second point"))]}]},
            {"type": "orderedList", "attrs": {"start": 3}, "content": [{"type": "listItem", "content": [paragraph(text("third"))]}]},
            {"type": "rawLatex", "attrs": {"source": "\\begin{tikzpicture}\n\\draw (0,0) -- (1,1);\n\\end{tikzpicture}"}},
            {
                "type": "figure",
                "attrs": {"src": "data:image/png;base64," + base64.b64encode(PNG).decode(), "alt": "Two pixels", "width": 50, "id": "fig-pixels", "label": "fig:pixels"},
                "content": [{"type": "figcaption", "content": [text("Two pixels.")]}],
            },
            {
                "type": "tableFigure",
                "attrs": {"id": "tab-scores", "label": "tab:scores"},
                "content": [
                    {"type": "figcaption", "content": [text("Scores by group.")]},
                    {
                        "type": "table",
                        "content": [
                            {"type": "tableRow", "content": [{"type": "tableHeader", "content": [paragraph(text("Group"))]}, {"type": "tableHeader", "content": [paragraph(text("Mean"))]}]},
                            {"type": "tableRow", "content": [{"type": "tableCell", "content": [paragraph(text("Few"))]}, {"type": "tableCell", "content": [paragraph(text("68.2"))]}]},
                            {"type": "tableRow", "content": [{"type": "tableCell", "attrs": {"colspan": 2}, "content": [paragraph(text("Both groups"))]}]},
                        ],
                    },
                ],
            },
            {"type": "codeBlock", "attrs": {"language": "python"}, "content": [text("print('hi')")]},
            {"type": "bibliography"},
        ],
    }


@pytest.fixture
def paper_value() -> dict:
    return {
        "title": "Retrieval Practice in Introductory Courses",
        "settings": {"citationStyle": "ieee", "numberedHeadings": True, "paper": "a4", "margins": "normal", "columns": 1, "font": "cm", "fontSize": 11, "lineSpacing": 1.15},
        "content": visual_paper(),
        "bib": BIB,
        "preamble": r"\newcommand{\R}{\mathbb{R}}",
        "notice": "",
    }
