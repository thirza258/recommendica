"""Unified academic discovery providers.

Every adapter normalises provider payloads into the internal scholarly item
shape while keeping the raw record.  A provider failure is reported as a
structured status, never as an empty result set: callers can tell "no matches"
from "the source was unreachable".
"""

from __future__ import annotations

import html
import json
import logging
import math
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Iterable

import requests
from django.conf import settings

from ..models import Paper, PaperAuthor, PaperIdentifier, PaperSourceRecord, PaperVersion
from ..models.scholarly import Author, normalize_title

logger = logging.getLogger(__name__)

PROVIDER_ARXIV = "arxiv"
PROVIDER_OPENALEX = "openalex"
PROVIDER_CROSSREF = "crossref"
PROVIDER_SEMANTIC_SCHOLAR = "semantic_scholar"
PROVIDER_PUBMED = "pubmed"
PROVIDER_CORE = "core"
PROVIDER_DOAJ = "doaj"
ALL_PROVIDERS = [
    PROVIDER_ARXIV,
    PROVIDER_OPENALEX,
    PROVIDER_CROSSREF,
    PROVIDER_SEMANTIC_SCHOLAR,
    PROVIDER_PUBMED,
    PROVIDER_CORE,
    PROVIDER_DOAJ,
]


class ProviderError(Exception):
    def __init__(self, message, *, status_code=None, retry_after=None, rate_limited=False):
        super().__init__(message)
        self.status_code = status_code
        self.retry_after = retry_after
        self.rate_limited = rate_limited


@dataclass
class ProviderItem:
    provider: str
    provider_id: str
    title: str
    abstract: str = ""
    publication_year: int | None = None
    authors: list[dict] = field(default_factory=list)
    institutions: list[str] = field(default_factory=list)
    doi: str = ""
    arxiv_id: str = ""
    pmid: str = ""
    url: str = ""
    venue: str = ""
    publication_type: str = ""
    language: str = ""
    citation_count: int | None = None
    open_access: bool | None = None
    licence: str = ""
    keywords: list[str] = field(default_factory=list)
    references: list[str] = field(default_factory=list)
    raw: dict = field(default_factory=dict)
    retrieved_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def as_dict(self):
        data = {
            "provider": self.provider,
            "provider_id": self.provider_id,
            "title": self.title,
            "abstract": self.abstract,
            "publication_year": self.publication_year,
            "authors": self.authors,
            "institutions": self.institutions,
            "doi": self.doi,
            "arxiv_id": self.arxiv_id,
            "pmid": self.pmid,
            "url": self.url,
            "venue": self.venue,
            "publication_type": self.publication_type,
            "language": self.language,
            "citation_count": self.citation_count,
            "open_access": self.open_access,
            "licence": self.licence,
            "keywords": self.keywords,
            "references": self.references,
            "retrieved_at": self.retrieved_at,
            "sources": [{"provider": self.provider, "provider_id": self.provider_id, "url": self.url}],
        }
        return data


@dataclass
class ProviderResult:
    provider: str
    items: list[ProviderItem] = field(default_factory=list)
    error: str = ""
    status_code: int | None = None
    rate_limited: bool = False
    retry_after: float | None = None
    unsupported_filters: list[str] = field(default_factory=list)
    next_cursor: str | None = None

    @property
    def ok(self):
        return not self.error

    def status(self):
        return {
            "provider": self.provider,
            "ok": self.ok,
            "count": len(self.items),
            "error": self.error,
            "status_code": self.status_code,
            "rate_limited": self.rate_limited,
            "retry_after": self.retry_after,
            "unsupported_filters": self.unsupported_filters,
            "next_cursor": self.next_cursor,
        }


def _setting(name, default):
    return getattr(settings, name, default)


def _timeout():
    return float(_setting("RESEARCH_PROVIDER_TIMEOUT", 20))


def _headers(extra=None):
    headers = {
        "User-Agent": _setting(
            "RESEARCH_PROVIDER_USER_AGENT", "Recommendica/1.0 (research platform)"
        ),
        "Accept": "application/json",
    }
    if extra:
        headers.update(extra)
    return headers


def http_get(url, *, params=None, headers=None, timeout=None):
    """Single HTTP entry point so tests can patch one function."""
    try:
        response = requests.get(
            url,
            params=params,
            headers=_headers(headers),
            timeout=timeout or _timeout(),
        )
    except requests.Timeout as exc:
        raise ProviderError(f"Request timed out after {timeout or _timeout():.0f}s") from exc
    except requests.RequestException as exc:
        raise ProviderError(f"Network error: {exc}") from exc
    if response.status_code == 429:
        retry_after = response.headers.get("Retry-After")
        try:
            retry_after = float(retry_after) if retry_after else None
        except ValueError:
            retry_after = None
        raise ProviderError(
            "Provider rate limit reached",
            status_code=429,
            retry_after=retry_after,
            rate_limited=True,
        )
    if response.status_code >= 400:
        raise ProviderError(
            f"Provider returned HTTP {response.status_code}",
            status_code=response.status_code,
        )
    return response


def http_post(url, *, json_body=None, headers=None, timeout=None):
    try:
        response = requests.post(
            url,
            json=json_body,
            headers=_headers(headers),
            timeout=timeout or _timeout(),
        )
    except requests.Timeout as exc:
        raise ProviderError("Request timed out") from exc
    except requests.RequestException as exc:
        raise ProviderError(f"Network error: {exc}") from exc
    if response.status_code == 429:
        raise ProviderError("Provider rate limit reached", status_code=429, rate_limited=True)
    if response.status_code >= 400:
        raise ProviderError(
            f"Provider returned HTTP {response.status_code}", status_code=response.status_code
        )
    return response


def _strip_tags(value):
    if not value:
        return ""
    text = re.sub(r"<[^>]+>", " ", str(value))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _year(value):
    if not value:
        return None
    match = re.search(r"(19|20)\d{2}", str(value))
    return int(match.group(0)) if match else None


