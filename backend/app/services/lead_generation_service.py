from __future__ import annotations

import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError, as_completed
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status

from app.core.config import settings
from app.services.lead_gen.dedup import discovered_identity_key, normalize_email
from app.services.lead_gen.hunter import find_email_hunter
from app.services.lead_gen.query_planner import plan_lead_gen_searches
from app.services.lead_gen.serpapi import fetch_maps_discovered, fetch_organic_discovered
from app.services.lead_gen.types import DiscoveredRow, VerticalContext
from app.services.lead_gen.website_scrape import find_email_on_website
from app.services.supabase_client import get_supabase_client

logger = logging.getLogger(__name__)

# Two pools, used together on purpose (not a duplicate):
# _scrape_pool bounds a single website scrape with a hard timeout.
# _row_pool lets up to 4 businesses be enriched at the same time instead
# of one at a time - this is the main speed fix. A row-worker blocks on
# _scrape_pool, but since that's a *different* executor there's no
# same-pool deadlock.
_scrape_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="lead-scrape")
_row_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="lead-row")


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parse_strategy_lists(strategy_json: dict[str, Any] | None) -> tuple[list[str], list[str], list[str]]:
    search_queries: list[str] = []
    maps_queries: list[str] = []
    organic_queries: list[str] = []
    if not isinstance(strategy_json, dict):
        return search_queries, maps_queries, organic_queries
    content = strategy_json.get("content")
    if not isinstance(content, dict):
        return search_queries, maps_queries, organic_queries

    for key, target in (
        ("search_queries", search_queries),
        ("maps_queries", maps_queries),
        ("organic_queries", organic_queries),
    ):
        raw = content.get(key)
        if isinstance(raw, list):
            target.extend([str(q).strip() for q in raw if str(q).strip()])
    return search_queries, maps_queries, organic_queries


def _load_vertical_context(client_id: str, vertical_id: str) -> VerticalContext:
    sb = get_supabase_client()
    res = (
        sb.table("verticals")
        .select(
            "id,client_id,name,skills,service_type,target_location,target_niche,strategy_json"
        )
        .eq("id", vertical_id)
        .eq("client_id", client_id)
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vertical not found.")
    row = res.data[0]
    search_queries, maps_queries, organic_queries = _parse_strategy_lists(row.get("strategy_json"))

    lead_profile: str | None = None
    strategy_json = row.get("strategy_json")
    if isinstance(strategy_json, dict):
        content = strategy_json.get("content")
        if isinstance(content, dict):
            raw_profile = content.get("lead_profile")
            if isinstance(raw_profile, str) and raw_profile in ("local", "b2b"):
                lead_profile = raw_profile

    if len(search_queries) < 3 and len(maps_queries) + len(organic_queries) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Save a strategy with at least 3 search queries before generating leads.",
        )
    return VerticalContext(
        vertical_id=str(row["id"]),
        client_id=str(row["client_id"]),
        name=row.get("name"),
        skills=str(row.get("skills") or ""),
        service_type=str(row.get("service_type") or ""),
        target_location=str(row.get("target_location") or ""),
        target_niche=str(row.get("target_niche") or ""),
        search_queries=search_queries,
        maps_queries=maps_queries,
        organic_queries=organic_queries,
        lead_profile=lead_profile,
    )


def create_lead_generation_job(client_id: str, vertical_id: str, user_id: str) -> dict[str, Any]:
    if not settings.serpapi_api_key.strip():
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="SerpApi is not configured. Add SERPAPI_API_KEY to backend/.env",
        )
    _load_vertical_context(client_id, vertical_id)

    job_id = str(uuid.uuid4())
    sb = get_supabase_client()
    sb.table("jobs").insert(
        {
            "id": job_id,
            "client_id": client_id,
            "vertical_id": vertical_id,
            "triggered_by": user_id,
            "job_type": "lead_generation",
            "status": "pending",
            "leads_found": 0,
            "leads_processed": 0,
        }
    ).execute()
    fetch = sb.table("jobs").select("*").eq("id", job_id).limit(1).execute()
    if not fetch.data:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Job could not be created.",
        )
    return fetch.data[0]


def schedule_lead_generation_job(job_id: str, client_id: str, vertical_id: str) -> None:
    thread = threading.Thread(
        target=run_lead_generation_job,
        args=(job_id, client_id, vertical_id),
        name=f"lead-gen-{job_id[:8]}",
        daemon=True,
    )
    thread.start()


def _update_job(job_id: str, patch: dict[str, Any]) -> None:
    patch["updated_at"] = _now_iso()
    get_supabase_client().table("jobs").update(patch).eq("id", job_id).execute()


