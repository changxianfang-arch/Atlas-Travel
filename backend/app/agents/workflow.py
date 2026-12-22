"""Decouple retrieval, model generation and deterministic checks."""

import asyncio
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from time import perf_counter

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from ..models.schemas import Budget, TripPlan
from ..services.forecast import forecast, amap_days
from ..services import guides

ROLES = {"spots": "景点", "weather": "天气", "hotels": "住宿"}
LABELS = {**ROLES, "mcp": "高德 MCP", "plan": "行程规划", "verify": "日期与费用核验", "guides": "本地攻略"}


def dates(req):
    start = date.fromisoformat(req.start_date)
    return [(start + timedelta(days=i)).isoformat() for i in range(req.travel_days)]


def weather_rows(rows, req):
    valid = amap_days(rows, dates(req))
    return [valid[d] for d in sorted(valid)]


def checked_plan(raw, req, forecasts):
    text = raw.strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("需要 JSON 对象")
    data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("需要 JSON 对象")
    data["weather_info"] = [w.model_dump(exclude_none=True) for w in forecasts]
    data["budget"] = {"total_transportation": data["budget"]["total_transportation"]}
    data["budget_limit"] = req.budget_limit
    data["trace"] = []
    data.pop("guides", None)
    data.pop("day_guides", None)
    plan = TripPlan.model_validate(data)
    if (plan.city, plan.start_date, plan.end_date) != (
        req.city,
        req.start_date,
        req.end_date,
    ):
        raise ValueError("城市或起止日期不一致")
    if [d.date for d in plan.days] != dates(req):
        raise ValueError("日程缺失、重复或乱序")
    tickets = meals = hotels = 0
    for i, day in enumerate(plan.days):
        day.day_index = i
        if not day.attractions or not {"breakfast", "lunch", "dinner"} <= {
            m.type for m in day.meals
        }:
            raise ValueError("每日需要景点和三餐")
        costs = [(a, "ticket_price") for a in day.attractions] + [
            (m, "estimated_cost") for m in day.meals
        ]
        if day.hotel and i < len(plan.days) - 1:
            costs.append((day.hotel, "estimated_cost"))
        if any(field not in item.model_fields_set for item, field in costs):
            raise ValueError("缺少费用明细")
        for a in day.attractions:
            if not a.name.strip() or not 0 < a.visit_duration <= 1440:
                raise ValueError("景点名称或时间无效")
            if not (
                -180 <= a.location.longitude <= 180 and -90 <= a.location.latitude <= 90
            ):
                raise ValueError("坐标越界")
            tickets += a.ticket_price
        meals += sum(m.estimated_cost for m in day.meals)
        if i == len(plan.days) - 1:
            day.hotel = None
            day.accommodation = "返程日 · 不计住宿"
        elif day.hotel:
            hotels += day.hotel.estimated_cost
        else:
            raise ValueError("非返程日缺少住宿安排")
    transit = plan.budget.total_transportation
    plan.budget = Budget(
        total_attractions=tickets,
        total_hotels=hotels,
        total_meals=meals,
        total_transportation=transit,
        total=tickets + hotels + meals + transit,
    )
    return plan


def decode_result(result, field):
    if result.isError:
        return []
    obj = getattr(result, "structuredContent", None)
    if not obj:
        obj = json.loads(result.content[0].text)
    if "result" in obj and isinstance(obj["result"], dict):
        obj = obj["result"]
    rows = obj.get(field, [])
    return (
        [r for r in rows if isinstance(r, dict)][:15] if isinstance(rows, list) else []
    )


def attraction_query(req):
    note = req.free_text_input or ""
    if any(word in note for word in ("本地人", "小众", "冷门", "游客一般不知道")):
        return "街心公园|文化街区|农贸市场"
    categories = {
        "自然风光": "风景区",
        "历史文化": "博物馆",
        "艺术": "美术馆",
        "休闲": "公园",
        "购物": "商业街",
    }
    return next((categories[k] for k in req.preferences if k in categories), "旅游景点")


