"""The canonical model and the converters around it."""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import xml.dom.minidom
import zipfile
from pathlib import Path

import pytest

from conftest import PNG
from recommendica_desktop.assets import AssetStore
from recommendica_desktop.engine.bibtex import format_reference, latex_to_text, parse_bibtex, split_names
from recommendica_desktop.engine.convert import export_visual, visual_document
from recommendica_desktop.engine.docx_writer import image_size, write_docx
from recommendica_desktop.engine.markdown_writer import write_markdown
from recommendica_desktop.engine.model import Citation, CrossRef, Equation, Heading, RawBlock, Table, statistics
from recommendica_desktop.engine.omml import Unsupported, latex_to_omml, lines_to_omml, parse_macros
from recommendica_desktop.engine.report import compare

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"


def resolver(store: AssetStore):
    return store.read


# ── Model ───────────────────────────────────────────────────────────────────


def test_editor_json_maps_to_the_canonical_model(paper_value):
    document = visual_document(paper_value)
    assert document.title_text() == "Retrieval Practice in Introductory Courses"
    assert [len(line) for line in document.metadata.authors] == [1, 1]
    assert document.metadata.abstract and document.metadata.keywords
    headings = [block for block in document.blocks if isinstance(block, Heading)]
    assert [(heading.level, heading.label) for heading in headings] == [(1, "sec:intro"), (2, "")]
    equation = next(block for block in document.blocks if isinstance(block, Equation))
    assert equation.label == "eq:model" and equation.anchor == "eq-model" and equation.numbered
    assert any(isinstance(block, RawBlock) and "tikzpicture" in block.source for block in document.blocks)
    table = next(block for block in document.blocks if isinstance(block, Table))
    assert table.column_count == 2 and table.rows[2][0].colspan == 2
    citations = [item for item in document.walk_inlines() if isinstance(item, Citation)]
    assert citations[0].keys == ["roediger2006", "lewis2020"]
    stats = statistics(document)
    assert stats["sections"] == 2 and stats["equations"] == 1 and stats["figures"] == 1 and stats["tables"] == 1 and stats["citations"] == 2


def test_ids_are_stable_and_unique(paper_value):
    first = visual_document(paper_value).to_json()
    second = visual_document(paper_value).to_json()
    assert first == second
    ids = []

    def collect(value):
        if isinstance(value, dict):
            if "id" in value:
                ids.append(value["id"])
            for item in value.values():
                collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)

    collect(first["blocks"])
    assert len(ids) == len(set(ids))
    assert "section-introduction" in ids or "h-intro" not in ids
    assert any(identifier.startswith("equation") or identifier == "eq-model" for identifier in ids)


# ── Word ────────────────────────────────────────────────────────────────────


def _docx(paper_value, tmp_path: Path) -> zipfile.ZipFile:
    store = AssetStore(tmp_path / "assets")
    result = write_docx(visual_document(paper_value), resolver(store))
    return zipfile.ZipFile(io.BytesIO(result.data)), result


def test_docx_parts_are_well_formed_xml(paper_value, tmp_path):
    archive, _ = _docx(paper_value, tmp_path)
    names = set(archive.namelist())
    assert {"[Content_Types].xml", "word/document.xml", "word/styles.xml", "word/numbering.xml", "word/footnotes.xml", "customXml/item1.xml"} <= names
    assert any(name.startswith("word/media/image1.png") for name in names)
    for name in names:
        if name.endswith((".xml", ".rels")):
            xml.dom.minidom.parseString(archive.read(name))


def test_docx_uses_word_features(paper_value, tmp_path):
    archive, result = _docx(paper_value, tmp_path)
    document = archive.read("word/document.xml").decode()
    styles = archive.read("word/styles.xml").decode()
    assert '<w:pStyle w:val="Heading1"/>' in document and '<w:numId w:val="1"/>' in styles
    assert "CITATION roediger2006 \\l 1033 \\m lewis2020" in document
    assert "<m:oMath>" in document and "SEQ Equation" in document and "SEQ Table" in document and "SEQ Figure" in document
    assert "REF _Ref" in document and "BIBLIOGRAPHY" in document
    assert "<w:footnoteReference" in document and "Quizzes were optional." in archive.read("word/footnotes.xml").decode()
    assert '<w:pStyle w:val="LaTeXSource"/>' in document and "tikzpicture" in document
    assert '<w:gridSpan w:val="2"/>' in document
    assert "<b:Tag>roediger2006</b:Tag>" in archive.read("customXml/item1.xml").decode()
    assert any("LaTeX block" in item.message for item in result.diagnostics)