def _normalize_doi(value):
    if not value:
        return ""
    value = str(value).strip()
    value = re.sub(r"^https?://(dx\.)?doi\.org/", "", value, flags=re.I)
    value = re.sub(r"^doi:\s*", "", value, flags=re.I)
    return value.lower().strip()


def _normalize_arxiv(value):
    if not value:
        return ""
    value = str(value).strip()
    value = re.sub(r"^https?://arxiv\.org/(abs|pdf)/", "", value, flags=re.I)
    value = re.sub(r"v\d+$", "", value)
    return value


def _apply_local_filters(items: Iterable[ProviderItem], filters: dict) -> list[ProviderItem]:
    year_from = filters.get("year_from")
    year_to = filters.get("year_to")
    min_citations = filters.get("min_citations")
    open_access = filters.get("open_access")
    publication_type = (filters.get("publication_type") or "").lower()
    out = []
    for item in items:
        if year_from and (item.publication_year or 0) < int(year_from):
            continue
        if year_to and (item.publication_year or 9999) > int(year_to):
            continue
        if min_citations is not None and (item.citation_count or 0) < int(min_citations):
            continue
        if open_access is True and item.open_access is not True:
            continue
        if publication_type and publication_type not in (item.publication_type or "").lower():
            continue
        out.append(item)
    return out


# ── arXiv ────────────────────────────────────────────────────────────────────
_ATOM = "{http://www.w3.org/2005/Atom}"
_ARXIV_NS = "{http://arxiv.org/schemas/atom}"


class ArxivProvider:
    name = PROVIDER_ARXIV
    base_url = "https://export.arxiv.org/api/query"

    def search(self, query, filters=None, cursor=None, limit=20):
        filters = filters or {}
        start = int(cursor or 0)
        # arXiv ANDs terms; keep the query as supplied and let the API decide.
        params = {
            "search_query": f"all:{query}",
            "start": start,
            "max_results": min(int(limit), 50),
            "sortBy": "relevance",
            "sortOrder": "descending",
        }
        response = http_get(self.base_url, params=params)
        items = self._parse(response.text)
        unsupported = [
            key for key in ("year_from", "year_to", "publication_type", "open_access", "min_citations")
            if filters.get(key) not in (None, "", False)
        ]
        items = _apply_local_filters(items, filters)
        return ProviderResult(
            provider=self.name,
            items=items,
            unsupported_filters=unsupported,
            next_cursor=str(start + len(items)) if len(items) >= limit else None,
        )

    def _parse(self, text):
        items = []
        try:
            root = ET.fromstring(text)
        except ET.ParseError as exc:
            raise ProviderError(f"Invalid arXiv response: {exc}") from exc
        for entry in root.findall(f"{_ATOM}entry"):
            raw_id = (entry.findtext(f"{_ATOM}id") or "").strip()
            arxiv_id = _normalize_arxiv(raw_id)
            title = _strip_tags(entry.findtext(f"{_ATOM}title"))
            if not arxiv_id or not title:
                continue
            authors = []
            for author in entry.findall(f"{_ATOM}author"):
                name = (author.findtext(f"{_ATOM}name") or "").strip()
                if name:
                    authors.append({"name": name, "affiliations": []})
            doi = _normalize_doi(entry.findtext(f"{_ARXIV_NS}doi"))
            categories = [c.get("term") for c in entry.findall(f"{_ATOM}category") if c.get("term")]
            pdf_url = ""
            for link in entry.findall(f"{_ATOM}link"):
                if link.get("title") == "pdf" or link.get("type") == "application/pdf":
                    pdf_url = link.get("href") or ""
            licence = _strip_tags(entry.findtext(f"{_ARXIV_NS}license"))
            items.append(
                ProviderItem(
                    provider=self.name,
                    provider_id=arxiv_id,
                    title=title,
                    abstract=_strip_tags(entry.findtext(f"{_ATOM}summary")),
                    publication_year=_year(entry.findtext(f"{_ATOM}published")),
                    authors=authors,
                    doi=doi,
                    arxiv_id=arxiv_id,
                    url=raw_id or f"https://arxiv.org/abs/{arxiv_id}",
                    venue=(entry.findtext(f"{_ARXIV_NS}journal_ref") or "arXiv").strip(),
                    publication_type="preprint",
                    citation_count=None,
                    open_access=True,
                    licence=licence,
                    keywords=categories,
                    raw={
                        "id": raw_id,
                        "published": entry.findtext(f"{_ATOM}published"),
                        "updated": entry.findtext(f"{_ATOM}updated"),
                        "pdf_url": pdf_url,
                    },
                )
            )
        return items

    def get_paper(self, identifier):
        identifier = _normalize_arxiv(identifier)
        if not identifier:
            raise ProviderError("An arXiv id is required")
        response = http_get(
            self.base_url, params={"id_list": identifier, "max_results": 1}
        )
        items = self._parse(response.text)
        if not items:
            raise ProviderError("arXiv record not found", status_code=404)
        return items[0]


