
from concurrent.futures import ThreadPoolExecutor, as_completed
from difflib import SequenceMatcher
import re
import requests

from src.tmdb_config import tmdb_get


TIMEOUT = 20

ARCHIVE_URL = "https://archive.org/advancedsearch.php"
TVMAZE_URL = "https://api.tvmaze.com"
WIKIPEDIA_URL = "https://en.wikipedia.org/w/api.php"
WIKIDATA_URL = "https://www.wikidata.org/w/api.php"
ANILIST_URL = "https://graphql.anilist.co"
JIKAN_URL = "https://api.jikan.moe/v4"


def normalize_title(title):
    title = str(title or "").lower().strip()
    title = re.sub(r"\s*\(\d{4}\)\s*$", "", title)
    title = re.sub(r"[^a-z0-9]+", " ", title)
    return " ".join(title.split())


def make_result(
    title,
    media_type,
    year=None,
    language=None,
    overview=None,
    image=None,
    url=None,
    source=None,
    external_id=None,
):
    return {
        "title": title or "Unknown title",
        "media_type": media_type,
        "year": str(year or ""),
        "language": language or "",
        "overview": overview or "",
        "image": image or "",
        "url": url or "",
        "source": source or "",
        "external_id": str(external_id or ""),
        "sources": [source] if source else [],
    }


def request_json(url, params=None, method="GET", json_data=None):
    response = requests.request(
        method,
        url,
        params=params,
        json=json_data,
        timeout=TIMEOUT,
        headers={"User-Agent": "CineMatch/1.0 movie-discovery"},
    )
    response.raise_for_status()
    return response.json()


# 1. TMDB: Movies and TV series

def search_tmdb(query, limit=20):
    data = tmdb_get(
        "search/multi",
        {
            "query": query,
            "include_adult": "false",
            "page": 1,
        },
    )

    results = []

    for item in data.get("results", [])[:limit]:
        kind = item.get("media_type")

        if kind not in ("movie", "tv"):
            continue

        title = item.get("title") or item.get("name")
        date = item.get("release_date") or item.get("first_air_date")
        poster = item.get("poster_path")

        results.append(make_result(
            title=title,
            media_type=kind,
            year=date[:4] if date else "",
            language=item.get("original_language"),
            overview=item.get("overview"),
            image=f"https://image.tmdb.org/t/p/w500{poster}" if poster else "",
            url=f"https://www.themoviedb.org/{kind}/{item['id']}",
            source="TMDB",
            external_id=item.get("id"),
        ))

    return results


# 2. TVMaze: Television series

def search_tvmaze(query, limit=20):
    data = request_json(
        f"{TVMAZE_URL}/search/shows",
        {"q": query},
    )

    results = []

    for entry in data[:limit]:
        show = entry.get("show", {})
        image = show.get("image") or {}
        premiered = show.get("premiered") or ""

        results.append(make_result(
            title=show.get("name"),
            media_type="tv",
            year=premiered[:4],
            language=show.get("language"),
            overview=show.get("summary"),
            image=image.get("medium") or image.get("original"),
            url=show.get("url"),
            source="TVMaze",
            external_id=show.get("id"),
        ))

    return results


# 3. Internet Archive: Film collections

def search_archive(query, limit=20):
    params = {
        "q": f'mediatype:movies AND title:("{query}")',
        "fl[]": [
            "identifier", "title", "year",
            "language", "description", "licenseurl",
        ],
        "rows": limit,
        "page": 1,
        "output": "json",
    }

    data = request_json(ARCHIVE_URL, params)
    documents = data.get("response", {}).get("docs", [])

    results = []

    for item in documents:
        identifier = item.get("identifier")

        results.append(make_result(
            title=item.get("title"),
            media_type="movie",
            year=item.get("year"),
            language=item.get("language"),
            overview=item.get("description"),
            url=f"https://archive.org/details/{identifier}",
            source="Internet Archive",
            external_id=identifier,
        ))

    return results


# 4. AniList: Anime movies and series

def search_anilist(query, limit=20):
    graphql = """
    query ($search: String, $perPage: Int) {
      Page(perPage: $perPage) {
        media(search: $search, type: ANIME) {
          id
          format
          seasonYear
          description
          siteUrl
          coverImage {
            large
          }
          title {
            romaji
            english
            native
          }
        }
      }
    }
    """

    data = request_json(
        ANILIST_URL,
        method="POST",
        json_data={
            "query": graphql,
            "variables": {
                "search": query,
                "perPage": limit,
            },
        },
    )

    media_items = data.get("data", {}).get("Page", {}).get("media", [])
    results = []

    for item in media_items:
        titles = item.get("title") or {}

        results.append(make_result(
            title=titles.get("english") or titles.get("romaji"),
            media_type="anime",
            year=item.get("seasonYear"),
            overview=item.get("description"),
            image=(item.get("coverImage") or {}).get("large"),
            url=item.get("siteUrl"),
            source="AniList",
            external_id=item.get("id"),
        ))

    return results


# 5. Jikan: MyAnimeList public anime API

def search_jikan(query, limit=20):
    data = request_json(
        f"{JIKAN_URL}/anime",
        {"q": query, "limit": limit},
    )

    results = []

    for item in data.get("data", []):
        year = item.get("year")
        if not year:
            year = (item.get("aired") or {}).get("prop", {}).get(
                "from", {}
            ).get("year")

        images = item.get("images") or {}
        image = (images.get("jpg") or {}).get("large_image_url")

        results.append(make_result(
            title=item.get("title"),
            media_type="anime",
            year=year,
            overview=item.get("synopsis"),
            image=image,
            url=item.get("url"),
            source="Jikan",
            external_id=item.get("mal_id"),
        ))

    return results


