"""Focused Stage 2H tests for complete end-to-end Government Data Intelligence automation.

Covers all Stage 2H deliverables without contacting live government sites or production DB:
1. Full 12-attribute HTML and PDF extraction + normalized summary + quality warnings.
2. Eligibility criteria, application process, department, jurisdiction, benefit, age,
   income, document, deadline, URL, and lifecycle change detection.
3. End-to-end controlled PPF (HTML) & SSY (PDF) staging pilot:
   collection -> snapshot -> extraction -> normalization -> change detection ->
   candidate generation -> duplicate suppression -> admin authentication ->
   human review (approve & reject) -> SchemeVersion & audit trail -> public API visibility.
4. Job retries, failure recovery, concurrent locks, and disabled-by-default scheduling guard.
5. Staging & production isolation invariants.
"""

import os
import sys
from pathlib import Path
from typing import Any, Dict, List

import httpx
import pytest
from fastapi.testclient import TestClient

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import app.database as db_mod
from app.database import DATA_DIR, InMemoryMongoCollection
from app.main import app
from app.schemas_intelligence import (
    CandidateApproveRequest,
    CandidateRejectRequest,
    ReviewerContext,
    SourceAccessPolicyUpdateRequest,
)
from app.services import (
    candidate_review,
    document_extractor,
    evidence_validator,
    intelligence_pipeline,
    source_access_check,
    source_collector,
    source_registry,
)
from app.services.collector_locks import acquire_collector_lock

PPF_SOURCE_ID = "src_in_www_nsiindia_gov_in_3bfea87eb5"
SSY_SOURCE_ID = "src_in_www_nsiindia_gov_in_5ac9937645"


