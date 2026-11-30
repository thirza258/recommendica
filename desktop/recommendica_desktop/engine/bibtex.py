"""BibTeX: parsing a ``.bib`` database and formatting citations and
reference lists in the two styles the editor offers (numbered IEEE and
author–year APA)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

MONTHS = {"jan": "January", "feb": "February", "mar": "March", "apr": "April", "may": "May", "jun": "June",
          "jul": "July", "aug": "August", "sep": "September", "oct": "October", "nov": "November", "dec": "December"}

_ACCENTS = {"'": "\u0301", "`": "\u0300", "^": "\u0302", '"': "\u0308", "~": "\u0303", "=": "\u0304", ".": "\u0307",
            "u": "\u0306", "v": "\u030c", "H": "\u030b", "c": "\u0327", "k": "\u0328", "r": "\u030a"}
_LETTERS = {"ss": "ß", "ae": "æ", "AE": "Æ", "oe": "œ", "OE": "Œ", "o": "ø", "O": "Ø", "l": "ł", "L": "Ł",
            "aa": "å", "AA": "Å", "i": "ı", "j": "ȷ"}


@dataclass
class Entry:
    type: str
    key: str
    fields: dict[str, str] = field(default_factory=dict)

    def get(self, name: str) -> str:
        return latex_to_text(self.fields.get(name, ""))

    @property
    def authors(self) -> list[tuple[str, str]]:
        """``(last, first)`` pairs; corporate authors have no first name."""
        return split_names(self.fields.get("author") or self.fields.get("editor") or "")

    @property
    def year(self) -> str:
        year = self.get("year") or self.get("date")[:4]
        return year or "n.d."


def latex_to_text(value: str) -> str:
    """Readable text from a BibTeX field: accents, dashes, braces, commands."""
    import unicodedata

    def accent(match: re.Match[str]) -> str:
        mark, letter = match.group(1), match.group(2) or match.group(3) or ""
        if letter in {"i", "\\i"}:
            letter = "ı"
        combined = unicodedata.normalize("NFC", letter.lstrip("\\") + _ACCENTS.get(mark, ""))
        return combined

    text = value
    text = re.sub(r"\\([" + re.escape("'`^\"~=.") + r"])\s*(?:\{\s*(\\?[A-Za-z])\s*\}|(\\?[A-Za-z]))", accent, text)
    text = re.sub(r"\\([uvHckr])\s*(?:\{\s*(\\?[A-Za-z])\s*\}|\s+(\\?[A-Za-z]))", accent, text)
    text = re.sub(r"\\(ss|ae|AE|oe|OE|aa|AA|[oOlL])\b\s*", lambda match: _LETTERS[match.group(1)], text)
    text = text.replace("---", "—").replace("--", "–").replace("~", "\u00a0")
    text = re.sub(r"\\&", "&", text)
    text = re.sub(r"\\([%$#_])", r"\1", text)
    text = re.sub(r"\\(?:textit|emph|textbf|textsc|textrm|texttt|mathrm|url|href\{[^}]*\})\s*", "", text)
    text = re.sub(r"\\[A-Za-z]+\s*", "", text)
    text = text.replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", text).strip()


def split_names(value: str) -> list[tuple[str, str]]:
    names: list[tuple[str, str]] = []
    for raw in re.split(r"\s+and\s+(?![^{]*\})", value.strip()):
        raw = raw.strip()
        if not raw:
            continue
        if raw.startswith("{") and raw.endswith("}"):
            names.append((latex_to_text(raw), ""))
        elif raw.lower() == "others":
            names.append(("others", ""))
        elif "," in raw:
            last, _, first = raw.partition(",")
            names.append((latex_to_text(last), latex_to_text(first)))
        else:
            parts = raw.split()
            # "von" particles stay with the last name.
            split_at = len(parts) - 1
            while split_at > 0 and parts[split_at - 1][:1].islower():
                split_at -= 1
            names.append((latex_to_text(" ".join(parts[split_at:])), latex_to_text(" ".join(parts[:split_at]))))
    return names


def _value(text: str, index: int, strings: dict[str, str]) -> tuple[str, int]:
    """One field value (braced, quoted, number or @string) and the next index."""
    parts: list[str] = []
    while index < len(text):
        while index < len(text) and text[index].isspace():
            index += 1
        if index >= len(text):
            break
        char = text[index]
        if char == "{":
            depth, start = 1, index + 1
            index += 1
            while index < len(text) and depth:
                if text[index] == "\\":
                    index += 2
                    continue
                depth += {"{": 1, "}": -1}.get(text[index], 0)
                index += 1
            parts.append(text[start:index - 1])
        elif char == '"':
            start = index + 1
            index += 1
            depth = 0
            while index < len(text) and (text[index] != '"' or depth):
                if text[index] == "\\":
                    index += 2
                    continue
                depth += {"{": 1, "}": -1}.get(text[index], 0)
                index += 1
            parts.append(text[start:index])
            index += 1
        else:
            match = re.match(r"[^,#}\s]+", text[index:])
            if not match:
                break
            word = match.group(0)
            parts.append(strings.get(word.lower(), MONTHS.get(word.lower()[:3], word) if word.lower()[:3] in MONTHS and not word.isdigit() else word))
            index += len(word)
        while index < len(text) and text[index].isspace():
            index += 1
        if index < len(text) and text[index] == "#":
            index += 1
            continue
        break
    return "".join(parts), index


def parse_bibtex(text: str) -> list[Entry]:
    entries: list[Entry] = []
    strings: dict[str, str] = {}
    for match in re.finditer(r"@\s*([A-Za-z]+)\s*[{(]", text):
        kind = match.group(1).lower()
        index = match.end()
        if kind in {"comment", "preamble"}:
            continue
        if kind == "string":
            name = re.match(r"\s*([A-Za-z][\w:-]*)\s*=", text[index:])
            if name:
                value, _ = _value(text, index + name.end(), strings)
                strings[name.group(1).lower()] = value
            continue
        key_match = re.match(r"\s*([^,\s]+)\s*,", text[index:])
        if not key_match:
            continue
        entry = Entry(kind, key_match.group(1))
        index += key_match.end()
        while index < len(text):
            field_match = re.match(r"\s*([A-Za-z][\w:-]*)\s*=", text[index:])
            if not field_match:
                break
            value, index = _value(text, index + field_match.end(), strings)
            entry.fields[field_match.group(1).lower()] = value.strip()
            while index < len(text) and text[index] in " \t\r\n,":
                index += 1
            if index < len(text) and text[index] in "})":
                break
        entries.append(entry)
    return entries


# ── Formatting ──────────────────────────────────────────────────────────────


def _initials(first: str) -> str:
    return " ".join(f"{part[0]}." for part in re.split(r"[\s.]+", first) if part and part[0].isalpha())


def _ieee_names(names: list[tuple[str, str]]) -> str:
    formatted = [f"{_initials(first)} {last}".strip() for last, first in names if last != "others"]
    if any(last == "others" for last, _ in names) or len(formatted) > 6:
        return f"{formatted[0]} et al."
    if len(formatted) <= 2:
        return " and ".join(formatted)
    return ", ".join(formatted[:-1]) + ", and " + formatted[-1]


def _apa_names(names: list[tuple[str, str]]) -> str:
    formatted = [f"{last}, {_initials(first)}".rstrip(", ") for last, first in names if last != "others"]
    if not formatted:
        return ""
    if len(formatted) == 1:
        return formatted[0]
    if len(formatted) > 20:
        return ", ".join(formatted[:19]) + ", … " + formatted[-1]
    return ", ".join(formatted[:-1]) + ", & " + formatted[-1]


def author_year_label(entry: Entry) -> tuple[str, str]:
    """``("Smith et al.", "2020")`` for in-text author–year citations."""
    names = [last for last, _ in entry.authors if last != "others"]
    if not names:
        author = entry.get("title")[:30] or entry.key
    elif len(names) == 1:
        author = names[0]
    elif len(names) == 2:
        author = f"{names[0]} & {names[1]}"
    else:
        author = f"{names[0]} et al."
    return author, entry.year


def format_reference(entry: Entry, style: str) -> str:
    """One reference-list entry as plain text."""
    title = entry.get("title")
    venue = entry.get("journal") or entry.get("booktitle") or entry.get("publisher") or entry.get("howpublished") or entry.get("school") or entry.get("institution")
    volume, number, pages = entry.get("volume"), entry.get("number"), entry.get("pages").replace("--", "–")
    doi, url = entry.get("doi"), entry.get("url")
    if style == "apa":
        parts = [_apa_names(entry.authors) or title, f"({entry.year})."]
        if entry.authors:
            parts.append(f"{title}.")
        if venue:
            detail = venue
            if volume:
                detail += f", {volume}" + (f"({number})" if number else "")
            if pages:
                detail += f", {pages}"
            parts.append(detail + ".")
        if doi:
            parts.append(f"https://doi.org/{doi}" if not doi.startswith("http") else doi)
        elif url:
            parts.append(url)
        return " ".join(part for part in parts if part)
    parts = [f"{_ieee_names(entry.authors)}," if entry.authors else "", f"“{title},”" if title else ""]
    if venue:
        parts.append(("in " if entry.type in {"inproceedings", "incollection", "conference"} else "") + venue + ",")
    if volume:
        parts.append(f"vol. {volume},")
    if number:
        parts.append(f"no. {number},")
    if pages:
        parts.append(f"pp. {pages},")
    parts.append(f"{entry.year}" + ("," if doi else "."))
    if doi:
        parts.append(f"doi: {doi}.")
    return " ".join(part for part in parts if part)


def word_source_type(entry: Entry) -> str:
    return {
        "article": "JournalArticle",
        "book": "Book",
        "inbook": "BookSection",
        "incollection": "BookSection",
        "inproceedings": "ConferenceProceedings",
        "conference": "ConferenceProceedings",
        "proceedings": "ConferenceProceedings",
        "techreport": "Report",
        "phdthesis": "Report",
        "mastersthesis": "Report",
        "online": "InternetSite",
        "misc": "Misc",
    }.get(entry.type, "Misc")
