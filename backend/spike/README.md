# Module 08 — Lead Generation Spike (throwaway)

Validates real data from Apollo (B2B) and SerpApi (local) before building the full engine.

## Prerequisites

1. `backend/.env` with:
   - `SERPAPI_API_KEY` — local pipeline
   - `APOLLO_API_KEY` — B2B pipeline
2. `pip install -r requirements.txt` (adds `beautifulsoup4`)

## Run (from `backend/`)

```bash
python -m spike.lead_gen_spike --mode both
python -m spike.lead_gen_spike --mode local
python -m spike.lead_gen_spike --mode b2b
```

## Success criteria (plan.md Decision G)

- Each path returns **≥ 5** leads with **name, email, domain, source**
- Email is mandatory (leads without email are skipped)
- In-memory dedup by `(domain, email)` before output
- SerpApi: **1 credit** per local run (~20 businesses scanned)
- Website scrape: robots.txt check, retries, rotating user agents (Decision B)

## Apollo free plan note

Apollo **UI** credits work in the dashboard, but the **API** blocks `mixed_people/api_search` and
`people/match` on the free plan (`API_INACCESSIBLE`). The B2B spike automatically falls back to
**SerpApi Google Maps** + website scrape when Apollo API is blocked. Upgrade Apollo for native B2B API search.

If both paths **PASS**, proceed to full Module 08 engine (jobs table, API, UI).
