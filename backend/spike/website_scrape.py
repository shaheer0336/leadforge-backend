from __future__ import annotations

import random
import re
import time
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

USER_AGENTS = [
    "LeadForgeAI-Spike/1.0 (+internal; contact via product owner)",
    "Mozilla/5.0 (compatible; LeadForgeAI/1.0; +https://example.com/bot)",
]

EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
)

IGNORE_EMAIL_SUFFIXES = (
    "@sentry.io",
    "@example.com",
    "@email.com",
    "@domain.com",
    "wixpress.com",
    "sentry-next.wixpress.com",
)


def _pick_user_agent() -> str:
    return random.choice(USER_AGENTS)


def _origin_from_url(url: str) -> str:
    parsed = urlparse(url)
    scheme = parsed.scheme or "https"
    host = parsed.netloc
    return f"{scheme}://{host}"


def _robots_allows(url: str, user_agent: str) -> bool:
    origin = _origin_from_url(url)
    robots_url = urljoin(origin, "/robots.txt")
    parser = RobotFileParser()
    try:
        with httpx.Client(timeout=10.0, follow_redirects=True) as client:
            response = client.get(robots_url, headers={"User-Agent": user_agent})
            if response.status_code >= 400:
                return True
            parser.parse(response.text.splitlines())
        return parser.can_fetch(user_agent, url)
    except Exception:
        return True


def _filter_emails(candidates: set[str], domain: str) -> list[str]:
    domain_l = domain.lower()
    cleaned: list[str] = []
    for raw in candidates:
        email = raw.strip().lower()
        if any(email.endswith(suffix) or suffix in email for suffix in IGNORE_EMAIL_SUFFIXES):
            continue
        if not email.endswith(f"@{domain_l}") and domain_l not in email.split("@")[-1]:
            continue
        if EMAIL_RE.fullmatch(email):
            cleaned.append(email)
    preferred = [e for e in cleaned if e.startswith(("info@", "contact@", "hello@", "sales@", "admin@"))]
    return preferred or cleaned


def _extract_emails_from_html(html: str, domain: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    found: set[str] = set()
    for anchor in soup.select('a[href^="mailto:"]'):
        href = anchor.get("href") or ""
        email = href.replace("mailto:", "").split("?", 1)[0].strip()
        if email:
            found.add(email)
    for match in EMAIL_RE.findall(soup.get_text(" ", strip=True)):
        found.add(match)
    return _filter_emails(found, domain)


def _fetch_with_retries(client: httpx.Client, url: str, user_agent: str) -> str | None:
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            response = client.get(url, headers={"User-Agent": user_agent})
            if response.status_code >= 400:
                return None
            return response.text
        except (httpx.HTTPError, TimeoutError) as exc:
            last_error = exc
            time.sleep(0.5 * (2**attempt))
    _ = last_error
    return None


def find_email_on_website(domain: str) -> str | None:
    """
    Scrape homepage + common contact paths for a business email (Decision B).
  """
    if not domain:
        return None
    user_agent = _pick_user_agent()
    base = f"https://{domain}"
    paths = ("", "/contact", "/contact-us", "/about", "/about-us")
    candidates: list[str] = []

    with httpx.Client(timeout=15.0, follow_redirects=True) as client:
        for path in paths:
            url = urljoin(base, path)
            if not _robots_allows(url, user_agent):
                continue
            html = _fetch_with_retries(client, url, user_agent)
            if not html:
                continue
            emails = _extract_emails_from_html(html, domain)
            candidates.extend(emails)
            if candidates:
                break
            time.sleep(0.4)

    return candidates[0] if candidates else None
