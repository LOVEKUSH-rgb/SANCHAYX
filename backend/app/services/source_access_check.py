"""Authenticated Read-Only Source Access Pre-Flight Check for Stage 2D Onboarding."""

import re
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.database import get_audit_logs_collection, get_source_registry_collection
from app.schemas_intelligence import AccessCheckPreflightResult
from app.services.serialization import sanitize_mongo_doc
from app.services.source_collector import (
    DEFAULT_CONNECT_TIMEOUT,
    DEFAULT_POOL_TIMEOUT,
    DEFAULT_READ_TIMEOUT,
    DEFAULT_WRITE_TIMEOUT,
    MAX_REDIRECTS,
    MIN_DOMAIN_DELAY_SECONDS,
    DomainRateLimiter,
    RobotsPolicyCache,
    SSRFSafeHTTPTransport,
    SSRFBlockedError,
    _validate_redirect_target,
    get_collector_user_agent,
)
from app.services.source_registry import (
    AuditPersistenceError,
    _is_official_domain_pattern,
    record_audit_event,
    utc_now_iso,
    validate_and_normalize_source_url,
)

MAX_PREFLIGHT_SAMPLE_BYTES = 256 * 1024  # 256 KB bounded inspection sample
_SPA_ROOT_RE = re.compile(r'id=["\'](?:root|app|__next|__nuxt)["\']', re.IGNORECASE)
_JS_REQUIRED_RE = re.compile(r"enable javascript|javascript is required|you need to enable javascript", re.IGNORECASE)


def _detect_spa_or_empty_html(raw_bytes: bytes) -> Tuple[bool, bool]:
    """Return (likely_js_spa_shell, empty_response) safely from bounded HTML sample."""
    text = raw_bytes.decode("utf-8", errors="replace").strip()
    if not text:
        return False, True
    soup = BeautifulSoup(text, "html.parser")
    script_count = len(soup.find_all("script"))
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    visible = re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()
    if not visible:
        if script_count > 0 or _SPA_ROOT_RE.search(text):
            return True, True
        return False, True
    if _JS_REQUIRED_RE.search(visible) and len(visible) < 300:
        return True, False
    if _SPA_ROOT_RE.search(text) and script_count >= 1 and len(visible) < 120:
        return True, False
    return False, False


def _persist_access_check_metadata(
    source_id: str,
    existing_doc: Dict[str, Any],
    result_dict: Dict[str, Any],
    *,
    registry_col,
    audit_col,
    actor_type: str,
    reviewer_id: Optional[str],
) -> None:
    """
    Record read-only preflight evidence in source_registry without altering enabled,
    crawl_allowed, verification_state, or collection_method. Rolls back on audit failure.
    """
    prev_last_check = existing_doc.get("last_access_check")
    prev_robots_checked_at = (existing_doc.get("access_policy") or {}).get("robots_checked_at")

    updates = {
        "last_access_check": result_dict,
        "access_policy.robots_checked_at": result_dict["checked_at"],
        "updated_at": result_dict["checked_at"],
    }
    registry_col.update_one({"source_id": source_id}, {"$set": updates}, upsert=False)
    try:
        record_audit_event(
            action="source_access_checked",
            target_type="source_registry",
            target_id=source_id,
            actor_type=actor_type,
            change_summary={
                "reviewed_by": reviewer_id,
                "checked_url": result_dict["checked_url"],
                "final_url": result_dict["final_url"],
                "technical_accessible": result_dict["technical_accessible"],
                "robots_allowed": result_dict["robots_allowed"],
                "content_type_supported": result_dict["content_type_supported"],
                "recommended_collection_method": result_dict["recommended_collection_method"],
            },
            audit_col=audit_col,
        )
    except Exception as exc:
        try:
            registry_col.update_one(
                {"source_id": source_id},
                {
                    "$set": {
                        "last_access_check": prev_last_check,
                        "access_policy.robots_checked_at": prev_robots_checked_at,
                    }
                },
                upsert=False,
            )
        except Exception:
            pass
        raise AuditPersistenceError(
            f"Audit persistence failed during access check for '{source_id}': {exc}"
        ) from exc


