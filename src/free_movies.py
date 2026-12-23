
import requests

ARCHIVE_SEARCH_URL = "https://archive.org/advancedsearch.php"
ARCHIVE_METADATA_URL = "https://archive.org/metadata"


import re

def normalize_title(value):
    value = value.lower().strip()
    value = re.sub(r"\s*\(\d{4}\)\s*$", "", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


def search_archive_candidates(query, limit=50):
    params = {
        "q": f'mediatype:movies AND title:("{query}")',
        "fl[]": [
            "identifier",
            "title",
            "year",
            "language",
            "licenseurl",
            "description",
        ],
        "rows": limit,
        "page": 1,
        "output": "json",
    }

    response = requests.get(
        ARCHIVE_SEARCH_URL,
        params=params,
        timeout=30,
    )
    response.raise_for_status()

    documents = (
        response.json()
        .get("response", {})
        .get("docs", [])
    )

    target = normalize_title(query)
    matches = []

    for movie in documents:
        candidate = normalize_title(movie.get("title", ""))

        if candidate == target:
            matches.append(movie)

    return matches

def get_archive_metadata(identifier):
    response = requests.get(
        f"{ARCHIVE_METADATA_URL}/{identifier}",
        timeout=30,
    )
    response.raise_for_status()

    return response.json()


def get_video_files(metadata):
    playable_formats = {
        "h.264",
        "mpeg4",
        "mpeg4 2",
        "ogg video",
    }

    files = []

    for item in metadata.get("files", []):
        if item.get("format", "").lower() in playable_formats:
            files.append(item)

    return files
