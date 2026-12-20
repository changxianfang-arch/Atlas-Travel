"""Blocking JSON and streaming NDJSON transports share the same planner."""

import json
import math
import os
from datetime import date
from itertools import permutations
from queue import Queue
from threading import Thread
from typing import Annotated

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import StreamingResponse

from ...agents.trip_planner_agent import get_trip_planner_agent
from ...services.planner_stream import PlanningFailure
from ...models.schemas import Location, TripPlanResponse, TripRequest

router = APIRouter(prefix="/trip", tags=["旅行规划"])
REQUIRED = ("LLM_MODEL_ID", "LLM_BASE_URL", "LLM_API_KEY", "AMAP_API_KEY")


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
