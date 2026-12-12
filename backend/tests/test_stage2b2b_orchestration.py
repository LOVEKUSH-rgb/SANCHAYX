"""Focused offline tests for Stage 2B.2b Automated Intelligence Pipeline Orchestration."""

import copy
import datetime
import json
import os
import sys
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import pytest

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import app.database as db_mod
from app.database import InMemoryMongoCollection
from app.services import collector_locks, document_extractor, intelligence_pipeline, source_discovery
from app.services.document_extractor import DocumentExtractionError
from app.services.intelligence_pipeline import IntelligencePipelineError


def _approved_source(
    source_id: str = "src_pipe_01",
    url: str = "https://example.gov.in/schemes/aid",
    domain: str = "example.gov.in",
    scheme_ids: List[str] = None,
    method: str = "http_html",
) -> Dict[str, Any]:
    return {
        "source_id": source_id,
        "source_name": f"Approved Source {source_id}",
        "jurisdiction": {"level": "central", "code": "IN", "name": "All India"},
        "official_domain": domain,
        "source_url": url,
        "source_type": "scheme_page",
        "collection_method": method,
        "associated_scheme_ids": scheme_ids if scheme_ids is not None else ["sch_pipe_01"],
        "checking_frequency_hours": 168,
        "access_policy": {
            "verification_state": "approved_for_collection",
            "robots_checked_at": "2026-12-11T00:00:00+00:00",
            "crawl_allowed": True,
            "min_delay_seconds": 5,
            "requires_agreement": False,
        },
        "discovery_origin": "catalog_seed",
        "source_status": "active",
        "reliability_level": "primary_ministry",
        "enabled": True,
        "error_count": 0,
        "consecutive_failures": 0,
    }


def _make_isolated_env(tmp_path: Path, sources: List[Dict[str, Any]] = None, schemes: List[Dict[str, Any]] = None):
    reg = InMemoryMongoCollection(tmp_path / "registry.json", primary_key="source_id")
    snap = InMemoryMongoCollection(
        tmp_path / "snaps.json",
        primary_key="snapshot_id",
        enforce_unique_key=True,
        unique_compound_indexes=[("source_id", "sha256_hash")],
    )
    ext = InMemoryMongoCollection(
        tmp_path / "extracted.json",
        primary_key="extraction_id",
        enforce_unique_key=True,
        unique_compound_indexes=[("snapshot_id",)],
    )
    cand = InMemoryMongoCollection(
        tmp_path / "candidates.json",
        primary_key="candidate_id",
        enforce_unique_key=True,
        unique_compound_indexes=[("candidate_key",)],
        partial_unique_indexes=[(("equivalence_key",), {"approval_status": "pending_review"})],
    )
    runs = InMemoryMongoCollection(tmp_path / "runs.json", primary_key="run_id")
    locks = InMemoryMongoCollection(tmp_path / "locks.json", primary_key="lock_id", enforce_unique_key=True)
    aud = InMemoryMongoCollection(tmp_path / "audits.json", primary_key="audit_id")
    sch = InMemoryMongoCollection(tmp_path / "schemes.json", primary_key="scheme_id")
    fb = InMemoryMongoCollection(tmp_path / "free_benefits.json", primary_key="benefit_id")
    if sources:
        reg.insert_many(sources)
    if schemes:
        sch.insert_many(schemes)
    return reg, snap, ext, cand, runs, locks, aud, sch, fb


def _cols_kwargs(reg, snap, ext, cand, locks, aud, sch, fb, tmp_path: Path, runs=None) -> Dict[str, Any]:
    kw: Dict[str, Any] = {
        "registry_col": reg,
        "snapshot_col": snap,
        "extraction_col": ext,
        "candidate_col": cand,
        "lock_col": locks,
        "audit_col": aud,
        "schemes_col": sch,
        "free_benefits_col": fb,
        "snapshot_dir": tmp_path / "artifacts",
        "sleep_fn": lambda _s: None,
    }
    if runs is not None:
        kw["run_col"] = runs
    return kw


