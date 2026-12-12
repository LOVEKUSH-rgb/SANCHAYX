"""Deterministic technical evidence & provenance validation for Stage 2C Human Review."""

import datetime
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from app.database import (
    get_candidate_updates_collection,
    get_extracted_documents_collection,
    get_free_benefits_collection,
    get_schemes_collection,
    get_source_registry_collection,
    get_source_snapshots_collection,
)
from app.schemas_intelligence import CandidateChangeType, EvidenceValidationResult
from app.services.candidate_generator import (
    _canonical_json,
    _lookup_approved_target,
    _read_approved_field_value,
)
from app.services.scheme_verifier import TRUSTED_AUTHORITY_DOMAINS, _is_valid_http_url
from app.services.serialization import sanitize_mongo_doc
from app.services.source_registry import (
    _is_official_domain_pattern,
    utc_now_iso,
    validate_and_normalize_source_url,
)

SUPPORTED_CATALOG_FIELD_MAP: Dict[Tuple[str, str], str] = {
    (CandidateChangeType.BENEFIT_AMOUNT.value, "benefits.amount"): "benefit_amount",
    (CandidateChangeType.ELIGIBILITY_CRITERIA.value, "eligibility.criteria"): "eligibility_criteria",
    (CandidateChangeType.ELIGIBILITY_CRITERIA.value, "description_or_rules"): "eligibility_criteria",
    (CandidateChangeType.ELIGIBILITY_AGE.value, "eligibility.age_bounds"): "eligibility_age",
    (CandidateChangeType.ELIGIBILITY_INCOME.value, "eligibility.income_limit"): "eligibility_income",
    (CandidateChangeType.DEADLINE_DATE.value, "status.deadline_date"): "deadline_date",
    (CandidateChangeType.REQUIRED_DOCUMENTS.value, "required_documents"): "required_documents",
    (CandidateChangeType.LIFECYCLE_STATUS.value, "status.lifecycle_status"): "lifecycle_status",
    (CandidateChangeType.APPLICATION_URL.value, "application_url"): "application_url",
    (CandidateChangeType.SCHEME_NAME_DESCRIPTION.value, "description_or_rules"): "description_or_rules",
}

CANONICAL_SCHEME_LIFECYCLE_STATUSES = {
    "active",
    "closed_to_new_applicants",
    "superseded",
    "discontinued",
    "review_required",
}
CANONICAL_FREE_BENEFIT_STATUSES = {"active_listed", "discontinued"}