# ── OpenAlex ─────────────────────────────────────────────────────────────────
class OpenAlexProvider:
    name = PROVIDER_OPENALEX
    base_url = "https://api.openalex.org"

    def search(self, query, filters=None, cursor=None, limit=20):
        filters = filters or {}
        clauses = []
        if filters.get("year_from"):
            clauses.append(f"from_publication_date:{filters['year_from']}-01-01")
        if filters.get("year_to"):
            clauses.append(f"to_publication_date:{filters['year_to']}-12-31")
        if filters.get("open_access") is True:
            clauses.append("is_oa:true")
        if filters.get("publication_type"):
            clauses.append(f"type:{filters['publication_type']}")
        if filters.get("min_citations") is not None:
            clauses.append(f"cited_by_count:>{int(filters['min_citations'])}")
        params = {
            "search": query,
            "per-page": min(int(limit), 50),
            "cursor": cursor or "*",
        }
        if clauses:
            params["filter"] = ",".join(clauses)
        if _setting("OPENALEX_MAILTO", ""):
            params["mailto"] = _setting("OPENALEX_MAILTO", "")
        response = http_get(f"{self.base_url}/works", params=params)
        payload = response.json()
        items = [self._parse(item) for item in payload.get("results", [])]
        items = [item for item in items if item]
        return ProviderResult(
            provider=self.name,
            items=items,
            next_cursor=(payload.get("meta") or {}).get("next_cursor"),
        )

    def _parse(self, item):
        title = _strip_tags(item.get("title") or item.get("display_name"))
        if not title:
            return None
        abstract = self._abstract(item.get("abstract_inverted_index"))
        authors = []
        institutions = []
        for authorship in item.get("authorships", []):
            author = authorship.get("author") or {}
            name = author.get("display_name") or ""
            if name:
                affiliations = [
                    inst.get("display_name")
                    for inst in authorship.get("institutions", [])
                    if inst.get("display_name")
                ]
                authors.append({"name": name, "affiliations": affiliations})
                institutions.extend(affiliations)
        source = ((item.get("primary_location") or {}).get("source") or {})
        doi = _normalize_doi(item.get("doi"))
        ids = item.get("ids") or {}
        arxiv_id = _normalize_arxiv(ids.get("arxiv") or "")
        open_access = (item.get("open_access") or {}).get("is_oa")
        best_oa = item.get("best_oa_location") or {}
        licence = best_oa.get("license") or ""
        return ProviderItem(
            provider=self.name,
            provider_id=str(item.get("id") or doi or title),
            title=title,
            abstract=abstract,
            publication_year=_int(item.get("publication_year")),
            authors=authors,
            institutions=list(dict.fromkeys(institutions)),
            doi=doi,
            arxiv_id=arxiv_id,
            url=item.get("doi") or item.get("id") or "",
            venue=source.get("display_name") or "",
            publication_type=item.get("type") or "",
            language=item.get("language") or "",
            citation_count=_int(item.get("cited_by_count")),
            open_access=bool(open_access) if open_access is not None else None,
            licence=licence,
            keywords=[c.get("display_name") for c in item.get("concepts", [])[:10] if c.get("display_name")],
            references=[
                _normalize_doi(ref) for ref in (item.get("referenced_works") or []) if ref
            ][:100],
            raw={"id": item.get("id"), "type": item.get("type")},
        )

    @staticmethod
    def _abstract(inverted):
        if not inverted:
            return ""
        position_words = []
        for word, positions in inverted.items():
            for pos in positions:
                position_words.append((pos, word))
        return " ".join(word for _, word in sorted(position_words))


# ── Crossref ─────────────────────────────────────────────────────────────────
class CrossrefProvider:
    name = PROVIDER_CROSSREF
    base_url = "https://api.crossref.org"

    def search(self, query, filters=None, cursor=None, limit=20):
        filters = filters or {}
        offset = int(cursor or 0)
        clauses = []
        if filters.get("year_from"):
            clauses.append(f"from-pub-date:{filters['year_from']}-01-01")
        if filters.get("year_to"):
            clauses.append(f"until-pub-date:{filters['year_to']}-12-31")
        if filters.get("publication_type"):
            clauses.append(f"type:{filters['publication_type']}")
        params = {
            "query.bibliographic": query,
            "rows": min(int(limit), 50),
            "offset": offset,
        }
        if clauses:
            params["filter"] = ",".join(clauses)
        if _setting("CROSSREF_MAILTO", ""):
            params["mailto"] = _setting("CROSSREF_MAILTO", "")
        response = http_get(f"{self.base_url}/works", params=params)
        payload = response.json()
        message = payload.get("message") or {}
        items = [self._parse(item) for item in message.get("items", [])]
        items = [item for item in items if item]
        total = message.get("total-results", 0)
        next_cursor = str(offset + len(items)) if offset + len(items) < total else None
        unsupported = [
            key for key in ("open_access", "min_citations") if filters.get(key) not in (None, "", False)
        ]
        return ProviderResult(
            provider=self.name,
            items=_apply_local_filters(items, filters),
            next_cursor=next_cursor,
            unsupported_filters=unsupported,
        )

    def _parse(self, item):
        titles = item.get("title") or []
        title = _strip_tags(titles[0]) if titles else ""
        if not title:
            return None
        authors = []
        for author in item.get("author", []):
            name = " ".join(
                part for part in [author.get("given"), author.get("family")] if part
            ).strip() or author.get("name", "")
            affiliations = [a.get("name") for a in author.get("affiliation", []) if a.get("name")]
            if name:
                authors.append({"name": name, "affiliations": affiliations})
        doi = _normalize_doi(item.get("DOI"))
        published = item.get("published") or item.get("issued") or {}
        parts = published.get("date-parts") or [[None]]
        year = parts[0][0] if parts and parts[0] else None
        licences = [
            lic.get("URL") for lic in item.get("license", []) if lic.get("URL")
        ]
        return ProviderItem(
            provider=self.name,
            provider_id=doi or item.get("URL", "") or title,
            title=title,
            abstract=_strip_tags(item.get("abstract")),
            publication_year=_int(year),
            authors=authors,
            institutions=list(
                dict.fromkeys(
                    aff for author in authors for aff in author.get("affiliations", [])
                )
            ),
            doi=doi,
            url=item.get("URL", ""),
            venue=(item.get("container-title") or [""])[0] if item.get("container-title") else "",
            publication_type=item.get("type") or "",
            language=item.get("language") or "",
            citation_count=_int(item.get("is-referenced-by-count")),
            open_access=None,
            licence=", ".join(filter(None, licences)),
            keywords=item.get("subject") or [],
            references=[
                _normalize_doi(ref.get("DOI")) for ref in item.get("reference", []) if ref.get("DOI")
            ][:100],
            raw={"DOI": doi, "type": item.get("type")},
        )

    def get_paper(self, identifier):
        doi = _normalize_doi(identifier)
        if not doi:
            raise ProviderError("A DOI is required")
        response = http_get(f"{self.base_url}/works/{urllib.parse.quote(doi)}")
        message = (response.json() or {}).get("message") or {}
        item = self._parse(message)
        if not item:
            raise ProviderError("Crossref record not found", status_code=404)
        return item


