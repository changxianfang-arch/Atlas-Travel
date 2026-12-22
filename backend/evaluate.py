"""Reproducible comparisons on frozen evidence. Live mode is explicit."""

import argparse
import json
import math
import os
from datetime import date, timedelta
from pathlib import Path
from statistics import mean
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
from app.agents.workflow import run, checked_plan, dates
from app.agents.trip_planner_agent import MultiAgentTripPlanner, PLANNER_AGENT_PROMPT
from app.agents.revise import Revision, make_patch, revision_planner
from app.services.planner_stream import StreamingPlanner
from app.services.usage import Meter
from app.models.schemas import TripRequest
from local_app import demo

CHANGE = "只改第二天午餐为素面，菜名写素面，其他天和其他餐食必须原样保留。"


def sample(days=2):
    obj = demo()
    obj["overall_suggestions"] = "固定评测样例"
    obj["days"] = obj["days"][:days]
    for i, d in enumerate(obj["days"]):
        d["date"] = str(date(2027, 5, 12) + timedelta(days=i))
    obj["start_date"] = obj["days"][0]["date"]
    obj["end_date"] = obj["days"][-1]["date"]
    req = TripRequest(
        city="北京",
        start_date=obj["start_date"],
        end_date=obj["end_date"],
        travel_days=days,
        transportation="地铁与步行",
        accommodation="经济型酒店",
        preferences=["历史文化"],
        budget_limit=800,
        free_text_input="只用给定候选，第一天必须有故宫博物院，每日恰好两个景点，不重复。",
    )
    base = checked_plan(json.dumps(obj), req, [])
    evidence = {
        "spots": [
            dict(name=a.name, address=a.address, location=a.location.model_dump())
            for d in base.days
            for a in d.attractions
        ],
        "hotels": [dict(name="地铁沿线住宿示例", address="地铁沿线")],
        "weather": [],
    }
    return req, base, evidence


def score(plan, req, base, editing=False):
    reference = {a.name: a.location for d in base.days for a in d.attractions}
    stops = [a for d in plan.days for a in d.attractions]
    matched = 0
    for a in stops:
        loc = reference.get(a.name)
        if (
            loc
            and math.hypot(
                (a.location.longitude - loc.longitude) * 85,
                (a.location.latitude - loc.latitude) * 111,
            )
            <= 1
        ):
            matched += 1
    ok = (
        all(len(d.attractions) == 2 for d in plan.days)
        and len({a.name for a in stops}) == len(stops)
        and any(a.name == "故宫博物院" for a in plan.days[0].attractions)
    )
    result = dict(
        complete=True,
        budget_ok=plan.budget.total <= req.budget_limit,
        poi_match=matched / len(stops),
        constraints=ok,
    )
    if editing:
        prev = base.days[1]
        changed = plan.days[1]
        same = (
            plan.days[0] == base.days[0]
            and changed.attractions == prev.attractions
            and changed.hotel == prev.hotel
            and [m for m in changed.meals if m.type != "lunch"]
            == [m for m in prev.meals if m.type != "lunch"]
        )
        result.update(
            preserved=same,
            constraints=same
            and any(m.type == "lunch" and "素面" in m.name for m in changed.meals),
        )
    return result


def measure(label, req, base, work, editing=False):
    meter = Meter(label)
    try:
        plan = work(meter)
        scores = score(plan, req, base, editing)
    except Exception as exc:
        scores = dict(
            complete=False,
            error=type(exc).__name__,
            budget_ok=False,
            constraints=False,
            poi_match=None,
        )
    row = dict(**meter.summary(), **scores)
    print(
        label,
        row.get("error", "OK"),
        row["ms"],
        "ms",
        row["total"] if not row["missing"] else "N/A",
        "tokens",
        flush=True,
    )
    return row


def live(req, base, evidence, group):
    def direct(m, edit=False):
        payload = dict(request=req.model_dump(), dates=dates(req), evidence=evidence)
        if edit:
            payload.update(
                original=base.model_dump(exclude={"trace", "usage"}), instruction=CHANGE
            )
        raw = StreamingPlanner(PLANNER_AGENT_PROMPT, m).run(
            json.dumps(payload, ensure_ascii=False), lambda *_: None
        )
        return checked_plan(raw, req, [])

    def multi(m, repair):
        agents = MultiAgentTripPlanner(meter=m).agents
        return run(req, agents, lambda _: None, lambda *_: evidence, repair=repair)

    def patch(m):
        change = Revision(plan=base, index=1, instruction=CHANGE)
        result = make_patch(change, revision_planner(change, m))
        edited = base.model_copy(deep=True)
        edited.days[1] = result["day"]
        edited.budget = result["budget"]
        return edited

    if group in ("all", "edit"):
        yield measure("full-edit", req, base, lambda m: direct(m, True), True)
        yield measure("day-edit", req, base, patch, True)
    if group in ("all", "plan"):
        yield measure("single", req, base, direct)
        yield measure("multi", req, base, lambda m: multi(m, False))
        yield measure("atlas", req, base, lambda m: multi(m, True))


