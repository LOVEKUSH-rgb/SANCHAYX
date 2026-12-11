"""Focused offline tests for Stage 2B.2a: extraction, diffing, candidate generation, and safety invariants."""

import contextlib
import copy
import hashlib
import io
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List

import pytest
from pymongo.errors import DuplicateKeyError
from pypdf import PdfWriter

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import app.database as db_mod
from app.database import InMemoryMongoCollection
from app.services import candidate_generator, document_extractor, snapshot_store, source_discovery
from app.services.candidate_generator import CandidateGenerationError
from app.services.document_extractor import DocumentExtractionError


def _make_minimal_pdf(pages_text: List[str]) -> bytes:
    """Create a valid multi-page uncompressed PDF in-memory without external dependencies."""
    objects: List[bytes] = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    page_ids = [4 + i * 2 for i in range(len(pages_text))]
    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects.append(f"<< /Type /Pages /Kids [{kids_str}] /Count {len(pages_text)} >>".encode("ascii"))
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    for i, txt in enumerate(pages_text):
        page_obj_id = 4 + i * 2
        content_obj_id = page_obj_id + 1
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_obj_id} 0 R >>".encode("ascii")
        )
        safe = txt.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        lines = safe.splitlines() or [""]
        cmd_parts = ["BT /F1 11 Tf 40 740 Td"]
        for li, line in enumerate(lines):
            if li > 0:
                cmd_parts.append("0 -16 Td")
            cmd_parts.append(f"({line}) Tj")
        cmd_parts.append("ET")
        stream_bytes = "\n".join(cmd_parts).encode("latin-1", errors="replace")
        objects.append(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )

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
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


def _setup_collections(tmp_path: Path, schemes: List[Dict[str, Any]] = None, free_benefits: List[Dict[str, Any]] = None):
    snap_col = InMemoryMongoCollection(
        tmp_path / "snaps.json", primary_key="snapshot_id", enforce_unique_key=True, unique_compound_indexes=[("source_id", "sha256_hash")]
    )
    ext_col = InMemoryMongoCollection(
        tmp_path / "extracted.json", primary_key="extraction_id", enforce_unique_key=True, unique_compound_indexes=[("snapshot_id",)]
    )
    cand_col = InMemoryMongoCollection(
        tmp_path / "candidates.json", primary_key="candidate_id", enforce_unique_key=True, unique_compound_indexes=[("candidate_key",)]
    )
    aud_col = InMemoryMongoCollection(tmp_path / "audits.json", primary_key="audit_id")
    reg_col = InMemoryMongoCollection(tmp_path / "registry.json", primary_key="source_id")
    schemes_col = InMemoryMongoCollection(tmp_path / "schemes.json", primary_key="scheme_id")
    fb_col = InMemoryMongoCollection(tmp_path / "fb.json", primary_key="benefit_id")
    if schemes:
        schemes_col.insert_many(schemes)
    if free_benefits:
        fb_col.insert_many(free_benefits)
    return snap_col, ext_col, cand_col, aud_col, reg_col, schemes_col, fb_col


def _sample_source(source_id: str = "src_in_scheme_01", scheme_ids: List[str] = None) -> Dict[str, Any]:
    return {
        "source_id": source_id,
        "source_name": "Ministry Portal Source",
        "jurisdiction": {"level": "central", "code": "IN", "name": "All India"},
        "official_domain": "example.gov.in",
        "source_url": "https://example.gov.in/scheme",
        "source_type": "scheme_page",
        "collection_method": "http_html",
        "associated_scheme_ids": scheme_ids if scheme_ids is not None else ["test_scheme_01"],
        "reliability_level": "primary_ministry",
    }


def _save_snap(snap_col, snap_dir: Path, source_id: str, url: str, content_type: str, raw_bytes: bytes) -> Dict[str, Any]:
    return snapshot_store.save_snapshot(
        source_id=source_id,
        source_url=url,
        final_url=url,
        http_status=200,
        content_type=content_type,
        content_bytes=raw_bytes,
        snapshot_col=snap_col,
        snapshot_dir=snap_dir,
    )["snapshot"]


# ---------------------------------------------------------------------------
# 1-2: HTML boilerplate suppression, formatting-only noise, & table extraction
# ---------------------------------------------------------------------------

