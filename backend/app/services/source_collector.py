"""Stage 2B.1 SSRF-safe, rate-limited, robots-compliant Government Source Collector."""

import datetime
import email.utils
import ipaddress
import os
import random
import socket
import ssl
import threading
import time
import urllib.robotparser
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple
from urllib.parse import urljoin, urlparse

import certifi
import httpcore
import httpcore._backends.sync
import httpx

from app.database import get_audit_logs_collection, get_collector_runs_collection, get_collector_locks_collection, get_source_registry_collection, get_source_snapshots_collection
from app.schemas_intelligence import AccessVerificationState, CollectionMethod, CollectorRun
from app.services.collector_locks import acquire_collector_lock, release_collector_lock
from app.services.serialization import sanitize_mongo_doc
from app.services.snapshot_store import (
    MAX_HTML_BYTES,
    MAX_PDF_BYTES,
    SnapshotSizeLimitError,
    SnapshotStorageError,
    max_bytes_for_content_type,
    save_snapshot,
)
from app.services.source_registry import (
    list_due_approved_sources,
    record_audit_event,
    record_collection_outcome,
    utc_now_iso,
    validate_and_normalize_source_url,
)

DEFAULT_USER_AGENT_BASE = "SANCHAY-SourceMonitor/2.0"
MAX_REDIRECTS = 3
MIN_DOMAIN_DELAY_SECONDS = 5.0
MAX_RETRY_COUNT = 2
MAX_RETRY_AFTER_SECONDS = 3600
MAX_ROBOTS_BYTES = 512 * 1024
ROBOTS_CACHE_TTL_SECONDS = 24 * 3600
DEFAULT_CONNECT_TIMEOUT = 5.0
DEFAULT_READ_TIMEOUT = 15.0
DEFAULT_WRITE_TIMEOUT = 5.0
DEFAULT_POOL_TIMEOUT = 20.0
DEFAULT_TOTAL_TIMEOUT = 30.0
DEFAULT_ROBOTS_TOTAL_TIMEOUT = 15.0
DEFAULT_EXECUTION_BUDGET_SECONDS = 300.0
SUPPORTED_HTTPX_MIN_VERSION = (0, 27, 0)
SUPPORTED_HTTPX_MAX_EXCLUSIVE = (0, 29, 0)
SUPPORTED_HTTPCORE_MIN_VERSION = (1, 0, 5)
SUPPORTED_HTTPCORE_MAX_EXCLUSIVE = (1, 1, 0)

ALLOWED_CONTENT_TYPES_BY_METHOD: Dict[str, Tuple[str, ...]] = {
    CollectionMethod.HTTP_HTML.value: ("text/html", "application/xhtml+xml"),
    CollectionMethod.HTTP_PDF.value: ("application/pdf",),
    CollectionMethod.OFFICIAL_API.value: ("application/json", "application/problem+json", "text/plain"),
    CollectionMethod.RSS.value: ("application/rss+xml", "application/atom+xml", "application/xml", "text/xml"),
}


class SSRFBlockedError(ValueError):
    """Raised when URL, DNS resolution, peer IP, or redirect violates SSRF safety."""


class SourceIneligibleError(ValueError):
    """Raised when a source does not meet strict approval and enablement gates."""


class ContentTypeRejectedError(ValueError):
    """Raised when response Content-Type is incompatible with collection_method."""


def get_collector_user_agent() -> str:
    """Return configured User-Agent identifying SANCHAY without inventing contact details."""
    override = (os.getenv("SANCHAY_COLLECTOR_USER_AGENT") or "").strip()
    if override:
        return override
    contact = (os.getenv("SANCHAY_COLLECTOR_CONTACT") or "").strip()
    if contact:
        return f"{DEFAULT_USER_AGENT_BASE} (+{contact})"
    return DEFAULT_USER_AGENT_BASE


def build_strict_ssl_context() -> ssl.SSLContext:
    """Create strict TLS context using certifi CA bundle with hostname verification enabled."""
    ctx = ssl.create_default_context(cafile=certifi.where())
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    return ctx


def _check_single_ip_public(raw_ip: str) -> str:
    clean = raw_ip.strip().strip("[]").split("%", 1)[0]
    ip_obj = ipaddress.ip_address(clean)
    if getattr(ip_obj, "ipv4_mapped", None) is not None:
        ip_obj = ip_obj.ipv4_mapped
    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
        or not ip_obj.is_global
    ):
        raise SSRFBlockedError(f"Blocked non-public resolved IP address: '{raw_ip}'.")
    return str(ip_obj)