# ---------------------------------------------------------------------------
# 1-4: Baseline first snapshot, subsequent change, 304 no-change, and A->B->A revert
# ---------------------------------------------------------------------------

def test_first_baseline_subsequent_change_304_no_change_and_a_to_b_to_a_reversion(tmp_path):
    approved_scheme = {
        "scheme_id": "sch_pipe_01",
        "benefits": {"amount": "1000/month"},
        "status": {"lifecycle_status": "active"},
    }
    src = _approved_source()
    reg, snap, ext, cand, _runs, locks, aud, sch, fb = _make_isolated_env(
        tmp_path, sources=[src], schemes=[approved_scheme]
    )
    schemes_before = copy.deepcopy(list(sch.find({})))

    html_a = b"<html><body><main><h1>Aid Scheme</h1><p>Monthly pension benefit: Rs. 1,000 per month.</p></main></body></html>"
    html_b = b"<html><body><main><h1>Aid Scheme</h1><p>Monthly pension benefit: Rs. 1,500 per month.</p></main></body></html>"
    state = {"mode": "A", "etag": '"etag-a"'}

    def _handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if state["mode"] == "304":
            return httpx.Response(304, headers={"ETag": state["etag"]})
        body = html_a if state["mode"] == "A" else html_b
        return httpx.Response(200, headers={"Content-Type": "text/html", "ETag": state["etag"]}, content=body)

    transport = httpx.MockTransport(_handler)
    kw = _cols_kwargs(reg, snap, ext, cand, locks, aud, sch, fb, tmp_path)

    # 1. First snapshot A establishes initial baseline with ZERO ordinary change candidates
    out_1 = intelligence_pipeline.process_approved_source(src, transport=transport, **kw)
    assert out_1["collection_status"] == "collected"
    assert out_1["snapshot_status"] == "created"
    assert out_1["extraction_status"] == "extracted"
    assert out_1["change_detection_status"] == "baseline_recorded"
    assert out_1["candidate_generation_status"] == "no_candidates_needed"
    assert out_1["candidates_created"] == 0
    assert cand.count_documents({}) == 0
    assert aud.count_documents({"action": "intelligence_source_processed"}) == 1

    # 2. HTTP 304 on unchanged baseline does nothing & stays clean
    state["mode"] = "304"
    cur_src = reg.find_one({"source_id": src["source_id"]})
    out_304 = intelligence_pipeline.process_approved_source(cur_src, transport=transport, **kw)
    assert out_304["collection_status"] == "not_modified"
    assert out_304["change_detection_status"] == "no_meaningful_change"
    assert cand.count_documents({}) == 0

    # 3. Version B arrives -> compares against A -> creates pending candidate (Rs. 1,000 -> Rs. 1,500)
    state["mode"] = "B"
    state["etag"] = '"etag-b"'
    cur_src = reg.find_one({"source_id": src["source_id"]})
    out_b = intelligence_pipeline.process_approved_source(cur_src, transport=transport, **kw)
    assert out_b["collection_status"] == "collected"
    assert out_b["change_detection_status"] == "meaningful_change_detected"
    assert out_b["candidate_generation_status"] == "candidates_created"
    assert out_b["candidates_created"] == 1
    assert out_b["human_review_status"] == "pending_review"

    cand_b = cand.find_one({"current_snapshot_id": out_b["current_snapshot_id"]})
    assert cand_b["previous_document_value"] == "Rs. 1,000 per month"
    assert cand_b["current_document_value"] == "Rs. 1,500 per month"
    assert cand_b["approval_status"] == "pending_review"

    # 4. Content REVERTS back to A (deduplicated to existing Snap_A): MUST compare A against B and create reversal!
    state["mode"] = "A"
    state["etag"] = '"etag-a2"'
    cur_src = reg.find_one({"source_id": src["source_id"]})
    out_revert = intelligence_pipeline.process_approved_source(cur_src, transport=transport, **kw)
    assert out_revert["collection_status"] == "deduplicated"
    assert out_revert["snapshot_status"] == "reused_existing"
    assert out_revert["current_snapshot_id"] == out_1["current_snapshot_id"]
    assert out_revert["previous_snapshot_id"] == out_b["current_snapshot_id"]
    assert out_revert["change_detection_status"] == "meaningful_change_detected"
    assert out_revert["candidates_created"] == 1

    reversal_cands = [
        c for c in cand.find({"current_snapshot_id": out_1["current_snapshot_id"]})
        if c["current_document_value"] == "Rs. 1,000 per month"
    ]
    assert len(reversal_cands) == 1
    assert reversal_cands[0]["previous_document_value"] == "Rs. 1,500 per month"

    # 5. Immediate HTTP 304 right after reversion recognizes completed comparison pair -> 0 duplicate candidates
    state["mode"] = "304"
    cur_src = reg.find_one({"source_id": src["source_id"]})
    out_post_rev_304 = intelligence_pipeline.process_approved_source(cur_src, transport=transport, **kw)
    assert out_post_rev_304["collection_status"] == "not_modified"
    assert out_post_rev_304["candidates_created"] == 0
    assert cand.count_documents({}) == 2
    assert list(sch.find({})) == schemes_before