async def collect(req, emit):
    """One short-lived stdio server per plan. Only two read tools are allowed."""
    config = StdioServerParameters(
        command=sys.executable,
        args=["-m", "amap_mcp_server"],
        env={"AMAP_MAPS_API_KEY": os.environ["AMAP_API_KEY"], "PYTHONUTF8": "1"},
    )
    evidence = {k: [] for k in ROLES}
    tasks = {
        "spots": (
            "maps_text_search",
            {"keywords": attraction_query(req), "citylimit": "true"},
        ),
        "weather": ("maps_weather", {}),
        "hotels": (
            "maps_text_search",
            {"keywords": req.accommodation, "citylimit": "true"},
        ),
    }
    try:
        async with asyncio.timeout(32), stdio_client(config) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()

                async def fetch(role, tool, params):
                    try:
                        response = await asyncio.wait_for(
                            session.call_tool(tool, {"city": req.city, **params}), 18
                        )
                        rows = decode_result(
                            response, "forecasts" if role == "weather" else "pois"
                        )
                        if role != "weather":
                            rows = [
                                dict(name=r["name"], address=r.get("address") or "")
                                for r in rows
                                if r.get("name")
                            ]
                        evidence[role] = rows
                    except Exception:
                        pass  # Never surface exceptions containing provider URLs or keys.
                    emit(
                        "mcp",
                        f"{ROLES[role]} · {tool} · {len(evidence[role])} 条",
                        "ok" if evidence[role] else "partial",
                    )

                await asyncio.gather(*(fetch(k, *v) for k, v in tasks.items()))
    except Exception:
        emit("mcp", "连接中断，仅保留已收到的数据", "partial")
    return evidence


def fetch_sources(req, report):
    evidence = asyncio.run(collect(req, report))
    report("weather", "按出行日期匹配预报，缺失日期尝试补查", "running")
    evidence["forecast"] = forecast(req.city, dates(req), evidence["weather"])
    return evidence


def run(req, agents, emit, retrieve=fetch_sources, *, repair=True):
    started = perf_counter()
    trace = []

    def report(stage, detail, state="ok"):
        event = dict(
            stage=stage,
            label=LABELS[stage],
            detail=detail,
            state=state,
            ms=round((perf_counter() - started) * 1000),
        )
        trace.append(event)
        emit(event)

    report("mcp", "连接高德，查询景点、预报及住宿", "running")
    evidence = retrieve(req, report)
    return compose(req, agents, evidence, report, trace, repair=repair)


def compose(req, agents, evidence, report, trace, *, repair=True):
    live = evidence.get("forecast")
    forecasts = live["weather_info"] if live else weather_rows(evidence["weather"], req)
    if live and any(w.source == "open-meteo" for w in forecasts):
        report(
            "weather",
            "Open-Meteo 已补充 "
            + str(sum(w.source == "open-meteo" for w in forecasts))
            + " 天预报",
        )
    report(
        "weather",
        f"预报覆盖 {len(forecasts)}/{req.travel_days} 天，缺失日期不推测",
        "ok" if len(forecasts) == req.travel_days else "partial",
    )
    source = {
        **evidence,
        "weather": [w.model_dump(exclude_none=True) for w in forecasts],
    }
    hits = guides.search(req.city, " ".join(req.preferences or []),
                         priority=req.free_text_input or "")
    report("guides", f"检索到 {len(hits)} 条本地攻略" if hits else "未匹配本地攻略，继续常规规划")
    references = guides.context(hits, dates(req))
    context = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        pending = {}
        for key in ROLES:
            if not source[key]:
                context[key] = "无数据，禁止编造实时信息。"
                report(key, "无可用来源，跳过专家分析", "partial")
                continue
            prompt = json.dumps(
                dict(
                    city=req.city,
                    preferences=req.preferences,
                    special_requests=req.free_text_input,
                    evidence=source[key],
                    **(references if key == "spots" else {}),
                ),
                ensure_ascii=False,
            )
            pending[pool.submit(agents[key].run, prompt)] = key
        for job in as_completed(pending):
            key = pending[job]
            try:
                context[key] = job.result().strip()[:1200]
                if not context[key]:
                    raise ValueError()
                report(key, "专家分析完成")
            except Exception:
                context[key] = json.dumps(source[key][:5], ensure_ascii=False)
                report(key, "分析失败，改用原始检索记录", "partial")
    prompt = json.dumps(
        {
            "request": req.model_dump(),
            "dates": dates(req),
            "expert_notes": context,
            "forecasts": source["weather"],
            **references,
        },
        ensure_ascii=False,
    )
    for attempt in range(2):
        report(
            "plan",
            "整合行程" if not attempt else "首次输出未通过校验，重新生成",
            "running",
        )
        raw = agents["plan"].run(prompt, progress=report)
        try:
            report("verify", "检查每日安排与费用明细", "running")
            plan = checked_plan(raw, req, forecasts)
            break
        except (ValueError, TypeError, KeyError, AttributeError):
            if attempt or not repair:
                raise ValueError("模型未能提供完整行程") from None
            prompt += "\n请完全重写。严格匹配城市、起止日期和每日日期，每天包含景点和三餐，非末日提供酒店，费用为非负整数。"
    report(
        "verify",
        f"{len(plan.days)} 天 · {len(plan.days) - 1} 晚 · 估算 ¥{plan.budget.total}",
    )
    plan.weather_meta = (
        {k: v for k, v in live.items() if k != "weather_info"} if live else None
    )
    plan.guides = hits
    plan.trace = trace.copy()
    return plan
