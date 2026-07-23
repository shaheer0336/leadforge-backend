from __future__ import annotations

from typing import Any

import httpx

from spike.dedup import merge_unique_leads, normalize_domain, normalize_email
from spike.types import SpikeLead, SpikeVertical

APOLLO_BASE = "https://api.apollo.io/api/v1"
SPIKE_MIN_LEADS = 5


class ApolloApiInaccessibleError(RuntimeError):
    """Apollo free plan does not expose people/company search API endpoints."""


def _apollo_headers(api_key: str) -> dict[str, str]:
    return {
        "Content-Type": "application/json",
        "Cache-Control": "no-cache",
        "x-api-key": api_key.strip(),
    }


def _build_search_params(vertical: SpikeVertical) -> dict[str, Any]:
    keywords = vertical.search_queries[:3] if vertical.search_queries else [vertical.target_niche]
    return {
        "person_titles[]": ["Owner", "Founder", "CEO", "Managing Director", "President"],
        "person_locations[]": [vertical.target_location],
        "q_organization_keyword_tags[]": keywords,
        "per_page": 25,
        "page": 1,
    }


def _person_display_name(person: dict[str, Any]) -> str | None:
    first = str(person.get("first_name") or "").strip()
    last = str(person.get("last_name") or "").strip()
    if first and last and "*" not in last and "obfuscated" not in last.lower():
        return f"{first} {last}".strip()
    if first:
        return first
    name = str(person.get("name") or "").strip()
    return name or None


def _organization_name(person: dict[str, Any]) -> str:
    org = person.get("organization")
    if isinstance(org, dict):
        for key in ("name", "primary_domain"):
            value = org.get(key)
            if value:
                return str(value)
    return "Unknown company"


def _organization_domain(person: dict[str, Any]) -> str | None:
    org = person.get("organization")
    if isinstance(org, dict):
        for key in ("primary_domain", "website_url", "domain"):
            value = org.get(key)
            domain = normalize_domain(str(value) if value else None)
            if domain:
                return domain
    return None


def _enrich_person(client: httpx.Client, api_key: str, person_id: str) -> dict[str, Any] | None:
    response = client.post(
        f"{APOLLO_BASE}/people/match",
        headers=_apollo_headers(api_key),
        params={"reveal_personal_emails": "false", "reveal_phone_number": "false"},
        json={"id": person_id},
    )
    if response.status_code >= 400:
        return None
    payload = response.json()
    person = payload.get("person")
    return person if isinstance(person, dict) else None


def _people_from_search_response(
    client: httpx.Client,
    api_key: str,
    people: list[dict[str, Any]],
    meta: dict[str, Any],
) -> list[SpikeLead]:
    candidates: list[SpikeLead] = []
    for row in people:
        if not isinstance(row, dict):
            continue
        if not row.get("has_email"):
            meta["skipped_no_email"] += 1
            continue
        person_id = row.get("id")
        if not person_id:
            continue

        meta["enrich_attempts"] += 1
        enriched = _enrich_person(client, api_key, str(person_id))
        if not enriched:
            meta["skipped_no_email"] += 1
            continue

        email = normalize_email(str(enriched.get("email") or ""))
        if not email:
            meta["skipped_no_email"] += 1
            continue

        domain = _organization_domain(enriched) or normalize_domain(email.split("@")[-1])
        if not domain:
            meta["skipped_no_domain"] += 1
            continue

        candidates.append(
            SpikeLead(
                company_name=_organization_name(enriched),
                contact_name=_person_display_name(enriched),
                email=email,
                domain=domain,
                source="apollo",
            )
        )
        meta["with_email"] += 1
        if len(candidates) >= SPIKE_MIN_LEADS:
            break
    return candidates


