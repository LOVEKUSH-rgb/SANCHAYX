"""Focused Stage 2B.1 tests: SSRF/DNS-pinned HTTP collector, robots/rate-limiting, snapshots, and atomic locks."""

import contextlib
import copy
import datetime
import gzip
import json
import os
import socket
import ssl
import sys
import threading
from pathlib import Path
from typing import Any, Dict, List

import httpcore
import httpx
import pytest
from pydantic import ValidationError
from pymongo.errors import DuplicateKeyError

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import app.database as db_mod
from app.database import InMemoryMongoCollection, MongoDatabaseWrapper
from app.schemas_intelligence import SourceAccessPolicy
from app.services import collector_locks, snapshot_store, source_collector, source_discovery, source_registry
from app.services.snapshot_store import MAX_HTML_BYTES, MAX_PDF_BYTES, SnapshotSizeLimitError, SnapshotStorageError
from app.services.source_collector import (
    ContentTypeRejectedError,
    DomainRateLimiter,
    PinnedPublicIPSyncBackend,
    RobotsPolicyCache,
    SSRFSafeHTTPTransport,
    SSRFBlockedError,
    SourceIneligibleError,
    verify_transport_compatibility,
)


def _approved_source(
    source_id: str = "src_in_test_001",
    url: str = "https://example.gov.in/schemes/ppf",
    domain: str = "example.gov.in",
    method: str = "http_html",
    **extra,
) -> Dict[str, Any]:
    base = {
        "source_id": source_id,
        "source_name": "Approved Example Ministry Page",
        "jurisdiction": {"level": "central", "code": "IN", "name": "All India"},
        "official_domain": domain,
        "source_url": url,
        "source_type": "scheme_page",
        "collection_method": method,
        "associated_scheme_ids": ["ppf_001"],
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
    base.update(extra)
    return base


def _seed_isolated_registry(tmp_path: Path, source: Dict[str, Any]):
    reg = InMemoryMongoCollection(tmp_path / "source_registry.json", primary_key="source_id")
    snap = InMemoryMongoCollection(tmp_path / "source_snapshots.json", primary_key="snapshot_id")
    aud = InMemoryMongoCollection(tmp_path / "audit_logs.json", primary_key="audit_id")
    runs = InMemoryMongoCollection(tmp_path / "collector_runs.json", primary_key="run_id")
    locks = InMemoryMongoCollection(tmp_path / "collector_locks.json", primary_key="lock_id", enforce_unique_key=True)
    reg.insert_one(source)
    return reg, snap, aud, runs, locks


# ---------------------------------------------------------------------------
# 1-3: Strict source eligibility gate & URL/domain checks (no network requests)
# ---------------------------------------------------------------------------

def test_ineligible_sources_make_zero_network_requests(tmp_path):
    called = {"count": 0}

    def _forbidden_handler(_req):
        called["count"] += 1
        return httpx.Response(200, text="<html>should never fetch</html>")

    transport = httpx.MockTransport(_forbidden_handler)

    cases = [
        _approved_source(enabled=False),
        _approved_source(access_policy={"verification_state": "pending_access_check", "crawl_allowed": False}),
        _approved_source(access_policy={"verification_state": "approved_for_collection", "crawl_allowed": False}),
        _approved_source(method="manual_only"),
    ]
    for src in cases:
        with pytest.raises(SourceIneligibleError):
            source_collector.collect_approved_source(
                src,
                transport=transport,
                snapshot_dir=tmp_path / "snaps",
                persist_artifact=False,
            )

    bad_url_src = _approved_source(url="https://user:pass@example.gov.in/schemes")
    with pytest.raises(SSRFBlockedError):
        source_collector.collect_approved_source(
            bad_url_src,
            transport=transport,
            snapshot_dir=tmp_path / "snaps",
            persist_artifact=False,
        )

    assert called["count"] == 0


# ---------------------------------------------------------------------------
# 4-6 & 9: DNS private-IP rejection, DNS rebinding, peer IP check & TLS checks
# ---------------------------------------------------------------------------

def test_pinned_ip_backend_rejects_private_ips_and_prevents_dns_rebinding(monkeypatch):
    # Reject private, loopback, link-local, multicast, and IPv4-mapped loopback DNS answers
    unsafe_ips = ["127.0.0.1", "10.0.0.8", "172.16.0.4", "192.168.1.50", "169.254.169.254", "::1", "::ffff:127.0.0.1"]
    for bad_ip in unsafe_ips:
        backend = PinnedPublicIPSyncBackend(
            resolve_fn=lambda _h, _p, *_a, ip=bad_ip: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443))]
        )
        with pytest.raises(SSRFBlockedError):
            backend.connect_tcp("example.gov.in", 443)

    # Mixed answer [public, loopback] must still fail closed
    mixed_backend = PinnedPublicIPSyncBackend(
        resolve_fn=lambda _h, _p, *_a: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443)),
        ]
    )
    with pytest.raises(SSRFBlockedError):
        mixed_backend.connect_tcp("example.gov.in", 443)

    # DNS rebinding simulation: call #1 returns global IP 93.184.216.34; call #2 would return 127.0.0.1.
    # PinnedPublicIPSyncBackend must resolve ONCE and call super().connect_tcp directly with '93.184.216.34'.
    dns_calls = {"count": 0}
    tcp_targets: List[str] = []

    def _rebinding_dns(_h, _p, *_a):
        dns_calls["count"] += 1
        if dns_calls["count"] == 1:
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))]

    class _FakeStream:
        def __init__(self, peer_ip: str):
            self._peer_ip = peer_ip
            self.closed = False

        def get_extra_info(self, key: str):
            if key == "server_addr":
                return (self._peer_ip, 443)
            return None

        def close(self):
            self.closed = True

    rebind_backend = PinnedPublicIPSyncBackend(resolve_fn=_rebinding_dns)
    monkeypatch.setattr(
        httpcore._backends.sync.SyncBackend,
        "connect_tcp",
        lambda _self, host, port, **_kw: tcp_targets.append(host) or _FakeStream(host),
    )

    stream = rebind_backend.connect_tcp("example.gov.in", 443)
    assert dns_calls["count"] == 1
    assert tcp_targets == ["93.184.216.34"]
    assert stream.get_extra_info("server_addr") == ("93.184.216.34", 443)

    # Peer IP verification rejects & closes stream if connected peer turns out non-public
    bad_peer_stream = _FakeStream("127.0.0.1")
    monkeypatch.setattr(
        httpcore._backends.sync.SyncBackend,
        "connect_tcp",
        lambda _self, host, port, **_kw: bad_peer_stream,
    )
    bad_peer_backend = PinnedPublicIPSyncBackend(
        resolve_fn=lambda _h, _p, *_a: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
    )
    with pytest.raises(SSRFBlockedError, match="non-public"):
        bad_peer_backend.connect_tcp("example.gov.in", 443)
    assert bad_peer_stream.closed is True


def test_tls_hostname_and_cert_verification_remain_enabled():
    transport = SSRFSafeHTTPTransport()
    try:
        ssl_ctx = transport._pool._ssl_context
        assert isinstance(ssl_ctx, ssl.SSLContext)
        assert ssl_ctx.verify_mode == ssl.CERT_REQUIRED
        assert ssl_ctx.check_hostname is True
    finally:
        transport.close()


# ---------------------------------------------------------------------------
# 7-8: Redirect revalidation & limits
# ---------------------------------------------------------------------------

