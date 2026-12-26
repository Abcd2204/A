"""Check restricted date coverage and file integrity, without publishing raw bars."""
import csv
import hashlib
import io
import json
import zipfile
from urllib.request import urlopen
from time import sleep

SLUG = "tgtanalytics/nq-futures-1min-bar-2022-2025"
CSV = "Dataset_NQ_1min_2022_2025.csv"


def download():
    base = "https://www.kaggle.com/"
    with urlopen(base, timeout=15) as resp:
        if resp.status != 200:
            raise RuntimeError("Data host unavailable")
    with urlopen(base + "api/v1/datasets/view/" + SLUG, timeout=20) as resp:
        metadata = json.load(resp)
    if metadata["licenseName"] != "CC0: Public Domain" or metadata["currentVersionNumber"] != 1:
        raise ValueError("Review source terms or version before using this source")
    sleep(1)
    url = base + "api/v1/datasets/download/" + SLUG + "?datasetVersionNumber=1"
    with urlopen(url, timeout=90) as resp:
        raw = resp.read(25000001)
    if len(raw) > 25000000:
        raise ValueError("Unexpected archive size")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if archive.getinfo(CSV).file_size != 72522264:
            raise ValueError("Unexpected size")
        return archive.read(CSV)


def inspect():
    data = download()
    print("HASH",hashlib.sha256(data).hexdigest())
    stream = csv.reader(io.TextIOWrapper(io.BytesIO(data),encoding="utf-8-sig"))
    print("COLUMNS",json.dumps(next(stream)))
    for i,row in enumerate(stream):
        if i in (0,1,10000,70000,900000):
            print("TIMELABEL",i,json.dumps(row[0][:30]))
    print("RECORDS",i+1)


if __name__ == "__main__":
    inspect()
