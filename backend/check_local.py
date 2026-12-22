"""Offline contract and regression suite. No live API calls."""

import json
import os
import unittest
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.agents.revise import Revision, revise
from app.agents.workflow import checked_plan, decode_result, run, weather_rows
from app.api.routes.trip import events, optimize_order, validate
from app.models.schemas import Location, TripRequest
from app.services import nearby
from app.services.unsplash_service import choose
from fastapi import HTTPException
from local_app import app, demo, page


from app.services.usage import Meter
from app.services.planner_stream import StreamingPlanner
from app.services.llm_service import ExpertClient
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from pathlib import Path


from app.services import forecast as wx
from datetime import datetime
from uuid import uuid4
from app.api.routes import memory
from app.services import guides


class GuideTests(unittest.TestCase):
    def test_retrieval_cases(self):
        for city, query, title in [
            ("上海市", "带父母旅行，历史文化，少走路", "上海博物馆人民广场馆"),
            ("上海", "浦东看展", "上海博物馆东馆"),
            ("青岛", "本地人小众老城街区", "大鲍岛里院街区"),
            ("青岛", "特色小吃美食", "青岛锅贴"),
            ("济南", "早餐", "油旋和甜沫"),
            ("杭州", "室内看展", "西湖博览会博物馆"),
            ("北京", "什刹海散步", "什刹海与鸦儿胡同"),
        ]:
            with self.subTest(city=city, query=query):
                hits = guides.search(city, priority=query)
                self.assertEqual(hits[0].title, title)
                self.assertTrue(all(g.city == city.removesuffix("市") for g in hits))

    def test_no_evidence(self):
        self.assertFalse(guides.search("苏州", "苏州河"))
        self.assertFalse(guides.search("杭州", "外星人"))
        self.assertFalse(guides.search("上海", "美食", priority="海鲜过敏", food=True))
        self.assertEqual(guides.context([], []), {})

    def test_weekday_by_branch(self):
        days = ["2026-12-21", "2026-12-22"]
        hits = guides.search("上海", "博物馆")
        notes = guides.context(hits, days)["local_guides"]
        self.assertEqual({n["title"]: n["check_dates"] for n in notes},
                         {"上海博物馆人民广场馆": days[:1], "上海博物馆东馆": days[1:]})

    def test_catalog(self):
        entries = guides.index(guides.FILE, guides.FILE.stat().st_mtime_ns)
        self.assertGreaterEqual(len(entries), 45)
        self.assertEqual(len(entries), len({(g.city, g.title) for g, _ in entries}))
        self.assertGreaterEqual(len(guides.coverage()), 10)
        for city, count in guides.coverage().items():
            self.assertGreaterEqual(count, 4)
            self.assertEqual({g.kind for g in guides.search(city)}, {"美食", "漫步", "参观"})

    def test_new_food_exclusions(self):
        for city, note, tag in [("青岛","海鲜过敏，想吃美食","海鲜"),
                                ("济南","不吃猪肉，鲁菜","猪肉"),
                                ("南京","不吃内脏，粉丝汤","内脏")]:
            self.assertTrue(all(tag not in g.tags for g in guides.search(city, priority=note)))

    def test_new_locations(self):
        for city, note in [("南京","玄武湖"),("苏州","平江路"),("西安","永宁门"),
                           ("成都","宽窄巷子"),("武汉","热干面")]:
            hits = guides.search(city+"市", priority=note)
            self.assertIn(note,hits[0].title)
            self.assertTrue(all(g.city==city for g in hits))

    def test_semantic_lookup(self):
        self.assertFalse(guides.search("青岛", priority="有什么好吃的", mode="bm25"))
        hits = guides.search("青岛", priority="有什么好吃的")
        self.assertEqual(hits[0].title, "青岛锅贴")
        self.assertIn("向量", hits[0].match_reason)
        self.assertNotIn("match_reason", str(guides.context(hits, [])))

    def test_negation_and_priority(self):
        for note in ("不逛什刹海，想看故宫", "不要去什刹海，只看故宫"):
            titles = [g.title for g in guides.search("北京", "散步", priority=note)]
            self.assertEqual(titles[0], "故宫参观方向")
            self.assertNotIn("什刹海与鸦儿胡同", titles)
        self.assertFalse(guides.search("上海", priority="美食", limit=0))

    def test_vector_failure(self):
        with patch("app.services.semantic.retrieve", side_effect=RuntimeError):
            hits = guides.search("北京", priority="不去故宫，想去什刹海")
            self.assertEqual([g.title for g in hits], ["什刹海与鸦儿胡同"])
            self.assertEqual(hits[0].match_reason, "关键词")

    def test_metrics(self):
        from evaluate_guides import evaluate
        rows = [dict(city="北京", preferences="", note="故宫", expected="故宫参观方向"),
                dict(city="广州", preferences="", note="点心", expected="")]
        report = evaluate(rows, "rerank")
        self.assertEqual((report["hit1"], report["negative"], report["false_hits"]), (1, 1, 0))

    def test_broken_file(self):
        with TemporaryDirectory() as tmp, patch.object(guides, "FILE", Path(tmp)/"bad"):
            self.assertFalse(guides.search("北京"))
            guides.FILE.write_text("not json", encoding="utf8")
            self.assertFalse(guides.search("北京"))


class MemoryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(memory, "DB", Path(tmp.name) / "atlas.sqlite3"))
        self.key = uuid4()
        self.plan = memory.SavedPlan(**demo(), originalPreferences="美食",
                                     changes={1: ["少走路"]}, revisionUsage=[{"total": 10}])

    def test_reopen(self):
        memory.save_trip(self.key, 0, self.plan)
        self.assertEqual(memory.open_trip(self.key)["plan"], self.plan)
        self.assertNotIn("少走路", str(memory.overview()))
        self.plan.budget.total -= 60
        memory.save_trip(self.key, 1, self.plan)
        rows = memory.overview()["trips"]
        self.assertEqual([r["total"] for r in rows], [622])

    def test_conflict(self):
        memory.save_trip(self.key, 0, self.plan)
        memory.save_trip(self.key, 1, self.plan)
        for version in (0, 1):
            with self.assertRaises(HTTPException) as error:
                memory.save_trip(self.key, version, self.plan)
            self.assertEqual(error.exception.status_code, 409)
        with self.assertRaises(HTTPException):
            memory.delete_trip(self.key, 1)
        memory.delete_trip(self.key, 2)
        with self.assertRaises(HTTPException):
            memory.save_trip(self.key, 2, self.plan)
        self.assertEqual(memory.overview()["trips"], [])

    def test_profile_is_separate(self):
        memory.save_trip(self.key, 0, self.plan)
        profile = memory.Preferences(transportation="步行", accommodation="经济型酒店",
                                     preferences=["美食"], free_text_input="一次性安排")
        memory.remember(profile)
        self.assertEqual(memory.overview()["profile"], profile)
        self.assertNotIn("一次性安排", str(memory.overview()))
        memory.forget()
        self.assertIsNone(memory.overview()["profile"])
        self.assertEqual(memory.open_trip(self.key)["plan"], self.plan)

    def test_unavailable(self):
        with patch.object(memory, "DB", memory.DB.parent), self.assertRaises(HTTPException) as error:
            memory.overview()
        self.assertEqual(error.exception.status_code, 503)


