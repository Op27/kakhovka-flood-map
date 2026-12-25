"""Download OpenStreetMap health and education facilities as they were on 5 June 2023 (the day before the
breach) through the ohsome API (HeiGIT, OSM full-history). The HOT exports on HDX are a 2026 snapshot, so
they are kept only as a reference; the analysis uses this 2023 snapshot.

Input : none (study-area box below)
Output: data/raw/osm_ohsome_20230605/{health,education}.geojson  (polygon features returned as centroids)
        data/raw/osm_ohsome_20230605/request_log.csv

Two POST requests in total; files already on disk are reused. The run stops on HTTP 403/429 (no retries).
Licence: © OpenStreetMap contributors, ODbL.

Usage:
    python scripts/03_download_osm_2023.py
"""
from __future__ import annotations

import csv
import pathlib
import sys
import time
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "osm_ohsome_20230605"
API = "https://api.ohsome.org/v1/elements/centroid"
USER_AGENT = "kakhovka-flood-map/0.1 (personal non-commercial portfolio project)"
BBOX = "31.90,46.20,33.80,47.30"  # lower Dnipro, Mykolaiv to Nova Kakhovka
TIME = "2023-06-05"
QUERIES = {
    "health": "(amenity in (hospital, clinic, doctors) or healthcare in (hospital, clinic, doctor, centre)) "
              "and (geometry:point or geometry:polygon)",
    "education": "amenity in (school, kindergarten, college, university) and (geometry:point or geometry:polygon)",
}


def main() -> None:
    import requests

    OUT.mkdir(parents=True, exist_ok=True)
    log = []
    for name, flt in QUERIES.items():
        dest = OUT / f"{name}.geojson"
        if dest.exists():
            print(f"{name}: already present")
            continue
        resp = requests.post(API, data={"bboxes": BBOX, "time": TIME, "filter": flt, "properties": "tags"},
                             headers={"User-Agent": USER_AGENT}, timeout=300)
        if resp.status_code in (403, 429):
            sys.exit(f"HTTP {resp.status_code} from ohsome - stopping. Check the cause before running again.")
        resp.raise_for_status()
        dest.write_bytes(resp.content)
        n = resp.text.count('"type":"Feature"') or resp.text.count('"type" : "Feature"')
        print(f"{name}: {len(resp.content) / 1e6:.1f} MB, ~{n} features")
        log.append({"name": name, "url": API, "bboxes": BBOX, "time": TIME, "filter": flt,
                    "requested_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "status": resp.status_code})
        time.sleep(3)
    if log:
        with open(OUT / "request_log.csv", "a", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(log[0]))
            if f.tell() == 0:
                w.writeheader()
            w.writerows(log)


if __name__ == "__main__":
    main()
