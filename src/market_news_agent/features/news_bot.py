import csv
import itertools
import os
import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

import feedparser
import requests
import yaml
from bs4 import BeautifulSoup

from market_news_agent.dataclasses import NewsScraperConfig, SECAgentConfig

# from market_news_agent.paths import DEFAULT_NEWS_OUTPUT_CSV, DEFAULT_NEWS_RSS_YAML


@dataclass
class HostRateLimiter:
    """Enforces a minimum interval between requests to the same host."""

    min_interval_seconds: float
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _last_request_at: dict[str, float] = field(default_factory=dict, init=False, repr=False)

    def wait(self, url: str) -> None:
        host = (urlparse(url).hostname or "").lower()
        with self._lock:
            now = time.monotonic()
            last = self._last_request_at.get(host)
            if last is not None:
                elapsed = now - last
                if elapsed < self.min_interval_seconds:
                    time.sleep(self.min_interval_seconds - elapsed)
            self._last_request_at[host] = time.monotonic()


# FETCH_FULL_STORY = True  # Set to False if you only want RSS headline + description
# REQUEST_TIMEOUT = 15
# SEC_LIMITER = HostRateLimiter(min_interval_seconds=0.2)
# POLITE_DELAY_SECONDS = 1.0  # Small delay between article fetches to avoid rate limits

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
    "Accept-Encoding": "gzip, deflate",
}


def fetch_sec_agent_details(path: Path = Path("configs/news_config.yaml")) -> SECAgentConfig:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return SECAgentConfig(**raw.get("sec_agent", {}))


SEC_HEADERS = {
    # Replace with your real app/org name and a monitored email address
    "User-Agent": f"{fetch_sec_agent_details().name} {fetch_sec_agent_details().email}",
    "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
    "Accept-Encoding": "gzip, deflate",
}


def is_sec_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host == "sec.gov" or host.endswith(".sec.gov")


# def fetch_all_sec_feeds(
#     feed_urls: list[str], timeout: float = 15.0
# ) -> dict[str, feedparser.FeedParserDict]:
#     # ~5 req/s headroom under EDGAR's 10 req/s ceiling (use 0.25-0.5s if sharing an IP/workers)
#     sec_limiter = HostRateLimiter(min_interval_seconds=0.2)
#     default_limiter = HostRateLimiter(min_interval_seconds=0.5)
#     results: dict[str, feedparser.FeedParserDict] = {}

#     with requests.Session() as session:
#         for url in feed_urls:
#             parsed = fetch_feed(url, session, sec_limiter, default_limiter, timeout=timeout)
#             if parsed is not None:
#                 results[url] = parsed
#     return results


def fetch_feed(
    feed_url: str,
    session: requests.Session,
    sec_limiter: HostRateLimiter,
    default_limiter: HostRateLimiter | None = None,
    timeout: float = 15,
) -> feedparser.FeedParserDict | None:
    if is_sec_url(feed_url):
        sec_limiter.wait(feed_url)
        headers = SEC_HEADERS
    else:
        if default_limiter:
            default_limiter.wait(feed_url)
        headers = HEADERS

    try:
        resp = session.get(feed_url, headers=headers, timeout=timeout)
        resp.raise_for_status()
        return feedparser.parse(resp.text)
    except requests.HTTPError as exc:
        preview = exc.response.text if exc.response is not None else ""
        print(f"  ! Failed to load RSS feed {feed_url}: {exc} | {preview}")
    except requests.RequestException as exc:
        print(f"  ! Failed to load RSS feed {feed_url}: {exc}")
    return None


