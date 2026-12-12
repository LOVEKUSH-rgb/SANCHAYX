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
    last_access_check: Optional[Dict[str, Any]] = None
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
    collection_method: Optional[CollectionMethod] = None
    source_url: Optional[str] = None
    associated_scheme_ids: Optional[List[str]] = None
    access_check_metadata: Optional[Dict[str, Any]] = None


class SourceAccessCheckRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source_url_override: Optional[str] = None


class AccessCheckPreflightResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source_id: str
    checked_url: str
    final_url: Optional[str] = None
    checked_at: str
    technical_accessible: bool
    robots_allowed: bool
    robots_status_reason: str
    crawl_delay_seconds: float = Field(default=5.0, ge=5.0)
    content_type: Optional[str] = None
    content_type_supported: bool
    http_status: Optional[int] = None
    redirect_count: int = Field(default=0, ge=0)
    official_domain_valid: bool
    is_official_gov_domain: bool
    likely_js_spa_shell: bool = False
    empty_response: bool = False
    terms_review_required: Literal[True] = True
    administrator_approval_required: Literal[True] = True
    recommended_collection_method: Literal["manual_only", "http_html", "http_pdf"] = "manual_only"
    warnings: List[str] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)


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
        "snapshot_extracted",
        "snapshot_diff_completed",
        "candidate_update_generated",
        "intelligence_source_processed",
        "intelligence_batch_completed",
        "source_access_checked",
        "collector_run_reconciled",
        "intelligence_manual_run_requested",
        "candidate_evidence_validated",
        "candidate_more_evidence_requested",
        "candidate_rejected",
        "candidate_superseded",
        "candidate_acknowledged_portal",
        "candidate_approved",
        "catalog_updated_from_candidate",
    ]
    target_type: Literal[
        "source_registry",
        "scheme",
        "free_benefit",
        "candidate_update",
        "scheme_version",
        "collector_run",
        "snapshot",
        "extracted_document",
        "intelligence_run",
    ] = "source_registry"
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
    pipeline_mode: Literal["collection_only", "intelligence_pipeline"] = "collection_only"
    dry_run: bool = False
    started_at: str
    finished_at: Optional[str] = None
    status: Literal[
        "running",
        "completed",
        "completed_with_errors",
        "completed_dry_run",
        "skipped_locked",
        "lease_lost",
        "interrupted_stale_lock",
        "failed",
    ] = "running"
    reconciled_at: Optional[str] = None
    reconcile_reason: Optional[str] = None
    sources_attempted: int = Field(default=0, ge=0)
    sources_collected: int = Field(default=0, ge=0)
    sources_not_modified: int = Field(default=0, ge=0)
    sources_skipped: int = Field(default=0, ge=0)
    sources_failed: int = Field(default=0, ge=0)
    snapshots_created: int = Field(default=0, ge=0)
    snapshots_deduplicated: int = Field(default=0, ge=0)
    sources_extracted: int = Field(default=0, ge=0)
    extractions_failed: int = Field(default=0, ge=0)
    scanned_pdfs_flagged: int = Field(default=0, ge=0)
    sources_changed: int = Field(default=0, ge=0)
    sources_unchanged: int = Field(default=0, ge=0)
    baselines_established: int = Field(default=0, ge=0)
    candidates_created: int = Field(default=0, ge=0)
    candidates_deduplicated: int = Field(default=0, ge=0)
    source_outcomes: List[Dict[str, Any]] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)


