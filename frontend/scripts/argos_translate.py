#!/usr/bin/env python3
"""Machine-translate English strings into one language with Argos Translate.

Offline: uses the Argos language packages installed on this machine
(argospm install translate-en_<code>). Run through scripts/translate.mjs,
which decides what needs translating and writes the results; this script only
translates.

    stdin:  {"language": "id", "strings": ["...", ...]}
    stdout: {"<English>": "<translation>", ...}

A string is left out of the output (and so stays English) when the model
drops or duplicates a protected span, so a broken LaTeX command or a lost
{placeholder} never reaches the site. Progress goes to stderr.
"""

from __future__ import annotations

import json
import logging
import re
import sys

# Code and placeholders the model must not touch. Each match is swapped for a
# token like X3X, which survived translation in all five languages in testing
# (unlike <3>, __3__ or #3), and swapped back afterwards.
PROTECTED = re.compile(
    r"""
      \{[a-z_]+\}                                   # message placeholders: {count}
    | ~?\\(?:[a-zA-Z@]+\*?(?:\[[^\]\n]*\])*(?:\{[^{}\n]*\})*|[%$&\#_{}~^\\])   # LaTeX
    | @[a-z]+\{[^}\n]*\}?                           # BibTeX entry heads: @article{key,
    | https?://\S+                                  # URLs
    | \b[\w-]+\.(?:tex|bib|zip|pdf|csv|json|docx|md|txt|ris|py|R|cls|sty)\b   # file names
    | (?<![\w])\.(?:tex|bib|zip|pdf|docx|cls|sty)\b                           # bare extensions
    | \b(?:Recommendica|arXiv|BibTeX|LaTeX|KaTeX|TeX|Zotero|Overleaf|Mendeley|ChatGPT
         |Google\ Scholar|PRISMA|PROSPERO|ORCID|CRediT|ICMJE|CONSORT|STROBE|EQUATOR|COPE
         |MeSH|MEDLINE|SSRN|OSF|IEEEtran|IEEE|APA|Paddle|HyDE|PICO|PCC|DOIs?)\b
                                                    # names, which models transliterate
    | \b(?:AND|OR|NOT)\b                            # Boolean search operators
    | ``|''|\?\?                                    # LaTeX quotes, the ?? of a broken \ref
    | (?<!\S)[\#$%&_{}~^](?!\S)                     # lone special characters in a list
    """,
    re.VERBOSE,
)

# Argos reads a bare "paper" as the material (papel, kertas, 紙, бумага). These
# source words came out right in testing, per language.
PAPER_WORD = {"es": "article", "id": "article", "ru": "article", "ja": "research paper", "zh": "research paper"}
PAPER = re.compile(r"\b(an? )?((?:[Rr]esearch|[Ss]cientific) )?([Pp])aper(s)?\b")


def reword_paper(text: str, language: str) -> str:
    word = PAPER_WORD.get(language)
    if not word:
        return text

    def swap(match: re.Match[str]) -> str:
        article, qualifier, initial, plural = match.groups()
        if qualifier and language in ("ja", "zh"):
            return match.group(0)  # "research paper" already translates well
        noun = word + ("s" if plural else "")
        if initial == "P" and not article and not qualifier:
            noun = noun[0].upper() + noun[1:]
        if article:
            article = ("An " if article[0] == "A" else "an ") if noun[0] in "aeiou" else article
        return (article or "") + (qualifier or "") + noun

    return PAPER.sub(swap, text)


# What still slips through as stationery in Japanese and Chinese. There is no
# such fix for Spanish: "papel" is also "role" ("el papel de…").
STATIONERY = {
    "ja": [("用紙", "論文")],
    "zh": [("纸张", "论文"), ("论文纸", "论文")],
}

CJK_SPACE = re.compile(r"\s+(?=[。、，；：！？）」』])|(?<=[（「『])\s+")


def tidy(text: str, language: str) -> str:
    for wrong, right in STATIONERY.get(language, []):
        text = text.replace(wrong, right)
    if language in ("ja", "zh"):
        text = CJK_SPACE.sub("", text)
    return text.strip()


def translate_one(translation, text: str, language: str) -> str | None:
    spans: list[str] = []

    def protect(match: re.Match[str]) -> str:
        spans.append(match.group(0))
        return f"X{len(spans)}X"

    source = reword_paper(PROTECTED.sub(protect, text), language)
    out = translation.translate(source)
    for index, span in enumerate(spans, start=1):
        token = f"X{index}X"
        # Exactly once, and not run into another X ("X1XXX" happens).
        if out.count(token) != 1 or f"X{token}" in out or f"{token}X" in out:
            return None
        out = out.replace(token, span)
    return tidy(out, language) or None


def main() -> None:
    logging.disable(logging.WARNING)
    import argostranslate.translate as argos

    request = json.load(sys.stdin)
    language = request["language"]
    strings = request["strings"]
    translation = argos.get_translation_from_codes("en", language)
    if translation is None:
        sys.exit(f"No Argos package for en→{language}; install it with argospm.")

    result: dict[str, str] = {}
    dropped = 0
    for done, text in enumerate(strings, start=1):
        translated = translate_one(translation, text, language)
        if translated:
            result[text] = translated
        else:
            dropped += 1
        if done % 50 == 0 or done == len(strings):
            print(f"[{language}] {done}/{len(strings)} ({dropped} kept English)", file=sys.stderr, flush=True)
    json.dump(result, sys.stdout, ensure_ascii=False)


if __name__ == "__main__":
    main()