_AGE_RANGE_RE = re.compile(r"(\d{1,3})\s*(?:-|to|–|—)\s*(\d{1,3})")
_AGE_SINGLE_RE = re.compile(r"\b(\d{1,3})\b")
_INCOME_NUM_RE = re.compile(r"(\d+(?:,\d+)*(?:\.\d+)?)")
_DATE_DMY_RE = re.compile(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$")
_DATE_ISO_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def parse_age_bounds_value(val: Any) -> Tuple[Optional[Dict[str, Optional[int]]], Optional[str]]:
    """Parse structured or text age bounds into validated integer {'min_age', 'max_age'}."""
    if isinstance(val, dict):
        min_a = val.get("min_age")
        max_a = val.get("max_age")
        try:
            min_i = int(min_a) if min_a is not None else None
            max_i = int(max_a) if max_a is not None else None
        except (TypeError, ValueError):
            return None, "Age bounds dict values must be valid integers or null."
    elif isinstance(val, str):
        txt = val.strip().lower()
        if not txt:
            return None, "Age bounds value is empty."
        rng = _AGE_RANGE_RE.search(txt)
        if rng:
            min_i, max_i = int(rng.group(1)), int(rng.group(2))
        else:
            nums = [int(n) for n in _AGE_SINGLE_RE.findall(txt)]
            if len(nums) != 1:
                return None, f"Could not parse unambiguous age bounds from '{val}'."
            n = nums[0]
            if any(k in txt for k in ("below", "under", "up to", "upto", "max", "maximum")):
                min_i, max_i = None, n
            else:
                min_i, max_i = n, None
    else:
        return None, f"Unsupported age bounds type '{type(val).__name__}'."

    if min_i is None and max_i is None:
        return None, "At least one of min_age or max_age is required."
    if min_i is not None and (min_i < 0 or min_i > 120):
        return None, f"Invalid min_age ({min_i}); expected 0..120."
    if max_i is not None and (max_i < 0 or max_i > 120):
        return None, f"Invalid max_age ({max_i}); expected 0..120."
    if min_i is not None and max_i is not None and min_i > max_i:
        return None, f"Invalid age bounds: min_age ({min_i}) > max_age ({max_i})."
    return {"min_age": min_i, "max_age": max_i}, None


def parse_income_limit_value(val: Any) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Parse structured or text monetary income limit into validated numeric value and unit."""
    if isinstance(val, dict):
        raw_num = val.get("income_limit")
        unit = val.get("income_unit")
        if raw_num is None:
            return None, "income_limit cannot be None."
        try:
            num_val = float(raw_num)
        except (TypeError, ValueError):
            return None, f"Invalid numeric income_limit '{raw_num}'."
        if num_val < 0:
            return None, "income_limit cannot be negative."
        clean_unit = str(unit).strip() if unit else "per_annum"
        return {"income_limit": round(num_val, 2), "income_unit": clean_unit}, None

    if isinstance(val, (int, float)) and not isinstance(val, bool):
        if float(val) < 0:
            return None, "income_limit cannot be negative."
        return {"income_limit": round(float(val), 2), "income_unit": "per_annum"}, None

    if isinstance(val, str):
        txt = val.strip()
        if not txt:
            return None, "Income limit string is empty."
        m = _INCOME_NUM_RE.search(txt)
        if not m:
            return None, f"Could not extract numeric income limit from '{val}'."
        num = float(m.group(1).replace(",", ""))
        low = txt.lower()
        if "crore" in low:
            num *= 10_000_000.0
        elif "lakh" in low or "lac" in low:
            num *= 100_000.0
        if num < 0:
            return None, "income_limit cannot be negative."
        unit = "per_month" if any(k in low for k in ("month", "/mo", "pm")) else "per_annum"
        return {"income_limit": round(num, 2), "income_unit": unit}, None

    return None, f"Unsupported income limit type '{type(val).__name__}'."


def parse_deadline_date_value(val: Any) -> Tuple[Optional[str], Optional[str]]:
    """Parse ISO or Indian DD/MM/YYYY / Month DD YYYY date string to canonical YYYY-MM-DD."""
    if not isinstance(val, str) or not val.strip():
        return None, "Deadline date must be a non-empty date string."
    raw = val.strip()
    iso_m = _DATE_ISO_RE.fullmatch(raw)
    if iso_m:
        try:
            d = datetime.date(int(iso_m.group(1)), int(iso_m.group(2)), int(iso_m.group(3)))
            return d.isoformat(), None
        except ValueError as exc:
            return None, f"Invalid calendar date '{raw}': {exc}"

    dmy_m = _DATE_DMY_RE.fullmatch(raw)
    if dmy_m:
        try:
            d = datetime.date(int(dmy_m.group(3)), int(dmy_m.group(2)), int(dmy_m.group(1)))
            return d.isoformat(), None
        except ValueError as exc:
            return None, f"Invalid calendar date '{raw}': {exc}"

    for fmt in ("%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y"):
        try:
            d = datetime.datetime.strptime(raw, fmt).date()
            return d.isoformat(), None
        except ValueError:
            continue
    return None, f"Could not parse deadline date '{raw}' as YYYY-MM-DD or DD/MM/YYYY."


def parse_required_documents_value(val: Any) -> Tuple[Optional[List[str]], Optional[str]]:
    """Validate and normalize required_documents into a non-empty deduplicated list of strings."""
    if isinstance(val, str):
        items = [part.strip() for part in re.split(r"[;\n,]+", val) if part.strip()]
    elif isinstance(val, list):
        items = [str(item).strip() for item in val if isinstance(item, str) and item.strip()]
    else:
        return None, "required_documents must be a non-empty list of document names."

    seen = set()
    deduped: List[str] = []
    for item in items:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            deduped.append(item)
    if not deduped:
        return None, "required_documents cannot be empty."
    return deduped, None


def parse_lifecycle_status_value(val: Any, target_entity_type: str) -> Tuple[Optional[str], Optional[str]]:
    """Validate lifecycle status strictly against canonical target enums."""
    if not isinstance(val, str) or not val.strip():
        return None, "Lifecycle status must be a canonical non-empty string."
    norm = val.strip().lower()
    if target_entity_type == "free_benefit":
        if norm not in CANONICAL_FREE_BENEFIT_STATUSES:
            return (
                None,
                f"Invalid free_benefit status '{val}'; expected one of {sorted(CANONICAL_FREE_BENEFIT_STATUSES)}.",
            )
        return norm, None

    if norm not in CANONICAL_SCHEME_LIFECYCLE_STATUSES:
        return (
            None,
            f"Invalid scheme lifecycle_status '{val}'; requires canonical value from {sorted(CANONICAL_SCHEME_LIFECYCLE_STATUSES)}.",
        )
    return norm, None


def validate_application_url_value(
    val: Any,
    source_doc: Optional[Dict[str, Any]],
) -> Tuple[Optional[str], List[str], List[str]]:
    """Validate application_url against strict HTTP/HTTPS, SSRF host, and official-domain warnings."""
    issues: List[str] = []
    warnings: List[str] = []
    if not isinstance(val, str) or not val.strip():
        return None, ["application_url must be a non-empty HTTPS/HTTP URL."], warnings
    raw_url = val.strip()
    if not _is_valid_http_url(raw_url):
        return None, [f"Invalid HTTP/HTTPS URL '{raw_url}'."], warnings
    try:
        norm_url, _ = validate_and_normalize_source_url(raw_url)
    except ValueError as exc:
        return None, [f"Blocked unsafe application_url '{raw_url}': {exc}"], warnings

    parsed = urlparse(norm_url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme.lower() != "https":
        warnings.append("application_url_uses_http_not_https")
    if not _is_official_domain_pattern(host):
        warnings.append(
            f"application_url_host_not_in_trusted_gov_suffixes:{host}"
        )
    source_domain = str((source_doc or {}).get("official_domain") or "").strip().lower()
    if source_domain and host != source_domain and not host.endswith(f".{source_domain}"):
        warnings.append(f"cross_domain_application_url:{host}_vs_{source_domain}")
    return norm_url, issues, warnings


def normalize_and_validate_candidate_value(
    *,
    change_type: str,
    field_path: str,
    target_entity_type: str,
    value: Any,
    source_doc: Optional[Dict[str, Any]] = None,
) -> Tuple[Any, bool, List[str], List[str]]:
    """
    Validate and coerce proposed/reviewer-normalized candidate value using explicit allowlisted mappings.
    Returns (normalized_value, catalog_mutation_allowed, blocking_issues, review_warnings).
    """
    issues: List[str] = []
    warnings: List[str] = []

    if target_entity_type == "portal_source":
        return value, False, [], ["portal_source_candidates_cannot_mutate_catalog"]

    adapter_kind = SUPPORTED_CATALOG_FIELD_MAP.get((change_type, field_path))
    if not adapter_kind:
        return (
            value,
            False,
            [f"Unsupported catalog mutation mapping for change_type='{change_type}', field_path='{field_path}'."],
            warnings,
        )

    if adapter_kind == "benefit_amount":
        if not isinstance(value, str) or len(value.strip()) < 2:
            issues.append("Benefit amount value must be a non-empty descriptive string.")
            return value, True, issues, warnings
        if not re.search(r"\d", value):
            warnings.append("benefit_amount_contains_no_digits")
        return value.strip(), True, issues, warnings

    if adapter_kind in ("eligibility_criteria", "description_or_rules"):
        if isinstance(value, list):
            clean_list = [str(v).strip() for v in value if isinstance(v, str) and v.strip()]
            if not clean_list:
                issues.append("Eligibility/description list cannot be empty.")
            return clean_list, True, issues, warnings
        if not isinstance(value, str) or len(value.strip()) < 4:
            issues.append("Descriptive or criteria update must be a non-empty string (>= 4 chars).")
            return value, True, issues, warnings
        return value.strip(), True, issues, warnings

    if adapter_kind == "eligibility_age":
        parsed_age, err = parse_age_bounds_value(value)
        if err:
            issues.append(err)
        return parsed_age, True, issues, warnings

    if adapter_kind == "eligibility_income":
        parsed_inc, err = parse_income_limit_value(value)
        if err:
            issues.append(err)
        elif target_entity_type == "free_benefit" and parsed_inc and parsed_inc.get("income_unit") == "per_month":
            issues.append(
                "free_benefit target requires explicit annual income limit for structured_eligibility.max_annual_income (got per_month)."
            )
        return parsed_inc, True, issues, warnings

    if adapter_kind == "deadline_date":
        parsed_date, err = parse_deadline_date_value(value)
        if err:
            issues.append(err)
        return parsed_date, True, issues, warnings

    if adapter_kind == "required_documents":
        parsed_docs, err = parse_required_documents_value(value)
        if err:
            issues.append(err)
        return parsed_docs, True, issues, warnings

    if adapter_kind == "lifecycle_status":
        parsed_lc, err = parse_lifecycle_status_value(value, target_entity_type)
        if err:
            issues.append(err)
        return parsed_lc, True, issues, warnings

    if adapter_kind == "application_url":
        norm_url, url_issues, url_warnings = validate_application_url_value(value, source_doc)
        issues.extend(url_issues)
        warnings.extend(url_warnings)
        return norm_url, True, issues, warnings

    issues.append(f"Unhandled catalog adapter '{adapter_kind}'.")
    return value, False, issues, warnings


def validate_candidate_provenance(
    candidate: Dict[str, Any],
    *,
    approved_value_override: Any = None,
    has_value_override: bool = False,
    registry_col=None,
    snapshot_col=None,
    extraction_col=None,
    candidate_col=None,
    schemes_col=None,
    free_benefits_col=None,
) -> Dict[str, Any]:
    """
    Perform deterministic technical provenance, integrity, field-validity, and staleness checks.
    Does NOT assert substantive government policy accuracy (which requires human review).
    """
    clean_cand = sanitize_mongo_doc(candidate)
    candidate_id = str(clean_cand.get("candidate_id") or "")
    source_id = str(clean_cand.get("source_id") or "")
    snapshot_id = str(clean_cand.get("current_snapshot_id") or "")
    extraction_id = str(clean_cand.get("extraction_id") or "")
    content_hash = str(clean_cand.get("current_content_hash") or "")
    target_entity_type = str(clean_cand.get("target_entity_type") or "portal_source")
    scheme_id = clean_cand.get("scheme_id")
    change_type = str(clean_cand.get("change_type") or "")
    field_path = str(clean_cand.get("field_path") or "")

    eff_reg = registry_col if registry_col is not None else get_source_registry_collection()
    eff_snap = snapshot_col if snapshot_col is not None else get_source_snapshots_collection()
    eff_ext = extraction_col if extraction_col is not None else get_extracted_documents_collection()
    eff_cand = candidate_col if candidate_col is not None else get_candidate_updates_collection()
    eff_sch = schemes_col if schemes_col is not None else get_schemes_collection()
    eff_fb = free_benefits_col if free_benefits_col is not None else get_free_benefits_collection()

    blocking_issues: List[str] = []
    review_warnings: List[str] = list(clean_cand.get("uncertainty_reasons") or [])

    # 1. Source registry association check
    source_doc = eff_reg.find_one({"source_id": source_id}) if source_id else None
    source_doc_clean = sanitize_mongo_doc(source_doc) if source_doc else None
    if not source_doc_clean:
        review_warnings.append(f"source_registry_entry_missing:{source_id}")

    # 2. Snapshot existence + SHA-256 + source consistency
    snap_doc = eff_snap.find_one({"snapshot_id": snapshot_id}) if snapshot_id else None
    snap_clean = sanitize_mongo_doc(snap_doc) if snap_doc else None
    snapshot_verified = bool(snap_clean and snap_clean.get("source_id") == source_id)
    if not snap_clean:
        blocking_issues.append(f"Snapshot '{snapshot_id}' was not found in source_snapshots.")
    elif not snapshot_verified:
        blocking_issues.append(f"Snapshot '{snapshot_id}' does not belong to source '{source_id}'.")

    sha256_verified = bool(snap_clean and content_hash and snap_clean.get("sha256_hash") == content_hash)
    if snap_clean and not sha256_verified:
        blocking_issues.append("Candidate current_content_hash does not match stored snapshot sha256_hash.")

    # 3. Extraction-to-snapshot integrity
    ext_doc = eff_ext.find_one({"extraction_id": extraction_id}) if extraction_id else None
    ext_clean = sanitize_mongo_doc(ext_doc) if ext_doc else None
    extraction_verified = bool(
        ext_clean
        and ext_clean.get("snapshot_id") == snapshot_id
        and ext_clean.get("source_id") == source_id
        and ext_clean.get("sha256_hash") == content_hash
    )
    if not ext_clean:
        blocking_issues.append(f"ExtractedDocument '{extraction_id}' was not found in extracted_documents.")
    else:
        if not extraction_verified:
            blocking_issues.append("ExtractedDocument provenance mismatches snapshot_id, source_id, or sha256_hash.")
        if ext_clean.get("needs_ocr_review"):
            review_warnings.append("extraction_flagged_needs_ocr_review")
        if ext_clean.get("text_truncated") or ext_clean.get("signals_truncated"):
            review_warnings.append("extraction_truncated_verify_full_document")

    # 4. Evidence span completeness & provenance binding
    spans = list(clean_cand.get("evidence_spans") or [])
    evidence_span_complete = bool(spans)
    if not spans:
        blocking_issues.append("Candidate has no attached evidence_spans.")
    else:
        for idx, sp in enumerate(spans):
            if not isinstance(sp, dict):
                evidence_span_complete = False
                blocking_issues.append(f"Evidence span #{idx} is malformed.")
                break
            excerpt = str(sp.get("excerpt") or "").strip()
            if not excerpt:
                evidence_span_complete = False
                blocking_issues.append(f"Evidence span #{idx} is missing required excerpt text.")
            if (
                sp.get("snapshot_id") != snapshot_id
                or sp.get("source_id") != source_id
                or sp.get("sha256_hash") != content_hash
                or sp.get("extraction_id") != extraction_id
            ):
                evidence_span_complete = False
                blocking_issues.append(
                    f"Evidence span #{idx} provenance diverges from candidate snapshot/extraction/hash."
                )
            if not _is_valid_http_url(str(sp.get("final_url") or sp.get("source_url") or "")):
                evidence_span_complete = False
                blocking_issues.append(f"Evidence span #{idx} is missing valid official source URL.")
            if sp.get("excerpt_truncated"):
                review_warnings.append("evidence_excerpt_truncated")

    conf = float(clean_cand.get("confidence_score") or 0.0)
    if conf < 0.65:
        review_warnings.append(f"low_automated_confidence:{conf:.2f}")

    # 5. Catalog target & live record checks
    target_exists = False
    live_val: Any = None
    stale_detected = False
    resolved_target_doc: Optional[Dict[str, Any]] = None

    if target_entity_type == "portal_source" or not scheme_id:
        target_exists = False
        review_warnings.append("no_single_catalog_target_portal_or_unlinked")
    else:
        found_type, resolved_target_doc = _lookup_approved_target(
            str(scheme_id),
            schemes_col=eff_sch,
            free_benefits_col=eff_fb,
        )
        if not resolved_target_doc or found_type != target_entity_type:
            blocking_issues.append(
                f"Target {target_entity_type} '{scheme_id}' does not exist in approved catalog."
            )
        else:
            target_exists = True
            live_val = _read_approved_field_value(target_entity_type, resolved_target_doc, field_path)
            if _canonical_json(live_val) != _canonical_json(clean_cand.get("approved_record_value")):
                stale_detected = True
                blocking_issues.append(
                    "Stale candidate: live catalog field value has changed since this candidate was generated."
                )

    # 6. Newer snapshot / newer approved candidate conflict check
    newer_snapshot_conflict = False
    cand_fetched_at = str(clean_cand.get("fetched_at") or "")
    if source_id and cand_fetched_at:
        for s_doc in eff_snap.find({"source_id": source_id}):
            s_clean = sanitize_mongo_doc(s_doc)
            if (
                s_clean.get("snapshot_id") != snapshot_id
                and str(s_clean.get("fetched_at") or "") > cand_fetched_at
            ):
                newer_snapshot_conflict = True
                blocking_issues.append(
                    f"Newer source snapshot '{s_clean.get('snapshot_id')}' ({s_clean.get('fetched_at')}) supersedes candidate snapshot."
                )
                break

    if not newer_snapshot_conflict and target_entity_type in ("scheme", "free_benefit") and scheme_id:
        for other in eff_cand.find({"scheme_id": scheme_id, "field_path": field_path}):
            o_clean = sanitize_mongo_doc(other)
            if (
                o_clean.get("candidate_id") != candidate_id
                and o_clean.get("approval_status") == "approved"
                and str(o_clean.get("fetched_at") or "") > cand_fetched_at
            ):
                newer_snapshot_conflict = True
                blocking_issues.append(
                    f"Newer candidate '{o_clean.get('candidate_id')}' has already been approved for this field."
                )
                break

    # 7. Field-type / normalized value check
    effective_value = approved_value_override if has_value_override else clean_cand.get("current_document_value")
    norm_val, catalog_mutation_allowed, field_issues, field_warnings = normalize_and_validate_candidate_value(
        change_type=change_type,
        field_path=field_path,
        target_entity_type=target_entity_type,
        value=effective_value,
        source_doc=source_doc_clean,
    )
    review_warnings.extend(field_warnings)
    field_value_valid = len(field_issues) == 0
    if catalog_mutation_allowed:
        blocking_issues.extend(field_issues)
    elif target_entity_type != "portal_source":
        blocking_issues.extend(field_issues)

    # Technical provenance is distinct from catalog_mutation_allowed (portal candidates can still be provenanced)
    technical_provenance_valid = (
        snapshot_verified
        and sha256_verified
        and extraction_verified
        and evidence_span_complete
        and not stale_detected
        and not newer_snapshot_conflict
        and (target_exists if target_entity_type in ("scheme", "free_benefit") else True)
        and (field_value_valid if catalog_mutation_allowed else True)
    )

    return EvidenceValidationResult(
        candidate_id=candidate_id,
        technical_provenance_valid=technical_provenance_valid,
        catalog_mutation_allowed=bool(catalog_mutation_allowed and target_exists and not blocking_issues),
        blocking_issues=list(dict.fromkeys(blocking_issues)),
        review_warnings=list(dict.fromkeys(review_warnings)),
        snapshot_verified=snapshot_verified,
        sha256_verified=sha256_verified,
        extraction_verified=extraction_verified,
        evidence_span_complete=evidence_span_complete,
        target_exists=target_exists,
        field_value_valid=field_value_valid,
        stale_detected=stale_detected,
        newer_snapshot_conflict=newer_snapshot_conflict,
        live_catalog_value=live_val,
        proposed_catalog_value=norm_val,
        validated_at=utc_now_iso(),
    ).model_dump(mode="json")
