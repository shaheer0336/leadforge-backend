from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status

from app.core.config import settings
from app.schemas.strategy import StrategyContent, StrategyMeta, VerticalStrategyState
from app.services.gemini_service import generate_json_text, parse_json_from_text, repair_json_text
from app.services.lead_gen.query_planner import classify_queries, detect_lead_profile
from app.services.supabase_client import get_supabase_client
from app.services.vertical_service import sanitize_text

PROMPT_VERSION = "strategy-v2"


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _normalize_optional_list(
    values: list[str] | None, *, max_items: int, item_max: int, min_item_len: int = 5
) -> list[str]:
    if not values:
        return []
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in values:
        item = sanitize_text(str(raw), item_max)
        if len(item) < min_item_len:
            continue
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(item)
        if len(cleaned) >= max_items:
            break
    return cleaned


def _normalize_list(values: list[str], *, min_items: int, max_items: int, item_max: int) -> list[str]:
    cleaned = _normalize_optional_list(values, max_items=max_items, item_max=item_max)
    if len(cleaned) < min_items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Strategy section requires at least {min_items} unique entries.",
        )
    return cleaned


def _dedupe_preserve(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def normalize_strategy(content: StrategyContent) -> StrategyContent:
    target_profile = _normalize_list(content.target_profile, min_items=3, max_items=12, item_max=200)
    buying_signals = _normalize_list(content.buying_signals, min_items=3, max_items=12, item_max=200)
    maps_queries = _normalize_optional_list(content.maps_queries, max_items=12, item_max=200)
    organic_queries = _normalize_optional_list(content.organic_queries, max_items=12, item_max=200)
    search_queries = _normalize_optional_list(content.search_queries, max_items=12, item_max=200)

    if not maps_queries and not organic_queries and search_queries:
        maps_queries, organic_queries = classify_queries(search_queries)

    if not search_queries:
        search_queries = _dedupe_preserve(maps_queries + organic_queries)

    if len(search_queries) < 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Strategy requires at least 3 search queries (or maps + organic queries combined).",
        )

    if not maps_queries:
        maps_queries, _ = classify_queries(search_queries)
    if not organic_queries:
        _, organic_queries = classify_queries(search_queries)

    notes = sanitize_text(content.notes, 500) if content.notes else None
    lead_profile = content.lead_profile
    if lead_profile not in ("local", "b2b"):
        lead_profile = None

    return StrategyContent(
        target_profile=target_profile,
        buying_signals=buying_signals,
        search_queries=search_queries[:12],
        maps_queries=maps_queries[:12],
        organic_queries=organic_queries[:12],
        lead_profile=lead_profile,
        notes=(notes or None),
    )