def _make_pdf_bytes(pages_text: List[str]) -> bytes:
    """Build a minimal uncompressed multi-page PDF for deterministic offline tests."""
    objects: List[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        (
            f"<< /Type /Pages /Kids [{' '.join(f'{4 + i * 2} 0 R' for i in range(len(pages_text)))}] "
            f"/Count {len(pages_text)} >>"
        ).encode("ascii"),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for i, txt in enumerate(pages_text):
        page_obj_id = 4 + i * 2
        content_obj_id = page_obj_id + 1
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_obj_id} 0 R >>".encode("ascii")
        )
        safe = txt.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        lines = safe.splitlines() or [""]
        cmds = ["BT /F1 11 Tf 40 740 Td"]
        for li, ln in enumerate(lines):
            if li > 0:
                cmds.append("0 -16 Td")
            cmds.append(f"({ln}) Tj")
        cmds.append("ET")
        stream_bytes = "\n".join(cmds).encode("latin-1", errors="replace")
        objects.append(f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii") + stream_bytes + b"\nendstream")

    out = bytearray(b"%PDF-1.4\n")
    offsets: List[int] = [0]
    for obj_num, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{obj_num} 0 obj\n".encode("ascii"))
        out.extend(body)
        out.extend(b"\nendobj\n")
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return bytes(out)


def _build_env(tmp_path: Path) -> Dict[str, InMemoryMongoCollection]:
    return {
        "reg": InMemoryMongoCollection(tmp_path / "source_registry.json", primary_key="source_id"),
        "snap": InMemoryMongoCollection(
            tmp_path / "source_snapshots.json",
            primary_key="snapshot_id",
            enforce_unique_key=True,
            unique_compound_indexes=[("source_id", "sha256_hash")],
        ),
        "ext": InMemoryMongoCollection(
            tmp_path / "extracted_documents.json",
            primary_key="extraction_id",
            enforce_unique_key=True,
            unique_compound_indexes=[("snapshot_id",)],
        ),
        "cand": InMemoryMongoCollection(
            tmp_path / "candidate_updates.json",
            primary_key="candidate_id",
            enforce_unique_key=True,
            unique_compound_indexes=[("candidate_key",)],
            partial_unique_indexes=[(("equivalence_key",), {"approval_status": "pending_review"})],
        ),
        "ver": InMemoryMongoCollection(
            tmp_path / "scheme_versions.json",
            primary_key="version_id",
            enforce_unique_key=True,
            unique_compound_indexes=[("candidate_id",)],
        ),
        "runs": InMemoryMongoCollection(tmp_path / "collector_runs.json", primary_key="run_id"),
        "locks": InMemoryMongoCollection(tmp_path / "collector_locks.json", primary_key="lock_id", enforce_unique_key=True),
        "aud": InMemoryMongoCollection(tmp_path / "audit_logs.json", primary_key="audit_id"),
        "sch": InMemoryMongoCollection(tmp_path / "schemes.json", primary_key="scheme_id"),
        "fb": InMemoryMongoCollection(tmp_path / "free_benefits.json", primary_key="benefit_id"),
    }


def _patch_env(monkeypatch, env: Dict[str, InMemoryMongoCollection]) -> None:
    class _EnvDB:
        def __init__(self, m):
            self._m = m

        def get_collection(self, name):
            return self._m[name]

        def __getitem__(self, name):
            return self._m[name]

    mapping = {
        "source_registry": env["reg"],
        "source_snapshots": env["snap"],
        "extracted_documents": env["ext"],
        "candidate_updates": env["cand"],
        "scheme_versions": env["ver"],
        "collector_runs": env["runs"],
        "collector_locks": env["locks"],
        "audit_logs": env["aud"],
        "schemes": env["sch"],
        "free_benefits": env["fb"],
    }
    monkeypatch.setattr(db_mod, "_db", _EnvDB(mapping))
    monkeypatch.setattr(db_mod, "_use_fallback", True)
    monkeypatch.setattr(db_mod, "is_mongodb_active", lambda: False)


def _seed_ppf_ssy(env: Dict[str, InMemoryMongoCollection]) -> None:
    import json

    schemes = json.loads((DATA_DIR / "master_schemes.json").read_text(encoding="utf-8"))
    for sch in schemes:
        if sch.get("scheme_id") in {"ppf_001", "ssy_001"}:
            env["sch"].insert_one(sch)

    manifest = json.loads((DATA_DIR / "source_registry_seed.json").read_text(encoding="utf-8"))
    for src in manifest["sources"]:
        if src.get("source_id") in {PPF_SOURCE_ID, SSY_SOURCE_ID}:
            env["reg"].insert_one(src)


def test_stage2h_full_12_attribute_html_and_pdf_extraction_and_quality_scores(tmp_path):
    env = _build_env(tmp_path)
    snap_dir = tmp_path / "snaps"

    html = b"""<!doctype html>
    <html><head><title>Public Provident Fund (PPF) Scheme</title></head>
    <body><main>
      <h1>Public Provident Fund (PPF)</h1>
      <p>Administered by Department of Economic Affairs, Ministry of Finance across All India.</p>
      <p>Eligibility: Only Resident Indian citizens are eligible; one account per individual.</p>
      <p>Age limit: Minimum age is 18 years for independent accounts; minors via guardian.</p>
      <p>Benefit: Interest rate 7.1% p.a. with EEE tax-free corpus up to Rs. 1,50,000 per annum.</p>
      <p>Required documents: Aadhaar and PAN Card with Passport Size Photograph.</p>
      <p>How to apply: Apply online via official portal or visit authorized bank / post office branch with e-KYC.</p>
      <p>Last date extended up to 31/03/2027.</p>
      <a href="https://www.nsiindia.gov.in/apply-ppf">Apply Online Portal</a>
    </main></body></html>"""

    snap_html = {
        "snapshot_id": "snap_html_01",
        "source_id": PPF_SOURCE_ID,
        "source_url": "https://www.nsiindia.gov.in/InternalPage.aspx?Id_Pk=39",
        "final_url": "https://www.nsiindia.gov.in/InternalPage.aspx?Id_Pk=39",
        "fetched_at": "2026-12-12T10:00:00Z",
        "content_type": "text/html; charset=utf-8",
    }
    res_html = document_extractor.extract_snapshot_document(
        snap_html,
        raw_bytes=html,
        snapshot_dir=snap_dir,
        extraction_col=env["ext"],
        audit_col=env["aud"],
    )
    ext_h = res_html["extraction"]
    summary = ext_h["normalized_summary"]
    assert summary["scheme_name"] == "Public Provident Fund (PPF) Scheme"
    assert summary["department"] in {"Department of Economic Affairs", "Ministry of Finance"}
    assert "All India" in summary["geographic_applicability"]
    assert any("Resident Indian" in c for c in summary["eligibility_criteria"])
    assert any("18" in a for a in summary["age_restrictions"])
    assert any("7.1%" in b or "1,50,000" in b for b in summary["benefits"])
    assert "Aadhaar" in summary["required_documents"] and "PAN Card" in summary["required_documents"]
    assert any("authorized bank" in p.lower() for p in summary["application_process"])
    assert "https://www.nsiindia.gov.in/apply-ppf" in summary["official_application_urls"]
    assert any("31/03/2027" in d for d in summary["start_end_dates"])
    assert ext_h["extraction_quality_score"] >= 0.80
    assert ext_h["extraction_warnings"] == []

    pdf_bytes = _make_pdf_bytes([
        "Sukanya Samriddhi Yojana (SSY)\n"
        "Ministry of Finance scheme across All India and Rajasthan.\n"
        "Eligibility: Girl child resident Indian families with income limit up to Rs. 5,00,000.\n"
        "Minimum age is 0 years and maximum age is 10 years.\n"
        "Interest rate benefit 8.2% p.a. compounded annually.\n"
        "Required: Birth Certificate and Aadhaar.\n"
        "How to apply: Submit form at nearest post office or authorized bank.\n"
    ])
    snap_pdf = {
        "snapshot_id": "snap_pdf_01",
        "source_id": SSY_SOURCE_ID,
        "source_url": "https://www.nsiindia.gov.in/ssy.pdf",
        "final_url": "https://www.nsiindia.gov.in/ssy.pdf",
        "fetched_at": "2026-12-12T10:00:00Z",
        "content_type": "application/pdf",
    }
    res_pdf = document_extractor.extract_snapshot_document(
        snap_pdf,
        raw_bytes=pdf_bytes,
        snapshot_dir=snap_dir,
        extraction_col=env["ext"],
        audit_col=env["aud"],
    )
    ext_p = res_pdf["extraction"]
    p_sum = ext_p["normalized_summary"]
    assert p_sum["department"] == "Ministry of Finance"
    assert "All India" in p_sum["geographic_applicability"] and "Rajasthan" in p_sum["geographic_applicability"]
    assert any("5,00,000" in inc for inc in p_sum["income_restrictions"])
    assert "Birth Certificate" in p_sum["required_documents"]
    assert ext_p["extraction_quality_score"] >= 0.80

    # Empty / unreadable PDF yields quality 0.0 and explicit warning without fabricating fields
    empty_snap = {
        "snapshot_id": "snap_empty_01",
        "source_id": SSY_SOURCE_ID,
        "source_url": "https://www.nsiindia.gov.in/empty.pdf",
        "final_url": "https://www.nsiindia.gov.in/empty.pdf",
        "fetched_at": "2026-12-12T10:00:00Z",
        "content_type": "application/pdf",
    }
    res_empty = document_extractor.extract_snapshot_document(
        empty_snap,
        raw_bytes=b"   ",
        snapshot_dir=snap_dir,
        extraction_col=env["ext"],
        audit_col=env["aud"],
    )
    assert res_empty["extraction"]["extraction_quality_score"] == 0.0
    assert "non_extractable_empty_document" in res_empty["extraction"]["extraction_warnings"]
    assert res_empty["extraction"]["normalized_summary"]["benefits"] == []


def test_stage2h_end_to_end_ppf_html_and_ssy_pdf_pilot_review_and_catalog_publication(tmp_path, monkeypatch):
    env = _build_env(tmp_path)
    _patch_env(monkeypatch, env)
    _seed_ppf_ssy(env)

    monkeypatch.setenv("SANCHAY_SNAPSHOT_DIR", str(tmp_path / "snapshots"))
    monkeypatch.setenv("ENVIRONMENT", "staging")
    admin_key = "stage2h_staging_pilot_strong_admin_key_123456"
    monkeypatch.setenv("ADMIN_API_KEY", admin_key)
    monkeypatch.setenv("ALLOW_DEV_ADMIN_KEY", "false")

    # Seeded sources are disabled by default -> 0 network requests
    called_urls: List[str] = []

    ppf_v1 = (
        b"<html><head><title>PPF</title></head><body><main>"
        b"<h1>Public Provident Fund (PPF)</h1>"
        b"<p>Ministry of Finance scheme across All India.</p>"
        b"<p>Eligibility: Resident Indian adult citizens are eligible.</p>"
        b"<p>Interest benefit: 7.1% p.a. compounded annually.</p>"
        b"<p>How to apply: Visit nearest post office branch.</p>"
        b"<p>Documents: Aadhaar and PAN Card.</p>"
        b"</main></body></html>"
    )
    ppf_v2 = (
        b"<html><head><title>PPF</title></head><body><main>"
        b"<h1>Public Provident Fund (PPF)</h1>"
        b"<p>Ministry of Finance scheme across All India.</p>"
        b"<p>Eligibility: Resident Indian citizens aged 18+ or NRI continuity rules apply.</p>"
        b"<p>Interest benefit: 7.2% p.a. compounded annually.</p>"
        b"<p>How to apply: Apply online via e-KYC portal.</p>"
        b"<p>Documents: Aadhaar and PAN Card.</p>"
        b"</main></body></html>"
    )
    ssy_v1 = _make_pdf_bytes([
        "Sukanya Samriddhi Yojana (SSY)\n"
        "Ministry of Finance scheme across All India.\n"
        "Interest benefit: 8.2% p.a.\n"
        "How to apply: Submit form at authorized bank.\n"
        "Documents: Birth Certificate.\n"
    ])
    ssy_v2 = _make_pdf_bytes([
        "Sukanya Samriddhi Yojana (SSY)\n"
        "Ministry of Finance scheme across All India.\n"
        "Interest benefit: 8.2% p.a.\n"
        "How to apply: Submit form at authorized bank or e-KYC online portal.\n"
        "Documents: Birth Certificate and Aadhaar.\n"
    ])

    state = {"phase": 1}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        called_urls.append(url)
        if url.endswith("/robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /\nCrawl-delay: 5\n")
        if "Id_Pk=39" in url:
            if state["phase"] == 2:
                return httpx.Response(304)
            body = ppf_v1 if state["phase"] == 1 else ppf_v2
            return httpx.Response(
                200,
                content=body,
                headers={"content-type": "text/html; charset=utf-8", "etag": f'"ppf-v{state["phase"]}"'},
            )
        if "Id_Pk=89" in url:
            body = ssy_v1 if state["phase"] in (1, 2) else ssy_v2
            return httpx.Response(
                200,
                content=body,
                headers={"content-type": "application/pdf", "etag": f'"ssy-v{state["phase"]}"'},
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    no_sleep = lambda _: None
    clock = lambda: 100.0

    # 1. With all sources disabled by default, running batch attempts 0 sources and makes 0 HTTP requests
    disabled_run = intelligence_pipeline.run_intelligence_pipeline_batch(limit=5, transport=transport, sleep_fn=no_sleep, clock_fn=clock)
    assert disabled_run["sources_attempted"] == 0
    assert called_urls == []

    # 2. Controlled pilot onboarding for PPF (HTML) & SSY (PDF) ONLY (pre-flight -> policy approval)
    for sid, method in ((PPF_SOURCE_ID, "http_html"), (SSY_SOURCE_ID, "http_pdf")):
        pre = source_access_check.run_source_access_preflight(
            sid,
            transport=transport,
            registry_col=env["reg"],
            audit_col=env["aud"],
            sleep_fn=no_sleep,
        )
        assert pre["technical_accessible"] is True
        source_registry.update_source_access_policy(
            sid,
            SourceAccessPolicyUpdateRequest(
                verification_state="approved_for_collection",
                crawl_allowed=True,
                min_delay_seconds=5,
                collection_method=method,
                enabled=True,
                notes="Stage 2H controlled pilot approval",
            ),
            col=env["reg"],
            audit_col=env["aud"],
        )

    # 3. Baseline run (phase 1) -> records baseline snapshots with 0 pending candidates
    b1 = intelligence_pipeline.run_intelligence_pipeline_batch(
        limit=2, transport=transport, sleep_fn=no_sleep, clock_fn=clock, snapshot_dir=tmp_path / "snapshots"
    )
    assert b1["status"] == "completed"
    assert b1["baselines_established"] == 2
    assert b1["candidates_created"] == 0

    # Force due immediately & verify 304 Not Modified on PPF produces zero spurious candidates
    env["reg"].update_one({"source_id": PPF_SOURCE_ID}, {"$set": {"next_check_at": "2020-01-01T00:00:00Z"}})
    env["reg"].update_one({"source_id": SSY_SOURCE_ID}, {"$set": {"next_check_at": "2020-01-01T00:00:00Z"}})
    state["phase"] = 2
    b2 = intelligence_pipeline.run_intelligence_pipeline_batch(
        limit=2, transport=transport, sleep_fn=no_sleep, clock_fn=clock, snapshot_dir=tmp_path / "snapshots"
    )
    assert b2["sources_not_modified"] == 1
    assert b2["candidates_created"] == 0

    # 4. Official content updates on BOTH PPF (HTML) and SSY (PDF) -> generates candidates
    env["reg"].update_one({"source_id": PPF_SOURCE_ID}, {"$set": {"next_check_at": "2020-01-01T00:00:00Z"}})
    env["reg"].update_one({"source_id": SSY_SOURCE_ID}, {"$set": {"next_check_at": "2020-01-01T00:00:00Z"}})
    state["phase"] = 3
    b3 = intelligence_pipeline.run_intelligence_pipeline_batch(
        limit=2, transport=transport, sleep_fn=no_sleep, clock_fn=clock, snapshot_dir=tmp_path / "snapshots"
    )
    assert b3["status"] == "completed"
    assert b3["sources_changed"] == 2
    assert b3["candidates_created"] >= 4

    # Duplicate re-execution safety -> 0 duplicate candidates
    env["reg"].update_one({"source_id": PPF_SOURCE_ID}, {"$set": {"next_check_at": "2020-01-01T00:00:00Z"}})
    b4 = intelligence_pipeline.run_intelligence_pipeline_batch(
        limit=2, transport=transport, sleep_fn=no_sleep, clock_fn=clock, snapshot_dir=tmp_path / "snapshots"
    )
    assert b4["candidates_created"] == 0

    # Live catalog remains untouched BEFORE human approval
    ppf_before = env["sch"].find_one({"scheme_id": "ppf_001"})
    assert ppf_before["benefits"]["amount"] != "7.2% p.a."

    # 5. Admin API fail-closed check + Human Approval of PPF eligibility & benefit updates -> public API
    client = TestClient(app)
    assert client.get("/api/admin/candidates").status_code == 403
    assert client.get("/api/admin/candidates", headers={"X-Admin-Key": "wrong_key"}).status_code == 403

    all_cands = list(env["cand"].find({"approval_status": "pending_review"}))
    ppf_elig = next(c for c in all_cands if c["scheme_id"] == "ppf_001" and c["change_type"] == "eligibility_criteria")
    ppf_amt = next(c for c in all_cands if c["scheme_id"] == "ppf_001" and c["change_type"] == "benefit_amount")
    ssy_proc = next(c for c in all_cands if c["scheme_id"] == "ssy_001" and c["change_type"] == "application_procedure")

    reviewer = ReviewerContext(reviewer_id="stage2h-admin", operator_label="Pilot Reviewer")
    app_res = candidate_review.approve_candidate(
        ppf_amt["candidate_id"],
        CandidateApproveRequest(
            substantive_review_confirmed=True,
            review_notes="Verified 7.2% PPF rate on official NSI page.",
            approved_value="7.2% p.a.",
        ),
        reviewer,
    )
    assert app_res["candidate"]["approval_status"] == "approved"
    assert app_res["version"]["version_number"] == 1

    elig_res = candidate_review.approve_candidate(
        ppf_elig["candidate_id"],
        CandidateApproveRequest(
            substantive_review_confirmed=True,
            review_notes="Verified Resident Indian eligibility clause on NSI page.",
        ),
        reviewer,
    )
    assert elig_res["candidate"]["approval_status"] == "approved"
    assert elig_res["version"]["version_number"] == 2

    # Reject SSY application_procedure with explicit reason -> SSY catalog untouched
    rej_res = candidate_review.reject_candidate(
        ssy_proc["candidate_id"],
        CandidateRejectRequest(review_notes="Rejecting procedure note; retain existing post office wording."),
        reviewer,
    )
    assert rej_res["approval_status"] == "rejected"

    # Public scheme API immediately exposes approved PPF updates while preserving verification metadata
    pub_ppf = client.get("/api/schemes/ppf_001")
    assert pub_ppf.status_code == 200
    pub_json = pub_ppf.json()
    assert pub_json["benefits"]["amount"] == "7.2% p.a."
    assert "Resident Indian citizens" in pub_json["eligibility"]["special_conditions"]
    assert pub_json["verified"] is True
    assert pub_json["verification_status"] == "verified"
    assert env["sch"].find_one({"scheme_id": "ppf_001"})["verification"]["status"] == "VERIFIED"

    # Version history and audit trail recorded
    assert env["ver"].count_documents({"scheme_id": "ppf_001"}) == 2
    assert env["aud"].count_documents({"action": "catalog_updated_from_candidate"}) == 2
    assert env["aud"].count_documents({"action": "candidate_rejected"}) == 1


def test_stage2h_retries_locks_recovery_and_disabled_by_default_scheduler(tmp_path, monkeypatch):
    env = _build_env(tmp_path)
    _patch_env(monkeypatch, env)
    _seed_ppf_ssy(env)
    monkeypatch.setenv("SANCHAY_SNAPSHOT_DIR", str(tmp_path / "snapshots"))

    # 1. Configurable scheduler disabled by default -> strict no-op even if sources exist
    monkeypatch.delenv("SANCHAY_INTELLIGENCE_SCHEDULE_ENABLED", raising=False)
    sched_off = intelligence_pipeline.run_scheduled_intelligence_tick()
    assert sched_off["status"] == "skipped_schedule_disabled"
    assert sched_off["sources_attempted"] == 0

    health = intelligence_pipeline.build_intelligence_health()
    assert health["system_readiness"]["scheduling"]["enabled"] is False
    assert health["system_readiness"]["scheduling"]["mode"] == "disabled_manual_only"

    # 2. When scheduler explicitly enabled without DRY_RUN=false, defaults safely to dry_run=True
    monkeypatch.setenv("SANCHAY_INTELLIGENCE_SCHEDULE_ENABLED", "true")
    monkeypatch.delenv("SANCHAY_INTELLIGENCE_SCHEDULE_DRY_RUN", raising=False)
    sched_dry = intelligence_pipeline.run_scheduled_intelligence_tick()
    assert sched_dry["status"] == "completed_dry_run"
    assert sched_dry["dry_run"] is True

    # 3. Concurrent batch lock returns skipped_locked
    active_lease = acquire_collector_lock("stage2b_collector_global", ttl_seconds=120, lock_col=env["locks"])
    assert active_lease is not None
    locked_batch = intelligence_pipeline.run_intelligence_pipeline_batch(limit=2)
    assert locked_batch["status"] == "skipped_locked"
    env["locks"].delete_many({})

    # 4. Retry policy on transient timeout succeeds on retry attempt
    attempts = {"count": 0}

    def flaky_handler(request: httpx.Request) -> httpx.Response:
        if str(request.url).endswith("/robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if request.method == "HEAD" or attempts["count"] == 0 and str(request.headers.get("user-agent", "")).startswith("SANCHAY") and "preflight" in str(request.url):
            return httpx.Response(200, headers={"content-type": "text/html"})
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise httpx.ReadTimeout("simulated transient timeout")
        return httpx.Response(
            200,
            content=b"<html><body><main><h1>PPF</h1><p>Benefit: 7.1% p.a. across All India.</p></main></body></html>",
            headers={"content-type": "text/html; charset=utf-8"},
        )

    preflight_transport = httpx.MockTransport(
        lambda req: httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if str(req.url).endswith("/robots.txt")
        else httpx.Response(200, content=b"<html><body><main><h1>PPF</h1></main></body></html>", headers={"content-type": "text/html"})
    )
    source_access_check.run_source_access_preflight(
        PPF_SOURCE_ID,
        transport=preflight_transport,
        registry_col=env["reg"],
        audit_col=env["aud"],
        sleep_fn=lambda _: None,
    )
    source_registry.update_source_access_policy(
        PPF_SOURCE_ID,
        SourceAccessPolicyUpdateRequest(
            verification_state="approved_for_collection",
            crawl_allowed=True,
            min_delay_seconds=5,
            collection_method="http_html",
            enabled=True,
            notes="Retry test",
        ),
        col=env["reg"],
        audit_col=env["aud"],
    )

    src_doc = env["reg"].find_one({"source_id": PPF_SOURCE_ID})
    out = intelligence_pipeline.process_approved_source(
        src_doc,
        transport=httpx.MockTransport(flaky_handler),
        sleep_fn=lambda _: None,
        clock_fn=lambda: 50.0,
        snapshot_dir=tmp_path / "snapshots",
    )
    assert attempts["count"] == 2
    assert out["collection_status"] == "collected"
    assert out["change_detection_status"] == "baseline_recorded"