# ---------------------------------------------------------------------------
# 5-7: Crash recovery (post-extraction & partial candidates) + extraction failure baseline
# ---------------------------------------------------------------------------

def test_crash_recovery_after_extraction_and_partial_candidates_and_failure_baseline(tmp_path, monkeypatch):
    src = _approved_source(source_id="src_rec_01")
    reg, snap, ext, cand, _runs, locks, aud, sch, fb = _make_isolated_env(tmp_path, sources=[src])
    kw = _cols_kwargs(reg, snap, ext, cand, locks, aud, sch, fb, tmp_path)

    v1 = b"<html><body><main><p>Monthly pension benefit: Rs. 1,000 per month.</p><p>Required: Aadhaar.</p></main></body></html>"
    v2 = b"<html><body><main><p>Monthly pension benefit: Rs. 2,000 per month.</p><p>Required: Aadhaar and PAN Card.</p></main></body></html>"
    v3 = b"<html><body><main><p>Monthly pension benefit: Rs. 3,000 per month.</p><p>Required: Aadhaar and PAN Card.</p></main></body></html>"
    mode = {"val": "v1"}

    def _handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if mode["val"] == "304":
            return httpx.Response(304, headers={"ETag": '"v2"'})
        if mode["val"] == "corrupt_html_pdf":
            return httpx.Response(200, headers={"Content-Type": "text/html"}, content=b"   ")
        payload = {"v1": v1, "v2": v2, "v3": v3}[mode["val"]]
        return httpx.Response(200, headers={"Content-Type": "text/html"}, content=payload)

    transport = httpx.MockTransport(_handler)

    # Establish v1 baseline cleanly
    out_v1 = intelligence_pipeline.process_approved_source(src, transport=transport, **kw)
    assert out_v1["change_detection_status"] == "baseline_recorded"

    # Simulate crash AFTER extraction + 1st candidate insert (before 2nd candidate & checkpoint completion)
    mode["val"] = "v2"
    orig_insert = cand.insert_one
    calls = {"n": 0}

    def _crash_on_second_candidate(doc):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("Simulated worker crash after 1st candidate!")
        return orig_insert(doc)

    monkeypatch.setattr(cand, "insert_one", _crash_on_second_candidate)
    with pytest.raises(RuntimeError, match="Simulated worker crash"):
        intelligence_pipeline.process_approved_source(reg.find_one({"source_id": src["source_id"]}), transport=transport, **kw)
    monkeypatch.setattr(cand, "insert_one", orig_insert)

    assert ext.count_documents({}) == 2
    assert cand.count_documents({}) == 1
    assert ext.find_one({"source_id": src["source_id"], "intelligence_processing_status": "failed"}) is not None

    # Next run gets HTTP 304 Not Modified -> detects uncompleted comparison pair -> completes remaining candidate safely!
    mode["val"] = "304"
    recovered = intelligence_pipeline.process_approved_source(reg.find_one({"source_id": src["source_id"]}), transport=transport, **kw)
    assert recovered["collection_status"] == "not_modified"
    assert recovered["candidates_created"] == 1
    assert recovered["candidates_deduplicated"] == 1
    assert cand.count_documents({}) == 2

    # Extraction failure / empty document emits regression review WITHOUT overwriting usable v2 baseline!
    mode["val"] = "corrupt_html_pdf"
    out_empty = intelligence_pipeline.process_approved_source(reg.find_one({"source_id": src["source_id"]}), transport=transport, **kw)
    assert out_empty["extraction_status"] == "empty_document"
    assert out_empty["change_detection_status"] == "meaningful_change_detected"

    # Healthy v3 recovers & still compares against usable v2 baseline (Rs. 2,000 -> Rs. 3,000)
    mode["val"] = "v3"
    out_v3 = intelligence_pipeline.process_approved_source(reg.find_one({"source_id": src["source_id"]}), transport=transport, **kw)
    assert out_v3["previous_snapshot_id"] == recovered["current_snapshot_id"]
    c_v3 = cand.find_one({"current_snapshot_id": out_v3["current_snapshot_id"], "change_type": "benefit_amount"})
    assert c_v3["previous_document_value"] == "Rs. 2,000 per month"
    assert c_v3["current_document_value"] == "Rs. 3,000 per month"