def load_feeds_from_yaml(yaml_path: str) -> list[tuple[str, str]]:
    """Return a list of (source_name, feed_url) pairs from a YAML mapping of lists."""
    with open(yaml_path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    feeds: list[tuple[str, str]] = []
    sources = data.get("sources", {})
    invalid_domain = data.get("invalid_domain", [])
    paid_domain = data.get("paid_domain", [])
    for source_name, urls in sources.items():
        if isinstance(urls, list):
            for url in urls:
                if url:
                    feeds.append((str(source_name), str(url).strip()))
    return feeds, invalid_domain, paid_domain


def clean_text(text: str) -> str:
    """Normalize whitespace and strip HTML tags if present."""
    if not text:
        return ""
    soup = BeautifulSoup(text, "html.parser")
    return " ".join(soup.get_text(separator=" ").split())


def extract_author(entry: dict, soup: BeautifulSoup | None) -> str:
    """Try RSS entry fields first, then HTML meta tags."""
    if entry.get("author"):
        return clean_text(entry["author"])

    authors = entry.get("authors")
    if isinstance(authors, list) and authors:
        names = [a.get("name", "").strip() for a in authors if a.get("name")]
        if names:
            return ", ".join(names)

    if soup:
        for attr_name, attr_val in [
            ("name", "author"),
            ("property", "article:author"),
            ("name", "parsely-author"),
        ]:
            tag = soup.find("meta", attrs={attr_name: attr_val})
            if tag and tag.get("content"):
                return clean_text(tag["content"])

    return ""


# def extract_full_story(url: str) -> tuple[str, BeautifulSoup | None]:
#     """Fetch an article URL and extract main story paragraphs."""
#     if not url:
#         return "", None

#     try:
#         resp = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
#         resp.raise_for_status()
#     except requests.RequestException as exc:
#         return f"[Fetch failed: {exc}]", None

#     soup = BeautifulSoup(resp.text, "html.parser")

#     # Remove script/style/nav/footer elements before reading article body
#     for tag in soup(["script", "style", "noscript", "header", "footer", "aside", "nav"]):
#         tag.decompose()

#     # Target <article> if present, otherwise fall back to page paragraphs
#     container = soup.find("article") or soup
#     paragraphs = [
#         " ".join(p.get_text().split())
#         for p in container.find_all("p")
#         if len(p.get_text(strip=True)) >= 40
#     ]

#     story_text = "\n\n".join(paragraphs)
#     return story_text, soup


def extract_full_story_bs4(url: str, timeout: int) -> tuple[str, BeautifulSoup | None]:
    """Fetch an article URL and extract main story paragraphs."""
    if not url:
        return "", None

    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout)
        resp.raise_for_status()
    except requests.RequestException as exc:
        return f"[Fetch failed: {exc}]", None

    soup = BeautifulSoup(resp.text, "html.parser")

    # Remove script/style/nav/footer elements before reading article body
    for tag in soup(["script", "style", "noscript", "header", "footer", "aside", "nav"]):
        tag.decompose()

    # Target <article> if present, otherwise fall back to page paragraphs
    container = soup.find("article") or soup
    # paragraphs = [
    #     " ".join(p.get_text().split()) for p in container.find_all("p") if len(p.get_text()) >= 40
    # ]
    paragraphs: list[str] = []
    for p in container.find_all("p"):
        cleaned = " ".join(p.get_text().split())
        if len(cleaned) < 40:
            continue

        # Skip if this paragraph overlaps an already-kept one (e.g., nested <p> or duplicate)
        if any(cleaned in existing or existing in cleaned for existing in paragraphs):
            continue

        paragraphs.append(cleaned)

    story_text = "\n\n".join(paragraphs)
    return story_text, soup


def parse_published_date(entry: dict) -> str:
    """Return ISO-8601 UTC timestamp if parsed, otherwise raw published string."""
    published_parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if published_parsed:
        dt = datetime(*published_parsed[:6], tzinfo=UTC)
        return dt.isoformat()
    return clean_text(entry.get("published") or entry.get("updated") or "")


def get_collection_date() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(UTC).isoformat()