def _fetch_vertical_owned(client_id: str, vertical_id: str) -> dict[str, Any]:
    sb = get_supabase_client()
    res = (
        sb.table("verticals")
        .select("id,client_id,name,skills,service_type,target_location,target_niche,strategy_json")
        .eq("id", vertical_id)
        .eq("client_id", client_id)
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vertical not found.")
    return res.data[0]


def _to_state(row: dict[str, Any]) -> VerticalStrategyState:
    payload = row.get("strategy_json")
    if not isinstance(payload, dict):
        return VerticalStrategyState(
            vertical_id=str(row["id"]),
            vertical_name=row.get("name"),
            has_strategy=False,
            strategy=None,
            meta=None,
        )
    strategy_raw = payload.get("content")
    meta_raw = payload.get("meta")
    strategy_obj = StrategyContent(**strategy_raw) if isinstance(strategy_raw, dict) else None
    meta_obj = StrategyMeta(**meta_raw) if isinstance(meta_raw, dict) else None
    return VerticalStrategyState(
        vertical_id=str(row["id"]),
        vertical_name=row.get("name"),
        has_strategy=(strategy_obj is not None),
        strategy=strategy_obj,
        meta=meta_obj,
    )


def get_strategy_state(client_id: str, vertical_id: str) -> VerticalStrategyState:
    row = _fetch_vertical_owned(client_id, vertical_id)
    return _to_state(row)


def _build_generation_prompt(row: dict[str, Any]) -> str:
    name = sanitize_text(str(row.get("name") or ""), 200)
    skills = sanitize_text(str(row.get("skills") or ""), 5000)
    service_type = sanitize_text(str(row.get("service_type") or ""), 500)
    target_location = sanitize_text(str(row.get("target_location") or ""), 500)
    target_niche = sanitize_text(str(row.get("target_niche") or ""), 500)
    profile_hint = detect_lead_profile(target_niche=target_niche, service_type=service_type)
    return (
        "You are a senior B2B lead strategy consultant.\n"
        "Use the vertical details below to produce a practical lead-generation strategy.\n"
        "Return strict JSON only with keys: lead_profile, target_profile, buying_signals, "
        "maps_queries, organic_queries, search_queries, notes.\n"
        "Rules:\n"
        "- lead_profile: either \"local\" or \"b2b\".\n"
        "- target_profile: 3-12 concise bullets describing ideal prospects.\n"
        "- buying_signals: 3-12 observable signals (for future scoring, not SerpApi search).\n"
        "- maps_queries: 2-6 simple Google Maps style strings (business type + city/region). "
        "NO site:, intitle:, inurl:, powered by, or bracket placeholders.\n"
        "- organic_queries: 2-6 Google web search strings to find company websites. "
        "NO LinkedIn job URLs, NO Crunchbase funding pages.\n"
        "- search_queries: 3-12 combined prospect-finding strings (union of practical maps + organic).\n"
        "- notes: optional, <= 500 chars.\n"
        "- No markdown, no comments, no extra keys.\n\n"
        f"Suggested lead_profile: {profile_hint}\n"
        f"Vertical name: {name or 'Untitled'}\n"
        f"Skills: {skills}\n"
        f"Service type: {service_type}\n"
        f"Target location: {target_location}\n"
        f"Target niche: {target_niche}\n"
    )


def generate_strategy(client_id: str, vertical_id: str) -> VerticalStrategyState:
    row = _fetch_vertical_owned(client_id, vertical_id)
    prompt = _build_generation_prompt(row)
    raw_text, model_used = generate_json_text(prompt)

    parsed: dict[str, Any] | None = None
    for attempt in range(settings.gemini_repair_attempts + 1):
        try:
            parsed = parse_json_from_text(raw_text)
            break
        except ValueError:
            if attempt >= settings.gemini_repair_attempts:
                break
            raw_text, model_used = repair_json_text(raw_text)
    if parsed is None:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Gemini returned invalid JSON format.",
        )

    try:
        content = StrategyContent(**parsed)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Gemini response shape is invalid for strategy schema.",
        ) from exc
    normalized = normalize_strategy(content)
    now = _now_iso()
    return VerticalStrategyState(
        vertical_id=str(row["id"]),
        vertical_name=row.get("name"),
        has_strategy=True,
        strategy=normalized,
        meta=StrategyMeta(
            model=model_used,
            generated_at=now,
            updated_at=now,
            generator_version=PROMPT_VERSION,
        ),
    )


def save_strategy(
    client_id: str,
    user_id: str,
    vertical_id: str,
    content: StrategyContent,
) -> VerticalStrategyState:
    _ = user_id
    row = _fetch_vertical_owned(client_id, vertical_id)
    normalized = normalize_strategy(content)
    now = _now_iso()
    prev_payload = row.get("strategy_json")
    prev_meta = prev_payload.get("meta") if isinstance(prev_payload, dict) else None
    generated_at = now
    model = settings.gemini_model
    if isinstance(prev_meta, dict):
        generated_at = str(prev_meta.get("generated_at") or now)
        model = str(prev_meta.get("model") or model)
    strategy_json = {
        "content": normalized.model_dump(),
        "meta": {
            "model": model,
            "generated_at": generated_at,
            "updated_at": now,
            "generator_version": PROMPT_VERSION,
        },
    }
    sb = get_supabase_client()
    sb.table("verticals").update({"strategy_json": strategy_json}).eq("id", vertical_id).eq(
        "client_id", client_id
    ).execute()
    refreshed = _fetch_vertical_owned(client_id, vertical_id)
    return _to_state(refreshed)