class SourceProcessingOutcome(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source_id: str
    dry_run: bool = False
    collection_status: Literal[
        "collected",
        "deduplicated",
        "not_modified",
        "skipped_robots",
        "skipped_source_locked",
        "skipped_dry_run",
        "blocked_forbidden",
        "unavailable",
        "rate_limited",
        "failed",
        "lease_lost",
        "not_run",
    ]
    snapshot_status: Literal["created", "reused_existing", "none"] = "none"
    extraction_status: Literal[
        "extracted",
        "reused_existing",
        "scanned_pdf_no_text",
        "empty_document",
        "unsupported_format",
        "extraction_failed",
        "skipped_dry_run",
        "not_run",
    ] = "not_run"
    change_detection_status: Literal[
        "meaningful_change_detected",
        "no_meaningful_change",
        "baseline_recorded",
        "skipped_non_extractable",
        "skipped_dry_run",
        "not_run",
    ] = "not_run"
    candidate_generation_status: Literal[
        "candidates_created",
        "deduplicated_only",
        "no_candidates_needed",
        "skipped_dry_run",
        "failed",
        "not_run",
    ] = "not_run"
    human_review_status: Literal["pending_review", "not_applicable"] = "not_applicable"
    current_snapshot_id: Optional[str] = None
    previous_snapshot_id: Optional[str] = None
    extraction_id: Optional[str] = None
    comparison_pair_key: Optional[str] = None
    candidates_created: int = Field(default=0, ge=0)
    candidates_deduplicated: int = Field(default=0, ge=0)
    skipped_stages: List[str] = Field(default_factory=list)
    error_message: Optional[str] = None


class CollectorLock(BaseModel):
    model_config = ConfigDict(extra="ignore")

    lock_id: str
    owner_token: str
    acquired_at: str
    expires_at: str
    purpose: str = "collector_run"


class DocumentPipelineStage(str, Enum):
    COLLECTED = "collected"
    EXTRACTED = "extracted"
    CHANGE_DETECTED = "change_detected"
    CANDIDATE_GENERATED = "candidate_generated"
    EVIDENCE_VALIDATED = "evidence_validated"
    APPROVED = "approved"
    PUBLISHED = "published"


class ExtractionStatus(str, Enum):
    EXTRACTED = "extracted"
    SCANNED_PDF_NO_TEXT = "scanned_pdf_no_text"
    EMPTY_DOCUMENT = "empty_document"
    UNSUPPORTED_FORMAT = "unsupported_format"
    EXTRACTION_FAILED = "extraction_failed"


class CandidateChangeType(str, Enum):
    SCHEME_NAME_DESCRIPTION = "scheme_name_description"
    BENEFIT_AMOUNT = "benefit_amount"
    ELIGIBILITY_AGE = "eligibility_age"
    ELIGIBILITY_INCOME = "eligibility_income"
    ELIGIBILITY_CRITERIA = "eligibility_criteria"
    REQUIRED_DOCUMENTS = "required_documents"
    APPLICATION_URL = "application_url"
    APPLICATION_PROCEDURE = "application_procedure"
    DEADLINE_DATE = "deadline_date"
    LIFECYCLE_STATUS = "lifecycle_status"
    PORTAL_CONTENT_CHANGE = "portal_content_change"


class CandidateRiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ExtractedSection(BaseModel):
    model_config = ConfigDict(extra="ignore")

    section_id: str
    heading: Optional[str] = None
    page_number: Optional[int] = Field(default=None, ge=1)
    text: str
    char_count: int = Field(..., ge=0)
    truncated: bool = False


class ExtractedDocument(BaseModel):
    model_config = ConfigDict(extra="ignore")

    extraction_id: str
    snapshot_id: str
    source_id: str
    source_url: str
    final_url: str
    fetched_at: str
    content_type: str
    sha256_hash: str = Field(..., min_length=64, max_length=64)
    extractor_name: str
    extractor_version: str
    extraction_status: ExtractionStatus
    pipeline_stage: Literal["extracted"] = "extracted"
    needs_ocr_review: bool = False
    detected_scripts: List[str] = Field(default_factory=list)
    title: Optional[str] = None
    page_count: Optional[int] = Field(default=None, ge=0)
    extracted_char_count: int = Field(default=0, ge=0)
    normalized_text: str = ""
    normalized_text_hash: str = Field(..., min_length=64, max_length=64)
    text_truncated: bool = False
    sections_truncated: bool = False
    signals_truncated: bool = False
    truncated_signal_categories: List[str] = Field(default_factory=list)
    truncation_reason: Optional[str] = None
    sections: List[ExtractedSection] = Field(default_factory=list)
    discovered_urls: List[str] = Field(default_factory=list)
    discovered_links: List[Dict[str, Any]] = Field(default_factory=list)
    extracted_signals: Dict[str, Any] = Field(default_factory=dict)
    normalized_summary: Dict[str, Any] = Field(default_factory=dict)
    extraction_quality_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    extraction_warnings: List[str] = Field(default_factory=list)
    error_message: Optional[str] = None
    last_observed_at: Optional[str] = None
    intelligence_processing_status: Literal["pending", "completed", "failed"] = "pending"
    intelligence_completed_at: Optional[str] = None
    intelligence_previous_snapshot_id: Optional[str] = None
    intelligence_completed_pairs: List[str] = Field(default_factory=list)
    intelligence_error: Optional[str] = None
    created_at: str


class EvidenceSpan(BaseModel):
    model_config = ConfigDict(extra="ignore")

    snapshot_id: str
    source_id: str
    source_url: str
    final_url: str
    fetched_at: str
    sha256_hash: str = Field(..., min_length=64, max_length=64)
    extraction_id: str
    page_number: Optional[int] = Field(default=None, ge=1)
    section_heading: Optional[str] = None
    excerpt: str
    previous_excerpt: Optional[str] = None
    excerpt_truncated: bool = False
    matched_pattern: Optional[str] = None


class SnapshotDiffSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source_id: str
    previous_snapshot_id: Optional[str] = None
    current_snapshot_id: str
    pipeline_stage: Literal["extracted", "change_detected"] = "extracted"
    has_meaningful_change: bool = False
    change_reason: str
    detected_changes: List[Dict[str, Any]] = Field(default_factory=list)


class CandidateUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    candidate_id: str
    candidate_key: str = Field(..., min_length=64, max_length=64)
    equivalence_key: str = Field(..., min_length=64, max_length=64)
    source_id: str
    source_url: str
    final_url: str
    fetched_at: str
    previous_snapshot_id: Optional[str] = None
    current_snapshot_id: str
    current_content_hash: str = Field(..., min_length=64, max_length=64)
    extraction_id: str
    target_entity_type: Literal["scheme", "free_benefit", "portal_source"]
    scheme_id: Optional[str] = None
    jurisdiction: SourceJurisdiction
    reliability_level: ReliabilityLevel
    change_type: CandidateChangeType
    field_path: str
    previous_document_value: Any = None
    current_document_value: Any = None
    approved_record_value: Any = None
    evidence_spans: List[EvidenceSpan] = Field(..., min_length=1)
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    uncertainty_reasons: List[str] = Field(default_factory=list)
    risk_level: CandidateRiskLevel
    requires_human_review: Literal[True] = True
    pipeline_stage: Literal[
        "candidate_generated",
        "evidence_validated",
        "approved",
        "rejected",
        "superseded",
        "published",
    ] = "candidate_generated"
    approval_status: Literal["pending_review", "approved", "rejected", "superseded"] = "pending_review"
    review_substatus: Literal["awaiting_review", "needs_more_evidence"] = "awaiting_review"
    application_status: Literal[
        "not_applicable",
        "applying",
        "applied",
        "acknowledged_no_catalog_change",
        "application_failed_requires_recovery",
    ] = "not_applicable"
    review_version: int = Field(default=0, ge=0)
    apply_tx_id: Optional[str] = None
    evidence_validation: Optional[Dict[str, Any]] = None
    reviewed_by: Optional[str] = None
    reviewer_auth_method: Optional[str] = None
    operator_label: Optional[str] = None
    reviewed_at: Optional[str] = None
    review_notes: Optional[str] = None
    requested_evidence_hint: Optional[str] = None
    applied_value: Any = None
    applied_version_id: Optional[str] = None
    superseded_by_candidate_id: Optional[str] = None
    created_at: str

    @model_validator(mode="after")
    def _enforce_approval_application_invariant(self) -> "CandidateUpdate":
        if self.approval_status == "approved" and self.application_status in {
            "applying",
            "application_failed_requires_recovery",
        }:
            raise ValueError(
                f"Candidate cannot have approval_status='approved' while application_status='{self.application_status}'."
            )
        return self


class ReviewerContext(BaseModel):
    model_config = ConfigDict(extra="ignore")

    reviewer_id: str
    auth_method: Literal["shared_admin_api_key"] = "shared_admin_api_key"
    operator_label: Optional[str] = None


class EvidenceValidationResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    candidate_id: str
    technical_provenance_valid: bool
    catalog_mutation_allowed: bool
    blocking_issues: List[str] = Field(default_factory=list)
    review_warnings: List[str] = Field(default_factory=list)
    snapshot_verified: bool = False
    sha256_verified: bool = False
    extraction_verified: bool = False
    evidence_span_complete: bool = False
    target_exists: bool = False
    field_value_valid: bool = False
    stale_detected: bool = False
    newer_snapshot_conflict: bool = False
    live_catalog_value: Any = None
    proposed_catalog_value: Any = None
    provenance_summary_note: str = (
        "Technical provenance validation checks source/snapshot integrity only; "
        "it does not certify substantive policy accuracy."
    )
    validated_at: str


class SchemeVersion(BaseModel):
    model_config = ConfigDict(extra="ignore")

    version_id: str
    candidate_id: str
    target_entity_type: Literal["scheme", "free_benefit"]
    scheme_id: str
    version_number: int = Field(..., ge=1)
    changed_field_path: str
    previous_value: Any = None
    new_value: Any = None
    previous_record_snapshot: Dict[str, Any]
    updated_record_snapshot: Dict[str, Any]
    source_id: str
    snapshot_id: str
    extraction_id: str
    evidence_spans: List[EvidenceSpan] = Field(..., min_length=1)
    reviewed_by: str
    reviewer_auth_method: str = "shared_admin_api_key"
    operator_label: Optional[str] = None
    review_notes: str
    apply_tx_id: Optional[str] = None
    created_at: str


class CandidateApproveRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    substantive_review_confirmed: bool = False
    review_notes: str = Field(..., min_length=5, max_length=2000)
    approved_value: Any = None
    expected_catalog_value_supplied: bool = False
    expected_catalog_value: Any = None
    expected_review_version: Optional[int] = Field(default=None, ge=0)
    superseded_by: Optional[str] = None
    closed_date: Optional[str] = None
    transition_note: Optional[str] = Field(default=None, max_length=1000)
    acknowledge_portal_only: bool = False


class CandidateRejectRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    review_notes: str = Field(..., min_length=5, max_length=2000)
    expected_review_version: Optional[int] = Field(default=None, ge=0)


class CandidateRequestEvidenceRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    review_notes: str = Field(..., min_length=5, max_length=2000)
    requested_evidence_hint: Optional[str] = Field(default=None, max_length=1000)
    expected_review_version: Optional[int] = Field(default=None, ge=0)


class CandidateSupersedeRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    review_notes: str = Field(..., min_length=5, max_length=2000)
    superseded_by_candidate_id: Optional[str] = None
    expected_review_version: Optional[int] = Field(default=None, ge=0)