def cleaned_link(link: str) -> str:
    """Return a cleaned version of the link (e.g., remove UTM parameters)."""
    parsed = urlparse(link)
    # Remove query parameters like UTM
    cleaned_query = "&".join(
        f"{k}={v}"
        for k, v in (param.split("=") for param in parsed.query.split("&") if "=" in param)
        if not k.lower().startswith("utm_")
    )
    cleaned_url = parsed._replace(query=cleaned_query).geturl()

    if cleaned_url.startswith("https://www.google.com/url?"):
        # Extract the actual URL from Google's redirect
        query_params = dict(param.split("=") for param in parsed.query.split("&") if "=" in param)
        actual_url = query_params.get("url")
        if actual_url:
            return actual_url

    return cleaned_url


def get_domain_names(domain_list: list[list]) -> list:
    """Extract the domain from a URL."""
    domain_list = list(itertools.chain.from_iterable(domain_list))
    domain_list = [
        d.lower().strip().replace(".com", "").replace("www.", "") for d in domain_list if d
    ]
    return domain_list


def collect_news(
    feeds: list[tuple[str, str]], invalid, paid, news_cfg: NewsScraperConfig
) -> list[dict]:
    rows: list[dict] = []
    seen_links: set[str] = set()

    for source_name, feed_url in feeds:
        print(f"Fetching feed [{source_name}]: {feed_url}")

        # try:
        #     resp = requests.get(feed_url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
        #     resp.raise_for_status()
        #     parsed = feedparser.parse(resp.text)
        # except requests.RequestException as exc:
        #     print(f"  ! Failed to load RSS feed {feed_url}: {exc}")
        #     continue

        parsed = fetch_feed(
            feed_url,
            requests.Session(),
            HostRateLimiter(news_cfg.sec_min_interval_seconds),
            HostRateLimiter(news_cfg.default_min_interval_seconds or 0.5),
            timeout=news_cfg.request_timeout,
        )

        for entry in parsed.entries:
            link = (entry.get("link") or "").strip()
            if not link or link in seen_links:
                continue
            seen_links.add(link)

            headline = clean_text(entry.get("title", ""))
            description = clean_text(entry.get("summary") or entry.get("description") or "")
            published = parse_published_date(entry)

            story_text = ""
            soup = None

            domain = urlparse(cleaned_link(link)).netloc

            if news_cfg.fetch_full_story:
                domain_cleaned = domain.replace(".com", "").replace("www.", "")
                if domain_cleaned in get_domain_names([invalid, paid]):
                    print(f"  ! Skipping article from invalid/paid domain: {domain}")
                    story_text, soup = "", None
                else:
                    story_text, soup = extract_full_story_bs4(
                        cleaned_link(link), news_cfg.request_timeout
                    )
                    time.sleep(news_cfg.polite_wait_seconds)  # Polite delay between article fetches

            # domain = urlparse(cleaned_link(link)).netloc
            author = extract_author(entry, soup)

            rows.append(
                {
                    "source": source_name,
                    "domain": domain,
                    "headline": headline,
                    "description": description,
                    "author": author,
                    "published_at": published,
                    "collected_at": get_collection_date(),
                    "source_url": link,
                    "url": cleaned_link(link),
                    "full_story": story_text,
                }
            )

    return rows


def save_to_csv(rows: list[dict], output_path: str) -> None:
    fieldnames = [
        "source",
        "domain",
        "headline",
        "description",
        "author",
        "published_at",
        "collected_at",
        "source_url",
        "url",
        "full_story",
    ]
    if os.path.exists(output_path):
        filename = os.path.splitext(output_path)[0].split("/")[-1]
        filename = filename + f"_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        output_path = os.path.join(os.path.dirname(output_path), filename)

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


# def main() -> None:
#     feeds, invalid, paid = load_feeds_from_yaml(DEFAULT_NEWS_RSS_YAML)
#     if not feeds:
#         print(f"No feed URLs found in {DEFAULT_NEWS_RSS_YAML}.")
#         return

#     articles = collect_news(feeds, invalid, paid, fetch_story=FETCH_FULL_STORY)
#     save_to_csv(articles, DEFAULT_NEWS_OUTPUT_CSV)
#     print(f"Saved {len(articles)} articles to {DEFAULT_NEWS_OUTPUT_CSV}.")


# if __name__ == "__main__":
#     main()
