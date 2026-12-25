# StoryMap layers

GeoJSON, EPSG:4326, every file under 1,000 features and under 2.5 MB. Built by `scripts/10_storymap_layers.py`.

| File | Features | Content | Source and licence |
|---|---|---|---|
| `flood_s3_0606.geojson` | 1 | Flooded land, 6 June 2023 (Sentinel-3) | UNOSAT FL20230606UKR, CC BY-SA |
| `flood_modis_0607.geojson` | 1 | Flooded land, 7 June (MODIS) – not used in the story | UNOSAT, CC BY-SA |
| `flood_iceye_0607.geojson` | 1 | Flooded land, 7 June (ICEYE radar, partial coverage) | UNOSAT, CC BY-SA |
| `flood_s2_0608.geojson` | 1 | Flooded land, 8 June (Sentinel-2) | UNOSAT, CC BY-SA |
| `flood_s3_0609.geojson` | 1 | Flooded land, 9 June (Sentinel-3) | UNOSAT, CC BY-SA |
| `flood_cumulative_0606_0609.geojson` | 1 | Maximum extent 6–9 June | UNOSAT, CC BY-SA |
| `flood_s2_0613.geojson` | 1 | Flooded land, 13 June (Sentinel-2; cloud over 31% of the zone) | UNOSAT, CC BY-SA |
| `flood_s1_0621.geojson` | 1 | Flooded land, 21 June (Sentinel-1 radar) | UNOSAT, CC BY-SA |
| `normal_water.geojson` | 1 | Water before the breach, 3–5 June | UNOSAT, CC BY-SA |
| `banks.geojson` | 2 | Right / left bank (hromadas grouped by bank) | OCHA COD-AB, CC BY-IGO |
| `hromadas_flooded.geojson` | 15 | Hromadas with flooded land: `flooded_km2`, `estimate_low/mid/high`, `estimate_range` | COD-AB (CC BY-IGO); Kontur Population (CC BY); UNOSAT (CC BY-SA) |
| `places.geojson` | 8 | Kakhovka Dam and towns named in the text | COD-AB (CC BY-IGO); UNOSAT |
| `affected_structures_areas.geojson` | 7 | Areas UNOSAT analysed in detail, with `affected_structures` counts | UNOSAT, CC BY-SA |

Geometries are simplified (30–50 m) for web display; use `data/processed/base.gpkg` for analysis.

Share-alike: layers derived from UNOSAT data are shared under CC BY-SA. Credit line for the story:
"Flood extents and damage: UNOSAT (FL20230606UKR), CC BY-SA. Boundaries: OCHA COD-AB. Population: Kontur Population (CC BY). Contains modified Copernicus Sentinel data [2023]."
