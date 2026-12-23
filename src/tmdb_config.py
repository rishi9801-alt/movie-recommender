
import os
import json
import subprocess
from pathlib import Path

import streamlit as st
import requests

BASE = "https://api.themoviedb.org/3"
HOST = "api.themoviedb.org"

FALLBACK_IPS = [
    "3.175.86.103",
    "3.175.86.37",
    "3.175.86.67",
    "3.175.86.50",
]


def get_token():
    try:
        token = st.secrets.get("TMDB_READ_ACCESS_TOKEN", "")
    except Exception:
        token = ""

    return (
        token
        or os.getenv("TMDB_READ_ACCESS_TOKEN", "")
        or os.getenv("TMDB_API_KEY", "")
    )


def tmdb_get(endpoint, params=None, timeout=15):
    token = get_token()

    if not token:
        raise RuntimeError("TMDB Read Access Token is missing.")

    url = f"{BASE}/{endpoint.lstrip('/')}"

    headers = {
        "Authorization": f"Bearer {token}",
        "accept": "application/json",
    }

    # Normal HTTPS connection.
    try:
        response = requests.get(
            url,
            headers=headers,
            params=params,
            timeout=8,
        )
        response.raise_for_status()
        return response.json()

    except requests.RequestException:
        pass

    # Secure fallback: pass the token through curl's stdin config,
    # rather than exposing it in command-line arguments.
    curl_config = (
        'header = "Authorization: Bearer '
        + token.replace("\\", "\\\\").replace('"', '\\"')
        + '"\n'
        'header = "accept: application/json"\n'
    )

    for ip in FALLBACK_IPS:
        command = [
            "curl.exe",
            "-sS",
            "--config", "-",
            "--connect-timeout", str(timeout),
            "--max-time", str(timeout),
            "--resolve", f"{HOST}:443:{ip}",
            "-G",
            url,
        ]

        for key, value in (params or {}).items():
            command.extend(["--data-urlencode", f"{key}={value}"])

        try:
            result = subprocess.run(
                command,
                input=curl_config,
                capture_output=True,
                text=True,
                timeout=timeout + 5,
            )

            if result.returncode == 0:
                data = json.loads(result.stdout)

                if "status_code" in data:
                    raise RuntimeError(
                        f"TMDB API error: {data.get('status_message')}"
                    )

                return data

        except (subprocess.SubprocessError, json.JSONDecodeError):
            continue

    raise ConnectionError(
        "TMDB is unreachable through normal and alternate IPv4 routes."
    )
