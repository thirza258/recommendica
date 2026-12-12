"""Publication venue matching, submission readiness and peer-review tracking."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from ..models import (
    Manuscript,
    PeerReviewComment,
    PublicationVenue,
    ReviewResponse,
    Submission,
    SubmissionEvent,
    VenueChecklistItem,
)
from .evidence import tokenize
from .manuscripts import validate_manuscript

DEFAULT_CHECKLIST = [
    {"key": "title", "label": "Title present", "required": True},
    {"key": "abstract", "label": "Abstract within venue limits", "required": True},
    {"key": "keywords", "label": "Keywords provided", "required": True},
    {"key": "sections", "label": "Required sections present", "required": True},
    {"key": "citations", "label": "Citations and bibliography resolve", "required": True},
    {"key": "figures", "label": "Figures and tables numbered consistently", "required": True},
    {"key": "declarations", "label": "Ethics, funding and data-availability statements", "required": True},
    {"key": "word_limit", "label": "Word count within limit", "required": False},
]


def venue_profile(venue):
    return {
        "id": str(venue.id),
        "name": venue.name,
        "venue_type": venue.venue_type,
        "publisher": venue.publisher,
        "official_url": venue.official_url,
        "scope": venue.scope,
        "subject_classification": venue.subject_classification,
        "article_types": venue.article_types,
        "open_access": venue.open_access,
        "publication_fee": venue.publication_fee,
        "indexing": venue.indexing,
        "source": venue.source,
        "last_verified_at": venue.last_verified_at.isoformat() if venue.last_verified_at else None,
        "verification_warning": (
            "This record is only as current as its last verification timestamp. "
            "Confirm requirements on the venue's official site before submission."
        ),
    }


def recommend_venues(manuscript, *, limit=10, open_access=None, article_type=None):
    """Rank venues by topic/scope overlap.  Scores are relevance estimates."""
    text = " ".join(
        [
            manuscript.title,
            manuscript.abstract,
            " ".join(str(keyword) for keyword in manuscript.keywords or []),
        ]
    )
    manuscript_tokens = set(tokenize(text))
    results = []
    for venue in PublicationVenue.objects.all():
        venue_tokens = set(
            tokenize(
                " ".join(
                    [
                        venue.name,
                        venue.scope,
                        " ".join(str(item) for item in venue.subject_classification or []),
                    ]
                )
            )
        )
        overlap = manuscript_tokens & venue_tokens
        score = len(overlap) / max(1, len(manuscript_tokens))
        matched_topics = sorted(overlap)[:10]
        mismatches = []
        if open_access is True and venue.open_access is False:
            mismatches.append("Venue is not open access.")
        if article_type and venue.article_types and article_type not in venue.article_types:
            mismatches.append(f"Article type '{article_type}' is not listed for this venue.")
        missing = []
        if venue.open_access is None:
            missing.append("Open-access policy not verified.")
        if not venue.scope:
            missing.append("Scope description not available.")
        if not venue.last_verified_at:
            missing.append("Venue metadata has never been verified.")
        results.append(
            {
                "venue": venue_profile(venue),
                "match_score": round(score, 4),
                "matched_topics": matched_topics,
                "scope_alignment": (
                    f"{len(overlap)} topic term(s) overlap with the venue's documented scope."
                    if overlap
                    else "No documented scope overlap was found."
                ),
                "mismatched_requirements": mismatches,
                "missing_information": missing,
                "disclaimer": "The match score estimates topical relevance. It is not a "
                "probability of acceptance and does not assess venue legitimacy.",
            }
        )
    results.sort(key=lambda item: (-item["match_score"], item["venue"]["name"]))
    return results[:limit]


def default_checklist_for(venue):
    configured = list(venue.checklist_items.all()) if venue else []
    if configured:
        return [
            {
                "key": item.key,
                "label": item.label,
                "description": item.description,
                "required": item.required,
                "configuration": item.configuration,
            }
            for item in configured
        ]
    return [dict(item) for item in DEFAULT_CHECKLIST]


def submission_readiness(manuscript, venue=None):
    validation = validate_manuscript(manuscript)
    checks = default_checklist_for(venue)
    check_map = {check["id"]: check for check in validation["checks"]}
    results = []
    for item in checks:
        key = item["key"]
        if key == "title":
            status = check_map.get("title", {}).get("status", "warn")
        elif key == "abstract":
            status = check_map.get("abstract", {}).get("status", "warn")
            if venue and venue.article_types:
                pass
        elif key == "keywords":
            status = check_map.get("keywords", {}).get("status", "warn")
        elif key == "sections":
            statuses = [
                check["status"]
                for check in validation["checks"]
                if check["id"].startswith("section_")
            ]
            status = "fail" if "fail" in statuses else "warn" if "warn" in statuses else "pass"
        elif key == "citations":
            statuses = [
                check_map.get(name, {}).get("status", "pass")
                for name in ("citation_missing", "citation_doi")
            ]
            status = "fail" if "fail" in statuses else "pass"
        elif key == "figures":
            statuses = [
                check_map.get(name, {}).get("status", "pass")
                for name in ("figure_numbering", "table_numbering")
            ]
            status = "warn" if "warn" in statuses else "pass"
        elif key == "declarations":
            declarations = (manuscript.metadata or {}).get("declarations", {})
            required = ["ethics", "funding", "data_availability"]
            status = "pass" if all(declarations.get(name) for name in required) else "warn"
        elif key == "word_limit":
            status = check_map.get("word_limit", {}).get("status", "pass")
        else:
            status = "warn"
        results.append({**item, "status": status})
    blocking = [
        item for item in results
        if item.get("required") and item["status"] == "fail"
    ]
    return {
        "manuscript_id": str(manuscript.id),
        "venue": venue_profile(venue) if venue else None,
        "ready": not blocking,
        "blocking": [item["label"] for item in blocking],
        "checks": results,
        "validation": validation,
        "disclaimer": "Readiness checks cover documented editorial requirements only. The venue's "
        "current instructions and all author declarations remain the author's responsibility.",
    }


def record_submission_status(submission, new_status, *, actor=None, note=""):
    valid = {choice for choice, _ in Submission.STATUS_CHOICES}
    if new_status not in valid:
        raise ValueError(f"Invalid submission status: {new_status}")
    previous = submission.status
    submission.status = new_status
    if new_status == Submission.STATUS_SUBMITTED and not submission.submitted_at:
        submission.submitted_at = datetime.now(timezone.utc)
    submission.save(update_fields=["status", "submitted_at", "updated_at"])
    SubmissionEvent.objects.create(
        submission=submission,
        from_status=previous,
        to_status=new_status,
        note=note,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
    )
    return submission


def response_letter(manuscript):
    """Structured response-to-reviewers document."""
    lines = [
        f"Response to Reviewers — {manuscript.title}",
        "",
        f"Manuscript version: {manuscript.current_version.version_number if manuscript.current_version else 'n/a'}",
        "",
    ]
    comments = manuscript.peer_review_comments.prefetch_related("responses")
    for index, comment in enumerate(comments, start=1):
        lines.extend(
            [
                f"Comment {index} — {comment.reviewer_label}"
                + (f" ({comment.section})" if comment.section else ""),
                f"Reviewer comment: {comment.content}",
                f"Status: {comment.status.replace('_', ' ')}",
            ]
        )
        responses = list(comment.responses.all())
        if responses:
            for response in responses:
                lines.append(
                    f"Author response: {response.response_text}"
                    + (f" (revision {response.revision_version.version_number})"
                       if response.revision_version else "")
                )
        else:
            lines.append("Author response: [not yet drafted]")
        lines.append("")
    if not comments:
        lines.append("No reviewer comments have been imported.")
    return "\n".join(lines)


def import_reviewer_comments(manuscript, comments, reviewer_label="Reviewer 1"):
    created = []
    for text in comments:
        text = (text or "").strip()
        if not text:
            continue
        category = ""
        if re.search(r"method|design|sample", text, re.I):
            category = "methodology"
        elif re.search(r"statistic|p-value|analysis", text, re.I):
            category = "statistics"
        elif re.search(r"citation|reference", text, re.I):
            category = "citations"
        elif re.search(r"clarif|unclear|confus", text, re.I):
            category = "clarity"
        created.append(
            PeerReviewComment.objects.create(
                manuscript=manuscript,
                reviewer_label=reviewer_label,
                content=text,
                category=category,
                source="imported",
            )
        )
    return created