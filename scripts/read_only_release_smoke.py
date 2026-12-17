"""Measure GET-only API behavior and concurrent latency percentiles (p50/p95/p99); never seed or mutate records."""
import argparse
import concurrent.futures
import http.client
import json
import math
import ssl
import sys
import threading
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit


def calc_percentile(data: list[float], pct: float) -> float:
    """Calculate the p-th percentile using linear interpolation (NFR-02/06)."""
    if not data:
        return 0.0
    s = sorted(data)
    k = (len(s) - 1) * (pct / 100.0)
    floor_idx = math.floor(k)
    ceil_idx = math.ceil(k)
    if floor_idx == ceil_idx:
        return s[int(k)]
    return s[floor_idx] * (ceil_idx - k) + s[ceil_idx] * (k - floor_idx)


def validate_base_origin(raw_base: str):
    """Validate loopback HTTP or deployed HTTPS origin without credentials, path, query, or fragment."""
    cleaned = raw_base.rstrip("/")
    target = urlsplit(cleaned)
    is_loopback_http = target.scheme == "http" and target.hostname in {"127.0.0.1", "localhost"}
    is_remote_https = target.scheme == "https" and bool(target.hostname)
    if (
        not (is_loopback_http or is_remote_https)
        or target.username
        or target.password
        or target.path
        or target.query
        or target.fragment
    ):
        raise ValueError(
            "Use a loopback HTTP origin (127.0.0.1/localhost) or an HTTPS origin without credentials or path"
        )
    return cleaned, target


def _raw_http_get(target, path: str, timeout: float = 15.0, conn=None):
    """Perform a single GET request via http.client, returning (status, payload, elapsed_ms, conn)."""
    own_conn = conn is None
    port = target.port or (443 if target.scheme == "https" else 80)
    headers = {"Accept": "application/json", "User-Agent": "QAD-08-benchmark-smoke"}
    started = perf_counter()

    for attempt in range(2):
        try:
            if conn is None:
                if target.scheme == "https":
                    conn = http.client.HTTPSConnection(
                        target.hostname, port, timeout=timeout, context=ssl.create_default_context()
                    )
                else:
                    conn = http.client.HTTPConnection(target.hostname, port, timeout=timeout)
            conn.request("GET", path, headers=headers)
            response = conn.getresponse()
            raw_body = response.read()
            status = response.status
            elapsed_ms = (perf_counter() - started) * 1000
            try:
                payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            except Exception:
                payload = {}
            if own_conn:
                conn.close()
                conn = None
            return status, elapsed_ms, payload, None, conn
        except (http.client.HTTPException, OSError) as exc:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
                conn = None
            if attempt == 0 and not own_conn:
                # Reconnect once if a pooled keep-alive socket was closed by the server
                continue
            elapsed_ms = (perf_counter() - started) * 1000
            return 0, elapsed_ms, {}, str(exc), None


def detect_api_mode(target, requested_mode: str) -> str:
    """Detect whether the target origin proxies /api/* (Nginx/Vite) or serves FastAPI directly."""
    if requested_mode != "auto":
        return requested_mode
    if target.port == 8000:
        return "direct"
    if target.port in {5173, 8080}:
        return "proxy"

    # Probe /api/ready vs /ready and require JSON readiness payload (SPA fallback returns HTML 200 on /ready)
    st, _, payload, _, _ = _raw_http_get(target, "/api/ready", timeout=10.0)
    if st == 200 and isinstance(payload, dict) and "status" in payload:
        return "proxy"
    st_direct, _, payload_direct, _, _ = _raw_http_get(target, "/ready", timeout=10.0)
    if st_direct == 200 and isinstance(payload_direct, dict) and "status" in payload_direct:
        return "direct"
    return "proxy"


