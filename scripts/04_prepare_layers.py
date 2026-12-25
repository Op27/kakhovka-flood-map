"""Cut every input down to the lower Dnipro study area and save it in one GeoPackage (EPSG:4326).

Input : data/raw/unosat_fl20230606ukr/FL20230606UKR_gdb.zip
        data/raw/cod_ab_ukr/ukr_admin_boundaries.gdb.zip
        data/raw/kontur_population_ukr/kontur_population_UA_{20220630,20231101}.gpkg.gz
        data/raw/osm_health_ukr/*.zip, data/raw/osm_education_ukr/*.zip   (HOT export, Nov 2026 - provisional)
Output: data/processed/base.gpkg with layers
          adm1, adm2, adm3            COD-AB units touching the study area; adm3 gets a `bank` column
          places                      hromada centres (COD-AB admin capitals) for labels
          banks                       right / left bank = hromadas dissolved by their bank (incl. river and islands)
          river_corridor              UNOSAT Dnipro river-bank polygon (river, floodplain, islands; for maps)
          flood_by_date               one dissolved polygon per UNOSAT flood product (see FLOOD below)
          analysis_extent, cloud_mask matching extents / clouds per product
          reference_water             pre-flood water (Sentinel-2, 3-5 June 2023)
          dam                         Nova Kakhovka dam point (UNOSAT POI)
          kontur_20220630, kontur_20231101   400 m H3 population hexagons in the study area
          osm_health_2026, osm_education_2026 facilities as points (polygons -> representative points)
        outputs/tables/hromada_bank_list.csv    right/left bank of each hromada, for the author to check
        data/interim/kontur_*.gpkg              decompressed copies (cache)

Bank split: land = study box minus the pre-flood water mask buffered by 250 m (the buffer closes the dam
wall and bridge remains so the river separates the two sides). The land piece that holds Kherson city is
the right bank, the piece holding Oleshky is the left bank; each hromada takes the side with most of its
area. "Right/left bank" is geography (direction of flow); in June 2023 the right bank was under
Government control and the left bank under Russian military control (UN wording).

Usage:
    python scripts/04_prepare_layers.py
"""
from __future__ import annotations

import gzip
import pathlib
import shutil
import zipfile

import geopandas as gpd
import pandas as pd
import pyogrio
from shapely.geometry import box

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
INTERIM = ROOT / "data" / "interim"
OUT = ROOT / "data" / "processed" / "base.gpkg"
BANK_LIST = ROOT / "outputs" / "tables" / "hromada_bank_list.csv"
UNOSAT = f"/vsizip/{(RAW / 'unosat_fl20230606ukr' / 'FL20230606UKR_gdb.zip').as_posix()}/FL20230606UKR.gdb"
COD = f"/vsizip/{(RAW / 'cod_ab_ukr' / 'ukr_admin_boundaries.gdb.zip').as_posix()}/ukr_admin_boundaries.gdb"
BBOX = (31.90, 46.20, 33.80, 47.30)
WGS84, UTM = "EPSG:4326", "EPSG:32636"
RIGHT_REF, LEFT_REF = (32.62, 46.64), (32.71, 46.62)  # Kherson city centre, Oleshky centre (lon, lat)

