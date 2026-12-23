
import sqlite3
from pathlib import Path

import streamlit as st

from src.youtube import search_youtube_movies
from src.free_movies import search_archive_candidates

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "watch_providers.db"

COUNTRY_NAMES = {
    "IN": "India",
    "US": "United States",
    "GB": "United Kingdom",
    "CA": "Canada",
    "AU": "Australia",
    "DE": "Germany",
    "FR": "France",
    "JP": "Japan",
    "KR": "South Korea",
    "BR": "Brazil",
    "AE": "United Arab Emirates",
    "PK": "Pakistan",
    "BD": "Bangladesh",
}


def get_movie_providers(title, country_code):
    if not DB_PATH.exists():
        return []

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    try:
        movie = conn.execute(
            """
            SELECT movie_id
            FROM sync_status
            WHERE LOWER(TRIM(title)) = LOWER(TRIM(?))
              AND status = 'success'
            LIMIT 1
            """,
            (title,),
        ).fetchone()

        if not movie:
            return []

        providers = conn.execute(
            """
            SELECT provider_name, logo_path,
                   availability_type, link
            FROM providers
            WHERE movie_id = ?
              AND country_code = ?
            ORDER BY display_priority ASC
            """,
            (movie["movie_id"], country_code),
        ).fetchall()

        return [dict(row) for row in providers]

    finally:
        conn.close()


def get_available_countries(title):
    if not DB_PATH.exists():
        return []

    conn = sqlite3.connect(DB_PATH)

    try:
        movie = conn.execute(
            """
            SELECT movie_id
            FROM sync_status
            WHERE LOWER(TRIM(title)) = LOWER(TRIM(?))
              AND status = 'success'
            LIMIT 1
            """,
            (title,),
        ).fetchone()

        if not movie:
            return []

        rows = conn.execute(
            """
            SELECT DISTINCT country_code
            FROM providers
            WHERE movie_id = ?
            ORDER BY country_code
            """,
            (movie[0],),
        ).fetchall()

        return [row[0] for row in rows]

    finally:
        conn.close()


def render_provider_availability(title):
    st.markdown("### 🌐 Where to Watch")

    countries = get_available_countries(title)

    if not countries:
        st.info("No streaming provider information is available for this movie.")
        return False

    default_index = countries.index("IN") if "IN" in countries else 0

    country = st.selectbox(
        "Select your country",
        countries,
        index=default_index,
        format_func=lambda code: (
            f"{COUNTRY_NAMES.get(code, code)} ({code})"
        ),
        key="watch_country",
    )

    providers = get_movie_providers(title, country)

    if not providers:
        st.info("No streaming availability found in this country.")
        return False

    categories = {
        "flatrate": "📺 Subscription",
        "free": "🆓 Free",
        "ads": "📢 Free with Ads",
        "rent": "🎟️ Rent",
        "buy": "🛒 Buy",
    }

    grouped = {}

    for provider in providers:
        grouped.setdefault(
            provider["availability_type"], []
        ).append(provider)

    for category, heading in categories.items():
        items = grouped.get(category, [])

        if not items:
            continue

        st.markdown(f"#### {heading}")

        for start in range(0, len(items), 3):
            cols = st.columns(3)

            for col, provider in zip(cols, items[start:start + 3]):
                with col:
                    with st.container(border=True):
                        if provider["logo_path"]:
                            logo_url = (
                                "https://image.tmdb.org/t/p/w92"
                                + provider["logo_path"]
                            )
                            st.image(logo_url, width=65)

                        st.markdown(
                            f"**{provider['provider_name']}**"
                        )

        link = next(
            (p["link"] for p in items if p["link"]),
            None,
        )

        if link:
            st.link_button(
                "View " + heading + " Options ↗",
                link,
                use_container_width=True,
            )

    st.caption(
        "Availability data provided by TMDB. "
        "Confirm availability and subscription requirements with each provider."
    )

    return True

def render_watch_page(
    movie,
    video_url=None,
    watch_url=None,
    download_url=None,
    platform=None,
    access_type=None,
):

    title = movie.get("title", "Selected Movie")
    st.success("UPDATED WATCH PAGE LOADED")
    st.markdown("## 🎬 Watch Movie")
    st.markdown(f"### {title}")
    st.divider()

    if video_url:
        st.markdown("### ▶ Watch Inside CineMatch")
        st.video(video_url)

    elif watch_url:
        st.markdown("### 🌐 Streaming Availability")

        if platform:
            st.write(f"**Platform:** {platform}")

        if access_type:
            st.caption(f"Access: {access_type}")

        st.link_button(
            "▶ Watch on Streaming Platform",
            watch_url,
            use_container_width=True,
        )

    else:
        provider_found = render_provider_availability(title)

        st.divider()

        st.markdown("### 🎞️ Free Movies")

        try:
            free_movies = search_archive_candidates(title, limit=10)

            if free_movies:
                st.caption("Results discovered from Internet Archive")

                for movie in free_movies:
                    movie_title = movie.get("title", "Unknown title")
                    identifier = movie.get("identifier")
                    license_url = movie.get("licenseurl")

                    with st.container(border=True):
                        st.markdown(f"**{movie_title}**")

                        if movie.get("year"):
                            st.caption(f"Year: {movie['year']}")

                        if license_url:
                            st.caption(f"Rights information: {license_url}")
                        else:
                            st.warning("Rights information needs verification.")

                        if identifier:
                            st.link_button(
                                "View on Internet Archive ↗",
                                f"https://archive.org/details/{identifier}",
                            )
            else:
                st.info("No matching free movie candidates found.")

        except Exception as error:
            st.error(f"Free movie search failed: {error}")

    if download_url:
        st.divider()
        st.link_button(
            "⬇ Download Movie",
            download_url,
            use_container_width=True,
        )

    st.divider()

    if st.button("← Back to Home", use_container_width=True):
        st.session_state.current_page = "Home"
        st.rerun()