def format_path(api_path: str, mode: str) -> str:
    """Prefix /api when targeting the frontend Nginx/Vite reverse proxy (strips one /api prefix)."""
    return f"/api{api_path}" if mode == "proxy" else api_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base",
        default="http://127.0.0.1:5173",
        help="Target base origin (e.g. http://127.0.0.1:5173, http://127.0.0.1:8000, or https://...)",
    )
    parser.add_argument(
        "--api-mode",
        choices=["auto", "proxy", "direct"],
        default="auto",
        help="Route mode: 'proxy' prepends /api (Vite/Nginx), 'direct' hits FastAPI paths as-is",
    )
    parser.add_argument("--concurrency", type=int, default=5, help="Concurrent worker threads for load benchmarking")
    parser.add_argument(
        "--iterations",
        type=int,
        default=12,
        help="Measured requests per benchmarked route (default 12 keeps 6 college routes under 120 req/min rate limit)",
    )
    parser.add_argument("--sla-ms", type=float, default=800.0, help="p95 latency SLA threshold in ms (NFR-02/NFR-06)")
    parser.add_argument("--no-keepalive", action="store_true", help="Open a fresh TCP/TLS connection per request")
    parser.add_argument("--strict", action="store_true", help="Fail if pending unmerged v4.1 routes return 404")
    parser.add_argument(
        "--allow-sla-fail",
        action="store_true",
        help="Save report and exit 0 even when an endpoint exceeds the p95 SLA threshold",
    )
    parser.add_argument("--out", type=Path, default=Path(".test-support/final-handoff/read-only-smoke.json"))
    args = parser.parse_args()

    try:
        base, target = validate_base_origin(args.base)
    except ValueError as exc:
        parser.error(str(exc))

    mode = detect_api_mode(target, args.api_mode)

    # Canonical FastAPI paths: (path, expected_status, is_benchmarked_list, is_v41_new, resource_bucket)
    # Note: /api/v1/hackathons/ keeps its trailing slash to avoid FastAPI 307 redirect to internal hostnames.
    endpoints = [
        # Health & System Readiness
        ("/ready", 200, False, False, "exempt"),
        ("/api/v1/health", 200, False, False, "exempt"),
        ("/api/v1/predictions/readiness", 200, False, False, "predictions"),
        ("/api/v1/admin/stats", 401, False, False, "admin"),

        # Hackathons (v4.1 versioned route)
        ("/api/v1/hackathons/?page=1&page_size=12", 200, True, False, "hackathons"),

        # AISHE Colleges (54,522+ rows) - Query, Filter, Facet & Validation
        ("/api/v1/colleges?page=1&page_size=25", 200, True, False, "colleges"),
        ("/api/v1/colleges?state=Uttar%20Pradesh&page_size=10", 200, True, False, "colleges"),
        ("/api/v1/colleges?state=Gujarat&page_size=10", 200, True, False, "colleges"),
        ("/api/v1/colleges?state=Maharashtra&page_size=10", 200, True, False, "colleges"),
        ("/api/v1/colleges?q=University&page_size=25", 200, True, False, "colleges"),
        ("/api/v1/colleges/facets", 200, True, False, "colleges"),
        ("/api/v1/colleges?page=0", 422, False, False, "colleges"),

        # v4.1 Discovery: Jobs & Internships
        ("/api/v1/jobs?page=1&page_size=10", 200, True, True, "jobs"),
        ("/api/v1/internships?page=1&page_size=10", 200, True, True, "internships"),

        # v4.1 Discovery: Investors Directory
        ("/api/v1/investors?page=1&page_size=10", 200, True, True, "investors"),

        # v4.1 Global Unified Search & Analytics Summary
        ("/api/v1/search?q=technology&page=1&page_size=10", 200, True, True, "search"),
        ("/api/v1/analytics/summary", 200, True, True, "analytics"),
    ]

    checks = {}
    failures = []
    thread_local = threading.local()
    active_conns = []
    conns_lock = threading.Lock()

    def worker_request(req_path: str):
        conn = None if args.no_keepalive else getattr(thread_local, "conn", None)
        status, ms, payload, err, new_conn = _raw_http_get(target, req_path, timeout=15.0, conn=conn)
        if not args.no_keepalive:
            thread_local.conn = new_conn
            if new_conn is not None and new_conn is not conn:
                with conns_lock:
                    active_conns.append(new_conn)
        return status, ms, payload, err

    print("\n" + "=" * 96)
    print(f"HACKATHON RADAR FINDER v4.1 - CONCURRENT LATENCY BENCHMARK (TARGET: p95 < {args.sla_ms:.0f}ms)")
    print(
        f"Base Origin: {base} | Mode: {mode} | Concurrency: {args.concurrency} | "
        f"Samples/Route: {args.iterations} | Keep-Alive: {not args.no_keepalive}"
    )
    print("=" * 96)
    print(f"{'Endpoint':<48} | {'p50':>8} | {'p95':>8} | {'p99':>8} | {'Status':<16}")
    print("-" * 96)

    try:
        for raw_path, expected_status, is_benchmark, is_v41_new, bucket in endpoints:
            req_path = format_path(raw_path, mode)

            # 1. Warm-up request (establishes TCP/TLS & DB pool without polluting p95)
            warmup_status, warmup_ms, warmup_payload, warmup_err, _ = _raw_http_get(target, req_path, timeout=15.0)
            if warmup_err:
                raise ConnectionError(f"Could not connect to {base}{req_path}: {warmup_err}")

            if warmup_status == 404 and is_v41_new and not args.strict:
                checks[req_path] = {
                    "http_status": 404,
                    "status": "PENDING_INTEGRATION",
                    "note": "Route not yet mounted on target environment",
                }
                print(f"{req_path:<48} | {'-':>8} | {'-':>8} | {'-':>8} | PENDING_INTEG")
                continue

            if warmup_status != expected_status:
                msg = f"HTTP {warmup_status} (expected {expected_status}) on {req_path}"
                if warmup_status == 429:
                    msg += f" - rate limit hit on '{bucket}' bucket (120 req/60s)"
                failures.append(msg)
                checks[req_path] = {"http_status": warmup_status, "expected_status": expected_status, "error": msg}
                print(f"{req_path:<48} | {'-':>8} | {'-':>8} | {'-':>8} | FAIL ({warmup_status})")
                continue

            # 2. Concurrent load benchmark
            num_requests = args.iterations if is_benchmark else 1
            timings = []
            last_payload = warmup_payload
            status_errors = []

            if num_requests > 1:
                with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as executor:
                    futures = [executor.submit(worker_request, req_path) for _ in range(num_requests)]
                    for future in concurrent.futures.as_completed(futures):
                        st, ms, payload, err = future.result()
                        if err or st != expected_status:
                            status_errors.append(err or f"HTTP {st}")
                        else:
                            timings.append(ms)
                            if payload:
                                last_payload = payload
            else:
                st, ms, payload, err = worker_request(req_path)
                if err or st != expected_status:
                    status_errors.append(err or f"HTTP {st}")
                else:
                    timings.append(ms)
                    if payload:
                        last_payload = payload

            if status_errors:
                msg = f"{len(status_errors)}/{num_requests} requests failed on {req_path}: {status_errors[0]}"
                failures.append(msg)
                checks[req_path] = {
                    "http_status": expected_status,
                    "successful_requests": len(timings),
                    "failed_requests": len(status_errors),
                    "error": msg,
                }
                print(f"{req_path:<48} | {'-':>8} | {'-':>8} | {'-':>8} | FAIL ({status_errors[0][:10]})")
                continue

            p50 = round(calc_percentile(timings, 50), 2)
            p95 = round(calc_percentile(timings, 95), 2)
            p99 = round(calc_percentile(timings, 99), 2)
            sla_passed = (p95 < args.sla_ms) if is_benchmark else True

            if is_benchmark and not sla_passed:
                failures.append(f"SLA violation on {req_path}: p95={p95}ms >= {args.sla_ms}ms")

            check_data = {
                "http_status": expected_status,
                "requests": len(timings),
                "warmup_ms": round(warmup_ms, 2),
                "p50_ms": p50,
                "p95_ms": p95,
                "p99_ms": p99,
                "min_ms": round(min(timings), 2),
                "max_ms": round(max(timings), 2),
                "sla_target": f"< {args.sla_ms:.0f}ms",
                "sla_passed": sla_passed,
            }

            if isinstance(last_payload, dict):
                if "total" in last_payload:
                    check_data["total"] = last_payload["total"]
                if "hackathons_total" in last_payload:
                    check_data["hackathons_total"] = last_payload["hackathons_total"]
                if raw_path.endswith("/predictions/readiness"):
                    readiness = last_payload.get("data", {})
                    if readiness.get("public_predictions_enabled") is not False:
                        failures.append(f"public_predictions_enabled must be False on {req_path}")
                    check_data["status"] = readiness.get("status")

            checks[req_path] = check_data
            if not is_benchmark:
                status_label = "PASS"
            elif sla_passed:
                status_label = f"PASS (<{args.sla_ms:.0f}ms)"
            else:
                status_label = f"SLA FAIL (>={args.sla_ms:.0f}ms)"
            print(f"{req_path:<48} | {p50:>6.1f}ms | {p95:>6.1f}ms | {p99:>6.1f}ms | {status_label}")
    finally:
        for conn in active_conns:
            try:
                conn.close()
            except Exception:
                pass

    print("=" * 96 + "\n")

    # 4. Always write benchmark artifact before enforcing exit status
    args.out.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "method": "GET only, concurrent benchmark and smoke verification",
        "base": base,
        "api_mode": mode,
        "keep_alive": not args.no_keepalive,
        "concurrency": args.concurrency,
        "sla_threshold_ms": args.sla_ms,
        "passed": len(failures) == 0,
        "failures": failures,
        "checks": checks,
    }
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Benchmark results saved to: {args.out}\n")

    if failures:
        print("Detected failures / SLA breaches:")
        for item in failures:
            print(f"  - {item}")
        if not args.allow_sla_fail:
            sys.exit(1)


if __name__ == "__main__":
    main()