def offline(req, base):
    def replay(m):
        return checked_plan(base.model_dump_json(), req, [])

    def edit(m):
        obj = base.model_copy(deep=True)
        obj.overall_suggestions = "离线示例"
        result = make_patch(Revision(plan=obj, index=1, instruction="室内参观"), None)
        assert (
            result["budget"].total == 672
            and result["day"].attractions[0].name == "首都博物馆"
        )
        return obj

    row = measure("fixture", req, base, replay)
    assert all(row[k] for k in ("complete", "budget_ok", "constraints", "poi_match"))
    edit(None)
    for key in ("wrong-date", "missing-day", "negative", "missing-meal"):
        d = base.model_dump()
        if key == "wrong-date":
            d["days"][0]["date"] = "2027-01-01"
        if key == "missing-day":
            d["days"].pop()
        if key == "negative":
            d["days"][0]["meals"][0]["estimated_cost"] = -1
        if key == "missing-meal":
            d["days"][0]["meals"].pop()
        try:
            checked_plan(json.dumps(d), req, [])
        except ValueError:
            continue
        raise AssertionError(key)
    yield row
    print("Offline checks passed: valid plan, local edit and four invalid inputs.")


def aggregate(rows):
    stats = {}
    for label in dict.fromkeys(r["operation"] for r in rows):
        group = [r for r in rows if r["operation"] == label]

        def avg(key, items):
            vals = [r[key] for r in items if r.get(key) is not None]
            return round(mean(vals), 4) if vals else None

        known = [r for r in group if not r["missing"] and r["calls"]]
        stats[label] = dict(
            n=len(group),
            avg_ms=avg("ms", group),
            measured=len(known),
            avg_tokens=avg("total", known),
            complete=avg("complete", group),
            budget=avg("budget_ok", group),
            constraints=avg("constraints", group),
            poi_match=avg("poi_match", group),
            preserved=avg("preserved", group),
        )
    return stats


def paired_edits(rows):
    pairs = {}
    for r in rows:
        if r["operation"] in ("full-edit", "day-edit"):
            pairs.setdefault(r["repeat"], {})[r["operation"]] = r
    valid = [
        pair
        for pair in pairs.values()
        if len(pair) == 2
        and all(
            r["complete"]
            and r["constraints"]
            and r["budget_ok"]
            and not r["missing"]
            and r["total"]
            and r["ms"]
            for r in pair.values()
        )
    ]
    if not valid:
        return None

    def reduction(key):
        before = sum(p["full-edit"][key] for p in valid)
        after = sum(p["day-edit"][key] for p in valid)
        return round((before - after) / before * 100, 2)

    return dict(n=len(valid), tokens=reduction("total"), elapsed=reduction("ms"))


def save(rows, path, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    stats = aggregate(rows)
    report = dict(
        mode=mode,
        model=os.getenv("LLM_MODEL_ID") if mode == "live" else None,
        summary=stats,
        paired=paired_edits(rows),
        runs=rows,
    )
    path.with_suffix(".json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), "utf8"
    )
    lines = [
        "# Atlas 评测 · "
        + ("在线调用" if mode == "live" else "离线回放，不代表模型表现"),
        "",
        "| 方案 | 样本 | 平均秒数 | 有用量样本 | 平均 Token | 完整率 | 预算满足率 | 指令满足率 | 地点匹配率 | 其余安排保留率 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for k, v in stats.items():

        def pct(key):
            return f"{v[key]:.1%}" if v[key] is not None else "—"

        lines.append(
            f"| {k} | {v['n']} | {v['avg_ms'] / 1000:.2f} | {v['measured']} | {v['avg_tokens'] if v['avg_tokens'] is not None else '—'} | {pct('complete')} | {pct('budget')} | {pct('constraints')} | {pct('poi_match')} | {pct('preserved')} |"
        )
    pair = report["paired"]
    if pair:
        lines.extend(
            [
                "",
                f"满足指令和预算且用量完整的对照共 {pair['n']} 组。与整份重写相比，局部修改的 Token 降幅为 {pair['tokens']}%，耗时降幅为 {pair['elapsed']}%。负值表示增加。",
            ]
        )
    for row in rows:
        if row.get("error"):
            lines.append(
                f"第 {row['repeat']} 轮 {row['operation']} 未通过，错误类别为 {row['error']}。"
            )
    lines.extend(
        [
            "",
            "北京两日固定样例，地点按名称与参考坐标一公里内匹配。失败计入完整率、预算和指令的分母。缺失用量不计入 Token 均值。单次结果仅用于检查链路。",
        ]
    )
    path.with_suffix(".md").write_text("\n".join(lines) + "\n", "utf8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="Use paid model API")
    ap.add_argument("--group", choices=["all", "plan", "edit"], default="all")
    ap.add_argument("--repeat", type=int, choices=range(1, 11), default=1)
    args = ap.parse_args()
    mode = "live" if args.live else "offline"
    if args.live and not all(
        os.getenv(k) for k in ("LLM_MODEL_ID", "LLM_BASE_URL", "LLM_API_KEY")
    ):
        ap.error("Missing model configuration")
    path = ROOT.parent / "reports" / (mode + "-" + args.group)
    if args.live:
        from datetime import datetime

        path = path.with_name(
            path.name + "-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        )
    print("Report:", path.with_suffix(".md"), flush=True)
    rows = []
    for i in range(args.repeat):
        req, base, evidence = sample()
        for row in (
            live(req, base, evidence, args.group) if args.live else offline(req, base)
        ):
            rows.append(dict(repeat=i + 1, **row))
            save(rows, path, mode)
    if any(not r["complete"] for r in rows):
        raise SystemExit(1)
