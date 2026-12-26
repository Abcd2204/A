"""Check the optional retrospective labels. Do not trade from these labels."""
from datetime import date
import json
from pathlib import Path
from time import sleep
from urllib.error import URLError
from urllib.request import urlopen


def check():
    config = json.loads(Path("config/prop/macro-days-v1.json").read_text())
    for kind, url in config["sources"].items():
        try:
            root = url.split("/", 3)[2]
            if root not in {"www.bls.gov", "www.federalreserve.gov"} or not url.startswith("https://"):
                raise ValueError("Unknown host")
            with urlopen("https://" + root + "/", timeout=10) as response:
                if response.status != 200:
                    raise OSError("Preflight failed")
            sleep(1)
            with urlopen(url, timeout=15) as response:
                source = response.read(4_000_000).decode("utf-8", errors="replace").lower()
            missing = []
            for value in config["dates"][kind]:
                d = date.fromisoformat(value)
                prefix = "cpi_" if kind == "cpi" else "empsit_"
                key = (d.strftime("monetary%Y%m%d") if kind == "fomc"
                       else prefix + d.strftime("%m%d%Y"))
                if key not in source:
                    missing.append(value)
            print("EVENTS", kind, "missing archive links", json.dumps(missing))
        except (OSError, URLError) as error:
            print("EVENTS", kind, "unconfirmed", type(error).__name__, getattr(error, "code", None))


if __name__ == "__main__":
    check()
