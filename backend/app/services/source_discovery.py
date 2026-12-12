"""Deterministic Government Source Registry discovery & seeding (Stage 2A)."""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from app.database import get_audit_logs_collection, get_source_registry_collection
from app.schemas_intelligence import (
    AccessVerificationState,
    CollectionMethod,
    DiscoveryOrigin,
    ReliabilityLevel,
    SourceRegistryStatus,
    SourceType,
)
from app.services.jurisdictions import ALL_JURISDICTIONS, CENTRAL_JURISDICTION, normalize_jurisdiction
from app.services.source_registry import (
    build_stable_source_id,
    normalize_and_validate_source_entry,
    normalize_source_jurisdiction,
    record_audit_event,
    validate_and_normalize_source_url,
)

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
DEFAULT_MASTER_SCHEMES_PATH = DATA_DIR / "master_schemes.json"
DEFAULT_FREE_BENEFITS_PATH = DATA_DIR / "free_benefits_master.json"
DEFAULT_LIC_INFO_PATH = DATA_DIR / "lic_information.json"
DEFAULT_SOURCE_REGISTRY_SEED_PATH = DATA_DIR / "source_registry_seed.json"

_AGGREGATOR_HOSTS = {"myscheme.gov.in", "www.myscheme.gov.in", "india.gov.in", "www.india.gov.in", "services.india.gov.in"}


def _infer_source_type(url: str) -> SourceType:
    low = url.lower()
    if low.endswith(".pdf"):
        return SourceType.PDF_GUIDELINE
    parsed = urlparse(url)
    path = (parsed.path or "").strip("/")
    if not path:
        return SourceType.PORTAL
    return SourceType.SCHEME_PAGE


def _infer_reliability(level: str, host: str) -> ReliabilityLevel:
    low_host = host.lower().rstrip(".")
    if low_host in _AGGREGATOR_HOSTS:
        return ReliabilityLevel.OFFICIAL_AGGREGATOR
    if level in ("state", "ut"):
        return ReliabilityLevel.STATE_PORTAL
    return ReliabilityLevel.PRIMARY_MINISTRY