# 6. Wikipedia: International film and series discovery

def search_wikipedia(query, limit=20):
    data = request_json(
        WIKIPEDIA_URL,
        {
            "action": "query",
            "list": "search",
            "srsearch": query + " film OR television series",
            "srlimit": limit,
            "format": "json",
        },
    )

    results = []

    for item in data.get("query", {}).get("search", []):
        title = item.get("title", "")

        results.append(make_result(
            title=title,
            media_type="unknown",
            overview=re.sub(
                r"<[^>]+>", "", item.get("snippet", "")
            ),
            url="https://en.wikipedia.org/wiki/" + requests.utils.quote(
                title.replace(" ", "_")
            ),
            source="Wikipedia",
            external_id=item.get("pageid"),
        ))

    return results


# 7. Wikidata: Global knowledge graph

def search_wikidata(query, limit=20):
    params = {
        "action": "wbsearchentities",
        "search": query,
        "language": "en",
        "type": "item",
        "limit": limit,
        "format": "json",
    }

    data = request_json(WIKIDATA_URL, params)
    results = []

    for item in data.get("search", []):
        description = item.get("description", "").lower()

        if not any(word in description for word in (
            "film", "movie", "television series",
            "anime", "animated series",
        )):
            continue

        results.append(make_result(
            title=item.get("label"),
            media_type="unknown",
            overview=item.get("description"),
            url=item.get("concepturi"),
            source="Wikidata",
            external_id=item.get("id"),
        ))

    return results


# Independent source registry

SEARCH_SOURCES = {
    "TMDB": search_tmdb,
    "TVMaze": search_tvmaze,
    "Internet Archive": search_archive,
    "AniList": search_anilist,
    "Jikan": search_jikan,
    "Wikipedia": search_wikipedia,
    "Wikidata": search_wikidata,
}


def merge_results(all_results):
    merged = {}

    for item in all_results:
        normalized = normalize_title(item["title"])

        if not normalized:
            continue

        key = (
            normalized,
            item["year"],
            item["media_type"],
        )

        if key not in merged:
            merged[key] = item.copy()
            continue

        existing = merged[key]

        for source in item["sources"]:
            if source not in existing["sources"]:
                existing["sources"].append(source)

        for field in ("image", "overview", "language", "url"):
            if not existing.get(field) and item.get(field):
                existing[field] = item[field]

        if existing["media_type"] == "unknown":
            existing["media_type"] = item["media_type"]

    return list(merged.values())


def calculate_relevance(query, title):
    q = normalize_title(query)
    t = normalize_title(title)

    if not q or not t:
        return 0.0

    if q == t:
        return 1.0

    if t.startswith(q + " "):
        suffix = t[len(q):].strip()

        # Numbered sequels
        if re.fullmatch(r"\d+", suffix):
            return 0.75

        # Avoid unrelated titles sharing the query prefix
        return 0.70

    if t.startswith(q + " "):
        return 0.70

    if q in t.split():
        return 0.60

    similarity = SequenceMatcher(None, q, t).ratio()

    return similarity * 0.55


def search_global(query, limit_per_source=20, enabled_sources=None):
    if not query or not query.strip():
        return {
            "results": [],
            "exact_matches": [],
            "related_results": [],
            "sources_checked": [],
            "successful_sources": [],
            "source_errors": {},
        }

    selected_sources = {
        name: function
        for name, function in SEARCH_SOURCES.items()
        if enabled_sources is None or name in enabled_sources
    }

    all_results = []
    source_errors = {}
    successful_sources = []

    with ThreadPoolExecutor(
        max_workers=max(1, len(selected_sources))
    ) as executor:
        futures = {
            executor.submit(
                function, query.strip(), limit_per_source
            ): name
            for name, function in selected_sources.items()
        }

        for future in as_completed(futures):
            source_name = futures[future]

            try:
                all_results.extend(future.result())
                successful_sources.append(source_name)
            except Exception as error:
                source_errors[source_name] = str(error)

    results = merge_results(all_results)
    target = normalize_title(query)

    exact_matches = []
    related_results = []

    for item in results:
        title = normalize_title(item["title"])

        if not title or "disambiguation" in title:
            continue

        if title == target:
            item["relevance"] = 1.0
            exact_matches.append(item)

        elif title.startswith(target + " "):
            suffix = title[len(target):].strip()

            # Only allow numbered sequels and meaningful franchise titles.
            if re.fullmatch(r"\d+", suffix):
                item["relevance"] = 0.75
                related_results.append(item)

            elif suffix.startswith(("the last airbender", "fire and ash",
                                    "the way of water", "seven havens")):
                item["relevance"] = 0.85
                related_results.append(item)

        elif target in title:
            item["relevance"] = 0.60
            related_results.append(item)

    exact_matches.sort(key=lambda x: (x["year"] or "9999", x["title"]))
    related_results.sort(
        key=lambda x: (-x["relevance"], x["title"].lower())
    )

    final_results = exact_matches + related_results

    return {
        "results": final_results,
        "exact_matches": exact_matches,
        "related_results": related_results,
        "sources_checked": list(selected_sources.keys()),
        "successful_sources": successful_sources,
        "source_errors": source_errors,
    }
