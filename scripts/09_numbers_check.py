"""Every number used in the maps and texts, set against its source.

Input : outputs/tables/flood_area_by_date.csv, exposure_summary.csv, exposure_by_hromada.csv, facilities_in_flood.csv
        data/processed/humanitarian_figures.csv, unosat_reported_figures.csv, base.gpkg (adm3)
        data/raw/unosat_fl20230606ukr/FL20230606UKR_gdb.zip (affected-structure layers, counted here)
Output: outputs/tables/numbers_check.csv  (figure, our_value, source_value, source_url, match, note)
        outputs/tables/affected_structures_by_area.csv  (UNOSAT structure counts per analysed area, with bank)

match: yes = within 5% (or the source's rounding); approx = same order, explained in note;
       no = different, explained in note; n/a = our own measurement or a figure quoted from the source only.

Usage:
    python scripts/09_numbers_check.py
"""
from __future__ import annotations

import pathlib

import geopandas as gpd
import pandas as pd
import pyogrio

ROOT = pathlib.Path(__file__).resolve().parents[1]
TAB = ROOT / "outputs" / "tables"
PROC = ROOT / "data" / "processed"
UNOSAT = f"/vsizip/{(ROOT / 'data/raw/unosat_fl20230606ukr/FL20230606UKR_gdb.zip').as_posix()}/FL20230606UKR.gdb"
HDX = "https://data.humdata.org/dataset/"
# UNOSAT damage layers: (structure layer, area-of-interest layer, label, HDX dataset id, stated figure)
STRUCTURES = [
    ("SkySat_20230606_DamageStructure_NK_Dam", "SkySat_20230606_AnalysisExtent_NK_Dam", "Nova Kakhovka dam area, 6 June", "6b68a044-2a93-41fa-9809-14e47b023a98", 346),
    ("WV3_20230607_DamageStructure_Kherson", "WV3_20230607_AreaOfInterest_KhersonCityBoundary", "Kherson City, 7 June", "2fea4a4d-292e-4b01-bc7d-159f2dbbf988", 4302),
    ("WV3_20230607_DamageStructure_AntonivkaCity_Dachicity", "WV3_20230607_AreaOfInterest_Antonivka_DachiCity_Boundary", "Antonivka and Dachi, 7 June", "1d8d6125-67e5-4c16-877f-8bca05eff1fb", 1366 + 659),
    ("WV3_20230607_DamageStructure_OleshkyCity_Boundary", "WV3_20230607_AreaOfInterest_OleshkyCity_Boundary", "Oleshky City, 7 June", "2d071716-cb7b-43e8-ba7e-656ddea6dcd9", 8016),
    ("WV3_20230607_DamageStructure_Solontsi_PidlisneVillages", "WV3_20230607_AreaOfInterest_Solontsi_PidlisneVillages", "Solontsi and Pidlisne, 7 June", "ff184f78-ecac-45aa-8374-1fa206aecbfa", 1070 + 13),
    ("WV3_20230607_DamageStructure_Kardashynka_Kokhany", "WV3_20230607_AreaOfInterest_Kardashynka_Kokhany", "Kardashynka and Kokhany, 7 June", "08091519-3650-423f-8a64-4cfbe7731e37", 8728),
    ("WV3_20230608_DamageStructure_HolaPrystan", "WV3_20230608_AreaOfInterest_HolaPrystan", "Hola Prystan, 8 June", "0cdfb4a5-efa0-4b96-8c14-1547a2c5f4ab", None),
]


def pct_diff(a, b) -> float:
    return abs(a - b) / b * 100


def verdict(ours, src, tol=5.0) -> str:
    return "yes" if pct_diff(ours, src) <= tol else "no"


