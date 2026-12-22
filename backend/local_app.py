import os
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

ROOT = Path(__file__).resolve().parent
DIST = ROOT.parent / "frontend" / "dist"
os.environ["PATH"] = (
    str(ROOT.parent / ".venv" / "Scripts") + os.pathsep + os.environ["PATH"]
)
load_dotenv(ROOT / ".env")
os.environ["CORS_ORIGINS"] = "http://127.0.0.1:8130"
from app.api.main import app
from app.models.schemas import TripPlan
from app.services import guides
from app.api.routes.memory import router as memory_router

app.include_router(memory_router)

app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
app.mount("/assets", StaticFiles(directory=DIST / "assets"))


@app.get("/")
@app.get("/result")
def page():
    return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/api/status")
def status():
    required = ["LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL_ID", "AMAP_API_KEY"]
    return dict(
        guideCities=guides.coverage(),
        missing=[k for k in required if not os.getenv(k, "").strip()],
        mapKey=os.getenv("AMAP_WEB_JS_KEY", ""),
        jsCode=os.getenv("AMAP_JS_CODE", ""),
        photos=bool(os.getenv("UNSPLASH_ACCESS_KEY") or os.getenv("AMAP_API_KEY")),
    )


@app.get("/api/demo", response_model=TripPlan)
def demo():
    start = date.today() + timedelta(days=1)
    places = [
        [
            (
                "故宫博物院",
                "景山前街4号",
                116.397,
                39.916,
                180,
                "沿中轴线参观，提前核对开放日期和预约要求。",
            ),
            (
                "景山公园",
                "景山西街44号",
                116.397,
                39.925,
                75,
                "从南门进入，登万春亭看中轴线。",
            ),
        ],
        [
            (
                "北海公园",
                "文津街1号",
                116.389,
                39.925,
                120,
                "从南门出发，沿湖走到北门。",
            ),
            ("什刹海", "前海北沿", 116.386, 39.938, 100, "步行逛银锭桥附近的胡同。"),
        ],
    ]
    days = []
    for i, group in enumerate(places):
        days.append(
            dict(
                date=str(start + timedelta(days=i)),
                day_index=i,
                description=["中轴线与宫殿", "湖畔慢行"][i],
                transportation="地铁与步行",
                accommodation="地铁站附近" if not i else "返程",
                hotel=None
                if i
                else dict(
                    name="地铁沿线住宿示例", estimated_cost=350, price_range="约350元"
                ),
                attractions=[
                    dict(
                        name=n,
                        address=a,
                        location=dict(longitude=x, latitude=y),
                        visit_duration=t,
                        description=d,
                        ticket_price=price,
                    )
                    for (n, a, x, y, t, d), price in zip(group, [[60, 2], [10, 0]][i])
                ],
                meals=[
                    dict(type=t, name=n, estimated_cost=c)
                    for t, n, c in zip(
                        ["breakfast", "lunch", "dinner"],
                        ["豆浆烧饼", "炸酱面", "家常菜"],
                        [15, 35, 60],
                    )
                ],
            )
        )
    return dict(
        budget_limit=800,
        guides=[g.model_dump(mode="json") for g in guides.search("北京", "故宫 什刹海")],
        city="北京",
        start_date=str(start),
        end_date=str(start + timedelta(days=1)),
        days=days,
        weather_info=[],
        overall_suggestions="离线示例 · 路线和预算仅供演示，未查询天气、余票和实时房价。",
        budget=dict(
            total_attractions=72,
            total_hotels=350,
            total_meals=220,
            total_transportation=40,
            total=682,
        ),
    )
