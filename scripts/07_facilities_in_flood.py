"""Health facilities and schools inside the land flooded between 6 and 9 June 2023, by hromada and bank.

Input : data/processed/base.gpkg (flood_by_date [cumulative_0606_0609], adm3, osm_health_2026, osm_education_2026)
Output: outputs/tables/facilities_in_flood.csv   one row per hromada with at least one facility in the flood, plus totals

PROVISIONAL: the only OSM data on hand is the HOT export of 2 Nov 2026. It may list facilities built or
mapped after June 2023 and miss ones destroyed by the flood. The 5 June 2023 snapshot (scripts/03, ohsome
API) returned HTTP 403 and was not retried. Re-run this script when a 2023 snapshot is available; until
then use the counts as an indication only, and do not map the points (CLAUDE.md: maps use 2023 data only).
Definitions: health = amenity hospital/clinic/doctors or healthcare hospital/clinic/doctor/centre;
education = amenity school/kindergarten/college/university. Polygons are counted at a representative point.

Usage:
    python scripts/07_facilities_in_flood.py
"""
from __future__ import annotations

import pathlib

import geopandas as gpd
import pandas as pd
import pyogrio

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = ROOT / "data" / "processed" / "base.gpkg"
OUT = ROOT / "outputs" / "tables" / "facilities_in_flood.csv"
SOURCE = "OpenStreetMap (HOT export, 2 Nov 2026) - provisional"


def layer(name: str) -> gpd.GeoDataFrame:
    return pyogrio.read_dataframe(BASE, layer=name)


def main() -> None:
    fl = layer("flood_by_date")
    flood = fl.loc[fl["product"] == "cumulative_0606_0609"].geometry.iloc[0]
    adm3 = layer("adm3")[["adm3_pcode", "adm3_name", "bank", "geometry"]]
    counts = []
    for kind in ("health", "education"):
        pts = layer(f"osm_{kind}_2026")
        inside = pts[pts.within(flood)]
        j = gpd.sjoin(inside, adm3, predicate="within", how="left")
        c = j.groupby("adm3_pcode").size().rename(f"{kind}_in_flood")
        if kind == "education":
            for am in ("school", "kindergarten"):
                counts.append(j[j["amenity"] == am].groupby("adm3_pcode").size().rename(f"{am}s_in_flood"))
        counts.append(c)
        print(f"{kind}: {len(inside)} of {len(pts)} points in the study area are inside the flood")
    table = pd.concat(counts, axis=1).fillna(0).astype(int)
    table = adm3.drop(columns="geometry").set_index("adm3_pcode").join(table, how="inner").reset_index()
    cols = ["health_in_flood", "education_in_flood", "schools_in_flood", "kindergartens_in_flood"]
    for c in cols:
        if c not in table:
            table[c] = 0
    table = table.sort_values(["bank", "adm3_name"])
    tot = table.groupby("bank")[cols].sum().reset_index()
    tot["adm3_pcode"], tot["adm3_name"] = "", "TOTAL " + tot["bank"] + " bank"
    allrow = pd.DataFrame([{"adm3_pcode": "", "adm3_name": "TOTAL", "bank": "both", **table[cols].sum().to_dict()}])
    out = pd.concat([table, tot, allrow], ignore_index=True)[["adm3_pcode", "adm3_name", "bank"] + cols]
    out["source"] = SOURCE
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False, encoding="utf-8")
    print(out.drop(columns="source").to_string(index=False))


if __name__ == "__main__":
    main()
