import datetime
from typing import List, Dict, Any
from app.database import get_schemes_collection, get_db
from app.services.scheme_normalizer import normalize_scheme_record
from app.services.scheme_verifier import validate_scheme_structure, verify_scheme_compliance


def ingest_scheme_batch(raw_schemes: List[Dict[str, Any]], imported_by: str = "admin") -> Dict[str, Any]:
    """
    Ingests a list of raw scheme objects in SANCHAY v2 nested format (or compatible
    v1 payloads), normalizes them without losing nested metadata, validates structural
    integrity, verifies compliance, and upserts valid records into the schemes collection.
    Structurally malformed records are explicitly rejected and reported without persisting.
    """
    col = get_schemes_collection()
    ingested = 0
    verified_count = 0
    unverified_count = 0
    rejected_count = 0
    errors: List[str] = []
    warnings: List[str] = []

    for idx, raw in enumerate(raw_schemes):
        label = (
            raw.get("scheme_id")
            or (raw.get("name", {}).get("en") if isinstance(raw.get("name"), dict) else raw.get("name"))
            or f"index_{idx}"
        )
        try:
            norm = normalize_scheme_record(raw)
            struct_errors = validate_scheme_structure(norm)
            if struct_errors:
                rejected_count += 1
                errors.append(f"Scheme '{label}': {'; '.join(struct_errors)}")
                continue

            is_verified, msg, final_scheme = verify_scheme_compliance(norm)

            if is_verified:
                verified_count += 1
            else:
                unverified_count += 1
                warnings.append(f"Scheme '{final_scheme['scheme_id']}': {msg}")

            col.update_one(
                {"scheme_id": final_scheme["scheme_id"]},
                {"$set": final_scheme},
                upsert=True
            )
            ingested += 1
        except Exception as e:
            rejected_count += 1
            errors.append(f"Scheme '{label}': {str(e)}")

    # Record Ingestion Log in DB
    try:
        db = get_db()
        logs_col = db.get_collection("ingestion_logs")
        logs_col.insert_one({
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "imported_by": imported_by,
            "total_submitted": len(raw_schemes),
            "ingested": ingested,
            "verified_count": verified_count,
            "unverified_count": unverified_count,
            "rejected_count": rejected_count,
            "errors": errors,
            "warnings": warnings,
        })
    except Exception as log_err:
        print(f"Notice: Ingestion logging error: {log_err}")

    return {
        "status": "partial_success" if rejected_count and ingested else ("failed" if rejected_count else "success"),
        "total_submitted": len(raw_schemes),
        "ingested": ingested,
        "verified_count": verified_count,
        "unverified_count": unverified_count,
        "rejected_count": rejected_count,
        "errors": errors,
        "warnings": warnings,
    }
