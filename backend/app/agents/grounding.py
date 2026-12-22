import re
import uuid
from collections.abc import Sequence

from app.agents.schemas import (
    EvidenceFinding,
    EvidenceReference,
    ReportFinding,
    RootCauseOutput,
    SupportingSource,
)

_WORD = re.compile(r"[a-z0-9]+")
_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "by", "for",
    "from", "in", "into", "is", "it", "of", "on", "or", "that", "the", "their",
    "there", "these", "this", "those", "to", "was", "were", "with", "without",
    "service", "services", "system", "systems", "api",
}
_INFERENCE_WORDS = {
    "because", "cause", "caused", "causing", "due", "hypothesis", "hypothesize",
    "indicate", "indicates", "inference", "likely", "may", "might", "possibly",
    "probable", "root", "suggest", "suggests", "therefore", "triggered",
}
_CONTRADICTORY_TERMS = (
    ("healthy", "unhealthy"),
    ("available", "unavailable"),
    ("available", "exhausted"),
    ("connected", "disconnected"),
    ("valid", "invalid"),
    ("succeeded", "failed"),
    ("succeed", "fail"),
    ("working", "failed"),
    ("normal", "degraded"),
    ("active", "inactive"),
)
_CAUSAL_LANGUAGE = re.compile(
    r"\b(?:caused by|due to|because of|resulted from|triggered by|led to|"
    r"originated from|root cause(?: is|:)|cause(?: is|:))\b",
    re.IGNORECASE,
)


def validate_root_cause_output(
    output: RootCauseOutput,
    evidence: Sequence[EvidenceReference | dict[str, object]],
    investigation_id: uuid.UUID,
) -> dict[str, object]:
    """Conservatively accept only claims grounded in the cited source records."""
    parsed_references = [
        item if isinstance(item, EvidenceReference) else EvidenceReference.model_validate(item)
        for item in evidence
    ]
    references = {item.id: item for item in parsed_references}
    confirmed: list[ReportFinding] = []
    hypotheses: list[ReportFinding] = []
    unverified: list[ReportFinding] = []
    contradictory_ids: set[str] = set()
    withheld = 0

    for index, finding in enumerate(output.confirmed_facts):
        report_finding, supported, contradictions = _validate_finding(
            finding,
            references,
            investigation_id,
            "confirmed",
            index,
        )
        contradictory_ids.update(contradictions)
        (confirmed if supported else unverified).append(report_finding)
        withheld += not supported

    for index, finding in enumerate(output.hypotheses):
        report_finding, supported, contradictions = _validate_finding(
            finding,
            references,
            investigation_id,
            "supported_hypothesis",
            index,
        )
        contradictory_ids.update(contradictions)
        if supported and finding.inference and finding.inference.strip():
            hypotheses.append(report_finding)
        else:
            unverified.append(
                report_finding.model_copy(
                    update={
                        "classification": "unverified_hypothesis",
                        "confidence": "none",
                        "verification_status": "unverified",
                        "rejection_reason": (
                            report_finding.rejection_reason
                            or "A supported hypothesis must state its inference."
                        ),
                        "supporting_sources": [],
                        "source_types": [],
                        "source_type": "unknown",
                    }
                )
            )
            withheld += 1

    root_cause_finding: ReportFinding | None = None
    probable_root_cause: str | None = None
    root_cause_ids: list[str] = []
    confidence = "none"
    if output.probable_root_cause:
        root_input = EvidenceFinding(
            description=output.probable_root_cause,
            evidence_ids=output.root_cause_evidence_ids,
        )
        root_cause_finding, supported, contradictions = _validate_finding(
            root_input,
            references,
            investigation_id,
            "confirmed",
            0,
            require_causal_evidence=True,
        )
        contradictory_ids.update(contradictions)
        if supported:
            probable_root_cause = output.probable_root_cause
            root_cause_ids = root_input.evidence_ids
            confidence = "high"
        else:
            root_cause_finding = root_cause_finding.model_copy(
                update={
                    "classification": "unverified_hypothesis",
                    "confidence": "none",
                    "verification_status": "unverified",
                    "rejection_reason": (
                        root_cause_finding.rejection_reason
                        or "Cited evidence does not establish this as a root cause."
                    ),
                    "supporting_sources": [],
                    "source_types": [],
                }
            )
            unverified.append(root_cause_finding)
            withheld += 1

    unknown_information = [
        ReportFinding(
            finding_id=_finding_id(investigation_id, "unknown", index, description),
            description=description,
            classification="unknown",
            confidence="none",
            verification_status="unknown",
        )
        for index, description in enumerate(output.missing_information)
    ]
    if not probable_root_cause and not unknown_information:
        unknown_information.append(
            ReportFinding(
                finding_id=_finding_id(
                    investigation_id,
                    "unknown",
                    0,
                    "The available evidence does not establish a root cause.",
                ),
                description="The available evidence does not establish a root cause.",
                classification="unknown",
                confidence="none",
                verification_status="unknown",
            )
        )

    missing_information = list(output.missing_information)
    if withheld:
        missing_information.append(
            f"{withheld} model-proposed claim(s) were withheld after evidence validation."
        )
    return {
        "confirmed_facts": confirmed,
        "hypotheses": hypotheses,
        "unverified_hypotheses": unverified,
        "unknown_information": unknown_information,
        "probable_root_cause": probable_root_cause,
        "root_cause_finding": root_cause_finding if probable_root_cause else None,
        "root_cause_evidence_ids": root_cause_ids,
        "confidence": confidence,
        "missing_information": missing_information,
        "contradictory_evidence_ids": sorted(contradictory_ids),
    }


