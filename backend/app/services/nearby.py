"""Read-only enrichment of an existing itinerary, independent of the LLM."""

import re
from threading import Lock
from time import monotonic, sleep

import requests

from ..config import get_settings

_lock = Lock()
_next = 0.0
_cache = {}


def search(lng, lat, *, radius=2000, sortrule="distance", **filters):
    global _next
    key = get_settings().amap_api_key.strip()
    if not key:
        return [], "未配置高德 Web 服务 Key"
    if not (70 <= lng <= 140 and 0 < lat <= 56):
        return [], "请检查景点坐标"
    params = dict(
        location=f"{lng:.6f},{lat:.6f}",
        radius=radius,
        offset=15,
        extensions="all",
        sortrule=sortrule,
        **filters,
    )
    cache_key = (hash(key), tuple(params.items()))
    with _lock:
        expires, rows = _cache.get(cache_key, (0, []))
        if expires > monotonic():
            return rows, ""
        sleep(max(0, _next - monotonic()))
        _next = monotonic() + 0.36
    try:
        response = requests.get(
            "https://restapi.amap.com/v3/place/around",
            params=dict(params, key=key),
            timeout=(3, 5),
            allow_redirects=False,
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("status") != "1":
            code = str(payload.get("infocode", ""))
            if code == "10009":
                return [], "高德 10009 · 请将 backend/.env 中的 AMAP_API_KEY 换成 Web 服务类型并重启"
            if code in {"10001", "10005", "10007", "10012"}:
                return [], "请检查高德 Web 服务 Key 和权限"
            if code in {"10003", "10004", "10021", "10044"}:
                return [], "高德调用额度或频率受限"
            return [], "高德检索失败" + (
                f"（{code}）" if re.fullmatch(r"[0-9]{5}", code) else ""
            )
        rows = [r for r in payload["pois"] if isinstance(r, dict)]
    except (requests.RequestException, ValueError, AttributeError, KeyError, TypeError):
        return [], "暂时无法获取高德数据"
    with _lock:
        if len(_cache) >= 128:
            _cache.pop(next(iter(_cache)))
        _cache[cache_key] = (monotonic() + 600, rows)
    return rows, ""


def clean(value):
    return value.strip() if isinstance(value, str) else ""


def candidates(lng, lat, kind, keyword=""):
    category = {"hotel": "100100", "breakfast": "050000", "snack": "050000"}.get(
        kind, "050100"
    )
    query = {"breakfast": "早餐", "snack": "小吃", "hotel": ""}.get(kind, keyword)
    if not re.fullmatch(r"[\u4e00-\u9fff]{2,8}", query):
        query = ""

    def collect(rows):
        result = []
        for row in rows:
            name = clean(row.get("name"))
            location = clean(row.get("location"))
            distance = str(row.get("distance"))
            if not name or not re.fullmatch(
                r"\d{2,3}(?:\.\d+)?,\d{1,2}(?:\.\d+)?", location
            ):
                continue
            if any(item["name"] == name for item in result):
                continue
            ext = row.get("biz_ext")
            rating = str(ext.get("rating")) if isinstance(ext, dict) else ""
            result.append(
                {
                    "name": name,
                    "location": location,
                    "address": clean(row.get("adname")) + clean(row.get("address")),
                    "distance": int(distance)
                    if re.fullmatch(r"[0-9]{1,5}", distance)
                    else None,
                    "rating": rating
                    if re.fullmatch(r"[1-4](?:\.\d+)?|5(?:\.0+)?", rating)
                    else None,
                }
            )
            if len(result) == 2:
                break
        return result

    rows, error = search(
        lng, lat, types=category, **({"keywords": query} if query else {})
    )
    data = collect(rows)
    if not data and not error and query:
        query = ""
        rows, error = search(lng, lat, types=category)
        data = collect(rows)
    return {
        "data": data,
        "keyword": query,
        "message": error or ("" if data else "2 公里内暂无可定位的候选"),
    }


def landmark(lng, lat, name):
    rows, error = search(lng, lat, keywords=name, radius=3000, sortrule="weight")
    for row in rows:
        title = clean(row.get("name"))
        if title not in {
            name,
            name + "风景区",
            name + "景区",
            name + "公园",
            name + "风景名胜区",
        }:
            continue
        for pic in row.get("photos") or []:
            url = clean(pic.get("url")) if isinstance(pic, dict) else ""
            if re.fullmatch(
                r"https://[a-zA-Z0-9.-]+\.(?:amap|autonavi)\.com/[^\s]+", url
            ):
                return {"url": url, "id": url, "source": "高德地图"}, ""
    return None, error