# (product id, date label, sensor, flood layer, analysis-extent layer, cloud layer)
FLOOD = [
    ("s3_0606", "2023-06-06", "Sentinel-3", "ST3_20230606_FloodExtent_KhersonskaOblast_UKR",
     "ST3_20230606_AnalysisExtent_KhersonskaOblast_UKR", "ST3_20230606_CloudObstructionKhersonskaOblast_UKR"),
    ("modis_0607", "2023-06-07", "MODIS (NRT flood product)", "MODIS_AquaTerra_20230607_FloodExtent_NK_Dam", None, None),
    ("iceye_0607", "2023-06-07", "ICEYE (radar)", "ICEYE_20230607_FloodExtent_KhersonskaOblast_UKR",
     "ICEYE_20230607_AnalysisExtent_KhersonskaOblast_UKR", None),
    ("s2_0608", "2023-06-08", "Sentinel-2", "ST2_20230608_FloodExtent_KhersonskarOblast_UKR",
     "ST3_20230609_ST2_20230608_AnalysisExtent_KhersonskaOblast_UKR", None),
    ("s3_0609", "2023-06-09", "Sentinel-3", "ST3_20230609_FloodExtent_KhersonskaOblast_UKR",
     "ST3_20230609_ST2_20230608_AnalysisExtent_KhersonskaOblast_UKR", None),
    ("cumulative_0606_0609", "2023-06-06/09", "cumulative (Sentinel-3, Sentinel-2, ICEYE)",
     "ST3_20230606_20230607_20230609_ST2_20230608_ICEYE_20230607_FloodExtent_KhersonskaOblast", None, None),
    ("s2_0613", "2023-06-13", "Sentinel-2", "ST2_20230613_FloodExtent_KhersonskaOblast_UKR",
     "ST2_20230613_AnalysisExtent_KhersonskaOblast_UKR", "ST2_20230613_CloudObstruction_KhersonskaOblast_UKR"),
    ("s1_0621", "2023-06-21", "Sentinel-1 (radar)", "ST1_20230621_FloodExtent_KhersonskarOblast_UKR",
     "ST1_20230621_AnalysisExtent_KhersonskarOblast_UKR", None),
]
REFERENCE = "ST2_20230603_20230605_WaterExtent_KhersonskaOblast_UKR"  # pre-flood water, Sentinel-2 3-5 June
CORRIDOR = "ST2_20230603_20230605_RiverBanks_DniproRiver"  # river corridor incl. floodplain and islands (not water)
# hromadas whose land piece is cut off from both reference pieces (canal or edge of the box); side set by geography
BANK_OVERRIDE = {
    "UA6506007": ("left", "Hornostaivska: south shore of the Kakhovka Reservoir; cut off by the North Crimean Canal in the mask"),
    "UA6506003": ("left", "Velykolepetyska: south shore of the Kakhovka Reservoir; cut off by the North Crimean Canal in the mask"),
    "UA4806013": ("right", "Kutsurubska: north shore of the Dnipro-Buh estuary; cut off by the Southern Buh estuary"),
    "UA4806025": ("right", "Ochakivska: north shore of the Dnipro-Buh estuary (the hromada also includes the Kinburn Spit on the south shore)"),
}
HEALTH = {"amenity": {"hospital", "clinic", "doctors"}, "healthcare": {"hospital", "clinic", "doctor", "centre"}}
EDUCATION = {"amenity": {"school", "kindergarten", "college", "university"}}


def read(src: str, layer: str, **kw) -> gpd.GeoDataFrame:
    gdf = pyogrio.read_dataframe(src, layer=layer, **kw)
    if gdf.crs is not None and gdf.crs.is_compound:
        gdf = gdf.set_crs(WGS84, allow_override=True)  # WGS 84 + EGM96 height -> horizontal part only
    return gdf.to_crs(WGS84)


def dissolve(gdf: gpd.GeoDataFrame) -> gpd.GeoSeries:
    return gpd.GeoSeries([gdf.geometry.make_valid().union_all()], crs=WGS84)


def gunzip_cached(src: pathlib.Path) -> pathlib.Path:
    INTERIM.mkdir(parents=True, exist_ok=True)
    dest = INTERIM / src.name.removesuffix(".gz")
    if not dest.exists():
        with gzip.open(src, "rb") as fi, open(dest, "wb") as fo:
            shutil.copyfileobj(fi, fo)
    return dest


def facilities(zip_path: pathlib.Path, rules: dict, frame) -> gpd.GeoDataFrame:
    inner = next(m for m in zipfile.ZipFile(zip_path).namelist() if m.endswith(".gpkg"))
    gdf = pyogrio.read_dataframe(f"/vsizip/{zip_path.as_posix()}/{inner}", bbox=BBOX)
    keep = pd.Series(False, index=gdf.index)
    for col, vals in rules.items():
        if col in gdf:
            keep |= gdf[col].isin(vals)
    gdf = gdf[keep].copy()
    gdf["geometry"] = gdf.geometry.representative_point()
    cols = [c for c in ["id", "name", "name_en", "amenity", "healthcare"] if c in gdf]
    return gdf[cols + ["geometry"]].clip(frame)


