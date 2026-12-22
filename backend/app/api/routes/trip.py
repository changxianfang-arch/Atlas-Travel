"""Blocking JSON and streaming NDJSON transports share the same planner."""

import json
import math
import os
from datetime import date, timedelta
from itertools import permutations
from queue import Queue
from threading import Thread
from typing import Annotated

from pydantic import BaseModel, Field
from ...services.forecast import forecast
from ...services import guides
from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import StreamingResponse

from ...agents.trip_planner_agent import get_trip_planner_agent
from ...agents.revise import Revision, revise, validate_scope
from ...services.planner_stream import PlanningFailure
from ...models.schemas import Location, TripPlanResponse, TripRequest

router = APIRouter(prefix="/trip", tags=["旅行规划"])
REQUIRED = ("LLM_MODEL_ID", "LLM_BASE_URL", "LLM_API_KEY", "AMAP_API_KEY")


class GuideQuery(BaseModel):
    city: str = Field(min_length=1, max_length=60)
    preferences: list[Annotated[str, Field(max_length=50)]] = Field(default_factory=list, max_length=20)
    note: str = Field(default="", max_length=1000)


@router.post("/guides")
def preview_guides(request: GuideQuery):
    return guides.search(request.city, " ".join(request.preferences), priority=request.note)


def validate(request):
    missing = [k for k in REQUIRED if not os.getenv(k, "").strip()]
    if missing:
        raise HTTPException(
            503, "请配置 " + "、".join(missing) + " 后重启，或查看离线示例"
        )
    try:
        if (
            not request.city.strip()
            or (
                date.fromisoformat(request.end_date)
                - date.fromisoformat(request.start_date)
            ).days
            + 1
            != request.travel_days
        ):
            raise ValueError()
    except ValueError:
        raise HTTPException(422, "请检查城市、日期与出行天数") from None


def generate(request, emit=lambda event: None):
    try:
        plan = get_trip_planner_agent().plan_trip(request, emit)
        return TripPlanResponse(success=True, message="行程已生成", data=plan)
    except PlanningFailure as exc:
        raise HTTPException(502, str(exc)) from None
    except ValueError:
        raise HTTPException(502, "行程未通过校验，请缩短行程或调整需求后重试") from None
    except Exception:
        raise HTTPException(
            502, "规划服务暂时不可用，请检查模型权限、网络或稍后重试"
        ) from None


@router.post("/plan")
def plan_trip(request: TripRequest) -> TripPlanResponse:
    validate(request)
    return generate(request)


@router.post("/revise")
def revise_day(request: Revision):
    try:
        validate_scope(request)
    except ValueError:
        raise HTTPException(422, "请核对所选天数，每次只调整一天") from None
    if not request.plan.overall_suggestions.startswith("离线示例") and any(
        not os.getenv(k, "").strip() for k in REQUIRED[:3]
    ):
        raise HTTPException(503, "请先配置行程模型再重启服务")
    try:
        return revise(request)
    except PlanningFailure as exc:
        raise HTTPException(502, str(exc)) from None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(
            422, "未获得有效的单日方案，请只描述当天的景点或餐食修改。原行程已保留。"
        ) from None
    except Exception:
        raise HTTPException(502, "暂时无法调整，原行程已保留，请稍后再试") from None


def events(request):
    queue = Queue()

    def worker():
        try:
            result = generate(request, lambda event: queue.put({"event": event}))
            queue.put({"result": result.model_dump(mode="json")})
        except HTTPException as exc:
            queue.put({"error": exc.detail})
        finally:
            queue.put(None)

    Thread(target=worker, daemon=True).start()
    while (item := queue.get()) is not None:
        yield json.dumps(item, ensure_ascii=False) + "\n"


@router.post("/stream")
def stream(request: TripRequest):
    validate(request)
    return StreamingResponse(
        events(request),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


class WeatherRequest(BaseModel):
    city: str = Field(min_length=1, max_length=60)
    start_date: date
    travel_days: int = Field(ge=1, le=30, strict=True)


@router.post("/weather")
def refresh_weather(request: WeatherRequest):
    if not request.city.strip() or request.start_date > date.max - timedelta(
        days=request.travel_days - 1
    ):
        raise HTTPException(422, "请检查目的地和出行日期")
    days = [
        (request.start_date + timedelta(days=i)).isoformat()
        for i in range(request.travel_days)
    ]
    return forecast(request.city.strip(), days)


@router.get("/health")
def health_check():
    return {"configured": all(os.getenv(k, "").strip() for k in REQUIRED)}


@router.post("/order")
def optimize_order(points: Annotated[list[Location], Body(min_length=2, max_length=8)]):
    """Shortest open path by spherical distance with fixed start; not navigation."""
    if not 2 <= len(points) <= 8 or any(
        not (-180 <= p.longitude <= 180 and -90 <= p.latitude <= 90) for p in points
    ):
        raise HTTPException(422, "需要 2 至 8 个有效坐标")

    def km(a, b):
        x, y = math.radians(a.latitude), math.radians(b.latitude)
        z = math.radians(a.longitude - b.longitude)
        h = (
            math.sin((x - y) / 2) ** 2
            + math.cos(x) * math.cos(y) * math.sin(z / 2) ** 2
        )
        return 12742 * math.asin(math.sqrt(min(1, h)))

    distances = [[km(p, q) for q in points] for p in points]

    def length(order):
        return sum(distances[i][j] for i, j in zip(order, order[1:]))

    initial = tuple(range(len(points)))
    best = min(((0,) + p for p in permutations(initial[1:])), key=length)
    return dict(order=best, saved_km=round(length(initial) - length(best), 2))
