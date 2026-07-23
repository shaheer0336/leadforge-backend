#!/usr/bin/env python3
"""
Module 08 pre-scraping spike (plan.md Decision G).

Usage (from backend/):
  python -m spike.lead_gen_spike --mode local
  python -m spike.lead_gen_spike --mode b2b
  python -m spike.lead_gen_spike --mode both

Requires SERPAPI_API_KEY and/or APOLLO_API_KEY in backend/.env
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from app.core.config import settings
from spike.apollo_b2b import SPIKE_MIN_LEADS, ApolloApiInaccessibleError, fetch_b2b_leads
from spike.serpapi_local import fetch_maps_leads
from spike.types import SpikeLead, SpikeVertical

DEFAULT_LOCAL = SpikeVertical(
    name="Sydney Dental Spike",
    skills="Dental marketing",
    service_type="Marketing agency",
    target_location="Sydney, Australia",
    target_niche="dental clinic",
    search_queries=["dental clinic Sydney", "dentist Sydney NSW"],
)

DEFAULT_B2B = SpikeVertical(
    name="NYC SaaS Spike",
    skills="B2B outbound",
    service_type="SaaS sales",
    target_location="New York, United States",
    target_niche="SaaS startup",
    search_queries=["software company New York", "saas company New York"],
)


def _print_leads(label: str, leads: list[SpikeLead], meta: dict[str, Any]) -> bool:
    print(f"\n{'=' * 60}")
    print(label)
    print(f"{'=' * 60}")
    print("Meta:", json.dumps(meta, indent=2))
    print(f"Leads with email: {len(leads)} (need >= {SPIKE_MIN_LEADS})")
    for idx, lead in enumerate(leads, start=1):
        contact = lead.contact_name or "-"
        print(
            f"  {idx}. {contact} | {lead.email} | "
            f"{lead.company_name} | {lead.domain} | {lead.source}"
        )
    passed = len(leads) >= SPIKE_MIN_LEADS
    print("PASS" if passed else "FAIL")
    return passed


def _run_b2b() -> bool:
    try:
        leads, meta = fetch_b2b_leads(DEFAULT_B2B, settings.apollo_api_key)
        return _print_leads("B2B (Apollo API)", leads, meta)
    except ApolloApiInaccessibleError:
        print(
            "\nNote: Apollo free plan blocks people/company search API. "
            "Falling back to SerpApi Google Maps (Decision B)."
        )
        leads, meta = fetch_maps_leads(DEFAULT_B2B, settings.serpapi_api_key)
        meta["apollo_api_blocked"] = True
        meta["fallback"] = "serpapi_google_maps"
        return _print_leads("B2B (SerpApi Maps fallback)", leads, meta)
    except Exception as exc:
        print("\nB2B spike error:", exc)
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Module 08 lead generation spike")
    parser.add_argument(
        "--mode",
        choices=("local", "b2b", "both"),
        default="both",
        help="Which pipeline to test",
    )
    args = parser.parse_args()

    results: list[bool] = []

    if args.mode in ("local", "both"):
        try:
            leads, meta = fetch_maps_leads(DEFAULT_LOCAL, settings.serpapi_api_key)
            results.append(_print_leads("LOCAL (SerpApi Maps + website scrape)", leads, meta))
        except Exception as exc:
            print("\nLOCAL spike error:", exc)
            results.append(False)

    if args.mode in ("b2b", "both"):
        results.append(_run_b2b())

    if not results:
        return 1

    if all(results):
        print(f"\n[OK] Spike passed — all paths returned >= {SPIKE_MIN_LEADS} leads with email.")
        return 0

    print(f"\n[FAIL] Spike failed — fix data sources before full Module 08 build.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
