
import os
import re
import time
import requests
import pandas as pd
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_FILE = os.path.join(ROOT, "data", "wiki_poster_cache.csv")

HEADERS = {
    "User-Agent": "CineMatch/1.0 (educational movie recommendation project)"
}

API_URL = "https://en.wikipedia.org/w/api.php"
SUMMARY_URL = "https://en.wikipedia.org/api/rest_v1/page/summary/"

ARTICLE_ALIASES = {
    "batmanthedarkknightreturnspart2":
        "Batman: The Dark Knight Returns (film)",

    "batmanrobin":
        "Batman & Robin (film)",
}


def normalize_title(title):
    return re.sub(r"[^a-z0-9]+", "", str(title).lower())


def load_cache():
    if os.path.exists(CACHE_FILE):
        try:
            cache = pd.read_csv(CACHE_FILE).fillna("")

            required = {
                "title", "title_key", "year",
                "article_title", "poster_url", "status"
            }

            if required.issubset(cache.columns):
                return cache

        except Exception as error:
            print(f"Could not read poster cache: {error}")

    return pd.DataFrame(columns=[
        "title", "title_key", "year", "article_title",
        "poster_url", "status"
    ])


def save_cache(cache):
    os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
    cache.to_csv(CACHE_FILE, index=False)


def get_article_poster(article_title):
    """Get the thumbnail for one exact Wikipedia article."""

    response = requests.get(
        API_URL,
        params={
            "action": "query",
            "format": "json",
            "list": "search",
            "srsearch": f'intitle:"{article_title}"',
            "srlimit": 10
        },
        headers=HEADERS,
        timeout=15
    )
    response.raise_for_status()

    results = response.json().get("query", {}).get("search", [])

    for result in results:
        found_title = result.get("title", "")

        if normalize_title(found_title) != normalize_title(article_title):
            continue

        summary_url = SUMMARY_URL + quote(
            found_title.replace(" ", "_"), safe=""
        )

        summary_response = requests.get(
            summary_url,
            headers=HEADERS,
            timeout=15
        )
        summary_response.raise_for_status()

        summary = summary_response.json()

        if normalize_title(summary.get("title", "")) != normalize_title(article_title):
            continue

        thumbnail = summary.get("thumbnail") or {}
        image_url = thumbnail.get("source")

        if image_url and image_url.startswith("https://"):
            return image_url, found_title

    return None, ""


def get_wikipedia_poster(title, year=None):
    title = str(title).strip()

    if not title:
        return None

    year = str(year or "").strip()

    if year.endswith(".0"):
        year = year[:-2]

    key = normalize_title(title)
    cache = load_cache()

    matches = cache[
        (cache["title_key"] == key) &
        (cache["year"].astype(str) == year)
    ]

    has_alias = key in ARTICLE_ALIASES

    if not matches.empty:
        row = matches.iloc[-1]

        if row["status"] == "success":
            return row["poster_url"]

        if not has_alias:
            return None

    candidates = []

    if has_alias:
        candidates.append(ARTICLE_ALIASES[key])

    if year.isdigit() and len(year) == 4:
        candidates.append(f"{title} ({year} film)")

    candidates.append(title)

    candidates = list(dict.fromkeys(candidates))

    poster_url = None
    article_title = ""

    try:
        for candidate in candidates:
            poster_url, article_title = get_article_poster(candidate)

            if poster_url:
                break

            time.sleep(0.3)

    except requests.RequestException as error:
        print(f"Wikipedia lookup failed for {title}: {error}")

    new_row = {
        "title": title,
        "title_key": key,
        "year": year,
        "article_title": article_title,
        "poster_url": poster_url or "",
        "status": "success" if poster_url else "not_found"
    }

    if not matches.empty:
        cache = cache.drop(matches.index)

    cache = pd.concat(
        [cache, pd.DataFrame([new_row])],
        ignore_index=True
    )

    save_cache(cache)

    return poster_url
