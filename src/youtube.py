
import json
import urllib.parse
import urllib.request
from pathlib import Path

import streamlit as st


YOUTUBE_API_URL = "https://www.googleapis.com/youtube/v3"

APPROVED_FILE = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "approved_youtube_videos.json"
)


def load_approved_video_ids():
    if not APPROVED_FILE.exists():
        return set()

    with open(APPROVED_FILE, "r", encoding="utf-8") as file:
        return set(json.load(file))


def search_youtube_movies(movie_title, max_results=10):
    api_key = st.secrets.get("YOUTUBE_API_KEY")

    if not api_key:
        raise ValueError("YouTube API key is missing.")

    approved_video_ids = load_approved_video_ids()

    if not approved_video_ids:
        return []

    params = {
        "part": "snippet",
        "q": f"{movie_title} full movie",
        "type": "video",
        "videoEmbeddable": "true",
        "videoDuration": "long",
        "maxResults": max_results,
        "key": api_key,
    }

    url = f"{YOUTUBE_API_URL}/search?{urllib.parse.urlencode(params)}"

    request = urllib.request.Request(
        url,
        headers={"Accept": "application/json"},
    )

    with urllib.request.urlopen(request, timeout=15) as response:
        data = json.loads(response.read().decode("utf-8"))

    results = []

    for item in data.get("items", []):
        video_id = item["id"]["videoId"]

        if video_id not in approved_video_ids:
            continue

        snippet = item["snippet"]

        results.append({
            "video_id": video_id,
            "title": snippet["title"],
            "channel": snippet["channelTitle"],
            "channel_id": snippet["channelId"],
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "embed_url": f"https://www.youtube.com/embed/{video_id}",
        })

    return results


def find_youtube_candidates(movie_title, max_results=10):
    api_key = st.secrets.get("YOUTUBE_API_KEY")

    if not api_key:
        raise ValueError("YouTube API key is missing.")

    params = {
        "part": "snippet",
        "q": f"{movie_title} full movie official",
        "type": "video",
        "videoEmbeddable": "true",
        "videoDuration": "long",
        "maxResults": max_results,
        "key": api_key,
    }

    url = f"{YOUTUBE_API_URL}/search?{urllib.parse.urlencode(params)}"

    request = urllib.request.Request(
        url,
        headers={"Accept": "application/json"},
    )

    with urllib.request.urlopen(request, timeout=15) as response:
        data = json.loads(response.read().decode("utf-8"))

    candidates = []

    for item in data.get("items", []):
        video_id = item["id"]["videoId"]
        snippet = item["snippet"]

        candidates.append({
            "video_id": video_id,
            "title": snippet["title"],
            "channel": snippet["channelTitle"],
            "channel_id": snippet["channelId"],
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "embed_url": f"https://www.youtube.com/embed/{video_id}",
        })

    return candidates
