"""Offline contract and regression suite. No live API calls."""

import json
import os
import unittest
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.agents.workflow import checked_plan, decode_result, run, weather_rows
from app.api.routes.trip import events, optimize_order, validate
from app.models.schemas import Location, TripRequest
from app.services import nearby
from app.services.unsplash_service import choose
from fastapi import HTTPException
from local_app import app, demo, page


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

    def check(self):
        return checked_plan(json.dumps(self.raw), self.req, [])

    def test_web_contract(self):
        self.assertTrue(page().path.is_file())
        self.assertIn("/api/trip/stream", app.openapi()["paths"])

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

    def test_route_fixed_origin(self):
        points = [Location(longitude=x, latitude=0) for x in [0, 2, 1]]
        result = optimize_order(points)
        self.assertEqual(result["order"], (0, 2, 1))
        self.assertAlmostEqual(result["saved_km"], 111.19, delta=0.02)
        with self.assertRaises(HTTPException):
            optimize_order(points * 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
