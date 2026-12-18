"""Deterministic document comparison and meaningful change detection for Stage 2B.2a."""

import difflib
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from app.schemas_intelligence import CandidateChangeType, CandidateRiskLevel, ExtractionStatus, SnapshotDiffSummary

_TRIVIAL_DIFF_LINE_RE = re.compile(r"^[\W_0-9\s]+$")


def _normalize_signal_val(val: str) -> str:
    return re.sub(r"\s+", " ", (val or "").strip()).lower()


def _extract_primary_signals(extraction: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    sigs = extraction.get("extracted_signals") or {}
    return {
        "lifecycle_cues": list(sigs.get("lifecycle_cues") or []),
        "amounts": list(sigs.get("amounts") or []),
        "fees": list(sigs.get("fees") or []),
        "ambiguous_amounts": list(sigs.get("ambiguous_amounts") or []),
        "ages": list(sigs.get("ages") or []),
        "incomes": list(sigs.get("incomes") or []),
        "deadlines": list(sigs.get("deadlines") or []),
        "documents": list(sigs.get("documents") or []),
        "eligibility_criteria": list(sigs.get("eligibility_criteria") or []),
        "application_process": list(sigs.get("application_process") or []),
        "departments": list(sigs.get("departments") or []),
        "jurisdictions": list(sigs.get("jurisdictions") or []),
    }


def _diff_signal_list(
    prev_items: List[Dict[str, Any]],
    curr_items: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Return (added_or_changed_items, removed_items) preserving order while ignoring whitespace/casing noise."""
    prev_map: Dict[str, Dict[str, Any]] = {}
    for item in prev_items:
        if item.get("value"):
            k = _normalize_signal_val(item["value"])
            prev_map.setdefault(k, item)

    curr_map: Dict[str, Dict[str, Any]] = {}
    for item in curr_items:
        if item.get("value"):
            k = _normalize_signal_val(item["value"])
            curr_map.setdefault(k, item)

    added = [item for norm_k, item in curr_map.items() if norm_k not in prev_map]
    removed = [item for norm_k, item in prev_map.items() if norm_k not in curr_map]
    return added, removed


def _context_template(item: Dict[str, Any]) -> str:
    """Build a digit-masked local context signature so parallel multi-item changes pair cleanly."""
    val = str(item.get("value") or "")
    excerpt = str(item.get("excerpt") or "")
    idx = excerpt.find(val) if val else -1
    if idx >= 0:
        local = excerpt[max(0, idx - 36) : min(len(excerpt), idx + len(val) + 24)]
    else:
        local = excerpt[:60]
    masked = re.sub(r"\d[\d,]*(?:\.\d+)?", "<N>", _normalize_signal_val(local))
    heading = _normalize_signal_val(str(item.get("section_heading") or ""))
    return f"{heading}|{masked}"


def _pair_changed_signals(
    removed: List[Dict[str, Any]],
    added: List[Dict[str, Any]],
) -> Tuple[List[Tuple[Optional[Dict[str, Any]], Dict[str, Any]]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Match removed and added signals deterministically using surrounding context templates.
    Returns (clean_pairs, unmatched_removed, unmatched_added).
    """
    pairs: List[Tuple[Optional[Dict[str, Any]], Dict[str, Any]]] = []
    used_rem: set = set()
    used_add: set = set()

    rem_by_ctx: Dict[str, List[int]] = {}
    for ri, r_item in enumerate(removed):
        rem_by_ctx.setdefault(_context_template(r_item), []).append(ri)

    for ai, a_item in enumerate(added):
        ctx = _context_template(a_item)
        cand_indices = [ri for ri in rem_by_ctx.get(ctx, []) if ri not in used_rem]
        if len(cand_indices) == 1:
            ri = cand_indices[0]
            used_rem.add(ri)
            used_add.add(ai)
            pairs.append((removed[ri], a_item))

    unmatched_rem = [removed[i] for i in range(len(removed)) if i not in used_rem]
    unmatched_add = [added[i] for i in range(len(added)) if i not in used_add]

    if len(unmatched_rem) == 1 and len(unmatched_add) == 1:
        pairs.append((unmatched_rem[0], unmatched_add[0]))
        return pairs, [], []

    if len(unmatched_rem) == 0 and len(unmatched_add) >= 1:
        for a_item in unmatched_add:
            pairs.append((None, a_item))
        return pairs, [], []

    return pairs, unmatched_rem, unmatched_add


def _compute_meaningful_line_diff(prev_text: str, curr_text: str) -> Tuple[List[str], List[str]]:
    prev_lines = [ln.strip() for ln in (prev_text or "").splitlines() if ln.strip()]
    curr_lines = [ln.strip() for ln in (curr_text or "").splitlines() if ln.strip()]
    matcher = difflib.SequenceMatcher(None, prev_lines, curr_lines)
    removed: List[str] = []
    added: List[str] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag in ("replace", "delete"):
            for line in prev_lines[i1:i2]:
                if len(line) >= 8 and not _TRIVIAL_DIFF_LINE_RE.match(line):
                    removed.append(line)
        if tag in ("replace", "insert"):
            for line in curr_lines[j1:j2]:
                if len(line) >= 8 and not _TRIVIAL_DIFF_LINE_RE.match(line):
                    added.append(line)
    return removed, added


def _locate_line_in_sections(line_snippet: str, sections: List[Dict[str, Any]]) -> Tuple[Optional[int], Optional[str]]:
    target = (line_snippet or "").strip()[:120]
    if not target:
        return None, None
    for sec in sections:
        if target in (sec.get("text") or ""):
            return sec.get("page_number"), sec.get("heading")
    return None, None


def _line_already_covered(line: str, detected_items: List[Dict[str, Any]]) -> bool:
    norm_line = _normalize_signal_val(line)
    if not norm_line:
        return True
    for item in detected_items:
        ex_norm = _normalize_signal_val(str(item.get("excerpt") or ""))
        prev_ex_norm = _normalize_signal_val(str(item.get("previous_excerpt") or ""))
        if norm_line in ex_norm or norm_line in prev_ex_norm:
            return True
    return False


def detect_extraction_changes(
    current_extraction: Dict[str, Any],
    *,
    previous_extraction: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Compare current_extraction with previous_extraction deterministically.
    Distinguishes formatting/chrome noise from meaningful scheme eligibility, amount,
    fee, deadline, document, URL, or lifecycle transitions.
    """
    source_id = str(current_extraction.get("source_id") or "")
    current_snapshot_id = str(current_extraction.get("snapshot_id") or "")
    previous_snapshot_id = str(previous_extraction["snapshot_id"]) if previous_extraction else None
    source_host = urlparse(str(current_extraction.get("final_url") or current_extraction.get("source_url") or "")).hostname or ""

    curr_status = str(current_extraction.get("extraction_status") or "")
    prev_status = str(previous_extraction.get("extraction_status") or "") if previous_extraction else None
    curr_scripts = list(current_extraction.get("detected_scripts") or [])
    base_uncertainty: List[str] = []
    if current_extraction.get("text_truncated") or current_extraction.get("sections_truncated"):
        base_uncertainty.append("document_truncated_at_storage_bounds")
    if current_extraction.get("signals_truncated"):
        cats = ",".join(current_extraction.get("truncated_signal_categories") or [])
        base_uncertainty.append(f"signal_extraction_truncated:{cats}" if cats else "signal_extraction_truncated")
    if any(s != "Latin" for s in curr_scripts):
        base_uncertainty.append("non_english_content_requires_manual_translation_review")

    detected: List[Dict[str, Any]] = []

    # 1. Handle scanned PDFs explicitly as requiring OCR human review
    if curr_status == ExtractionStatus.SCANNED_PDF_NO_TEXT.value:
        detected.append(
            {
                "change_type": CandidateChangeType.PORTAL_CONTENT_CHANGE.value,
                "field_path": "extraction.needs_ocr_review",
                "previous_document_value": prev_status,
                "current_document_value": "scanned_pdf_no_text",
                "risk_level": CandidateRiskLevel.HIGH.value,
                "confidence_score": 0.4,
                "uncertainty_reasons": list(dict.fromkeys(base_uncertainty + ["scanned_pdf_requires_ocr_review"])),
                "excerpt": current_extraction.get("error_message") or "Image-based PDF contains insufficient selectable text for deterministic diff.",
                "previous_excerpt": None,
                "page_number": 1,
                "section_heading": None,
                "matched_pattern": "scanned_pdf_no_text",
            }
        )
        return SnapshotDiffSummary(
            source_id=source_id,
            previous_snapshot_id=previous_snapshot_id,
            current_snapshot_id=current_snapshot_id,
            pipeline_stage="change_detected",
            has_meaningful_change=True,
            change_reason="scanned_pdf_requires_ocr_review",
            detected_changes=detected,
        ).model_dump(mode="json")

    # 2. Handle empty / corrupt / missing-artifact / unsupported regressions cleanly
    if curr_status in {
        ExtractionStatus.EMPTY_DOCUMENT.value,
        ExtractionStatus.UNSUPPORTED_FORMAT.value,
        ExtractionStatus.EXTRACTION_FAILED.value,
    }:
        if prev_status == ExtractionStatus.EXTRACTED.value:
            detected.append(
                {
                    "change_type": CandidateChangeType.PORTAL_CONTENT_CHANGE.value,
                    "field_path": "extraction.status",
                    "previous_document_value": prev_status,
                    "current_document_value": curr_status,
                    "risk_level": CandidateRiskLevel.HIGH.value,
                    "confidence_score": 0.35,
                    "uncertainty_reasons": list(dict.fromkeys(base_uncertainty + [f"extraction_regression_{curr_status}"])),
                    "excerpt": current_extraction.get("error_message") or f"Document became unreadable ({curr_status}).",
                    "previous_excerpt": None,
                    "page_number": None,
                    "section_heading": None,
                    "matched_pattern": curr_status,
                }
            )
            return SnapshotDiffSummary(
                source_id=source_id,
                previous_snapshot_id=previous_snapshot_id,
                current_snapshot_id=current_snapshot_id,
                pipeline_stage="change_detected",
                has_meaningful_change=True,
                change_reason=f"extraction_regression_{curr_status}",
                detected_changes=detected,
            ).model_dump(mode="json")

        return SnapshotDiffSummary(
            source_id=source_id,
            previous_snapshot_id=previous_snapshot_id,
            current_snapshot_id=current_snapshot_id,
            pipeline_stage="extracted",
            has_meaningful_change=False,
            change_reason=f"non_extractable_{curr_status}",
            detected_changes=[],
        ).model_dump(mode="json")

    # 3. Fast equality check after boilerplate/chrome normalization
    if (
        previous_extraction is not None
        and prev_status == ExtractionStatus.EXTRACTED.value
        and current_extraction.get("normalized_text_hash") == previous_extraction.get("normalized_text_hash")
    ):
        return SnapshotDiffSummary(
            source_id=source_id,
            previous_snapshot_id=previous_snapshot_id,
            current_snapshot_id=current_snapshot_id,
            pipeline_stage="extracted",
            has_meaningful_change=False,
            change_reason="normalized_text_unchanged",
            detected_changes=[],
        ).model_dump(mode="json")

    curr_sigs = _extract_primary_signals(current_extraction)
    prev_sigs = _extract_primary_signals(previous_extraction) if previous_extraction else {
        "lifecycle_cues": [],
        "amounts": [],
        "fees": [],
        "ambiguous_amounts": [],
        "ages": [],
        "incomes": [],
        "deadlines": [],
        "documents": [],
        "eligibility_criteria": [],
        "application_process": [],
        "departments": [],
        "jurisdictions": [],
    }

    signal_specs = (
        ("lifecycle_cues", CandidateChangeType.LIFECYCLE_STATUS.value, "status.lifecycle_status", CandidateRiskLevel.CRITICAL.value, 0.88),
        ("amounts", CandidateChangeType.BENEFIT_AMOUNT.value, "benefits.amount", CandidateRiskLevel.HIGH.value, 0.85),
        ("fees", CandidateChangeType.PORTAL_CONTENT_CHANGE.value, "fees_or_charges", CandidateRiskLevel.MEDIUM.value, 0.80),
        ("ambiguous_amounts", CandidateChangeType.PORTAL_CONTENT_CHANGE.value, "monetary_values_review", CandidateRiskLevel.HIGH.value, 0.50),
        ("ages", CandidateChangeType.ELIGIBILITY_AGE.value, "eligibility.age_bounds", CandidateRiskLevel.HIGH.value, 0.85),
        ("incomes", CandidateChangeType.ELIGIBILITY_INCOME.value, "eligibility.income_limit", CandidateRiskLevel.HIGH.value, 0.85),
        ("deadlines", CandidateChangeType.DEADLINE_DATE.value, "status.deadline_date", CandidateRiskLevel.MEDIUM.value, 0.82),
        ("documents", CandidateChangeType.REQUIRED_DOCUMENTS.value, "required_documents", CandidateRiskLevel.MEDIUM.value, 0.80),
        ("eligibility_criteria", CandidateChangeType.ELIGIBILITY_CRITERIA.value, "eligibility.criteria", CandidateRiskLevel.HIGH.value, 0.78),
        ("application_process", CandidateChangeType.APPLICATION_PROCEDURE.value, "application_process", CandidateRiskLevel.MEDIUM.value, 0.72),
        ("departments", CandidateChangeType.PORTAL_CONTENT_CHANGE.value, "ownership.department", CandidateRiskLevel.MEDIUM.value, 0.75),
        ("jurisdictions", CandidateChangeType.PORTAL_CONTENT_CHANGE.value, "ownership.jurisdiction", CandidateRiskLevel.HIGH.value, 0.72),
    )

    for sig_key, change_type, field_path, risk, conf in signal_specs:
        added, removed = _diff_signal_list(prev_sigs[sig_key], curr_sigs[sig_key])
        if sig_key == "documents":
            if added or (previous_extraction is not None and removed):
                curr_doc_vals = [d["value"] for d in curr_sigs["documents"]]
                prev_doc_vals = [d["value"] for d in prev_sigs["documents"]] if previous_extraction else None
                anchor = added[0] if added else removed[0]
                detected.append(
                    {
                        "change_type": change_type,
                        "field_path": field_path,
                        "previous_document_value": prev_doc_vals,
                        "current_document_value": curr_doc_vals,
                        "risk_level": risk,
                        "confidence_score": conf,
                        "uncertainty_reasons": list(base_uncertainty),
                        "excerpt": anchor["excerpt"],
                        "previous_excerpt": removed[0]["excerpt"] if removed else None,
                        "page_number": anchor.get("page_number"),
                        "section_heading": anchor.get("section_heading"),
                        "matched_pattern": sig_key,
                    }
                )
            continue

        # Baseline snapshot (no previous_extraction)
        if previous_extraction is None and sig_key != "lifecycle_cues":
            if sig_key in ("fees", "ambiguous_amounts", "eligibility_criteria", "application_process", "departments", "jurisdictions"):
                continue
            for item in added[:2]:
                detected.append(
                    {
                        "change_type": change_type,
                        "field_path": field_path,
                        "previous_document_value": None,
                        "current_document_value": item["value"],
                        "risk_level": risk,
                        "confidence_score": round(conf - 0.1, 2),
                        "uncertainty_reasons": list(dict.fromkeys(base_uncertainty + ["baseline_snapshot_no_prior_document"])),
                        "excerpt": item["excerpt"],
                        "previous_excerpt": None,
                        "page_number": item.get("page_number"),
                        "section_heading": item.get("section_heading"),
                        "matched_pattern": sig_key,
                    }
                )
            continue

        if not added and not removed:
            continue

        pairs, unmatched_rem, unmatched_add = _pair_changed_signals(removed, added)
        for prev_item, curr_item in pairs:
            uncertainties = list(base_uncertainty)
            if sig_key == "ambiguous_amounts":
                uncertainties.append("ambiguous_monetary_context_requires_review")
            elif prev_item is None and previous_extraction is not None:
                uncertainties.append("new_signal_without_exact_prior_counterpart")
            detected.append(
                {
                    "change_type": change_type,
                    "field_path": field_path,
                    "previous_document_value": prev_item["value"] if prev_item else None,
                    "current_document_value": curr_item["value"],
                    "risk_level": risk,
                    "confidence_score": conf if prev_item else round(max(0.35, conf - 0.12), 2),
                    "uncertainty_reasons": list(dict.fromkeys(uncertainties)),
                    "excerpt": curr_item["excerpt"],
                    "previous_excerpt": prev_item["excerpt"] if prev_item else None,
                    "page_number": curr_item.get("page_number"),
                    "section_heading": curr_item.get("section_heading"),
                    "matched_pattern": sig_key,
                }
            )

        if unmatched_rem or unmatched_add:
            anchor = unmatched_add[0] if unmatched_add else unmatched_rem[0]
            prev_vals = [r["value"] for r in unmatched_rem] if unmatched_rem else None
            curr_vals = [a["value"] for a in unmatched_add] if unmatched_add else None
            detected.append(
                {
                    "change_type": CandidateChangeType.PORTAL_CONTENT_CHANGE.value,
                    "field_path": f"{field_path}_unpaired_review",
                    "previous_document_value": prev_vals,
                    "current_document_value": curr_vals,
                    "risk_level": CandidateRiskLevel.HIGH.value,
                    "confidence_score": 0.42,
                    "uncertainty_reasons": list(
                        dict.fromkeys(base_uncertainty + ["ambiguous_multiple_signal_changes_cannot_pair"])
                    ),
                    "excerpt": " | ".join(a["excerpt"] for a in unmatched_add[:2]) or anchor["excerpt"],
                    "previous_excerpt": " | ".join(r["excerpt"] for r in unmatched_rem[:2]) if unmatched_rem else None,
                    "page_number": anchor.get("page_number"),
                    "section_heading": anchor.get("section_heading"),
                    "matched_pattern": f"{sig_key}_unpaired",
                }
            )

    # 4. Discovered links: classify safely using official domain or apply-context evidence
    curr_links = list(current_extraction.get("discovered_links") or [])
    prev_links = list(previous_extraction.get("discovered_links") or []) if previous_extraction else []
    if not curr_links and current_extraction.get("discovered_urls"):
        curr_links = [{"url": u, "anchor_text": "", "section_heading": None, "is_official_domain": False, "has_apply_cue": False} for u in current_extraction["discovered_urls"] if isinstance(u, str)]
    if not prev_links and previous_extraction and previous_extraction.get("discovered_urls"):
        prev_links = [{"url": u} for u in previous_extraction["discovered_urls"] if isinstance(u, str)]

    prev_link_urls = {lk.get("url") for lk in prev_links if lk.get("url")}
    curr_link_urls = {lk.get("url") for lk in curr_links if lk.get("url")}
    new_links = [lk for lk in curr_links if lk.get("url") and lk["url"] not in prev_link_urls]
    old_links = [lk for lk in prev_links if lk.get("url") and lk["url"] not in curr_link_urls]

    if previous_extraction is not None and new_links:
        for link in new_links:
            url_val = link["url"]
            anchor_txt = str(link.get("anchor_text") or "")
            sec_head = link.get("section_heading")
            is_official = bool(link.get("is_official_domain"))
            has_apply = bool(link.get("has_apply_cue"))
            link_host = (urlparse(url_val).hostname or "").lower()
            prev_same_host = old_links[0]["url"] if old_links else None

            if is_official:
                uncertainties = list(base_uncertainty)
                if source_host and link_host and link_host != source_host.lower():
                    uncertainties.append("cross_domain_official_portal")
                if not has_apply:
                    uncertainties.append("official_link_without_explicit_apply_anchor")
                detected.append(
                    {
                        "change_type": CandidateChangeType.APPLICATION_URL.value,
                        "field_path": "application_url",
                        "previous_document_value": prev_same_host,
                        "current_document_value": url_val,
                        "risk_level": CandidateRiskLevel.HIGH.value,
                        "confidence_score": 0.80 if has_apply else 0.65,
                        "uncertainty_reasons": list(dict.fromkeys(uncertainties)),
                        "excerpt": f"Link '{anchor_txt or url_val}' -> {url_val}",
                        "previous_excerpt": f"Previous link: {prev_same_host}" if prev_same_host else None,
                        "page_number": None,
                        "section_heading": sec_head,
                        "matched_pattern": "discovered_links_official",
                    }
                )
            elif has_apply:
                uncertainties = list(dict.fromkeys(base_uncertainty + ["unrecognized_external_domain_requires_manual_verification"]))
                detected.append(
                    {
                        "change_type": CandidateChangeType.APPLICATION_URL.value,
                        "field_path": "application_url",
                        "previous_document_value": prev_same_host,
                        "current_document_value": url_val,
                        "risk_level": CandidateRiskLevel.HIGH.value,
                        "confidence_score": 0.35,
                        "uncertainty_reasons": uncertainties,
                        "excerpt": f"Uncertain application link '{anchor_txt}' -> {url_val}",
                        "previous_excerpt": f"Previous link: {prev_same_host}" if prev_same_host else None,
                        "page_number": None,
                        "section_heading": sec_head,
                        "matched_pattern": "discovered_links_uncertain_apply",
                    }
                )
            else:
                uncertainties = list(dict.fromkeys(base_uncertainty + ["non_official_external_link_not_application_url"]))
                detected.append(
                    {
                        "change_type": CandidateChangeType.PORTAL_CONTENT_CHANGE.value,
                        "field_path": "external_links_observed",
                        "previous_document_value": None,
                        "current_document_value": url_val,
                        "risk_level": CandidateRiskLevel.LOW.value,
                        "confidence_score": 0.30,
                        "uncertainty_reasons": uncertainties,
                        "excerpt": f"Observed external link '{anchor_txt or url_val}' -> {url_val}",
                        "previous_excerpt": None,
                        "page_number": None,
                        "section_heading": sec_head,
                        "matched_pattern": "discovered_links_external",
                    }
                )

    # 5. Always inspect uncovered meaningful prose changes even when structured signals also fired
    if previous_extraction is not None and prev_status == ExtractionStatus.EXTRACTED.value:
        removed_lines, added_lines = _compute_meaningful_line_diff(
            previous_extraction.get("normalized_text", ""),
            current_extraction.get("normalized_text", ""),
        )
        uncovered_added = [ln for ln in added_lines if not _line_already_covered(ln, detected)]
        uncovered_removed = [ln for ln in removed_lines if not _line_already_covered(ln, detected)]
        if uncovered_added or uncovered_removed:
            sample_added = uncovered_added[0] if uncovered_added else None
            sample_removed = uncovered_removed[0] if uncovered_removed else None
            pg, sec_head = _locate_line_in_sections(
                sample_added or sample_removed or "",
                current_extraction.get("sections") or [],
            )
            non_latin = any(s != "Latin" for s in curr_scripts)
            uncertainties = list(base_uncertainty)
            uncertainties.append("unstructured_text_change_no_exact_field_rule")
            detected.append(
                {
                    "change_type": (
                        CandidateChangeType.PORTAL_CONTENT_CHANGE.value
                        if non_latin
                        else CandidateChangeType.SCHEME_NAME_DESCRIPTION.value
                    ),
                    "field_path": "description_or_rules",
                    "previous_document_value": sample_removed,
                    "current_document_value": sample_added,
                    "risk_level": CandidateRiskLevel.HIGH.value if non_latin else CandidateRiskLevel.MEDIUM.value,
                    "confidence_score": 0.45 if non_latin else 0.58,
                    "uncertainty_reasons": list(dict.fromkeys(uncertainties)),
                    "excerpt": " | ".join(uncovered_added[:3]) or (sample_removed or ""),
                    "previous_excerpt": " | ".join(uncovered_removed[:3]) if uncovered_removed else None,
                    "page_number": pg,
                    "section_heading": sec_head,
                    "matched_pattern": "line_diff",
                }
            )

    has_change = len(detected) > 0
    return SnapshotDiffSummary(
        source_id=source_id,
        previous_snapshot_id=previous_snapshot_id,
        current_snapshot_id=current_snapshot_id,
        pipeline_stage="change_detected" if has_change else "extracted",
        has_meaningful_change=has_change,
        change_reason="meaningful_changes_detected" if has_change else "no_meaningful_change_detected",
        detected_changes=detected,
    ).model_dump(mode="json")
