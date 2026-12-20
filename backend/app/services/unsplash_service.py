"""Prefer a named placeholder to an unrelated landmark."""

import re
from functools import lru_cache
from urllib.parse import urlsplit

import requests

from ..config import get_settings

ALIASES = {
    "千佛山": "Thousand Buddha Mountain",
    "趵突泉": "Baotu Spring",
    "趵突泉公园": "Baotu Spring",
    "大明湖": "Daming Lake",
    "泰山": "Mount Tai",
    "故宫博物院": "Forbidden City",
    "故宫": "Forbidden City",
    "天坛公园": "Temple of Heaven",
    "景山公园": "Jingshan Park",
    "天安门广场": "Tiananmen Square",
    "北海公园": "Beihai Park",
    "什刹海": "Shichahai",
    "颐和园": "Summer Palace",
    "外滩": "The Bund",
    "东方明珠": "Oriental Pearl Tower",
}


def choose(rows, name, alias):
    for row in rows:
        caption = " ".join(
            str(row.get(k) or "") for k in ("description", "alt_description")
        ).casefold()
        if not any(token and token.casefold() in caption for token in (name, alias)):
            continue
        url = row.get("urls", {}).get("regular", "")
        user = row.get("user", {})
        username = user.get("username", "")
        if (
            urlsplit(url).scheme == "https"
            and urlsplit(url).hostname == "images.unsplash.com"
            and re.fullmatch(r"[A-Za-z0-9_-]+", username)
        ):
            return dict(
                url=url,
                id=row.get("id") or url,
                author=user.get("name") or username,
                profile="https://unsplash.com/@"
                + username
                + "?utm_source=atlas_trip&utm_medium=referral",
            )
    return None


class UnsplashService:
    def match(self, name, city):
        key = get_settings().unsplash_access_key
        if not name or not key:
            return None
        alias = ALIASES.get(name, "")
        try:
            r = requests.get(
                "https://api.unsplash.com/search/photos",
                headers={"Authorization": "Client-ID " + key},
                params={
                    "query": alias or f"{city} {name}",
                    "per_page": 8,
                    "orientation": "landscape",
                },
                timeout=6,
            )
            r.raise_for_status()
            return choose(r.json()["results"], name, alias)
        except (
            requests.RequestException,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ):
            return None


@lru_cache(maxsize=1)
def get_unsplash_service():
    return UnsplashService()
