"""Validation, lookup, filtering, coverage reporting, and audit helpers for Stage 2A Source Registry."""

import copy
import datetime
import hashlib
import ipaddress
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from app.database import get_audit_logs_collection, get_source_registry_collection
from app.schemas_intelligence import (
    AccessVerificationState,
    AuditLogEntry,
    CollectionMethod,
    CoverageClassification,
    DiscoveryOrigin,
    JurisdictionCoverageItem,
    JurisdictionLevel,
    ReliabilityLevel,
    SourceAccessPolicy,
    SourceAccessPolicyUpdateRequest,
    SourceJurisdiction,
    SourceRegistryCreateRequest,
    SourceRegistryEntry,
    SourceRegistryStatus,
    SourceRegistrySummary,
    SourceType,
)
from app.services.jurisdictions import (
    ALL_JURISDICTIONS,
    CENTRAL_JURISDICTION,
    get_jurisdiction_record,
)
from app.services.scheme_verifier import TRUSTED_AUTHORITY_DOMAINS
from app.services.serialization import sanitize_mongo_doc, sanitize_mongo_value

_FORBIDDEN_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "ip6-localhost",
    "ip6-loopback",
    "metadata.google.internal",
    "metadata",
}
_FORBIDDEN_SUFFIXES = (".local", ".localhost", ".internal", ".arpa", ".home.arpa", ".lan")
_SENSITIVE_AUDIT_KEYS = {"password", "secret", "token", "api_key", "x-admin-key", "authorization", "credentials"}
_NON_STANDARD_IPV4_PART_RE = re.compile(r"^(?:0[xX][0-9a-fA-F]+|[0-9]+)$")
ACCESS_CHECK_MAX_AGE_SECONDS = 7 * 24 * 3600  # 7 days max freshness for pre-flight access checks


class AuditPersistenceError(RuntimeError):
    """Raised when audit log persistence fails and partial mutations could not be safely audited."""


def utc_now_iso() -> str:
    """Return timezone-aware UTC timestamp in ISO-8601 format."""
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _is_official_domain_pattern(hostname: str) -> bool:
    """Advisory check for recognized Indian statutory/government domain patterns (not crawl permission)."""
    host = (hostname or "").strip().lower().rstrip(".")
    if not host:
        return False
    for suffix in TRUSTED_AUTHORITY_DOMAINS:
        clean_suf = suffix.strip().lower().lstrip(".")
        if host == clean_suf or host.endswith(f".{clean_suf}"):
            return True
    return False


def _validate_non_ip_public_hostname(host: str) -> None:
    if not host:
        raise ValueError("Source URL must include a valid hostname.")
    if any(ch.isspace() for ch in host):
        raise ValueError("Hostname must not contain whitespace.")
    low = host.lower().rstrip(".")
    if low in _FORBIDDEN_HOSTNAMES or any(low.endswith(suf) for suf in _FORBIDDEN_SUFFIXES):
        raise ValueError(f"Blocked non-public or internal hostname: '{host}'.")

    # Reject any raw IPv4/IPv6 literal (including loopback, private, link-local, reserved, or unspecified).
    # Note: Live Stage 2B collectors must additionally resolve DNS and verify resolved peer IPs before connecting.
    stripped_host = low.strip("[]")
    try:
        ip_obj = ipaddress.ip_address(stripped_host)
    except ValueError:
        ip_obj = None

    if ip_obj is not None:
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise ValueError(f"Blocked private, loopback, or link-local IP host: '{host}'.")
        raise ValueError(f"Official government source URLs must use a domain name, not a raw IP address ('{host}').")

    # Reject non-standard numeric/hex/octal/shortened IPv4 representations (e.g., 0x7f.0.0.1, 0177.0.0.1, 2130706433, 127.1).
    labels = [lbl for lbl in low.split(".") if lbl != ""]
    if 1 <= len(labels) <= 4 and all(_NON_STANDARD_IPV4_PART_RE.fullmatch(lbl) for lbl in labels):
        raise ValueError(f"Blocked numeric or non-standard IPv4 host representation: '{host}'.")

    if "." not in low or low.startswith(".") or low.endswith(".") or ".." in low:
        raise ValueError(f"Invalid public domain hostname: '{host}'.")


