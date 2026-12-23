
"""Poster, details and trailer utilities for CineMatch global catalogue."""

from pathlib import Path
from functools import lru_cache
import re

import pandas as pd
import requests
import streamlit as st

from src.wiki_posters import get_wikipedia_poster

ROOT = Path(__file__).resolve().parents[1]

CATALOGUE_PATH = ROOT / "data" / "tmdb_catalogue.csv"
GLOBAL_CATALOGUE_PATH = ROOT / "data" / "global_catalogue.csv"
POSTER_LOOKUP_PATH = ROOT / "data" / "movie_poster_lookup.csv"

IMAGE_BASE_URL = "https://image.tmdb.org/t/p/w500"


def normalize_title(title):
    return re.sub(r"[^a-z0-9]+", "", str(title).lower())


def clean_value(value):
    if value is None:
        return ""

    value = str(value).strip()

    if value.lower() in {"nan", "none", "null"}:
        return ""

    return value


@lru_cache(maxsize=1)
def load_poster_lookup():
    if not POSTER_LOOKUP_PATH.exists():
        return {}

    try:
        data = pd.read_csv(
            POSTER_LOOKUP_PATH,
            dtype={"movie_id": str, "web_url": str},
        )

        data = data.dropna(subset=["movie_id", "web_url"])

        return dict(
            zip(
                data["movie_id"].astype(str).str.strip(),
                data["web_url"].astype(str).str.strip(),
            )
        )

    except Exception as error:
        print(f"Poster lookup loading failed: {error}")
        return {}


@lru_cache(maxsize=1)
def load_catalogue():
    if not CATALOGUE_PATH.exists():
        return pd.DataFrame()

    try:
        catalogue = pd.read_csv(CATALOGUE_PATH)
    except Exception:
        return pd.DataFrame()

    if not {"title", "poster_path"}.issubset(catalogue.columns):
        return pd.DataFrame()

    catalogue = catalogue.copy()

    catalogue["title_key"] = (
        catalogue["title"]
        .fillna("")
        .apply(normalize_title)
    )

    if "release_date" in catalogue.columns:
        catalogue["year"] = (
            catalogue["release_date"]
            .fillna("")
            .astype(str)
            .str[:4]
        )
    else:
        catalogue["year"] = ""

    return catalogue


@lru_cache(maxsize=1)
def load_global_catalogue():
    if not GLOBAL_CATALOGUE_PATH.exists():
        return pd.DataFrame()

    try:
        catalogue = pd.read_csv(
            GLOBAL_CATALOGUE_PATH,
            dtype={
                "tmdb_id": str,
                "media_type": str,
                "poster_path": str,
            },
        )

        required = {"tmdb_id", "media_type", "poster_path"}

        if not required.issubset(catalogue.columns):
            return pd.DataFrame()

        return catalogue

    except Exception as error:
        print(f"Global catalogue loading failed: {error}")
        return pd.DataFrame()


def get_global_catalogue_record(movie):
    """Find a global catalogue record using TMDB ID and media type."""

    if movie is None:
        return None

    tmdb_id = clean_value(movie.get("tmdb_id"))
    media_type = clean_value(movie.get("media_type")).lower()

    if not tmdb_id or media_type not in {"movie", "tv"}:
        return None

    catalogue = load_global_catalogue()

    if catalogue.empty:
        return None

    matches = catalogue[
        (catalogue["tmdb_id"].astype(str) == tmdb_id)
        & (
            catalogue["media_type"]
            .astype(str)
            .str.lower()
            == media_type
        )
    ]

    if matches.empty:
        return None

    return matches.iloc[0].to_dict()