def test_docx_keeps_the_preamble_in_its_own_custom_xml_part(paper_value, tmp_path):
    archive, _ = _docx(paper_value, tmp_path)
    assert "<b:Tag>roediger2006</b:Tag>" in archive.read("customXml/item1.xml").decode()
    preamble = archive.read("customXml/item2.xml").decode()
    assert '<latexPreamble xmlns="https://recommendica.nevatal.id/ns/latex-preamble">\\newcommand{\\R}{\\mathbb{R}}</latexPreamble>' in preamble
    rels = archive.read("word/_rels/document.xml.rels").decode()
    assert 'Target="../customXml/item2.xml"' in rels
    assert "/customXml/itemProps2.xml" in archive.read("[Content_Types].xml").decode()
    assert "itemProps2.xml" in archive.read("customXml/_rels/item2.xml.rels").decode()
    # A paper without its own preamble has no such part.
    paper_value["preamble"] = ""
    archive, _ = _docx(paper_value, tmp_path)
    assert "customXml/item2.xml" not in archive.namelist()


def test_docx_is_deterministic(paper_value, tmp_path):
    store = AssetStore(tmp_path / "assets")
    first = write_docx(visual_document(paper_value), store.read).data
    second = write_docx(visual_document(paper_value), store.read).data
    assert first == second


def test_docx_falls_back_to_latex_text_for_unsupported_math(paper_value, tmp_path):
    paper_value["content"]["content"].append({"type": "mathBlock", "attrs": {"latex": r"\mysterycommand{x}", "numbered": False}})
    archive, result = _docx(paper_value, tmp_path)
    assert "\\mysterycommand{x}" in archive.read("word/document.xml").decode()
    assert any("kept as LaTeX text" in item.message for item in result.diagnostics)


