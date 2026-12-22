"""Measure local HTTP endpoints using an ephemeral listener and database."""
import argparse
import json
import math
import platform
import socket
import sys
import tempfile
import threading
import time
from http.client import HTTPConnection
from pathlib import Path
from uuid import uuid4

import uvicorn
from local_app import app
from app.api.routes import memory


def run(port, samples):
    conn = HTTPConnection("127.0.0.1", port, timeout=10)

    def request(method, path, data=None):
        conn.request(method, path, data, {"Content-Type": "application/json"})
        response = conn.getresponse()
        raw = response.read()
        if response.status != 200:
            raise RuntimeError(f"{path}: HTTP {response.status}")
        return raw

    try:
        demo = request("GET", "/api/demo")
        if json.loads(demo)["budget"]["total"] != 682:
            raise ValueError("Unexpected demo")
        path = "/api/memory/trips/" + str(uuid4())
        request("PUT", path + "?version=0", demo)
        cases = [
            ("demo", "GET", "/api/demo", None),
            ("guides", "POST", "/api/trip/guides", json.dumps(
                {"city": "青岛", "note": "有什么好吃的"})),
            ("read", "GET", path, None),
            ("write", "PUT", path + "?version={}", demo),
        ]
        result = {}
        for label, method, url, body in cases:
            values = []
            for i in range(1, samples + 11):
                endpoint = url.format(i)
                start = time.perf_counter_ns()
                raw = request(method, endpoint, body)
                elapsed = (time.perf_counter_ns() - start) / 1e6
                data = json.loads(raw)
                if label == "guides" and (not data or data[0]["kind"] != "美食"):
                    raise ValueError("Incorrect retrieval")
                if label == "write" and data["version"] != i+1:
                    raise ValueError("Version mismatch")
                if label == "read" and data["plan"]["budget"]["total"] != 682:
                    raise ValueError("Incorrect saved budget")
                if i > 10:
                    values.append(elapsed)
            values.sort()
            result[label] = {
                f"p{p}_ms": round(values[math.ceil(samples*p/100)-1], 3)
                for p in (50, 95)
            }
        return result
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=int, default=100)
    args = parser.parse_args()
    if not 20 <= args.samples <= 2000:
        parser.error("Use 20 to 2000 samples")
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        memory.DB = Path(tmp) / "test.sqlite3"
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(
            app, log_level="error", access_log=False, lifespan="off", loop="asyncio"))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        worker.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(0.05)
            else:
                raise RuntimeError("HTTP server did not start")
            report = dict(samples=args.samples, warmup=10, python=platform.python_version(),
                          os=sys.platform, latency=run(port, args.samples))
        finally:
            server.should_exit = True
            worker.join(10)
    output = Path(__file__).resolve().parents[1] / "reports" / "http.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf8")
    print(output.read_text(encoding="utf8"))


if __name__ == "__main__":
    main()
