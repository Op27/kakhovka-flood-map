"""List every vector layer downloaded by 01_download_hdx.py.

Input : data/manifest.csv, data/raw/download_log.csv, data/raw/_hdx_meta/*.json, data/raw/<key>/*
Output: data/inventory.csv
        columns: key, file, layer, geometry_type, feature_count, crs, imagery_date, main_attributes, license, notes

Archives are read in place through GDAL virtual file systems (/vsizip/, /vsigzip/); nothing is extracted.
Only metadata and attribute tables are read (geometry types come from an SQL GROUP BY), so the run is
deterministic and light (about one minute, most of it on the national OSM waterways file).

UNOSAT water layers: the coded fields (Water_Class, Water_StatusID, Confidence_ID) are decoded with the
lookup tables shipped in the same GDB. Water_Class is NOT consistent across layers (e.g. the pre-flood
Sentinel-2 water of 3-5 June is coded 2 "Flood-Affected Land", and code 7 is not in the lookup table),
so each layer's role is decided from its layer name + image date + Water_StatusID, and the decoded codes
are written next to it so the call can be checked. Roles:
    flood water      - FloodExtent / WaterExtentOutsideRiverBed: newly flooded land, pre-flood water removed
    reference water  - water mapped before 6 June (3-5 June) or the Dnipro river-bank polygon
    observed water   - all water seen on a post-breach image (flood water + river/reservoir/sea)
UNOSAT's own Area_ha total is recorded for each water layer for the week-2 cross-check.

Usage:
    python scripts/02_inventory.py
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
import zipfile

import pyogrio
from pyproj import CRS

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
MANIFEST = ROOT / "data" / "manifest.csv"
DL_LOG = RAW / "download_log.csv"
META = RAW / "_hdx_meta"
OUT = ROOT / "data" / "inventory.csv"
FIELDS = ["key", "file", "layer", "geometry_type", "feature_count", "crs",
          "imagery_date", "main_attributes", "license", "notes"]
SKIP_FIELDS = {"objectid", "fid", "shape_length", "shape_area", "shape_leng", "globalid"}
DATE_FIELD = re.compile(r"date|sensor_dat", re.I)
VALUE_SAMPLE = 6
LOOKUPS = {"Water_Class": "Water_Class", "Water_StatusID": "Water_StatusID",
           "Confidence_ID": "Confidence_ID", "ConfidenceID": "Confidence_ID"}
LAYER_DATE = re.compile(r"_(20230[56]\d\d)")
SOURCE_NOTES = {
    "cod_ab_ukr": "COD-AB version 05 (valid from 1 Sep 2025, reviewed 18 Dec 2025 per HDX)",
    "kontur_population_ukr": "Kontur release date in file name; HDX gives no single population reference year "
                             "(fusion of GHSL, Facebook, Microsoft Buildings, Copernicus land cover, OSM). "
                             "Stored in EPSG:3857.",
    "osm_health_ukr": "OSM snapshot of 2 Nov 2026 (HDX dataset date), not June 2023",
    "osm_education_ukr": "OSM snapshot of 2 Nov 2026 (HDX dataset date), not June 2023",
    "osm_waterways_ukr": "OSM snapshot of 2 Nov 2026 (HDX dataset date); national file, clip before use",
    "eth_damage_adm3": "no P-codes: adm3_id is an internal id; join to COD-AB by ADM3_EN name and check",
    "acaps_briefing_20230609": "PDF report; figures transcribed to data/processed/humanitarian_figures.csv",
}


def gdal_sources(path: pathlib.Path) -> list[str]:
    name = path.name.lower()
    if name.endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            members = z.namelist()
        gdbs = sorted({m.split(".gdb/")[0] + ".gdb" for m in members if ".gdb/" in m})
        if gdbs:
            return [f"/vsizip/{path.as_posix()}/{g}" for g in gdbs]
        vectors = [m for m in members if m.lower().endswith((".shp", ".gpkg", ".geojson"))]
        return [f"/vsizip/{path.as_posix()}/{m}" for m in sorted(vectors)]
    if name.endswith(".gz"):
        return [f"/vsigzip/{path.as_posix()}"]
    if name.endswith((".gpkg", ".geojson", ".shp")):
        return [path.as_posix()]
    return []


def crs_label(wkt: str | None) -> str:
    if not wkt:
        return ""
    crs = CRS.from_user_input(wkt)
    if crs.is_compound:
        horiz = crs.sub_crs_list[0]
        code = horiz.to_epsg()
        return f"EPSG:{code} (+ {crs.sub_crs_list[1].name} vertical)" if code else crs.name
    code = crs.to_epsg()
    return f"EPSG:{code}" if code else crs.name


def geometry_types(src: str, layer: str, info: dict) -> str:
    declared = info.get("geometry_type") or ""
    if not declared:
        return "none (table)"
    if declared != "Unknown" or not info.get("features"):
        return declared
    gcol = info.get("geometry_name") or ""
    if src.lower().endswith(".gpkg") or ".gpkg" in src.lower():
        g = gcol or "geom"
        df = pyogrio.read_dataframe(
            src, sql=f'SELECT ST_GeometryType("{g}") AS t, COUNT(*) AS n FROM "{layer}" GROUP BY 1',
            read_geometry=False)
        pairs = sorted(zip(df["t"], df["n"]), key=lambda x: -x[1])
    else:
        gdf = pyogrio.read_dataframe(src, layer=layer, columns=[])
        pairs = sorted(gdf.geom_type.value_counts().items(), key=lambda x: -x[1])
    return " / ".join(f"{str(t).title()} {n}" for t, n in pairs)


def read_lookups(src: str, layers: list[str]) -> dict[str, dict[int, str]]:
    out = {}
    for table in set(LOOKUPS.values()):
        if table in layers:
            df = pyogrio.read_dataframe(src, layer=table, read_geometry=False)
            out[table] = dict(zip(df[f"{table}_code"].astype(int), df[f"{table}_txt"]))
    return out


def describe(src, layer, info, lookups):
    """Return (attribute summary, sampled date values, decoded codes, UNOSAT Area_ha total)."""
    fields = [f for f in info["fields"] if f.lower() not in SKIP_FIELDS]
    dtypes = dict(zip(info["fields"], info["dtypes"]))
    text = [f for f in fields if dtypes[f] == "object" or "datetime" in str(dtypes[f])]
    coded = [f for f in fields if f in LOOKUPS and LOOKUPS[f] in lookups]
    area = ["Area_ha"] if "Area_ha" in fields and info.get("features") else []
    cols = text + coded + area
    df = pyogrio.read_dataframe(src, layer=layer, columns=cols, read_geometry=False) if cols else None
    parts, dates, decoded = [], [], {}
    for f in fields:
        if df is not None and f in text:
            vals = sorted({str(v) for v in df[f].dropna().unique()})
            shown = vals[:VALUE_SAMPLE] + (["..."] if len(vals) > VALUE_SAMPLE else [])
            parts.append(f"{f}=[{' | '.join(shown)}]")
            if DATE_FIELD.search(f):
                dates += [v[:10] for v in vals]
        elif df is not None and f in coded:
            table = lookups[LOOKUPS[f]]
            codes = sorted({int(v) for v in df[f].dropna().unique()})
            decoded[f] = [f"{c} {table.get(c, '(not in lookup)')}" for c in codes]
            parts.append(f"{f}=[{' | '.join(decoded[f])}]")
        else:
            parts.append(f)
    area_ha = float(df["Area_ha"].sum()) if area else None
    return "; ".join(parts), sorted(set(dates)), decoded, area_ha


def unosat_role(layer: str, dates: list[str], decoded: dict, features) -> str:
    name = layer.lower()
    m = LAYER_DATE.findall(layer)
    # the date in the layer name wins: some attribute dates are clearly mistyped (e.g. 2023-05-09)
    first = m[0] if m else (dates[0].replace("-", "") if dates else "")
    status = " ".join(decoded.get("Water_StatusID", [])).lower()
    if layer in LOOKUPS.values() or layer == "Field_Validation":
        return "lookup table (coded values)"
    if not features:
        return "empty template table - not used"
    if "riverbanks" in name:
        return "reference water: Dnipro river banks before the breach (Sentinel-2, 3-5 June)"
    if "floodextent" in name or "outsideriverbed" in name:
        cumulative = name.count("2023") > 2
        kind = "cumulative 6-9 June flood water (max extent)" if cumulative else "flood water"
        return f"{kind}: newly flooded land, pre-flood water excluded"
    if "waterextent" in name:
        if first and first < "20230606":
            return "reference water: pre-flood (normal) water extent"
        if "decreased" in status:
            return "observed water, Water_StatusID says water decreased - check before use"
        return "observed water after the breach (flood water + river/reservoir); subtract reference water"
    if "cloudobstruction" in name:
        return "cloud mask (area not observed)"
    if "analysisextent" in name or "analysedurbanarea" in name or "areaofinterest" in name:
        return "analysis extent / area of interest"
    if "damagestructure" in name or "affectedurbanarea" in name:
        return "damage: affected structures / urban area"
    if "harbour" in name or "road" in name:
        return "damage: affected harbours or roads"
    if name.startswith("poi_"):
        return "points of interest (dam, nuclear power plant)"
    return "unclassified - check attributes"


def main() -> None:
    manifest = {r["key"]: r for r in csv.DictReader(open(MANIFEST, encoding="utf-8", newline=""))}
    licence = {k: r["license"] for k, r in manifest.items()}
    if DL_LOG.exists():
        for r in csv.DictReader(open(DL_LOG, encoding="utf-8", newline="")):
            if r.get("license"):
                licence[r["key"]] = r["license"]

    rows, gdb_layers = [], {}
    for key_dir in sorted(p for p in RAW.iterdir() if p.is_dir() and not p.name.startswith("_")):
        key = key_dir.name
        for path in sorted(key_dir.iterdir()):
            if path.suffix.lower() == ".pdf":
                rows.append({"key": key, "file": path.name, "layer": "", "geometry_type": "document",
                             "feature_count": "", "crs": "", "imagery_date": "", "main_attributes": "",
                             "license": licence.get(key, ""), "notes": SOURCE_NOTES.get(key, "")})
                continue
            for src in gdal_sources(path):
                layers = [str(l) for l, _ in pyogrio.list_layers(src)]
                lookups = read_lookups(src, layers)
                is_shp = src.lower().endswith(".shp")
                for layer in layers:
                    info = pyogrio.read_info(src, layer=layer)
                    attrs, dates, decoded, area_ha = describe(src, layer, info, lookups)
                    note = SOURCE_NOTES.get(key, "")
                    if key.startswith("unosat"):
                        note = unosat_role(layer, dates, decoded, info.get("features"))
                        named = {f"{d[:4]}-{d[4:6]}-{d[6:]}" for d in LAYER_DATE.findall(layer)}
                        if named and dates and not set(dates) <= named:
                            note += f"; attribute date(s) {', '.join(sorted(set(dates) - named))} differ from layer name"
                        if area_ha:
                            note += f"; UNOSAT Area_ha total = {area_ha:,.0f} ha"
                        if is_shp:
                            twin = gdb_layers.get(layer)
                            note = (f"SHP copy of GDB layer ({'same' if twin == info.get('features') else 'DIFFERENT'}"
                                    f" feature count; field names truncated)") if twin is not None else note
                        else:
                            gdb_layers[layer] = info.get("features")
                    inner = src.split(path.name, 1)[-1].strip("/")
                    rows.append({
                        "key": key,
                        "file": path.name + (f"/{inner}" if inner else ""),
                        "layer": layer,
                        "geometry_type": geometry_types(src, layer, info),
                        "feature_count": info.get("features", ""),
                        "crs": crs_label(info.get("crs")),
                        "imagery_date": " | ".join(dates[:4]) or (LAYER_DATE.findall(layer)[0:1] or [""])[0],
                        "main_attributes": attrs,
                        "license": licence.get(key, ""),
                        "notes": note,
                    })
                    print(f"{key:<24} {layer[:58]:<58} {rows[-1]['feature_count']}")

    # gdb rows are read before shp rows only if the gdb zip sorts first; re-tag any shp row read earlier
    for r in rows:
        if r["file"].lower().endswith(".shp") and not r["notes"].startswith("SHP copy") and r["layer"] in gdb_layers:
            same = "same" if str(gdb_layers[r["layer"]]) == str(r["feature_count"]) else "DIFFERENT"
            r["notes"] = f"SHP copy of GDB layer ({same} feature count; field names truncated)"

    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"\n{len(rows)} rows -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
