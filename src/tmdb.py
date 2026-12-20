
"""Local poster lookup with exact-ID, TMDB catalogue, and Wikipedia fallbacks."""

from pathlib import Path
from functools import lru_cache
import re
import requests
import streamlit as st
import pandas as pd

from src.wiki_posters import get_wikipedia_poster

ROOT = Path(__file__).resolve().parents[1]

CATALOGUE_PATH = ROOT / "data" / "tmdb_catalogue.csv"
POSTER_LOOKUP_PATH = ROOT / "data" / "movie_poster_lookup.csv"

IMAGE_BASE_URL = "https://image.tmdb.org/t/p/w500"


def normalize_title(title):
    return re.sub(r"[^a-z0-9]+", "", str(title).lower())


@lru_cache(maxsize=1)
def load_poster_lookup():
    if not POSTER_LOOKUP_PATH.exists():
        return {}

    try:
        data = pd.read_csv(
            POSTER_LOOKUP_PATH,
            dtype={"movie_id": str, "web_url": str}
        )

        data = data.dropna(subset=["movie_id", "web_url"])

        return dict(zip(
            data["movie_id"].astype(str).str.strip(),
            data["web_url"].astype(str).str.strip()
        ))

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

    catalogue["title_key"] = catalogue["title"].fillna("").apply(
        normalize_title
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


def get_poster_path(movie):
    if movie is None:
        return None

    title = str(movie.get("title", "") or "").strip()

    if not title:
        return None

    release = str(movie.get("release_date", "") or "")
    year = release[:4] if len(release) >= 4 else ""

    poster = str(movie.get("poster_path", "") or "").strip()

    if poster.lower() in {"nan", "none"}:
        poster = ""

    if poster:
        if (
            poster.startswith("/")
            and ".." not in poster
            and "\\" not in poster
        ):
            return f"{IMAGE_BASE_URL}{poster}"

        if poster.startswith("https://"):
            return poster

    movie_id = str(movie.get("movie_id", "") or "").strip()

    if movie_id and movie_id.lower() not in {"nan", "none"}:
        poster_lookup = load_poster_lookup()
        exact_url = poster_lookup.get(movie_id)

        if exact_url and exact_url.startswith(
            "https://image.tmdb.org/"
        ):
            return exact_url

    catalogue = load_catalogue()

    if not catalogue.empty:
        title_key = normalize_title(title)
        matches = catalogue[catalogue["title_key"] == title_key]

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
                path = str(valid.iloc[0]["poster_path"]).strip()

                if ".." not in path and "\\" not in path:
                    return f"{IMAGE_BASE_URL}{path}"

    try:
        wiki_url = get_wikipedia_poster(
            title,
            year if year.isdigit() else None
        )

        if wiki_url and wiki_url.startswith("https://"):
            return wiki_url

    except Exception as error:
        print(f"Poster fallback failed for {title}: {error}")

    return None


def get_movie_details(movie):
    if movie is None:
        return {}

    return {
        "title": movie.get("title", "Unknown"),
        "overview": movie.get("overview", ""),
        "release_date": movie.get("release_date", ""),
        "genres": movie.get("genres", ""),
        "rating": movie.get("vote_average", ""),
    }



@lru_cache(maxsize=256)
def search_youtube_trailer(title, year=""):
    api_key = st.secrets.get("YOUTUBE_API_KEY", "")

    if not api_key or not title:
        return None

    query = f"{title} {year} official trailer".strip()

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
                return f"https://www.youtube.com/watch?v={video_id}"

    except Exception as error:
        print(f"YouTube trailer search failed: {error}")

    return None


def get_trailer_url(movie):
    if movie is None:
        return None

    title = str(movie.get("title", "") or "").strip()
    release = str(movie.get("release_date", "") or "")
    year = release[:4] if len(release) >= 4 else ""

    return search_youtube_trailer(title, year)
