// Reads a .docx with the Write editor's own importer (frontend/src/write/
// importing/docx.ts) and prints what it found as JSON. The desktop's Python
// tests use it to check that Word files written by Recommendica Desktop come
// back into the editor intact.
//
//   node --experimental-strip-types tests/docx_roundtrip.mjs paper.docx

import { readFileSync } from "node:fs";
import { convertDocx } from "../../frontend/src/write/importing/docx.ts";

const bytes = new Uint8Array(readFileSync(process.argv[2]));
const result = convertDocx(bytes);

const summary = { title: result.title, settings: result.settings, preamble: result.preamble ?? "", warnings: result.warnings, bibKeys: [], blocks: [], math: [], citations: [], footnotes: [], raw: [], headings: [], tables: 0, figures: 0, text: [] };
for (const match of result.bib.matchAll(/@\w+\{([^,]+),/g)) summary.bibKeys.push(match[1]);

function walk(node) {
  if (!node || typeof node !== "object") return;
  switch (node.type) {
    case "mathInline":
    case "mathBlock":
      summary.math.push({ type: node.type, latex: node.attrs?.latex ?? "", numbered: node.attrs?.numbered ?? false });
      break;
    case "citation":
      summary.citations.push(...(node.attrs?.keys ?? []));
      break;
    case "footnote":
      summary.footnotes.push(node.attrs?.text ?? "");
      break;
    case "rawLatex":
    case "rawInline":
      summary.raw.push(node.attrs?.source ?? "");
      break;
    case "heading":
      summary.headings.push({ level: node.attrs?.level, numbered: node.attrs?.numbered, text: (node.content ?? []).map((child) => child.text ?? "").join("") });
      break;
    case "tableFigure":
    case "table":
      if (node.type === "tableFigure" || !summary._inFigure) summary.tables += node.type === "tableFigure" ? 1 : 0;
      break;
    case "figure":
      summary.figures += 1;
      break;
    case "text":
      summary.text.push(node.text);
      break;
  }
  for (const child of node.content ?? []) walk(child);
}
for (const block of result.content.content ?? []) {
  summary.blocks.push(block.type);
  walk(block);
}
summary.text = summary.text.join("");
console.log(JSON.stringify(summary));
