
import os
import streamlit as st

BASE = "https://api.themoviedb.org/3"


def get_token():
    """Read the TMDB Read Access Token from Streamlit secrets or environment."""
    try:
        token = st.secrets.get("TMDB_READ_ACCESS_TOKEN", "")
    except Exception:
        token = ""

    return (
        token
        or os.getenv("TMDB_READ_ACCESS_TOKEN", "")
        or os.getenv("TMDB_API_KEY", "")
    )