def main() -> None:
    frame = box(*BBOX)
    if OUT.exists():
        OUT.unlink()
    layers: dict[str, gpd.GeoDataFrame] = {}

    # administrative units
    for lvl in (1, 2, 3):
        gdf = read(COD, f"ukr_admin{lvl}", bbox=BBOX)
        keep = [c for c in gdf.columns if c.endswith(("_pcode", "_name")) or c == "geometry"]
        layers[f"adm{lvl}"] = gdf[keep]
    caps = read(COD, "ukr_admincapitals", bbox=BBOX)
    layers["places"] = caps[["name", "loc_pcode", "adm3_pcode", "adm3_name", "geometry"]]

    # UNOSAT flood products
    rows, ext_rows, cloud_rows = [], [], []
    for pid, date, sensor, fl, ext, cloud in FLOOD:
        g = read(UNOSAT, fl)
        rows.append({"product": pid, "date": date, "sensor": sensor, "source_layer": fl,
                     "unosat_area_ha": float(g["Area_ha"].sum()), "geometry": dissolve(g).iloc[0]})
        if ext:
            ext_rows.append({"product": pid, "source_layer": ext, "geometry": dissolve(read(UNOSAT, ext)).iloc[0]})
        if cloud:
            cloud_rows.append({"product": pid, "source_layer": cloud, "geometry": dissolve(read(UNOSAT, cloud)).iloc[0]})
    layers["flood_by_date"] = gpd.GeoDataFrame(rows, crs=WGS84)
    layers["analysis_extent"] = gpd.GeoDataFrame(ext_rows, crs=WGS84)
    layers["cloud_mask"] = gpd.GeoDataFrame(cloud_rows, crs=WGS84)
    layers["reference_water"] = gpd.GeoDataFrame(
        [{"source_layer": REFERENCE, "geometry": dissolve(read(UNOSAT, REFERENCE)).iloc[0]}], crs=WGS84)
    layers["river_corridor"] = gpd.GeoDataFrame(
        [{"source_layer": CORRIDOR, "geometry": dissolve(read(UNOSAT, CORRIDOR)).iloc[0]}], crs=WGS84)
    poi = read(UNOSAT, "POI_DamagedDam_ZaporizhzhiaNuclearPowerPlant").clip(frame)
    layers["dam"] = poi

    # right / left bank
    water_utm = layers["reference_water"].to_crs(UTM).buffer(250)
    frame_utm = gpd.GeoSeries([frame], crs=WGS84).to_crs(UTM)
    land = frame_utm.difference(water_utm.union_all()).explode(index_parts=False).reset_index(drop=True)
    pts = gpd.GeoSeries.from_xy([RIGHT_REF[0], LEFT_REF[0]], [RIGHT_REF[1], LEFT_REF[1]], crs=WGS84).to_crs(UTM)
    right_i = int(land.distance(pts.iloc[0]).idxmin())
    left_i = int(land.distance(pts.iloc[1]).idxmin())
    if right_i == left_i:
        raise RuntimeError("water mask does not separate the banks - check the buffer")
    banks = gpd.GeoDataFrame({"bank": ["right", "left"], "geometry": [land.iloc[right_i], land.iloc[left_i]]},
                             crs=UTM)
    adm3 = layers["adm3"].to_crs(UTM)
    share = gpd.overlay(adm3[["adm3_pcode", "geometry"]], banks, how="intersection", keep_geom_type=True)
    share["km2"] = share.area / 1e6
    side = share.sort_values("km2").groupby("adm3_pcode").last()["bank"]
    tot = share.groupby(["adm3_pcode", "bank"])["km2"].sum().unstack(fill_value=0)
    adm3 = layers["adm3"].copy()
    adm3["bank"] = adm3["adm3_pcode"].map(side).fillna("unassigned")
    adm3["bank_method"] = "majority of land area"
    for pcode, (bank, why) in BANK_OVERRIDE.items():
        sel = adm3["adm3_pcode"] == pcode
        adm3.loc[sel, "bank"] = bank
        adm3.loc[sel, "bank_method"] = f"set by hand: {why}"
    layers["adm3"] = adm3
    # bank polygons for maps and area sums = hromadas dissolved by bank (covers the river and its islands)
    layers["banks"] = adm3[["bank", "geometry"]].dissolve("bank").reset_index()
    BANK_LIST.parent.mkdir(parents=True, exist_ok=True)
    lst = adm3.drop(columns="geometry").merge(tot.add_prefix("land_km2_").reset_index(), on="adm3_pcode", how="left")
    lst = lst[["adm3_pcode", "adm3_name", "adm2_name", "adm1_name", "bank"] +
              [c for c in lst.columns if c.startswith("land_km2_")] + ["bank_method"]
              ].sort_values(["adm1_name", "bank", "adm3_name"])
    lst.round(1).to_csv(BANK_LIST, index=False, encoding="utf-8")

    # population
    for stamp in ("20220630", "20231101"):
        gpkg = gunzip_cached(RAW / "kontur_population_ukr" / f"kontur_population_UA_{stamp}.gpkg.gz")
        frame_3857 = gpd.GeoSeries([frame], crs=WGS84).to_crs("EPSG:3857").total_bounds
        k = pyogrio.read_dataframe(gpkg, bbox=tuple(frame_3857)).to_crs(WGS84)
        layers[f"kontur_{stamp}"] = k[k.intersects(frame)][["h3", "population", "geometry"]]

    # OSM facilities (HOT export of Nov 2026 - provisional, used for the table only)
    layers["osm_health_2026"] = facilities(next((RAW / "osm_health_ukr").glob("*.zip")), HEALTH, frame)
    layers["osm_education_2026"] = facilities(next((RAW / "osm_education_ukr").glob("*.zip")), EDUCATION, frame)

    for name, gdf in layers.items():
        pyogrio.write_dataframe(gdf.to_crs(WGS84), OUT, layer=name)
        print(f"{name:<22} {len(gdf):>7}")
    print(f"-> {OUT.relative_to(ROOT)}; bank list -> {BANK_LIST.relative_to(ROOT)}")
    print(adm3["bank"].value_counts().to_dict())


if __name__ == "__main__":
    main()