# ── Semantic Scholar ─────────────────────────────────────────────────────────
class SemanticScholarProvider:
    name = PROVIDER_SEMANTIC_SCHOLAR
    base_url = "https://api.semanticscholar.org/graph/v1"

    def search(self, query, filters=None, cursor=None, limit=20):
        filters = filters or {}
        offset = int(cursor or 0)
        params = {
            "query": query,
            "limit": min(int(limit), 100),
            "offset": offset,
            "fields": "title,abstract,year,authors,externalIds,url,venue,citationCount,"
            "openAccessPdf,publicationTypes,fieldsOfStudy,publicationDate",
        }
        headers = {}
        if _setting("SEMANTIC_SCHOLAR_API_KEY", ""):
            headers["x-api-key"] = _setting("SEMANTIC_SCHOLAR_API_KEY", "")
        response = http_get(f"{self.base_url}/paper/search", params=params, headers=headers)
        payload = response.json()
        items = [self._parse(item) for item in payload.get("data", [])]
        items = [item for item in items if item]
        next_offset = payload.get("next")
        items = _apply_local_filters(items, filters)
        unsupported = [
            key for key in ("publication_type", "open_access") if filters.get(key) not in (None, "", False)
        ]
        return ProviderResult(
            provider=self.name,
            items=items,
            next_cursor=str(next_offset) if next_offset is not None else None,
            unsupported_filters=unsupported,
        )

    def _parse(self, item):
        title = _strip_tags(item.get("title"))
        if not title:
            return None
        external = item.get("externalIds") or {}
        authors = [
            {"name": a.get("name", ""), "affiliations": []}
            for a in item.get("authors", [])
            if a.get("name")
        ]
        oa = item.get("openAccessPdf") or {}
        publication_types = item.get("publicationTypes") or []
        return ProviderItem(
            provider=self.name,
            provider_id=str(item.get("paperId") or external.get("DOI") or title),
            title=title,
            abstract=item.get("abstract") or "",
            publication_year=_int(item.get("year")),
            authors=authors,
            doi=_normalize_doi(external.get("DOI")),
            arxiv_id=_normalize_arxiv(external.get("ArXiv") or ""),
            pmid=str(external.get("PubMed") or ""),
            url=item.get("url") or "",
            venue=item.get("venue") or "",
            publication_type=", ".join(publication_types),
            citation_count=_int(item.get("citationCount")),
            open_access=bool(oa.get("url")) if oa else None,
            keywords=item.get("fieldsOfStudy") or [],
            raw={"paperId": item.get("paperId")},
        )


# ── PubMed ───────────────────────────────────────────────────────────────────
class PubMedProvider:
    name = PROVIDER_PUBMED
    base_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"

    def search(self, query, filters=None, cursor=None, limit=20):
        filters = filters or {}
        offset = int(cursor or 0)
        term = query
        if filters.get("year_from") or filters.get("year_to"):
            start = filters.get("year_from", 1900)
            end = filters.get("year_to", date.today().year)
            term = f"({term}) AND ({start}:{end}[dp])"
        params = {
            "db": "pubmed",
            "term": term,
            "retmode": "json",
            "retstart": offset,
            "retmax": min(int(limit), 100),
        }
        if _setting("PUBMED_API_KEY", ""):
            params["api_key"] = _setting("PUBMED_API_KEY", "")
        response = http_get(f"{self.base_url}/esearch.fcgi", params=params)
        payload = response.json().get("esearchresult") or {}
        ids = payload.get("idlist") or []
        items = self._fetch(ids) if ids else []
        unsupported = [
            key
            for key in ("publication_type", "open_access", "min_citations")
            if filters.get(key) not in (None, "", False)
        ]
        return ProviderResult(
            provider=self.name,
            items=_apply_local_filters(items, filters),
            next_cursor=str(offset + len(ids)) if len(ids) >= limit else None,
            unsupported_filters=unsupported,
        )

    def _fetch(self, ids):
        params = {"db": "pubmed", "id": ",".join(ids), "retmode": "xml"}
        if _setting("PUBMED_API_KEY", ""):
            params["api_key"] = _setting("PUBMED_API_KEY", "")
        response = http_get(f"{self.base_url}/efetch.fcgi", params=params)
        try:
            root = ET.fromstring(response.text)
        except ET.ParseError as exc:
            raise ProviderError(f"Invalid PubMed response: {exc}") from exc
        items = []
        for article in root.findall(".//PubmedArticle"):
            items.append(self._parse(article))
        return [item for item in items if item]

    def _parse(self, article):
        citation = article.find("MedlineCitation")
        if citation is None:
            return None
        art = citation.find("Article")
        if art is None:
            return None
        title = _strip_tags("".join(art.find("ArticleTitle").itertext()) if art.find("ArticleTitle") is not None else "")
        if not title:
            return None
        authors = []
        author_list = art.find("AuthorList")
        if author_list is not None:
            for author in author_list.findall("Author"):
                name = " ".join(
                    part for part in [author.findtext("ForeName"), author.findtext("LastName")] if part
                ).strip() or author.findtext("CollectiveName") or ""
                if name:
                    authors.append({"name": name, "affiliations": []})
        doi = ""
        for article_id in article.findall(".//ArticleId"):
            if article_id.get("IdType") == "doi":
                doi = _normalize_doi(article_id.text)
        pmid = citation.findtext("PMID") or ""
        pub_date = art.find("Journal/JournalIssue/PubDate")
        year = _year(pub_date.findtext("Year") if pub_date is not None else "")
        journal = art.findtext("Journal/Title") or ""
        keywords = [
            kw.text for kw in citation.findall("KeywordList/Keyword") if kw.text
        ]
        return ProviderItem(
            provider=self.name,
            provider_id=pmid,
            title=title,
            abstract=" ".join(
                "".join(node.itertext()) for node in art.findall("Abstract/AbstractText")
            ).strip(),
            publication_year=year,
            authors=authors,
            doi=doi,
            pmid=pmid,
            url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else "",
            venue=journal,
            publication_type="journal-article",
            open_access=True,  # PubMed records are freely discoverable; full text may not be.
            keywords=keywords,
            raw={"pmid": pmid},
        )