@pytest.mark.skipif(shutil.which("node") is None or not (FRONTEND / "node_modules").is_dir(), reason="needs Node and the frontend's dependencies")
def test_docx_round_trips_through_the_editors_own_importer(paper_value, tmp_path):
    """The PRD §54 path: a Word file written here, read by the Write editor."""
    store = AssetStore(tmp_path / "assets")
    target = tmp_path / "paper.docx"
    report = export_visual(paper_value, target, "docx", store)
    assert target.is_file() and report.statistics["equations"] == 1
    completed = subprocess.run(
        ["node", "--experimental-strip-types", str(Path(__file__).with_name("docx_roundtrip.mjs")), str(target)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
    found = json.loads(completed.stdout.strip().splitlines()[-1])
    assert found["title"] == "Retrieval Practice in Introductory Courses"
    assert [heading["text"] for heading in found["headings"]] == ["Introduction", "Method"]
    assert all(heading["numbered"] for heading in found["headings"])
    assert sorted(set(found["citations"])) == ["lewis2020", "roediger2006"]
    assert sorted(found["bibKeys"]) == ["lewis2020", "roediger2006"]
    display = [item for item in found["math"] if item["type"] == "mathBlock"]
    assert len(display) == 1 and display[0]["numbered"] and "\\beta" in display[0]["latex"]
    assert any("\\frac" in item["latex"] for item in found["math"] if item["type"] == "mathInline")
    assert found["footnotes"] == ["Quizzes were optional."]
    assert found["raw"] == ["\\begin{tikzpicture}\n\\draw (0,0) -- (1,1);\n\\end{tikzpicture}"]
    assert found["tables"] == 1 and found["figures"] == 1
    assert "See Eq.\u00a0(1) and 1," in found["text"]
    # The paper's own preamble rides along in a custom XML part.
    assert found["preamble"] == r"\newcommand{\R}{\mathbb{R}}"


# ── Office Math ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "latex",
    [
        r"\frac{a+b}{\sqrt[3]{x^2}}",
        r"\sum_{i=1}^{n} x_i^2",
        r"\int_0^1 f(x)\,dx",
        r"\left( \frac{1}{2} \right)",
        r"\begin{pmatrix} a & b \\ c & d \end{pmatrix}",
        r"f(x) = \begin{cases} 1 & x > 0 \\ 0 & \text{otherwise} \end{cases}",
        r"\lim_{x \to 0} \frac{\sin x}{x} = 1",
        r"\mathbf{W} \in \mathbb{R}^{d \times k}",
        r"\hat{\theta} \approx \bar{x} \pm \tilde{y}",
    ],
)
def test_math_converts_to_office_math(latex):
    omml = lines_to_omml(latex)
    xml.dom.minidom.parseString(
        f'<m:oMath xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" '
        f'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">{omml}</m:oMath>'
    )


def test_math_expands_preamble_macros():
    macros = parse_macros(r"\newcommand{\R}{\mathbb{R}}\newcommand{\norm}[1]{\left\lVert#1\right\rVert}\DeclareMathOperator{\argmax}{arg\,max}")
    omml = latex_to_omml(r"\argmax_\theta \norm{x} \in \R", macros)
    assert "double-struck" in omml and "‖" in omml


def test_unknown_math_is_refused_not_guessed():
    with pytest.raises(Unsupported):
        latex_to_omml(r"\tikz \draw (0,0);")


def test_aligned_lines_become_an_equation_array():
    assert lines_to_omml(r"x &= 1 \\ y &= 2").startswith("<m:eqArr>")


# ── Markdown ────────────────────────────────────────────────────────────────


def test_markdown_keeps_math_citations_references_and_raw_latex(paper_value, tmp_path):
    store = AssetStore(tmp_path / "assets")
    result = write_markdown(visual_document(paper_value), store.read, files_folder="paper_files", bib_name="paper.bib")
    text = result.text
    assert text.startswith("---\ntitle: \"Retrieval Practice in Introductory Courses\"")
    assert "bibliography: \"paper.bib\"" in text and "paper.bib" in result.files
    assert "[@roediger2006; @lewis2020]" in text and "@eq-model" in text
    assert "$$\ny_i = \\beta_0" in text and "{#eq:model}" in text
    assert "```{=latex}\n\\begin{tikzpicture}" in text
    assert "Table: Scores by group. {#tab:scores}" in text
    assert "[^1]: Quizzes were optional." in text
    assert "![Two pixels.](paper_files/figure-1.png){#fig:pixels width=50%}" in text
    assert result.files["paper_files/figure-1.png"] == PNG


# ── BibTeX ──────────────────────────────────────────────────────────────────


def test_bibtex_parsing_and_formatting():
    from conftest import BIB

    entries = {entry.key: entry for entry in parse_bibtex(BIB)}
    assert entries["roediger2006"].get("journal") == "Psychological Science"
    assert entries["roediger2006"].authors == [("Roediger", "Henry L."), ("Karpicke", "Jeffrey D.")]
    ieee = format_reference(entries["roediger2006"], "ieee")
    assert ieee.startswith("H. L. Roediger and J. D. Karpicke, “Test-Enhanced Learning") and "vol. 17, no. 3, pp. 249–255, 2006" in ieee
    apa = format_reference(entries["roediger2006"], "apa")
    assert apa.startswith("Roediger, H. L., & Karpicke, J. D. (2006).")
    assert split_names("Ludwig van Beethoven and {World Health Organization}") == [("van Beethoven", "Ludwig"), ("World Health Organization", "")]
    assert latex_to_text(r"Schr\"{o}dinger -- \'Etienne \& Co.") == "Schrödinger – Étienne & Co."


# ── Fidelity ────────────────────────────────────────────────────────────────


def test_fidelity_reports_what_changed(paper_value):
    before = visual_document(paper_value)
    same = compare(before, visual_document(paper_value))
    assert all(row.status in {"ok", "preserved"} for row in same)
    changed_value = json.loads(json.dumps(paper_value))
    blocks = changed_value["content"]["content"]
    blocks[:] = [block for block in blocks if block.get("type") != "mathBlock"]
    rows = {row.category: row for row in compare(before, visual_document(changed_value))}
    assert rows["Equations"].status == "changed"
    assert rows["Sections"].status == "ok"


def test_image_sizes_come_from_the_bytes():
    assert image_size(PNG, "image/png") == (2, 1)
    assert image_size(b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 150"></svg>', "image/svg+xml") == (300, 150)


def test_cross_references_resolve_to_numbers(paper_value, tmp_path):
    archive, _ = _docx(paper_value, tmp_path)
    document = archive.read("word/document.xml").decode()
    # "Eq. (1)" for a reference the editor words itself, "1" for \ref.
    assert "Eq.\u00a0</w:t></w:r><w:r><w:t xml:space=\"preserve\">(</w:t>" in document
    refs = [item for item in visual_document(paper_value).walk_inlines() if isinstance(item, CrossRef)]
    assert [ref.command for ref in refs] == ["", "ref"]
