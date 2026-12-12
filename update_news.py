import json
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
SOURCES = {
    "straitstimes.com": ("The Straits Times", {"singapore", "tech", "opinion", "world", "asia"}),
    "channelnewsasia.com": ("CNA", {"singapore", "commentary", "asia", "world", "today", "cna-insider"}),
}
YOUNG_QUERY = "(teen OR teens OR teenagers OR youth OR children OR minors OR adolescents)"
SAFETY_QUERY = '("online safety" OR "social media" OR cyberbullying OR "age checks" OR "age assurance" OR "online harms" OR chatbot OR chatbots)'
YOUNG = re.compile(r"\b(teen\w*|youth\w*|child\w*|minor\w*|adolescen\w*|young (?:people|users))\b", re.I)
ONLINE = re.compile(r"\b(online|social media|cyber\w*|chatbots?|digital|screens?[- ]?time|instagram|tiktok|roblox|snapchat|youtube)\b", re.I)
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
    if not 15 <= len(title) <= 235 or not ONLINE.search(headline) or not SAFETY.search(headline):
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


def fetch(domain, days):
    params = urlencode({"query": f"domain:{domain} sourcelang:english {YOUNG_QUERY} {SAFETY_QUERY}",
                        "mode": "artlist", "format": "json", "sort": "datedesc",
                        "timespan": f"{days}d", "maxrecords": "100"})
    request = Request(f"{ENDPOINT}?{params}", headers={"Accept": "application/json",
                                                     "User-Agent": "Room-to-Rest news index"})
    for retry in (0, 8, 18):
        if retry:
            time.sleep(retry)
        try:
            with urlopen(request, timeout=28) as response:
                raw = response.read()
                data = json.loads(raw) if raw.strip() else {}
                if not isinstance(data, dict):
                    raise ValueError("Unexpected GDELT response")
                records = data.get("articles", [])
                if not isinstance(records, list):
                    raise ValueError("Unexpected GDELT article list")
                return records
        except HTTPError as error:
            if error.code not in {429, 500, 502, 503, 504} or retry == 18:
                raise
        except (TimeoutError, URLError):
            if retry == 18:
                raise


def refresh(today, backfill_days):
    existing = json.loads(FEED.read_text(encoding="utf-8"))
    if not isinstance(existing, list):
        raise ValueError("Expected an array in news.json")
    history = {item["url"]: item for item in existing}
    indexed_sources = {item["source"] for item in existing if item.get("dateKind") == "indexed"}
    successful = 0
    for position, domain in enumerate(SOURCES):
        if position:
            time.sleep(6)
        days = 14 if SOURCES[domain][0] in indexed_sources else backfill_days
        oldest = today - timedelta(days=days)
        try:
            records = fetch(domain, days)
        except (OSError, ValueError) as error:
            print(f"::warning::GDELT request for {domain} failed: {error}", file=sys.stderr)
            continue
        successful += 1
        added = 0
        matches = 0
        for record in records:
            item = article(record, domain, oldest, today)
            if item is None:
                continue
            matches += 1
            if item["url"] not in history:
                history[item["url"]] = item
                added += 1
        print(f"{domain}: {len(records)} GDELT records, {matches} eligible, {added} added.")
    if successful == 0:
        raise RuntimeError("Both GDELT requests failed. Kept the existing news archive.")
    ordered = sorted(history.values(), key=lambda item: (item["date"], item["url"]), reverse=True)
    if ordered != existing:
        temporary = FEED.with_suffix(".tmp")
        temporary.write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(FEED)
    print(f"{len(ordered)} articles in the archive.")


if __name__ == "__main__":
    try:
        refresh(datetime.now(SINGAPORE).date(), backfill_days=45)
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(f"News refresh ended: {error}")