# ── CORE ─────────────────────────────────────────────────────────────────────
class CoreProvider:
    name = PROVIDER_CORE
    base_url = "https://api.core.ac.uk/v3"

    def search(self, query, filters=None, cursor=None, limit=20):
        if not _setting("CORE_API_KEY", ""):
            raise ProviderError("CORE API key is not configured", status_code=503)
        filters = filters or {}
        offset = int(cursor or 0)
        body = {"q": query, "limit": min(int(limit), 100), "offset": offset}
        response = http_post(
            f"{self.base_url}/search/works",
            json_body=body,
            headers={"Authorization": f"Bearer {_setting('CORE_API_KEY', '')}"},
        )
        payload = response.json()
        items = [self._parse(item) for item in payload.get("results", [])]
        items = [item for item in items if item]
        unsupported = [
            key
            for key in ("year_from", "year_to", "publication_type", "open_access", "min_citations")
            if filters.get(key) not in (None, "", False)
        ]
        return ProviderResult(
            provider=self.name,
            items=_apply_local_filters(items, filters),
            next_cursor=str(offset + len(items)) if payload.get("totalHits", 0) > offset + len(items) else None,
            unsupported_filters=unsupported,
        )

    def _parse(self, item):
        title = _strip_tags(item.get("title"))
        if not title:
            return None
        authors = []
        for author in item.get("authors", []):
            name = author.get("name") if isinstance(author, dict) else str(author)
            if name:
                authors.append({"name": name, "affiliations": []})
        doi = _normalize_doi(item.get("doi"))
        return ProviderItem(
            provider=self.name,
            provider_id=str(item.get("id") or doi or title),
            title=title,
            abstract=item.get("abstract") or "",
            publication_year=_int(item.get("yearPublished")),
            authors=authors,
            doi=doi,
            url=item.get("downloadUrl") or (item.get("links") or [{}])[0].get("url", ""),
            venue=(item.get("publisher") or ""),
            publication_type=",".join(item.get("documentType") or []),
            citation_count=_int(item.get("citationCount")),
            open_access=bool(item.get("downloadUrl")),
            keywords=item.get("fieldOfStudy") or [],
            raw={"id": item.get("id")},
        )


# ── DOAJ ─────────────────────────────────────────────────────────────────────
class DoajProvider:
    name = PROVIDER_DOAJ
    base_url = "https://doaj.org/api/search"

    def search(self, query, filters=None, cursor=None, limit=20):
        filters = filters or {}
        page = int(cursor or 1)
        encoded = urllib.parse.quote(query, safe="")
        params = {"page": page, "pageSize": min(int(limit), 100)}
        headers = {}
        if _setting("DOAJ_API_KEY", ""):
            headers["Authorization"] = f"Token {_setting('DOAJ_API_KEY', '')}"
        response = http_get(f"{self.base_url}/articles/{encoded}", params=params, headers=headers)
        payload = response.json()
        items = [self._parse(item) for item in payload.get("results", [])]
        items = [item for item in items if item]
        unsupported = [
            key
            for key in ("year_from", "year_to", "publication_type", "min_citations")
            if filters.get(key) not in (None, "", False)
        ]
        next_page = page + 1 if payload.get("total", 0) > page * int(limit) else None
        return ProviderResult(
            provider=self.name,
            items=_apply_local_filters(items, filters),
            next_cursor=str(next_page) if next_page else None,
            unsupported_filters=unsupported,
        )

    def _parse(self, item):
        bib = item.get("bibjson") or {}
        title = _strip_tags(bib.get("title"))
        if not title:
            return None
        authors = [
            {"name": author.get("name", ""), "affiliations": [author.get("affiliation", "")]}
            for author in bib.get("author", [])
            if author.get("name")
        ]
        doi = ""
        for identifier in bib.get("identifier", []):
            if identifier.get("type", "").lower() == "doi":
                doi = _normalize_doi(identifier.get("id"))
        links = bib.get("link") or []
        url = links[0].get("url", "") if links else ""
        journal = bib.get("journal") or {}
        return ProviderItem(
            provider=self.name,
            provider_id=str(item.get("id") or doi or title),
            title=title,
            abstract=bib.get("abstract") or "",
            publication_year=_int(bib.get("year")),
            authors=authors,
            doi=doi,
            url=url,
            venue=journal.get("title") or "",
            publication_type="journal-article",
            language=bib.get("language", [""])[0] if isinstance(bib.get("language"), list) else "",
            open_access=True,
            licence=", ".join(journal.get("license", []) or []),
            keywords=bib.get("keywords") or [],
            raw={"id": item.get("id")},
        )


PROVIDER_CLASSES = {
    PROVIDER_ARXIV: ArxivProvider,
    PROVIDER_OPENALEX: OpenAlexProvider,
    PROVIDER_CROSSREF: CrossrefProvider,
    PROVIDER_SEMANTIC_SCHOLAR: SemanticScholarProvider,
    PROVIDER_PUBMED: PubMedProvider,
    PROVIDER_CORE: CoreProvider,
    PROVIDER_DOAJ: DoajProvider,
}


