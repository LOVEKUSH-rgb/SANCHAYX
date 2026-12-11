"""Evidence-backed, non-mutating CandidateUpdate generation for Stage 2B.2a."""

import hashlib
import json
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

from pymongo.errors import DuplicateKeyError

from app.database import (
    InMemoryMongoCollection,
    get_audit_logs_collection,
    get_candidate_updates_collection,
    get_candidate_updates_unique_index_error,
    get_free_benefits_collection,
    get_schemes_collection,
    is_candidate_updates_unique_index_ready,
    is_mongodb_active,
)
from app.schemas_intelligence import (
    CandidateUpdate,
    EvidenceSpan,
    ReliabilityLevel,
    SourceJurisdiction,
)
from app.services.change_detector import detect_extraction_changes
from app.services.serialization import sanitize_mongo_doc
from app.services.source_registry import get_source_by_id, record_audit_event, utc_now_iso

MAX_EVIDENCE_EXCERPT_CHARS = 800


class CandidateGenerationError(RuntimeError):
    """Raised when fail-closed candidate DB readiness or schema safety checks fail."""


def _canonical_json(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, str):
        return re.sub(r"\s+", " ", value.strip()).lower()
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def _compute_candidate_key(
    *,
    source_id: str,
    current_snapshot_id: str,
    target_id: str,
    change_type: str,
    field_path: str,
    proposed_value: Any,
) -> str:
    raw = f"{source_id}|{current_snapshot_id}|{target_id}|{change_type}|{field_path}|{_canonical_json(proposed_value)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _compute_equivalence_key(
    *,
    source_id: str,
    target_id: str,
    change_type: str,
    field_path: str,
    proposed_value: Any,
) -> str:
    """Equivalence across snapshots keys on source, target entity, change_type, field_path, and proposed value."""
    raw = f"{source_id}|{target_id}|{change_type}|{field_path}|{_canonical_json(proposed_value)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _bound_excerpt_preserving_value(excerpt: str, target_value: Any = None) -> Tuple[str, bool]:
    cleaned = re.sub(r"\s+", " ", (excerpt or "").strip())
    if len(cleaned) <= MAX_EVIDENCE_EXCERPT_CHARS:
        return cleaned, False
    val_str = str(target_value or "").strip()
    if val_str and val_str in cleaned:
        idx = cleaned.find(val_str)
        margin = max(0, (MAX_EVIDENCE_EXCERPT_CHARS - len(val_str)) // 2)
        start = max(0, idx - margin)
        end = min(len(cleaned), start + MAX_EVIDENCE_EXCERPT_CHARS)
        return cleaned[start:end], True
    return cleaned[:MAX_EVIDENCE_EXCERPT_CHARS], True


def _lookup_approved_target(
    target_id: Optional[str],
    *,
    schemes_col=None,
    free_benefits_col=None,
) -> Tuple[str, Optional[Dict[str, Any]]]:
    if not target_id:
        return "portal_source", None
    s_col = schemes_col if schemes_col is not None else get_schemes_collection()
    fb_col = free_benefits_col if free_benefits_col is not None else get_free_benefits_collection()

    scheme_doc = s_col.find_one({"$or": [{"scheme_id": target_id}, {"id": target_id}]})
    if scheme_doc:
        return "scheme", sanitize_mongo_doc(scheme_doc)
    fb_doc = fb_col.find_one({"benefit_id": target_id})
    if fb_doc:
        return "free_benefit", sanitize_mongo_doc(fb_doc)
    return "portal_source", None


def _read_approved_field_value(target_type: str, doc: Optional[Dict[str, Any]], field_path: str) -> Any:
    if not doc:
        return None
    if target_type == "scheme":
        if field_path == "benefits.amount":
            return (doc.get("benefits") or {}).get("amount")
        if field_path == "eligibility.age_bounds":
            elig = doc.get("eligibility") or {}
            return {"min_age": elig.get("min_age"), "max_age": elig.get("max_age")}
        if field_path == "eligibility.income_limit":
            elig = doc.get("eligibility") or {}
            return {"income_limit": elig.get("income_limit"), "income_unit": elig.get("income_unit")}
        if field_path == "status.lifecycle_status":
            st = doc.get("status") or {}
            return st.get("lifecycle_status")
        if field_path == "status.deadline_date":
            return (doc.get("status") or {}).get("closed_date")
        if field_path == "required_documents":
            return doc.get("required_documents")
        if field_path == "application_url":
            return doc.get("application_url") or (doc.get("verification") or {}).get("official_url")
        if field_path == "description_or_rules":
            return (doc.get("benefits") or {}).get("summary")
    elif target_type == "free_benefit":
        if field_path == "benefits.amount":
            return doc.get("benefit")
        if field_path == "eligibility.age_bounds":
            se = doc.get("structured_eligibility") or {}
            return {"min_age": se.get("min_age"), "max_age": se.get("max_age")}
        if field_path == "eligibility.income_limit":
            return (doc.get("structured_eligibility") or {}).get("max_annual_income")
        if field_path == "status.lifecycle_status":
            return doc.get("status")
        if field_path == "status.deadline_date":
            return doc.get("last_date")
        if field_path == "required_documents":
            return doc.get("required_documents")
        if field_path == "application_url":
            return doc.get("application_url") or doc.get("official_source")
        if field_path == "description_or_rules":
            return doc.get("eligibility_text")
    return None


def _matches_approved_value(field_path: str, approved_val: Any, current_doc_val: Any) -> bool:
    if approved_val is None or current_doc_val is None:
        return False
    if _canonical_json(approved_val) == _canonical_json(current_doc_val):
        return True
    if field_path == "application_url" and str(approved_val).rstrip("/").lower() == str(current_doc_val).rstrip("/").lower():
        return True
    if field_path in ("benefits.amount", "eligibility.income_limit", "eligibility.age_bounds"):
        app_nums = re.findall(r"\d+(?:,\d+)*(?:\.\d+)?", str(approved_val))
        curr_nums = re.findall(r"\d+(?:,\d+)*(?:\.\d+)?", str(current_doc_val))
        if app_nums and curr_nums:
            return [n.replace(",", "") for n in app_nums] == [n.replace(",", "") for n in curr_nums]
    return False


def generate_candidates_for_extraction(
    current_extraction: Dict[str, Any],
    *,
    previous_extraction: Optional[Dict[str, Any]] = None,
    source: Optional[Dict[str, Any]] = None,
    candidate_col=None,
    registry_col=None,
    schemes_col=None,
    free_benefits_col=None,
    audit_col=None,
) -> Dict[str, Any]:
    """
    Compare current_extraction with previous_extraction (and approved record metadata in read-only mode)
    and persist deduplicated, human-review-required CandidateUpdate records.
    Never modifies schemes, free_benefits, or lic_plans, and never marks any candidate approved/published.
    """
    cand_col = candidate_col if candidate_col is not None else get_candidate_updates_collection()
    if (
        not isinstance(cand_col, InMemoryMongoCollection)
        and is_mongodb_active()
        and not is_candidate_updates_unique_index_ready()
    ):
        reason = get_candidate_updates_unique_index_error() or (
            "MongoDB unique index 'uniq_candidate_key' on candidate_updates is unavailable."
        )
        raise CandidateGenerationError(reason)

    source_id = str(current_extraction.get("source_id") or "")
    resolved_source = sanitize_mongo_doc(source) if source else get_source_by_id(source_id, col=registry_col)
    if not resolved_source:
        resolved_source = {
            "source_id": source_id,
            "jurisdiction": {"level": "central", "code": "IN", "name": "All India"},
            "reliability_level": ReliabilityLevel.PRIMARY_MINISTRY.value,
            "associated_scheme_ids": [],
        }

    jurisdiction = SourceJurisdiction(**(resolved_source.get("jurisdiction") or {"level": "central", "code": "IN", "name": "All India"}))
    reliability = ReliabilityLevel(resolved_source.get("reliability_level") or ReliabilityLevel.PRIMARY_MINISTRY.value)
    assoc_ids = list(resolved_source.get("associated_scheme_ids") or [])

    diff_summary = detect_extraction_changes(current_extraction, previous_extraction=previous_extraction)
    resolved_audit = audit_col if audit_col is not None else get_audit_logs_collection()

    try:
        record_audit_event(
            action="snapshot_diff_completed",
            target_type="extracted_document",
            target_id=str(current_extraction.get("extraction_id") or current_extraction.get("snapshot_id")),
            actor_type="collector_worker",
            change_summary={
                "source_id": source_id,
                "previous_snapshot_id": diff_summary["previous_snapshot_id"],
                "current_snapshot_id": diff_summary["current_snapshot_id"],
                "pipeline_stage": diff_summary["pipeline_stage"],
                "has_meaningful_change": diff_summary["has_meaningful_change"],
                "change_count": len(diff_summary["detected_changes"]),
            },
            audit_col=resolved_audit,
        )
    except Exception as exc:
        raise CandidateGenerationError(
            f"Audit persistence failed during change detection for source '{source_id}': {exc}"
        ) from exc

    if not diff_summary["has_meaningful_change"]:
        return {
            "diff_summary": diff_summary,
            "candidates_created": 0,
            "candidates_deduplicated": 0,
            "candidates": [],
        }

    # Resolve associated target entity cleanly without mutating approved records
    if len(assoc_ids) == 1:
        resolved_targets: List[Tuple[Optional[str], str, Optional[Dict[str, Any]], List[str]]] = []
        t_type, t_doc = _lookup_approved_target(assoc_ids[0], schemes_col=schemes_col, free_benefits_col=free_benefits_col)
        resolved_targets.append((assoc_ids[0], t_type, t_doc, []))
    elif len(assoc_ids) > 1:
        # Multi-scheme portal source: preserve portal_source context + surface ambiguity cleanly
        resolved_targets = [
            (
                None,
                "portal_source",
                None,
                [f"source_maps_to_multiple_targets:{','.join(assoc_ids[:5])}"],
            )
        ]
    else:
        resolved_targets = [(None, "portal_source", None, [])]

    created_docs: List[Dict[str, Any]] = []
    dedup_count = 0

    for change in diff_summary["detected_changes"]:
        for scheme_id, target_type, approved_doc, scope_uncertainties in resolved_targets:
            field_path = str(change["field_path"])
            approved_val = _read_approved_field_value(target_type, approved_doc, field_path)
            prev_doc_val = change.get("previous_document_value")
            curr_doc_val = change.get("current_document_value")

            # For baseline snapshots with no previous document, skip routine extracted signals if
            # they already match the approved scheme value cleanly (keep critical lifecycle alerts).
            if (
                previous_extraction is None
                and change["change_type"] != "lifecycle_status"
                and change.get("matched_pattern") != "scanned_pdf_no_text"
                and _matches_approved_value(field_path, approved_val, curr_doc_val)
            ):
                continue

            target_key = scheme_id or f"portal:{source_id}"
            cand_key = _compute_candidate_key(
                source_id=source_id,
                current_snapshot_id=str(current_extraction["snapshot_id"]),
                target_id=target_key,
                change_type=str(change["change_type"]),
                field_path=field_path,
                proposed_value=curr_doc_val,
            )
            equiv_key = _compute_equivalence_key(
                source_id=source_id,
                target_id=target_key,
                change_type=str(change["change_type"]),
                field_path=field_path,
                proposed_value=curr_doc_val,
            )

            # 1. Exact snapshot idempotency check
            existing_exact = cand_col.find_one({"candidate_key": cand_key})
            if existing_exact:
                dedup_count += 1
                created_docs.append(sanitize_mongo_doc(existing_exact))
                continue

            # 2. Equivalent still-pending candidate from earlier snapshot (differs by proposed_value/prev)
            existing_equiv = cand_col.find_one({"equivalence_key": equiv_key, "approval_status": "pending_review"})
            if existing_equiv:
                dedup_count += 1
                created_docs.append(sanitize_mongo_doc(existing_equiv))
                continue

            excerpt_txt, excerpt_trunc = _bound_excerpt_preserving_value(
                str(change.get("excerpt") or ""),
                target_value=curr_doc_val,
            )
            prev_excerpt_raw = change.get("previous_excerpt")
            prev_excerpt_txt = None
            if prev_excerpt_raw:
                prev_excerpt_txt, prev_trunc = _bound_excerpt_preserving_value(
                    str(prev_excerpt_raw),
                    target_value=prev_doc_val,
                )
                excerpt_trunc = excerpt_trunc or prev_trunc

            evidence = EvidenceSpan(
                snapshot_id=str(current_extraction["snapshot_id"]),
                source_id=source_id,
                source_url=str(current_extraction["source_url"]),
                final_url=str(current_extraction["final_url"]),
                fetched_at=str(current_extraction["fetched_at"]),
                sha256_hash=str(current_extraction["sha256_hash"]),
                extraction_id=str(current_extraction["extraction_id"]),
                page_number=change.get("page_number"),
                section_heading=change.get("section_heading"),
                excerpt=excerpt_txt or str(curr_doc_val or change["change_type"]),
                previous_excerpt=prev_excerpt_txt,
                excerpt_truncated=excerpt_trunc,
                matched_pattern=change.get("matched_pattern"),
            )

            uncertainties = list(dict.fromkeys((change.get("uncertainty_reasons") or []) + scope_uncertainties))
            candidate_doc = CandidateUpdate(
                candidate_id=f"cand_{uuid.uuid4().hex[:16]}",
                candidate_key=cand_key,
                equivalence_key=equiv_key,
                source_id=source_id,
                source_url=str(current_extraction["source_url"]),
                final_url=str(current_extraction["final_url"]),
                fetched_at=str(current_extraction["fetched_at"]),
                previous_snapshot_id=diff_summary["previous_snapshot_id"],
                current_snapshot_id=str(current_extraction["snapshot_id"]),
                current_content_hash=str(current_extraction["sha256_hash"]),
                extraction_id=str(current_extraction["extraction_id"]),
                target_entity_type=target_type,  # type: ignore[arg-type]
                scheme_id=scheme_id,
                jurisdiction=jurisdiction,
                reliability_level=reliability,
                change_type=change["change_type"],
                field_path=field_path,
                previous_document_value=prev_doc_val,
                current_document_value=curr_doc_val,
                approved_record_value=approved_val,
                evidence_spans=[evidence],
                confidence_score=float(change["confidence_score"]),
                uncertainty_reasons=uncertainties,
                risk_level=change["risk_level"],
                requires_human_review=True,
                pipeline_stage="candidate_generated",
                approval_status="pending_review",
                created_at=utc_now_iso(),
            ).model_dump(mode="json")

            try:
                cand_col.insert_one(candidate_doc)
            except DuplicateKeyError:
                existing_dup = (
                    cand_col.find_one({"candidate_key": cand_key})
                    or cand_col.find_one({"equivalence_key": equiv_key, "approval_status": "pending_review"})
                )
                if existing_dup:
                    dedup_count += 1
                    created_docs.append(sanitize_mongo_doc(existing_dup))
                    continue
                raise

            try:
                record_audit_event(
                    action="candidate_update_generated",
                    target_type="candidate_update",
                    target_id=candidate_doc["candidate_id"],
                    actor_type="collector_worker",
                    change_summary={
                        "source_id": source_id,
                        "scheme_id": scheme_id,
                        "change_type": candidate_doc["change_type"],
                        "field_path": field_path,
                        "risk_level": candidate_doc["risk_level"],
                        "current_snapshot_id": candidate_doc["current_snapshot_id"],
                        "approval_status": candidate_doc["approval_status"],
                    },
                    audit_col=resolved_audit,
                )
            except Exception as exc:
                try:
                    cand_col.delete_one({"candidate_id": candidate_doc["candidate_id"]})
                except Exception:
                    pass
                raise CandidateGenerationError(
                    f"Audit persistence failed after candidate insert '{candidate_doc['candidate_id']}': {exc}"
                ) from exc

            created_docs.append(sanitize_mongo_doc(candidate_doc))

    return {
        "diff_summary": diff_summary,
        "candidates_created": len(created_docs) - dedup_count,
        "candidates_deduplicated": dedup_count,
        "candidates": created_docs,
    }