def validate_and_normalize_source_url(
    source_url: str,
    declared_official_domain: Optional[str] = None,
) -> Tuple[str, str]:
    """
    Validate HTTP/HTTPS URL syntax, reject credentials and local/private/IP hosts,
    and enforce domain consistency without performing live network or DNS lookups.
    """
    if not isinstance(source_url, str) or not source_url.strip():
        raise ValueError("source_url is required.")
    raw = source_url.strip()
    if any(ord(ch) < 32 for ch in raw):
        raise ValueError("source_url contains invalid control characters.")

    parsed = urlparse(raw)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError("source_url must use http:// or https://.")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("source_url must not contain embedded username or password credentials.")

    host = (parsed.hostname or "").strip().lower().rstrip(".")
    _validate_non_ip_public_hostname(host)

    # Reject ambiguous userinfo or port/host anomalies
    if "@" in (parsed.netloc or ""):
        raise ValueError("source_url must not contain userinfo credentials.")

    if declared_official_domain:
        declared = declared_official_domain.strip().lower().rstrip(".")
        _validate_non_ip_public_hostname(declared)
        if not (host == declared or host.endswith(f".{declared}")):
            raise ValueError(
                f"official_domain '{declared}' does not match source_url host '{host}'."
            )
        official_domain = host
    else:
        official_domain = host

    normalized_url = parsed._replace(scheme=parsed.scheme.lower()).geturl()
    return normalized_url, official_domain


def normalize_source_jurisdiction(
    jurisdiction_name: Optional[str] = None,
    jurisdiction_level: Optional[str] = None,
) -> SourceJurisdiction:
    """Resolve Central, 28 States, and 8 UTs through the single canonical jurisdiction catalog."""
    level_hint = str(jurisdiction_level.value if isinstance(jurisdiction_level, JurisdictionLevel) else (jurisdiction_level or "")).strip().lower()
    raw_name = (jurisdiction_name or "").strip()

    if not raw_name:
        if level_hint in {"", "central"}:
            return SourceJurisdiction(
                level=JurisdictionLevel.CENTRAL,
                code=CENTRAL_JURISDICTION["code"],
                name=CENTRAL_JURISDICTION["name"],
            )
        raise ValueError("jurisdiction_name is required for 'state' and 'ut' levels.")

    rec = get_jurisdiction_record(raw_name)
    if rec is None:
        raise ValueError(f"Unrecognized jurisdiction '{raw_name}'. Must match canonical India catalog.")

    rec_level = rec["level"]
    if level_hint and level_hint != rec_level:
        raise ValueError(
            f"Jurisdiction level mismatch for '{rec['name']}': expected '{rec_level}', got '{level_hint}'."
        )

    return SourceJurisdiction(
        level=JurisdictionLevel(rec_level),
        code=rec["code"],
        name=rec["name"],
    )


def build_stable_source_id(
    jurisdiction_code: str,
    official_domain: str,
    source_url: str,
) -> str:
    """Generate a deterministic, collision-safe source_id from canonical jurisdiction and URL."""
    slug_host = re.sub(r"[^a-z0-9]+", "_", official_domain.lower()).strip("_")[:36]
    code_slug = re.sub(r"[^a-z0-9]+", "_", jurisdiction_code.lower()).strip("_")
    url_hash = hashlib.sha256(source_url.encode("utf-8")).hexdigest()[:10]
    return f"src_{code_slug}_{slug_host}_{url_hash}"


