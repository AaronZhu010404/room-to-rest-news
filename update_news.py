import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from html import unescape
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

FEED = Path(__file__).parent / "site" / "news.json"
ENDPOINT = "https://api.gdeltproject.org/api/v2/doc/doc"
SINGAPORE = ZoneInfo("Asia/Singapore")
BIGQUERY_LOOKBACK_DAYS = 3
BIGQUERY_MAX_BYTES = 12 * 1024 ** 3
SOURCES = {
    "straitstimes.com": ("The Straits Times", {"singapore", "tech", "opinion", "world", "asia"}),
    "channelnewsasia.com": ("CNA", {"singapore", "commentary", "asia", "world", "today", "cna-insider"}),
}
YOUNG_QUERY = '(teen OR teens OR teenagers OR adolescents OR youth OR children OR minors OR "young people" OR "young users" OR "under 18" OR "secondary school")'
TOPIC_QUERY = (
    '("online safety" OR "online harms" OR "social media" OR cyberbullying OR "age checks" OR '
    '"age assurance" OR "age verification" OR "screen time" OR "digital well-being" OR '
    '"digital wellbeing" OR "digital habits" OR "parental controls" OR "phone use" OR '
    '"smartphone use" OR "online gaming" OR Roblox OR chatbots OR "AI companions")'
)
YOUNG = re.compile(
    r"\b(teen\w*|youth\w*|child\w*|minor(?:s)?|adolescen\w*|young (?:people|users)|"
    r"under[- ]?(?:13|16|18)s?|secondary school(?: students)?|schoolchildren)\b", re.I
)
ONLINE = re.compile(
    r"\b(online|social media|cyber\w*|chatbots?|digital|screens?[- ]?time|smartphones?|"
    r"phone use|parental controls?|ai companions?|instagram|tiktok|roblox|snapchat|youtube)\b", re.I
)
PRACTICES = re.compile(
    r"\b(screens?[- ]?time|digital (?:well[- ]?being|habits|literacy|parenting)|"
    r"parental controls?|(?:smart)?phone (?:use|habits)|online gam(?:es?|ing)|"
    r"roblox|chatbots?|ai companions?)\b", re.I
)
SAFETY = re.compile(
    r"\b(safet\w*|harm\w*|cyberbully\w*|bully\w*|safeguard\w*|"
    r"age[- ](?:checks?|verification|assurance|limits?|restrictions?)|"
    r"bans?|restrict\w*|limits?|stranger\w*|privacy|protect\w*|addict\w*|"
    r"rules?|regulat\w*|exploit\w*|harass\w*|sexually explicit)\b", re.I
)
AGE = re.compile(r"\bage[- ](?:assurance|checks?|verification|limits?|restrictions?)\b", re.I)
LOCAL = re.compile(r"\b(Singapore|S'pore|S’pore|IMDA|MDDI)\b", re.I)
HTML_TAG = re.compile(r"<[^>]+>")


def plain(value):
    return " ".join(HTML_TAG.sub("", unescape(str(value or ""))).split())


def canonical(url, domain):
    parts = urlsplit(url)
    if (parts.scheme not in {"http", "https"} or parts.netloc.lower() not in {domain, "www." + domain}
            or parts.path.startswith(("//", "/."))):
        return None
    path = parts.path.rstrip("/")
    sections = path.strip("/").split("/")
    if len(sections) < 2 or sections[0] not in SOURCES[domain][1] or "-" not in sections[-1]:
        return None
    if domain == "channelnewsasia.com" and not re.search(r"-\d+$", sections[-1]):
        return None
    return urlunsplit(("https", "www." + domain, path, "", ""))


def article(result, domain, oldest, today):
    raw_url = result.get("url", "")
    if not isinstance(raw_url, str):
        return None
    try:
        url = canonical(raw_url, domain)
    except ValueError:
        return None
    if url is None or result.get("language", "English") != "English":
        return None
    title = re.sub(r"\s+[-|–]\s+(?:CNA|The Straits Times)$", "", plain(result.get("title")), flags=re.I)
    headline = f"{title} {urlsplit(url).path.replace('-', ' ').replace('/', ' ')}"
    if not 15 <= len(title) <= 235 or not ONLINE.search(headline):
        return None
    if not (SAFETY.search(headline) or PRACTICES.search(headline)):
        return None
    if not YOUNG.search(headline) and not (AGE.search(headline) and LOCAL.search(headline)):
        return None
    if "/singapore/" not in url and not LOCAL.search(headline):
        return None
    try:
        indexed = datetime.strptime(result.get("seendate") or "", "%Y%m%dT%H%M%SZ")
    except (TypeError, ValueError):
        return None
    indexed_day = indexed.replace(tzinfo=timezone.utc).astimezone(SINGAPORE).date()
    if not oldest <= indexed_day <= today:
        return None
    return {"source": SOURCES[domain][0], "date": indexed_day.isoformat(),
            "dateKind": "indexed", "title": title, "url": url,
            "cover": "age" if AGE.search(headline) else "access"}