def validate_resolved_ips(host: str, addrinfo_results: Iterable[Tuple[Any, ...]]) -> str:
    """Reject if DNS returns zero records or if ANY resolved address is non-public."""
    validated_ips: List[str] = []
    for entry in addrinfo_results:
        if len(entry) < 5 or not entry[4]:
            continue
        sockaddr = entry[4]
        ip_str = str(sockaddr[0])
        validated_ips.append(_check_single_ip_public(ip_str))
    if not validated_ips:
        raise SSRFBlockedError(f"DNS resolution for '{host}' returned no usable public IP addresses.")
    return validated_ips[0]


class PinnedPublicIPSyncBackend(httpcore._backends.sync.SyncBackend):
    """
    Single-resolution pinned-IP TCP network backend for httpcore.
    Resolves DNS once, validates every returned IP is public, connects TCP directly
    to the pinned IP literal (preventing second-lookup DNS rebinding), and verifies
    socket.getpeername() after connection.
    """

    def __init__(self, resolve_fn: Optional[Callable[..., List[Tuple[Any, ...]]]] = None):
        self._resolve_fn = resolve_fn or socket.getaddrinfo

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: Optional[float] = None,
        local_address: Optional[str] = None,
        socket_options: Optional[Iterable[Any]] = None,
    ) -> httpcore.NetworkStream:
        # Validate host syntax strictly before resolving DNS.
        validate_and_normalize_source_url(f"https://{host}/")

        try:
            addrinfo = self._resolve_fn(host, port, 0, socket.SOCK_STREAM)
        except TypeError:
            addrinfo = self._resolve_fn(host, port, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise httpcore.ConnectError(f"DNS resolution failed for '{host}': {exc}") from exc

        pinned_ip = validate_resolved_ips(host, addrinfo)

        # Connect directly to pinned IP literal so socket.create_connection never resolves DNS again.
        stream = super().connect_tcp(
            pinned_ip,
            port,
            timeout=timeout,
            local_address=local_address,
            socket_options=socket_options,
        )

        # Verify connected peer IP right after connect before returning stream for TLS/HTTP.
        try:
            peer_info = stream.get_extra_info("server_addr")
            if peer_info is None:
                sock = getattr(stream, "_sock", None)
                peer_info = sock.getpeername() if sock is not None else None
            if not peer_info or not peer_info[0]:
                raise SSRFBlockedError(f"Connected peer IP could not be verified for '{host}'.")
            _check_single_ip_public(str(peer_info[0]))
        except SSRFBlockedError:
            try:
                stream.close()
            except Exception:
                pass
            raise
        except Exception as exc:
            try:
                stream.close()
            except Exception:
                pass
            raise SSRFBlockedError(f"Unable to verify connected peer IP for '{host}': {exc}") from exc

        return stream


class SSRFSafeHTTPTransport(httpx.HTTPTransport):
    """
    HTTPX transport combining strict TLS cert/hostname checks, no env proxy bypass, and pinned-IP TCP.

    Relies on private httpcore._backends.sync.SyncBackend and httpx.HTTPTransport._pool interfaces
    verified against httpx>=0.27.0,<0.29.0 and httpcore>=1.0.5,<1.1.0.
    """

    def __init__(
        self,
        *,
        ssl_context: Optional[ssl.SSLContext] = None,
        resolve_fn: Optional[Callable[..., List[Tuple[Any, ...]]]] = None,
        limits: Optional[httpx.Limits] = None,
    ):
        ctx = ssl_context or build_strict_ssl_context()
        eff_limits = limits or httpx.Limits(max_connections=10, max_keepalive_connections=0, keepalive_expiry=0.0)
        super().__init__(
            verify=ctx,
            trust_env=False,
            limits=eff_limits,
            retries=0,
        )
        if not hasattr(self, "_pool"):
            raise RuntimeError("Incompatible httpx version: HTTPTransport missing private '_pool' attribute.")
        self._network_backend = PinnedPublicIPSyncBackend(resolve_fn=resolve_fn)
        orig_pool = self._pool
        custom_pool = httpcore.ConnectionPool(
            ssl_context=ctx,
            max_connections=eff_limits.max_connections,
            max_keepalive_connections=eff_limits.max_keepalive_connections,
            keepalive_expiry=eff_limits.keepalive_expiry,
            http1=True,
            http2=False,
            retries=0,
            network_backend=self._network_backend,
        )
        if getattr(custom_pool, "_network_backend", None) is not self._network_backend:
            custom_pool.close()
            raise RuntimeError("Incompatible httpcore version: ConnectionPool did not retain custom network_backend.")
        self._pool = custom_pool
        if orig_pool is not None:
            orig_pool.close()


def verify_transport_compatibility() -> Tuple[str, str]:
    """Assert pinned httpx/httpcore private transport contracts remain intact without live network calls."""
    transport = SSRFSafeHTTPTransport()
    try:
        pool = getattr(transport, "_pool", None)
        if not isinstance(pool, httpcore.ConnectionPool):
            raise RuntimeError("SSRFSafeHTTPTransport._pool is not an httpcore.ConnectionPool instance.")
        if not isinstance(getattr(pool, "_network_backend", None), PinnedPublicIPSyncBackend):
            raise RuntimeError("SSRFSafeHTTPTransport._pool._network_backend is not PinnedPublicIPSyncBackend.")
        ssl_ctx = getattr(pool, "_ssl_context", None)
        if not isinstance(ssl_ctx, ssl.SSLContext) or ssl_ctx.verify_mode != ssl.CERT_REQUIRED or not ssl_ctx.check_hostname:
            raise RuntimeError("SSRFSafeHTTPTransport lost strict TLS certificate/hostname verification.")
        return str(getattr(httpx, "__version__", "")), str(getattr(httpcore, "__version__", ""))
    finally:
        transport.close()


def assert_source_eligible_for_collection(source: Dict[str, Any]) -> Tuple[str, str]:
    """Enforce strict source approval gate before any robots or network request."""
    if not isinstance(source, dict):
        raise SourceIneligibleError("Source entry must be an object.")
    if source.get("enabled") is not True:
        raise SourceIneligibleError(f"Source '{source.get('source_id')}' is disabled.")

    policy = source.get("access_policy") if isinstance(source.get("access_policy"), dict) else {}
    if policy.get("crawl_allowed") is not True:
        raise SourceIneligibleError(f"Source '{source.get('source_id')}' does not have crawl_allowed=True.")
    if policy.get("verification_state") != AccessVerificationState.APPROVED_FOR_COLLECTION.value:
        raise SourceIneligibleError(
            f"Source '{source.get('source_id')}' verification_state is '{policy.get('verification_state')}', not approved_for_collection."
        )
    method = str(source.get("collection_method") or CollectionMethod.MANUAL_ONLY.value).lower()
    if method == CollectionMethod.MANUAL_ONLY.value:
        raise SourceIneligibleError(f"Source '{source.get('source_id')}' is manual_only.")

    try:
        return validate_and_normalize_source_url(
            source.get("source_url", ""),
            source.get("official_domain"),
        )
    except ValueError as exc:
        raise SSRFBlockedError(str(exc)) from exc


class DomainRateLimiter:
    """Thread-safe per-domain politeness delay enforcer (never < 5 seconds) without sleeping under lock."""

    def __init__(
        self,
        *,
        clock_fn: Callable[[], float] = time.monotonic,
        sleep_fn: Callable[[float], None] = time.sleep,
        min_floor_seconds: float = MIN_DOMAIN_DELAY_SECONDS,
    ):
        self._clock = clock_fn
        self._sleep = sleep_fn
        self._min_floor = max(MIN_DOMAIN_DELAY_SECONDS, float(min_floor_seconds))
        self._lock = threading.Lock()
        self._last_request_by_domain: Dict[str, float] = {}

    def wait_if_needed(self, domain: str, required_delay_seconds: float) -> float:
        effective_delay = max(self._min_floor, float(required_delay_seconds or 0.0))
        key = domain.lower()
        with self._lock:
            now = self._clock()
            last = self._last_request_by_domain.get(key)
            if last is None:
                scheduled = now
            else:
                scheduled = max(now, last + effective_delay)
            waited = scheduled - now
            self._last_request_by_domain[key] = scheduled
        if waited > 0:
            self._sleep(waited)
        return waited


class RobotsPolicyCache:
    """Caches robots.txt rules per origin for 24h using conservative fail-closed behavior."""

    def __init__(
        self,
        *,
        ttl_seconds: int = ROBOTS_CACHE_TTL_SECONDS,
        clock_fn: Callable[[], float] = time.monotonic,
    ):
        self._ttl = ttl_seconds
        self._clock = clock_fn
        self._lock = threading.Lock()
        self._entries: Dict[str, Dict[str, Any]] = {}

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def check_permission(
        self,
        *,
        client: httpx.Client,
        target_url: str,
        official_domain: str,
        user_agent: str,
        rate_limiter: Optional[DomainRateLimiter] = None,
        min_delay_seconds: float = MIN_DOMAIN_DELAY_SECONDS,
        total_timeout: float = DEFAULT_ROBOTS_TOTAL_TIMEOUT,
    ) -> Tuple[bool, Optional[float], str]:
        """
        Return (allowed, crawl_delay, status_reason).
        Conservatively blocks on any robots.txt transport error, timeout, 403, 429, or 5xx.
        """
        parsed = urlparse(target_url)
        origin_key = f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"
        robots_url = f"{origin_key}/robots.txt"

        now = self._clock()
        with self._lock:
            cached = self._entries.get(origin_key)
            if cached and (now - cached["cached_at"]) < self._ttl:
                if not cached["available"]:
                    return False, None, cached["reason"]
                if cached["allow_all"]:
                    return True, cached["crawl_delay"], "robots_404_allowed"
                parser = cached["parser"]
                allowed = bool(parser.can_fetch(user_agent, target_url))
                delay = parser.crawl_delay(user_agent)
                if delay is None:
                    delay = parser.crawl_delay("*")
                return allowed, float(delay) if delay is not None else None, ("robots_allowed" if allowed else "robots_disallowed")

        try:
            validate_and_normalize_source_url(robots_url, official_domain)
        except ValueError as exc:
            return False, None, f"robots_invalid_url: {exc}"

        if rate_limiter is not None:
            rate_limiter.wait_if_needed(official_domain, min_delay_seconds)

        net_started_at = self._clock()
        try:
            with client.stream("GET", robots_url, headers={"User-Agent": user_agent}) as resp:
                status = resp.status_code
                if status == 404:
                    entry = {"cached_at": self._clock(), "available": True, "allow_all": True, "parser": None, "crawl_delay": None, "reason": "robots_404_allowed"}
                    with self._lock:
                        self._entries[origin_key] = entry
                    return True, None, "robots_404_allowed"

                if status != 200:
                    entry = {"cached_at": self._clock(), "available": False, "allow_all": False, "parser": None, "crawl_delay": None, "reason": f"robots_unavailable_http_{status}"}
                    with self._lock:
                        self._entries[origin_key] = entry
                    return False, None, f"robots_unavailable_http_{status}"

                content_len_hdr = resp.headers.get("Content-Length")
                if content_len_hdr and content_len_hdr.isdigit() and int(content_len_hdr) > MAX_ROBOTS_BYTES:
                    return False, None, "robots_oversized"

                chunks: List[bytes] = []
                total = 0
                for chunk in resp.iter_bytes():
                    if (self._clock() - net_started_at) > total_timeout:
                        return False, None, "robots_timeout"
                    total += len(chunk)
                    if total > MAX_ROBOTS_BYTES or resp.num_bytes_downloaded > MAX_ROBOTS_BYTES:
                        return False, None, "robots_oversized"
                    chunks.append(chunk)
                robots_text = b"".join(chunks).decode("utf-8", errors="replace")
        except Exception as exc:
            return False, None, f"robots_unavailable: {exc}"

        parser = urllib.robotparser.RobotFileParser()
        parser.parse(robots_text.splitlines())
        delay = parser.crawl_delay(user_agent)
        if delay is None:
            delay = parser.crawl_delay("*")
        allowed = bool(parser.can_fetch(user_agent, target_url))

        with self._lock:
            self._entries[origin_key] = {
                "cached_at": self._clock(),
                "available": True,
                "allow_all": False,
                "parser": parser,
                "crawl_delay": float(delay) if delay is not None else None,
                "reason": "robots_cached",
            }
        return allowed, float(delay) if delay is not None else None, ("robots_allowed" if allowed else "robots_disallowed")


def _parse_retry_after_seconds(header_val: Optional[str]) -> Optional[int]:
    if not header_val or not header_val.strip():
        return None
    raw = header_val.strip()
    if raw.isdigit():
        return min(max(int(raw), 1), MAX_RETRY_AFTER_SECONDS)
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        delta = int((dt - datetime.datetime.now(datetime.timezone.utc)).total_seconds())
        return min(max(delta, 1), MAX_RETRY_AFTER_SECONDS)
    except Exception:
        return None


def _is_content_type_allowed(collection_method: str, content_type_header: str) -> bool:
    allowed = ALLOWED_CONTENT_TYPES_BY_METHOD.get(collection_method.lower())
    if not allowed:
        return False
    mime = (content_type_header or "").split(";", 1)[0].strip().lower()
    return mime in allowed


def _validate_redirect_target(
    current_url: str,
    location: str,
    official_domain: str,
    visited: Set[str],
    *,
    allowed_ports: Optional[Set[int]] = None,
) -> str:
    if not location or not location.strip():
        raise SSRFBlockedError("Redirect response missing Location header.")
    next_url = urljoin(current_url, location.strip())
    try:
        norm_next, _host = validate_and_normalize_source_url(next_url, declared_official_domain=official_domain)
    except ValueError as exc:
        raise SSRFBlockedError(f"Unsafe or unapproved redirect target '{next_url}': {exc}") from exc

    cur_scheme = urlparse(current_url).scheme.lower()
    next_parsed = urlparse(norm_next)
    next_scheme = next_parsed.scheme.lower()
    if cur_scheme == "https" and next_scheme != "https":
        raise SSRFBlockedError(f"Blocked HTTPS-to-{next_scheme.upper()} redirect downgrade to '{norm_next}'.")

    default_port = 443 if next_scheme == "https" else 80
    try:
        explicit_port = next_parsed.port
    except ValueError as exc:
        raise SSRFBlockedError(f"Invalid port in redirect target '{norm_next}': {exc}") from exc
    eff_port = explicit_port if explicit_port is not None else default_port
    permitted_ports = {default_port} | (allowed_ports or set())
    if eff_port not in permitted_ports:
        raise SSRFBlockedError(f"Blocked redirect to unauthorized port {eff_port} in '{norm_next}'.")

    if norm_next in visited:
        raise SSRFBlockedError(f"Redirect loop detected for '{norm_next}'.")
    return norm_next


def collect_approved_source(
    source: Dict[str, Any],
    *,
    transport: Optional[httpx.BaseTransport] = None,
    robots_cache: Optional[RobotsPolicyCache] = None,
    rate_limiter: Optional[DomainRateLimiter] = None,
    snapshot_col=None,
    registry_col=None,
    audit_col=None,
    snapshot_dir: Optional[Path] = None,
    persist_artifact: bool = True,
    sleep_fn: Callable[[float], None] = time.sleep,
    clock_fn: Callable[[], float] = time.monotonic,
    jitter_fn: Callable[[float, float], float] = random.uniform,
    connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
    read_timeout: float = DEFAULT_READ_TIMEOUT,
    total_timeout: float = DEFAULT_TOTAL_TIMEOUT,
    overall_timeout: float = DEFAULT_EXECUTION_BUDGET_SECONDS,
) -> Dict[str, Any]:
    """
    Safely collect one explicitly approved source.
    Never modifies approved schemes or free_benefits records.
    """
    source_id = str(source.get("source_id") or "")
    norm_url, official_domain = assert_source_eligible_for_collection(source)
    method = str(source.get("collection_method") or "").lower()
    policy = source.get("access_policy") or {}
    min_delay = float(policy.get("min_delay_seconds") or MIN_DOMAIN_DELAY_SECONDS)
    raw_ports = policy.get("allowed_ports") or ([policy["allowed_port"]] if policy.get("allowed_port") is not None else [])
    allowed_ports: Set[int] = {int(p) for p in raw_ports if isinstance(p, int) or str(p).isdigit()}
    user_agent = get_collector_user_agent()

    eff_robots = robots_cache or RobotsPolicyCache(clock_fn=clock_fn)
    eff_limiter = rate_limiter or DomainRateLimiter(clock_fn=clock_fn, sleep_fn=sleep_fn)
    eff_transport = transport or SSRFSafeHTTPTransport()
    owns_transport = transport is None
    overall_started_at = clock_fn()

    timeout_cfg = httpx.Timeout(
        connect=connect_timeout,
        read=read_timeout,
        write=DEFAULT_WRITE_TIMEOUT,
        pool=DEFAULT_POOL_TIMEOUT,
    )

    with httpx.Client(
        transport=eff_transport,
        timeout=timeout_cfg,
        follow_redirects=False,
        trust_env=False,
    ) as client:
        try:
            # 1. Check robots.txt before any content fetch
            robots_ok, crawl_delay, robots_reason = eff_robots.check_permission(
                client=client,
                target_url=norm_url,
                official_domain=official_domain,
                user_agent=user_agent,
                rate_limiter=eff_limiter,
                min_delay_seconds=min_delay,
            )
            if not robots_ok:
                outcome_status = "robots_disallowed" if robots_reason == "robots_disallowed" else "robots_unavailable"
                record_collection_outcome(
                    source_id,
                    http_status=None,
                    collection_status=outcome_status,
                    error_message=robots_reason,
                    col=registry_col,
                    audit_col=audit_col,
                )
                return {"source_id": source_id, "status": outcome_status, "reason": robots_reason}

            effective_delay = max(MIN_DOMAIN_DELAY_SECONDS, min_delay, crawl_delay or 0.0)

            # 2. Fetch with manual redirect revalidation & bounded retries on transient 5xx/timeouts
            max_bytes = MAX_PDF_BYTES if method == CollectionMethod.HTTP_PDF.value else MAX_HTML_BYTES
            req_headers: Dict[str, str] = {"User-Agent": user_agent}
            if source.get("etag"):
                req_headers["If-None-Match"] = str(source["etag"])
            if source.get("last_modified"):
                req_headers["If-Modified-Since"] = str(source["last_modified"])

            attempt = 0
            while True:
                network_elapsed = 0.0
                current_url = norm_url
                visited_urls: Set[str] = {norm_url}
                redirects = 0

                try:
                    while True:
                        if (clock_fn() - overall_started_at) > overall_timeout:
                            raise httpx.ReadTimeout(f"Overall collection budget exceeded ({overall_timeout}s).")

                        # Intentional politeness delay is excluded from active HTTP network_elapsed.
                        eff_limiter.wait_if_needed(official_domain, effective_delay)

                        if (clock_fn() - overall_started_at) > overall_timeout:
                            raise httpx.ReadTimeout(f"Overall collection budget exceeded ({overall_timeout}s).")
                        if network_elapsed > total_timeout:
                            raise httpx.ReadTimeout(f"Total network request budget exceeded ({total_timeout}s).")

                        hop_net_start = clock_fn()
                        with client.stream("GET", current_url, headers=req_headers) as resp:
                            if (network_elapsed + max(0.0, clock_fn() - hop_net_start)) > total_timeout:
                                raise httpx.ReadTimeout(f"Total network request budget exceeded ({total_timeout}s).")
                            status_code = resp.status_code

                            # Handle manual redirects cleanly
                            if status_code in (301, 302, 303, 307, 308):
                                network_elapsed += max(0.0, clock_fn() - hop_net_start)
                                if redirects >= MAX_REDIRECTS:
                                    raise SSRFBlockedError(f"Exceeded maximum redirects ({MAX_REDIRECTS}).")
                                location = resp.headers.get("Location", "")
                                current_url = _validate_redirect_target(
                                    current_url,
                                    location,
                                    official_domain,
                                    visited_urls,
                                    allowed_ports=allowed_ports,
                                )
                                visited_urls.add(current_url)
                                redirects += 1
                                continue

                            # 304 Not Modified -> no body, no duplicate snapshot
                            if status_code == 304:
                                fetched_iso = utc_now_iso()
                                record_collection_outcome(
                                    source_id,
                                    http_status=304,
                                    collection_status="not_modified",
                                    fetched_at=fetched_iso,
                                    etag=resp.headers.get("ETag") or source.get("etag"),
                                    last_modified=resp.headers.get("Last-Modified") or source.get("last_modified"),
                                    col=registry_col,
                                    audit_col=audit_col,
                                )
                                return {"source_id": source_id, "status": "not_modified", "http_status": 304, "final_url": current_url}

                            # 403 -> restrict safely to manual_only without bypass
                            if status_code == 403:
                                fetched_iso = utc_now_iso()
                                record_collection_outcome(
                                    source_id,
                                    http_status=403,
                                    collection_status="blocked_forbidden",
                                    fetched_at=fetched_iso,
                                    error_message="HTTP 403 Forbidden; source downgraded to manual_only.",
                                    mark_manual_only=True,
                                    col=registry_col,
                                    audit_col=audit_col,
                                )
                                return {"source_id": source_id, "status": "blocked_forbidden", "http_status": 403}

                            # 404 / 410 -> unavailable only, never auto-discontinue schemes
                            if status_code in (404, 410):
                                fetched_iso = utc_now_iso()
                                record_collection_outcome(
                                    source_id,
                                    http_status=status_code,
                                    collection_status="unavailable",
                                    fetched_at=fetched_iso,
                                    error_message=f"HTTP {status_code} resource unavailable.",
                                    col=registry_col,
                                    audit_col=audit_col,
                                )
                                return {"source_id": source_id, "status": "unavailable", "http_status": status_code}

                            # 429 Too Many Requests -> honor Retry-After safely
                            if status_code == 429:
                                retry_after = _parse_retry_after_seconds(resp.headers.get("Retry-After"))
                                fetched_iso = utc_now_iso()
                                record_collection_outcome(
                                    source_id,
                                    http_status=429,
                                    collection_status="rate_limited",
                                    fetched_at=fetched_iso,
                                    retry_after_seconds=retry_after,
                                    error_message="HTTP 429 rate limited.",
                                    col=registry_col,
                                    audit_col=audit_col,
                                )
                                return {
                                    "source_id": source_id,
                                    "status": "rate_limited",
                                    "http_status": 429,
                                    "retry_after_seconds": retry_after,
                                }

                            # 5xx transient server failure -> retry cleanly up to MAX_RETRY_COUNT
                            if 500 <= status_code < 600:
                                if attempt < MAX_RETRY_COUNT:
                                    backoff = (2 ** attempt) + jitter_fn(0.1, 0.5)
                                    sleep_fn(backoff)
                                    attempt += 1
                                    break
                                record_collection_outcome(
                                    source_id,
                                    http_status=status_code,
                                    collection_status="server_error",
                                    error_message=f"HTTP {status_code} after {attempt + 1} attempts.",
                                    col=registry_col,
                                    audit_col=audit_col,
                                )
                                return {"source_id": source_id, "status": "server_error", "http_status": status_code}

                            if status_code != 200:
                                record_collection_outcome(
                                    source_id,
                                    http_status=status_code,
                                    collection_status="http_error",
                                    error_message=f"Unexpected HTTP {status_code}.",
                                    col=registry_col,
                                    audit_col=audit_col,
                                )
                                return {"source_id": source_id, "status": "http_error", "http_status": status_code}

                            # Validate Content-Type & declared Content-Length before reading body
                            resp_ct = resp.headers.get("Content-Type", "")
                            if not _is_content_type_allowed(method, resp_ct):
                                raise ContentTypeRejectedError(
                                    f"Content-Type '{resp_ct}' is not permitted for collection_method '{method}'."
                                )

                            max_allowed = max_bytes_for_content_type(resp_ct, method)
                            declared_len = resp.headers.get("Content-Length")
                            if declared_len and declared_len.strip().isdigit() and int(declared_len.strip()) > max_allowed:
                                raise SnapshotSizeLimitError(
                                    f"Declared Content-Length {declared_len} exceeds limit {max_allowed} bytes."
                                )

                            # Stream body enforcing total active network deadline and decoded + wire byte limits
                            chunks: List[bytes] = []
                            decoded_total = 0
                            for chunk in resp.iter_bytes():
                                if (clock_fn() - overall_started_at) > overall_timeout:
                                    raise httpx.ReadTimeout(f"Overall collection budget exceeded ({overall_timeout}s).")
                                if (network_elapsed + max(0.0, clock_fn() - hop_net_start)) > total_timeout:
                                    raise httpx.ReadTimeout(f"Stream total network duration exceeded ({total_timeout}s).")
                                decoded_total += len(chunk)
                                if decoded_total > max_allowed or resp.num_bytes_downloaded > max_allowed:
                                    raise SnapshotSizeLimitError(
                                        f"Streamed response exceeded maximum {max_allowed} bytes."
                                    )
                                chunks.append(chunk)

                            body_bytes = b"".join(chunks)
                            fetched_iso = utc_now_iso()
                            resp_etag = resp.headers.get("ETag")
                            resp_last_mod = resp.headers.get("Last-Modified")

                            snap_res = save_snapshot(
                                source_id=source_id,
                                source_url=norm_url,
                                final_url=current_url,
                                http_status=200,
                                content_type=resp_ct,
                                content_bytes=body_bytes,
                                fetched_at=fetched_iso,
                                etag=resp_etag,
                                last_modified=resp_last_mod,
                                collection_method=method,
                                snapshot_col=snapshot_col,
                                snapshot_dir=snapshot_dir,
                                persist_artifact=persist_artifact,
                            )
                            prev_hash = source.get("last_content_hash")
                            changed = snap_res["created"] and (prev_hash != snap_res["sha256_hash"])
                            outcome_status = "collected" if snap_res["created"] else "deduplicated"
                            record_collection_outcome(
                                source_id,
                                http_status=200,
                                collection_status=outcome_status,
                                fetched_at=fetched_iso,
                                etag=resp_etag,
                                last_modified=resp_last_mod,
                                content_hash=snap_res["sha256_hash"],
                                content_changed=changed,
                                col=registry_col,
                                audit_col=audit_col,
                            )
                            return {
                                "source_id": source_id,
                                "status": outcome_status,
                                "http_status": 200,
                                "final_url": current_url,
                                "snapshot": snap_res["snapshot"],
                                "deduplicated": snap_res["deduplicated"],
                            }

                except (SSRFBlockedError, ContentTypeRejectedError, SnapshotSizeLimitError, SnapshotStorageError) as exc:
                    record_collection_outcome(
                        source_id,
                        http_status=None,
                        collection_status="rejected",
                        error_message=str(exc),
                        col=registry_col,
                        audit_col=audit_col,
                    )
                    raise
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    if attempt < MAX_RETRY_COUNT:
                        backoff = (2 ** attempt) + jitter_fn(0.1, 0.5)
                        sleep_fn(backoff)
                        attempt += 1
                        continue
                    record_collection_outcome(
                        source_id,
                        http_status=None,
                        collection_status="network_error",
                        error_message=str(exc),
                        col=registry_col,
                        audit_col=audit_col,
                    )
                    return {"source_id": source_id, "status": "network_error", "error": str(exc)}
        finally:
            if owns_transport:
                eff_transport.close()


def run_due_collection_batch(
    *,
    limit: int = 10,
    lock_id: str = "stage2b_collector_global",
    ttl_seconds: int = 600,
    transport: Optional[httpx.BaseTransport] = None,
    robots_cache: Optional[RobotsPolicyCache] = None,
    rate_limiter: Optional[DomainRateLimiter] = None,
    registry_col=None,
    snapshot_col=None,
    run_col=None,
    lock_col=None,
    audit_col=None,
    snapshot_dir: Optional[Path] = None,
    persist_artifact: bool = True,
    sleep_fn: Callable[[float], None] = time.sleep,
    clock_fn: Callable[[], float] = time.monotonic,
) -> Dict[str, Any]:
    """Execute one locked collection batch across due approved sources and log CollectorRun."""
    eff_runs = run_col if run_col is not None else get_collector_runs_collection()
    eff_locks = lock_col if lock_col is not None else get_collector_locks_collection()
    run_id = f"run_{uuid.uuid4().hex[:16]}"
    started_at = utc_now_iso()

    lease = acquire_collector_lock(
        lock_id=lock_id,
        ttl_seconds=ttl_seconds,
        purpose="stage2b_collection_batch",
        lock_col=eff_locks,
    )
    if lease is None:
        skipped_run = CollectorRun(
            run_id=run_id,
            started_at=started_at,
            finished_at=utc_now_iso(),
            status="skipped_locked",
        ).model_dump(mode="json")
        eff_runs.insert_one(skipped_run)
        return sanitize_mongo_doc(skipped_run)

    run_doc = CollectorRun(run_id=run_id, started_at=started_at, status="running").model_dump(mode="json")
    eff_runs.insert_one(run_doc)

    sources_attempted = 0
    sources_collected = 0
    sources_not_modified = 0
    sources_skipped = 0
    sources_failed = 0
    snapshots_created = 0
    snapshots_deduplicated = 0
    errors: List[str] = []

    eff_robots = robots_cache or RobotsPolicyCache(clock_fn=clock_fn)
    eff_limiter = rate_limiter or DomainRateLimiter(clock_fn=clock_fn, sleep_fn=sleep_fn)

    try:
        due_sources = list_due_approved_sources(limit=limit, col=registry_col)
        for src in due_sources:
            sources_attempted += 1
            sid = str(src.get("source_id") or "")
            try:
                res = collect_approved_source(
                    src,
                    transport=transport,
                    robots_cache=eff_robots,
                    rate_limiter=eff_limiter,
                    snapshot_col=snapshot_col,
                    registry_col=registry_col,
                    audit_col=audit_col,
                    snapshot_dir=snapshot_dir,
                    persist_artifact=persist_artifact,
                    sleep_fn=sleep_fn,
                    clock_fn=clock_fn,
                )
                st = res.get("status")
                if st == "collected":
                    sources_collected += 1
                    snapshots_created += 1
                elif st == "deduplicated":
                    sources_collected += 1
                    snapshots_deduplicated += 1
                elif st == "not_modified":
                    sources_not_modified += 1
                elif st in {"robots_disallowed", "robots_unavailable"}:
                    sources_skipped += 1
                else:
                    sources_failed += 1
                    if res.get("error"):
                        errors.append(f"{sid}: {res['error']}")
            except Exception as exc:
                sources_failed += 1
                errors.append(f"{sid}: {exc}")

        final_status = "completed_with_errors" if sources_failed > 0 else "completed"
    finally:
        release_collector_lock(lock_id, lease.owner_token, lock_col=eff_locks)

    finished_at = utc_now_iso()
    final_updates = {
        "finished_at": finished_at,
        "status": final_status,
        "sources_attempted": sources_attempted,
        "sources_collected": sources_collected,
        "sources_not_modified": sources_not_modified,
        "sources_skipped": sources_skipped,
        "sources_failed": sources_failed,
        "snapshots_created": snapshots_created,
        "snapshots_deduplicated": snapshots_deduplicated,
        "errors": errors,
    }
    eff_runs.update_one({"run_id": run_id}, {"$set": final_updates}, upsert=False)

    try:
        record_audit_event(
            action="collector_run_completed",
            target_type="collector_run",
            target_id=run_id,
            actor_type="collector_worker",
            change_summary={
                "status": final_status,
                "sources_attempted": sources_attempted,
                "sources_collected": sources_collected,
                "sources_not_modified": sources_not_modified,
                "sources_skipped": sources_skipped,
                "sources_failed": sources_failed,
            },
            audit_col=audit_col,
        )
    except Exception:
        pass

    return sanitize_mongo_doc({**run_doc, **final_updates})
