import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta
from html import unescape
from pathlib import Path
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

FEED = Path(__file__).parent / "site" / "news.json"
ENDPOINT = "https://api.search.brave.com/res/v1/web/search"
SOURCES = {
    "straitstimes.com": ("The Straits Times", ("singapore", "tech", "opinion", "world", "asia")),
    "channelnewsasia.com": ("CNA", ("singapore", "commentary", "asia", "world", "today")),
}
SEARCHES = (
    '(teen OR teens OR youth OR children) ("online safety" OR cyberbullying OR "online harm")',
    '(teen OR teens OR youth OR children) ("social media" OR "age checks" OR "age assurance") safeguards',
    '(teen OR teens OR youth OR children) ("AI chatbot" OR "AI companion") online safety',
)
YOUNG = re.compile(r"\b(teen\w*|youth\w*|child\w*|minor\w*|adolescen\w*|young (?:people|users))\b", re.I)
SAFETY = re.compile(
    r"\b(online safet\w*|online harms?|cyberbully\w*|safeguard\w*|age (?:checks?|verification|assurance|limits?)|"
    r"social media (?:bans?|limits?|access|restrictions?|rules?)|"
    r"(?:protect|restrict)\w* .{0,34}(?:social media|online)|chatbot\w* safety)\b", re.I
)
SINGAPORE = re.compile(r"\b(Singapore|S'pore|S’pore|IMDA|MDDI)\b", re.I)
TAG = re.compile(r"<[^>]+>")


def plain(value):
    return " ".join(unescape(TAG.sub("", str(value or ""))).split())


def article(result, domain, oldest, newest):
    parts = urlsplit(result.get("url", ""))
    if (parts.scheme != "https" or parts.netloc not in (domain, "www." + domain)
            or parts.path.startswith(("//", "/."))):
        return None
    sections = parts.path.strip("/").split("/")
    source, allowed_sections = SOURCES[domain]
    if len(sections) < 2 or sections[0] not in allowed_sections or "-" not in sections[-1]:
        return None
    if domain == "channelnewsasia.com" and not re.search(r"-\d+$", sections[-1]):
        return None

    title = plain(result.get("title"))
    title = re.sub(r"\s+[-|]\s+(?:CNA|The Straits Times)$", "", title, flags=re.I)
    context = f"{title} {plain(result.get('description'))}"
    if not 15 <= len(title) <= 220 or not YOUNG.search(context) or not SAFETY.search(context):
        return None
    if sections[0] != "singapore" and not SINGAPORE.search(context):
        return None
    try:
        found_date = date.fromisoformat(result.get("page_age", "")[:10])
    except (TypeError, ValueError):
        return None
    if not oldest <= found_date <= newest:
        return None
    cover = "age" if re.search(r"\bage (?:assurance|checks?|verification|limits?)\b", context, re.I) else "access"
    url = urlunsplit(("https", "www." + domain, parts.path.rstrip("/"), "", ""))
    return {"source": source, "date": found_date.isoformat(), "dateKind": "reported",
            "title": title, "url": url, "cover": cover}


def search(domain, query, oldest, newest, key):
    params = urlencode({"q": f"site:{domain} {query}", "country": "SG", "search_lang": "en",
                        "freshness": f"{oldest.isoformat()}to{newest.isoformat()}",
                        "count": 12, "text_decorations": "false"})
    request = Request(f"{ENDPOINT}?{params}", headers={"Accept": "application/json",
                                                      "X-Subscription-Token": key})
    with urlopen(request, timeout=25) as response:
        return (json.load(response).get("web") or {}).get("results") or []


def refresh(key, today):
    articles = json.loads(FEED.read_text(encoding="utf-8"))
    if not isinstance(articles, list):
        raise ValueError("Expected an array in news.json")
    by_url = {item["url"]: item for item in articles}
    oldest = today - timedelta(days=14)
    for domain in SOURCES:
        for query in SEARCHES:
            for result in search(domain, query, oldest, today, key):
                item = article(result, domain, oldest, today)
                if item is not None:
                    by_url.setdefault(item["url"], item)
            time.sleep(1.05)
    ordered = sorted(by_url.values(), key=lambda item: (item["date"], item["url"]), reverse=True)[:24]
    if ordered != articles:
        temporary = FEED.with_suffix(".tmp")
        temporary.write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(FEED)
    print(f"{len(ordered)} articles in the feed.")


if __name__ == "__main__":
    token = os.environ.get("BRAVE_SEARCH_API_KEY")
    if not token:
        sys.exit("Set the BRAVE_SEARCH_API_KEY repository secret before collecting news.")
    try:
        refresh(token, datetime.now(ZoneInfo("Asia/Singapore")).date())
    except (OSError, ValueError) as error:
        sys.exit(f"Update failed without replacing the current feed: {type(error).__name__}: {error}")