def run_source_access_preflight(
    source_id: str,
    *,
    source_url_override: Optional[str] = None,
    transport: Optional[httpx.BaseTransport] = None,
    robots_cache: Optional[RobotsPolicyCache] = None,
    rate_limiter: Optional[DomainRateLimiter] = None,
    registry_col=None,
    audit_col=None,
    actor_type: str = "admin_api",
    reviewer_id: Optional[str] = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    clock_fn: Callable[[], float] = time.monotonic,
    connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
    read_timeout: float = DEFAULT_READ_TIMEOUT,
) -> Dict[str, Any]:
    """
    Execute an SSRF-safe, read-only technical access pre-flight for one source.
    Never modifies enabled, crawl_allowed, verification_state, or collection_method.
    Never treats robots.txt or HTTP 200 as legal authorization.
    """
    eff_reg = registry_col if registry_col is not None else get_source_registry_collection()
    eff_aud = audit_col if audit_col is not None else get_audit_logs_collection()

    existing_raw = eff_reg.find_one({"source_id": source_id})
    if not existing_raw:
        raise ValueError(f"Source '{source_id}' not found.")
    existing = sanitize_mongo_doc(existing_raw)

    target_url_raw = (source_url_override or existing.get("source_url") or "").strip()
    declared_domain = str(existing.get("official_domain") or "").strip()
    now_iso = utc_now_iso()
    warnings: List[str] = []
    errors: List[str] = []

    try:
        checked_url, official_domain = validate_and_normalize_source_url(target_url_raw, declared_domain or None)
    except ValueError as exc:
        err_result = AccessCheckPreflightResult(
            source_id=source_id,
            checked_url=target_url_raw or "",
            final_url=None,
            checked_at=now_iso,
            technical_accessible=False,
            robots_allowed=False,
            robots_status_reason="invalid_or_ssrf_url",
            crawl_delay_seconds=MIN_DOMAIN_DELAY_SECONDS,
            content_type=None,
            content_type_supported=False,
            http_status=None,
            redirect_count=0,
            official_domain_valid=False,
            is_official_gov_domain=_is_official_domain_pattern(declared_domain),
            recommended_collection_method="manual_only",
            warnings=[],
            errors=[str(exc)],
        ).model_dump(mode="json")
        _persist_access_check_metadata(
            source_id,
            existing,
            err_result,
            registry_col=eff_reg,
            audit_col=eff_aud,
            actor_type=actor_type,
            reviewer_id=reviewer_id,
        )
        return err_result

    is_gov_dom = _is_official_domain_pattern(official_domain)
    if not is_gov_dom:
        warnings.append(f"domain_not_in_recognized_gov_suffixes:{official_domain}")
    if urlparse(checked_url).scheme != "https":
        warnings.append("source_url_uses_http_prefer_https_upgrade")

    policy = existing.get("access_policy") if isinstance(existing.get("access_policy"), dict) else {}
    policy_min_delay = float(policy.get("min_delay_seconds") or MIN_DOMAIN_DELAY_SECONDS)
    raw_ports = policy.get("allowed_ports") or ([policy["allowed_port"]] if policy.get("allowed_port") is not None else [])
    allowed_ports: Set[int] = {int(p) for p in raw_ports if isinstance(p, int) or str(p).isdigit()}
    user_agent = get_collector_user_agent()

    eff_robots = robots_cache or RobotsPolicyCache(clock_fn=clock_fn)
    eff_limiter = rate_limiter or DomainRateLimiter(clock_fn=clock_fn, sleep_fn=sleep_fn)
    eff_transport = transport or SSRFSafeHTTPTransport()
    owns_transport = transport is None
    timeout_cfg = httpx.Timeout(
        connect=connect_timeout,
        read=read_timeout,
        write=DEFAULT_WRITE_TIMEOUT,
        pool=DEFAULT_POOL_TIMEOUT,
    )

    robots_allowed = False
    robots_reason = "robots_not_checked"
    eff_delay = max(MIN_DOMAIN_DELAY_SECONDS, policy_min_delay)
    http_status: Optional[int] = None
    final_url: Optional[str] = checked_url
    content_type: Optional[str] = None
    content_type_supported = False
    technical_accessible = False
    domain_ok = True
    redirect_count = 0
    likely_js_spa = False
    empty_resp = False
    rec_method = "manual_only"

    with httpx.Client(
        transport=eff_transport,
        timeout=timeout_cfg,
        follow_redirects=False,
        trust_env=False,
    ) as client:
        try:
            robots_allowed, parsed_delay, robots_reason = eff_robots.check_permission(
                client=client,
                target_url=checked_url,
                official_domain=official_domain,
                user_agent=user_agent,
                rate_limiter=eff_limiter,
                min_delay_seconds=policy_min_delay,
            )
            eff_delay = max(MIN_DOMAIN_DELAY_SECONDS, policy_min_delay, parsed_delay or 0.0)
            if not robots_allowed:
                warnings.append(f"robots_blocked:{robots_reason}")

            # Perform bounded header/sample GET check with manual redirect validation
            current_url = checked_url
            visited: Set[str] = {checked_url}
            while True:
                eff_limiter.wait_if_needed(official_domain, eff_delay)
                with client.stream("GET", current_url, headers={"User-Agent": user_agent}) as resp:
                    http_status = resp.status_code
                    final_url = str(resp.url)
                    if http_status in {301, 302, 303, 307, 308}:
                        loc = resp.headers.get("Location")
                        if not loc:
                            errors.append(f"Redirect HTTP {http_status} missing Location header.")
                            break
                        if redirect_count >= MAX_REDIRECTS:
                            errors.append(f"Exceeded max redirects ({MAX_REDIRECTS}).")
                            break
                        next_url = urljoin(current_url, loc)
                        current_url = _validate_redirect_target(
                            current_url,
                            next_url,
                            official_domain=official_domain,
                            visited=visited,
                            allowed_ports=allowed_ports,
                        )
                        visited.add(current_url)
                        redirect_count += 1
                        continue

                    raw_ct = resp.headers.get("Content-Type") or ""
                    mime = raw_ct.split(";", 1)[0].strip().lower()
                    content_type = mime or None

                    if http_status == 200:
                        technical_accessible = True
                        if mime in {"text/html", "application/xhtml+xml"}:
                            chunks: List[bytes] = []
                            total = 0
                            for chunk in resp.iter_bytes():
                                take = chunk[: MAX_PREFLIGHT_SAMPLE_BYTES - total]
                                if take:
                                    chunks.append(take)
                                    total += len(take)
                                if total >= MAX_PREFLIGHT_SAMPLE_BYTES:
                                    break
                            sample_bytes = b"".join(chunks)
                            likely_js_spa, empty_resp = _detect_spa_or_empty_html(sample_bytes)
                            if empty_resp:
                                warnings.append("empty_html_response")
                            if likely_js_spa:
                                warnings.append("likely_js_only_spa_shell_requires_manual_or_browser_review")
                                content_type_supported = True
                                rec_method = "manual_only"
                            else:
                                content_type_supported = not empty_resp
                                rec_method = "http_html" if (robots_allowed and not empty_resp) else "manual_only"
                        elif mime == "application/pdf":
                            first_chunk = b""
                            for chunk in resp.iter_bytes():
                                first_chunk = chunk[:16]
                                break
                            if first_chunk.startswith(b"%PDF-"):
                                content_type_supported = True
                                rec_method = "http_pdf" if robots_allowed else "manual_only"
                            else:
                                content_type_supported = False
                                errors.append("application/pdf response does not start with %PDF- signature.")
                        else:
                            content_type_supported = False
                            warnings.append(f"unsupported_content_type:{mime or 'unknown'}")
                    else:
                        errors.append(f"HTTP probe returned status {http_status}.")
                    break
        except (SSRFBlockedError, ValueError) as exc:
            domain_ok = False
            errors.append(str(exc))
        except Exception as exc:
            errors.append(f"Transport/probe failed: {exc}")
        finally:
            if owns_transport:
                eff_transport.close()

    if not robots_allowed:
        rec_method = "manual_only"

    res_doc = AccessCheckPreflightResult(
        source_id=source_id,
        checked_url=checked_url,
        final_url=final_url,
        checked_at=now_iso,
        technical_accessible=technical_accessible,
        robots_allowed=robots_allowed,
        robots_status_reason=robots_reason,
        crawl_delay_seconds=eff_delay,
        content_type=content_type,
        content_type_supported=content_type_supported,
        http_status=http_status,
        redirect_count=redirect_count,
        official_domain_valid=domain_ok,
        is_official_gov_domain=is_gov_dom,
        likely_js_spa_shell=likely_js_spa,
        empty_response=empty_resp,
        terms_review_required=True,
        administrator_approval_required=True,
        recommended_collection_method=rec_method,  # type: ignore[arg-type]
        warnings=list(dict.fromkeys(warnings)),
        errors=list(dict.fromkeys(errors)),
    ).model_dump(mode="json")

    _persist_access_check_metadata(
        source_id,
        existing,
        res_doc,
        registry_col=eff_reg,
        audit_col=eff_aud,
        actor_type=actor_type,
        reviewer_id=reviewer_id,
    )
    return res_doc