def available_providers():
    status = {}
    for name in ALL_PROVIDERS:
        reason = ""
        if name == PROVIDER_CORE and not _setting("CORE_API_KEY", ""):
            reason = "CORE_API_KEY is not configured"
        status[name] = {"provider": name, "available": not reason, "reason": reason}
    return status


def _get_provider(name):
    cls = PROVIDER_CLASSES.get(name)
    if not cls:
        raise ProviderError(f"Unknown provider: {name}")
    return cls()


def search_provider(name, query, filters=None, cursor=None, limit=20):
    started = time.monotonic()
    provider = _get_provider(name)
    try:
        result = provider.search(query, filters=filters, cursor=cursor, limit=limit)
    except ProviderError as exc:
        result = ProviderResult(
            provider=name,
            error=str(exc),
            status_code=exc.status_code,
            rate_limited=exc.rate_limited,
            retry_after=exc.retry_after,
        )
    except Exception as exc:  # malformed provider payloads must not break others
        logger.exception("Provider %s failed", name)
        result = ProviderResult(provider=name, error=f"Unexpected provider error: {exc}")
    result.duration_ms = int((time.monotonic() - started) * 1000)
    return result


def search_all(query, providers=None, filters=None, limit=20, cursors=None, max_workers=7):
    """Search providers concurrently.  One failure never hides another's data."""
    providers = [p for p in (providers or ALL_PROVIDERS) if p in PROVIDER_CLASSES]
    if not providers:
        providers = list(PROVIDER_CLASSES)
    cursors = cursors or {}
    results = {}
    with ThreadPoolExecutor(max_workers=min(max_workers, len(providers))) as pool:
        futures = {
            pool.submit(
                search_provider, name, query, filters, cursors.get(name), limit
            ): name
            for name in providers
        }
        for future in as_completed(futures):
            name = futures[future]
            try:
                results[name] = future.result()
            except Exception as exc:  # pragma: no cover - defensive
                results[name] = ProviderResult(provider=name, error=str(exc))
    ordered = [results[name] for name in providers if name in results]
    all_items = []
    unsupported = {}
    for result in ordered:
        all_items.extend(result.items)
        if result.unsupported_filters:
            unsupported[result.provider] = result.unsupported_filters
    merged, duplicate_count = merge_duplicates(all_items)
    return {
        "items": merged,
        "duplicate_count": duplicate_count,
        "provider_status": {r.provider: r.status() for r in ordered},
        "unsupported_filters": unsupported,
        "next_cursors": {
            r.provider: r.next_cursor
            for r in ordered
            if r.next_cursor
        },
    }


def _identity_keys(item):
    keys = []
    if item.doi:
        keys.append(("doi", item.doi.lower()))
    if item.arxiv_id:
        keys.append(("arxiv", item.arxiv_id.lower()))
    if item.pmid:
        keys.append(("pmid", item.pmid))
    if item.title:
        keys.append(("title", f"{normalize_title(item.title)}|{item.publication_year or ''}"))
    return keys


def merge_duplicates(items):
    """Consolidate provider results without losing provenance."""
    merged = []
    index = {}
    duplicate_count = 0
    for item in items:
        match = None
        for key in _identity_keys(item):
            if key in index:
                match = index[key]
                break
        if match is None:
            data = item.as_dict()
            merged.append(data)
            for key in _identity_keys(item):
                index[key] = data
            continue
        duplicate_count += 1
        # Preserve every provider source.
        for source in item.as_dict()["sources"]:
            if source not in match["sources"]:
                match["sources"].append(source)
        match["providers"] = sorted({s["provider"] for s in match["sources"]})
        if len(item.abstract or "") > len(match.get("abstract") or ""):
            match["abstract"] = item.abstract
        if item.doi and not match.get("doi"):
            match["doi"] = item.doi
        if item.arxiv_id and not match.get("arxiv_id"):
            match["arxiv_id"] = item.arxiv_id
        if item.pmid and not match.get("pmid"):
            match["pmid"] = item.pmid
        if item.citation_count is not None:
            match["citation_count"] = max(match.get("citation_count") or 0, item.citation_count)
        if item.open_access and not match.get("open_access"):
            match["open_access"] = True
        match["keywords"] = sorted(set((match.get("keywords") or []) + (item.keywords or [])))[:30]
    for data in merged:
        data.setdefault("providers", sorted({s["provider"] for s in data["sources"]}))
    return merged, duplicate_count


# ── Ranking ──────────────────────────────────────────────────────────────────
DEFAULT_RANKING = {
    "relevance": 0.60,
    "recency": 0.15,
    # Citation influence is a signal, not a proxy for scientific quality.
    "citation": 0.10,
    "open_access": 0.10,
    "source_agreement": 0.05,
}


def _tokens(text):
    return [t for t in re.findall(r"[a-z0-9]{2,}", (text or "").lower())]


def lexical_score(query, item):
    query_terms = set(_tokens(query))
    if not query_terms:
        return 0.0
    title = set(_tokens(item.get("title", "")))
    abstract = set(_tokens(item.get("abstract", "")))
    keywords = set()
    for keyword in item.get("keywords", []) or []:
        keywords.update(_tokens(str(keyword)))
    title_hits = len(query_terms & title) / len(query_terms)
    abstract_hits = len(query_terms & abstract) / len(query_terms)
    keyword_hits = len(query_terms & keywords) / len(query_terms)
    return min(1.0, 0.55 * title_hits + 0.30 * abstract_hits + 0.15 * keyword_hits)


