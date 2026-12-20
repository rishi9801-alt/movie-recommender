
import sys
import pickle
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components
from streamlit_searchbox import st_searchbox
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.recommend_v2 import recommend
from src.model_v2 import MODEL_PATH
from src.model import MODEL_PATH as MOOD_MODEL_PATH
from src.recommend import recommend_by_mood
from src.tmdb import get_poster_path, get_movie_details, get_trailer_url

st.set_page_config(
    page_title="CineMatch | Movie Recommender",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="collapsed",
)


st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

.stApp {
    background: #090d18;
    color: #f5f5f5;
}

.block-container {
    max-width: 1400px;
    padding-top: 2rem;
    padding-bottom: 4rem;
}

.hero {
    padding: 38px 35px;
    border-radius: 20px;
    background: linear-gradient(110deg, #171e35, #101729 65%, #25152e);
    border: 1px solid #29334d;
    margin-bottom: 30px;
}

.brand {
    color: #ff4568;
    font-size: 15px;
    font-weight: 800;
    letter-spacing: 3px;
}

.hero h1 {
    font-size: clamp(34px, 5vw, 54px);
    font-weight: 800;
    margin: 12px 0;
    color: white;
}

.hero p {
    color: #b6bfd3;
    font-size: 16px;
}

.section-title {
    font-size: 25px;
    font-weight: 750;
    margin: 28px 0 18px;
    color: #ffffff;
}

.movie-title {
    font-size: 16px;
    font-weight: 700;
    color: white;
    min-height: 42px;
    margin-top: 10px;
}

.movie-score {
    color: #ff6680;
    font-size: 13px;
    font-weight: 600;
    margin-bottom: 8px;
}

div[data-testid="stImage"] img {
    border-radius: 12px;
}

.stButton button {
    width: 100%;
    border-radius: 9px;
    border: 1px solid #39445f;
    background: #182139;
    color: white;
    font-weight: 600;
    transition: 0.2s ease;
}

.stButton button:hover {
    background: #ff4568;
    border-color: #ff4568;
    color: white;
}

.stTextInput input {
    background: #141c2e;
    color: white;
    border: 1px solid #35415d;
    border-radius: 10px;
}

div[data-testid="stAlert"] {
    border-radius: 10px;
}

.footer {
    color: #77839b;
    text-align: center;
    font-size: 12px;
    padding-top: 45px;
}


.mood-heading {
    font-size: 30px;
    font-weight: 850;
    text-align: center;
    margin: 42px 0 8px;
    color: #ffffff;
    letter-spacing: -0.8px;
}

.mood-subheading {
    text-align: center;
    color: #aeb9d0;
    margin-bottom: 30px;
    font-size: 14px;
}

.mood-card {
    position: relative;
    height: 225px;
    overflow: hidden;
    border-radius: 18px;
    border: 1px solid rgba(255,255,255,0.14);
    background-size: cover;
    background-position: center;
    display: flex;
    flex-direction: column;
    justify-content: flex-end;
    padding: 20px;
    margin-bottom: 10px;
    isolation: isolate;
    box-shadow: 0 8px 24px rgba(0,0,0,0.28);
    transition: transform 0.3s ease, border-color 0.3s ease,
                box-shadow 0.3s ease;
}

.mood-card::before {
    content: "";
    position: absolute;
    inset: 0;
    z-index: -1;
    background: linear-gradient(
        180deg,
        rgba(5,8,18,0.02) 0%,
        rgba(5,8,18,0.15) 35%,
        rgba(5,8,18,0.92) 100%
    );
}

.mood-card:hover {
    transform: translateY(-6px);
    border-color: rgba(190,150,255,0.8);
    box-shadow: 0 16px 35px rgba(0,0,0,0.45);
}

.mood-emoji {
    font-size: 22px;
    margin-bottom: 8px;
}

.mood-name {
    color: #ffffff;
    font-size: 23px;
    font-weight: 850;
    line-height: 1.2;
    text-shadow: 0 2px 8px rgba(0,0,0,0.6);
}

.mood-tagline {
    color: rgba(255,255,255,0.83);
    font-size: 13px;
    margin-top: 7px;
    line-height: 1.4;
}

div[data-testid="stVerticalBlock"] .mood-card {
    cursor: default;
}

</style>
""", unsafe_allow_html=True)


@st.cache_resource
def load_bundle():
    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            "Trained model not found. Run: python -m src.model"
        )
    with open(MODEL_PATH, "rb") as file:
        return pickle.load(file)


@st.cache_resource
def load_mood_bundle():
    with open(MOOD_MODEL_PATH, "rb") as file:
        return pickle.load(file)
    
try:
    bundle = load_bundle()
    movies = bundle["movies"]
except Exception as error:
    st.error(f"Could not load CineMatch model: {error}")
    st.stop()


if "selected_movie" not in st.session_state:
    st.session_state.selected_movie = None

if "recommendations" not in st.session_state:
    st.session_state.recommendations = None

if "scroll_to_top" not in st.session_state:
    st.session_state.scroll_to_top = False


st.markdown("""
<div class="hero">
    <div class="brand">CINEMATCH</div>
    <h1>Find your next favourite movie.</h1>
    <p>Discover movies you'll love through intelligent content-based recommendations.</p>
</div>
""", unsafe_allow_html=True)


from difflib import get_close_matches

st.markdown(
    '<div class="mood-heading">🎬 What Are You In The Mood For?</div>'
    '<div class="mood-subheading">'
    'Choose your vibe. Let CineMatch find your next favourite movie.'
    '</div>',
    unsafe_allow_html=True,
)

moods = [
    {
        "key": "feel_good",
        "name": "Feel-good",
        "emoji": "☀️",
        "tagline": "Happy vibes. Great movies.",
        "image": "https://images.unsplash.com/photo-1511632765486-a01980e01a18?w=1200",
    },
    {
        "key": "mind_bending",
        "name": "Mind-bending",
        "emoji": "🌀",
        "tagline": "Challenge your imagination.",
        "image": "https://images.unsplash.com/photo-1653602222376-7f068001ef37?q=80&w=722&auto=format&fit=crop&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
    },
    {
        "key": "dark_intense",
        "name": "Dark and intense",
        "emoji": "🌑",
        "tagline": "Enter the darker side.",
        "image": "https://images.unsplash.com/photo-1782020934325-cfe4cea4fd9c?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
    },
    {
        "key": "action_packed",
        "name": "Action-packed",
        "emoji": "⚡",
        "tagline": "High octane. Non-stop.",
        "image": "https://images.unsplash.com/photo-1760954185931-40d5b65fbb86?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
    },
    {
        "key": "romantic",
        "name": "Romantic",
        "emoji": "❤️",
        "tagline": "Love is in the air.",
        "image": "https://images.unsplash.com/reserve/165aTVpzTXGMXu1azUdy_IMG_8468.JPG?q=80&w=1174&auto=format&fit=crop&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
    },
    {
        "key": "inspirational",
        "name": "Inspirational",
        "emoji": "🏔️",
        "tagline": "Dream bigger. Rise higher.",
        "image": "https://images.unsplash.com/photo-1605514449459-5a9cfa0b9955?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
    },
]

if "selected_mood" not in st.session_state:
    st.session_state.selected_mood = None

for row_start in range(0, len(moods), 3):
    columns = st.columns(3, gap="medium")

    for column, mood in zip(columns, moods[row_start:row_start + 3]):
        with column:
            st.markdown(
                f"""
                <div class="mood-card"
                    style="background-image: url('{mood['image']}');">
                    <div class="mood-emoji">{mood['emoji']}</div>
                    <div class="mood-name">{mood['name']}</div>
                    <div class="mood-tagline">{mood['tagline']}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            if st.button(
                f"Explore {mood['name']} →",
                key=f"mood_button_{mood['key']}",
                use_container_width=True,
            ):
                st.success(f"Button clicked: {mood['name']}")

                try:
                    st.session_state.selected_mood = mood["name"]
                    st.session_state.selected_movie = None
                    st.session_state.recommendations = recommend_by_mood(
                        mood["name"],
                        load_mood_bundle(),
                        n_recommendations=8,
                    )   
                    st.rerun()

                except Exception as error:
                    st.error(f"Mood recommendation error: {error}")


st.markdown(
    '<div class="section-title">🎬 Discover Movies</div>',
    unsafe_allow_html=True,
)

movie_titles = sorted(
    movies["title"].dropna().astype(str).unique().tolist()
)


def search_movie_titles(searchterm: str):
    if not searchterm:
        return []

    query = searchterm.strip().lower()

    starts_with = [
        title for title in movie_titles
        if title.lower().startswith(query)
    ]

    contains = [
        title for title in movie_titles
        if query in title.lower()
        and title not in starts_with
    ]

    suggestions = starts_with + contains

    if not suggestions:
        suggestions = get_close_matches(
            searchterm,
            movie_titles,
            n=10,
            cutoff=0.4,
        )

    return suggestions[:20]


def submit_movie_search(value):
    st.session_state["movie_search_submit"] = value


search_col, button_col = st.columns([5, 1])

with search_col:
    selected_title = st_searchbox(
        search_function=search_movie_titles,
        placeholder="Search for a movie...",
        label=None,
        key="movie_search_box",
        default_use_searchterm=True,
        submit_function=submit_movie_search,
        clear_on_submit=False,
        edit_after_submit="option",
    )

with button_col:
    find_movie = st.button(
        "Find Movies",
        type="primary",
        use_container_width=True,
    )


search_request = st.session_state.pop(
    "movie_search_submit",
    None,
)

if find_movie:
    search_request = selected_title

if search_request:
    try:
        matched_titles = get_close_matches(
            str(search_request),
            movie_titles,
            n=1,
            cutoff=0.5,
        )

        if not matched_titles:
            st.warning("Movie not found. Try another title.")

        else:
            final_title = matched_titles[0]

            st.session_state.selected_movie = final_title
            st.session_state.recommendations = recommend(
                final_title,
                bundle,
                n_recommendations=8,
            )

            st.session_state.scroll_to_top = True
            st.rerun()

    except Exception as error:
        st.error(f"Recommendation error: {error}")
        st.session_state.recommendations = None



if st.session_state.selected_movie:
    selected_rows = movies[
        movies["title"].astype(str)
        == st.session_state.selected_movie
    ]

    if not selected_rows.empty:
        movie = selected_rows.iloc[0].to_dict()
        details = get_movie_details(movie)
        trailer_url = get_trailer_url(movie)

        st.markdown(
            '<div id="selected_movie_section"></div>',
            unsafe_allow_html=True,
        )


    if st.session_state.scroll_to_top:
        components.html(
            """
            <script>
            const doc = window.parent.document;

            function scrollToSelectedMovie() {
                const main = doc.querySelector("main");
                const target = doc.getElementById(
                    "selected_movie_section"
                );

                if (!main || !target) return;

                const destination =
                    main.scrollTop +
                    target.getBoundingClientRect().top -
                    main.getBoundingClientRect().top;

                main.scrollTo({
                    top: destination - 15,
                    behavior: "smooth"
                });
            }

            window.parent.requestAnimationFrame(() => {
                scrollToSelectedMovie();
                window.parent.setTimeout(scrollToSelectedMovie, 500);
                window.parent.setTimeout(scrollToSelectedMovie, 1200);
            });
            </script>
            """,
            height=0,
        )

        st.session_state.scroll_to_top = False

        st.markdown(
            '<div class="section-title">Your Selected Movie</div>',
            unsafe_allow_html=True,
        )

        poster_col, details_col, trailer_col = st.columns(
            [1, 1.8, 2.2],
            gap="large",
        )

        with poster_col:
            poster = get_poster_path(movie)

            if poster:
                st.image(poster, use_container_width=True)
            else:
                st.info("Poster unavailable")

        with details_col:
            st.markdown(f"### {details['title']}")

            release = str(details["release_date"] or "")
            year = release[:4] if release else "Unknown"

            rating = details["rating"]
            try:
                rating = f"{float(rating):.1f}/10"
            except (TypeError, ValueError):
                rating = "Not available"

            st.markdown(f"**Release year:** {year}")
            st.markdown(f"**Rating:** ⭐ {rating}")

            if details["genres"]:
                st.markdown(f"**Genres:** {details['genres']}")

            st.write(
                details["overview"]
                if details["overview"]
                else "No description available."
            )

        with trailer_col:
            st.markdown("### 🎬 Watch Trailer")

            if trailer_url:
                st.video(trailer_url)
            else:
                st.info("Trailer unavailable for this movie.")

if st.session_state.recommendations is not None:
    recs = st.session_state.recommendations

    recommendation_heading = (
    f"✨ Movies for your {st.session_state.selected_mood} mood"
    if st.session_state.get("selected_mood")
    else "✨ Recommended For You"
)

    st.markdown(
        f'<div class="section-title">{recommendation_heading}</div>',
        unsafe_allow_html=True,
    )

    if recs.empty:
        st.info("No recommendations found.")

    else:
        columns = st.columns(4)

        for index, (_, recommendation) in enumerate(recs.iterrows()):
            movie = recommendation.to_dict()

            with columns[index % 4]:
                poster = get_poster_path(movie)

                if poster:
                    st.image(poster, use_container_width=True)
                else:
                    st.markdown(
                        """
                        <div style="
                            height:230px;
                            background:#182139;
                            border-radius:12px;
                            display:flex;
                            align-items:center;
                            justify-content:center;
                            color:#8995ad;">
                            🎬 Poster unavailable
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                st.markdown(
                    f'<div class="movie-title">{movie["title"]}</div>',
                    unsafe_allow_html=True,
                )

                score = movie.get("similarity_score", 0)

                st.markdown(
                    f'<div class="movie-score">Match score: {score * 100:.1f}%</div>',
                    unsafe_allow_html=True,
                )

                release = str(movie.get("release_date", "") or "")
                year = release[:4] if release else "Year unknown"

                st.caption(year)

                if st.button(
                    "Explore Movie",
                    key=f"explore_{index}_{movie['title']}",
                ):
                    st.session_state.selected_movie = movie["title"]

                    try:
                        st.session_state.recommendations = recommend(
                            movie["title"],
                            bundle,
                            n_recommendations=8,
                        )

                        st.session_state.scroll_to_top = True

                    except Exception as error:
                        st.error(str(error))

                    st.rerun()



