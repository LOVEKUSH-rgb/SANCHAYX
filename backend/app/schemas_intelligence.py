"""Pydantic schemas for Stage 2A Government Source Registry and audit foundation."""

from enum import Enum
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator


class JurisdictionLevel(str, Enum):
    CENTRAL = "central"
    STATE = "state"
    UT = "ut"


class SourceType(str, Enum):
    PORTAL = "portal"
    SCHEME_PAGE = "scheme_page"
    NOTIFICATION_INDEX = "notification_index"
    PDF_GUIDELINE = "pdf_guideline"
    PUBLIC_API = "public_api"
    RSS_FEED = "rss_feed"


class CollectionMethod(str, Enum):
    OFFICIAL_API = "official_api"
    RSS = "rss"
    HTTP_HTML = "http_html"
    HTTP_PDF = "http_pdf"
    MANUAL_ONLY = "manual_only"


class AccessVerificationState(str, Enum):
    PENDING_ACCESS_CHECK = "pending_access_check"
    APPROVED_FOR_COLLECTION = "approved_for_collection"
    MANUAL_ONLY = "manual_only"
    RESTRICTED_AGREEMENT_REQUIRED = "restricted_agreement_required"
    DISALLOWED_BY_ROBOTS = "disallowed_by_robots"


class DiscoveryOrigin(str, Enum):
    CATALOG_SEED = "catalog_seed"
    FREE_BENEFITS_SEED = "free_benefits_seed"
    PROJECT_VERIFIED_PORTAL = "project_verified_portal"
    ADMIN_REGISTERED = "admin_registered"


class SourceRegistryStatus(str, Enum):
    ACTIVE = "active"
    DEGRADED = "degraded"
    BLOCKED = "blocked"
    DEPRECATED = "deprecated"
    PENDING_ACCESS_CHECK = "pending_access_check"


class ReliabilityLevel(str, Enum):
    AUTHORITATIVE_GAZETTE = "authoritative_gazette"
    PRIMARY_MINISTRY = "primary_ministry"
    STATE_PORTAL = "state_portal"
    OFFICIAL_AGGREGATOR = "official_aggregator"


class CoverageClassification(str, Enum):
    KNOWN_OFFICIAL_SOURCE = "known_official_source"
    CANDIDATE_NEEDS_VERIFICATION = "candidate_needs_verification"
    NEEDS_DISCOVERY = "needs_discovery"


class SourceJurisdiction(BaseModel):
    model_config = ConfigDict(extra="ignore")

    level: JurisdictionLevel = JurisdictionLevel.CENTRAL
    code: str = Field(..., min_length=2, max_length=16)
    name: str = Field(..., min_length=2, max_length=100)


class SourceAccessPolicy(BaseModel):
    model_config = ConfigDict(extra="ignore")

    verification_state: AccessVerificationState = AccessVerificationState.PENDING_ACCESS_CHECK
    robots_checked_at: Optional[str] = None
    crawl_allowed: bool = False
    min_delay_seconds: int = Field(default=5, ge=5, le=3600)
    requires_agreement: bool = False
    notes: Optional[str] = None


class SourceCollectionMetadata(BaseModel):
    model_config = ConfigDict(extra="ignore")

    checking_frequency_hours: int = Field(default=168, ge=1, le=8760)
    last_checked_at: Optional[str] = None
    next_check_at: Optional[str] = None
    backoff_until: Optional[str] = None
    last_successful_fetch_at: Optional[str] = None
    last_content_change_at: Optional[str] = None
    last_content_hash: Optional[str] = None
    etag: Optional[str] = None
    last_modified: Optional[str] = None
    last_http_status: Optional[int] = None
    last_collection_status: Optional[str] = None
    error_count: int = Field(default=0, ge=0)
    consecutive_failures: int = Field(default=0, ge=0)
    last_error: Optional[str] = None


class SourceRegistryEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source_id: str = Field(..., min_length=3, max_length=120)
    source_name: str = Field(..., min_length=2, max_length=240)
    jurisdiction: SourceJurisdiction
    ministry: Optional[str] = None
    department: Optional[str] = None
    official_domain: str = Field(..., min_length=3, max_length=255)
    source_url: str = Field(..., min_length=8, max_length=1000)
    source_type: SourceType = SourceType.SCHEME_PAGE
    collection_method: CollectionMethod = CollectionMethod.MANUAL_ONLY
    associated_scheme_ids: List[str] = Field(default_factory=list)
    checking_frequency_hours: int = Field(default=168, ge=1, le=8760)
    access_policy: SourceAccessPolicy = Field(default_factory=SourceAccessPolicy)
    discovery_origin: DiscoveryOrigin = DiscoveryOrigin.CATALOG_SEED

    last_checked_at: Optional[str] = None
    next_check_at: Optional[str] = None
    backoff_until: Optional[str] = None
    last_successful_fetch_at: Optional[str] = None
    last_content_change_at: Optional[str] = None
    last_content_hash: Optional[str] = None
    etag: Optional[str] = None
    last_modified: Optional[str] = None
    last_http_status: Optional[int] = None
    last_collection_status: Optional[str] = None

    source_status: SourceRegistryStatus = SourceRegistryStatus.PENDING_ACCESS_CHECK
    reliability_level: ReliabilityLevel = ReliabilityLevel.PRIMARY_MINISTRY
    enabled: bool = False
    error_count: int = Field(default=0, ge=0)
    consecutive_failures: int = Field(default=0, ge=0)
    last_error: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    @model_validator(mode="after")
    def _enforce_safe_enablement(self) -> "SourceRegistryEntry":
        if self.enabled:
            if not self.access_policy.crawl_allowed:
                raise ValueError("Source cannot be enabled while access_policy.crawl_allowed is False.")
            if self.access_policy.verification_state != AccessVerificationState.APPROVED_FOR_COLLECTION:
                raise ValueError(
                    "Source cannot be enabled until access_policy.verification_state is approved_for_collection."
                )
        return self


class SourceRegistryCreateRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source_id: Optional[str] = None
    source_name: str = Field(..., min_length=2, max_length=240)
    jurisdiction_level: Optional[JurisdictionLevel] = None
    jurisdiction_name: Optional[str] = None
    ministry: Optional[str] = None
    department: Optional[str] = None
    official_domain: Optional[str] = None
    source_url: str = Field(..., min_length=8, max_length=1000)
    source_type: SourceType = SourceType.SCHEME_PAGE
    collection_method: CollectionMethod = CollectionMethod.MANUAL_ONLY
    associated_scheme_ids: List[str] = Field(default_factory=list)
    checking_frequency_hours: int = Field(default=168, ge=1, le=8760)
    access_policy: Optional[SourceAccessPolicy] = None
    reliability_level: ReliabilityLevel = ReliabilityLevel.PRIMARY_MINISTRY
    enabled: bool = False


class SourceAccessPolicyUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    verification_state: Optional[AccessVerificationState] = None
    robots_checked_at: Optional[str] = None
    crawl_allowed: Optional[bool] = None
    min_delay_seconds: Optional[int] = Field(default=None, ge=5, le=3600)
    requires_agreement: Optional[bool] = None
    notes: Optional[str] = None
    enabled: Optional[bool] = None
    source_status: Optional[SourceRegistryStatus] = None


class JurisdictionCoverageItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    code: str
    name: str
    level: JurisdictionLevel
    total_sources: int = 0
    known_official_sources: int = 0
    candidate_sources: int = 0
    coverage_status: CoverageClassification


class SourceRegistrySummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    total_sources: int
    enabled_sources: int
    pending_access_check: int
    manual_only_sources: int
    known_official_sources: int
    candidate_sources: int
    central_sources: int
    subnational_jurisdictions_total: int = 36
    states_total: int = 28
    uts_total: int = 8
    jurisdictions_with_sources: int
    jurisdictions_needing_discovery: int
    coverage: List[JurisdictionCoverageItem]


class AuditLogEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")

    audit_id: str
    action: Literal[
        "source_created",
        "source_access_policy_updated",
        "source_seeded",
        "source_disabled",
        "source_marked_manual_only",
        "source_collection_updated",
        "collector_run_completed",
    ]
    target_type: Literal["source_registry", "scheme", "candidate_update", "collector_run"] = "source_registry"
    target_id: str
    timestamp: str
    actor_type: Literal["admin_api", "system_seed", "automation_policy", "collector_worker"] = "admin_api"
    change_summary: Dict[str, Any] = Field(default_factory=dict)


class SourceSnapshot(BaseModel):
    model_config = ConfigDict(extra="ignore")

    snapshot_id: str
    source_id: str
    source_url: str
    final_url: str
    fetched_at: str
    http_status: int
    content_type: str
    content_length: int = Field(..., ge=0)
    etag: Optional[str] = None
    last_modified: Optional[str] = None
    sha256_hash: str = Field(..., min_length=64, max_length=64)
    storage_reference: Optional[str] = None
    content_excerpt: Optional[str] = None
    collection_status: Literal["collected", "deduplicated"] = "collected"
    created_at: str


class CollectorRun(BaseModel):
    model_config = ConfigDict(extra="ignore")

    run_id: str
    started_at: str
    finished_at: Optional[str] = None
    status: Literal["running", "completed", "completed_with_errors", "skipped_locked", "failed"] = "running"
    sources_attempted: int = Field(default=0, ge=0)
    sources_collected: int = Field(default=0, ge=0)
    sources_not_modified: int = Field(default=0, ge=0)
    sources_skipped: int = Field(default=0, ge=0)
    sources_failed: int = Field(default=0, ge=0)
    snapshots_created: int = Field(default=0, ge=0)
    snapshots_deduplicated: int = Field(default=0, ge=0)
    errors: List[str] = Field(default_factory=list)


class CollectorLock(BaseModel):
    model_config = ConfigDict(extra="ignore")

    lock_id: str
    owner_token: str
    acquired_at: str
    expires_at: str
    purpose: str = "collector_run"
