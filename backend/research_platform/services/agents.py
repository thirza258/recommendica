"""Specialised research agents.

Each agent owns one job, returns a schema-validated structure, and attaches a
source passage to every factual statement it emits.  Agents never invent
findings: they extract, group and compare text that exists in the project.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from django.conf import settings
from pydantic import BaseModel, Field, ValidationError

from .evidence import (
    FINDING_CUES,
    LIMITATION_CUES,
    NEGATIVE_CUES,
    confidence_label,
    frequent_terms,
    sentence_split,
    tokenize,
)


class AgentOutputError(ValueError):
    pass


# ── Schemas ──────────────────────────────────────────────────────────────────
class PlannerOutput(BaseModel):
    objectives: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    queries: list[str] = Field(default_factory=list)
    expected_evidence: list[str] = Field(default_factory=list)
    completion_criteria: list[str] = Field(default_factory=list)


class LiteratureReviewOutput(BaseModel):
    papers: list[dict] = Field(default_factory=list)
    themes: list[dict] = Field(default_factory=list)
    findings: list[dict] = Field(default_factory=list)
    limitations: list[dict] = Field(default_factory=list)
    coverage: dict = Field(default_factory=dict)


class PaperAnalysisOutput(BaseModel):
    papers: list[dict] = Field(default_factory=list)


class MethodologyOutput(BaseModel):
    designs: list[dict] = Field(default_factory=list)
    variables: list[dict] = Field(default_factory=list)
    measurements: list[dict] = Field(default_factory=list)
    weaknesses: list[dict] = Field(default_factory=list)
    comparisons: list[dict] = Field(default_factory=list)


class StatisticalOutput(BaseModel):
    reported_statistics: list[dict] = Field(default_factory=list)
    interpretations: list[dict] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    cautions: list[str] = Field(default_factory=list)


class CitationVerificationOutput(BaseModel):
    checks: list[dict] = Field(default_factory=list)
    summary: dict = Field(default_factory=dict)


class GapOutput(BaseModel):
    gaps: list[dict] = Field(default_factory=list)
    coverage: dict = Field(default_factory=dict)


class CriticalReviewOutput(BaseModel):
    claims: list[dict] = Field(default_factory=list)
    issues: list[dict] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


class WritingOutput(BaseModel):
    suggestions: list[dict] = Field(default_factory=list)
    metrics: dict = Field(default_factory=dict)


class SynthesisOutput(BaseModel):
    answer_markdown: str = ""
    themes: list[dict] = Field(default_factory=list)
    agreements: list[dict] = Field(default_factory=list)
    disagreements: list[dict] = Field(default_factory=list)
    established_findings: list[dict] = Field(default_factory=list)
    interpretations: list[dict] = Field(default_factory=list)
    limitations: list[dict] = Field(default_factory=list)
    unanswered: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


# ── Shared helpers ───────────────────────────────────────────────────────────
def evidence_ref(passage, extra=None):
    ref = {
        "passage_id": passage.get("passage_id"),
        "document_id": passage.get("document_id"),
        "paper_id": passage.get("paper_id"),
        "paper_title": passage.get("paper_title") or passage.get("document_title") or "",
        "page_number": passage.get("page_number"),
        "section": passage.get("section") or "",
        "excerpt": (passage.get("text") or "")[:1200],
        "score": passage.get("score"),
    }
    if extra:
        ref.update(extra)
    return ref


def _dedupe_sentences(records):
    seen = set()
    out = []
    for record in records:
        evidence = record.get("evidence") or {}
        key = (
            re.sub(r"\s+", " ", record["text"].lower())[:220],
            evidence.get("paper_id") or evidence.get("document_id"),
            evidence.get("page_number"),
        )
        if key in seen:
            continue
        seen.add(key)
        out.append(record)
    return out


def sentences_matching(passages, pattern, limit=30):
    records = []
    for passage in passages:
        for sentence in sentence_split(passage.get("text", "")):
            if len(sentence) > 700:
                continue
            if pattern.search(sentence):
                records.append(
                    {
                        "text": sentence.strip(),
                        "evidence": evidence_ref(passage),
                    }
                )
    return _dedupe_sentences(records)[:limit]


def group_by_paper(passages):
    groups = defaultdict(list)
    for passage in passages:
        key = passage.get("paper_id") or passage.get("document_id") or "unknown"
        groups[key].append(passage)
    return groups


def _paper_entry(group_passages):
    first = group_passages[0]
    return {
        "paper_id": first.get("paper_id"),
        "title": first.get("paper_title") or first.get("document_title") or "Untitled document",
        "year": first.get("paper_year"),
        "document_id": first.get("document_id"),
        "passage_count": len(group_passages),
        "evidence": [evidence_ref(p) for p in group_passages[:5]],
    }


class BaseAgent:
    agent_type = "base"
    output_schema = BaseModel

    def build(self, context):
        raise NotImplementedError

    def execute(self, context):
        data = self.build(context)
        try:
            return self.output_schema.model_validate(data).model_dump()
        except ValidationError as exc:
            raise AgentOutputError(f"{self.agent_type} produced invalid output: {exc}") from exc


# ── A. Research planner ──────────────────────────────────────────────────────
class PlannerAgent(BaseAgent):
    agent_type = "research_planner"
    output_schema = PlannerOutput

    def build(self, context):
        query = context["query"].strip()
        parts = [part.strip() for part in re.split(r"\?|;", query) if part.strip()]
        if not parts:
            parts = [query]
        comparison = bool(re.search(r"\b(compare|versus|vs\.?|difference|better)\b", query, re.I))
        mechanism = bool(re.search(r"\b(why|how|mechanism|cause|effect|impact)\b", query, re.I))
        queries = [query]
        if comparison:
            queries.append(f"comparison of approaches for {query}")
        if mechanism:
            queries.append(f"mechanism and causal evidence for {query}")
        queries.append(f"limitations and future work in research on {query}")
        return {
            "objectives": [f"Answer: {query}", *[f"Investigate: {part}" for part in parts[1:4]]],
            "steps": [
                "Retrieve project passages relevant to the question",
                "Group evidence by study and identify recurring findings",
                "Compare methods and record methodological limitations",
                "Check whether source evidence supports each proposed claim",
                "Produce a synthesis that separates established findings from interpretations",
            ],
            "queries": list(dict.fromkeys(queries)),
            "expected_evidence": [
                "Study-level findings with page-level excerpts",
                "Reported methods, samples and datasets",
                "Explicit limitations or future-work statements",
                "Contradictory or qualifying findings where present",
            ],
            "completion_criteria": [
                "Every finding is linked to at least one passage",
                "Unsupported claims are labelled rather than asserted",
                "Evidence coverage and retrieval scope are disclosed",
            ],
        }


# ── B. Literature review ─────────────────────────────────────────────────────
class LiteratureReviewAgent(BaseAgent):
    agent_type = "literature_review"
    output_schema = LiteratureReviewOutput

    def build(self, context):
        passages = context["passages"]
        groups = group_by_paper(passages)
        papers = [_paper_entry(group) for group in groups.values()]
        findings = sentences_matching(passages, FINDING_CUES, limit=30)
        limitations = sentences_matching(passages, LIMITATION_CUES, limit=20)
        themes = []
        for term in frequent_terms([p.get("text", "") for p in passages], limit=8):
            supporting = [p for p in passages if term in tokenize(p.get("text", ""))]
            themes.append(
                {
                    "theme": term,
                    "passage_count": len(supporting),
                    "papers": sorted(
                        {
                            p.get("paper_title") or p.get("document_title") or ""
                            for p in supporting
                        }
                    )[:8],
                    "evidence": [evidence_ref(p) for p in supporting[:3]],
                }
            )
        return {
            "papers": papers,
            "themes": themes,
            "findings": findings,
            "limitations": limitations,
            "coverage": {
                "papers": len(groups),
                "passages": len(passages),
                "has_findings": bool(findings),
                "has_limitations": bool(limitations),
            },
        }


# ── C. Paper analysis ────────────────────────────────────────────────────────
class PaperAnalysisAgent(BaseAgent):
    agent_type = "paper_analysis"
    output_schema = PaperAnalysisOutput

    _METHOD = re.compile(
        r"\b(method|methodology|design|procedure|protocol|experiment|survey|interview|"
        r"randomi[sz]ed|sample|participants|cohort|dataset|corpus)\b", re.I
    )
    _DATASET = re.compile(
        r"\b(dataset|corpus|benchmark|sample of|participants|n\s*=\s*\d+|"
        r"[A-Z][A-Za-z0-9\-]+ dataset)\b"
    )
    _FUTURE = re.compile(r"\b(future (?:work|research)|further research|next steps)\b", re.I)

    def build(self, context):
        papers = []
        for group in group_by_paper(context["passages"]).values():
            method_sentences = sentences_matching(group, self._METHOD, limit=5)
            dataset_sentences = sentences_matching(group, self._DATASET, limit=5)
            finding_sentences = sentences_matching(group, FINDING_CUES, limit=5)
            limitation_sentences = sentences_matching(group, LIMITATION_CUES, limit=5)
            future_sentences = sentences_matching(group, self._FUTURE, limit=3)
            entry = _paper_entry(group)
            entry.update(
                {
                    "objectives": [
                        (group[0].get("text") or "")[:600]
                    ],
                    "methodology": method_sentences,
                    "datasets": dataset_sentences,
                    "results": finding_sentences,
                    "limitations": limitation_sentences,
                    "future_work": future_sentences,
                }
            )
            papers.append(entry)
        return {"papers": papers}


# ── D. Methodology ───────────────────────────────────────────────────────────
class MethodologyAgent(BaseAgent):
    agent_type = "methodology_analysis"
    output_schema = MethodologyOutput

    _DESIGN_TERMS = {
        "randomized controlled trial": r"randomi[sz]ed controlled trial|rct",
        "experiment": r"\bexperiment(?:al)?\b",
        "survey": r"\bsurvey\b",
        "interview": r"\binterview\b",
        "case study": r"\bcase study\b",
        "cohort": r"\bcohort\b",
        "cross-sectional": r"cross[- ]sectional",
        "longitudinal": r"\blongitudinal\b",
        "meta-analysis": r"meta[- ]analysis",
        "simulation": r"\bsimulation\b",
    }

    def build(self, context):
        passages = context["passages"]
        designs = []
        for label, pattern in self._DESIGN_TERMS.items():
            matches = sentences_matching(passages, re.compile(pattern, re.I), limit=5)
            if matches:
                designs.append({"design": label, "mentions": len(matches), "evidence": matches})
        variables = sentences_matching(
            passages,
            re.compile(
                r"\b(independent variable|dependent variable|predictor|outcome|"
                r"covariate|confound\w*|mediator|moderator)\b",
                re.I,
            ),
            limit=15,
        )
        measurements = sentences_matching(
            passages,
            re.compile(
                r"\b(measured|measurement|scale|questionnaire|instrument|"
                r"assessed|scored|accuracy|precision|recall|f1|auc)\b",
                re.I,
            ),
            limit=15,
        )
        weaknesses = sentences_matching(passages, LIMITATION_CUES, limit=15)
        comparisons = []
        if len(designs) > 1:
            comparisons.append(
                {
                    "observation": "The corpus uses more than one research design; "
                    "results are not directly interchangeable across designs.",
                    "designs": [design["design"] for design in designs],
                }
            )
        return {
            "designs": designs,
            "variables": variables,
            "measurements": measurements,
            "weaknesses": weaknesses,
            "comparisons": comparisons,
        }


# ── E. Statistical analysis ──────────────────────────────────────────────────
class StatisticalAnalysisAgent(BaseAgent):
    agent_type = "statistical_analysis"
    output_schema = StatisticalOutput

    _STAT = re.compile(
        r"\b(p\s*[<=>]\s*0?\.\d+|95%\s*(?:ci|confidence interval)|"
        r"confidence interval|effect size|cohen'?s d|odds ratio|hazard ratio|"
        r"mean|median|standard deviation|eta squared|r\s*=\s*-?\d|n\s*=\s*\d+)\b",
        re.I,
    )

    def build(self, context):
        reported = sentences_matching(context["passages"], self._STAT, limit=25)
        missing = []
        if reported:
            joined = " ".join(item["text"] for item in reported).lower()
            if not re.search(r"p\s*[<=>]\s*0?\.\d+|confidence interval|95%", joined):
                missing.append("No p-values or confidence intervals were located in the retrieved passages.")
            if not re.search(r"effect size|cohen|odds ratio|hazard ratio", joined):
                missing.append("Effect sizes were not reported in the retrieved passages.")
            if not re.search(r"n\s*=\s*\d+|sample of|participants", joined):
                missing.append("Sample size was not reported in the retrieved passages.")
            if not re.search(r"assumption|normality|variance|independen", joined):
                missing.append("Statistical assumptions were not described in the retrieved passages.")
        else:
            missing.append("No statistical results were found in the retrieved passages.")
        interpretations = [
            {
                "statement": "These are statistics as reported by the source; they have not been "
                "independently reproduced by Recommendica.",
                "evidence": item["evidence"],
            }
            for item in reported[:10]
        ]
        cautions = [
            "A reported p-value is not a measure of effect size or practical importance.",
            "Statistical significance does not establish causality or methodological quality.",
            "Missing information is marked as missing; no values are inferred.",
        ]
        return {
            "reported_statistics": reported,
            "interpretations": interpretations,
            "missing_information": missing,
            "cautions": cautions,
        }


# ── F. Citation verification ─────────────────────────────────────────────────
class CitationVerificationAgent(BaseAgent):
    agent_type = "citation_verification"
    output_schema = CitationVerificationOutput

    _DOI = re.compile(r"^10\.\d{4,9}/\S+$", re.I)

    def build(self, context):
        checks = []
        groups = group_by_paper(context["passages"])
        for paper_id, group in groups.items():
            paper = context.get("papers", {}).get(paper_id, {})
            doi = paper.get("doi") or ""
            source_count = paper.get("source_record_count", 0)
            checks.append(
                {
                    "paper_id": paper_id,
                    "title": paper.get("title") or _paper_entry(group)["title"],
                    "identifier": doi,
                    "identifier_present": bool(doi),
                    "identifier_format_valid": bool(self._DOI.match(doi)) if doi else None,
                    "has_provider_record": source_count > 0,
                    "metadata_status": paper.get("metadata_status", "unknown"),
                    "status": (
                        "verified"
                        if doi and self._DOI.match(doi) and source_count > 0
                        else "needs_review"
                    ),
                    "evidence": [evidence_ref(group[0])],
                }
            )
        total = len(checks)
        verified = sum(1 for check in checks if check["status"] == "verified")
        return {
            "checks": checks,
            "summary": {
                "checked": total,
                "verified": verified,
                "needs_review": total - verified,
                "note": "Verification confirms identifier shape and provider provenance; "
                "it does not prove that the source supports every claim.",
            },
        }


# ── G. Research gaps ─────────────────────────────────────────────────────────
class ResearchGapAgent(BaseAgent):
    agent_type = "research_gap"
    output_schema = GapOutput

    def build(self, context):
        passages = context["passages"]
        groups = group_by_paper(passages)
        candidates = sentences_matching(passages, LIMITATION_CUES, limit=40)
        total_papers = max(1, len(groups))
        buckets = defaultdict(list)
        for candidate in candidates:
            terms = sorted(set(tokenize(candidate["text"])) - {"limitation", "future", "research"})
            key = " ".join(terms[:4]) or "general"
            buckets[key].append(candidate)
        gaps = []
        for key, items in sorted(buckets.items(), key=lambda pair: -len(pair[1]))[:8]:
            studies = {
                item["evidence"].get("paper_title") or item["evidence"].get("document_id")
                for item in items
            }
            # Only recurring statements are promoted; a single sentence is
            # reported as an observation, not a gap.
            if len(studies) < 2:
                continue
            topics = Counter(
                token for item in items for token in tokenize(item["text"])
            ).most_common(5)
            gaps.append(
                {
                    "gap": "Recurring limitation around " + ", ".join(term for term, _ in topics),
                    "label": "hypothesis_for_investigation",
                    "research_domain": context.get("project_domain", ""),
                    "supporting_studies": sorted(study for study in studies if study),
                    "supporting_passages": [item["evidence"] for item in items[:6]],
                    "limitation_statements": [item["text"] for item in items[:6]],
                    "study_count": len(studies),
                    "coverage_ratio": round(len(studies) / total_papers, 4),
                    "confidence": confidence_label(len(studies), len(studies) / total_papers),
                    "alternative_explanations": [
                        "The limitation may reflect reporting conventions rather than a real evidence gap.",
                        "The project library may not cover all relevant publication venues.",
                    ],
                    "suggested_research_questions": [
                        f"How does the limitation around {topics[0][0] if topics else key} vary across study designs?",
                        f"What evidence would resolve the uncertainty around {topics[1][0] if len(topics) > 1 else key}?",
                    ],
                }
            )
        return {
            "gaps": gaps,
            "coverage": {
                "papers": total_papers,
                "passages": len(passages),
                "limitation_statements": len(candidates),
                "label": "Research gaps are hypotheses derived from reported limitations; "
                "they are not proof that no study exists.",
            },
        }


# ── H. Critical reviewer ─────────────────────────────────────────────────────
class CriticalReviewerAgent(BaseAgent):
    agent_type = "critical_reviewer"
    output_schema = CriticalReviewOutput

    _OVERSTATED = re.compile(
        r"\b(proves?|proven|always|never|undeniably|establishes? that|certainly|"
        r"all studies|no study)\b",
        re.I,
    )

    def build(self, context):
        passages = context["passages"]
        claims = []
        issues = []
        for claim in context.get("draft_claims", []):
            from .evidence import support_for_claim

            support = support_for_claim(claim, passages)
            claims.append(
                {
                    "claim": claim,
                    "support_status": support["status"] if support else "unsupported",
                    "evidence": support["passage"] if support else None,
                }
            )
            if not support:
                issues.append(
                    {
                        "issue": "Claim has no passage-level support in the retrieved evidence.",
                        "claim": claim,
                        "severity": "high",
                    }
                )
            elif support["status"] != "supported":
                issues.append(
                    {
                        "issue": f"Claim is only {support['status'].replace('_', ' ')} by the retrieved evidence.",
                        "claim": claim,
                        "severity": "medium",
                    }
                )
        for sentence in context.get("draft_text", "").split("\n"):
            if self._OVERSTATED.search(sentence):
                issues.append(
                    {
                        "issue": "Overstated language: causal or universal wording exceeds typical evidence strength.",
                        "claim": sentence.strip()[:500],
                        "severity": "medium",
                    }
                )
        recommendations = [
            "Replace universal claims with the scope and design of the supporting studies.",
            "Label interpretations explicitly and keep them separate from reported findings.",
            "Attach a page-level citation to each factual sentence.",
        ]
        return {"claims": claims, "issues": issues, "recommendations": recommendations}


# ── I. Academic writing ──────────────────────────────────────────────────────
class AcademicWritingAgent(BaseAgent):
    agent_type = "academic_writing"
    output_schema = WritingOutput

    def build(self, context):
        text = context.get("draft_text", "")
        sentences = sentence_split(text)
        suggestions = []
        long_sentences = [s for s in sentences if len(s.split()) > 32]
        if long_sentences:
            suggestions.append(
                {
                    "type": "clarity",
                    "message": f"{len(long_sentences)} sentence(s) exceed 32 words; consider splitting them.",
                    "examples": [s[:300] for s in long_sentences[:3]],
                }
            )
        passive = re.findall(
            r"\b(?:is|are|was|were|been|be)\s+\w+(?:ed|en)\b", text, re.I
        )
        if len(passive) >= max(3, len(sentences) // 4):
            suggestions.append(
                {
                    "type": "style",
                    "message": "Passive constructions dominate; use active voice where the actor is known.",
                    "count": len(passive),
                }
            )
        vague = re.findall(r"\b(?:many|several|some|various|recent studies)\b", text, re.I)
        if vague:
            suggestions.append(
                {
                    "type": "precision",
                    "message": "Replace vague quantifiers with the counts or scope reported by the sources.",
                    "count": len(vague),
                }
            )
        if sentences and not re.search(r"\[[^\]]+\]|\([A-Z][^)]+,\s*\d{4}\)", text):
            suggestions.append(
                {
                    "type": "citations",
                    "message": "No inline citations were detected; every factual claim needs a source.",
                }
            )
        return {
            "suggestions": suggestions,
            "metrics": {
                "sentences": len(sentences),
                "words": len(text.split()),
                "long_sentences": len(long_sentences),
                "passive_constructions": len(passive),
            },
        }


# ── J. Synthesis ─────────────────────────────────────────────────────────────
class ResearchSynthesisAgent(BaseAgent):
    agent_type = "research_synthesis"
    output_schema = SynthesisOutput

    def build(self, context):
        literature = context.get("agent_outputs", {}).get("literature_review", {})
        gaps = context.get("agent_outputs", {}).get("research_gap", {})
        methodology = context.get("agent_outputs", {}).get("methodology_analysis", {})
        findings = literature.get("findings", [])
        limitations = literature.get("limitations", [])
        groups = group_by_paper(context["passages"])

        by_title = defaultdict(list)
        for finding in findings:
            ref = finding.get("evidence") or {}
            title = ref.get("paper_title") or ref.get("document_id") or "source"
            by_title[title].append(finding)
        established = []
        interpretations = []
        evidence_ids = []
        for title, items in by_title.items():
            entry = {
                "finding": items[0]["text"],
                "papers": [title],
                "study_count": 1,
                "evidence": [item["evidence"] for item in items[:4]],
            }
            evidence_ids.extend(
                item["evidence"].get("passage_id") for item in items[:4]
                if item["evidence"].get("passage_id")
            )
            # A finding is only "established" when a second, different study
            # states substantially the same finding. Multiple sentences from
            # one paper are not cross-study agreement.
            entry_tokens = set(tokenize(entry["finding"]))
            matched = None
            for candidate in established:
                if title in candidate["papers"]:
                    continue
                candidate_tokens = set(tokenize(candidate["finding"]))
                if not entry_tokens or not candidate_tokens:
                    continue
                overlap = len(entry_tokens & candidate_tokens) / len(
                    entry_tokens | candidate_tokens
                )
                if overlap >= 0.6:
                    matched = candidate
                    break
            if matched is not None:
                matched["papers"].append(title)
                matched["study_count"] = len(matched["papers"])
                matched["evidence"].extend(entry["evidence"])
            else:
                # A second sentence from the same paper does not establish a
                # cross-study finding either.
                interpretations.append(entry)

        agreements = []
        disagreements = []
        negative = [item for item in findings if NEGATIVE_CUES.search(item["text"])]
        positive = [item for item in findings if item not in negative]
        if positive:
            agreements.append(
                {
                    "statement": f"{len(positive)} finding statement(s) report a positive or "
                    "directional result. Agreement is at the statement level, not a pooled effect.",
                    "evidence": [item["evidence"] for item in positive[:4]],
                }
            )
        for item in negative:
            disagreements.append(
                {
                    "statement": item["text"],
                    "evidence": [item["evidence"]],
                    "note": "This statement qualifies or contradicts a general conclusion; inspect the source context.",
                }
            )

        themes = literature.get("themes", [])
        answer_parts = [
            "## Evidence synthesis",
            f"**Question:** {context['query']}",
            "",
            "### Scope",
            f"Retrieved {len(context['passages'])} passage(s) from {len(groups)} study record(s) "
            f"in this project's library. Only project documents are used; external search is not "
            f"included in this run.",
            "",
            "### What the evidence reports",
        ]
        if established:
            for entry in established[:8]:
                ref = entry["evidence"][0]
                answer_parts.append(
                    f"- {entry['finding']} "
                    f"[{ref.get('paper_title') or 'source'}, p. {ref.get('page_number') or 'n/a'}]"
                )
        elif interpretations:
            for entry in interpretations[:8]:
                ref = entry["evidence"][0]
                answer_parts.append(
                    f"- {entry['finding']} "
                    f"[{ref.get('paper_title') or 'source'}, p. {ref.get('page_number') or 'n/a'}]"
                )
        else:
            answer_parts.append(
                "- No finding statements were located in the retrieved passages. "
                "The library may not contain evidence for this question."
            )
        if disagreements:
            answer_parts.extend(["", "### Qualifying and contradictory evidence"])
            for item in disagreements[:6]:
                ref = item["evidence"][0]
                answer_parts.append(
                    f"- {item['statement']} "
                    f"[{ref.get('paper_title') or 'source'}, p. {ref.get('page_number') or 'n/a'}]"
                )
        if limitations:
            answer_parts.extend(["", "### Reported limitations"])
            for item in limitations[:6]:
                ref = item["evidence"]
                answer_parts.append(
                    f"- {item['text']} "
                    f"[{ref.get('paper_title') or 'source'}, p. {ref.get('page_number') or 'n/a'}]"
                )
        if gaps.get("gaps"):
            answer_parts.extend(["", "### Candidate research gaps (hypotheses, not proof)"])
            for gap in gaps["gaps"][:4]:
                answer_parts.append(f"- {gap['gap']} (confidence: {gap['confidence']})")
        if methodology.get("designs"):
            answer_parts.extend(["", "### Methodological context"])
            answer_parts.append(
                "Designs represented: "
                + ", ".join(design["design"] for design in methodology["designs"])
                + ". Results from different designs are not directly poolable."
            )
        unanswered = [
            "Whether the findings generalise beyond the study populations represented in this library.",
            "Whether unpublished studies would change the picture (publication bias is not assessed).",
        ]
        answer_parts.extend(
            [
                "",
                "### Limits of this synthesis",
                "- This is an extractive synthesis of the library, not a systematic review.",
                "- Citation links point to passages; they do not prove the study is methodologically sound.",
                "- Research gaps are labelled hypotheses and require a documented search before being treated as gaps.",
            ]
        )
        warnings = []
        if not findings:
            warnings.append("No finding statements were extracted; the answer reports insufficient evidence.")
        return {
            "answer_markdown": "\n".join(answer_parts),
            "themes": themes,
            "agreements": agreements,
            "disagreements": disagreements,
            "established_findings": established,
            "interpretations": interpretations,
            "limitations": limitations,
            "unanswered": unanswered,
            "evidence_ids": sorted({item for item in evidence_ids if item}),
            "warnings": warnings,
        }


AGENT_CLASSES = {
    "research_planner": PlannerAgent,
    "literature_review": LiteratureReviewAgent,
    "paper_analysis": PaperAnalysisAgent,
    "methodology_analysis": MethodologyAgent,
    "statistical_analysis": StatisticalAnalysisAgent,
    "citation_verification": CitationVerificationAgent,
    "research_gap": ResearchGapAgent,
    "critical_reviewer": CriticalReviewerAgent,
    "academic_writing": AcademicWritingAgent,
    "research_synthesis": ResearchSynthesisAgent,
}


def select_agents(query):
    """Choose agents from the question's intent.

    Planner, literature review, citation verification and synthesis always run;
    the specialised analytical agents are added when the question calls for
    them.
    """
    agents = [
        "research_planner",
        "literature_review",
        "citation_verification",
        "research_gap",
        "critical_reviewer",
        "research_synthesis",
    ]
    if re.search(r"\b(method|design|sample|procedure|experiment)\b", query, re.I):
        agents.insert(2, "methodology_analysis")
    if re.search(r"\b(statistic|p-value|significan|regression|effect size|confidence)\b", query, re.I):
        agents.insert(2, "statistical_analysis")
    if re.search(r"\b(compare|comparison|versus|vs\.?|difference)\b", query, re.I):
        agents.insert(2, "paper_analysis")
    if re.search(r"\b(write|draft|paragraph|abstract|clarity|editing)\b", query, re.I):
        agents.insert(-1, "academic_writing")
    max_agents = int(getattr(settings, "PLATFORM_RESEARCH_MAX_AGENTS", 8))
    if len(agents) > max_agents:
        # Planner must run first and synthesis must run last; drop optional
        # middle agents first.
        agents = agents[: max_agents - 1] + ["research_synthesis"]
    return agents