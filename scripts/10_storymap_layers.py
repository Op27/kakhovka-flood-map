"""Layers for ArcGIS StoryMaps (free account: every file under 1,000 features, small GeoJSON).

Input : data/processed/base.gpkg, outputs/tables/exposure_by_hromada.csv, affected_structures_by_area.csv
Output: outputs/storymap/layers/
          flood_<product>.geojson      one file per UNOSAT product, one feature each, simplified to 30 m
          normal_water.geojson         pre-flood water, 3-5 June 2023 (1)
          banks.geojson                right / left bank (2)
          hromadas_flooded.geojson     hromadas with flooded land + estimates (15)
          places.geojson               dam and towns used in the text (8)
          affected_structures_areas.geojson  UNOSAT analysed areas with structure counts (7)
          README.md                    sources, licences, field list
Coordinates EPSG:4326. UNOSAT-derived layers are shared under CC BY-SA (same terms as the source).

Usage:
    python scripts/10_storymap_layers.py
"""
from __future__ import annotations

import pathlib

import geopandas as gpd
import pandas as pd
import pyogrio

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = ROOT / "data" / "processed" / "base.gpkg"
TAB = ROOT / "outputs" / "tables"
OUT = ROOT / "outputs" / "storymap" / "layers"
UNOSAT = f"/vsizip/{(ROOT / 'data/raw/unosat_fl20230606ukr/FL20230606UKR_gdb.zip').as_posix()}/FL20230606UKR.gdb"
UTM, WGS = "EPSG:32636", "EPSG:4326"
TOWNS = ["Kherson", "Nova Kakhovka", "Kakhovka", "Oleshky", "Hola Prystan", "Beryslav", "Snihurivka"]
AOIS = {
    "Nova Kakhovka dam area, 6 June": "SkySat_20230606_AnalysisExtent_NK_Dam",
    "Kherson City, 7 June": "WV3_20230607_AreaOfInterest_KhersonCityBoundary",
    "Antonivka and Dachi, 7 June": "WV3_20230607_AreaOfInterest_Antonivka_DachiCity_Boundary",
    "Oleshky City, 7 June": "WV3_20230607_AreaOfInterest_OleshkyCity_Boundary",
    "Solontsi and Pidlisne, 7 June": "WV3_20230607_AreaOfInterest_Solontsi_PidlisneVillages",
    "Kardashynka and Kokhany, 7 June": "WV3_20230607_AreaOfInterest_Kardashynka_Kokhany",
    "Hola Prystan, 8 June": "WV3_20230608_AreaOfInterest_HolaPrystan",
}


def L(name):
    return pyogrio.read_dataframe(BASE, layer=name)


def simplify(gdf, m=20):
    g = gdf.to_crs(UTM)
    g["geometry"] = g.geometry.simplify(m, preserve_topology=True)
    return g.to_crs(WGS)


def write(gdf, name):
    assert len(gdf) <= 1000, name
    path = OUT / f"{name}.geojson"
    if path.exists():
        path.unlink()
    pyogrio.write_dataframe(gdf.to_crs(WGS), path, driver="GeoJSON", layer_options={"COORDINATE_PRECISION": 5})
    print(f"{name:<28} {len(gdf):>4} features  {path.stat().st_size / 1e6:5.2f} MB")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    fl = L("flood_by_date")
    fl["area_km2"] = (fl.to_crs(UTM).area / 1e6).round(1)
    fl["source"] = "UNOSAT FL20230606UKR (CC BY-SA)"
    fl = simplify(fl[["product", "date", "sensor", "area_km2", "source", "geometry"]], 30)
    for old in OUT.glob("flood_*.geojson"):
        old.unlink()
    for _, r in fl.iterrows():
        write(gpd.GeoDataFrame([r], crs=WGS), f"flood_{r['product']}")
    w = L("reference_water")
    w["source"] = "UNOSAT, Sentinel-2 3-5 June 2023 (CC BY-SA)"
    write(simplify(w[["source", "geometry"]], 30), "normal_water")
    b = L("banks")
    b["label"] = b["bank"].map({"right": "Right bank (under Government control in June 2023)",
                                "left": "Left bank (under Russian military control in June 2023)"})
    write(simplify(b[["bank", "label", "geometry"]], 50), "banks")
    ex = pd.read_csv(TAB / "exposure_by_hromada.csv")
    h = L("adm3").merge(ex[["adm3_pcode", "flooded_km2", "estimate_low", "estimate_mid", "estimate_high"]], on="adm3_pcode")
    h["estimate_range"] = h["estimate_low"].map("{:,.0f}".format) + "-" + h["estimate_high"].map("{:,.0f}".format)
    write(simplify(h[["adm3_pcode", "adm3_name", "adm2_name", "adm1_name", "bank", "flooded_km2", "estimate_low",
                      "estimate_mid", "estimate_high", "estimate_range", "geometry"]], 50), "hromadas_flooded")
    caps = pyogrio.read_dataframe(
        f"/vsizip/{(ROOT / 'data/raw/cod_ab_ukr/ukr_admin_boundaries.gdb.zip').as_posix()}/ukr_admin_boundaries.gdb",
        layer="ukr_admincapitals", bbox=(31.9, 46.2, 33.8, 47.3))
    caps = caps[caps["name"].isin(TOWNS)].drop_duplicates("name")[["name", "geometry"]].assign(kind="town")
    dam = L("dam").iloc[[0]][["geometry"]].assign(name="Kakhovka Dam (destroyed 6 June 2023)", kind="dam")
    write(pd.concat([dam, caps], ignore_index=True), "places")
    s = pd.read_csv(TAB / "affected_structures_by_area.csv").set_index("area")
    rows = []
    for label, lyr in AOIS.items():
        a = pyogrio.read_dataframe(UNOSAT, layer=lyr).set_crs(WGS, allow_override=True)
        rows.append({"area": label, "bank": s.loc[label, "bank"], "affected_structures": int(s.loc[label, "structures"]),
                     "source": "UNOSAT FL20230606UKR (CC BY-SA)", "geometry": a.union_all()})
    write(simplify(gpd.GeoDataFrame(rows, crs=WGS), 10), "affected_structures_areas")


if __name__ == "__main__":
    main()