class ForecastTests(unittest.TestCase):
    now = datetime(2026, 12, 20, 23, 40, tzinfo=wx.CST)
    days = ["2026-12-23", "2026-12-24", "2026-12-25"]
    first = dict(
        date=days[0],
        dayweather="小雨",
        nightweather="多云",
        daytemp="11",
        nighttemp="6",
    )

    @patch.object(wx, "get_json")
    @patch.object(wx, "coordinates", return_value=(30.29, 120.16))
    def test_merge_priority(self, geo, get):
        get.return_value = {
            "daily": dict(
                time=self.days,
                weather_code=[0, 53, 53],
                temperature_2m_max=[99, 12, 10],
                temperature_2m_min=[2, 3, 0],
            )
        }
        data = wx.forecast("杭州", self.days, [self.first], self.now)
        rows = data["weather_info"]
        self.assertEqual([r.source for r in rows], ["amap", "open-meteo", "open-meteo"])
        self.assertEqual(rows[0].day_temp, 11)
        self.assertEqual(rows[2].low, 0)
        self.assertIsNone(rows[2].night_temp)
        self.assertFalse(data["issues"])

    @patch.object(wx, "supplement")
    def test_beyond_window(self, extra):
        data = wx.forecast("杭州", [self.days[0], "2027-01-05"], [self.first], self.now)
        self.assertEqual(data["outside"], ["2027-01-05"])
        extra.assert_not_called()

    @patch.object(wx, "supplement", side_effect=TimeoutError)
    def test_bad_provider(self, extra):
        extra.side_effect = wx.requests.Timeout("secret")
        data = wx.forecast("杭州", self.days, [self.first], self.now)
        self.assertEqual(len(data["weather_info"]), 1)
        self.assertTrue(data["issues"])
        self.assertNotIn("secret", str(data))

    @patch.object(wx, "amap", side_effect=wx.requests.Timeout)
    @patch.object(wx, "coordinates", return_value=(30.29, 120.16))
    @patch.object(wx, "get_json")
    def test_malformed_missing_and_out_of_range(self, get, geo, amap):
        get.return_value = {
            "daily": dict(
                time=self.days,
                weather_code=[0, 123, 3],
                temperature_2m_max=[12, 20, None],
                temperature_2m_min=[-1, 1, 2],
            )
        }
        data = wx.forecast("杭州", self.days, now=self.now)
        self.assertEqual([w.low for w in data["weather_info"]], [-1])
        self.assertTrue(data["issues"])


