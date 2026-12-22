"""One-day proposals. The server controls the patch scope and totals."""

import json
import re
from typing import Annotated

from pydantic import BaseModel, Field, ConfigDict, StringConstraints
from ..models.schemas import TripPlan, TripRequest
from ..services.planner_stream import StreamingPlanner
from ..services.usage import Meter
from ..services import guides
from .workflow import checked_plan, dates

Note = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)
]


class Revision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan: TripPlan
    index: int = Field(ge=0, lt=30, strict=True)
    instruction: Note
    previous: list[Note] = Field(default_factory=list, max_length=6)
    original: str = Field(default="", max_length=1200)


RULES = """你是单日行程编辑。只返回一个 JSON 对象，字段为 date、description、attractions、meals。禁止返回整份行程、预算或住宿。日期严格复制原值。
遵循本次修改，保留未要求改变的项目和此前不冲突的要求。仅改变餐饮时复制景点，仅改变景点时尽量保留餐食。若要室内，避开户外公园、登山等。不要重复其他天景点。优先使用真实存在的本市地点，地址与坐标、费用为估计，不要编造营业状态或声称已查证。
attractions 为 1 到 5 个对象，包含 name、address、location（longitude、latitude 数值）、visit_duration（分钟）、description、ticket_price（非负整数元）。
meals 为早餐午餐晚餐三个对象，包含 type（依次 breakfast、lunch、dinner）、name（菜品）、description、estimated_cost（非负整数元）。沿用原有出行方式，控制总费用。描述简洁。若请求无法在单日内满足，返回 {"unsupported":true}。"""


def validate_scope(change):
    plan = change.plan
    if not change.index < len(plan.days) <= 30 or not plan.budget:
        raise ValueError("无效的日期或预算")
    day = plan.days[change.index]
    req = TripRequest(
        city=plan.city,
        start_date=plan.start_date,
        end_date=plan.end_date,
        travel_days=len(plan.days),
        transportation=day.transportation,
        accommodation=day.accommodation,
        budget_limit=plan.budget_limit,
    )
    if dates(req) != [d.date for d in plan.days] or plan.days[-1].date != req.end_date:
        raise ValueError("日期不一致")
    numbers = "一二三四五六七八九"
    labels = (
        [str(i) for i in range(1, 31)]
        + list(numbers)
        + ["十"]
        + ["十" + n for n in numbers]
        + ["二十"]
        + ["二十" + n for n in numbers]
        + ["三十"]
    )
    for n in re.findall(
        r"第\s*([0-9一二三四五六七八九十两]+)\s*[天日]", change.instruction
    ):
        if n == "两":
            n = "二"
        if n not in labels or labels.index(n) % 30 != change.index:
            raise ValueError("修改日期与所选天数不一致")
    return req


def meal_scope(note):
    match = re.search(
        r"只(?:改|换|调整|修改|更换)(?:一下)?(?:第[0-9一二三四五六七八九十两]+[天日]的?)?(早餐|午餐|晚餐|早饭|午饭|晚饭)",
        re.sub(r"\s+", "", note),
    )
    return (
        {"早": "breakfast", "午": "lunch", "晚": "dinner"}[match[1][0]]
        if match
        else None
    )


def revision_planner(change, meter):
    target = meal_scope(change.instruction)
    if not target:
        return StreamingPlanner(RULES, meter, "revise")
    return StreamingPlanner(
        "你只负责修改指定的一餐，其他内容由程序保留。遵循最新指令和未冲突的饮食限制。只返回单个 JSON 对象，字段仅有 name（菜品名称）、description（简短推荐理由）、estimated_cost（非负整数元）。不要返回行程、列表、店名或营业状态。",
        meter,
        "revise",
    )


def revise(change, planner=None):
    meter = Meter("revise")
    online = (
        not change.plan.overall_suggestions.startswith("离线示例") and planner is None
    )
    try:
        result = make_patch(change, planner or revision_planner(change, meter))
    except Exception:
        if online:
            meter.save(False)
        raise
    if online:
        result["usage"] = meter.save(True)
    return result


