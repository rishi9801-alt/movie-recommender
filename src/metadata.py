import ast
import re
import unicodedata


KNOWN_GENRES = [
    "science fiction",
    "tv movie",
    "action",
    "adventure",
    "animation",
    "comedy",
    "crime",
    "documentary",
    "drama",
    "family",
    "fantasy",
    "history",
    "horror",
    "music",
    "mystery",
    "romance",
    "thriller",
    "war",
    "western",
]


def clean_text(value):
    value = unicodedata.normalize("NFKC", str(value))
    return re.sub(r"\s+", " ", value).strip().lower()


def parse_list(value):
    text = str(value).strip()

    if text.startswith("[") and text.endswith("]"):
        try:
            parsed = ast.literal_eval(text)
            if isinstance(parsed, (list, tuple, set)):
                return list(parsed)
        except (ValueError, SyntaxError):
            pass

    return None


def normalize_genres(value):
    if value is None:
        return []

    text = str(value).strip()

    if not text or text.lower() in {"nan", "none", "null"}:
        return []

    parsed = parse_list(text)

    if parsed is not None:
        candidates = parsed
    else:
        text = clean_text(text)
        candidates = []

        for genre in sorted(KNOWN_GENRES, key=len, reverse=True):
            pattern = rf"(?<![a-z]){re.escape(genre)}(?![a-z])"

            if re.search(pattern, text):
                candidates.append(genre)

    return list(dict.fromkeys(
        clean_text(item) for item in candidates if clean_text(item)
    ))


def normalize_keywords(value):
    if value is None:
        return []

    text = str(value).strip()

    if not text or text.lower() in {"nan", "none", "null"}:
        return []

    parsed = parse_list(text)

    if parsed is not None:
        values = parsed
    else:
        # Plain keyword strings have uncertain phrase boundaries.
        # Preserve individual terms rather than inventing phrases.
        values = re.findall(r"[a-z0-9]+", clean_text(text))

    return list(dict.fromkeys(
        clean_text(item) for item in values if clean_text(item)
    ))


def normalize_cast(value):
    if value is None:
        return []

    text = str(value).strip()

    if not text or text.lower() in {"nan", "none", "null", "[]"}:
        return []

    parsed = parse_list(text)

    if parsed is not None:
        values = parsed
    elif "," in text:
        values = text.split(",")
    else:
        # A single actor name is valid cast metadata.
        values = [text]

    return list(
        dict.fromkeys(
            clean_text(item)
            for item in values
            if clean_text(item)
        )
    )


def normalize_directors(value):
    if value is None:
        return []

    text = str(value).strip()

    if not text or text.lower() in {"nan", "none", "null"}:
        return []

    parsed = parse_list(text)

    if parsed is not None:
        values = parsed
    elif "," in text:
        values = text.split(",")
    else:
        values = [text]

    return list(dict.fromkeys(
        clean_text(item) for item in values if clean_text(item)
    ))


def normalize_metadata(value, field="general"):
    normalizers = {
        "genres": normalize_genres,
        "keywords": normalize_keywords,
        "cast": normalize_cast,
        "directors": normalize_directors,
    }

    if field in normalizers:
        return normalizers[field](value)

    if value is None:
        return []

    text = clean_text(value)

    return [text] if text and text not in {"nan", "none", "null"} else []


if __name__ == "__main__":
    tests = [
        ("Action Adventure Science Fiction", "genres"),
        ('["Drama", "Family", "Romance"]', "genres"),
        ('["father daughter relationship", "space travel"]', "keywords"),
        ("Robert Downey Jr., Chris Evans", "cast"),
        ("Matthew McConaughey Jessica Chastain Anne Hathaway", "cast"),
        ("Christopher Nolan", "directors"),
    ]

    for value, field in tests:
        print(field, "->", normalize_metadata(value, field))