def rank_items(items, query, weights=None, current_year=None):
    weights = {**DEFAULT_RANKING, **(weights or {})}
    total_weight = sum(weights.values()) or 1.0
    current_year = current_year or date.today().year
    max_citations = max([(item.get("citation_count") or 0) for item in items] or [1])
    for item in items:
        relevance = lexical_score(query, item)
        year = item.get("publication_year") or current_year
        age = max(0, current_year - year)
        recency = 1.0 / (1.0 + age / 5.0)
        citation = (
            math.log1p(item.get("citation_count") or 0) / math.log1p(max_citations)
            if max_citations > 1
            else 0.0
        )
        open_access = 1.0 if item.get("open_access") else 0.0
        agreement = min(1.0, len(item.get("providers") or item.get("sources") or []) / 3.0)
        item["ranking"] = {
            "relevance": round(relevance, 4),
            "recency": round(recency, 4),
            "citation": round(citation, 4),
            "open_access": round(open_access, 4),
            "source_agreement": round(agreement, 4),
            "weights": weights,
            "score": round(
                (
                    weights["relevance"] * relevance
                    + weights["recency"] * recency
                    + weights["citation"] * citation
                    + weights["open_access"] * open_access
                    + weights["source_agreement"] * agreement
                )
                / total_weight,
                6,
            ),
        }
    items.sort(
        key=lambda item: (
            -item["ranking"]["score"],
            item.get("title", "").lower(),
        )
    )
    return items, {"weights": weights, "current_year": current_year}


def search_and_rank(query, providers=None, filters=None, limit=20, cursors=None, weights=None):
    search_result = search_all(
        query, providers=providers, filters=filters, limit=limit, cursors=cursors
    )
    ranked, ranking_config = rank_items(search_result["items"], query, weights=weights)
    return {
        **search_result,
        "items": ranked,
        "ranking_config": ranking_config,
    }


# ── Persistence ──────────────────────────────────────────────────────────────
def _find_existing_paper(item):
    if item.get("doi"):
        existing = Paper.objects.filter(doi__iexact=item["doi"]).first()
        if existing:
            return existing
    if item.get("arxiv_id"):
        existing = Paper.objects.filter(arxiv_id__iexact=item["arxiv_id"]).first()
        if existing:
            return existing
    if item.get("pmid"):
        identifier = PaperIdentifier.objects.filter(
            identifier_type=PaperIdentifier.TYPE_PMID,
            identifier_value=item["pmid"],
        ).first()
        if identifier:
            return identifier.paper
    normalized = normalize_title(item.get("title", ""))
    if normalized:
        return Paper.objects.filter(
            normalized_title=normalized,
            publication_year=item.get("publication_year"),
        ).first()
    return None


def upsert_papers(items):
    """Create or enrich canonical Paper records from normalized provider items.

    Enrichment only fills blanks and refreshes volatile metrics; it never
    overwrites a value an editor has already verified with a lower-quality
    provider value.
    """
    papers = []
    for item in items:
        title = (item.get("title") or "").strip()
        if not title:
            continue
        paper = _find_existing_paper(item)
        created = False
        oa_value = item.get("open_access")
        if isinstance(oa_value, dict):
            oa_value = oa_value.get("is_oa")
        if paper is None:
            paper = Paper(
                canonical_title=title[:500],
                normalized_title=normalize_title(title),
                abstract=item.get("abstract") or "",
                publication_year=item.get("publication_year"),
                publication_type=item.get("publication_type") or "",
                journal=item.get("venue") or "",
                venue=item.get("venue") or "",
                language=item.get("language") or "",
                doi=_normalize_doi(item.get("doi")),
                arxiv_id=_normalize_arxiv(item.get("arxiv_id")),
                open_access=bool(oa_value) if oa_value is not None else None,
                citation_count=item.get("citation_count"),
                license=item.get("licence") or "",
                keywords=item.get("keywords") or [],
                metadata_status=Paper.METADATA_PARTIAL,
            )
            paper.save()
            created = True
        else:
            if not paper.abstract and item.get("abstract"):
                paper.abstract = item["abstract"]
            if not paper.doi and item.get("doi"):
                paper.doi = _normalize_doi(item["doi"])
            if not paper.arxiv_id and item.get("arxiv_id"):
                paper.arxiv_id = _normalize_arxiv(item["arxiv_id"])
            if paper.citation_count is None and item.get("citation_count") is not None:
                paper.citation_count = item["citation_count"]
            else:
                paper.citation_count = max(
                    paper.citation_count or 0, item.get("citation_count") or 0
                )
            if paper.open_access is None and oa_value is not None:
                paper.open_access = bool(oa_value)
            if not paper.keywords and item.get("keywords"):
                paper.keywords = item["keywords"][:30]
            paper.save()

        if item.get("doi"):
            PaperIdentifier.objects.get_or_create(
                identifier_type=PaperIdentifier.TYPE_DOI,
                identifier_value=_normalize_doi(item["doi"]),
                defaults={"paper": paper, "provider": item.get("provider", ""), "is_primary": True},
            )
        if item.get("arxiv_id"):
            PaperIdentifier.objects.get_or_create(
                identifier_type=PaperIdentifier.TYPE_ARXIV,
                identifier_value=_normalize_arxiv(item["arxiv_id"]),
                defaults={"paper": paper, "provider": item.get("provider", "")},
            )
        if item.get("pmid"):
            PaperIdentifier.objects.get_or_create(
                identifier_type=PaperIdentifier.TYPE_PMID,
                identifier_value=str(item["pmid"]),
                defaults={"paper": paper, "provider": item.get("provider", "")},
            )

        for order, author_data in enumerate(item.get("authors") or [], start=1):
            name = (author_data.get("name") if isinstance(author_data, dict) else str(author_data)).strip()
            if not name:
                continue
            author, _ = Author.objects.get_or_create(
                canonical_name=name[:300],
                defaults={"orcid_id": author_data.get("orcid") or "" if isinstance(author_data, dict) else ""},
            )
            PaperAuthor.objects.get_or_create(
                paper=paper, author=author, defaults={"author_order": order}
            )

        provider = item.get("provider") or "unknown"
        provider_id = str(item.get("provider_id") or item.get("doi") or item.get("url") or title)
        source_url = item.get("url") or item.get("source_url") or ""
        raw = item.get("raw") or {k: v for k, v in item.items() if k != "raw"}
        source, source_created = PaperSourceRecord.objects.get_or_create(
            provider=provider,
            provider_record_id=provider_id[:300],
            defaults={
                "paper": paper,
                "source_url": source_url[:1000],
                "retrieved_at": datetime.now(timezone.utc),
                "licence": item.get("licence") or "",
                "raw_metadata": raw,
            },
        )
        if not source_created:
            source.retrieved_at = datetime.now(timezone.utc)
            source.raw_metadata = raw
            source.save(update_fields=["retrieved_at", "raw_metadata"])

        if not paper.versions.exists():
            PaperVersion.objects.create(
                paper=paper,
                version_type=PaperVersion.VERSION_PREPRINT
                if (item.get("publication_type") or "").lower().startswith("preprint")
                else PaperVersion.VERSION_PUBLISHED,
                source_url=source_url[:1000],
                published_at=date(item["publication_year"], 1, 1)
                if item.get("publication_year")
                else None,
                metadata={"provider": provider, "provider_id": provider_id},
            )
        if paper.metadata_status != Paper.METADATA_VERIFIED:
            paper.metadata_status = Paper.METADATA_VERIFIED if item.get("doi") or source_created else Paper.METADATA_PARTIAL
            paper.save(update_fields=["metadata_status", "updated_at"])
        papers.append(paper)
    return papers