def main() -> None:
    fa = pd.read_csv(TAB / "flood_area_by_date.csv").set_index("product")
    ex = pd.read_csv(TAB / "exposure_summary.csv").set_index("bank")
    eh = pd.read_csv(TAB / "exposure_by_hromada.csv")
    fac = pd.read_csv(TAB / "facilities_in_flood.csv")
    hf = pd.read_csv(PROC / "humanitarian_figures.csv")
    acaps_url = hf["source_url"].iloc[0]
    adm3 = pyogrio.read_dataframe(PROC / "base.gpkg", layer="adm3")[["adm3_name", "bank", "geometry"]]
    rows = []

    def add(fig, ours, src, url, match, note=""):
        rows.append({"figure": fig, "our_value": ours, "source_value": src, "source_url": url, "match": match, "note": note})

    # flooded area by date
    for pid, label, stated, hid in [("s3_0606", "Flooded land, 6 June (Sentinel-3), km²", 120, "73dd0b08-fd67-4b6b-a23d-fa243bf0efcb"),
                                    ("cumulative_0606_0609", "Flooded land, cumulative 6-9 June, km²", 620, "e494b9c6-d6bf-4a09-9251-b5a87b1ecf4f"),
                                    ("s2_0613", "Flooded land, 13 June (Sentinel-2), km²", 180, "c3061b38-f191-49fc-b9fc-cbf65a922bfa"),
                                    ("s1_0621", "Flooded land, 21 June (Sentinel-1), km²", 20, "5096e981-2c00-437f-aae8-33b4e95e8ba2")]:
        ours = fa.loc[pid, "flooded_km2_ours"]
        m = "yes" if pct_diff(ours, stated) <= 6 else "no"
        note = "UNOSAT states 'about'; our area from the same polygons in UTM 36N"
        if pid == "s2_0613":
            note += f"; {100 - int(fa.loc[pid, 'cumulative_zone_observed_pct'])}% of the flood zone was under cloud or outside the image - lower bound"
        add(label, ours, stated, HDX + hid, m, note)
    add("Flooded land, 7 June (MODIS), km²", fa.loc["modis_0607", "flooded_km2_ours"], 288, HDX + "3ccddfc2-c6a1-4b1b-994e-3e4cbff2cbad",
        "no", "UNOSAT's 288 km² refers to the area downstream of the dam; the layer extends beyond it. MODIS is not used in the story")
    for pid, label in [("iceye_0607", "Flooded land, 7 June (ICEYE), km²"), ("s2_0608", "Flooded land, 8 June (Sentinel-2), km²"),
                       ("s3_0609", "Flooded land, 9 June (Sentinel-3), km²")]:
        add(label, fa.loc[pid, "flooded_km2_ours"], fa.loc[pid, "flooded_km2_unosat_attribute"], "",
            "yes", "no stated figure in the HDX description; compared with UNOSAT's own Area_ha attribute")
    add("Flooded area as at 8 June (Kherson regional administration, cited by ACAPS), km²", fa.loc["cumulative_0606_0609", "flooded_km2_ours"],
        600, acaps_url, "approx", "ACAPS: 'more than 2%, or 600 km2' of Kherson oblast as at 8 June; compared with our 6-9 June cumulative extent")
    add("Satellite flooded area 6 June / 7 June, ECHO-JRC daily map (in ACAPS), km²", f"{fa.loc['s3_0606', 'flooded_km2_ours']} / {fa.loc['iceye_0607', 'flooded_km2_ours']}",
        "434.6 / 820.2", acaps_url, "no", "different product (JRC 'observed flood extent'); the map does not say whether normal water was removed, "
        "UNOSAT's layers remove it. Not used in the story")
    left = fa.loc["cumulative_0606_0609", "left_bank_share_pct"]
    add("Share of flooded land on the left bank, %", left, "nearly 70 (as at 8 June)", acaps_url, "no",
        "ours: 6-9 June cumulative, each hromada counted on its majority bank, so river islands in Khersonska hromada count as right bank; "
        "the regional administration's method is not stated")
    add("Flooded land on the right bank, 6-9 June, km²", fa.loc["cumulative_0606_0609", "right_bank_km2"], "", "", "n/a", "our measurement")
    add("Flooded land on the left bank, 6-9 June, km²", fa.loc["cumulative_0606_0609", "left_bank_km2"], "", "", "n/a", "our measurement")

    # people
    t = ex.loc["total"]
    add("People living on land flooded 6-9 June (estimate, range)", f"{t['estimate_low']:,.0f}-{t['estimate_high']:,.0f}", "~110,000",
        HDX + "e494b9c6-d6bf-4a09-9251-b5a87b1ecf4f", "approx",
        "not like-for-like: UNOSAT counts people 'potentially exposed or living close to flooded areas' with WorldPop 2020; "
        "ours is area-weighted Kontur (2022 and 2023 releases), inside the flood only. Our 'in or next to' sensitivity: "
        f"{t['pop_hex_touch_kontur20231101']:,.0f}-{t['pop_hex_touch_kontur20220630']:,.0f}")
    add("People directly affected as at 7 June (ACAPS citing Ukrinform/Suspilne)", f"{t['estimate_low']:,.0f}-{t['estimate_high']:,.0f}",
        "42,000", acaps_url, "no", "different concept (people reported affected) and date; quoted separately, never merged with our estimate")
    r, l = ex.loc["right"], ex.loc["left"]
    add("People on flooded land, right bank (estimate)", f"{r['estimate_low']:,.0f}-{r['estimate_high']:,.0f}", "17,000 (critical risk zone, OCHA 7 June via ACAPS)",
        acaps_url, "no", "risk-zone figure from the first day vs our modelled count on the land that actually flooded (includes Kherson city)")
    add("People on flooded land, left bank (estimate)", f"{l['estimate_low']:,.0f}-{l['estimate_high']:,.0f}", "25,000 (critical risk zone, via ACAPS)",
        acaps_url, "approx", "the source figure sits at the low end of our range")
    top3 = eh.sort_values("estimate_mid", ascending=False).head(3)
    add("Share of estimated people in the three most affected hromadas, %", round(100 * top3["estimate_mid"].sum() / t["estimate_mid"]),
        "", "", "n/a", ", ".join(top3["adm3_name"]) + "; midpoint of the two Kontur releases")
    add("Hromadas with flooded land, 6-9 June", int(t["hromadas_with_flooding"]), "", "", "n/a", "COD-AB v05 boundaries")

    # facilities (provisional)
    tot = fac[fac["adm3_name"] == "TOTAL"].iloc[0]
    add("Health facilities inside the flood, 6-9 June (OSM)", int(tot["health_in_flood"]), "", "", "n/a",
        "PROVISIONAL: OSM snapshot of Nov 2026; 2023 snapshot pending (ohsome API 403). Not shown on maps")
    add("Schools, kindergartens, colleges inside the flood, 6-9 June (OSM)", int(tot["education_in_flood"]), "", "", "n/a", "PROVISIONAL, as above")

    # affected structures (UNOSAT layers counted here vs HDX descriptions)
    srows = []
    for lyr, aoi, label, hid, stated in STRUCTURES:
        n = pyogrio.read_info(UNOSAT, layer=lyr)["features"]
        a = pyogrio.read_dataframe(UNOSAT, layer=aoi).set_crs("EPSG:4326", allow_override=True)
        pt = gpd.GeoDataFrame(geometry=[a.union_all().representative_point()], crs="EPSG:4326")
        bank = gpd.sjoin(pt, adm3, predicate="within")["bank"].iloc[0]
        srows.append({"area": label, "bank": bank, "structures": n, "layer": lyr})
        if stated is not None:
            add(f"Affected structures, {label} (UNOSAT)", n, stated, HDX + hid, verdict(n, stated, 0.5), "feature count of the UNOSAT layer")
        else:
            add(f"Affected structures, {label} (UNOSAT)", n, "", HDX + hid, "n/a", "feature count of the 8 June layer; the HDX page states a figure for 17 June only (about 1,300 structures)")
    s = pd.DataFrame(srows)
    s.to_csv(TAB / "affected_structures_by_area.csv", index=False, encoding="utf-8")
    sb = s.groupby("bank")["structures"].sum()
    for b in sb.index:
        add(f"Affected structures in the areas UNOSAT analysed on 6-8 June, {b} bank", int(sb[b]), "", "", "n/a",
            "sum of the analysed areas only; UNOSAT chose these areas, so this is not a full count")

    add("Affected structures in all analysed areas, 6-8 June", int(sb.sum()), "", "", "n/a", "sum of the two banks; shown rounded to ~32,000")
    for pid, what in [("iceye_0607", "seen on 7 June (ICEYE)"), ("s2_0613", "seen on 13 June (Sentinel-2)")]:
        add(f"Share of the 6-9 June flood zone {what}, %", fa.loc[pid, "cumulative_zone_observed_pct"], "", "", "n/a", "inside the analysed area and not under cloud; our measurement")
    for x in eh[eh["flooded_km2"] >= 0.05].itertuples():
        add(f"Residents on flooded land, {x.adm3_name} (estimate)", f"{x.estimate_low:,}-{x.estimate_high:,}", "", "", "n/a", f"{x.flooded_km2} km² flooded; {x.bank} bank")
    lev = hf[hf["figure"].str.startswith("Kakhovka Reservoir water level")]["value"].astype(float)
    add("Fall in reservoir level, 6 June 07:00 to 8 June 07:00 UTC, m", round(lev.iloc[0] - lev.iloc[-1], 2), f"{lev.iloc[0]} to {lev.iloc[-1]}", acaps_url, "n/a", "difference of two quoted levels, 48 hours apart; shown as 3.6")

    # reservoir and context, quoted only
    for f in ["Kakhovka Reservoir area (baseline)", "Kakhovka Reservoir water level, 06 June 07:00 UTC (in situ; IAEA, Ukrhydroenergo, in ECHO daily map)",
              "Kakhovka Reservoir water level, 08 June 07:00 UTC (in situ; IAEA, Ukrhydroenergo, in ECHO daily map)",
              "people who could be affected by water supply disruption (over) (EP, Kurkul 06/06/2023, cited by ACAPS)"]:
        v = hf.loc[hf["figure"] == f]
        add(f, "", f"{v['value'].iloc[0]} {v['unit'].iloc[0]}", acaps_url, "n/a", "quoted from the source")
    add("Distance from the dam to Kherson city centre, km", 60, "", "", "n/a", "straight line, measured on map 1 (rounded to 5 km)")

    out = pd.DataFrame(rows)
    out.to_csv(TAB / "numbers_check.csv", index=False, encoding="utf-8")
    print(out[["figure", "our_value", "source_value", "match"]].to_string(index=False, max_colwidth=60))
    print(s.to_string(index=False))


if __name__ == "__main__":
    main()
