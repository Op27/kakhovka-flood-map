"""Estimated people living in the land flooded between 6 and 9 June 2023, by hromada and bank.

Input : data/processed/base.gpkg (flood_by_date [cumulative_0606_0609], adm3 with bank, kontur_20220630, kontur_20231101)
Output: outputs/tables/exposure_by_hromada.csv   one row per hromada with flooded land
        outputs/tables/exposure_summary.csv      right bank / left bank / total

Method (all areas in EPSG:32636):
  area-weighted  - each 400 m hexagon's population x (share of the hexagon that is flooded, split by hromada).
                   Assumes people are spread evenly inside a hexagon. This is the reported estimate.
  hexagon-touch  - full population of every hexagon that touches the flood (split by hromada by area):
                   people living in or right next to flooded land. Sensitivity only - in Kherson city a
                   hexagon that is barely touched counts in full, so this runs far above the other figures.
  Both are run on two Kontur releases (30 Jun 2022, 1 Nov 2023). Neither release reflects the large
  displacement since February 2022, so the figures describe where people were registered/modelled, not
  who was present on 6 June 2023.
  Reported range: estimate_low / estimate_high = the two area-weighted values; estimate_mid = their mean
  (used only to shade the map). Compare with UNOSAT: "~110,000 potentially exposed or living close to
  flooded areas" (WorldPop 2020), a wider definition.

Usage:
    python scripts/06_exposure_by_hromada.py
"""
from __future__ import annotations

import pathlib

import geopandas as gpd
import pandas as pd
import pyogrio

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = ROOT / "data" / "processed" / "base.gpkg"
OUT = ROOT / "outputs" / "tables" / "exposure_by_hromada.csv"
SUMMARY = ROOT / "outputs" / "tables" / "exposure_summary.csv"
UTM = "EPSG:32636"
RELEASES = ("20220630", "20231101")


def layer(name: str) -> gpd.GeoDataFrame:
    return pyogrio.read_dataframe(BASE, layer=name).to_crs(UTM)


def estimate(hexes: gpd.GeoDataFrame, flood, adm3: gpd.GeoDataFrame) -> pd.DataFrame:
    hexes = hexes.copy()
    hexes["hex_m2"] = hexes.area
    pieces = gpd.overlay(hexes, adm3[["adm3_pcode", "geometry"]], how="intersection", keep_geom_type=True)
    pieces["piece_share"] = pieces.area / pieces["hex_m2"]
    touching = pieces[pieces.intersects(flood)].copy()
    touching["flood_share"] = touching.intersection(flood).area / touching["hex_m2"]
    touching["pop_area_weighted"] = touching["population"] * touching["flood_share"]
    # hexagon-touch: a hexagon that touches the flood counts in full, split between hromadas by area
    touched_h3 = set(touching["h3"])
    full = pieces[pieces["h3"].isin(touched_h3)].copy()
    full["pop_hex_touch"] = full["population"] * full["piece_share"]
    a = touching.groupby("adm3_pcode")["pop_area_weighted"].sum()
    b = full.groupby("adm3_pcode")["pop_hex_touch"].sum()
    return pd.concat([a, b], axis=1).fillna(0)


def main() -> None:
    flood_gdf = layer("flood_by_date")
    flood = flood_gdf.loc[flood_gdf["product"] == "cumulative_0606_0609"].geometry.iloc[0]
    adm3 = layer("adm3")
    flooded = adm3[adm3.intersects(flood)].copy()
    flooded["flooded_km2"] = flooded.intersection(flood).area / 1e6
    flooded["hromada_km2"] = flooded.area / 1e6

    table = flooded[["adm3_pcode", "adm3_name", "adm2_name", "adm1_name", "bank", "flooded_km2", "hromada_km2"]].set_index("adm3_pcode")
    for rel in RELEASES:
        est = estimate(layer(f"kontur_{rel}"), flood, adm3)
        table[f"pop_area_weighted_kontur{rel}"] = est["pop_area_weighted"]
        table[f"pop_hex_touch_kontur{rel}"] = est["pop_hex_touch"]
    table = table.fillna(0)
    aw = [f"pop_area_weighted_kontur{r}" for r in RELEASES]
    ht = [f"pop_hex_touch_kontur{r}" for r in RELEASES]
    table["estimate_low"] = table[aw].min(axis=1)
    table["estimate_mid"] = table[aw].mean(axis=1)
    table["estimate_high"] = table[aw].max(axis=1)
    table["flooded_share_pct"] = 100 * table["flooded_km2"] / table["hromada_km2"]
    table = table[table["flooded_km2"] >= 0.01].sort_values("estimate_mid", ascending=False)

    out = table.reset_index()
    num = out.select_dtypes("number").columns
    out[num] = out[num].round(1)
    pop_cols = aw + ht + ["estimate_low", "estimate_mid", "estimate_high"]
    out[pop_cols] = out[pop_cols].round(-1).astype(int)  # nearest 10: these are model estimates
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False, encoding="utf-8")

    summ = table.groupby("bank")[["flooded_km2"] + aw + ht].sum()
    summ["estimate_low"], summ["estimate_high"] = summ[aw].min(axis=1), summ[aw].max(axis=1)
    summ["estimate_mid"] = summ[aw].mean(axis=1)
    summ.loc["total"] = summ[["flooded_km2"] + aw + ht].sum()
    summ.loc["total", "estimate_low"] = summ.loc["total", aw].min()
    summ.loc["total", "estimate_high"] = summ.loc["total", aw].max()
    summ.loc["total", "estimate_mid"] = summ.loc["total", aw].mean()
    summ["hromadas_with_flooding"] = table.groupby("bank").size().reindex(summ.index)
    summ.loc["total", "hromadas_with_flooding"] = len(table)
    summ = summ.reset_index()
    summ["flooded_km2"] = summ["flooded_km2"].round(1)
    summ[pop_cols] = summ[pop_cols].round(-2).astype(int)  # nearest 100 for headline totals
    summ.to_csv(SUMMARY, index=False, encoding="utf-8")
    pd.set_option("display.width", 220)
    print(out[["adm3_name", "bank", "flooded_km2", "estimate_low", "estimate_mid", "estimate_high"]].to_string(index=False))
    print(summ.to_string(index=False))


if __name__ == "__main__":
    main()
