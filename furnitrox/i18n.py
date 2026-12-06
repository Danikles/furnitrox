"""The few strings the Python side puts into the viewer (the page itself has its own table in app.js)."""

from __future__ import annotations

STRINGS = {
    "en": {"overview": "Top view", "walk": "Walk"},
    "sk": {"overview": "Pohľad zhora", "walk": "Chôdza"},
}


def t(lang: str, key: str) -> str:
    return STRINGS.get(lang, STRINGS["en"]).get(key, STRINGS["en"][key])
