"""Bounded, read-only search for licensed intraday data. No trading APIs."""
import json
from time import sleep
from urllib.parse import urlencode
from urllib.request import urlopen


def main():
    base = "https://www.kaggle.com/"
    with urlopen(base, timeout=10) as response:
        if response.status != 200:
            raise RuntimeError("No network access")
    for query in ["MES futures", "MNQ futures", "ES futures minute", "NQ futures minute"]:
        sleep(1)
        url = base + "api/v1/datasets/list?" + urlencode({"search": query})
        with urlopen(url, timeout=15) as response:
            if "json" not in response.headers.get("Content-Type", ""):
                print("Metadata unavailable", response.status)
                break
            rows = json.load(response)
        print("SEARCH", query, len(rows))
        for row in rows[:12]:
            print("CATALOG", json.dumps({k: row.get(k) for k in
                  ["ref", "licenseName", "totalBytes", "currentVersionNumber", "title"]}))


if __name__ == "__main__":
    main()
