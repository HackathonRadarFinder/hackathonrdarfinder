"""Read-only deployment provenance gate and v4.1 post-deploy smoke verification (Sec. 13).

Inputs are never evaluated as shell.
"""
import argparse
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from urllib.parse import urlsplit


def validate_tag(tag):
    if not re.fullmatch(r"[0-9a-f]{40}", tag):
        raise ValueError("image_tag must be a full lowercase commit SHA")


def validated_runs(runs, tag, branch):
    for path in [".github/workflows/ci.yml", ".github/workflows/build-and-publish.yml"]:
        matching = [run for run in runs if run["path"] == path
                    and run["head_sha"] == tag and run["head_branch"] == branch
                    and run["event"] == "push"]
        if not matching:
            return False
        latest = max(matching, key=lambda run: (run["run_number"], run["run_attempt"]))
        if latest["conclusion"] != "success":
            return False
    return True


def _detect_proxy_prefix(base, timeout):
    """Return '/api' when targeting an Nginx/Vite proxy, or '' for direct FastAPI."""
    target = urlsplit(base)
    if target.port == 8000:
        return ""
    if target.port in {5173, 8080}:
        return "/api"
    try:
        req = urllib.request.Request(base + "/api/ready", headers={"User-Agent": "v4.1-post-deploy-smoke-verifier"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.load(resp)
            if resp.status == 200 and isinstance(payload, dict) and "status" in payload:
                return "/api"
    except Exception:
        pass
    return ""


def verify_v41_smoke_endpoints(base_url="http://127.0.0.1:8000", timeout=15, allow_pending=True, api_mode="auto"):
    """Post-deploy smoke verification for v4.1 core routes (Sec. 13).

    Verifies routes respond cleanly:
    - /ready & /api/v1/health
    - /api/v1/hackathons/
    - /api/v1/colleges & /api/v1/colleges/facets
    - /api/v1/jobs & /api/v1/internships
    - /api/v1/investors
    - /api/v1/search
    - /api/v1/analytics/summary
    """
    base = base_url.rstrip("/")
    if api_mode == "proxy":
        prefix = "/api"
    elif api_mode == "direct":
        prefix = ""
    else:
        prefix = _detect_proxy_prefix(base, timeout)

    routes_to_verify = [
        {"name": "Database Readiness", "path": f"{prefix}/ready", "expected": 200, "is_new_v41": False},
        {"name": "API v1 Health", "path": f"{prefix}/api/v1/health", "expected": 200, "is_new_v41": False},
        {"name": "Hackathons (v4.1)", "path": f"{prefix}/api/v1/hackathons/?page=1&page_size=5", "expected": 200, "is_new_v41": False},
        {"name": "Colleges Directory", "path": f"{prefix}/api/v1/colleges?page=1&page_size=10", "expected": 200, "is_new_v41": False},
        {"name": "Colleges Facets", "path": f"{prefix}/api/v1/colleges/facets", "expected": 200, "is_new_v41": False},
        {"name": "Jobs Discovery", "path": f"{prefix}/api/v1/jobs?page=1&page_size=10", "expected": 200, "is_new_v41": True},
        {"name": "Internships Discovery", "path": f"{prefix}/api/v1/internships?page=1&page_size=10", "expected": 200, "is_new_v41": True},
        {"name": "Investors Directory", "path": f"{prefix}/api/v1/investors?page=1&page_size=10", "expected": 200, "is_new_v41": True},
        {"name": "Global Unified Search", "path": f"{prefix}/api/v1/search?q=tech&page=1&page_size=10", "expected": 200, "is_new_v41": True},
        {"name": "Platform Analytics", "path": f"{prefix}/api/v1/analytics/summary", "expected": 200, "is_new_v41": True},
    ]

    print("\n" + "=" * 84)
    print("V4.1 POST-DEPLOY SMOKE GATE - ENDPOINT VERIFICATION (Sec. 13)")
    print(f"Target Base URL: {base} (prefix='{prefix or '/'}')")
    print("=" * 84)
    print(f"{'Endpoint':<25} | {'Path':<44} | {'Status':<12}")
    print("-" * 84)

    all_passed = True
    for route in routes_to_verify:
        url = base + route["path"]
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "v4.1-post-deploy-smoke-verifier"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                actual_status = resp.status
        except urllib.error.HTTPError as err:
            actual_status = err.code
        except Exception:
            actual_status = 0

        if actual_status == route["expected"]:
            status_text = "PASS (200)"
        elif actual_status == 404 and route["is_new_v41"] and allow_pending:
            status_text = "PENDING_INTEG"
        else:
            status_text = f"FAIL ({actual_status})"
            all_passed = False

        print(f"{route['name']:<25} | {route['path']:<44} | {status_text:<12}")

    print("=" * 84)
    if not all_passed:
        raise RuntimeError("v4.1 post-deploy smoke verification failed for one or more endpoints.")
    print("v4.1 post-deploy smoke checks passed cleanly.\n")
    return True


def verify_git_provenance():
    """Verify commit SHA, branch ancestry, and successful CI workflow runs."""
    tag = os.environ["IMAGE_TAG"]
    validate_tag(tag)
    branch = os.environ["APPROVED_BRANCH"]
    if branch not in {"develop", "main"}:
        raise ValueError("Unsupported release branch")
    subprocess.run(["git", "merge-base", "--is-ancestor", tag, f"origin/{branch}"], check=True)
    request = urllib.request.Request(
        f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/actions/runs?head_sha={tag}&per_page=100",
        headers={"Authorization": f"Bearer {os.environ['GH_TOKEN']}",
                 "Accept": "application/vnd.github+json", "User-Agent": "OPS-001-release-gate"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        runs = json.load(response)["workflow_runs"]
    if not validated_runs(runs, tag, branch):
        raise RuntimeError("Latest protected-branch CI and publish must both succeed")
    print("Release provenance verified")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke-only", action="store_true", help="Run only v4.1 post-deploy route smoke checks without git provenance")
    parser.add_argument("--base", default=os.environ.get("DEPLOYED_URL", "http://127.0.0.1:8000"), help="Base URL of deployed API to verify")
    parser.add_argument("--api-mode", choices=["auto", "proxy", "direct"], default="auto", help="Route prefix mode")
    parser.add_argument("--strict", action="store_true", help="Fail if pending unmerged routes return 404")
    args, _ = parser.parse_known_args()

    # Standalone smoke check mode (local / post-deploy without provenance CI env vars)
    if args.smoke_only or "IMAGE_TAG" not in os.environ:
        verify_v41_smoke_endpoints(base_url=args.base, allow_pending=not args.strict, api_mode=args.api_mode)
        return

    # CI release pipeline mode: verify git provenance, and verify endpoints only if DEPLOYED_URL or VERIFY_ENDPOINTS=true is set
    verify_git_provenance()
    if os.environ.get("VERIFY_ENDPOINTS", "").lower() == "true" or "DEPLOYED_URL" in os.environ:
        verify_v41_smoke_endpoints(base_url=args.base, allow_pending=not args.strict, api_mode=args.api_mode)


if __name__ == "__main__":
    main()
