"""Check the public source and quote convention for a research-only proxy."""
import json
import re
from html import unescape
from time import sleep
from urllib.request import urlopen

BASE = "https://www.kaggle.com/api/v1/datasets/"
PUBLIC = ["tgtanalytics/nq-futures-1min-bar-2022-2025",
          "tzamrik/the-bold-play-that-passes-the-funded-challeng-data"]


def main():
    with urlopen("https://www.kaggle.com/", timeout=15) as resp:
        if resp.status != 200:
            raise RuntimeError("Data host unavailable")
    for name in PUBLIC:
        for op in ("view", "list"):
            sleep(1)
            with urlopen(BASE + op + "/" + name, timeout=20) as resp:
                data = json.load(resp)
            if op == "view":
                print("SOURCE", name, json.dumps([data["licenseName"],data["currentVersionNumber"],
                       data["description"][:2800]]))
            else:
                print("FILES", json.dumps([(x["name"], x["totalBytes"]) for x in data["datasetFiles"][:12]]))
    # Confirm exchange specifications at the original source where reachable.
    try:
        with urlopen("https://www.cmegroup.com/", timeout=12) as resp:
            if resp.status != 200:
                return
        url = "https://www.cmegroup.com/markets/equities/nasdaq/micro-e-mini-nasdaq-100.html"
        with urlopen(url, timeout=12) as resp:
            html = unescape(resp.read().decode("utf8","replace"))
        for v in re.findall(r".{0,30}(?:\$2 x|\$2 times|0\.25 index|\$2 multiplied).{0,100}",html,re.I)[:3]:
            print("SPEC",json.dumps(v))
    except OSError as exc:
        print("CME website unavailable", type(exc).__name__)


if __name__ == "__main__":
    main()