def make_patch(change, planner):
    req = validate_scope(change)
    plan = change.plan
    i = change.index
    day = plan.days[i]
    target = meal_scope(change.instruction)
    locked = {
        a.name.strip() for j, d in enumerate(plan.days) if j != i for a in d.attractions
    }
    hits = []
    if plan.overall_suggestions.startswith("离线示例"):
        if plan.city != "北京" or change.instruction not in ("室内参观", "轻松散步"):
            raise ValueError("离线模式只支持预设")
        indoor = change.instruction == "室内参观"
        name, addr, x, y, price = (
            ("首都博物馆", "复兴门外大街16号", 116.342, 39.906, 0)
            if indoor
            else ("陶然亭公园", "太平街19号", 116.38, 39.872, 2)
        )
        patch = dict(
            date=day.date,
            description=f"离线示例 · {change.instruction}",
            attractions=[
                dict(
                    name=name,
                    address=addr,
                    location=dict(longitude=x, latitude=y),
                    visit_duration=100,
                    description="演示路线，预约与票价请另行核对。",
                    ticket_price=price,
                )
            ],
            meals=[m.model_dump() for m in day.meals],
        )
    else:
        hits = guides.search(plan.city, " ".join([change.original, *change.previous]),
                             priority=change.instruction, food=bool(target), limit=2)
        references = guides.context(hits, [day.date])
        fixed = (
            plan.budget.total
            - sum(a.ticket_price for a in day.attractions)
            - sum(m.estimated_cost for m in day.meals)
        )
        prompt = json.dumps(
            dict(
                city=plan.city,
                day=day.model_dump(exclude_none=True),
                other_stops=sorted(locked),
                weather=[
                    w.model_dump() for w in plan.weather_info if w.date == day.date
                ],
                original=change.original,
                previous=change.previous,
                instruction=change.instruction,
                **references,
                available_for_food_and_tickets=plan.budget_limit - fixed
                if plan.budget_limit
                else None,
            ),
            ensure_ascii=False,
        )
        if target:
            old = next((m for m in day.meals if m.type == target), None)
            if old is None:
                raise ValueError("原餐食缺失")
            prompt = json.dumps(
                dict(
                    city=plan.city,
                    date=day.date,
                    meal=old.model_dump(exclude_none=True),
                    instruction=change.instruction,
                    **references,
                    previous=change.previous,
                    original=change.original,
                    available=plan.budget_limit - plan.budget.total + old.estimated_cost
                    if plan.budget_limit
                    else None,
                ),
                ensure_ascii=False,
            )
        raw = planner.run(prompt, progress=lambda *_: None)
        patch = json.loads(
            raw.strip()
            .removeprefix("```json")
            .removeprefix("```")
            .removesuffix("```")
            .strip()
        )
    if (
        target
        and isinstance(patch, dict)
        and set(patch) == {"name", "description", "estimated_cost"}
    ):
        patch = dict(
            date=day.date,
            description=day.description,
            attractions=[],
            meals=[dict(type=target, **patch)],
        )
    if (
        not isinstance(patch, dict)
        or set(patch) != {"date", "description", "attractions", "meals"}
        or patch["date"] != day.date
    ):
        raise ValueError("仅支持指定日的景点和餐饮")
    # Exact preservation for explicit scope requests, even if the model rewrites other fields.
    if target:
        if not isinstance(patch["meals"], list):
            raise ValueError("餐食格式错误")
        replacement = [
            m for m in patch["meals"] if isinstance(m, dict) and m.get("type") == target
        ]
        if len(replacement) != 1:
            raise ValueError("指定餐食缺失")
        patch["meals"] = [
            replacement[0] if m.type == target else m.model_dump() for m in day.meals
        ]
        patch["description"] = day.description
        patch["attractions"] = [a.model_dump() for a in day.attractions]
    elif re.search(
        r"(?:吃饭|餐食|餐饮|三餐)(?:保持)?不变|只改景点", change.instruction
    ):
        patch["meals"] = [m.model_dump() for m in day.meals]
    data = plan.model_dump(mode="json", exclude={"guides", "day_guides"})
    data["days"][i].update(patch)
    verified = checked_plan(
        json.dumps(data, ensure_ascii=False), req, plan.weather_info
    )
    new = verified.days[i]
    names = [a.name.strip() for a in new.attractions]
    if (
        len(names) > 5
        or len(set(names)) != len(names)
        or (set(names) - {a.name.strip() for a in day.attractions}) & locked
    ):
        raise ValueError("景点重复")
    if len(new.meals) != 3 or any(not m.name.strip() for m in new.meals):
        raise ValueError("三餐不完整")
    return dict(day=new, budget=verified.budget, guides=hits)