class UsageTests(unittest.TestCase):
    used = SimpleNamespace(prompt_tokens=11, completion_tokens=7, total_tokens=18)

    def test_parallel_isolation(self):
        a, b = Meter(), Meter()

        def record(meter):
            with meter.call("spots") as capture:
                capture(self.used)

        with ThreadPoolExecutor(3) as pool:
            list(pool.map(record, [a, b, a, b, a]))
        self.assertEqual(a.summary()["total"], 54)
        self.assertEqual(b.summary()["input"], 22)
        self.assertNotEqual(a.id, b.id)

    def test_expert_retry_and_missing(self):
        m = Meter()
        llm = Mock()
        llm._client.with_options.return_value.chat.completions.create.side_effect = [
            TimeoutError("secret"),
            SimpleNamespace(
                usage=self.used,
                choices=[SimpleNamespace(message=SimpleNamespace(content="OK"))],
            ),
        ]
        self.assertEqual(ExpertClient(llm, "hotels", m).invoke([]), "OK")
        usage = m.summary()
        self.assertEqual((usage["total"], usage["missing"]), (18, 1))
        self.assertFalse(usage["calls"][0]["ok"])
        self.assertNotIn("secret", str(usage))

    @patch.dict(
        os.environ,
        LLM_API_KEY="demo",
        LLM_MODEL_ID="demo",
        LLM_BASE_URL="http://localhost",
    )
    @patch("app.services.planner_stream.OpenAI")
    def test_usage_after_final_choice(self, client):
        stream = client.return_value.__enter__.return_value.chat.completions.create
        stream.return_value.__enter__.return_value = [
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        delta=SimpleNamespace(content="ok"), finish_reason="stop"
                    )
                ]
            ),
            SimpleNamespace(choices=[], usage=self.used),
        ]
        meter = Meter("revise")
        self.assertEqual(
            StreamingPlanner("test", meter, "revise").run("abc", Mock()), "ok"
        )
        self.assertEqual(meter.summary()["total"], 18)
        self.assertTrue(stream.call_args.kwargs["stream_options"]["include_usage"])

    def test_log_redaction(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "usage.jsonl"
            m = Meter()
            with m.call("plan") as capture:
                capture(None)
            with (
                patch("app.services.usage.LOG", path),
                patch.dict(os.environ, LLM_API_KEY="private-test"),
            ):
                m.save(False)
            text = path.read_text("utf8")
            self.assertNotIn("private-test", text)
            self.assertIsNone(json.loads(text)["total"])

    def test_explicit_day_meal_prompt(self):
        from evaluate import sample, CHANGE
        from app.agents.revise import meal_scope

        _, plan, _ = sample()
        edit = Revision(plan=plan, index=1, instruction=CHANGE)
        self.assertEqual(meal_scope(CHANGE), "lunch")
        planner = Mock()
        planner.run.return_value = json.dumps(
            dict(name="素面", description="午餐", estimated_cost=15)
        )
        result = revise(edit, planner)
        sent = json.loads(planner.run.call_args.args[0])
        self.assertNotIn("day", sent)
        self.assertEqual(result["day"].meals[1].name, "素面")
        self.assertEqual(result["day"].attractions, plan.days[1].attractions)
        self.assertEqual(result["budget"].total, plan.budget.total - 20)

    def test_score_rejects_changed_stops_and_cost(self):
        from evaluate import sample, score

        req, base, _ = sample()
        changed = base.model_copy(deep=True)
        changed.days[0].attractions[0].name = "虚构地点"
        changed.days[1].attractions[0].location.longitude = 0
        changed.budget.total = 9999
        result = score(changed, req, base)
        self.assertFalse(result["budget_ok"])
        self.assertFalse(result["constraints"])
        self.assertEqual(result["poi_match"], 0.5)
        self.assertFalse(score(changed, req, base, True)["preserved"])

    def test_comparison_repair_toggle(self):
        from evaluate import sample

        req, base, evidence = sample()
        for repair in [False, True]:
            agents = {k: Mock() for k in ("plan", "hotels", "spots")}
            agents["plan"].run.side_effect = ["bad", base.model_dump_json()]

            def execute():
                return run(
                    req, agents, lambda _: None, lambda *_: evidence, repair=repair
                )

            if repair:
                self.assertEqual(execute().budget.total, 682)
            else:
                with self.assertRaises(ValueError):
                    execute()
            self.assertEqual(agents["plan"].run.call_count, 1 + int(repair))

    def test_only_compare_qualified_pairs(self):
        from evaluate import paired_edits

        a = dict(
            operation="full-edit",
            repeat=1,
            total=100,
            ms=200,
            complete=True,
            constraints=True,
            budget_ok=True,
            missing=0,
        )
        b = dict(a, operation="day-edit", total=20, ms=100)
        for bad in [
            dict(b, missing=1),
            dict(b, constraints=False),
            dict(b, repeat=2),
            dict(b, complete=False),
        ]:
            self.assertIsNone(paired_edits([a, bad]))
        self.assertEqual(paired_edits([a, b]), dict(n=1, tokens=80, elapsed=50))

    def test_benchmark_denominators(self):
        from evaluate import aggregate

        r = dict(
            operation="single",
            ms=100,
            calls=[{}],
            missing=0,
            total=18,
            complete=True,
            budget_ok=True,
            constraints=True,
            poi_match=1,
        )
        s = aggregate(
            [
                r,
                dict(
                    r,
                    complete=False,
                    budget_ok=False,
                    constraints=False,
                    missing=1,
                    total=None,
                    poi_match=None,
                ),
            ]
        )["single"]
        self.assertEqual(
            (s["complete"], s["budget"], s["avg_tokens"], s["measured"]),
            (0.5, 0.5, 18, 1),
        )


class NearbyTests(unittest.TestCase):
    @patch.object(nearby, "get_settings")
    @patch.object(nearby.requests, "get")
    def test_real_parameter_building(self, get, settings):
        from app.api.routes.poi import get_attraction_photo, nearby as places

        settings.return_value.amap_api_key = "placeholder"
        get.return_value.json.return_value = {"status": "0", "infocode": "10009"}
        self.assertIn("10009", places(117, 36, "lunch")["message"])
        self.assertEqual(get.call_args.kwargs["params"]["radius"], 2000)
        self.assertEqual(get.call_args.kwargs["params"]["sortrule"], "distance")
        with patch("app.api.routes.poi.get_unsplash_service") as service:
            service.return_value.match.return_value = None
            result = get_attraction_photo("趵突泉", "济南", 117, 36)
            service.return_value.match.assert_called_once_with("趵突泉", "济南")
            self.assertIn("10009", result["message"])
        self.assertEqual(get.call_args.kwargs["params"]["radius"], 3000)
        self.assertEqual(get.call_args.kwargs["params"]["sortrule"], "weight")

    @patch.object(nearby, "search")
    def test_food_fallback(self, search):
        item = {
            "location": "117.021,36.65",
            "name": "测试分店",
            "address": [],
            "distance": "0",
            "biz_ext": {"rating": []},
        }
        search.side_effect = [([], ""), ([{}, item, item], "")]
        result = nearby.candidates(117, 36, "lunch", "鲁菜")
        self.assertEqual(search.call_args_list[0].kwargs["keywords"], "鲁菜")
        self.assertNotIn("keywords", search.call_args.kwargs)
        self.assertEqual(result["keyword"], "")
        self.assertEqual(len(result["data"]), 1)
        self.assertIsNone(result["data"][0]["rating"])
        self.assertEqual(result["data"][0]["distance"], 0)

    @patch.object(nearby, "search")
    def test_hotel_empty(self, search):
        search.return_value = ([], "")
        self.assertIn("暂无", nearby.candidates(117, 36, "hotel")["message"])
        self.assertEqual(search.call_args.kwargs["types"], "100100")

    @patch.object(nearby, "get_settings")
    @patch.object(nearby.requests, "get")
    def test_quota(self, get, settings):
        settings.return_value.amap_api_key = "test"
        get.return_value.json.return_value = {
            "status": "0",
            "infocode": "10003",
            "info": "sensitive",
        }
        answer = nearby.candidates(117, 36, "breakfast")
        self.assertIn("受限", answer["message"])
        self.assertNotIn("sensitive", str(answer))
        get.assert_called_once()

    @patch.object(nearby, "search")
    def test_scenery(self, search):
        good = {"url": "https://store.is.autonavi.com/a.jpg"}
        search.return_value = (
            [
                {"name": "千佛山停车场", "photos": [good]},
                {"name": "千佛山", "photos": [{"url": "https://fakeamap.com/x"}]},
            ],
            "",
        )
        self.assertIsNone(nearby.landmark(117, 36, "千佛山")[0])
        search.return_value[0][1]["photos"].append(good)
        self.assertEqual(nearby.landmark(117, 36, "千佛山")[0]["url"], good["url"])


class TravelTests(unittest.TestCase):
    def setUp(self):
        self.raw = demo()
        self.req = TripRequest(
            city="北京",
            start_date=self.raw["start_date"],
            end_date=self.raw["end_date"],
            travel_days=2,
            budget_limit=600,
            accommodation="经济型酒店",
            transportation="步行",
        )
        self.forecast = {
            "date": self.req.start_date,
            "dayweather": "小雨",
            "nightweather": "晴",
            "daytemp": "3",
            "nighttemp": "-5",
        }
        self.sources = {
            "spots": [{"name": "故宫"}],
            "hotels": [{"name": "示例酒店"}],
            "weather": [self.forecast],
        }
        self.agents = {k: Mock() for k in ["spots", "weather", "hotels", "plan"]}
        for key, agent in self.agents.items():
            agent.run.return_value = key
        self.agents["plan"].run.return_value = json.dumps(self.raw)
        self.updates = []

    def pipeline(self):
        return run(self.req, self.agents, self.updates.append, lambda *_: self.sources)

    def test_grounded_guides(self):
        self.raw["guides"] = [{"url": "forged"}]
        self.agents["plan"].run.return_value = json.dumps(self.raw)
        self.req.preferences = ["历史文化"]
        plan = self.pipeline()
        self.assertEqual(plan.guides[0].url, "https://ticket.dpm.org.cn/")
        for name in ("spots", "plan"):
            obj = json.loads(self.agents[name].run.call_args.args[0])
            self.assertEqual(obj["local_guides"][0]["title"], "故宫参观方向")
        self.assertNotIn("local_guides", self.agents["weather"].run.call_args.args[0])

    def test_guide_meal_revision(self):
        self.raw["overall_suggestions"] = "测试"
        edit = Revision(plan=self.raw,index=0,instruction="只改午餐，吃北京小吃")
        planner = Mock()
        planner.run.return_value = json.dumps(dict(name="豌豆黄", description="小吃", estimated_cost=20))
        result = revise(edit, planner)
        self.assertEqual([g.kind for g in result["guides"]], ["美食"])
        self.assertIn("护国寺", planner.run.call_args.args[0])
        self.assertEqual(result["day"].attractions, edit.plan.days[0].attractions)

    def test_supplement_reaches_expert_and_plan(self):
        from app.models.schemas import WeatherInfo

        extra = WeatherInfo(
            date=self.req.end_date, source="open-meteo", condition="阴", high=8, low=1
        )
        self.sources["forecast"] = {
            "weather_info": [extra],
            "outside": [],
            "issues": [],
            "checked_at": "2026-12-20T12:00:00+08:00",
        }
        plan = self.pipeline()
        self.assertEqual(plan.weather_info, [extra])
        for role in ("weather", "plan"):
            self.assertIn("open-meteo", self.agents[role].run.call_args.args[0])

    def check(self):
        return checked_plan(json.dumps(self.raw), self.req, [])

    def test_web_contract(self):
        self.assertTrue(page().path.is_file())
        self.assertIn("/api/trip/guides", app.openapi()["paths"])
        self.assertIn("/api/trip/stream", app.openapi()["paths"])
        self.assertIn("/api/memory/trips/{key}", app.openapi()["paths"])
        self.assertIn("/api/memory/profile", app.openapi()["paths"])

    def test_require_key(self):
        with (
            patch.dict(os.environ, LLM_API_KEY=""),
            self.assertRaises(HTTPException) as error,
        ):
            validate(self.req)
        self.assertEqual(error.exception.status_code, 503)

    def test_date_mismatch(self):
        self.req.travel_days = 7
        with (
            patch.dict(
                os.environ,
                LLM_API_KEY="mock",
                AMAP_API_KEY="mock",
                LLM_MODEL_ID="mock",
                LLM_BASE_URL="mock",
            ),
            self.assertRaises(HTTPException) as error,
        ):
            validate(self.req)
        self.assertEqual(error.exception.status_code, 422)

    def test_recalculate(self):
        self.raw["budget"]["total"] = 1
        self.raw["days"][-1]["hotel"] = {"name": "多算一晚", "estimated_cost": 1000}
        plan = self.check()
        self.assertEqual(plan.budget.total, 682)
        self.assertIsNone(plan.days[-1].hotel)
        self.assertEqual(plan.budget_limit, 600)

    def test_negative_fee(self):
        self.raw["days"][0]["meals"][0]["estimated_cost"] = -5
        with self.assertRaises(ValueError):
            self.check()

    def test_reject_wrong_city_and_dates(self):
        self.raw["city"] = "上海"
        with self.assertRaises(ValueError):
            self.check()
        self.raw["city"] = "北京"
        self.raw["days"].reverse()
        with self.assertRaises(ValueError):
            self.check()

    def test_forecast_only_for_trip(self):
        rows = weather_rows(
            [self.forecast, self.forecast, {}, dict(self.forecast, date="1990-01-01")],
            self.req,
        )
        self.assertEqual([r.night_temp for r in rows], [-5])
        self.raw["weather_info"] = [
            {"date": self.req.end_date, "day_weather": "编造天气"}
        ]
        self.assertFalse(self.check().weather_info)

    def test_mcp_formats(self):
        for obj in [
            SimpleNamespace(
                isError=False, structuredContent={"pois": [{"name": "景山"}]}
            ),
            SimpleNamespace(
                isError=False,
                content=[SimpleNamespace(text='{"pois":[{"name":"景山"}]}')],
            ),
        ]:
            self.assertEqual(decode_result(obj, "pois")[0]["name"], "景山")
        self.assertFalse(decode_result(SimpleNamespace(isError=True), "pois"))

    def test_parallel_experts(self):
        barrier = Barrier(3, timeout=3)

        def analyze(_):
            barrier.wait()
            return "会合成功"

        for key in self.sources:
            self.agents[key].run.side_effect = analyze
        plan = self.pipeline()
        self.assertEqual(self.agents["plan"].run.call_args.args[0].count("会合成功"), 3)
        self.assertEqual(plan.trace[-1]["stage"], "verify")

    def test_partial_failure(self):
        self.sources["weather"] = []
        self.agents["hotels"].run.side_effect = RuntimeError("do-not-expose")
        plan = self.pipeline()
        self.agents["weather"].run.assert_not_called()
        self.assertFalse(plan.weather_info)
        self.assertNotIn("do-not-expose", str(plan.trace))
        self.assertIn("示例酒店", self.agents["plan"].run.call_args.args[0])

    def test_local_interests(self):
        from app.agents.workflow import attraction_query

        self.req.preferences = ["美食", "休闲"]
        self.req.free_text_input = "本地人常去的小众地点"
        self.assertNotIn("美食", attraction_query(self.req))
        self.pipeline()
        args = json.loads(self.agents["spots"].run.call_args.args[0])
        self.assertEqual(args["special_requests"], self.req.free_text_input)

    def test_stream_reconnect(self):
        from app.services.planner_stream import StreamingPlanner

        model = StreamingPlanner("instructions")
        model.read = Mock(side_effect=[TimeoutError("sensitive"), "recovered"])
        progress = Mock()
        self.assertEqual(model.run("input", progress), "recovered")
        self.assertNotIn("sensitive", str(progress.call_args))
        self.assertEqual(model.read.call_count, 2)

    def test_stream_failure_message(self):
        from app.services.planner_stream import StreamingPlanner

        model = StreamingPlanner("instructions")
        model.read = Mock(side_effect=ConnectionError("sensitive"))
        self.agents["plan"] = model
        with patch("app.api.routes.trip.get_trip_planner_agent") as factory:
            factory.return_value.plan_trip.side_effect = lambda req, emit: run(
                req, self.agents, emit, lambda *_: self.sources
            )
            last = json.loads(list(events(self.req))[-1])
        self.assertIn("连接中断", last["error"])
        self.assertNotIn("sensitive", str(last))
        self.assertEqual(model.read.call_count, 2)

    def test_repair_once(self):
        self.agents["plan"].run.side_effect = ["bad json", json.dumps(self.raw)]
        self.assertEqual(len(self.pipeline().days), 2)
        self.assertEqual(self.agents["plan"].run.call_count, 2)

    def test_repair_limit(self):
        self.agents["plan"].run.return_value = "bad json"
        with self.assertRaises(ValueError):
            self.pipeline()
        self.assertEqual(self.agents["plan"].run.call_count, 2)

    def test_ndjson(self):
        with patch("app.api.routes.trip.get_trip_planner_agent") as factory:
            factory.return_value.plan_trip.side_effect = lambda req, emit: run(
                req, self.agents, emit, lambda *_: self.sources
            )
            packets = [json.loads(line) for line in events(self.req)]
        self.assertIn("event", packets[0])
        self.assertTrue(packets[-1]["result"]["success"])

    def test_picture_caption(self):
        row = {
            "user": {"username": "example"},
            "urls": {"regular": "https://images.unsplash.com/photo-1"},
            "description": "Temple of Heaven",
        }
        self.assertIsNone(choose([row], "故宫博物院", "Forbidden City"))
        row["description"] = "Forbidden City"
        self.assertTrue(choose([row], "故宫博物院", "Forbidden City"))

    def test_local_preview_does_not_mutate(self):
        edit = Revision(plan=self.raw, index=1, instruction="室内参观")
        old = edit.plan.model_dump()
        result = revise(edit)
        self.assertEqual(edit.plan.model_dump(), old)
        self.assertEqual(result["budget"].total, 672)
        self.assertIsNone(result["day"].hotel)
        self.assertEqual(result["day"].attractions[0].name, "首都博物馆")

    def test_lock_other_meals_and_stops(self):
        self.raw["overall_suggestions"] = "测试"
        edit = Revision(plan=self.raw, index=1, instruction="只改午餐，其他保持不变")
        day = edit.plan.days[1]
        planner = Mock()
        planner.run.return_value = json.dumps(
            dict(
                date=day.date,
                description="不应改动",
                attractions=[],
                meals=[dict(type="lunch", name="面食", estimated_cost=18)],
            )
        )
        result = revise(edit, planner)["day"]
        self.assertEqual(result.attractions, day.attractions)
        self.assertEqual(result.description, day.description)
        self.assertEqual(result.meals[0], day.meals[0])
        self.assertEqual(result.meals[2], day.meals[2])
        self.assertEqual(result.meals[1].name, "面食")

    def test_revise_wrong_day(self):
        for note in ("第二天改室内", "第 3 天改成公园", "第一天和第二天都改"):
            with self.assertRaises(ValueError):
                revise(Revision(plan=self.raw, index=0, instruction=note))

    def test_revise_history_and_locked_fields(self):
        self.raw["overall_suggestions"] = "测试"
        edit = Revision(
            plan=self.raw,
            index=0,
            instruction="晚餐改烤鸭",
            previous=["少走路"],
            original="带父母",
        )
        planner = Mock()
        patch = edit.plan.days[0].model_dump(
            include={"date", "description", "meals", "attractions"}
        )
        patch["meals"][2].update(name="烤鸭", estimated_cost=80)
        planner.run.return_value = json.dumps(patch)
        result = revise(edit, planner)
        sent = json.loads(planner.run.call_args.args[0])
        self.assertEqual(sent["previous"], ["少走路"])
        self.assertEqual(sent["original"], "带父母")
        self.assertNotIn("days", sent)
        self.assertEqual(result["day"].hotel, edit.plan.days[0].hotel)
        self.assertEqual(result["budget"].total, 702)
        self.assertEqual(result["budget"].total_transportation, 40)

    def test_revise_rejects_invalid_patch(self):
        self.raw["overall_suggestions"] = "测试"
        edit = Revision(plan=self.raw, index=0, instruction="少走路")
        patch = edit.plan.days[0].model_dump(
            include={"date", "description", "meals", "attractions"}
        )
        planner = Mock()
        for changes in (
            {"date": edit.plan.end_date},
            {"hotel": None},
            {"meals": []},
            {"attractions": [dict(patch["attractions"][0], ticket_price=-1)]},
            {"attractions": [dict(patch["attractions"][0], name="北海公园")]},
        ):
            planner.run.return_value = json.dumps({**patch, **changes})
            with self.assertRaises(ValueError):
                revise(edit, planner)

    def test_route_fixed_origin(self):
        points = [Location(longitude=x, latitude=0) for x in [0, 2, 1]]
        result = optimize_order(points)
        self.assertEqual(result["order"], (0, 2, 1))
        self.assertAlmostEqual(result["saved_km"], 111.19, delta=0.02)
        with self.assertRaises(HTTPException):
            optimize_order(points * 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)