def _scrape_email_with_timeout(domain: str) -> str | None:
    timeout = settings.lead_gen_scrape_timeout_seconds
    future = _scrape_pool.submit(find_email_on_website, domain)
    try:
        return future.result(timeout=timeout)
    except FuturesTimeoutError:
        logger.warning("Website scrape timed out for domain: %s", domain)
        return None
    except Exception:  # noqa: BLE001
        logger.exception("Website scrape failed for domain: %s", domain)
        return None


def _enrich_email(row: DiscoveredRow) -> str | None:
    if row.email:
        return normalize_email(row.email)
    if not row.domain:
        return None
    email = _scrape_email_with_timeout(row.domain)
    if email:
        return normalize_email(email)
    if settings.hunter_api_key.strip():
        email = find_email_hunter(row.domain, settings.hunter_api_key)
        if email:
            return normalize_email(email)
    return None


def _find_existing_lead_id(client_id: str, email: str) -> str | None:
    sb = get_supabase_client()
    res = (
        sb.table("leads")
        .select("id")
        .eq("client_id", client_id)
        .eq("email", email)
        .limit(1)
        .execute()
    )
    if res.data:
        return str(res.data[0]["id"])
    return None


def _insert_discovered(
    *,
    client_id: str,
    vertical_id: str,
    job_id: str,
    row: DiscoveredRow,
    email: str | None,
    promoted_to_lead_id: str | None,
) -> str:
    discovered_id = str(uuid.uuid4())
    sb = get_supabase_client()
    sb.table("discovered_businesses").insert(
        {
            "id": discovered_id,
            "client_id": client_id,
            "vertical_id": vertical_id,
            "job_id": job_id,
            "company_name": row.company_name,
            "contact_name": row.contact_name,
            "email": email,
            "phone": row.phone,
            "domain": row.domain,
            "website": row.website,
            "location": row.location,
            "rating": row.rating,
            "place_id": row.place_id,
            "source": row.source,
            "search_query": row.search_query,
            "promoted_to_lead_id": promoted_to_lead_id,
        }
    ).execute()
    return discovered_id


def _insert_lead(
    *,
    client_id: str,
    vertical_id: str,
    row: DiscoveredRow,
    email: str,
    source: str,
) -> str:
    lead_id = str(uuid.uuid4())
    sb = get_supabase_client()
    sb.table("leads").insert(
        {
            "id": lead_id,
            "client_id": client_id,
            "vertical_id": vertical_id,
            "company_name": row.company_name,
            "contact_name": row.contact_name,
            "email": email,
            "phone": row.phone,
            "domain": row.domain,
            "website": row.website,
            "location": row.location,
            "rating": row.rating,
            "place_id": row.place_id,
            "source": source,
            "status": "new",
        }
    ).execute()
    return lead_id


