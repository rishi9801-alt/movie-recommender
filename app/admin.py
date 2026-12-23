
import json
import time
from pathlib import Path

import streamlit as st

from src.youtube import find_youtube_candidates


ROOT = Path(__file__).resolve().parents[1]
APPROVED_FILE = ROOT / "data" / "approved_youtube_videos.json"

MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_SECONDS = 300


def load_approved_videos():
    if not APPROVED_FILE.exists():
        return []

    with open(APPROVED_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def save_approved_video(video_id):
    approved = load_approved_videos()

    if video_id not in approved:
        approved.append(video_id)

    APPROVED_FILE.parent.mkdir(parents=True, exist_ok=True)

    with open(APPROVED_FILE, "w", encoding="utf-8") as file:
        json.dump(approved, file, indent=4)


def render_admin_page():

    st.title("🎬 CineMatch Admin Dashboard")
    st.caption("YouTube movie source verification")

    admin_password = st.secrets.get("ADMIN_PASSWORD", "")

    if not admin_password:
        st.error("ADMIN_PASSWORD is missing from secrets.toml.")
        return

    if not st.session_state.get("admin_logged_in", False):
        attempts = st.session_state.get("admin_login_attempts", 0)
        locked_until = st.session_state.get("admin_locked_until", 0)
        remaining = locked_until - time.time()

        if remaining > 0:
            st.error(
                f"Too many failed attempts. Try again in "
                f"{int(remaining) + 1} seconds."
            )
            return

        if locked_until:
            st.session_state.admin_locked_until = 0
            st.session_state.admin_login_attempts = 0

        password = st.text_input("Admin Password", type="password")

        if st.button("Login"):
            if password == admin_password:
                st.session_state.admin_logged_in = True
                st.session_state.admin_login_attempts = 0
                st.rerun()
            else:
                attempts += 1
                st.session_state.admin_login_attempts = attempts

                if attempts >= MAX_LOGIN_ATTEMPTS:
                    st.session_state.admin_locked_until = (
                        time.time() + LOCKOUT_SECONDS
                    )
                    st.session_state.admin_login_attempts = 0
                    st.error("Too many failed attempts. Login locked for 5 minutes.")
                else:
                    st.error(
                        f"Incorrect password. "
                        f"{MAX_LOGIN_ATTEMPTS - attempts} attempts remaining."
                    )

        return

    if st.button("Logout"):
        st.session_state.admin_logged_in = False
        st.rerun()

    st.divider()

    movie_title = st.text_input(
        "Search movie",
        placeholder="Enter movie title..."
    )

    if st.button("Find YouTube Videos"):

        if movie_title.strip():
            try:
                st.session_state.youtube_candidates = (
                    find_youtube_candidates(movie_title.strip())
                )
            except Exception as error:
                st.error(f"Search failed: {error}")

    candidates = st.session_state.get("youtube_candidates", [])

    st.subheader("Candidate Videos")

    if candidates:
        approved = load_approved_videos()

        for index, video in enumerate(candidates):

            st.markdown(f"### {video['title']}")
            st.write(f"Channel: {video['channel']}")
            st.write(f"Video ID: `{video['video_id']}`")
            st.link_button("Open on YouTube", video["url"])

            if video["video_id"] in approved:
                st.success("Already approved")

            else:

                verified = st.checkbox(
                    "I verified the rights holder and distribution permission.",
                    key=f"verify_{index}"
                )

                if st.button(
                    "Approve Video",
                    key=f"approve_{index}",
                    disabled=not verified
                ):
                    save_approved_video(video["video_id"])
                    st.success("Video approved successfully.")
                    st.rerun()
            st.divider()

    else:
        st.info("Search for a movie to review candidate videos.")