def fetch(days):
    domains = "(" + " OR ".join(f"domain:{domain}" for domain in SOURCES) + ")"
    params = urlencode({"query": f"{domains} sourcelang:english {YOUNG_QUERY} {TOPIC_QUERY}",
                        "mode": "artlist", "format": "json", "sort": "datedesc",
                        "timespan": f"{days}d", "maxrecords": "200"})
    request = Request(f"{ENDPOINT}?{params}", headers={"Accept": "application/json",
                                                     "User-Agent": "Room-to-Rest news index"})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=28) as response:
                raw = response.read()
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise ValueError("Unexpected GDELT response")
                records = data.get("articles", [])
                if not isinstance(records, list):
                    raise ValueError("Unexpected GDELT article list")
                return records
        except HTTPError as error:
            if error.code not in {429, 500, 502, 503, 504} or attempt == 2:
                raise
            retry_after = (error.headers.get("Retry-After") or "").strip()
            pause = max(35 * (attempt + 1), int(retry_after)) if retry_after.isdecimal() else 35 * (attempt + 1)
            if pause > 120:
                raise
            print(f"GDELT returned HTTP {error.code}; waiting {pause} seconds before retry.", flush=True)
            time.sleep(pause)
        except (TimeoutError, URLError):
            if attempt == 2:
                raise
            time.sleep(35 * (attempt + 1))



BIGQUERY_SQL = """
    WITH articles AS (
        SELECT
            DocumentIdentifier AS url,
            REGEXP_EXTRACT(Extras, r'(?s)<PAGE_TITLE>(.*?)</PAGE_TITLE>') AS title,
            CAST(DATE AS STRING) AS indexed
        FROM `gdelt-bq.gdeltv2.gkg_partitioned`
        WHERE _PARTITIONDATE BETWEEN @utc_start AND @utc_end
          AND SourceCommonName IN UNNEST(@hosts)
          AND DocumentIdentifier IS NOT NULL
    )
    SELECT url, title, indexed
    FROM articles
    WHERE LENGTH(title) BETWEEN 15 AND 400
    QUALIFY ROW_NUMBER() OVER (PARTITION BY url ORDER BY indexed, title) = 1
"""


def fetch_bigquery(oldest, today):
    from google.api_core.exceptions import GoogleAPIError
    from google.auth.exceptions import GoogleAuthError
    from google.cloud import bigquery

    project = os.getenv("GCP_BIGQUERY_PROJECT")
    if not project:
        raise ValueError("GCP_BIGQUERY_PROJECT is required for the BigQuery fallback")

    # A Singapore calendar day can begin on the previous UTC date.
    config = bigquery.QueryJobConfig(
        maximum_bytes_billed=BIGQUERY_MAX_BYTES,
        query_parameters=[
            bigquery.ScalarQueryParameter("utc_start", "DATE", oldest - timedelta(days=1)),
            bigquery.ScalarQueryParameter("utc_end", "DATE", today),
            bigquery.ArrayQueryParameter(
                "hosts", "STRING", [host for domain in SOURCES for host in (domain, f"www.{domain}")]
            ),
        ],
    )
    print(f"Querying GDELT BigQuery for {oldest} through {today}, Singapore time.", flush=True)
    try:
        with bigquery.Client(project=project, location="US") as client:
            rows = client.query_and_wait(BIGQUERY_SQL, job_config=config, wait_timeout=90)
            records = []
            for row in rows:
                indexed = row.indexed
                if indexed and re.fullmatch(r"\d{14}", indexed):
                    records.append({
                        "url": row.url,
                        "title": row.title,
                        "seendate": f"{indexed[:8]}T{indexed[8:]}Z",
                    })
            return records
    except (GoogleAPIError, GoogleAuthError) as error:
        raise ValueError(f"GDELT BigQuery query failed: {error}") from error


def refresh(today, backfill_days, source):
    existing = json.loads(FEED.read_text(encoding="utf-8"))
    if not isinstance(existing, list):
        raise ValueError("Expected an array in news.json")
    history = {item["url"]: item for item in existing}
    indexed_sources = {item["source"] for item in existing if item.get("dateKind") == "indexed"}
    days = 14 if len(indexed_sources) == len(SOURCES) else backfill_days
    if source == "bigquery":
        oldest = today - timedelta(days=BIGQUERY_LOOKBACK_DAYS - 1)
        records = fetch_bigquery(oldest, today)
    else:
        oldest = today - timedelta(days=days)
        records = fetch(days)
    counts = {domain: [0, 0, 0] for domain in SOURCES}
    for record in records:
        if not isinstance(record, dict) or not isinstance(record.get("url"), str):
            continue
        try:
            domain = urlsplit(record["url"]).netloc.lower().removeprefix("www.")
        except ValueError:
            continue
        if domain not in SOURCES:
            continue
        counts[domain][0] += 1
        item = article(record, domain, oldest, today)
        if item is None:
            continue
        counts[domain][1] += 1
        if item["url"] not in history:
            history[item["url"]] = item
            counts[domain][2] += 1
    for domain, (returned, eligible, added) in counts.items():
        print(f"{domain}: {returned} GDELT records, {eligible} eligible, {added} added.")

    ordered = sorted(history.values(), key=lambda item: (item["date"], item["url"]), reverse=True)
    if ordered != existing:
        temporary = FEED.with_suffix(".tmp")
        temporary.write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(FEED)
    print(f"{len(ordered)} articles in the archive.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Update the Room to Rest news archive.")
    parser.add_argument("--source", choices=("doc", "bigquery"), default="doc")
    args = parser.parse_args()
    try:
        refresh(datetime.now(SINGAPORE).date(), backfill_days=45, source=args.source)
    except (OSError, ValueError) as error:
        sys.exit(f"News refresh ended: {error}")