def run_lead_generation_job(job_id: str, client_id: str, vertical_id: str) -> None:
    summary: dict[str, Any] = {
        "queries_run": 0,
        "serpapi_credits": 0,
        "discovered_saved": 0,
        "leads_saved": 0,
        "skipped_no_email": 0,
        "duplicates": 0,
        "planned_searches": [],
        "errors": [],
    }
    seen_in_job: set[str] = set()

    try:
        vertical = _load_vertical_context(client_id, vertical_id)
        _update_job(
            job_id,
            {"status": "running", "started_at": _now_iso(), "error_message": None},
        )

        planned = plan_lead_gen_searches(
            target_niche=vertical.target_niche,
            target_location=vertical.target_location,
            service_type=vertical.service_type,
            maps_queries=vertical.maps_queries,
            organic_queries=vertical.organic_queries,
            search_queries=vertical.search_queries,
            dual_source=settings.lead_gen_dual_source,
            max_legacy_queries=settings.lead_gen_max_queries,
        )
        summary["planned_searches"] = [
            {"engine": item.engine, "query": item.query} for item in planned
        ]

        all_rows: list[DiscoveredRow] = []

        for item in planned:
            try:
                if item.engine == "maps":
                    rows, meta = fetch_maps_discovered(item.query, settings.serpapi_api_key)
                else:
                    rows, meta = fetch_organic_discovered(item.query, settings.serpapi_api_key)
                summary["queries_run"] += 1
                summary["serpapi_credits"] += int(meta.get("credits_used") or 1)
                summary[f"{item.engine}_raw_results"] = int(meta.get("raw_results") or 0)
                all_rows.extend(rows)
            except Exception as exc:  # noqa: BLE001
                logger.exception("SerpApi query failed: %s", item.query)
                summary["errors"].append(f"{item.engine}:{item.query}: {exc}")
            time.sleep(0.5)

        total_to_process = len(all_rows)
        _update_job(job_id, {"leads_processed": 0, "leads_found": total_to_process})

        # Pass 1: dedup is pure in-memory work (no network calls), so do it
        # up front for every row. This also means we never waste time
        # scraping a business we're going to throw away as a duplicate.
        processed = 0
        rows_to_enrich: list[DiscoveredRow] = []
        for row in all_rows:
            identity = discovered_identity_key(row)
            if identity in seen_in_job:
                summary["duplicates"] += 1
                processed += 1
            else:
                seen_in_job.add(identity)
                rows_to_enrich.append(row)

        if processed:
            _update_job(job_id, {"leads_processed": processed, "leads_found": total_to_process})

        # Pass 2: enrich up to 4 businesses at once instead of one at a time.
        # Website scraping is the slow part (network + retries), so this is
        # what actually cuts wall-clock time; DB writes stay on the main
        # thread as each result lands, so there's no concurrent-write risk.
        futures = {_row_pool.submit(_enrich_email, row): row for row in rows_to_enrich}

        for future in as_completed(futures):
            row = futures[future]
            try:
                email = future.result()
            except Exception:  # noqa: BLE001
                logger.exception("Enrichment failed for %s", row.company_name)
                email = None

            promoted_id: str | None = None
            source_tag = row.source
            if email:
                source_tag = f"{row.source}+email"
            else:
                summary["skipped_no_email"] += 1

            if email:
                existing_id = _find_existing_lead_id(client_id, email)
                if existing_id:
                    summary["duplicates"] += 1
                    promoted_id = existing_id
                else:
                    try:
                        promoted_id = _insert_lead(
                            client_id=client_id,
                            vertical_id=vertical_id,
                            row=row,
                            email=email,
                            source=source_tag,
                        )
                        summary["leads_saved"] += 1
                    except Exception as exc:  # noqa: BLE001
                        logger.exception("Lead insert failed for %s", email)
                        summary["errors"].append(f"lead:{email}: {exc}")

            try:
                _insert_discovered(
                    client_id=client_id,
                    vertical_id=vertical_id,
                    job_id=job_id,
                    row=row,
                    email=email,
                    promoted_to_lead_id=promoted_id,
                )
                summary["discovered_saved"] += 1
            except Exception as exc:  # noqa: BLE001
                logger.exception("Discovered insert failed for %s", row.company_name)
                summary["errors"].append(f"discovered:{row.company_name}: {exc}")

            processed += 1
            _update_job(
                job_id,
                {"leads_processed": processed, "leads_found": total_to_process},
            )

        _update_job(
            job_id,
            {
                "status": "completed",
                "leads_processed": processed,
                "leads_found": total_to_process,
                "summary": summary,
                "completed_at": _now_iso(),
            },
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Lead generation job failed: %s", job_id)
        _update_job(
            job_id,
            {
                "status": "failed",
                "error_message": str(exc)[:500],
                "summary": summary,
                "completed_at": _now_iso(),
            },
        )


def get_job_for_client(client_id: str, vertical_id: str, job_id: str) -> dict[str, Any]:
    sb = get_supabase_client()
    res = (
        sb.table("jobs")
        .select("*")
        .eq("id", job_id)
        .eq("client_id", client_id)
        .eq("vertical_id", vertical_id)
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return res.data[0]


def get_latest_job(client_id: str, vertical_id: str) -> dict[str, Any] | None:
    sb = get_supabase_client()
    res = (
        sb.table("jobs")
        .select("*")
        .eq("client_id", client_id)
        .eq("vertical_id", vertical_id)
        .eq("job_type", "lead_generation")
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    if not res.data:
        return None
    return res.data[0]


def list_discovered(client_id: str, vertical_id: str | None, limit: int = 100) -> list[dict[str, Any]]:
    sb = get_supabase_client()
    query = (
        sb.table("discovered_businesses")
        .select(
            "id,vertical_id,job_id,company_name,contact_name,email,phone,domain,website,"
            "location,rating,place_id,source,search_query,promoted_to_lead_id,created_at"
        )
        .eq("client_id", client_id)
        .order("created_at", desc=True)
        .limit(limit)
    )
    if vertical_id:
        query = query.eq("vertical_id", vertical_id)
    res = query.execute()
    return res.data or []


def list_leads(client_id: str, vertical_id: str | None, limit: int = 100) -> list[dict[str, Any]]:
    sb = get_supabase_client()
    query = (
        sb.table("leads")
        .select(
            "id,vertical_id,company_name,contact_name,email,phone,domain,website,location,"
            "rating,place_id,source,status,is_hot,score,confidence,created_at"
        )
        .eq("client_id", client_id)
        .order("created_at", desc=True)
        .limit(limit)
    )
    if vertical_id:
        query = query.eq("vertical_id", vertical_id)
    res = query.execute()
    return [r for r in (res.data or []) if r.get("email")]