# ---------------------------------------------------------------------------
# 8-9: Lock leases (renewal, expiration, lease loss, concurrent locking) & batch isolation
# ---------------------------------------------------------------------------

def test_lock_renewal_expiration_lease_loss_and_concurrent_coordination(tmp_path):
    src = _approved_source(source_id="src_lock_pipe")
    reg, snap, ext, cand, runs, locks, aud, sch, fb = _make_isolated_env(tmp_path, sources=[src])
    kw = _cols_kwargs(reg, snap, ext, cand, locks, aud, sch, fb, tmp_path, runs=runs)

    # 1. Direct lock renewal succeeds when owner matches & unexpired; fails after expiry or takeover
    t0 = datetime.datetime(2026, 12, 11, 12, 0, 0, tzinfo=datetime.timezone.utc)
    l1 = collector_locks.acquire_collector_lock("stage2b_source:src_lock_pipe", owner_token="w1", ttl_seconds=60, lock_col=locks, now_dt=t0)
    assert l1 is not None
    # Contention returns skipped_source_locked
    busy = intelligence_pipeline.process_approved_source(
        src,
        transport=httpx.MockTransport(lambda _r: httpx.Response(200)),
        lock_now_fn=lambda: t0 + datetime.timedelta(seconds=5),
        **_cols_kwargs(reg, snap, ext, cand, locks, aud, sch, fb, tmp_path),
    )
    assert busy["collection_status"] == "skipped_source_locked"

    # Renew succeeds at t0 + 40s extending expiry to t0 + 100s
    renewed = collector_locks.renew_collector_lock(
        "stage2b_source:src_lock_pipe",
        "w1",
        ttl_seconds=60,
        lock_col=locks,
        now_dt=t0 + datetime.timedelta(seconds=40),
    )
    assert renewed is not None
    # Wrong owner cannot renew
    assert collector_locks.renew_collector_lock(
        "stage2b_source:src_lock_pipe",
        "intruder",
        ttl_seconds=60,
        lock_col=locks,
        now_dt=t0 + datetime.timedelta(seconds=50),
    ) is None
    # Past expiry at t0 + 101s -> renewal fails (stale worker cannot revive expired lease)
    assert collector_locks.renew_collector_lock(
        "stage2b_source:src_lock_pipe",
        "w1",
        ttl_seconds=60,
        lock_col=locks,
        now_dt=t0 + datetime.timedelta(seconds=101),
    ) is None
    collector_locks.release_collector_lock("stage2b_source:src_lock_pipe", "w1", lock_col=locks)

    # 2. Lease loss mid-pipeline (clock expires between collection & extraction -> aborts safely, zero extraction written)
    sim_dt = {"now": t0}

    def _slow_fetch_losing_lease(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        # Simulate slow fetch advancing past 30s lock TTL
        sim_dt["now"] += datetime.timedelta(seconds=45)
        return httpx.Response(200, headers={"Content-Type": "text/html"}, text="<html><body><main><p>Slow response</p></main></body></html>")

    out_lost = intelligence_pipeline.process_approved_source(
        src,
        transport=httpx.MockTransport(_slow_fetch_losing_lease),
        source_lock_ttl_seconds=30,
        lock_now_fn=lambda: sim_dt["now"],
        **_cols_kwargs(reg, snap, ext, cand, locks, aud, sch, fb, tmp_path),
    )
    assert out_lost["collection_status"] == "lease_lost"
    assert ext.count_documents({}) == 0

    # 3. Concurrent batch and direct calls on two threads coordinate on per-source lock safely
    reg2, snap2, ext2, cand2, runs2, locks2, aud2, sch2, fb2 = _make_isolated_env(
        tmp_path / "conc", sources=[_approved_source(source_id="src_c1")]
    )
    barrier = threading.Barrier(2)
    res_list: List[Dict[str, Any]] = []
    rlock = threading.Lock()

    def _t_handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(200, headers={"Content-Type": "text/html"}, text="<html><body><main><p>Concurrent test scheme page content.</p></main></body></html>")

    def _worker_direct():
        barrier.wait()
        out = intelligence_pipeline.process_approved_source(
            reg2.find_one({"source_id": "src_c1"}),
            transport=httpx.MockTransport(_t_handler),
            **_cols_kwargs(reg2, snap2, ext2, cand2, locks2, aud2, sch2, fb2, tmp_path / "conc"),
        )
        with rlock:
            res_list.append(out)

    ta = threading.Thread(target=_worker_direct)
    tb = threading.Thread(target=_worker_direct)
    ta.start()
    tb.start()
    ta.join(timeout=5.0)
    tb.join(timeout=5.0)
    statuses = sorted(r["collection_status"] for r in res_list)
    assert statuses == ["collected", "skipped_source_locked"]
    assert ext2.count_documents({}) == 1


def test_batch_isolation_lease_loss_and_shared_pacing(tmp_path):
    s_bad = _approved_source(source_id="src_bad", url="https://bad.gov.in/fail", domain="bad.gov.in")
    s_ok1 = _approved_source(source_id="src_ok1", url="https://good.gov.in/s1", domain="good.gov.in", scheme_ids=["sch_good_1"])
    s_ok2 = _approved_source(source_id="src_ok2", url="https://good.gov.in/s2", domain="good.gov.in", scheme_ids=["sch_good_2"])
    reg, snap, ext, cand, runs, locks, aud, sch, fb = _make_isolated_env(tmp_path, sources=[s_bad, s_ok1, s_ok2])

    robots_hits = {"good.gov.in": 0}
    sim_t = {"val": 5000.0}

    def _adv_sleep(secs: float):
        sim_t["val"] += secs

    def _handler(req: httpx.Request):
        host = req.url.host
        if host == "bad.gov.in":
            if req.url.path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nAllow: /\n")
            return httpx.Response(503, text="Upstream Down")
        if req.url.path == "/robots.txt":
            robots_hits["good.gov.in"] += 1
            return httpx.Response(200, text="User-agent: *\nAllow: /\nCrawl-delay: 6\n")
        return httpx.Response(200, headers={"Content-Type": "text/html"}, content=f"<html><body><main><p>Benefit Rs. 1,000 per month for {req.url.path}</p></main></body></html>".encode("utf-8"))

    batch_out = intelligence_pipeline.run_intelligence_pipeline_batch(
        limit=10,
        transport=httpx.MockTransport(_handler),
        sleep_fn=_adv_sleep,
        clock_fn=lambda: sim_t["val"],
        registry_col=reg,
        snapshot_col=snap,
        extraction_col=ext,
        candidate_col=cand,
        schemes_col=sch,
        free_benefits_col=fb,
        run_col=runs,
        lock_col=locks,
        audit_col=aud,
        snapshot_dir=tmp_path / "batch_snaps",
    )
    assert batch_out["status"] == "completed_with_errors"
    assert batch_out["sources_attempted"] == 3
    assert batch_out["sources_failed"] == 1
    assert batch_out["baselines_established"] == 2
    assert robots_hits["good.gov.in"] == 1
    assert aud.count_documents({"action": "intelligence_batch_completed"}) == 1

    # Batch lease loss mid-batch halts remaining sources cleanly
    for sid in ("src_bad", "src_ok1", "src_ok2"):
        reg.update_one({"source_id": sid}, {"$set": {"next_check_at": "2020-01-01T00:00:00Z", "backoff_until": None}})
    sim_dt = {"now": datetime.datetime(2026, 12, 11, 14, 0, 0, tzinfo=datetime.timezone.utc)}

    def _slow_batch_handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        sim_dt["now"] += datetime.timedelta(seconds=40)
        return httpx.Response(304)

    batch_lost = intelligence_pipeline.run_intelligence_pipeline_batch(
        limit=10,
        ttl_seconds=25,
        transport=httpx.MockTransport(_slow_batch_handler),
        lock_now_fn=lambda: sim_dt["now"],
        **_cols_kwargs(reg, snap, ext, cand, locks, aud, sch, fb, tmp_path, runs=runs),
    )
    assert batch_lost["status"] == "lease_lost"
    assert batch_lost["sources_attempted"] == 1


# ---------------------------------------------------------------------------
# 10-12: Dry-run non-mutation, Mongo readiness fail-closed, audit failure & 169 seeds
# ---------------------------------------------------------------------------

def test_genuine_dry_run_non_mutation_and_seed_disabled_safety(tmp_path):
    src = _approved_source(source_id="src_dry_01")
    reg, snap, ext, cand, runs, locks, aud, sch, fb = _make_isolated_env(tmp_path, sources=[src])
    net_calls = {"n": 0}
    kw = _cols_kwargs(reg, snap, ext, cand, locks, aud, sch, fb, tmp_path, runs=runs)

    dry_single = intelligence_pipeline.process_approved_source(
        src,
        dry_run=True,
        transport=httpx.MockTransport(lambda _r: net_calls.__setitem__("n", net_calls["n"] + 1) or httpx.Response(200)),
        registry_col=reg,
        snapshot_col=snap,
        extraction_col=ext,
        candidate_col=cand,
        lock_col=locks,
        audit_col=aud,
        schemes_col=sch,
        free_benefits_col=fb,
        snapshot_dir=tmp_path / "dry_snaps",
    )
    dry_batch = intelligence_pipeline.run_intelligence_pipeline_batch(
        dry_run=True,
        limit=10,
        transport=httpx.MockTransport(lambda _r: net_calls.__setitem__("n", net_calls["n"] + 1) or httpx.Response(200)),
        **kw,
    )
    assert net_calls["n"] == 0
    assert dry_single["dry_run"] is True and dry_single["collection_status"] == "skipped_dry_run"
    assert "http_collection" in dry_single["skipped_stages"]
    assert dry_batch["status"] == "completed_dry_run" and dry_batch["dry_run"] is True
    assert snap.count_documents({}) == 0
    assert ext.count_documents({}) == 0
    assert cand.count_documents({}) == 0
    assert runs.count_documents({}) == 0
    assert locks.count_documents({}) == 0
    assert aud.count_documents({}) == 0
    assert not (tmp_path / "dry_snaps").exists()

    # All 169 seeded sources remain disabled & pending_access_check -> 0 attempts in batch run
    seed_reg = InMemoryMongoCollection(tmp_path / "seed_reg.json", primary_key="source_id")
    seed_aud = InMemoryMongoCollection(tmp_path / "seed_aud.json", primary_key="audit_id")
    source_discovery.seed_source_registry_if_missing(col=seed_reg, audit_col=seed_aud, record_audit=False)
    seed_batch = intelligence_pipeline.run_intelligence_pipeline_batch(
        limit=200,
        transport=httpx.MockTransport(lambda _r: net_calls.__setitem__("n", net_calls["n"] + 1) or httpx.Response(200)),
        registry_col=seed_reg,
        snapshot_col=snap,
        extraction_col=ext,
        candidate_col=cand,
        run_col=runs,
        lock_col=locks,
        audit_col=seed_aud,
        snapshot_dir=tmp_path / "seed_snaps",
    )
    assert net_calls["n"] == 0
    assert seed_batch["status"] == "completed"
    assert seed_batch["sources_attempted"] == 0


def test_mongo_index_unready_fails_closed_and_audit_failures_surface(tmp_path, monkeypatch):
    src = _approved_source(source_id="src_idx_fail")
    reg, _s, _e, _c, runs, locks, aud, sch, fb = _make_isolated_env(tmp_path, sources=[src])

    class _DummyRealCol:
        pass

    monkeypatch.setattr(intelligence_pipeline, "is_mongodb_active", lambda: True)
    monkeypatch.setattr(intelligence_pipeline, "is_snapshot_unique_index_ready", lambda: True)
    monkeypatch.setattr(intelligence_pipeline, "is_extracted_docs_unique_index_ready", lambda: True)
    monkeypatch.setattr(intelligence_pipeline, "is_candidate_updates_unique_index_ready", lambda: False)
    monkeypatch.setattr(intelligence_pipeline, "get_candidate_updates_unique_index_error", lambda: "candidate index missing")

    with pytest.raises(IntelligencePipelineError, match="candidate index missing"):
        intelligence_pipeline.process_approved_source(
            src,
            transport=httpx.MockTransport(lambda _r: httpx.Response(200)),
            registry_col=reg,
            snapshot_col=_DummyRealCol(),
            extraction_col=_DummyRealCol(),
            candidate_col=_DummyRealCol(),
            lock_col=locks,
            audit_col=aud,
            schemes_col=sch,
            free_benefits_col=fb,
        )
    monkeypatch.undo()

    # Audit failure during extraction or baseline orchestration surfaces cleanly without silent swallowing
    reg2, snap2, ext2, cand2, runs2, locks2, _aud2, sch2, fb2 = _make_isolated_env(tmp_path / "audf", sources=[src])

    class _FailingAudit:
        def __init__(self, fail_on_action: Optional[str] = None):
            self.fail_on_action = fail_on_action

        def insert_one(self, doc):
            if self.fail_on_action is None or doc.get("action") == self.fail_on_action:
                raise RuntimeError("Audit DB unavailable")

    def _ok_handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(200, headers={"Content-Type": "text/html"}, text="<html><body><main><p>Benefit Rs. 500 per month</p></main></body></html>")

    with pytest.raises((IntelligencePipelineError, DocumentExtractionError), match="Audit persistence failed"):
        intelligence_pipeline.process_approved_source(
            src,
            transport=httpx.MockTransport(_ok_handler),
            registry_col=reg2,
            snapshot_col=snap2,
            extraction_col=ext2,
            candidate_col=cand2,
            lock_col=locks2,
            audit_col=_FailingAudit(fail_on_action=None),
            schemes_col=sch2,
            free_benefits_col=fb2,
            snapshot_dir=tmp_path / "audf_snaps",
            sleep_fn=lambda _s: None,
        )

    reg3, snap3, ext3, cand3, _runs3, locks3, _aud3, sch3, fb3 = _make_isolated_env(tmp_path / "audf2", sources=[src])
    with pytest.raises(IntelligencePipelineError, match="Audit persistence failed"):
        intelligence_pipeline.process_approved_source(
            src,
            transport=httpx.MockTransport(_ok_handler),
            registry_col=reg3,
            snapshot_col=snap3,
            extraction_col=ext3,
            candidate_col=cand3,
            lock_col=locks3,
            audit_col=_FailingAudit(fail_on_action="intelligence_source_processed"),
            schemes_col=sch3,
            free_benefits_col=fb3,
            snapshot_dir=tmp_path / "audf2_snaps",
            sleep_fn=lambda _s: None,
        )
