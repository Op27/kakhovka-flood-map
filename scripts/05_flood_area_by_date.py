"""Flooded area per UNOSAT product, our measurement against UNOSAT's own figures.

Input : data/processed/base.gpkg (flood_by_date, analysis_extent, cloud_mask, reference_water, banks)
        banks = hromadas dissolved by bank, so right + left = total flooded area inside the hromadas
        data/processed/unosat_reported_figures.csv (areas stated in the HDX descriptions)
Output: outputs/tables/flood_area_by_date.csv

Areas are computed in EPSG:32636 (UTM 36N). UNOSAT flood layers already exclude pre-flood water; the
`overlap_reference_water_km2` column checks that. Products differ in sensor, resolution and coverage, so
each row also reports how much of the 6-9 June cumulative flood zone the product could see
(inside its analysis extent and not under cloud): a product that saw only part of the zone gives a
lower bound, not a like-for-like change.

Usage:
    python scripts/05_flood_area_by_date.py
"""
from __future__ import annotations

import pathlib

import geopandas as gpd
import pandas as pd
import pyogrio

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = ROOT / "data" / "processed" / "base.gpkg"
REPORTED = ROOT / "data" / "processed" / "unosat_reported_figures.csv"
OUT = ROOT / "outputs" / "tables" / "flood_area_by_date.csv"
UTM = "EPSG:32636"
# product -> HDX dataset whose description states the flooded area (see unosat_reported_figures.csv)
STATED = {
    "s3_0606": "73dd0b08-fd67-4b6b-a23d-fa243bf0efcb",
    "modis_0607": "3ccddfc2-c6a1-4b1b-994e-3e4cbff2cbad",
    "cumulative_0606_0609": "e494b9c6-d6bf-4a09-9251-b5a87b1ecf4f",
    "s2_0613": "c3061b38-f191-49fc-b9fc-cbf65a922bfa",
    "s1_0621": "5096e981-2c00-437f-aae8-33b4e95e8ba2",
}


def layer(name: str) -> gpd.GeoDataFrame:
    return pyogrio.read_dataframe(BASE, layer=name).to_crs(UTM)


def km2(geom) -> float:
    return round(geom.area / 1e6, 1)


def main() -> None:
    flood, ext, cloud = layer("flood_by_date"), layer("analysis_extent"), layer("cloud_mask")
    ref = layer("reference_water").geometry.union_all()
    banks = layer("banks").set_index("bank").geometry
    rep = pd.read_csv(REPORTED)
    rep = rep[rep["unit"] == "km2"]
    zone = flood.loc[flood["product"] == "cumulative_0606_0609"].geometry.iloc[0]

    rows = []
    for _, r in flood.iterrows():
        g = r.geometry
        e = ext.loc[ext["product"] == r["product"]]
        c = cloud.loc[cloud["product"] == r["product"]]
        seen = e.geometry.iloc[0] if len(e) else None
        if seen is not None and len(c):
            seen = seen.difference(c.geometry.iloc[0])
        stated = rep[rep["source_url"].str.endswith(STATED.get(r["product"], "none"))]
        stated = stated[stated["figure"].str.contains("flooded|flooded|still flooded", case=False)]
        rows.append({
            "product": r["product"], "date": r["date"], "sensor": r["sensor"],
            "flooded_km2_ours": km2(g),
            "flooded_km2_unosat_attribute": round(r["unosat_area_ha"] / 100, 1),
            "flooded_km2_unosat_stated": stated["value"].iloc[0] if len(stated) else "",
            "stated_source_url": stated["source_url"].iloc[0] if len(stated) else "",
            "right_bank_km2": km2(g.intersection(banks["right"])),
            "left_bank_km2": km2(g.intersection(banks["left"])),
            "left_bank_share_pct": round(100 * g.intersection(banks["left"]).area / g.area, 0),
            "overlap_reference_water_km2": km2(g.intersection(ref)),
            "analysis_extent_km2": km2(e.geometry.iloc[0]) if len(e) else "",
            "cloud_km2": km2(c.geometry.iloc[0]) if len(c) else 0,
            "cumulative_zone_observed_pct": round(100 * zone.intersection(seen).area / zone.area, 0) if seen is not None else "",
            "source_layer": r["source_layer"],
        })
    df = pd.DataFrame(rows)
    df["note"] = ""
    df.loc[df["product"] == "modis_0607", "note"] = (
        "MODIS (250 m) flood product; layer extent is larger than the 288 km2 UNOSAT stated for the area "
        "downstream of the dam - the stated value covers a smaller area; no analysis-extent layer supplied")
    df.loc[df["product"] == "iceye_0607", "note"] = "radar, covers only the analysed area around the river (see analysis_extent_km2)"
    df.loc[df["product"] == "s2_0608", "note"] = "attribute date 2023-06-09 although layer name says 8 June"
    df.loc[df["product"] == "s2_0613", "note"] = ("part of the flood zone was under cloud or outside the image on 13 June: "
                                                  "treat as a lower bound")
    df.loc[df["product"] == "cumulative_0606_0609", "note"] = "maximum extent seen on any image 6-9 June"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False, encoding="utf-8")
    print(df.drop(columns=["source_layer", "stated_source_url", "note"]).to_string(index=False))


if __name__ == "__main__":
    main()
