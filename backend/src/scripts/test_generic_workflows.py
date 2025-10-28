"""Simple end-to-end tester for KeywordAnalysis and CompetitorAnalysis generic workflows.

Usage:
  export BASE_URL=http://localhost:8000
  export TOKEN=...  # Bearer token
  export TENANT_ID=1
  python -m src.scripts.test_generic_workflows

What it does:
  - Creates a KeywordAnalysis and CompetitorAnalysis document
  - Triggers processing
  - Polls processing status until completed (or timeout)
  - Fetches the documents and asserts minimal metadata
"""

from __future__ import annotations

import os
import sys
import time
from typing import Any

import httpx

BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")
TOKEN = os.getenv(
    "TOKEN",
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJleHAiOjE3NTg3NDEwMzIsInN1YiI6IjEiLCJ0eXBlIjoiYWNjZXNzIn0.G73pC_k4dH5jbUZeHNb0rZmvYm8x8PT3ATvtslAViE0",
)
TENANT_ID = int(os.getenv("TENANT_ID", "1"))


def _auth_headers() -> dict[str, str]:
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    return headers


def _poll_status(client: httpx.Client, url: str, timeout_sec: int = 120, interval_sec: float = 1.0) -> dict[str, Any]:
    """Poll a processing-status endpoint until completed or timeout."""
    start = time.time()
    last = {}
    while True:
        resp = client.get(url, headers=_auth_headers(), timeout=30)
        resp.raise_for_status()
        data = resp.json()
        assert isinstance(data, dict)
        last = data
        status = str(data.get("status", "")).lower()
        progress = int(data.get("progress", 0) or 0)
        print(f"- status: {status}, progress: {progress}%")
        if status in {"completed", "success"} or progress >= 100:
            return data
        if time.time() - start > timeout_sec:
            raise TimeoutError(f"Timeout waiting for {url}. Last: {data}")
        time.sleep(interval_sec)


def _assert_contains(obj: dict[str, Any], key: str) -> None:
    if key not in obj:
        raise AssertionError(f"Expected key '{key}' in response, got keys: {list(obj.keys())}")


def test_keyword_analysis_flow() -> None:
    print("\n=== Testing KeywordAnalysis generic workflow ===")
    ka_base = f"{BASE_URL}/api/v1/seo/keyword-analysis"
    with httpx.Client() as client:
        # 1) create
        create_payload = {
            "tenant_id": TENANT_ID,
            "title": "KA Test",
            "description": "E2E generic workflow test",
            "focus_keyword": "allianz insurance",
        }
        r = client.post(ka_base, json=create_payload, headers=_auth_headers(), timeout=30)
        r.raise_for_status()
        created = r.json()
        ka_id = int(created.get("id"))
        print(f"Created KA id={ka_id}")

        # 2) process
        r = client.post(f"{ka_base}/{ka_id}/process", headers=_auth_headers(), timeout=30)
        r.raise_for_status()
        print("Processing started")

        # 3) poll status
        status = _poll_status(client, f"{ka_base}/{ka_id}/processing-status")
        print("Processing completed:", status)

        # 4) fetch document
        r = client.get(f"{ka_base}/{ka_id}", headers=_auth_headers(), timeout=30)
        r.raise_for_status()
        doc = r.json()
        meta = doc.get("analysis_metadata") or {}
        _assert_contains(meta, "keyword_extraction")
        _assert_contains(meta, "semrush_data")
        _assert_contains(meta, "ai_insights")
        print("KA metadata keys:", list(meta.keys()))


def test_competitor_analysis_flow() -> None:
    print("\n=== Testing CompetitorAnalysis generic workflow ===")
    ca_base = f"{BASE_URL}/api/v1/seo/competitor-analysis"
    with httpx.Client() as client:
        # 1) create
        create_payload = {
            "tenant_id": TENANT_ID,
            "title": "CA Test",
            "description": "E2E generic workflow test",
            "focus_keyword": "allianz insurance",
        }
        r = client.post(ca_base, json=create_payload, headers=_auth_headers(), timeout=30)
        r.raise_for_status()
        created = r.json()
        ca_id = int(created.get("id"))
        print(f"Created CA id={ca_id}")

        # 2) process
        r = client.post(f"{ca_base}/{ca_id}/process", headers=_auth_headers(), timeout=30)
        r.raise_for_status()
        print("Processing started")

        # 3) poll status
        status = _poll_status(client, f"{ca_base}/{ca_id}/processing-status")
        print("Processing completed:", status)

        # 4) fetch document
        r = client.get(f"{ca_base}/{ca_id}", headers=_auth_headers(), timeout=30)
        r.raise_for_status()
        doc = r.json()
        meta = doc.get("analysis_metadata") or {}
        _assert_contains(meta, "serp_search")
        _assert_contains(meta, "competitor_scraping")
        _assert_contains(meta, "ai_insights")
        print("CA metadata keys:", list(meta.keys()))


def main() -> None:
    if not TOKEN:
        print("WARNING: TOKEN env var not set. If your API requires auth, set TOKEN before running.")

    try:
        test_keyword_analysis_flow()
        test_competitor_analysis_flow()
        print("\nAll generic workflow tests passed.")
    except Exception as e:
        print(f"\nTest failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