def _search_people_api(
    client: httpx.Client,
    api_key: str,
    vertical: SpikeVertical,
) -> list[dict[str, Any]]:
    """Apollo docs: query params on POST, not JSON body."""
    response = client.post(
        f"{APOLLO_BASE}/mixed_people/api_search",
        headers=_apollo_headers(api_key),
        params=_build_search_params(vertical),
    )
    if response.status_code == 403 and "API_INACCESSIBLE" in response.text:
        raise ApolloApiInaccessibleError(response.text[:300])
    if response.status_code >= 400:
        raise RuntimeError(
            f"Apollo api_search failed ({response.status_code}): {response.text[:300]}"
        )
    payload = response.json()
    people = payload.get("people") or []
    return [p for p in people if isinstance(p, dict)]


def _search_people_by_company_domains(
    client: httpx.Client,
    api_key: str,
    domains: list[str],
) -> list[dict[str, Any]]:
    collected: list[dict[str, Any]] = []
    for domain in domains[:8]:
        response = client.post(
            f"{APOLLO_BASE}/mixed_people/api_search",
            headers=_apollo_headers(api_key),
            params={
                "q_organization_domains_list[]": [domain],
                "person_titles[]": ["Owner", "Founder", "CEO"],
                "per_page": 5,
                "page": 1,
            },
        )
        if response.status_code >= 400:
            continue
        payload = response.json()
        people = payload.get("people") or []
        for person in people:
            if isinstance(person, dict):
                collected.append(person)
    return collected


def _discover_company_domains(
    client: httpx.Client,
    api_key: str,
    vertical: SpikeVertical,
) -> list[str]:
    keywords = vertical.search_queries[:2] if vertical.search_queries else [vertical.target_niche]
    response = client.post(
        f"{APOLLO_BASE}/mixed_companies/search",
        headers=_apollo_headers(api_key),
        json={
            "organization_locations": [vertical.target_location],
            "q_organization_keyword_tags": keywords,
            "per_page": 15,
            "page": 1,
        },
    )
    if response.status_code == 403 and "API_INACCESSIBLE" in response.text:
        raise ApolloApiInaccessibleError(response.text[:300])
    if response.status_code >= 400:
        raise RuntimeError(
            f"Apollo company search failed ({response.status_code}): {response.text[:300]}"
        )
    payload = response.json()
    accounts = payload.get("accounts") or payload.get("organizations") or []
    domains: list[str] = []
    seen: set[str] = set()
    for row in accounts:
        if not isinstance(row, dict):
            continue
        org = row.get("organization") if isinstance(row.get("organization"), dict) else row
        if not isinstance(org, dict):
            continue
        domain = normalize_domain(
            str(org.get("primary_domain") or org.get("website_url") or org.get("domain") or "")
        )
        if domain and domain not in seen:
            seen.add(domain)
            domains.append(domain)
    return domains


def fetch_b2b_leads(vertical: SpikeVertical, api_key: str) -> tuple[list[SpikeLead], dict[str, Any]]:
    if not api_key.strip():
        raise ValueError("APOLLO_API_KEY is not configured.")

    meta: dict[str, Any] = {
        "source": "apollo",
        "strategy": None,
        "search_hits": 0,
        "company_domains": 0,
        "enrich_attempts": 0,
        "with_email": 0,
        "skipped_no_email": 0,
        "skipped_no_domain": 0,
    }

    with httpx.Client(timeout=60.0) as client:
        people: list[dict[str, Any]] = []
        try:
            people = _search_people_api(client, api_key, vertical)
            meta["strategy"] = "mixed_people/api_search"
        except ApolloApiInaccessibleError:
            raise
        except RuntimeError:
            domains = _discover_company_domains(client, api_key, vertical)
            meta["strategy"] = "mixed_companies/search + domain people search"
            meta["company_domains"] = len(domains)
            people = _search_people_by_company_domains(client, api_key, domains)

        meta["search_hits"] = len(people)
        candidates = _people_from_search_response(client, api_key, people, meta)

    return merge_unique_leads(candidates), meta