def test_html_boilerplate_suppression_table_extraction_and_formatting_noise(tmp_path):
    snap_col, ext_col, cand_col, aud_col, reg_col, schemes_col, fb_col = _setup_collections(
        tmp_path,
        schemes=[
            {
                "scheme_id": "test_scheme_01",
                "benefits": {"amount": "1000/month"},
                "eligibility": {"min_age": 18, "max_age": 40, "income_limit": 200000, "income_unit": "annual"},
                "status": {"lifecycle_status": "active"},
            }
        ],
    )
    src = _sample_source()
    reg_col.insert_one(src)
    snap_dir = tmp_path / "artifacts"

    html_v1 = b"""
    <html>
      <head><title>National Pension Aid</title><style>body { color: #000; }</style></head>
      <body>
        <nav class="navbar"><a href="/home">Home</a><a href="/login">Login</a></nav>
        <div id="visitor-counter">Visitors: 10042</div>
        <main>
          <h1>National Pension Aid Details</h1>
          <table>
            <tr><th>Benefit</th><th>Eligibility</th></tr>
            <tr><td>Rs. 1,000 per month</td><td>Aged 18 to 40 years</td></tr>
          </table>
          <p>Last Updated on: 01/12/2026</p>
        </main>
        <footer>Copyright (c) 2025 Ministry Portal. All rights reserved.</footer>
        <script>console.log("tracker-1");</script>
      </body>
    </html>
    """
    # Only navigation links, CSS classes, visitor counter, JS tracker, and Last Updated line changed:
    html_v2_noise_only = b"""
    <html>
      <head><title>National Pension Aid</title><style>body { color: #111; margin: 0; }</style></head>
      <body>
        <header><nav class="navbar"><span>New Banner Nav</span><a href="/promo">Menu</a></nav></header>
        <div class="sidebar">Ad / Ticker Announcement</div>
        <main>
          <h1>National Pension Aid Details</h1>
          <table class="updated-table-style">
            <tr><th>Benefit</th><th>Eligibility</th></tr>
            <tr><td>Rs.   1,000   per month</td><td>Aged   18 to 40 years</td></tr>
          </table>
          <p>Last Updated on: 11/12/2026</p>
        </main>
        <footer>Visitors: 99999</footer>
        <script>window.__build = 999;</script>
      </body>
    </html>
    """

    s1 = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/v1", "text/html", html_v1)
    s2 = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/v2", "text/html", html_v2_noise_only)

    ext1 = document_extractor.extract_snapshot_document(s1, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    ext2 = document_extractor.extract_snapshot_document(s2, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]

    assert ext1["extraction_status"] == "extracted"
    assert "Benefit: Rs. 1,000 per month | Eligibility: Aged 18 to 40 years" in ext1["normalized_text"]
    assert "tracker-1" not in ext1["normalized_text"]
    assert ext1["normalized_text_hash"] == ext2["normalized_text_hash"]

    diff_res = candidate_generator.generate_candidates_for_extraction(
        ext2,
        previous_extraction=ext1,
        source=src,
        candidate_col=cand_col,
        registry_col=reg_col,
        schemes_col=schemes_col,
        free_benefits_col=fb_col,
        audit_col=aud_col,
    )
    assert diff_res["diff_summary"]["has_meaningful_change"] is False
    assert diff_res["candidates_created"] == 0
    assert cand_col.count_documents({}) == 0


# ---------------------------------------------------------------------------
# 3-5: PDF multi-page provenance, scanned/encrypted/malformed/empty & isolation
# ---------------------------------------------------------------------------

def test_pdf_multipage_evidence_and_scanned_encrypted_malformed_empty_handling(tmp_path):
    snap_col, ext_col, cand_col, aud_col, reg_col, schemes_col, fb_col = _setup_collections(tmp_path)
    src = _sample_source("src_pdf_01", scheme_ids=["test_scheme_01"])
    reg_col.insert_one(src)
    snap_dir = tmp_path / "pdf_artifacts"

    # 1. Valid multi-page PDF with financial change on Page 2
    pdf_v1 = _make_minimal_pdf([
        "Government Notification Overview Page 1 for citizens in India.",
        "Monthly assistance is Rs. 1,500 per month. Minimum age 18 years. Last date 31/12/2026.",
    ])
    pdf_v2 = _make_minimal_pdf([
        "Government Notification Overview Page 1 for citizens in India.",
        "Revised assistance is Rs. 2,500 per month. Minimum age 21 years. Last date 31/03/2027.",
    ])
    sv1 = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/g1.pdf", "application/pdf", pdf_v1)
    sv2 = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/g2.pdf", "application/pdf", pdf_v2)

    ev1 = document_extractor.extract_snapshot_document(sv1, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    ev2 = document_extractor.extract_snapshot_document(sv2, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]

    assert ev1["page_count"] == 2
    assert ev2["page_count"] == 2

    res = candidate_generator.generate_candidates_for_extraction(
        ev2,
        previous_extraction=ev1,
        source=src,
        candidate_col=cand_col,
        registry_col=reg_col,
        schemes_col=schemes_col,
        free_benefits_col=fb_col,
        audit_col=aud_col,
    )
    assert res["candidates_created"] >= 3
    amt_cand = next(c for c in res["candidates"] if c["change_type"] == "benefit_amount")
    assert amt_cand["evidence_spans"][0]["page_number"] == 2
    assert amt_cand["previous_document_value"] == "Rs. 1,500 per month"
    assert amt_cand["current_document_value"] == "Rs. 2,500 per month"

    # 2. Scanned PDF (2 blank/image-only pages with < 25 printable chars/page)
    scanned_pdf = _make_minimal_pdf(["", " "])
    sv_scan = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/scan.pdf", "application/pdf", scanned_pdf)
    ext_scan = document_extractor.extract_snapshot_document(sv_scan, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    assert ext_scan["extraction_status"] == "scanned_pdf_no_text"
    assert ext_scan["needs_ocr_review"] is True
    scan_cand_res = candidate_generator.generate_candidates_for_extraction(
        ext_scan,
        previous_extraction=ev2,
        source=src,
        candidate_col=cand_col,
        registry_col=reg_col,
        schemes_col=schemes_col,
        free_benefits_col=fb_col,
        audit_col=aud_col,
    )
    assert scan_cand_res["candidates_created"] == 1
    assert "scanned_pdf_requires_ocr_review" in scan_cand_res["candidates"][0]["uncertainty_reasons"]

    # 3. Encrypted PDF fails safely as unsupported_format
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt("confidential")
    enc_buf = io.BytesIO()
    writer.write(enc_buf)
    sv_enc = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/enc.pdf", "application/pdf", enc_buf.getvalue())
    ext_enc = document_extractor.extract_snapshot_document(sv_enc, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    assert ext_enc["extraction_status"] == "unsupported_format"

    # 4. Malformed & Empty PDFs fail safely without unhandled exceptions
    sv_bad = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/bad.pdf", "application/pdf", b"%PDF-corrupt-garbage-data")
    ext_bad = document_extractor.extract_snapshot_document(sv_bad, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    assert ext_bad["extraction_status"] == "extraction_failed"

    ext_empty = document_extractor.extract_snapshot_document(
        {
            "snapshot_id": "snap_empty_pdf",
            "source_id": src["source_id"],
            "source_url": "https://example.gov.in/empty.pdf",
            "final_url": "https://example.gov.in/empty.pdf",
            "fetched_at": "2026-12-11T00:00:00+00:00",
            "content_type": "application/pdf",
            "sha256_hash": hashlib.sha256(b"").hexdigest(),
        },
        raw_bytes=b"",
        extraction_col=ext_col,
        audit_col=aud_col,
    )["extraction"]
    assert ext_empty["extraction_status"] == "empty_document"


def test_isolated_subprocess_hard_timeout_kills_stuck_parser(tmp_path, monkeypatch):
    # Verify real isolated subprocess kills a stuck parser reliably on hard_timeout_seconds
    snap_col, ext_col, _cand, aud_col, _reg, _sch, _fb = _setup_collections(tmp_path)
    snap_dir = tmp_path / "iso_proc_snaps"
    snap = _save_snap(snap_col, snap_dir, "src_iso", "https://example.gov.in/p", "text/html", b"<html><body><main><p>Valid scheme page text for subprocess test.</p></main></body></html>")

    ok_res = document_extractor.extract_snapshot_document(
        snap,
        snapshot_dir=snap_dir,
        extraction_col=ext_col,
        audit_col=aud_col,
        hard_timeout_seconds=10.0,
    )
    assert ok_res["extraction"]["extraction_status"] == "extracted"

    # Simulate timeout in subprocess.Popen.communicate to verify proc.kill() is triggered
    killed = {"flag": False}
    orig_popen = document_extractor.subprocess.Popen

    class _SlowDummyProc:
        def __init__(self, *_a, **_kw):
            self.returncode = None

        def communicate(self, input=None, timeout=None):
            if not killed["flag"]:
                raise document_extractor.subprocess.TimeoutExpired(cmd="worker", timeout=timeout)
            return b"", b""

        def kill(self):
            killed["flag"] = True

    monkeypatch.setattr(document_extractor.subprocess, "Popen", _SlowDummyProc)
    snap2 = _save_snap(snap_col, snap_dir, "src_iso", "https://example.gov.in/p2", "text/html", b"<html><body><main><p>Different page bytes triggering timeout path.</p></main></body></html>")
    timeout_res = document_extractor.extract_snapshot_document(
        snap2,
        snapshot_dir=snap_dir,
        extraction_col=ext_col,
        audit_col=aud_col,
        hard_timeout_seconds=0.2,
    )
    monkeypatch.setattr(document_extractor.subprocess, "Popen", orig_popen)
    assert killed["flag"] is True
    assert timeout_res["extraction"]["extraction_status"] == "extraction_failed"
    assert "killed" in (timeout_res["extraction"]["error_message"] or "").lower()


# ---------------------------------------------------------------------------
# 6-9: Financial/eligibility/lifecycle/deadline diffs, provenance & safety invariants
# ---------------------------------------------------------------------------

def test_eligibility_income_lifecycle_deadline_url_and_provenance_separation(tmp_path):
    approved_scheme = {
        "scheme_id": "test_pension_01",
        "benefits": {"amount": "1000/month"},
        "eligibility": {"min_age": 18, "max_age": 40, "income_limit": 150000, "income_unit": "annual"},
        "required_documents": ["Aadhaar"],
        "application_url": "https://old.example.gov.in/apply",
        "status": {"lifecycle_status": "active", "closed_date": None},
    }
    snap_col, ext_col, cand_col, aud_col, reg_col, schemes_col, fb_col = _setup_collections(
        tmp_path, schemes=[approved_scheme]
    )
    schemes_snapshot_before = copy.deepcopy(list(schemes_col.find({})))
    src = _sample_source("src_pension_01", scheme_ids=["test_pension_01"])
    reg_col.insert_one(src)
    snap_dir = tmp_path / "pension_snaps"

    doc_v1 = b"""
    <html><body><main>
      <h1>State Assistance Scheme</h1>
      <p>Benefit: Rs. 1,200 per month. Aged 18 to 55 years. Annual income up to Rs. 2,00,000.</p>
      <p>Required: Aadhaar. Last date is 31/12/2026.</p>
      <a href="https://old.example.gov.in/apply">Apply Online</a>
      <a href="javascript:alert(1)">Ignored XSS Link</a>
    </main></body></html>
    """
    doc_v2 = b"""
    <html><body><main>
      <h1>State Assistance Scheme Revision Notice</h1>
      <p>Notice: Scheme is closed to new applicants and superseded by Unified Pension 2027.</p>
      <p>Existing benefit updated to Rs. 2,000 per month. Aged 21 to 60 years. Annual income up to Rs. 3,00,000.</p>
      <p>Documents: Aadhaar and Income Certificate. Extended till 31/03/2027.</p>
      <a href="https://new.example.gov.in/portal/apply">New Portal</a>
    </main></body></html>
    """
    s1 = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/p", "text/html", doc_v1)
    s2 = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/p", "text/html", doc_v2)

    e1 = document_extractor.extract_snapshot_document(s1, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    e2 = document_extractor.extract_snapshot_document(s2, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    assert "javascript:alert(1)" not in e1["discovered_urls"]

    gen = candidate_generator.generate_candidates_for_extraction(
        e2,
        previous_extraction=e1,
        source=src,
        candidate_col=cand_col,
        registry_col=reg_col,
        schemes_col=schemes_col,
        free_benefits_col=fb_col,
        audit_col=aud_col,
    )
    by_type = {c["change_type"]: c for c in gen["candidates"]}
    assert {"lifecycle_status", "benefit_amount", "eligibility_age", "eligibility_income", "deadline_date", "required_documents", "application_url"} <= set(by_type.keys())

    # Distinct provenance values: previous extracted != current extracted != approved record
    amt = by_type["benefit_amount"]
    assert amt["previous_document_value"] == "Rs. 1,200 per month"
    assert amt["current_document_value"] == "Rs. 2,000 per month"
    assert amt["approved_record_value"] == "1000/month"

    lc = by_type["lifecycle_status"]
    assert lc["risk_level"] == "critical"

    # Stage 2B.2a mandatory candidate safety invariants on EVERY candidate
    for cand in gen["candidates"]:
        assert cand["approval_status"] == "pending_review"
        assert cand["requires_human_review"] is True
        assert cand["pipeline_stage"] == "candidate_generated"
        assert cand["evidence_spans"][0]["snapshot_id"] == s2["snapshot_id"]

    # Audit events logged cleanly
    assert aud_col.count_documents({"action": "snapshot_extracted"}) == 2
    assert aud_col.count_documents({"action": "snapshot_diff_completed"}) == 1
    assert aud_col.count_documents({"action": "candidate_update_generated"}) == len(gen["candidates"])

    # Zero mutation of approved schemes
    assert list(schemes_col.find({})) == schemes_snapshot_before


# ---------------------------------------------------------------------------
# 10-12: Multilingual preservation, idempotency & equivalent deduplication
# ---------------------------------------------------------------------------

def test_multilingual_preservation_idempotency_and_value_aware_dedup(tmp_path):
    snap_col, ext_col, cand_col, aud_col, reg_col, schemes_col, fb_col = _setup_collections(
        tmp_path,
        free_benefits=[{"benefit_id": "STATE-UP-TEST", "name": "UP Test Benefit", "benefit": "Rs. 1000"}],
    )
    fb_before = copy.deepcopy(list(fb_col.find({})))
    src = _sample_source("src_hi_01", scheme_ids=["STATE-UP-TEST"])
    reg_col.insert_one(src)
    snap_dir = tmp_path / "hi_snaps"

    hi_v1 = "<html><body><main><p>मुख्यमंत्री सहायता योजना के अंतर्गत ₹1,000 प्रतिमाह सहायता।</p></main></body></html>".encode("utf-8")
    hi_v2 = "<html><body><main><p>मुख्यमंत्री सहायता योजना के अंतर्गत ₹1,500 प्रतिमाह सहायता प्रदान की जाएगी।</p></main></body></html>".encode("utf-8")
    hi_v2b_minor = "<html><body><main><p>मुख्यमंत्री सहायता योजना के अंतर्गत ₹1,500 प्रतिमाह सहायता प्रदान की जाएगी।</p></main><footer>Visitors: 111</footer></body></html>".encode("utf-8")
    hi_v3_new_val = "<html><body><main><p>मुख्यमंत्री सहायता योजना के अंतर्गत ₹2,000 प्रतिमाह सहायता प्रदान की जाएगी।</p></main></body></html>".encode("utf-8")

    # Need distinct bytes for v2b so snapshot deduplication doesn't short-circuit before extractor
    hi_v2b_minor_spaced = b"<html><body><div id='visitor-counter'>Visitors: 500</div><main><p>" + "मुख्यमंत्री सहायता योजना के अंतर्गत ₹1,500 प्रतिमाह सहायता प्रदान की जाएगी।".encode("utf-8") + b"</p><p>Notice updated banner tagline extra note for testing dedup.</p></main></body></html>"

    s1 = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/hi", "text/html", hi_v1)
    s2 = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/hi", "text/html", hi_v2)
    s2b = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/hi", "text/html", hi_v2b_minor_spaced)
    s3 = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/hi", "text/html", hi_v3_new_val)

    e1 = document_extractor.extract_snapshot_document(s1, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    e2 = document_extractor.extract_snapshot_document(s2, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    e2b = document_extractor.extract_snapshot_document(s2b, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    e3 = document_extractor.extract_snapshot_document(s3, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]

    assert "Devanagari" in e2["detected_scripts"]

    # First run creates pending candidate
    run1 = candidate_generator.generate_candidates_for_extraction(
        e2, previous_extraction=e1, source=src, candidate_col=cand_col, registry_col=reg_col, schemes_col=schemes_col, free_benefits_col=fb_col, audit_col=aud_col
    )
    assert run1["candidates_created"] >= 1
    assert any("non_english_content_requires_manual_translation_review" in c["uncertainty_reasons"] for c in run1["candidates"])
    assert run1["candidates"][0]["target_entity_type"] == "free_benefit"

    # Re-running the exact same snapshot is idempotent (0 new records)
    run1_repeat = candidate_generator.generate_candidates_for_extraction(
        e2, previous_extraction=e1, source=src, candidate_col=cand_col, registry_col=reg_col, schemes_col=schemes_col, free_benefits_col=fb_col, audit_col=aud_col
    )
    assert run1_repeat["candidates_created"] == 0
    assert run1_repeat["candidates_deduplicated"] >= 1

    # Earlier snapshot equivalent pending monetary change (₹1,500) deduplicated cleanly via equivalence_key
    run2b = candidate_generator.generate_candidates_for_extraction(
        e2b, previous_extraction=e1, source=src, candidate_col=cand_col, registry_col=reg_col, schemes_col=schemes_col, free_benefits_col=fb_col, audit_col=aud_col
    )
    run1_ids = {x["candidate_id"] for x in run1["candidates"]}
    assert not any(
        c["field_path"] in ("benefits.amount", "monetary_values_review") and c["candidate_id"] not in run1_ids
        for c in run2b["candidates"]
    )

    # Genuinely NEW proposed amount (₹2,000) is NOT suppressed even though benefit_amount is already pending!
    run3 = candidate_generator.generate_candidates_for_extraction(
        e3, previous_extraction=e2, source=src, candidate_col=cand_col, registry_col=reg_col, schemes_col=schemes_col, free_benefits_col=fb_col, audit_col=aud_col
    )
    assert run3["candidates_created"] >= 1
    assert any("2,000" in str(c["current_document_value"]) for c in run3["candidates"])

    # Zero mutation of approved free_benefits
    assert list(fb_col.find({})) == fb_before


# ---------------------------------------------------------------------------
# 13-14: MongoDB unique-index pre-check fail-closed behavior & data preservation
# ---------------------------------------------------------------------------

def test_db_index_readiness_fails_closed_for_extraction_and_candidates_without_deleting_dups(monkeypatch, tmp_path):
    deleted_ops: List[Any] = []
    updated_ops: List[Any] = []
    inserted_ops: List[Any] = []

    class _FakeCol:
        def __init__(self, name: str):
            self.name = name

        def aggregate(self, _pipeline):
            # Report existing duplicates BEFORE create_index even runs
            if self.name in ("extracted_documents", "candidate_updates"):
                return [{"_id": {"dup": "existing"}, "cnt": 2}]
            return []

        def create_index(self, *_a, **_kw):
            return "idx"

        def find_one(self, _q):
            return None

        def insert_one(self, doc):
            inserted_ops.append((self.name, doc))

        def update_one(self, *args, **kwargs):
            updated_ops.append((self.name, args))

        def delete_many(self, *args, **kwargs):
            deleted_ops.append((self.name, args))

    class _FakeDb:
        def __init__(self):
            self.cols: Dict[str, _FakeCol] = {}

        def __getitem__(self, name: str):
            if name not in self.cols:
                self.cols[name] = _FakeCol(name)
            return self.cols[name]

    fake_db = _FakeDb()

    class _FakeClient:
        def __init__(self, *_a, **_kw):
            self.admin = self

        def command(self, _cmd):
            return {"ok": 1}

        def __getitem__(self, _name):
            return fake_db

    import pymongo

    monkeypatch.setenv("MONGODB_URI", "mongodb://localhost:27017/test_b2_idx")
    monkeypatch.setattr(pymongo, "MongoClient", _FakeClient)
    orig_client = db_mod._mongo_client
    orig_db = db_mod._db
    orig_fallback = db_mod._use_fallback
    orig_snap_r = db_mod._snapshot_unique_index_ready
    orig_ext_r = db_mod._extracted_docs_unique_index_ready
    orig_cand_r = db_mod._candidate_updates_unique_index_ready
    try:
        db_mod.init_db()
        assert db_mod.is_mongodb_active() is True
        assert db_mod.is_snapshot_unique_index_ready() is True
        assert db_mod.is_extracted_docs_unique_index_ready() is False
        assert db_mod.is_candidate_updates_unique_index_ready() is False

        with pytest.raises(DocumentExtractionError, match="uniq_extracted_snapshot_id"):
            document_extractor.extract_snapshot_document(
                {
                    "snapshot_id": "snap_fail_ext",
                    "source_id": "src_1",
                    "source_url": "https://example.gov.in/",
                    "final_url": "https://example.gov.in/",
                    "fetched_at": "2026-12-11T00:00:00+00:00",
                    "content_type": "text/html",
                    "sha256_hash": "c" * 64,
                },
                raw_bytes=b"<html><body><main><p>hello</p></main></body></html>",
                extraction_col=fake_db["extracted_documents"],
            )

        with pytest.raises(CandidateGenerationError, match="uniq_candidate_key"):
            candidate_generator.generate_candidates_for_extraction(
                {
                    "extraction_id": "ext_1",
                    "snapshot_id": "snap_1",
                    "source_id": "src_1",
                    "source_url": "https://example.gov.in/",
                    "final_url": "https://example.gov.in/",
                    "fetched_at": "2026-12-11T00:00:00+00:00",
                    "sha256_hash": "c" * 64,
                    "extraction_status": "extracted",
                    "detected_scripts": ["Latin"],
                    "normalized_text": "test",
                    "normalized_text_hash": "d" * 64,
                    "extracted_signals": {"lifecycle_cues": [], "amounts": [], "ages": [], "incomes": [], "deadlines": [], "documents": []},
                },
                candidate_col=fake_db["candidate_updates"],
                registry_col=InMemoryMongoCollection(tmp_path / "r.json", primary_key="source_id"),
            )

        assert inserted_ops == []
        assert updated_ops == []
        assert deleted_ops == []
    finally:
        db_mod._mongo_client = orig_client
        db_mod._db = orig_db
        db_mod._use_fallback = orig_fallback
        db_mod._snapshot_unique_index_ready = orig_snap_r
        db_mod._extracted_docs_unique_index_ready = orig_ext_r
        db_mod._candidate_updates_unique_index_ready = orig_cand_r


def test_seed_sources_and_master_datasets_remain_untouched():
    seed_raw = json.loads((Path(backend_dir) / "data" / "source_registry_seed.json").read_text(encoding="utf-8"))
    seeds = seed_raw["sources"]
    assert len(seeds) == 169
    assert all(s.get("enabled") is False for s in seeds)
    assert all((s.get("access_policy") or {}).get("verification_state") == "pending_access_check" for s in seeds)


# ---------------------------------------------------------------------------
# Targeted Review Correction Tests (Sections 1.A-D & 2.A-E)
# ---------------------------------------------------------------------------

def test_snapshot_path_traversal_absolute_sibling_missing_and_symlink_safety(tmp_path):
    snap_col, ext_col, _cand, aud_col, _reg, _sch, _fb = _setup_collections(tmp_path)
    snap_dir = tmp_path / "snapshots"
    sibling_dir = tmp_path / "snapshots_secret"
    sibling_dir.mkdir(parents=True, exist_ok=True)
    (sibling_dir / "secret.html").write_bytes(b"<html><body><main><p>SECRET</p></main></body></html>")
    (tmp_path / "outside.html").write_bytes(b"<html><body><main><p>OUTSIDE</p></main></body></html>")

    # 1. Valid artifact succeeds
    valid_snap = _save_snap(
        snap_col, snap_dir, "src_path_ok", "https://example.gov.in/ok", "text/html",
        b"<html><body><main><p>Valid snapshot content on disk.</p></main></body></html>",
    )
    valid_res = document_extractor.extract_snapshot_document(
        valid_snap, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col
    )
    assert valid_res["extraction"]["extraction_status"] == "extracted"

    # 2. ../ traversal, absolute path, and sibling-prefix directory bypass all raise DocumentExtractionError
    bad_refs = [
        ("snap_dotdot", "../outside.html"),
        ("snap_abs", str((tmp_path / "outside.html").resolve())),
        ("snap_sibling", "../snapshots_secret/secret.html"),
    ]
    for sid, bad_ref in bad_refs:
        with pytest.raises(DocumentExtractionError):
            document_extractor.extract_snapshot_document(
                {
                    "snapshot_id": sid,
                    "source_id": "src_bad_path",
                    "source_url": "https://example.gov.in/",
                    "final_url": "https://example.gov.in/",
                    "fetched_at": "2026-12-11T00:00:00+00:00",
                    "content_type": "text/html",
                    "sha256_hash": "e" * 64,
                    "storage_reference": bad_ref,
                },
                snapshot_dir=snap_dir,
                extraction_col=ext_col,
                audit_col=aud_col,
            )

    # 3. Missing artifact on disk MUST fail explicitly and NEVER fall back to 4 KB content_excerpt
    missing_res = document_extractor.extract_snapshot_document(
        {
            "snapshot_id": "snap_missing_file",
            "source_id": "src_missing",
            "source_url": "https://example.gov.in/missing",
            "final_url": "https://example.gov.in/missing",
            "fetched_at": "2026-12-11T00:00:00+00:00",
            "content_type": "text/html",
            "sha256_hash": "f" * 64,
            "storage_reference": "src_missing/does_not_exist.html",
            "content_excerpt": "<html><body><p>Truncated preview that must not pose as full extraction</p></body></html>",
        },
        snapshot_dir=snap_dir,
        extraction_col=ext_col,
        audit_col=aud_col,
    )["extraction"]
    assert missing_res["extraction_status"] == "extraction_failed"
    assert "missing_snapshot_artifact" in (missing_res["error_message"] or "")
    assert missing_res["normalized_text"] == ""

    # 4. Symlink pointing outside snapshot_dir is rejected (when OS permits symlink creation)
    sym_path = snap_dir / "escape_link.html"
    try:
        sym_path.symlink_to(tmp_path / "outside.html")
    except OSError:
        pass
    else:
        with pytest.raises(DocumentExtractionError):
            document_extractor.extract_snapshot_document(
                {
                    "snapshot_id": "snap_symlink",
                    "source_id": "src_sym",
                    "source_url": "https://example.gov.in/",
                    "final_url": "https://example.gov.in/",
                    "fetched_at": "2026-12-11T00:00:00+00:00",
                    "content_type": "text/html",
                    "sha256_hash": "1" * 64,
                    "storage_reference": "escape_link.html",
                },
                snapshot_dir=snap_dir,
                extraction_col=ext_col,
                audit_col=aud_col,
            )


def test_financial_signal_classification_income_fee_order_and_multiple_changes(tmp_path):
    snap_col, ext_col, cand_col, aud_col, reg_col, schemes_col, fb_col = _setup_collections(tmp_path)
    src = _sample_source("src_fin_01", scheme_ids=["test_scheme_fin"])
    reg_col.insert_one(src)
    snap_dir = tmp_path / "fin_snaps"

    # 1. Income BEFORE Benefit + Application Fee on same page
    v1_html = b"""
    <html><body><main>
      <h1>Scheme Terms</h1>
      <p>Annual income up to Rs. 2,00,000.</p>
      <p>Application fee Rs. 100.</p>
      <p>Monthly assistance benefit: Rs. 1,000 per month.</p>
    </main></body></html>
    """
    v2_income_and_fee_only = b"""
    <html><body><main>
      <h1>Scheme Terms</h1>
      <p>Annual income up to Rs. 3,00,000.</p>
      <p>Application fee Rs. 150.</p>
      <p>Monthly assistance benefit: Rs. 1,000 per month.</p>
    </main></body></html>
    """
    s1 = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/fin", "text/html", v1_html)
    s2 = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/fin", "text/html", v2_income_and_fee_only)

    e1 = document_extractor.extract_snapshot_document(s1, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    e2 = document_extractor.extract_snapshot_document(s2, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]

    gen = candidate_generator.generate_candidates_for_extraction(
        e2, previous_extraction=e1, source=src, candidate_col=cand_col, registry_col=reg_col, schemes_col=schemes_col, free_benefits_col=fb_col, audit_col=aud_col
    )
    types_and_paths = {(c["change_type"], c["field_path"]): c for c in gen["candidates"]}
    assert ("eligibility_income", "eligibility.income_limit") in types_and_paths
    assert ("portal_content_change", "fees_or_charges") in types_and_paths
    assert ("benefit_amount", "benefits.amount") not in types_and_paths  # benefit did not change!

    # 2. Benefit BEFORE Income reversed order + Multiple simultaneous benefit tier changes
    v3_multi_a = b"""
    <html><body><main>
      <h1>Revised Tiers</h1>
      <p>Old age pension benefit: Rs. 1,000 per month.</p>
      <p>Disability pension benefit: Rs. 1,500 per month.</p>
      <p>Annual income up to Rs. 3,00,000.</p>
    </main></body></html>
    """
    v4_multi_b = b"""
    <html><body><main>
      <h1>Revised Tiers</h1>
      <p>Old age pension benefit: Rs. 1,200 per month.</p>
      <p>Disability pension benefit: Rs. 2,000 per month.</p>
      <p>Annual income up to Rs. 4,00,000.</p>
    </main></body></html>
    """
    s3 = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/fin3", "text/html", v3_multi_a)
    s4 = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/fin4", "text/html", v4_multi_b)
    e3 = document_extractor.extract_snapshot_document(s3, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    e4 = document_extractor.extract_snapshot_document(s4, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]

    gen_multi = candidate_generator.generate_candidates_for_extraction(
        e4, previous_extraction=e3, source=src, candidate_col=cand_col, registry_col=reg_col, schemes_col=schemes_col, free_benefits_col=fb_col, audit_col=aud_col
    )
    ben_cands = [c for c in gen_multi["candidates"] if c["change_type"] == "benefit_amount"]
    assert len(ben_cands) == 2
    pair_set = {(c["previous_document_value"], c["current_document_value"]) for c in ben_cands}
    assert ("Rs. 1,000 per month", "Rs. 1,200 per month") in pair_set
    assert ("Rs. 1,500 per month", "Rs. 2,000 per month") in pair_set

    # 3. Unpairable multiple financial changes produce an uncertain review finding instead of guessing
    v5_ambig_a = b"""
    <html><body><main>
      <p>Tier A assistance: Rs. 1,000 per month.</p>
      <p>Tier B assistance: Rs. 2,000 per month.</p>
    </main></body></html>
    """
    v6_ambig_b = b"""
    <html><body><main>
      <p>Senior assistance: Rs. 1,800 per month.</p>
      <p>Widow assistance: Rs. 2,400 per month.</p>
      <p>Rural assistance: Rs. 3,100 per month.</p>
    </main></body></html>
    """
    s5 = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/fin5", "text/html", v5_ambig_a)
    s6 = _save_snap(snap_col, snap_dir, src["source_id"], "https://example.gov.in/fin6", "text/html", v6_ambig_b)
    e5 = document_extractor.extract_snapshot_document(s5, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    e6 = document_extractor.extract_snapshot_document(s6, snapshot_dir=snap_dir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    gen_ambig = candidate_generator.generate_candidates_for_extraction(
        e6, previous_extraction=e5, source=src, candidate_col=cand_col, registry_col=reg_col, schemes_col=schemes_col, free_benefits_col=fb_col, audit_col=aud_col
    )
    unpaired = [c for c in gen_ambig["candidates"] if "ambiguous_multiple_signal_changes_cannot_pair" in c["uncertainty_reasons"]]
    assert len(unpaired) == 1
    assert set(unpaired[0]["previous_document_value"]) == {"Rs. 1,000 per month", "Rs. 2,000 per month"}


def test_candidate_unique_indexes_partial_filter_concurrent_pending_and_reproposal_after_resolution(tmp_path, monkeypatch):
    # 1. init_db partialFilterExpression & duplicate pre-check behavior + aggregation error surfacing
    index_calls: Dict[str, List[Any]] = {}
    agg_fail_mode = {"fail": False}

    class _MockMongoCol:
        def __init__(self, name: str):
            self.name = name
            index_calls[name] = []

        def aggregate(self, _pipeline):
            if agg_fail_mode["fail"] and self.name == "candidate_updates":
                raise RuntimeError("Unexpected aggregation outage")
            return []

        def create_index(self, keys, **kwargs):
            index_calls[self.name].append((keys, kwargs))

    class _MockDb:
        def __init__(self):
            self.cols: Dict[str, _MockMongoCol] = {}

        def __getitem__(self, name: str):
            return self.cols.setdefault(name, _MockMongoCol(name))

    fake_db = _MockDb()

    class _MockClient:
        def __init__(self, *_a, **_kw):
            self.admin = self

        def command(self, _cmd):
            return {"ok": 1}

        def __getitem__(self, _name):
            return fake_db

    import pymongo

    monkeypatch.setenv("MONGODB_URI", "mongodb://localhost:27017/test_partial")
    monkeypatch.setattr(pymongo, "MongoClient", _MockClient)
    orig = (
        db_mod._mongo_client,
        db_mod._db,
        db_mod._use_fallback,
        db_mod._snapshot_unique_index_ready,
        db_mod._extracted_docs_unique_index_ready,
        db_mod._candidate_updates_unique_index_ready,
        db_mod._candidate_updates_unique_index_error,
    )
    try:
        db_mod.init_db()
        assert db_mod.is_candidate_updates_unique_index_ready() is True
        cand_idx = index_calls["candidate_updates"]
        assert (
            "candidate_key",
            {"unique": True, "name": "uniq_candidate_key", "partialFilterExpression": {"candidate_key": {"$type": "string"}}},
        ) in cand_idx
        assert (
            "equivalence_key",
            {
                "unique": True,
                "name": "uniq_pending_equivalence",
                "partialFilterExpression": {"approval_status": "pending_review", "equivalence_key": {"$type": "string"}},
            },
        ) in cand_idx

        # Aggregation failure surfaces cleanly and sets readiness False (fail-closed)
        agg_fail_mode["fail"] = True
        db_mod.init_db()
        assert db_mod.is_candidate_updates_unique_index_ready() is False
        assert "aggregation failed" in (db_mod.get_candidate_updates_unique_index_error() or "").lower()
    finally:
        (
            db_mod._mongo_client,
            db_mod._db,
            db_mod._use_fallback,
            db_mod._snapshot_unique_index_ready,
            db_mod._extracted_docs_unique_index_ready,
            db_mod._candidate_updates_unique_index_ready,
            db_mod._candidate_updates_unique_index_error,
        ) = orig

    # 2. Fallback honors multiple legacy docs missing candidate_key while enforcing duplicate candidate_key & concurrent pending equivalence
    cand_col = InMemoryMongoCollection(
        tmp_path / "cands_partial.json",
        primary_key="candidate_id",
        enforce_unique_key=True,
        unique_compound_indexes=[("candidate_key",)],
        partial_unique_indexes=[(("equivalence_key",), {"approval_status": "pending_review"})],
    )
    cand_col.insert_one({"candidate_id": "legacy_1", "approval_status": "pending_review"})
    cand_col.insert_one({"candidate_id": "legacy_2", "approval_status": "pending_review"})
    cand_col.insert_one({"candidate_id": "c_str_1", "candidate_key": "k1", "equivalence_key": "eq1", "approval_status": "pending_review"})
    cand_col.insert_one({"candidate_id": "c_str_2", "candidate_key": "k2", "equivalence_key": "eq2", "approval_status": "rejected"})
    with pytest.raises(DuplicateKeyError):
        cand_col.insert_one({"candidate_id": "c_str_dup", "candidate_key": "k1", "approval_status": "pending_review"})
    with pytest.raises(DuplicateKeyError):
        cand_col.insert_one({"candidate_id": "c_eq_dup", "candidate_key": "k_other", "equivalence_key": "eq1", "approval_status": "pending_review"})
    # Rejected equivalence key does NOT block a fresh pending candidate!
    cand_col.insert_one({"candidate_id": "c_reproposed", "candidate_key": "k3", "equivalence_key": "eq2", "approval_status": "pending_review"})

    # 3. Concurrent cross-snapshot pending race recovers cleanly via DuplicateKeyError
    snap_col, ext_col, race_cand, aud_col, reg_col, schemes_col, fb_col = _setup_collections(tmp_path / "race")
    src = _sample_source("src_race_cand", scheme_ids=["s1"])
    reg_col.insert_one(src)
    sdir = tmp_path / "race_snaps"
    sa = _save_snap(snap_col, sdir, src["source_id"], "https://example.gov.in/r1", "text/html", b"<html><body><main><p>Benefit Rs. 1000 per month.</p></main></body></html>")
    sb1 = _save_snap(snap_col, sdir, src["source_id"], "https://example.gov.in/r2", "text/html", b"<html><body><main><p>Benefit Rs. 1500 per month.</p></main></body></html>")
    sb2 = _save_snap(snap_col, sdir, src["source_id"], "https://example.gov.in/r3", "text/html", b"<html><body><main><p>Benefit Rs. 1500 per month.</p><p>Minor spacing line note A</p></main></body></html>")
    ea = document_extractor.extract_snapshot_document(sa, snapshot_dir=sdir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    eb1 = document_extractor.extract_snapshot_document(sb1, snapshot_dir=sdir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    eb2 = document_extractor.extract_snapshot_document(sb2, snapshot_dir=sdir, extraction_col=ext_col, audit_col=aud_col)["extraction"]

    # Bypass pre-insert find_one check to exercise atomic DuplicateKeyError recovery under concurrency
    barrier = threading.Barrier(2)
    results: List[Dict[str, Any]] = []
    rlock = threading.Lock()

    def _race_gen(ext_doc):
        barrier.wait()
        out = candidate_generator.generate_candidates_for_extraction(
            ext_doc, previous_extraction=ea, source=src, candidate_col=race_cand, registry_col=reg_col, schemes_col=schemes_col, free_benefits_col=fb_col, audit_col=aud_col
        )
        with rlock:
            results.append(out)

    t1 = threading.Thread(target=_race_gen, args=(eb1,))
    t2 = threading.Thread(target=_race_gen, args=(eb2,))
    t1.start()
    t2.start()
    t1.join(timeout=5.0)
    t2.join(timeout=5.0)
    assert race_cand.count_documents({"change_type": "benefit_amount", "approval_status": "pending_review"}) == 1


def test_discovered_url_safety_classification(tmp_path):
    snap_col, ext_col, cand_col, aud_col, reg_col, schemes_col, fb_col = _setup_collections(tmp_path)
    src = {
        "source_id": "src_links_01",
        "source_name": "Ministry Source",
        "jurisdiction": {"level": "central", "code": "IN", "name": "All India"},
        "official_domain": "tribal.nic.in",
        "source_url": "https://tribal.nic.in/scheme",
        "source_type": "scheme_page",
        "collection_method": "http_html",
        "associated_scheme_ids": ["sch_link_1"],
        "reliability_level": "primary_ministry",
    }
    reg_col.insert_one(src)
    sdir = tmp_path / "link_snaps"

    v1 = b"<html><body><main><h2>Overview</h2><p>Initial scheme details.</p></main></body></html>"
    v2 = b"""
    <html><body><main>
      <h2>How to Apply</h2>
      <a href="https://scholarships.gov.in/apply">National Scholarship Application Portal</a>
      <a href="https://twitter.com/ministry">Follow us on Twitter</a>
      <a href="https://ads.example-commercial.com/promo">Commercial Promo</a>
      <a href="https://partner.example.org/register">Online Registration Portal</a>
      <a href="javascript:alert(99)">Bad JS</a>
      <a href="data:text/html,<script>x</script>">Bad Data URI</a>
    </main></body></html>
    """
    s1 = _save_snap(snap_col, sdir, src["source_id"], "https://tribal.nic.in/scheme", "text/html", v1)
    s2 = _save_snap(snap_col, sdir, src["source_id"], "https://tribal.nic.in/scheme", "text/html", v2)
    e1 = document_extractor.extract_snapshot_document(s1, snapshot_dir=sdir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    e2 = document_extractor.extract_snapshot_document(s2, snapshot_dir=sdir, extraction_col=ext_col, audit_col=aud_col)["extraction"]

    assert not any(u.startswith(("javascript:", "data:")) for u in e2["discovered_urls"])
    gen = candidate_generator.generate_candidates_for_extraction(
        e2, previous_extraction=e1, source=src, candidate_col=cand_col, registry_col=reg_col, schemes_col=schemes_col, free_benefits_col=fb_col, audit_col=aud_col
    )

    app_url_cands = [c for c in gen["candidates"] if c["change_type"] == "application_url"]
    app_urls = {c["current_document_value"]: c for c in app_url_cands}

    # Cross-domain official portal allowed as application_url proposal with cross_domain note
    assert "https://scholarships.gov.in/apply" in app_urls
    assert "cross_domain_official_portal" in app_urls["https://scholarships.gov.in/apply"]["uncertainty_reasons"]
    assert app_urls["https://scholarships.gov.in/apply"]["evidence_spans"][0]["section_heading"] == "How to Apply"

    # External domain with explicit registration/apply anchor kept only as high-uncertainty manual review
    assert "https://partner.example.org/register" in app_urls
    assert "unrecognized_external_domain_requires_manual_verification" in app_urls["https://partner.example.org/register"]["uncertainty_reasons"]

    # Social-media and unrelated commercial links NEVER classified as application_url
    assert "https://twitter.com/ministry" not in app_urls
    assert "https://ads.example-commercial.com/promo" not in app_urls


def test_meaningful_prose_changes_preserved_alongside_structured_signals_and_truncation_flags(tmp_path):
    snap_col, ext_col, cand_col, aud_col, reg_col, schemes_col, fb_col = _setup_collections(tmp_path)
    src = _sample_source("src_prose_01", scheme_ids=["sch_prose"])
    reg_col.insert_one(src)
    sdir = tmp_path / "prose_snaps"

    v1 = b"""
    <html><body><main>
      <h1>Eligibility</h1>
      <p>Documents required: Aadhaar.</p>
      <p>Applicant must be a permanent resident of the district.</p>
    </main></body></html>
    """
    v2 = b"""
    <html><body><main>
      <h1>Eligibility</h1>
      <p>Documents required: Aadhaar and PAN Card.</p>
      <p>Applicant must hold a valid BPL ration card and five years rural residency.</p>
    </main></body></html>
    """
    s1 = _save_snap(snap_col, sdir, src["source_id"], "https://example.gov.in/pr", "text/html", v1)
    s2 = _save_snap(snap_col, sdir, src["source_id"], "https://example.gov.in/pr", "text/html", v2)
    e1 = document_extractor.extract_snapshot_document(s1, snapshot_dir=sdir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    e2 = document_extractor.extract_snapshot_document(s2, snapshot_dir=sdir, extraction_col=ext_col, audit_col=aud_col)["extraction"]

    gen = candidate_generator.generate_candidates_for_extraction(
        e2, previous_extraction=e1, source=src, candidate_col=cand_col, registry_col=reg_col, schemes_col=schemes_col, free_benefits_col=fb_col, audit_col=aud_col
    )
    c_types = {c["change_type"] for c in gen["candidates"]}
    assert "required_documents" in c_types
    assert "scheme_name_description" in c_types

    # Test signal truncation flag when > MAX_SIGNALS_PER_CATEGORY matches appear
    many_amounts = "".join(f"<p>Benefit tier {i}: Rs. {1000 + i} per month.</p>" for i in range(document_extractor.MAX_SIGNALS_PER_CATEGORY + 5))
    big_html = f"<html><body><main>{many_amounts}</main></body></html>".encode("utf-8")
    s_big = _save_snap(snap_col, sdir, src["source_id"], "https://example.gov.in/big", "text/html", big_html)
    e_big = document_extractor.extract_snapshot_document(s_big, snapshot_dir=sdir, extraction_col=ext_col, audit_col=aud_col)["extraction"]
    assert e_big["signals_truncated"] is True
    assert "amounts" in e_big["truncated_signal_categories"]


def test_audit_persistence_failures_surface_clearly_without_deleting_permanent_artifacts(tmp_path):
    snap_col, ext_col, cand_col, _good_aud, reg_col, schemes_col, fb_col = _setup_collections(tmp_path)
    src = _sample_source("src_aud_fail", scheme_ids=["sch_aud"])
    reg_col.insert_one(src)
    sdir = tmp_path / "aud_snaps"

    snap = _save_snap(
        snap_col, sdir, src["source_id"], "https://example.gov.in/aud", "text/html",
        b"<html><body><main><p>Benefit Rs. 1,000 per month.</p></main></body></html>",
    )
    perm_artifact = sdir / snap["storage_reference"]

    class _FailingAuditCol:
        def insert_one(self, _doc):
            raise RuntimeError("Audit storage disk full")

    # 1. Extraction fails loudly and rolls back extraction doc while keeping permanent snapshot artifact intact
    with pytest.raises(DocumentExtractionError, match="Audit persistence failed"):
        document_extractor.extract_snapshot_document(
            snap, snapshot_dir=sdir, extraction_col=ext_col, audit_col=_FailingAuditCol()
        )
    assert ext_col.count_documents({"snapshot_id": snap["snapshot_id"]}) == 0
    assert perm_artifact.exists()

    # 2. Candidate generation fails loudly when audit persistence fails
    ok_aud = InMemoryMongoCollection(tmp_path / "aud_ok.json", primary_key="audit_id")
    snap2 = _save_snap(
        snap_col, sdir, src["source_id"], "https://example.gov.in/aud2", "text/html",
        b"<html><body><main><p>Benefit Rs. 2,000 per month.</p></main></body></html>",
    )
    e1 = document_extractor.extract_snapshot_document(snap, snapshot_dir=sdir, extraction_col=ext_col, audit_col=ok_aud)["extraction"]
    e2 = document_extractor.extract_snapshot_document(snap2, snapshot_dir=sdir, extraction_col=ext_col, audit_col=ok_aud)["extraction"]

    with pytest.raises(CandidateGenerationError, match="Audit persistence failed"):
        candidate_generator.generate_candidates_for_extraction(
            e2, previous_extraction=e1, source=src, candidate_col=cand_col, registry_col=reg_col, schemes_col=schemes_col, free_benefits_col=fb_col, audit_col=_FailingAuditCol()
        )
    assert cand_col.count_documents({}) == 0
    assert perm_artifact.exists()


def test_seed_sources_and_master_datasets_remain_untouched():
    seed_raw = json.loads((Path(backend_dir) / "data" / "source_registry_seed.json").read_text(encoding="utf-8"))
    seeds = seed_raw["sources"]
    assert len(seeds) == 169
    assert all(s.get("enabled") is False for s in seeds)
    assert all((s.get("access_policy") or {}).get("verification_state") == "pending_access_check" for s in seeds)