def resolve_doi(doi):
    """Resolve a DOI through Crossref, returning a normalized provider item."""
    item = CrossrefProvider().get_paper(doi)
    return item.as_dict()


def fetch_paper(identifier, provider=None):
    """Fetch one paper by identifier, trying sensible providers in order."""
    identifier = (identifier or "").strip()
    if not identifier:
        raise ProviderError("An identifier is required")
    if provider:
        cls = PROVIDER_CLASSES.get(provider)
        if not cls or not hasattr(cls, "get_paper"):
            # Fall back to a one-result search.
            result = search_provider(provider, identifier, limit=1)
            if result.items:
                return result.items[0].as_dict()
            raise ProviderError(result.error or "Paper not found", status_code=result.status_code or 404)
        return cls().get_paper(identifier).as_dict()
    if re.match(r"^(10\.\d{4,9}/)", identifier):
        return resolve_doi(identifier)
    if re.match(r"^(\d{4}\.\d{4,5}|[a-z\-]+(\.[A-Z]{2})?/\d{7})", identifier, re.I):
        return ArxivProvider().get_paper(identifier).as_dict()
    # Last resort: a provider search by title.
    result = search_provider(PROVIDER_OPENALEX, identifier, limit=1)
    if result.items:
        return result.items[0].as_dict()
    raise ProviderError("Paper not found", status_code=404)

# ── Citation graph lookups ───────────────────────────────────────────────────
def _openalex_work_id(paper):
    for record in paper.source_records.all():
        raw = record.raw_metadata or {}
        candidate = raw.get("id") or ""
        if isinstance(candidate, str) and "openalex.org/" in candidate:
            return candidate.rstrip("/").split("/")[-1]
    if paper.doi:
        try:
            response = http_get(
                f"{OpenAlexProvider.base_url}/works/https://doi.org/{paper.doi}"
            )
            payload = response.json()
            return (payload.get("id") or "").rstrip("/").split("/")[-1]
        except Exception:
            return ""
    return ""


def references_for(paper):
    """Local reference links from stored provider metadata."""
    identifiers = []
    for record in paper.source_records.all():
        for reference in (record.raw_metadata or {}).get("references", []) or []:
            value = str(reference).strip()
            if value:
                identifiers.append(value)
    identifiers = list(dict.fromkeys(identifiers))
    local = {}
    if identifiers:
        dois = [value.lower() for value in identifiers if value.lower().startswith("10.")]
        for match in Paper.objects.filter(doi__in=dois):
            local[match.doi.lower()] = match
    return {
        "paper_id": str(paper.id),
        "references": [
            {
                "identifier": identifier,
                "local_paper_id": str(local[identifier.lower()].id)
                if identifier.lower() in local
                else None,
                "title": local[identifier.lower()].canonical_title
                if identifier.lower() in local
                else "",
            }
            for identifier in identifiers
        ],
        "provenance": "References are copied from provider metadata when the provider supplies "
        "them; absence means the provider did not include a reference list.",
    }


def citations_for(paper, limit=50):
    """Citations of a paper via OpenAlex, with structured failure reporting."""
    work_id = _openalex_work_id(paper)
    if not work_id:
        return {
            "paper_id": str(paper.id),
            "citations": [],
            "status": {
                "provider": PROVIDER_OPENALEX,
                "ok": False,
                "error": "No OpenAlex work identifier was available for this paper.",
            },
        }
    try:
        params = {
            "filter": f"cites:{work_id}",
            "per-page": min(int(limit), 100),
        }
        if _setting("OPENALEX_MAILTO", ""):
            params["mailto"] = _setting("OPENALEX_MAILTO", "")
        response = http_get(f"{OpenAlexProvider.base_url}/works", params=params)
        payload = response.json()
        parser = OpenAlexProvider()
        items = [parser._parse(item) for item in payload.get("results", [])]
        items = [item.as_dict() for item in items if item]
        return {
            "paper_id": str(paper.id),
            "citations": items,
            "status": {"provider": PROVIDER_OPENALEX, "ok": True, "count": len(items)},
        }
    except Exception as exc:
        return {
            "paper_id": str(paper.id),
            "citations": [],
            "status": {"provider": PROVIDER_OPENALEX, "ok": False, "error": str(exc)},
        }