def get_poster_path(movie):
    if movie is None:
        return None

    title = clean_value(movie.get("title"))

    if not title:
        return None

    # 1. Use poster path already attached to the selected record.
    poster = clean_value(movie.get("poster_path"))

    if poster:
        if (
            poster.startswith("/")
            and ".." not in poster
            and "\\" not in poster
        ):
            return f"{IMAGE_BASE_URL}{poster}"

        if poster.startswith("https://"):
            return poster

    # 2. Look up the exact global TMDB record.
    global_record = get_global_catalogue_record(movie)

    if global_record:
        poster = clean_value(global_record.get("poster_path"))

        if (
            poster.startswith("/")
            and ".." not in poster
            and "\\" not in poster
        ):
            return f"{IMAGE_BASE_URL}{poster}"

    release = clean_value(movie.get("release_date"))

    if not release:
        release = clean_value(movie.get("first_air_date"))

    year = release[:4] if len(release) >= 4 else ""

    # 3. Existing local poster lookup.
    movie_id = clean_value(movie.get("movie_id"))

    if not movie_id:
        movie_id = clean_value(movie.get("tmdb_id"))

    media_type = clean_value(movie.get("media_type")).lower()

    if movie_id and media_type != "tv":
        exact_url = load_poster_lookup().get(movie_id)

        if (
            exact_url
            and exact_url.startswith("https://image.tmdb.org/")
        ):
            return exact_url

    # 4. Existing TMDB catalogue fallback.
    catalogue = load_catalogue()

    if not catalogue.empty:
        title_key = normalize_title(title)

        matches = catalogue[
            catalogue["title_key"] == title_key
        ]

        if year and not matches.empty:
            same_year = matches[matches["year"] == year]

            if not same_year.empty:
                matches = same_year

        if not matches.empty:
            valid = matches[
                matches["poster_path"]
                .fillna("")
                .astype(str)
                .str.startswith("/")
            ]

            if not valid.empty:
                path = str(
                    valid.iloc[0]["poster_path"]
                ).strip()

                if ".." not in path and "\\" not in path:
                    return f"{IMAGE_BASE_URL}{path}"

    # 5. Existing Wikipedia fallback.
    try:
        wiki_url = get_wikipedia_poster(
            title,
            year if year.isdigit() else None,
        )

        if wiki_url and wiki_url.startswith("https://"):
            return wiki_url

    except Exception as error:
        print(f"Poster fallback failed for {title}: {error}")

    return None


def get_movie_details(movie):
    if movie is None:
        return {}

    release_date = (
        clean_value(movie.get("release_date"))
        or clean_value(movie.get("first_air_date"))
    )

    return {
        "title": movie.get("title", "Unknown"),
        "original_title": movie.get("original_title", ""),
        "media_type": movie.get("media_type", "movie"),
        "overview": movie.get("overview", ""),
        "release_date": release_date,
        "genres": movie.get("genres", movie.get("genre_ids", "")),
        "rating": movie.get("vote_average", ""),
        "original_language": movie.get("original_language", ""),
        "origin_country": movie.get("origin_country", ""),
    }


@lru_cache(maxsize=256)
def search_youtube_trailer(title, year="", media_type="movie"):
    try:
        api_key = st.secrets.get("YOUTUBE_API_KEY", "")
    except Exception:
        api_key = ""

    if not api_key or not title:
        return None

    media_label = (
        "TV series official trailer"
        if media_type == "tv"
        else "movie official trailer"
    )

    query = f"{title} {year} {media_label}".strip()

    try:
        response = requests.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "part": "snippet",
                "q": query,
                "type": "video",
                "videoEmbeddable": "true",
                "maxResults": 5,
                "regionCode": "IN",
                "key": api_key,
            },
            timeout=15,
        )

        response.raise_for_status()

        results = response.json().get("items", [])

        for item in results:
            video_id = item.get("id", {}).get("videoId")

            if video_id:
                return (
                    f"https://www.youtube.com/watch?v={video_id}"
                )

    except Exception as error:
        print(f"YouTube trailer search failed: {error}")

    return None


def get_trailer_url(movie):
    if movie is None:
        return None

    title = clean_value(movie.get("title"))

    release = (
        clean_value(movie.get("release_date"))
        or clean_value(movie.get("first_air_date"))
    )

    year = release[:4] if len(release) >= 4 else ""

    media_type = (
        clean_value(movie.get("media_type")).lower()
        or "movie"
    )

    if media_type not in {"movie", "tv"}:
        media_type = "movie"

    return search_youtube_trailer(
        title,
        year,
        media_type,
    )