def _validate_finding(
    finding: EvidenceFinding,
    references: dict[str, EvidenceReference],
    investigation_id: uuid.UUID,
    classification: str,
    index: int,
    *,
    require_causal_evidence: bool = False,
) -> tuple[ReportFinding, bool, set[str]]:
    cited = [references[item] for item in finding.evidence_ids if item in references]
    missing_ids = set(finding.evidence_ids) - references.keys()
    contradictions = {
        item.id
        for item in references.values()
        if _contradicts(finding.description, item.content)
    }
    claim_terms = _claim_terms(finding.description)
    supported = (
        not missing_ids
        and bool(cited)
        and len(claim_terms) >= 2
        and claim_terms
        <= set().union(*(_tokens(item.content) for item in cited))
        and not contradictions
    )
    if require_causal_evidence:
        supported = supported and any(_CAUSAL_LANGUAGE.search(item.content) for item in cited)

    supporting_sources = [
        SupportingSource(
            evidence_id=item.id,
            source_type=item.source_type,
            source_identifier=item.source_name,
            excerpt=item.content,
        )
        for item in cited
        if claim_terms & _tokens(item.content)
    ] if supported else []
    supported = supported and bool(supporting_sources)
    report_classification = classification if supported else "unverified_hypothesis"
    report_finding = ReportFinding(
        finding_id=_finding_id(
            investigation_id,
            classification,
            index,
            finding.description,
        ),
        description=finding.description,
        evidence_ids=[item.id for item in cited],
        source_type=(
            supporting_sources[0].source_type
            if len({item.source_type for item in supporting_sources}) == 1
            else "mixed" if supporting_sources else "unknown"
        ),
        source_types=list(dict.fromkeys(item.source_type for item in supporting_sources)),
        supporting_sources=supporting_sources,
        classification=report_classification,
        confidence="high" if classification == "confirmed" and supported else (
            "medium" if supported else "none"
        ),
        verification_status="verified" if classification == "confirmed" and supported else (
            "supported" if supported else "unverified"
        ),
        inference=finding.inference,
        contradictory_evidence_ids=sorted(contradictions),
        rejection_reason=_rejection_reason(
            missing_ids,
            contradictions,
            supported,
            require_causal_evidence,
            cited,
        ),
    )
    return report_finding, supported, contradictions


def _rejection_reason(
    missing_ids: set[str],
    contradictions: set[str],
    supported: bool,
    require_causal_evidence: bool,
    cited: list[EvidenceReference],
) -> str | None:
    if supported:
        return None
    if missing_ids:
        return "One or more cited evidence references do not exist."
    if contradictions:
        return "Contradictory evidence was found."
    if not cited:
        return "No valid supporting evidence was cited."
    if require_causal_evidence and not any(
        _CAUSAL_LANGUAGE.search(item.content) for item in cited
    ):
        return "The cited records do not explicitly establish a causal relationship."
    return "The cited evidence does not contain the claim's required factual terms."


def _finding_id(
    investigation_id: uuid.UUID,
    classification: str,
    index: int,
    description: str,
) -> str:
    return str(
        uuid.uuid5(
            uuid.NAMESPACE_URL,
            f"opspilot:{investigation_id}:{classification}:{index}:{description}",
        )
    )


def _tokens(text: str) -> set[str]:
    return {_normalize_token(item) for item in _WORD.findall(text.casefold())}


def _claim_terms(text: str) -> set[str]:
    return {
        token
        for token in _tokens(text)
        if token not in _STOP_WORDS and token not in _INFERENCE_WORDS
    }


def _normalize_token(token: str) -> str:
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 4 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _contradicts(claim: str, evidence: str) -> bool:
    claim_tokens = _tokens(claim)
    evidence_tokens = _tokens(evidence)
    return any(
        (left in claim_tokens and right in evidence_tokens)
        or (right in claim_tokens and left in evidence_tokens)
        for left, right in _CONTRADICTORY_TERMS
    )
