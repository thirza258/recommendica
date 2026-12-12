"""Passage-level evidence retrieval and claim support scoring.

The scoring is deliberately lexical and inspectable: every relationship can be
traced to the exact passage and offsets that produced it.  An embedding can
augment this later, but it never replaces the excerpt.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from ..models import DocumentPassage

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "by", "for", "from",
    "has", "have", "in", "into", "is", "it", "its", "of", "on", "or", "that",
    "the", "their", "this", "to", "was", "were", "with", "we", "our", "these",
    "those", "which", "using", "used", "study", "studies", "paper", "results",
    "research", "however", "also", "than", "that", "can", "may", "not",
}
NEGATIVE_CUES = re.compile(
    r"\b(no significant|not significant|did not|does not|failed to|contrary to|"
    r"contradict\w*|inconsistent|no evidence|unlike|whereas|in contrast|"
    r"limitation\w*|cannot|unable)\b",
    re.I,
)
FINDING_CUES = re.compile(
    r"\b(we find|we found|results show|results suggest|findings? (?:show|suggest|indicate)|"
    r"we observe|we demonstrate|our results|this study (?:shows|finds|demonstrates)|"
    r"evidence (?:suggests|indicates)|significant(?:ly)? (?:increase|decrease|difference|association))\b",
    re.I,
)
LIMITATION_CUES = re.compile(
    r"\b(limitation\w*|future (?:work|research|studies)|further (?:work|research|study)|"
    r"remains? (?:unclear|unknown|unexplored)|little is known|has not been|"
    r"open question|warrants? further)\b",
    re.I,
)


def tokenize(text):
    return [
        token
        for token in re.findall(r"[a-z0-9]{3,}", (text or "").lower())
        if token not in STOPWORDS
    ]


def sentence_split(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text or "") if len(s.strip()) >= 20]


def overlap_score(query_tokens, text):
    if not query_tokens:
        return 0.0
    text_tokens = set(tokenize(text))
    if not text_tokens:
        return 0.0
    hits = sum(1 for token in query_tokens if token in text_tokens)
    return hits / len(query_tokens)


def rank_passages(project, query, limit=40, document_ids=None):
    """Return the best passages for a query with document provenance.

    The candidate scan is bounded and project-scoped; passages belonging to
    another project can never enter the result.
    """
    query_tokens = tokenize(query)
    queryset = DocumentPassage.objects.filter(
        document__project=project, document__deleted_at__isnull=True
    ).select_related("document", "document__paper")
    if document_ids:
        queryset = queryset.filter(document_id__in=document_ids)
    scored = []
    for passage in queryset.iterator(chunk_size=2000):
        text_score = overlap_score(query_tokens, passage.text)
        title = passage.document.paper.canonical_title if passage.document.paper else ""
        title_score = overlap_score(query_tokens, title)
        section_score = 0.0
        if passage.section and any(
            token in passage.section.lower() for token in query_tokens
        ):
            section_score = 1.0
        score = 0.68 * text_score + 0.22 * title_score + 0.10 * section_score
        if score <= 0:
            continue
        scored.append(
            {
                "passage_id": str(passage.id),
                "text": passage.text,
                "page_number": passage.page_number,
                "section": passage.section,
                "char_start": passage.char_start,
                "char_end": passage.char_end,
                "document_id": str(passage.document_id),
                "document_title": passage.document.original_filename,
                "paper_id": str(passage.document.paper_id)
                if passage.document.paper_id
                else None,
                "paper_title": passage.document.paper.canonical_title
                if passage.document.paper
                else "",
                "paper_year": passage.document.paper.publication_year
                if passage.document.paper
                else None,
                "score": round(score, 6),
            }
        )
    scored.sort(key=lambda item: (-item["score"], item["char_start"]))
    return scored[: int(limit)]


def support_for_claim(claim, passages):
    """Match a claim to the strongest passage and classify the relationship.

    Returns ``None`` when no passage has any lexical overlap: an unrelated
    paper must not be presented as support.
    """
    claim_tokens = tokenize(claim)
    if not claim_tokens:
        return None
    best = None
    best_score = 0.0
    for passage in passages:
        score = overlap_score(claim_tokens, passage["text"])
        # A passage that repeats the claim's distinctive terms is stronger
        # evidence than one sharing only generic vocabulary.
        distinctive = [token for token in claim_tokens if len(token) > 6]
        if distinctive:
            score = 0.8 * score + 0.2 * overlap_score(distinctive, passage["text"])
        if score > best_score:
            best_score = score
            best = passage
    if best is None or best_score < 0.18:
        return None
    excerpt = best["text"]
    if NEGATIVE_CUES.search(excerpt):
        relationship = "contextualizes"
        status = "partially_supported"
        confidence = round(min(best_score, 0.5), 4)
    elif best_score >= 0.55:
        relationship = "supports"
        status = "supported"
        confidence = round(min(best_score, 0.95), 4)
    elif best_score >= 0.32:
        relationship = "partially_supports"
        status = "partially_supported"
        confidence = round(best_score, 4)
    else:
        relationship = "insufficient_evidence"
        status = "pending"
        confidence = round(best_score, 4)
    return {
        "passage": best,
        "relationship": relationship,
        "status": status,
        "confidence": confidence,
        "excerpt": excerpt[:2000],
    }


def claims_from_text(text, max_claims=30):
    """Extract candidate factual claims from generated prose.

    Only finding-like sentences are treated as claims.  Questions,
    recommendations and meta-commentary are excluded.
    """
    claims = []
    for sentence in sentence_split(text):
        if sentence.endswith("?"):
            continue
        if len(sentence) < 40 or len(sentence) > 600:
            continue
        if FINDING_CUES.search(sentence) or re.search(
            r"\b\d+(?:\.\d+)?%|\bp\s*[<=>]|\b\d+\s+(?:participants|studies|papers|samples)\b",
            sentence,
        ):
            claims.append(sentence)
        if len(claims) >= max_claims:
            break
    return claims


def frequent_terms(texts, limit=10):
    counter = Counter()
    for text in texts:
        counter.update(set(tokenize(text)))
    return [term for term, _ in counter.most_common(limit)]


def confidence_label(supporting_studies, coverage_ratio):
    """Map evidence volume to a disclosed confidence label.

    This is a reporting convention, not a statistical probability.
    """
    if supporting_studies >= 5 and coverage_ratio >= 0.3:
        return "moderate"
    if supporting_studies >= 3:
        return "low-to-moderate"
    return "low"


def shannon_entropy(texts):
    tokens = [token for text in texts for token in tokenize(text)]
    if not tokens:
        return 0.0
    counts = Counter(tokens)
    total = len(tokens)
    return -sum((count / total) * math.log(count / total) for count in counts.values())