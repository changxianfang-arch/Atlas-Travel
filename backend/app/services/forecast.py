"""City forecasts in China Standard Time. AMap wins per date."""

from datetime import datetime, timedelta, timezone, date
from functools import lru_cache
import requests

from ..config import get_settings
from ..models.schemas import WeatherInfo

CST = timezone(timedelta(hours=8))
WMO = {
    0: "晴",
    1: "大部晴朗",
    2: "局部多云",
    3: "阴",
    45: "雾",
    48: "冻雾",
    51: "小毛毛雨",
    53: "毛毛雨",
    55: "强毛毛雨",
    56: "冻毛毛雨",
    57: "强冻毛毛雨",
    61: "小雨",
    63: "中雨",
    65: "大雨",
    66: "冻雨",
    67: "强冻雨",
    71: "小雪",
    73: "中雪",
    75: "大雪",
    77: "雪粒",
    80: "小阵雨",
    81: "阵雨",
    82: "强阵雨",
    85: "阵雪",
    86: "强阵雪",
    95: "雷暴",
    96: "雷暴伴冰雹",
    99: "强雷暴伴冰雹",
}


def get_json(url, **params):
    res = requests.get(url, params=params, timeout=(3, 6))
    res.raise_for_status()
    return res.json()


def amap(city):
    key = get_settings().amap_api_key
    if not key:
        return []
    data = get_json(
        "https://restapi.amap.com/v3/weather/weatherInfo",
        key=key,
        city=city,
        extensions="all",
    )
    if data.get("status") != "1":
        return []
    return data["forecasts"][0]["casts"]


def amap_days(rows, wanted):
    valid = {}
    for row in rows:
        try:
            if row["date"] not in wanted or not row.get("dayweather"):
                continue
            valid[row["date"]] = WeatherInfo(
                date=row["date"],
                source="amap",
                day_weather=row["dayweather"],
                night_weather=row["nightweather"],
                day_temp=int(row["daytemp"]),
                night_temp=int(row["nighttemp"]),
                wind_direction=row.get("daywind") or "",
                wind_power=row.get("daypower") or "",
            )
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
    return valid


@lru_cache(maxsize=128)
def coordinates(city):
    name = city.strip().removesuffix("市")
    if len(name) < 2:
        raise ValueError("city")
    results = get_json(
        "https://geocoding-api.open-meteo.com/v1/search",
        name=name,
        countryCode="CN",
        language="zh",
        count=10,
    )
    matches = [
        r
        for r in results.get("results", [])
        if r.get("country_code") == "CN"
        and r.get("name", "").removesuffix("市") == name
        and r.get("feature_code", "").startswith("PPL")
    ]
    best = max(matches, key=lambda r: r.get("population") or 0)
    return float(best["latitude"]), float(best["longitude"])


def supplement(city, wanted):
    lat, lon = coordinates(city)
    data = get_json(
        "https://api.open-meteo.com/v1/forecast",
        latitude=lat,
        longitude=lon,
        daily="weather_code,temperature_2m_max,temperature_2m_min",
        forecast_days=16,
        timezone="Asia/Shanghai",
    )["daily"]
    result = {}
    for i, day in enumerate(data["time"]):
        if day not in wanted:
            continue
        try:
            high, low = data["temperature_2m_max"][i], data["temperature_2m_min"][i]
            if not -100 <= low <= high <= 70:
                continue
            result[day] = WeatherInfo(
                date=day,
                source="open-meteo",
                condition=WMO[data["weather_code"][i]],
                high=round(high),
                low=round(low),
            )
        except (ValueError, KeyError, TypeError, IndexError):
            continue
    return result


PROVIDER_ERRORS = (
    requests.RequestException,
    ValueError,
    KeyError,
    TypeError,
    IndexError,
    AttributeError,
    OverflowError,
)


def forecast(city, days, primary=None, now=None):
    now = now or datetime.now(CST)
    wanted = {
        d
        for d in days
        if now.date() <= date.fromisoformat(d) <= now.date() + timedelta(days=15)
    }
    issues = []
    if primary is None and wanted:
        try:
            primary = amap(city)
        except PROVIDER_ERRORS:
            primary = []
    valid = amap_days(primary or [], wanted)
    if wanted and not primary:
        issues.append("高德暂未返回预报")
    missing = wanted - valid.keys()
    if missing:
        try:
            valid.update(supplement(city, missing))
        except PROVIDER_ERRORS:
            issues.append("Open-Meteo 暂时无法补全预报")
    return dict(
        weather_info=[valid[d] for d in days if d in valid],
        issues=issues,
        checked_at=now.isoformat(timespec="seconds"),
        outside=[d for d in days if d not in wanted],
    )