def build_seed_manifest_from_project_data(
    *,
    schemes_path: Path = DEFAULT_MASTER_SCHEMES_PATH,
    free_benefits_path: Path = DEFAULT_FREE_BENEFITS_PATH,
    lic_info_path: Path = DEFAULT_LIC_INFO_PATH,
) -> Dict[str, Any]:
    """
    Deterministically compile official sources ONLY from existing project datasets:
    1. master_schemes.json (verification.official_url)
    2. free_benefits_master.json (official_source and distinct verified application_url)
    3. lic_information.json (verified official LIC URLs)
    Zero URLs, APIs, or RSS feeds are invented; all entries remain pending_access_check & disabled.
    """
    entries_by_id: Dict[str, Dict[str, Any]] = {}

    def _upsert_candidate(
        *,
        source_url: str,
        source_name: str,
        jurisdiction_name: Optional[str],
        jurisdiction_level: Optional[str],
        ministry: Optional[str],
        department: Optional[str],
        associated_id: str,
        origin: DiscoveryOrigin,
    ) -> None:
        norm_url, host = validate_and_normalize_source_url(source_url)
        jur = normalize_source_jurisdiction(
            jurisdiction_name=jurisdiction_name,
            jurisdiction_level=jurisdiction_level,
        )
        source_id = build_stable_source_id(jur.code, host, norm_url)

        if source_id in entries_by_id:
            existing = entries_by_id[source_id]
            if associated_id and associated_id not in existing["associated_scheme_ids"]:
                existing["associated_scheme_ids"].append(associated_id)
                existing["associated_scheme_ids"].sort()
            return

        notes = (
            f"Extracted from existing project data ({origin.value}); "
            "robots.txt, rate limits, and automated access terms require verification before enabling collection."
        )
        raw_entry = {
            "source_id": source_id,
            "source_name": source_name.strip() or host,
            "jurisdiction": jur.model_dump(mode="json"),
            "ministry": ministry,
            "department": department,
            "official_domain": host,
            "source_url": norm_url,
            "source_type": _infer_source_type(norm_url).value,
            "collection_method": CollectionMethod.MANUAL_ONLY.value,
            "associated_scheme_ids": [associated_id] if associated_id else [],
            "checking_frequency_hours": 168,
            "access_policy": {
                "verification_state": AccessVerificationState.PENDING_ACCESS_CHECK.value,
                "robots_checked_at": None,
                "crawl_allowed": False,
                "min_delay_seconds": 5,
                "requires_agreement": False,
                "notes": notes,
            },
            "discovery_origin": origin.value,
            "source_status": SourceRegistryStatus.PENDING_ACCESS_CHECK.value,
            "reliability_level": _infer_reliability(jur.level.value, host).value,
            "enabled": False,
        }
        validated = normalize_and_validate_source_entry(raw_entry, default_origin=origin)
        entries_by_id[source_id] = validated.model_dump(mode="json")

    if schemes_path.exists():
        schemes = json.loads(schemes_path.read_text(encoding="utf-8"))
        for s in schemes:
            ver = s.get("verification") if isinstance(s.get("verification"), dict) else {}
            own = s.get("ownership") if isinstance(s.get("ownership"), dict) else {}
            url = (ver.get("official_url") or s.get("official_url") or "").strip()
            if not url:
                continue
            name_obj = s.get("name")
            name_en = name_obj.get("en", "") if isinstance(name_obj, dict) else str(name_obj or "")
            authority = ver.get("source_authority") or own.get("ministry") or own.get("authority") or "Government of India"
            _upsert_candidate(
                source_url=url,
                source_name=f"{authority} — {name_en or s['scheme_id']}",
                jurisdiction_name=own.get("state") or CENTRAL_JURISDICTION["name"],
                jurisdiction_level=own.get("level") or "central",
                ministry=own.get("ministry") or authority,
                department=own.get("department"),
                associated_id=s["scheme_id"],
                origin=DiscoveryOrigin.CATALOG_SEED,
            )

    if free_benefits_path.exists():
        benefits = json.loads(free_benefits_path.read_text(encoding="utf-8"))
        for b in benefits:
            lvl = b.get("level") or "central"
            st = b.get("state") or CENTRAL_JURISDICTION["name"]
            if normalize_jurisdiction(st) == "All India":
                lvl = "central"
                st = CENTRAL_JURISDICTION["name"]
            src_url = (b.get("official_source") or "").strip()
            if src_url:
                _upsert_candidate(
                    source_url=src_url,
                    source_name=f"Official Source — {b.get('name', b['benefit_id'])}",
                    jurisdiction_name=st,
                    jurisdiction_level=lvl,
                    ministry=None,
                    department=None,
                    associated_id=b["benefit_id"],
                    origin=DiscoveryOrigin.FREE_BENEFITS_SEED,
                )
            app_url = (b.get("application_url") or "").strip()
            if app_url and app_url != src_url:
                _upsert_candidate(
                    source_url=app_url,
                    source_name=f"Application Portal — {b.get('name', b['benefit_id'])}",
                    jurisdiction_name=st,
                    jurisdiction_level=lvl,
                    ministry=None,
                    department=None,
                    associated_id=b["benefit_id"],
                    origin=DiscoveryOrigin.FREE_BENEFITS_SEED,
                )

    if lic_info_path.exists():
        lic_info = json.loads(lic_info_path.read_text(encoding="utf-8"))
        org_name = lic_info.get("organization_name") or "Life Insurance Corporation of India"
        official_site = (lic_info.get("official_website") or "").strip()
        if official_site:
            _upsert_candidate(
                source_url=official_site,
                source_name=f"{org_name} — Official Portal",
                jurisdiction_name=CENTRAL_JURISDICTION["name"],
                jurisdiction_level="central",
                ministry="Ministry of Finance",
                department="Life Insurance Corporation of India",
                associated_id="LIC-CORP",
                origin=DiscoveryOrigin.PROJECT_VERIFIED_PORTAL,
            )

    sorted_sources = sorted(
        entries_by_id.values(),
        key=lambda item: (item["jurisdiction"]["code"], item["source_id"]),
    )

    covered_codes = {item["jurisdiction"]["code"] for item in sorted_sources}
    needs_discovery_jurisdictions = [
        {"code": j["code"], "name": j["name"], "level": j["level"], "coverage_status": "needs_discovery"}
        for j in ALL_JURISDICTIONS
        if j["code"] not in covered_codes
    ]

    return {
        "schema_version": "2A.1.0",
        "generated_from": [
            "backend/data/master_schemes.json",
            "backend/data/free_benefits_master.json",
            "backend/data/lic_information.json",
        ],
        "policy_note": (
            "All Stage 2A seeded sources start with enabled=false and "
            "access_policy.verification_state='pending_access_check'. "
            "No unverified URLs, APIs, RSS feeds, or scraping permissions are claimed."
        ),
        "total_sources": len(sorted_sources),
        "subnational_needs_discovery_count": len(needs_discovery_jurisdictions),
        "needs_discovery_jurisdictions": needs_discovery_jurisdictions,
        "sources": sorted_sources,
    }


def seed_source_registry_if_missing(
    *,
    seed_path: Path = DEFAULT_SOURCE_REGISTRY_SEED_PATH,
    col=None,
    audit_col=None,
    record_audit: bool = False,
) -> Dict[str, Any]:
    """
    Non-destructively seed source_registry using insert-if-missing ($setOnInsert).
    Existing source entries (including updated access policies or disabled toggles) are preserved.
    """
    registry_col = col if col is not None else get_source_registry_collection()
    if seed_path.exists():
        manifest = json.loads(seed_path.read_text(encoding="utf-8"))
        candidates = manifest.get("sources", [])
    else:
        manifest = build_seed_manifest_from_project_data()
        candidates = manifest["sources"]

    inserted = 0
    preserved_existing = 0
    seen_ids = set()

    for raw_entry in candidates:
        validated = normalize_and_validate_source_entry(
            raw_entry,
            default_origin=DiscoveryOrigin(raw_entry.get("discovery_origin") or DiscoveryOrigin.CATALOG_SEED.value),
        )
        sid = validated.source_id
        if sid in seen_ids:
            continue
        seen_ids.add(sid)

        existing = registry_col.find_one({"source_id": sid})
        if existing is not None:
            preserved_existing += 1
            continue

        entry_dict = validated.model_dump(mode="json")
        res = registry_col.update_one({"source_id": sid}, {"$setOnInsert": entry_dict}, upsert=True)
        if getattr(res, "upserted_id", None) is not None or existing is None:
            inserted += 1

    if record_audit and inserted > 0:
        record_audit_event(
            action="source_seeded",
            target_type="source_registry",
            target_id="stage2a_manifest",
            actor_type="system_seed",
            change_summary={"inserted": inserted, "preserved_existing": preserved_existing},
            audit_col=audit_col if audit_col is not None else get_audit_logs_collection(),
        )

    return {
        "total_manifest_sources": len(seen_ids),
        "inserted": inserted,
        "preserved_existing": preserved_existing,
    }