def _scrub_audit_payload(data: Any) -> Any:
    if isinstance(data, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in data.items():
            if str(k).strip().lower() in _SENSITIVE_AUDIT_KEYS:
                continue
            cleaned[k] = _scrub_audit_payload(v)
        return cleaned
    if isinstance(data, list):
        return [_scrub_audit_payload(i) for i in data]
    return sanitize_mongo_value(data)


def _build_audit_entry(
    *,
    action: str,
    target_type: str,
    target_id: str,
    actor_type: str = "admin_api",
    change_summary: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    return AuditLogEntry(
        audit_id=f"aud_{uuid.uuid4().hex[:16]}",
        action=action,  # type: ignore[arg-type]
        target_type=target_type,  # type: ignore[arg-type]
        target_id=target_id,
        timestamp=utc_now_iso(),
        actor_type=actor_type,  # type: ignore[arg-type]
        change_summary=_scrub_audit_payload(change_summary or {}),
    ).model_dump(mode="json")


def _supports_mongo_transactions(registry_col: Any, audit_col: Any) -> Any:
    """Return PyMongo client if both collections share a transaction-capable replica-set/mongos client."""
    reg_db = getattr(registry_col, "database", None)
    aud_db = getattr(audit_col, "database", None)
    if reg_db is None or reg_db is not aud_db:
        return None
    client = getattr(reg_db, "client", None)
    if client is None or not hasattr(client, "start_session"):
        return None
    topo = getattr(client, "topology_description", None)
    topo_type = str(getattr(topo, "topology_type_name", "") or "")
    if topo_type.startswith("ReplicaSet") or topo_type == "Sharded":
        return client
    return None


def record_audit_event(
    *,
    action: str,
    target_type: str,
    target_id: str,
    actor_type: str = "admin_api",
    change_summary: Optional[Dict[str, Any]] = None,
    audit_col=None,
    session=None,
) -> Dict[str, Any]:
    """Persist a non-secret Stage 2A audit log entry into audit_logs."""
    col = audit_col if audit_col is not None else get_audit_logs_collection()
    entry = _build_audit_entry(
        action=action,
        target_type=target_type,
        target_id=target_id,
        actor_type=actor_type,
        change_summary=change_summary,
    )
    if session is not None:
        col.insert_one(entry, session=session)
    else:
        col.insert_one(entry)
    return sanitize_mongo_doc(entry)


def normalize_and_validate_source_entry(
    raw: Dict[str, Any],
    *,
    default_origin: DiscoveryOrigin = DiscoveryOrigin.ADMIN_REGISTERED,
) -> SourceRegistryEntry:
    """Validate and normalize a complete or partial SourceRegistryEntry dictionary."""
    if not isinstance(raw, dict):
        raise ValueError("Source entry must be an object.")

    norm_url, official_domain = validate_and_normalize_source_url(
        raw.get("source_url", ""),
        raw.get("official_domain"),
    )

    jur_raw = raw.get("jurisdiction") if isinstance(raw.get("jurisdiction"), dict) else {}
    jurisdiction = normalize_source_jurisdiction(
        jurisdiction_name=jur_raw.get("name") or raw.get("jurisdiction_name") or raw.get("state"),
        jurisdiction_level=jur_raw.get("level") or raw.get("jurisdiction_level") or raw.get("level"),
    )

    policy_raw = raw.get("access_policy") if isinstance(raw.get("access_policy"), dict) else {}
    access_policy = SourceAccessPolicy(**policy_raw)

    source_id = (raw.get("source_id") or "").strip()
    if not source_id:
        source_id = build_stable_source_id(jurisdiction.code, official_domain, norm_url)

    now = utc_now_iso()
    assoc_ids = sorted({str(s).strip() for s in (raw.get("associated_scheme_ids") or []) if str(s).strip()})

    entry_data: Dict[str, Any] = {
        "source_id": source_id,
        "source_name": str(raw.get("source_name") or "").strip(),
        "jurisdiction": jurisdiction.model_dump(mode="json"),
        "ministry": (str(raw["ministry"]).strip() if raw.get("ministry") else None),
        "department": (str(raw["department"]).strip() if raw.get("department") else None),
        "official_domain": official_domain,
        "source_url": norm_url,
        "source_type": raw.get("source_type") or SourceType.SCHEME_PAGE,
        "collection_method": raw.get("collection_method") or CollectionMethod.MANUAL_ONLY,
        "associated_scheme_ids": assoc_ids,
        "checking_frequency_hours": raw.get("checking_frequency_hours") or 168,
        "access_policy": access_policy.model_dump(mode="json"),
        "discovery_origin": raw.get("discovery_origin") or default_origin,
        "last_checked_at": raw.get("last_checked_at"),
        "next_check_at": raw.get("next_check_at"),
        "backoff_until": raw.get("backoff_until"),
        "last_successful_fetch_at": raw.get("last_successful_fetch_at"),
        "last_content_change_at": raw.get("last_content_change_at"),
        "last_content_hash": raw.get("last_content_hash"),
        "etag": raw.get("etag"),
        "last_modified": raw.get("last_modified"),
        "last_http_status": raw.get("last_http_status"),
        "last_collection_status": raw.get("last_collection_status"),
        "source_status": raw.get("source_status") or SourceRegistryStatus.PENDING_ACCESS_CHECK,
        "reliability_level": raw.get("reliability_level") or (
            ReliabilityLevel.STATE_PORTAL
            if jurisdiction.level in (JurisdictionLevel.STATE, JurisdictionLevel.UT)
            else ReliabilityLevel.PRIMARY_MINISTRY
        ),
        "enabled": bool(raw.get("enabled", False)),
        "error_count": int(raw.get("error_count", 0) or 0),
        "consecutive_failures": int(raw.get("consecutive_failures", 0) or 0),
        "last_error": raw.get("last_error"),
        "created_at": raw.get("created_at") or now,
        "updated_at": raw.get("updated_at") or now,
    }
    return SourceRegistryEntry(**entry_data)


def list_sources(
    *,
    jurisdiction: Optional[str] = None,
    level: Optional[str] = None,
    source_type: Optional[str] = None,
    source_status: Optional[str] = None,
    access_state: Optional[str] = None,
    enabled: Optional[bool] = None,
    col=None,
) -> List[Dict[str, Any]]:
    registry_col = col if col is not None else get_source_registry_collection()
    docs = [sanitize_mongo_doc(d) for d in registry_col.find({})]

    norm_jur = None
    if jurisdiction and jurisdiction.strip():
        jur_rec = get_jurisdiction_record(jurisdiction.strip())
        norm_jur = jur_rec["name"] if jur_rec else jurisdiction.strip()

    filtered: List[Dict[str, Any]] = []
    for d in docs:
        jur = d.get("jurisdiction") or {}
        if level and str(jur.get("level", "")).lower() != level.strip().lower():
            continue
        if norm_jur and str(jur.get("name", "")).lower() != norm_jur.lower() and str(jur.get("code", "")).lower() != norm_jur.lower():
            continue
        if source_type and str(d.get("source_type", "")).lower() != source_type.strip().lower():
            continue
        if source_status and str(d.get("source_status", "")).lower() != source_status.strip().lower():
            continue
        if access_state:
            pol_state = str((d.get("access_policy") or {}).get("verification_state", "")).lower()
            if pol_state != access_state.strip().lower():
                continue
        if enabled is not None and bool(d.get("enabled", False)) is not enabled:
            continue
        filtered.append(d)

    filtered.sort(key=lambda item: (str((item.get("jurisdiction") or {}).get("code", "")), str(item.get("source_id", ""))))
    return filtered


def get_source_by_id(source_id: str, col=None) -> Optional[Dict[str, Any]]:
    registry_col = col if col is not None else get_source_registry_collection()
    doc = registry_col.find_one({"source_id": source_id})
    return sanitize_mongo_doc(doc) if doc else None


def register_source(
    payload: SourceRegistryCreateRequest,
    *,
    col=None,
    audit_col=None,
    actor_type: str = "admin_api",
) -> Dict[str, Any]:
    """Validate and insert a new source registry entry with atomic transaction or rollback on audit failure."""
    registry_col = col if col is not None else get_source_registry_collection()
    resolved_audit_col = audit_col if audit_col is not None else get_audit_logs_collection()
    raw = payload.model_dump(mode="json")
    entry = normalize_and_validate_source_entry(raw, default_origin=DiscoveryOrigin.ADMIN_REGISTERED)
    entry_dict = entry.model_dump(mode="json")

    existing = registry_col.find_one({"source_id": entry.source_id})
    if existing:
        raise ValueError(f"Source with source_id '{entry.source_id}' already exists.")

    audit_entry = _build_audit_entry(
        action="source_created",
        target_type="source_registry",
        target_id=entry.source_id,
        actor_type=actor_type,
        change_summary={
            "source_name": entry.source_name,
            "official_domain": entry.official_domain,
            "jurisdiction_code": entry.jurisdiction.code,
            "verification_state": entry.access_policy.verification_state.value,
            "enabled": entry.enabled,
            "official_domain_pattern": _is_official_domain_pattern(entry.official_domain),
        },
    )

    tx_client = _supports_mongo_transactions(registry_col, resolved_audit_col)
    if tx_client is not None:
        try:
            with tx_client.start_session() as session:
                with session.start_transaction():
                    registry_col.update_one(
                        {"source_id": entry.source_id},
                        {"$setOnInsert": entry_dict},
                        upsert=True,
                        session=session,
                    )
                    resolved_audit_col.insert_one(audit_entry, session=session)
            return sanitize_mongo_doc(entry_dict)
        except Exception as exc:
            raise AuditPersistenceError(
                f"Atomic source registration and audit persistence failed for '{entry.source_id}'."
            ) from exc

    # Compensating rollback path for JSON fallback, standalone MongoDB, and isolated test doubles
    registry_col.update_one({"source_id": entry.source_id}, {"$setOnInsert": entry_dict}, upsert=True)
    try:
        resolved_audit_col.insert_one(audit_entry)
    except Exception as audit_exc:
        try:
            registry_col.delete_one({"source_id": entry.source_id})
        except Exception as rb_exc:
            raise AuditPersistenceError(
                f"Audit log persistence failed and registry rollback failed for '{entry.source_id}'."
            ) from rb_exc
        raise AuditPersistenceError(
            f"Audit log persistence failed; source '{entry.source_id}' registration was rolled back."
        ) from audit_exc

    return sanitize_mongo_doc(entry_dict)


def update_source_access_policy(
    source_id: str,
    patch: SourceAccessPolicyUpdateRequest,
    *,
    col=None,
    audit_col=None,
    actor_type: str = "admin_api",
    reviewer_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Update access_policy / enabled / source_status with atomic transaction or rollback on audit failure."""
    registry_col = col if col is not None else get_source_registry_collection()
    resolved_audit_col = audit_col if audit_col is not None else get_audit_logs_collection()
    existing = registry_col.find_one({"source_id": source_id})
    if not existing:
        return None

    clean_existing = sanitize_mongo_doc(existing)
    previous_snapshot = copy.deepcopy(
        {
            k: existing.get(k)
            for k in (
                "access_policy",
                "enabled",
                "source_status",
                "collection_method",
                "source_url",
                "associated_scheme_ids",
                "updated_at",
            )
            if k in existing
        }
    )
    current_policy = dict(clean_existing.get("access_policy") or {})
    patch_dict = patch.model_dump(mode="json", exclude_none=True)

    for key in ("verification_state", "robots_checked_at", "crawl_allowed", "min_delay_seconds", "requires_agreement", "notes"):
        if key in patch_dict:
            current_policy[key] = patch_dict[key]

    next_url = str(clean_existing.get("source_url") or "")
    existing_domain = str(clean_existing.get("official_domain") or "").strip().lower()
    if "source_url" in patch_dict:
        proposed_url = str(patch_dict["source_url"]).strip()
        norm_url, _ = validate_and_normalize_source_url(proposed_url, existing_domain or None)
        if next_url.lower().startswith("https://") and norm_url.lower().startswith("http://"):
            raise ValueError("Cannot downgrade an existing HTTPS source_url to insecure HTTP.")
        next_url = norm_url

    next_method = str(
        patch_dict.get("collection_method") or clean_existing.get("collection_method") or CollectionMethod.MANUAL_ONLY.value
    ).lower()
    if next_method not in {
        CollectionMethod.MANUAL_ONLY.value,
        CollectionMethod.HTTP_HTML.value,
        CollectionMethod.HTTP_PDF.value,
    }:
        raise ValueError(
            f"Unsupported Stage 2D collection_method transition '{next_method}'; allowed: manual_only, http_html, http_pdf."
        )

    prev_method = str(clean_existing.get("collection_method") or CollectionMethod.MANUAL_ONLY.value).lower()
    if next_method != CollectionMethod.MANUAL_ONLY.value:
        last_check = clean_existing.get("last_access_check") if isinstance(clean_existing.get("last_access_check"), dict) else None
        if prev_method == CollectionMethod.MANUAL_ONLY.value or "collection_method" in patch_dict:
            if not last_check:
                raise ValueError(
                    "Cannot transition source to an automated collection_method before running read-only access pre-flight."
                )
            checked_at_raw = str(last_check.get("checked_at") or "").strip()
            try:
                checked_dt = datetime.datetime.fromisoformat(checked_at_raw)
                if checked_dt.tzinfo is None:
                    checked_dt = checked_dt.replace(tzinfo=datetime.timezone.utc)
            except Exception as exc:
                raise ValueError("Access pre-flight timestamp is missing or malformed; run a fresh access check.") from exc
            age_secs = (datetime.datetime.now(datetime.timezone.utc) - checked_dt).total_seconds()
            if age_secs > ACCESS_CHECK_MAX_AGE_SECONDS or age_secs < -60:
                raise ValueError(
                    "Access pre-flight evidence has expired or is invalid (> 7 days old); run a fresh access check first."
                )
            if last_check.get("checked_url") != next_url:
                raise ValueError(
                    "Current source_url does not match last_access_check URL; run a fresh access pre-flight on this URL first."
                )
            if not last_check.get("technical_accessible") or not last_check.get("official_domain_valid"):
                raise ValueError(
                    "Access pre-flight did not verify technical accessibility and valid official domain."
                )
            if not last_check.get("robots_allowed"):
                raise ValueError(
                    "Cannot switch to automated collection while robots.txt blocks or failed verification."
                )
            if not last_check.get("content_type_supported"):
                raise ValueError(
                    "Cannot switch to automated collection because fetched content type is unsupported."
                )
            rec_method = str(last_check.get("recommended_collection_method") or "").lower()
            if rec_method and rec_method != next_method:
                raise ValueError(
                    f"Access pre-flight recommended '{rec_method}', not '{next_method}'."
                )
            if (
                current_policy.get("verification_state") != AccessVerificationState.APPROVED_FOR_COLLECTION.value
                or current_policy.get("crawl_allowed") is not True
            ):
                raise ValueError(
                    "Automated collection_method requires administrator authorization (verification_state='approved_for_collection' and crawl_allowed=True)."
                )

    next_assoc_ids = clean_existing.get("associated_scheme_ids") or []
    if "associated_scheme_ids" in patch_dict:
        next_assoc_ids = [str(s).strip() for s in (patch_dict["associated_scheme_ids"] or []) if isinstance(s, str) and s.strip()]

    next_enabled = patch_dict.get("enabled", clean_existing.get("enabled", False))
    next_status = patch_dict.get("source_status", clean_existing.get("source_status", SourceRegistryStatus.PENDING_ACCESS_CHECK.value))

    if current_policy.get("verification_state") in {
        AccessVerificationState.MANUAL_ONLY.value,
        AccessVerificationState.DISALLOWED_BY_ROBOTS.value,
        AccessVerificationState.RESTRICTED_AGREEMENT_REQUIRED.value,
        AccessVerificationState.PENDING_ACCESS_CHECK.value,
    } or not current_policy.get("crawl_allowed", False):
        if patch_dict.get("enabled") is True:
            raise ValueError(
                "Cannot enable automated collection unless crawl_allowed=True and verification_state='approved_for_collection'."
            )
        next_enabled = False

    if next_enabled and next_method == CollectionMethod.MANUAL_ONLY.value:
        if patch_dict.get("enabled") is True:
            raise ValueError("Cannot enable automated collection while collection_method is 'manual_only'.")
        next_enabled = False

    updated_candidate = {
        **clean_existing,
        "source_url": next_url,
        "collection_method": next_method,
        "associated_scheme_ids": next_assoc_ids,
        "access_policy": current_policy,
        "enabled": bool(next_enabled),
        "source_status": next_status,
        "updated_at": utc_now_iso(),
    }
    validated = SourceRegistryEntry(**updated_candidate)
    updates_to_persist = {
        "source_url": validated.source_url,
        "collection_method": validated.collection_method.value,
        "associated_scheme_ids": list(validated.associated_scheme_ids),
        "access_policy": validated.access_policy.model_dump(mode="json"),
        "enabled": validated.enabled,
        "source_status": validated.source_status.value,
        "updated_at": validated.updated_at,
    }
    if "access_check_metadata" in patch_dict and isinstance(patch_dict["access_check_metadata"], dict):
        updates_to_persist["access_check_metadata"] = _scrub_audit_payload(patch_dict["access_check_metadata"])

    audit_entry = _build_audit_entry(
        action="source_access_policy_updated",
        target_type="source_registry",
        target_id=source_id,
        actor_type=actor_type,
        change_summary={
            "reviewed_by": reviewer_id,
            "previous": previous_snapshot,
            "updated": {
                "verification_state": validated.access_policy.verification_state.value,
                "crawl_allowed": validated.access_policy.crawl_allowed,
                "collection_method": validated.collection_method.value,
                "source_url": validated.source_url,
                "enabled": validated.enabled,
                "source_status": validated.source_status.value,
            },
        },
    )

    tx_client = _supports_mongo_transactions(registry_col, resolved_audit_col)
    if tx_client is not None:
        try:
            with tx_client.start_session() as session:
                with session.start_transaction():
                    registry_col.update_one(
                        {"source_id": source_id},
                        {"$set": updates_to_persist},
                        upsert=False,
                        session=session,
                    )
                    resolved_audit_col.insert_one(audit_entry, session=session)
            return sanitize_mongo_doc({**clean_existing, **updates_to_persist})
        except Exception as exc:
            raise AuditPersistenceError(
                f"Atomic access-policy update and audit persistence failed for '{source_id}'."
            ) from exc

    # Compensating rollback path for JSON fallback, standalone MongoDB, and isolated test doubles
    registry_col.update_one({"source_id": source_id}, {"$set": updates_to_persist}, upsert=False)
    try:
        resolved_audit_col.insert_one(audit_entry)
    except Exception as audit_exc:
        try:
            registry_col.update_one({"source_id": source_id}, {"$set": previous_snapshot}, upsert=False)
        except Exception as rb_exc:
            raise AuditPersistenceError(
                f"Audit log persistence failed and rollback failed for '{source_id}'."
            ) from rb_exc
        raise AuditPersistenceError(
            f"Audit log persistence failed; access-policy update for '{source_id}' was rolled back."
        ) from audit_exc

    return sanitize_mongo_doc({**clean_existing, **updates_to_persist})


def _classify_source_maturity(doc: Dict[str, Any]) -> str:
    policy = doc.get("access_policy") or {}
    if policy.get("verification_state") == AccessVerificationState.APPROVED_FOR_COLLECTION.value:
        return "known_official"
    if _is_official_domain_pattern(doc.get("official_domain", "")) and doc.get("discovery_origin") in {
        DiscoveryOrigin.CATALOG_SEED.value,
        DiscoveryOrigin.FREE_BENEFITS_SEED.value,
        DiscoveryOrigin.PROJECT_VERIFIED_PORTAL.value,
    }:
        return "known_official"
    return "candidate"


def build_coverage_summary(col=None) -> SourceRegistrySummary:
    """
    Build nationwide coverage summary across Central + all 28 States + all 8 UTs (36 sub-national).
    Unrepresented jurisdictions are explicitly labeled 'needs_discovery' (never masked with fake URLs).
    """
    docs = list_sources(col=col)
    buckets: Dict[str, List[Dict[str, Any]]] = {}
    for d in docs:
        code = str((d.get("jurisdiction") or {}).get("code") or "IN")
        buckets.setdefault(code, []).append(d)

    all_canonical = [CENTRAL_JURISDICTION, *ALL_JURISDICTIONS]
    coverage_items: List[JurisdictionCoverageItem] = []

    known_total = 0
    candidate_total = 0
    subnational_with_sources = 0
    subnational_needing_discovery = 0

    for j in all_canonical:
        code = j["code"]
        lvl = JurisdictionLevel(j["level"])
        items = buckets.get(code, [])
        known_cnt = sum(1 for item in items if _classify_source_maturity(item) == "known_official")
        cand_cnt = len(items) - known_cnt
        known_total += known_cnt
        candidate_total += cand_cnt

        if not items:
            cov_status = CoverageClassification.NEEDS_DISCOVERY
        elif known_cnt > 0:
            cov_status = CoverageClassification.KNOWN_OFFICIAL_SOURCE
        else:
            cov_status = CoverageClassification.CANDIDATE_NEEDS_VERIFICATION

        if lvl in (JurisdictionLevel.STATE, JurisdictionLevel.UT):
            if items:
                subnational_with_sources += 1
            else:
                subnational_needing_discovery += 1

        coverage_items.append(
            JurisdictionCoverageItem(
                code=code,
                name=j["name"],
                level=lvl,
                total_sources=len(items),
                known_official_sources=known_cnt,
                candidate_sources=cand_cnt,
                coverage_status=cov_status,
            )
        )

    pending_cnt = sum(
        1
        for d in docs
        if (d.get("access_policy") or {}).get("verification_state") == AccessVerificationState.PENDING_ACCESS_CHECK.value
    )
    manual_cnt = sum(
        1
        for d in docs
        if d.get("collection_method") == CollectionMethod.MANUAL_ONLY.value
        or (d.get("access_policy") or {}).get("verification_state") == AccessVerificationState.MANUAL_ONLY.value
    )

    return SourceRegistrySummary(
        total_sources=len(docs),
        enabled_sources=sum(1 for d in docs if bool(d.get("enabled", False))),
        pending_access_check=pending_cnt,
        manual_only_sources=manual_cnt,
        known_official_sources=known_total,
        candidate_sources=candidate_total,
        central_sources=len(buckets.get(CENTRAL_JURISDICTION["code"], [])),
        subnational_jurisdictions_total=len(ALL_JURISDICTIONS),
        states_total=sum(1 for j in ALL_JURISDICTIONS if j["level"] == "state"),
        uts_total=sum(1 for j in ALL_JURISDICTIONS if j["level"] == "ut"),
        jurisdictions_with_sources=subnational_with_sources,
        jurisdictions_needing_discovery=subnational_needing_discovery,
        coverage=coverage_items,
    )


def _add_seconds_iso(base_iso: str, seconds: int) -> str:
    dt = datetime.datetime.fromisoformat(base_iso)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return (dt + datetime.timedelta(seconds=seconds)).isoformat()


def list_due_approved_sources(
    *,
    limit: int = 20,
    now_iso: Optional[str] = None,
    col=None,
) -> List[Dict[str, Any]]:
    """Return only enabled, explicitly approved, non-manual_only sources due for collection."""
    registry_col = col if col is not None else get_source_registry_collection()
    now_str = now_iso or utc_now_iso()
    due: List[Dict[str, Any]] = []

    for raw_doc in registry_col.find({}):
        doc = sanitize_mongo_doc(raw_doc)
        policy = doc.get("access_policy") or {}
        if doc.get("enabled") is not True:
            continue
        if policy.get("crawl_allowed") is not True:
            continue
        if policy.get("verification_state") != AccessVerificationState.APPROVED_FOR_COLLECTION.value:
            continue
        if doc.get("collection_method") == CollectionMethod.MANUAL_ONLY.value:
            continue
        if doc.get("source_status") in {
            SourceRegistryStatus.BLOCKED.value,
            SourceRegistryStatus.DEPRECATED.value,
        }:
            continue
        backoff_until = doc.get("backoff_until")
        if backoff_until and str(backoff_until) > now_str:
            continue
        next_check_at = doc.get("next_check_at")
        if next_check_at and str(next_check_at) > now_str:
            continue
        due.append(doc)

    due.sort(key=lambda d: (d.get("next_check_at") is not None, str(d.get("next_check_at") or ""), d.get("source_id", "")))
    return due[:max(0, limit)]


def record_collection_outcome(
    source_id: str,
    *,
    http_status: Optional[int],
    collection_status: str,
    fetched_at: Optional[str] = None,
    etag: Optional[str] = None,
    last_modified: Optional[str] = None,
    content_hash: Optional[str] = None,
    content_changed: bool = False,
    error_message: Optional[str] = None,
    retry_after_seconds: Optional[int] = None,
    mark_manual_only: bool = False,
    col=None,
    audit_col=None,
) -> Optional[Dict[str, Any]]:
    """Persist collection outcome metadata safely without ever modifying approved schemes or auto-approving."""
    registry_col = col if col is not None else get_source_registry_collection()
    resolved_audit_col = audit_col if audit_col is not None else get_audit_logs_collection()
    existing = registry_col.find_one({"source_id": source_id})
    if not existing:
        return None

    clean_existing = sanitize_mongo_doc(existing)
    now_str = fetched_at or utc_now_iso()
    freq_hours = int(clean_existing.get("checking_frequency_hours") or 168)
    next_check = _add_seconds_iso(now_str, freq_hours * 3600)

    updates: Dict[str, Any] = {
        "last_checked_at": now_str,
        "last_http_status": http_status,
        "last_collection_status": collection_status,
        "next_check_at": next_check,
        "updated_at": now_str,
    }

    is_success = collection_status in {"collected", "deduplicated", "not_modified"}
    if is_success:
        updates["consecutive_failures"] = 0
        updates["backoff_until"] = None
        updates["last_error"] = None
        updates["source_status"] = SourceRegistryStatus.ACTIVE.value
        if collection_status in {"collected", "deduplicated"}:
            updates["last_successful_fetch_at"] = now_str
        if etag is not None:
            updates["etag"] = etag
        if last_modified is not None:
            updates["last_modified"] = last_modified
        if content_hash is not None:
            updates["last_content_hash"] = content_hash
        if content_changed:
            updates["last_content_change_at"] = now_str
    elif mark_manual_only:
        next_failures = int(clean_existing.get("consecutive_failures") or 0) + 1
        updates["error_count"] = int(clean_existing.get("error_count") or 0) + 1
        updates["consecutive_failures"] = next_failures
        updates["last_error"] = error_message or f"Restricted status HTTP {http_status}"
        updates["enabled"] = False
        updates["collection_method"] = CollectionMethod.MANUAL_ONLY.value
        updates["source_status"] = SourceRegistryStatus.BLOCKED.value
        policy = dict(clean_existing.get("access_policy") or {})
        policy["crawl_allowed"] = False
        policy["verification_state"] = AccessVerificationState.MANUAL_ONLY.value
        updates["access_policy"] = policy
    else:
        next_failures = int(clean_existing.get("consecutive_failures") or 0) + 1
        updates["error_count"] = int(clean_existing.get("error_count") or 0) + 1
        updates["consecutive_failures"] = next_failures
        updates["last_error"] = error_message or f"Collection outcome: {collection_status}"
        updates["source_status"] = SourceRegistryStatus.DEGRADED.value
        if retry_after_seconds is not None and retry_after_seconds > 0:
            bounded_delay = min(int(retry_after_seconds), 3600)
        else:
            bounded_delay = min(60 * (2 ** min(next_failures, 6)), 3600)
        updates["backoff_until"] = _add_seconds_iso(now_str, bounded_delay)
        updates["next_check_at"] = updates["backoff_until"]

    registry_col.update_one({"source_id": source_id}, {"$set": updates}, upsert=False)

    if mark_manual_only:
        try:
            record_audit_event(
                action="source_marked_manual_only",
                target_type="source_registry",
                target_id=source_id,
                actor_type="collector_worker",
                change_summary={
                    "http_status": http_status,
                    "collection_status": collection_status,
                    "reason": updates.get("last_error"),
                },
                audit_col=resolved_audit_col,
            )
        except Exception:
            pass

    return sanitize_mongo_doc({**clean_existing, **updates})
