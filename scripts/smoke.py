"""Verify Atlas across two starts. Uses a generated demo record only."""
import argparse
import json
from urllib.request import Request, urlopen
from uuid import UUID, uuid4


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8130)
    parser.add_argument("--verify", type=UUID)
    args = parser.parse_args()

    def call(path, method="GET", data=None):
        request = Request(f"http://127.0.0.1:{args.port}{path}", method=method,
                          data=json.dumps(data).encode() if data is not None else None,
                          headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=10) as response:
            return json.load(response) if path != "/" else response.read()

    if call("/health")["status"] != "healthy" or b"/assets/" not in call("/"):
        raise RuntimeError("Frontend or health check failed")
    key = args.verify or uuid4()
    route = f"/api/memory/trips/{key}"
    marker = f"atlas-smoke-{key}"
    if args.verify:
        record = call(route)
        if (record["version"] != 1 or record["plan"]["budget"]["total"] != 682
                or record["plan"]["originalPreferences"] != marker):
            raise RuntimeError("Demo did not persist")
        call(route + "?version=1", "DELETE")
        print("Saved demo verified and deleted")
    else:
        results = call("/api/trip/guides", "POST", {"city": "武汉", "note": "热干面"})
        if not results or "热干面" not in results[0]["title"]:
            raise RuntimeError("Guide search failed")
        demo = call("/api/demo")
        demo["originalPreferences"] = marker
        call(route + "?version=0", "PUT", demo)
        print(key)


if __name__ == "__main__":
    main()