def test_redirect_revalidation_and_limits(tmp_path):
    src = _approved_source()
    reg, snap, aud, runs, locks = _seed_isolated_registry(tmp_path, src)

    # 1. Valid same-domain redirect succeeds (<= 3 hops)
    def _valid_redirect_handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if req.url.path == "/schemes/ppf":
            return httpx.Response(302, headers={"Location": "https://www.example.gov.in/schemes/ppf-v2"})
        if req.url.path == "/schemes/ppf-v2":
            return httpx.Response(200, headers={"Content-Type": "text/html"}, text="<html><body>PPF</body></html>")
        return httpx.Response(404)

    res = source_collector.collect_approved_source(
        src,
        transport=httpx.MockTransport(_valid_redirect_handler),
        registry_col=reg,
        snapshot_col=snap,
        audit_col=aud,
        snapshot_dir=tmp_path / "snaps",
        sleep_fn=lambda _s: None,
    )
    assert res["status"] == "collected"
    assert res["final_url"] == "https://www.example.gov.in/schemes/ppf-v2"

    # 2. Redirect to private IP or unrelated domain rejected
    for bad_target in [
        "http://169.254.169.254/latest/meta-data/",
        "http://127.0.0.1:8080/internal",
        "https://attacker.com/phish",
    ]:
        def _bad_redir(req: httpx.Request, target=bad_target):
            if req.url.path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nAllow: /\n")
            return httpx.Response(302, headers={"Location": target})

        with pytest.raises(SSRFBlockedError):
            source_collector.collect_approved_source(
                _approved_source(),
                transport=httpx.MockTransport(_bad_redir),
                registry_col=reg,
                snapshot_col=snap,
                audit_col=aud,
                persist_artifact=False,
                sleep_fn=lambda _s: None,
            )

    # 3. Redirect loop & >3 redirects rejected
    def _excess_redir(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        hop = req.url.path.split("/")[-1]
        return httpx.Response(302, headers={"Location": f"https://example.gov.in/hop/{hop}x"})

    with pytest.raises(SSRFBlockedError, match="maximum redirects"):
        source_collector.collect_approved_source(
            _approved_source(),
            transport=httpx.MockTransport(_excess_redir),
            registry_col=reg,
            snapshot_col=snap,
            audit_col=aud,
            persist_artifact=False,
            sleep_fn=lambda _s: None,
        )


# ---------------------------------------------------------------------------
# 10-12: Response byte caps, timeouts, retries & content-type validation
# ---------------------------------------------------------------------------

def test_response_byte_caps_content_type_and_timeout_retries(tmp_path):
    src = _approved_source()
    reg, snap, aud, _runs, _locks = _seed_isolated_registry(tmp_path, src)

    # Disallowed Content-Type for http_html
    def _wrong_ct(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(200, headers={"Content-Type": "application/pdf"}, content=b"%PDF-1.4")

    with pytest.raises(ContentTypeRejectedError):
        source_collector.collect_approved_source(
            src,
            transport=httpx.MockTransport(_wrong_ct),
            registry_col=reg,
            snapshot_col=snap,
            audit_col=aud,
            persist_artifact=False,
            sleep_fn=lambda _s: None,
        )

    # Oversized HTML streamed without Content-Length (> 2 MB) rejected cleanly
    oversized_bytes = b"a" * (MAX_HTML_BYTES + 1024)

    def _oversized_stream(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(200, headers={"Content-Type": "text/html"}, content=oversized_bytes)

    with pytest.raises(SnapshotSizeLimitError):
        source_collector.collect_approved_source(
            src,
            transport=httpx.MockTransport(_oversized_stream),
            registry_col=reg,
            snapshot_col=snap,
            audit_col=aud,
            persist_artifact=False,
            sleep_fn=lambda _s: None,
        )

    # Timeout retries bounded to MAX_RETRY_COUNT (2 retries = 3 total attempts)
    attempts = {"count": 0}
    sleep_calls: List[float] = []
    sim_clock = {"t": 1000.0}

    def _advancing_sleep(secs: float):
        sleep_calls.append(secs)
        sim_clock["t"] += secs

    def _always_timeout(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        attempts["count"] += 1
        raise httpx.ReadTimeout("Simulated read timeout")

    out = source_collector.collect_approved_source(
        src,
        transport=httpx.MockTransport(_always_timeout),
        registry_col=reg,
        snapshot_col=snap,
        audit_col=aud,
        persist_artifact=False,
        sleep_fn=_advancing_sleep,
        clock_fn=lambda: sim_clock["t"],
        jitter_fn=lambda _a, _b: 0.25,
    )
    assert out["status"] == "network_error"
    assert attempts["count"] == 3
    retry_backoffs = [s for s in sleep_calls if s in (1.25, 2.25)]
    assert retry_backoffs == [1.25, 2.25]


# ---------------------------------------------------------------------------
# 13-15: robots.txt disallow, robots unavailable conservative fail, domain delay
# ---------------------------------------------------------------------------

def test_robots_disallow_unavailable_and_per_domain_delay(tmp_path):
    src = _approved_source()
    reg, snap, aud, _runs, _locks = _seed_isolated_registry(tmp_path, src)

    # Disallow blocks target fetch cleanly
    target_hits = {"count": 0}

    def _disallow_handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /schemes/\n")
        target_hits["count"] += 1
        return httpx.Response(200, headers={"Content-Type": "text/html"}, text="<html>ok</html>")

    res_dis = source_collector.collect_approved_source(
        src,
        transport=httpx.MockTransport(_disallow_handler),
        registry_col=reg,
        snapshot_col=snap,
        audit_col=aud,
        persist_artifact=False,
        sleep_fn=lambda _s: None,
    )
    assert res_dis["status"] == "robots_disallowed"
    assert target_hits["count"] == 0

    # robots.txt unavailable (503) refuses crawling conservatively
    def _robots_unavailable(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(503, text="Unavailable")
        target_hits["count"] += 1
        return httpx.Response(200, headers={"Content-Type": "text/html"}, text="<html>ok</html>")

    res_unavail = source_collector.collect_approved_source(
        src,
        transport=httpx.MockTransport(_robots_unavailable),
        registry_col=reg,
        snapshot_col=snap,
        audit_col=aud,
        persist_artifact=False,
        sleep_fn=lambda _s: None,
    )
    assert res_unavail["status"] == "robots_unavailable"
    assert target_hits["count"] == 0

    # DomainRateLimiter enforces minimum >= 5s or Crawl-delay across sequential calls
    now_t = {"val": 100.0}
    sleeps: List[float] = []

    def _fake_sleep(secs: float):
        sleeps.append(secs)
        now_t["val"] += secs

    limiter = DomainRateLimiter(clock_fn=lambda: now_t["val"], sleep_fn=_fake_sleep)
    assert limiter.wait_if_needed("example.gov.in", 2.0) == 0.0
    now_t["val"] += 1.0  # only 1s elapsed, floor is 5s -> waits 4s
    assert limiter.wait_if_needed("example.gov.in", 2.0) == 4.0
    assert sleeps == [4.0]


# ---------------------------------------------------------------------------
# 16-19: ETag/Last-Modified, 304, 429+Retry-After, 5xx & 403/404 handling
# ---------------------------------------------------------------------------

def test_conditional_304_429_5xx_403_and_404_handling(tmp_path):
    src = _approved_source(etag='"etag-1"', last_modified="Wed, 10 Dec 2026 00:00:00 GMT")
    reg, snap, aud, _runs, _locks = _seed_isolated_registry(tmp_path, src)
    seen_headers: Dict[str, str] = {}

    def _handler_304(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        seen_headers.update(dict(req.headers))
        return httpx.Response(304, headers={"ETag": '"etag-1"'})

    res_304 = source_collector.collect_approved_source(
        src,
        transport=httpx.MockTransport(_handler_304),
        registry_col=reg,
        snapshot_col=snap,
        audit_col=aud,
        persist_artifact=False,
        sleep_fn=lambda _s: None,
    )
    assert res_304["status"] == "not_modified"
    assert seen_headers.get("if-none-match") == '"etag-1"'
    assert seen_headers.get("if-modified-since") == "Wed, 10 Dec 2026 00:00:00 GMT"
    assert snap.count_documents({}) == 0

    # 429 sets bounded Retry-After backoff
    res_429 = source_collector.collect_approved_source(
        src,
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, text="User-agent: *\nAllow: /\n")
            if r.url.path == "/robots.txt"
            else httpx.Response(429, headers={"Retry-After": "99999"})
        ),
        registry_col=reg,
        snapshot_col=snap,
        audit_col=aud,
        persist_artifact=False,
        sleep_fn=lambda _s: None,
    )
    assert res_429["status"] == "rate_limited"
    assert res_429["retry_after_seconds"] == 3600
    assert reg.find_one({"source_id": src["source_id"]})["backoff_until"] is not None

    # 5xx recovers on retry #2
    s5_calls = {"n": 0}

    def _flaky_5xx(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        s5_calls["n"] += 1
        if s5_calls["n"] == 1:
            return httpx.Response(503, text="Retry later")
        return httpx.Response(200, headers={"Content-Type": "text/html", "ETag": '"etag-2"'}, text="<html>recovered</html>")

    res_5xx = source_collector.collect_approved_source(
        src,
        transport=httpx.MockTransport(_flaky_5xx),
        registry_col=reg,
        snapshot_col=snap,
        audit_col=aud,
        snapshot_dir=tmp_path / "snaps",
        sleep_fn=lambda _s: None,
    )
    assert res_5xx["status"] == "collected"
    assert s5_calls["n"] == 2

    # 403 downgrades source to manual_only & disabled without bypassing
    res_403 = source_collector.collect_approved_source(
        src,
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, text="User-agent: *\nAllow: /\n")
            if r.url.path == "/robots.txt"
            else httpx.Response(403, text="Forbidden")
        ),
        registry_col=reg,
        snapshot_col=snap,
        audit_col=aud,
        persist_artifact=False,
        sleep_fn=lambda _s: None,
    )
    assert res_403["status"] == "blocked_forbidden"
    updated_src = reg.find_one({"source_id": src["source_id"]})
    assert updated_src["enabled"] is False
    assert updated_src["access_policy"]["verification_state"] == "manual_only"
    assert aud.count_documents({"action": "source_marked_manual_only"}) == 1

    # Re-enable fresh source for 404 assertion inside this suite as well
    src_404 = _approved_source(source_id="src_in_404_check")
    reg.insert_one(src_404)
    res_404 = source_collector.collect_approved_source(
        src_404,
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, text="User-agent: *\nAllow: /\n")
            if r.url.path == "/robots.txt"
            else httpx.Response(404, text="Not Found")
        ),
        registry_col=reg,
        snapshot_col=snap,
        audit_col=aud,
        persist_artifact=False,
        sleep_fn=lambda _s: None,
    )
    assert res_404["status"] == "unavailable"
    assert res_404["http_status"] == 404
    assert reg.find_one({"source_id": "src_in_404_check"})["backoff_until"] is not None


# ---------------------------------------------------------------------------
# 20-21: Snapshot deduplication & storage failure cleanup
# ---------------------------------------------------------------------------

def test_snapshot_deduplication_pdf_safety_and_failure_cleanup(tmp_path):
    snap_col = InMemoryMongoCollection(tmp_path / "snaps.json", primary_key="snapshot_id")
    snap_dir = tmp_path / "artifacts"

    first = snapshot_store.save_snapshot(
        source_id="src_1",
        source_url="https://example.gov.in/doc.pdf",
        final_url="https://example.gov.in/doc.pdf",
        http_status=200,
        content_type="application/pdf",
        content_bytes=b"%PDF-1.4\n%binary-sample",
        collection_method="http_pdf",
        snapshot_col=snap_col,
        snapshot_dir=snap_dir,
    )
    second = snapshot_store.save_snapshot(
        source_id="src_1",
        source_url="https://example.gov.in/doc.pdf",
        final_url="https://example.gov.in/doc.pdf",
        http_status=200,
        content_type="application/pdf",
        content_bytes=b"%PDF-1.4\n%binary-sample",
        collection_method="http_pdf",
        snapshot_col=snap_col,
        snapshot_dir=snap_dir,
    )
    assert first["created"] is True
    assert first["snapshot"]["content_excerpt"] is None  # no PDF binary stored in metadata
    assert second["created"] is False and second["deduplicated"] is True
    assert snap_col.count_documents({}) == 1
    first_artifact = snap_dir / first["snapshot"]["storage_reference"]
    assert first_artifact.exists() and first_artifact.read_bytes() == b"%PDF-1.4\n%binary-sample"

    # Artifact-first contract: DB failure after artifact promotion preserves permanent artifact
    # without recording any false DB metadata or leaving .tmp files behind.
    class _FailingSnapCol:
        def __init__(self):
            self.docs: List[Dict[str, Any]] = []

        def find_one(self, _q):
            return None

        def insert_one(self, _doc):
            raise RuntimeError("DB insert failed")

    fail_col = _FailingSnapCol()
    with pytest.raises(SnapshotStorageError):
        snapshot_store.save_snapshot(
            source_id="src_fail",
            source_url="https://example.gov.in/a",
            final_url="https://example.gov.in/a",
            http_status=200,
            content_type="text/html",
            content_bytes=b"<html>sample</html>",
            snapshot_col=fail_col,
            snapshot_dir=snap_dir,
        )
    assert fail_col.docs == []
    assert any((snap_dir / "src_fail").glob("*.html"))
    assert list((snap_dir / "src_fail").glob("*.tmp")) == []


# ---------------------------------------------------------------------------
# 22-25: Atomic lock behavior (MongoDB-compatible & JSON fallback concurrency)
# ---------------------------------------------------------------------------

def test_atomic_locks_concurrency_expiry_and_owner_release(tmp_path):
    # 1. JSON fallback atomic lock under concurrent threads
    lock_col = InMemoryMongoCollection(tmp_path / "locks.json", primary_key="lock_id", enforce_unique_key=True)
    results: List[Any] = []
    barrier = threading.Barrier(6)

    def _worker(idx: int):
        barrier.wait()
        lease = collector_locks.acquire_collector_lock(
            "global_test_lock",
            owner_token=f"worker-{idx}",
            ttl_seconds=600,
            lock_col=lock_col,
        )
        results.append(lease)

    threads = [threading.Thread(target=_worker, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    winners = [r for r in results if r is not None]
    assert len(winners) == 1
    winner = winners[0]

    # Second explicit acquisition fails and does not overwrite owner
    assert collector_locks.acquire_collector_lock("global_test_lock", owner_token="intruder", lock_col=lock_col) is None
    assert lock_col.find_one({"lock_id": "global_test_lock"})["owner_token"] == winner.owner_token

    # Wrong owner cannot release; correct owner releases cleanly
    assert collector_locks.release_collector_lock("global_test_lock", "intruder", lock_col=lock_col) is False
    assert collector_locks.release_collector_lock("global_test_lock", winner.owner_token, lock_col=lock_col) is True

    # Expired lock recovery
    t0 = datetime.datetime(2026, 12, 11, 10, 0, 0, tzinfo=datetime.timezone.utc)
    lease_old = collector_locks.acquire_collector_lock(
        "exp_lock",
        owner_token="old_worker",
        ttl_seconds=30,
        lock_col=lock_col,
        now_dt=t0,
    )
    assert lease_old is not None
    # Still active at t0 + 10s
    assert collector_locks.acquire_collector_lock(
        "exp_lock",
        owner_token="new_worker",
        ttl_seconds=30,
        lock_col=lock_col,
        now_dt=t0 + datetime.timedelta(seconds=10),
    ) is None
    # Expired at t0 + 31s -> acquired atomically by new_worker
    lease_new = collector_locks.acquire_collector_lock(
        "exp_lock",
        owner_token="new_worker",
        ttl_seconds=60,
        lock_col=lock_col,
        now_dt=t0 + datetime.timedelta(seconds=31),
    )
    assert lease_new is not None and lease_new.owner_token == "new_worker"

    # 2. Simulate MongoDB unique-index DuplicateKeyError on find_one_and_update when lock is unexpired
    class _FakeMongoLockCollection:
        def __init__(self):
            self.doc = {"lock_id": "mongo_lock", "owner_token": "active_owner", "expires_at": "2099-01-01T00:00:00+00:00"}

        def find_one_and_update(self, query, update, upsert=False, return_document=None):
            if query.get("expires_at", {}).get("$lte", "") >= self.doc["expires_at"]:
                self.doc = dict(update["$set"])
                return dict(self.doc)
            if upsert:
                raise DuplicateKeyError("E11000 duplicate key error on lock_id")
            return None

    fake_mongo = _FakeMongoLockCollection()
    assert collector_locks.acquire_collector_lock("mongo_lock", owner_token="challenger", lock_col=fake_mongo) is None
    assert fake_mongo.doc["owner_token"] == "active_owner"


# ---------------------------------------------------------------------------
# 26: End-to-end locked batch never enables pending sources or alters schemes
# ---------------------------------------------------------------------------

def test_batch_collector_skips_seeded_pending_sources_and_preserves_schemes(tmp_path):
    reg = InMemoryMongoCollection(tmp_path / "src_reg.json", primary_key="source_id")
    snap = InMemoryMongoCollection(tmp_path / "src_snaps.json", primary_key="snapshot_id")
    aud = InMemoryMongoCollection(tmp_path / "audits.json", primary_key="audit_id")
    runs = InMemoryMongoCollection(tmp_path / "runs.json", primary_key="run_id")
    locks = InMemoryMongoCollection(tmp_path / "locks.json", primary_key="lock_id", enforce_unique_key=True)
    schemes = InMemoryMongoCollection(
        tmp_path / "schemes.json",
        default_master=Path(backend_dir) / "data" / "master_schemes.json",
        primary_key="scheme_id",
    )

    source_discovery.seed_source_registry_if_missing(col=reg, audit_col=aud, record_audit=False)
    schemes_before = copy.deepcopy(list(schemes.find({})))
    hits = {"count": 0}

    run_summary = source_collector.run_due_collection_batch(
        limit=50,
        transport=httpx.MockTransport(lambda _r: hits.__setitem__("count", hits["count"] + 1) or httpx.Response(200)),
        registry_col=reg,
        snapshot_col=snap,
        run_col=runs,
        lock_col=locks,
        audit_col=aud,
        snapshot_dir=tmp_path / "artifacts",
    )

    assert hits["count"] == 0  # all 169 seeded sources remain disabled/pending_access_check
    assert run_summary["status"] == "completed"
    assert run_summary["sources_attempted"] == 0
    assert list(schemes.find({})) == schemes_before


# ---------------------------------------------------------------------------
# 27+: Stage 2B.1 Targeted Security & Correctness Correction Tests
# ---------------------------------------------------------------------------

def test_http_404_and_410_handling_marks_degraded_without_discontinuing_schemes(tmp_path):
    src_404 = _approved_source(source_id="src_404", url="https://example.gov.in/missing")
    src_410 = _approved_source(source_id="src_410", url="https://example.gov.in/gone")
    reg, snap, aud, _runs, _locks = _seed_isolated_registry(tmp_path, src_404)
    reg.insert_one(src_410)

    def _handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if req.url.path == "/missing":
            return httpx.Response(404, text="Not Found")
        if req.url.path == "/gone":
            return httpx.Response(410, text="Gone")
        return httpx.Response(200, text="unexpected")

    res_404 = source_collector.collect_approved_source(
        src_404,
        transport=httpx.MockTransport(_handler),
        registry_col=reg,
        snapshot_col=snap,
        audit_col=aud,
        persist_artifact=False,
        sleep_fn=lambda _s: None,
    )
    res_410 = source_collector.collect_approved_source(
        src_410,
        transport=httpx.MockTransport(_handler),
        registry_col=reg,
        snapshot_col=snap,
        audit_col=aud,
        persist_artifact=False,
        sleep_fn=lambda _s: None,
    )

    assert res_404["status"] == "unavailable" and res_404["http_status"] == 404
    assert res_410["status"] == "unavailable" and res_410["http_status"] == 410
    assert reg.find_one({"source_id": "src_404"})["source_status"] == "degraded"
    assert reg.find_one({"source_id": "src_410"})["source_status"] == "degraded"
    assert reg.find_one({"source_id": "src_404"})["backoff_until"] is not None
    assert reg.find_one({"source_id": "src_410"})["backoff_until"] is not None
    assert snap.count_documents({}) == 0


def test_redirect_loop_https_downgrade_and_unexpected_port_hardening(tmp_path):
    src = _approved_source()
    reg, snap, aud, _runs, _locks = _seed_isolated_registry(tmp_path, src)

    # 1. Explicit A -> B -> A loop within MAX_REDIRECTS (2 hops)
    def _loop_handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if req.url.path == "/schemes/ppf":
            return httpx.Response(302, headers={"Location": "https://example.gov.in/schemes/b"})
        if req.url.path == "/schemes/b":
            return httpx.Response(302, headers={"Location": "https://example.gov.in/schemes/ppf"})
        return httpx.Response(404)

    with pytest.raises(SSRFBlockedError, match="Redirect loop"):
        source_collector.collect_approved_source(
            src,
            transport=httpx.MockTransport(_loop_handler),
            registry_col=reg,
            snapshot_col=snap,
            audit_col=aud,
            persist_artifact=False,
            sleep_fn=lambda _s: None,
        )

    # 2. HTTPS -> HTTP redirect downgrade rejected
    def _downgrade_handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(301, headers={"Location": "http://example.gov.in/schemes/ppf"})

    with pytest.raises(SSRFBlockedError, match="downgrade"):
        source_collector.collect_approved_source(
            src,
            transport=httpx.MockTransport(_downgrade_handler),
            registry_col=reg,
            snapshot_col=snap,
            audit_col=aud,
            persist_artifact=False,
            sleep_fn=lambda _s: None,
        )

    # 3. Unexpected non-default port rejected unless explicitly authorized
    def _bad_port_handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(302, headers={"Location": "https://example.gov.in:8443/schemes/ppf"})

    with pytest.raises(SSRFBlockedError, match="port 8443"):
        source_collector.collect_approved_source(
            src,
            transport=httpx.MockTransport(_bad_port_handler),
            registry_col=reg,
            snapshot_col=snap,
            audit_col=aud,
            persist_artifact=False,
            sleep_fn=lambda _s: None,
        )

    # 4. Authorized port in access_policy is permitted on same-domain HTTPS redirect
    src_port = _approved_source(
        source_id="src_port_auth",
        access_policy={
            "verification_state": "approved_for_collection",
            "crawl_allowed": True,
            "min_delay_seconds": 5,
            "allowed_ports": [8443],
        },
    )
    reg.insert_one(src_port)

    def _auth_port_handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if req.url.port != 8443:
            return httpx.Response(302, headers={"Location": "https://example.gov.in:8443/schemes/ppf-v2"})
        return httpx.Response(200, headers={"Content-Type": "text/html"}, text="<html>port-ok</html>")

    ok_res = source_collector.collect_approved_source(
        src_port,
        transport=httpx.MockTransport(_auth_port_handler),
        registry_col=reg,
        snapshot_col=snap,
        audit_col=aud,
        persist_artifact=False,
        sleep_fn=lambda _s: None,
    )
    assert ok_res["status"] == "collected"
    assert ok_res["final_url"] == "https://example.gov.in:8443/schemes/ppf-v2"


def test_declared_content_length_gzip_bomb_and_pdf_15mb_caps(tmp_path):
    src_html = _approved_source(source_id="src_html_caps")
    src_pdf = _approved_source(source_id="src_pdf_caps", url="https://example.gov.in/doc.pdf", method="http_pdf")
    reg, snap, aud, _runs, _locks = _seed_isolated_registry(tmp_path, src_html)
    reg.insert_one(src_pdf)

    # 1. Declared Content-Length > 2 MB rejected cleanly
    class _ChunkedZeroStream(httpx.SyncByteStream):
        def __init__(self):
            self.iterated = False

        def __iter__(self):
            self.iterated = True
            yield b"should-not-read"

    probe_stream = _ChunkedZeroStream()
    with pytest.raises(SnapshotSizeLimitError, match="Declared Content-Length"):
        source_collector.collect_approved_source(
            src_html,
            transport=httpx.MockTransport(
                lambda r: httpx.Response(200, text="User-agent: *\nAllow: /\n")
                if r.url.path == "/robots.txt"
                else httpx.Response(
                    200,
                    headers={"Content-Type": "text/html", "Content-Length": str(MAX_HTML_BYTES + 1)},
                    stream=probe_stream,
                )
            ),
            registry_col=reg,
            snapshot_col=snap,
            audit_col=aud,
            persist_artifact=False,
            sleep_fn=lambda _s: None,
        )
    assert probe_stream.iterated is False

    # 2. Gzip expansion bomb: small compressed wire bytes (< 50 KB) expanding > 2 MB decoded raises SnapshotSizeLimitError
    raw_bomb = b"A" * (MAX_HTML_BYTES + 4096)
    gz_bomb = gzip.compress(raw_bomb)
    assert len(gz_bomb) < 50 * 1024

    with pytest.raises(SnapshotSizeLimitError, match="Streamed response exceeded"):
        source_collector.collect_approved_source(
            src_html,
            transport=httpx.MockTransport(
                lambda r: httpx.Response(200, text="User-agent: *\nAllow: /\n")
                if r.url.path == "/robots.txt"
                else httpx.Response(
                    200,
                    headers={"Content-Type": "text/html", "Content-Encoding": "gzip"},
                    content=gz_bomb,
                )
            ),
            registry_col=reg,
            snapshot_col=snap,
            audit_col=aud,
            persist_artifact=False,
            sleep_fn=lambda _s: None,
        )

    # 3. PDF 15 MB streaming cap rejects > MAX_PDF_BYTES (15 * 1024 * 1024)
    class _OversizedPdfStream(httpx.SyncByteStream):
        def __iter__(self):
            chunk = b"%PDF" + (b"0" * (1024 * 1024 - 4))
            for _ in range(15):
                yield chunk
            yield b"X" * 2048

    with pytest.raises(SnapshotSizeLimitError, match=str(MAX_PDF_BYTES)):
        source_collector.collect_approved_source(
            src_pdf,
            transport=httpx.MockTransport(
                lambda r: httpx.Response(200, text="User-agent: *\nAllow: /\n")
                if r.url.path == "/robots.txt"
                else httpx.Response(
                    200,
                    headers={"Content-Type": "application/pdf"},
                    stream=_OversizedPdfStream(),
                )
            ),
            registry_col=reg,
            snapshot_col=snap,
            audit_col=aud,
            persist_artifact=False,
            sleep_fn=lambda _s: None,
        )


def test_robots_404_cache_hit_cache_expiry_and_crawl_delay_propagation(tmp_path):
    src = _approved_source()
    reg, snap, aud, _runs, _locks = _seed_isolated_registry(tmp_path, src)

    # 1. robots.txt 404 allows collection & populates cache; subsequent call hits cache
    robots_hits = {"n": 0}
    sim_t = {"val": 5000.0}

    def _adv_sleep(secs: float):
        sim_t["val"] += secs

    def _robots_404_handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            robots_hits["n"] += 1
            return httpx.Response(404, text="Not Found")
        return httpx.Response(200, headers={"Content-Type": "text/html"}, text="<html>v1</html>")

    robots_cache = RobotsPolicyCache(ttl_seconds=86400, clock_fn=lambda: sim_t["val"])
    limiter = DomainRateLimiter(clock_fn=lambda: sim_t["val"], sleep_fn=_adv_sleep)

    r1 = source_collector.collect_approved_source(
        src,
        transport=httpx.MockTransport(_robots_404_handler),
        robots_cache=robots_cache,
        rate_limiter=limiter,
        registry_col=reg,
        snapshot_col=snap,
        audit_col=aud,
        persist_artifact=False,
        sleep_fn=_adv_sleep,
        clock_fn=lambda: sim_t["val"],
    )
    assert r1["status"] == "collected"
    assert robots_hits["n"] == 1

    # Cache hit before 24h expiry -> zero extra /robots.txt GETs
    sim_t["val"] += 100.0
    r2 = source_collector.collect_approved_source(
        src,
        transport=httpx.MockTransport(_robots_404_handler),
        robots_cache=robots_cache,
        rate_limiter=limiter,
        registry_col=reg,
        snapshot_col=snap,
        audit_col=aud,
        persist_artifact=False,
        sleep_fn=_adv_sleep,
        clock_fn=lambda: sim_t["val"],
    )
    assert r2["status"] == "deduplicated"
    assert robots_hits["n"] == 1

    # Cache expiry after 24h -> /robots.txt fetched again, Crawl-delay: 12 propagates to limiter
    sim_t["val"] += 86401.0
    recorded_sleeps: List[float] = []

    def _recording_sleep(secs: float):
        recorded_sleeps.append(secs)
        sim_t["val"] += secs

    limiter_exp = DomainRateLimiter(clock_fn=lambda: sim_t["val"], sleep_fn=_recording_sleep)

    def _robots_crawl_delay_handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            robots_hits["n"] += 1
            return httpx.Response(200, text="User-agent: *\nAllow: /\nCrawl-delay: 12\n")
        return httpx.Response(200, headers={"Content-Type": "text/html"}, text="<html>v2</html>")

    r3 = source_collector.collect_approved_source(
        src,
        transport=httpx.MockTransport(_robots_crawl_delay_handler),
        robots_cache=robots_cache,
        rate_limiter=limiter_exp,
        registry_col=reg,
        snapshot_col=snap,
        audit_col=aud,
        persist_artifact=False,
        sleep_fn=_recording_sleep,
        clock_fn=lambda: sim_t["val"],
    )
    assert r3["status"] == "collected"
    assert robots_hits["n"] == 2
    assert recorded_sleeps == [12.0]


def test_crawl_delay_not_counted_against_network_timeout(tmp_path):
    src = _approved_source()
    reg, snap, aud, _runs, _locks = _seed_isolated_registry(tmp_path, src)

    sim_t = {"val": 10000.0}
    recorded_sleeps: List[float] = []

    def _adv_sleep(secs: float):
        recorded_sleeps.append(secs)
        sim_t["val"] += secs

    # Crawl-delay: 45s exceeds default total_timeout (30s) if waits were charged to HTTP timeout
    def _crawl_delay_45_handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\nCrawl-delay: 45\n")
        sim_t["val"] += 2.0  # fast 2s network response
        return httpx.Response(200, headers={"Content-Type": "text/html"}, text="<html>ok-after-delay</html>")

    res = source_collector.collect_approved_source(
        src,
        transport=httpx.MockTransport(_crawl_delay_45_handler),
        registry_col=reg,
        snapshot_col=snap,
        audit_col=aud,
        persist_artifact=False,
        sleep_fn=_adv_sleep,
        clock_fn=lambda: sim_t["val"],
        total_timeout=30.0,
    )
    assert res["status"] == "collected"
    assert recorded_sleeps == [45.0]

    # Actual slow network streaming exceeding 30s active network budget STILL aborts as network timeout
    src_slow = _approved_source(source_id="src_slow_net", url="https://example.gov.in/slow")
    reg.insert_one(src_slow)

    def _slow_network_handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        sim_t["val"] += 31.0  # pure network latency > 30s
        return httpx.Response(200, headers={"Content-Type": "text/html"}, text="<html>too-slow</html>")

    out_slow = source_collector.collect_approved_source(
        src_slow,
        transport=httpx.MockTransport(_slow_network_handler),
        registry_col=reg,
        snapshot_col=snap,
        audit_col=aud,
        persist_artifact=False,
        sleep_fn=_adv_sleep,
        clock_fn=lambda: sim_t["val"],
        jitter_fn=lambda _a, _b: 0.1,
        total_timeout=30.0,
    )
    assert out_slow["status"] == "network_error"
    assert "network" in out_slow["error"].lower() or "budget" in out_slow["error"].lower()


def test_two_source_batch_shared_robots_cache_and_rate_limiter(tmp_path):
    src1 = _approved_source(source_id="src_batch_1", url="https://example.gov.in/schemes/s1")
    src2 = _approved_source(source_id="src_batch_2", url="https://example.gov.in/schemes/s2")
    reg, snap, aud, runs, locks = _seed_isolated_registry(tmp_path, src1)
    reg.insert_one(src2)

    sim_t = {"val": 20000.0}
    recorded_sleeps: List[float] = []
    request_log: List[str] = []

    def _adv_sleep(secs: float):
        recorded_sleeps.append(secs)
        sim_t["val"] += secs

    def _batch_handler(req: httpx.Request):
        request_log.append(req.url.path)
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\nCrawl-delay: 7\n")
        return httpx.Response(200, headers={"Content-Type": "text/html"}, text=f"<html>{req.url.path}</html>")

    summary = source_collector.run_due_collection_batch(
        limit=10,
        transport=httpx.MockTransport(_batch_handler),
        registry_col=reg,
        snapshot_col=snap,
        run_col=runs,
        lock_col=locks,
        audit_col=aud,
        persist_artifact=False,
        sleep_fn=_adv_sleep,
        clock_fn=lambda: sim_t["val"],
    )

    assert summary["status"] == "completed"
    assert summary["sources_attempted"] == 2
    assert summary["sources_collected"] == 2
    assert request_log.count("/robots.txt") == 1
    assert set(request_log) == {"/robots.txt", "/schemes/s1", "/schemes/s2"}
    assert len(recorded_sleeps) == 2
    assert all(delay == 7.0 for delay in recorded_sleeps)


def test_batch_collector_returns_skipped_locked_when_lock_active(tmp_path):
    src = _approved_source(source_id="src_locked_skip")
    reg, snap, aud, runs, locks = _seed_isolated_registry(tmp_path, src)
    active = collector_locks.acquire_collector_lock(
        "stage2b_collector_global",
        owner_token="existing-worker",
        ttl_seconds=600,
        lock_col=locks,
    )
    assert active is not None
    http_hits = {"n": 0}

    summary = source_collector.run_due_collection_batch(
        limit=10,
        lock_id="stage2b_collector_global",
        transport=httpx.MockTransport(lambda _r: http_hits.__setitem__("n", http_hits["n"] + 1) or httpx.Response(200)),
        registry_col=reg,
        snapshot_col=snap,
        run_col=runs,
        lock_col=locks,
        audit_col=aud,
        persist_artifact=False,
        sleep_fn=lambda _s: None,
    )
    assert summary["status"] == "skipped_locked"
    assert http_hits["n"] == 0
    assert runs.count_documents({"status": "skipped_locked"}) == 1
    assert locks.find_one({"lock_id": "stage2b_collector_global"})["owner_token"] == "existing-worker"


def test_snapshot_concurrency_compound_index_duplicate_key_and_artifact_safety(tmp_path):
    snap_col = InMemoryMongoCollection(
        tmp_path / "snaps.json",
        primary_key="snapshot_id",
        enforce_unique_key=True,
        unique_compound_indexes=[("source_id", "sha256_hash")],
    )
    snap_dir = tmp_path / "artifacts"

    # 1. Fallback compound uniqueness rejects direct duplicate (source_id, sha256_hash)
    h_val = "a" * 64
    snap_col.insert_one({"snapshot_id": "s_1", "source_id": "src_u", "sha256_hash": h_val})
    with pytest.raises(DuplicateKeyError):
        snap_col.insert_one({"snapshot_id": "s_2", "source_id": "src_u", "sha256_hash": h_val})

    # 2. MongoDB init_db creates unique compound index (source_id, sha256_hash) and drops content_hash
    recorded_indexes: Dict[str, List[Any]] = {}

    class _FakeRealCol:
        def __init__(self, name: str):
            self.name = name
            self.docs: List[Dict[str, Any]] = []
            recorded_indexes[name] = []

        def create_index(self, keys, **kwargs):
            recorded_indexes[self.name].append((keys, kwargs))

        def find_one(self, q):
            for d in self.docs:
                if all(d.get(k) == v for k, v in q.items()):
                    return copy.deepcopy(d)
            return None

        def insert_one(self, doc):
            self.docs.append(copy.deepcopy(doc))

    class _FakeRealDb:
        def __init__(self):
            self.cols: Dict[str, _FakeRealCol] = {}

        def __getitem__(self, name: str):
            if name not in self.cols:
                self.cols[name] = _FakeRealCol(name)
            return self.cols[name]

    fake_db = _FakeRealDb()
    class _FakeClient:
        def __init__(self, *_a, **_kw):
            self.admin = self

        def command(self, _cmd):
            return {"ok": 1}

        def __getitem__(self, _name):
            return fake_db

    orig_uri = os.environ.get("MONGODB_URI")
    orig_fallback = db_mod._use_fallback
    orig_ready = db_mod._snapshot_unique_index_ready
    orig_err = db_mod._snapshot_unique_index_error
    try:
        os.environ["MONGODB_URI"] = "mongodb://localhost:27017/test_verify"
        import pymongo

        orig_client = pymongo.MongoClient
        pymongo.MongoClient = _FakeClient
        db_mod.init_db()
        assert db_mod.is_mongodb_active() is True
        assert db_mod.is_snapshot_unique_index_ready() is True

        # Successful unique-index initialization allows normal snapshot persistence with existing artifact
        mongo_snap_ok = snapshot_store.save_snapshot(
            source_id="src_mongo_ready",
            source_url="https://example.gov.in/ready",
            final_url="https://example.gov.in/ready",
            http_status=200,
            content_type="text/html",
            content_bytes=b"<html>mongo ready</html>",
            snapshot_col=fake_db["source_snapshots"],
            snapshot_dir=snap_dir,
        )
        assert mongo_snap_ok["created"] is True
        assert (snap_dir / mongo_snap_ok["snapshot"]["storage_reference"]).exists()
    finally:
        pymongo.MongoClient = orig_client
        if orig_uri is None:
            os.environ.pop("MONGODB_URI", None)
        else:
            os.environ["MONGODB_URI"] = orig_uri
        db_mod._mongo_client = None
        db_mod._db = None
        db_mod._use_fallback = orig_fallback
        db_mod._snapshot_unique_index_ready = orig_ready
        db_mod._snapshot_unique_index_error = orig_err

    snap_idx = recorded_indexes["source_snapshots"]
    assert ([("source_id", 1), ("sha256_hash", 1)], {"unique": True, "name": "uniq_source_sha256"}) in snap_idx
    assert not any(keys == "content_hash" for keys, _kw in snap_idx)

    # 3. Concurrent identical snapshot saves produce 1 created + 5 deduplicated & single artifact
    payload = b"<html>concurrent snapshot content</html>"
    barrier = threading.Barrier(6)
    outcomes: List[Dict[str, Any]] = []
    out_lock = threading.Lock()

    def _save_worker():
        barrier.wait()
        out = snapshot_store.save_snapshot(
            source_id="src_concurrent",
            source_url="https://example.gov.in/page",
            final_url="https://example.gov.in/page",
            http_status=200,
            content_type="text/html",
            content_bytes=payload,
            snapshot_col=snap_col,
            snapshot_dir=snap_dir,
        )
        with out_lock:
            outcomes.append(out)

    threads = [threading.Thread(target=_save_worker) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sum(1 for o in outcomes if o["created"]) == 1
    assert sum(1 for o in outcomes if o["deduplicated"]) == 5
    assert snap_col.count_documents({"source_id": "src_concurrent"}) == 1

    # 4. Existing shared artifact preserved even when DB insert_one fails afterward
    shared_payload = b"<html>existing artifact bytes</html>"
    import hashlib

    shared_hash = hashlib.sha256(shared_payload).hexdigest()
    pre_dir = snap_dir / "src_shared"
    pre_dir.mkdir(parents=True, exist_ok=True)
    pre_file = pre_dir / f"{shared_hash}.html"
    pre_file.write_bytes(shared_payload)

    class _FailInsertCol:
        def find_one(self, _q):
            return None

        def insert_one(self, _doc):
            raise RuntimeError("DB outage")

    with pytest.raises(SnapshotStorageError):
        snapshot_store.save_snapshot(
            source_id="src_shared",
            source_url="https://example.gov.in/shared",
            final_url="https://example.gov.in/shared",
            http_status=200,
            content_type="text/html",
            content_bytes=shared_payload,
            snapshot_col=_FailInsertCol(),
            snapshot_dir=snap_dir,
        )
    assert pre_file.exists() and pre_file.read_bytes() == shared_payload

    # 5. MongoDB DuplicateKeyError during raced insert recovers & returns existing matching snapshot
    existing_doc = {
        "snapshot_id": "snap_winner_01",
        "source_id": "src_dup_race",
        "source_url": "https://example.gov.in/race",
        "final_url": "https://example.gov.in/race",
        "fetched_at": "2026-12-11T00:00:00+00:00",
        "http_status": 200,
        "content_type": "text/html",
        "content_length": len(shared_payload),
        "sha256_hash": shared_hash,
        "storage_reference": f"src_dup_race/{shared_hash}.html",
        "collection_status": "collected",
        "created_at": "2026-12-11T00:00:00+00:00",
    }

    class _RaceDupCol:
        def __init__(self):
            self.calls = 0

        def find_one(self, _q):
            self.calls += 1
            return None if self.calls == 1 else dict(existing_doc)

        def insert_one(self, _doc):
            raise DuplicateKeyError("E11000 duplicate key on uniq_source_sha256")

    dup_recovered = snapshot_store.save_snapshot(
        source_id="src_dup_race",
        source_url="https://example.gov.in/race",
        final_url="https://example.gov.in/race",
        http_status=200,
        content_type="text/html",
        content_bytes=shared_payload,
        snapshot_col=_RaceDupCol(),
        snapshot_dir=snap_dir,
    )
    assert dup_recovered["created"] is False and dup_recovered["deduplicated"] is True
    assert dup_recovered["snapshot"]["snapshot_id"] == "snap_winner_01"
    assert (snap_dir / "src_dup_race" / f"{shared_hash}.html").exists()


def test_transport_compatibility_and_min_delay_schema_alignment():
    httpx_ver, httpcore_ver = verify_transport_compatibility()
    assert httpx_ver.startswith("0.28.")
    assert httpcore_ver.startswith("1.0.")

    with pytest.raises(ValidationError):
        SourceAccessPolicy(min_delay_seconds=4)
    assert SourceAccessPolicy(min_delay_seconds=5).min_delay_seconds == 5


def test_cross_process_snapshot_cleanup_never_deletes_concurrent_winner_artifact(tmp_path, monkeypatch):
    # Bypass process-local lock completely to simulate two independent OS processes.
    monkeypatch.setattr(snapshot_store, "_get_snapshot_pair_lock", lambda *_args: contextlib.nullcontext())

    snap_dir = tmp_path / "cross_proc_snaps"
    payload = b"<html>cross-process safe artifact</html>"
    import hashlib

    content_hash = hashlib.sha256(payload).hexdigest()
    artifact_file = snap_dir / "src_xproc" / f"{content_hash}.html"

    a_entered_insert = threading.Event()
    b_finished = threading.Event()
    lock = threading.Lock()
    stored_docs: List[Dict[str, Any]] = []
    errors_seen: List[Exception] = []
    b_results: List[Dict[str, Any]] = []

    class _InterleavedCrossProcessCol:
        def find_one(self, q):
            with lock:
                for doc in stored_docs:
                    if all(doc.get(k) == v for k, v in q.items()):
                        return copy.deepcopy(doc)
            return None

        def insert_one(self, doc):
            caller = doc.get("final_url", "")
            if caller.endswith("/process-a"):
                a_entered_insert.set()
                assert b_finished.wait(timeout=5.0)
                raise RuntimeError("Simulated Process A DB insert failure")
            with lock:
                for existing in stored_docs:
                    if existing["source_id"] == doc["source_id"] and existing["sha256_hash"] == doc["sha256_hash"]:
                        raise DuplicateKeyError("E11000 duplicate key")
                stored_docs.append(copy.deepcopy(doc))
            return None

    col = _InterleavedCrossProcessCol()

    def _run_process_a():
        try:
            snapshot_store.save_snapshot(
                source_id="src_xproc",
                source_url="https://example.gov.in/process-a",
                final_url="https://example.gov.in/process-a",
                http_status=200,
                content_type="text/html",
                content_bytes=payload,
                snapshot_col=col,
                snapshot_dir=snap_dir,
            )
        except SnapshotStorageError as exc:
            errors_seen.append(exc)

    def _run_process_b():
        assert a_entered_insert.wait(timeout=5.0)
        try:
            res = snapshot_store.save_snapshot(
                source_id="src_xproc",
                source_url="https://example.gov.in/process-b",
                final_url="https://example.gov.in/process-b",
                http_status=200,
                content_type="text/html",
                content_bytes=payload,
                snapshot_col=col,
                snapshot_dir=snap_dir,
            )
            b_results.append(res)
        finally:
            b_finished.set()

    t_a = threading.Thread(target=_run_process_a)
    t_b = threading.Thread(target=_run_process_b)
    t_a.start()
    t_b.start()
    t_a.join(timeout=10.0)
    t_b.join(timeout=10.0)

    assert len(errors_seen) == 1
    assert len(b_results) == 1 and b_results[0]["created"] is True
    assert len(stored_docs) == 1
    assert artifact_file.exists() and artifact_file.read_bytes() == payload
    assert list((snap_dir / "src_xproc").glob("*.tmp")) == []


def test_init_db_handles_preexisting_snapshot_duplicates_without_dropping_mongo(tmp_path, monkeypatch):
    created_indexes: Dict[str, List[Any]] = {}
    deleted_calls: List[Any] = []
    updated_calls: List[Any] = []
    inserted_calls: List[Any] = []
    existing_duplicates = [
        {"snapshot_id": "dup_1", "source_id": "src_old", "sha256_hash": "b" * 64},
        {"snapshot_id": "dup_2", "source_id": "src_old", "sha256_hash": "b" * 64},
    ]

    class _FakeCol:
        def __init__(self, name: str):
            self.name = name
            created_indexes[name] = []

        def create_index(self, keys, **kwargs):
            if self.name == "source_snapshots" and kwargs.get("name") == "uniq_source_sha256":
                raise DuplicateKeyError("E11000 duplicate key error on pre-existing duplicates")
            created_indexes[self.name].append((keys, kwargs))

        def find_one(self, _q):
            return None

        def insert_one(self, doc):
            inserted_calls.append((self.name, doc))

        def update_one(self, q, u, **_kw):
            updated_calls.append((self.name, q, u))

        def delete_many(self, q):
            deleted_calls.append((self.name, q))

        def delete_one(self, q):
            deleted_calls.append((self.name, q))

    class _FakeDb:
        def __init__(self):
            self.cols = {}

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

    monkeypatch.setenv("MONGODB_URI", "mongodb://localhost:27017/test_dups")
    monkeypatch.setattr(pymongo, "MongoClient", _FakeClient)
    orig_client = db_mod._mongo_client
    orig_db = db_mod._db
    orig_fallback = db_mod._use_fallback
    orig_ready = db_mod._snapshot_unique_index_ready
    orig_err = db_mod._snapshot_unique_index_error
    fail_closed_dir = tmp_path / "fail_closed_snaps"
    try:
        db_mod.init_db()
        assert db_mod._use_fallback is False
        assert db_mod._db is fake_db
        assert db_mod.is_mongodb_active() is True
        assert db_mod.is_snapshot_unique_index_ready() is False
        assert "duplicate" in (db_mod.get_snapshot_unique_index_error() or "").lower()
        assert ("lock_id", {"unique": True}) in created_indexes["collector_locks"]

        # Snapshot persistence fails closed while MongoDB lacks the unique compound index
        with pytest.raises(SnapshotStorageError, match="duplicate"):
            snapshot_store.save_snapshot(
                source_id="src_blocked",
                source_url="https://example.gov.in/blocked",
                final_url="https://example.gov.in/blocked",
                http_status=200,
                content_type="text/html",
                content_bytes=b"<html>must not save</html>",
                snapshot_col=fake_db["source_snapshots"],
                snapshot_dir=fail_closed_dir,
            )

        assert inserted_calls == []
        assert updated_calls == []
        assert deleted_calls == []
        assert len(existing_duplicates) == 2
        assert not fail_closed_dir.exists()
    finally:
        db_mod._mongo_client = orig_client
        db_mod._db = orig_db
        db_mod._use_fallback = orig_fallback
        db_mod._snapshot_unique_index_ready = orig_ready
        db_mod._snapshot_unique_index_error = orig_err


def test_crash_after_artifact_promotion_preserves_artifact_and_writes_no_false_db_record(tmp_path):
    snap_dir = tmp_path / "crash_snaps"
    payload = b"<html>promoted before simulated crash</html>"
    import hashlib

    content_hash = hashlib.sha256(payload).hexdigest()
    perm_path = snap_dir / "src_crash" / f"{content_hash}.html"

    class _CrashBeforeDbCommitCol:
        def __init__(self):
            self.rows: List[Dict[str, Any]] = []

        def find_one(self, _q):
            return None

        def insert_one(self, _doc):
            # Permanent artifact MUST already exist on disk before DB commit is even attempted
            assert perm_path.exists() and perm_path.read_bytes() == payload
            raise SystemExit("Simulated worker crash right before DB commit")

    crash_col = _CrashBeforeDbCommitCol()
    with pytest.raises(SystemExit):
        snapshot_store.save_snapshot(
            source_id="src_crash",
            source_url="https://example.gov.in/crash",
            final_url="https://example.gov.in/crash",
            http_status=200,
            content_type="text/html",
            content_bytes=payload,
            snapshot_col=crash_col,
            snapshot_dir=snap_dir,
        )

    assert crash_col.rows == []
    assert perm_path.exists() and perm_path.read_bytes() == payload
    assert list((snap_dir / "src_crash").glob("*.tmp")) == []

    # Subsequent retry on healthy collection succeeds and keeps valid permanent artifact intact
    healthy_col = InMemoryMongoCollection(
        tmp_path / "healthy_snaps.json",
        primary_key="snapshot_id",
        enforce_unique_key=True,
        unique_compound_indexes=[("source_id", "sha256_hash")],
    )
    recovered = snapshot_store.save_snapshot(
        source_id="src_crash",
        source_url="https://example.gov.in/crash",
        final_url="https://example.gov.in/crash",
        http_status=200,
        content_type="text/html",
        content_bytes=payload,
        snapshot_col=healthy_col,
        snapshot_dir=snap_dir,
    )
    assert recovered["created"] is True
    assert healthy_col.count_documents({"source_id": "src_crash"}) == 1
    assert perm_path.exists() and perm_path.read_bytes() == payload
