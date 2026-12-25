# Methods note: Flood on the Front Line (Kakhovka Dam, June 2023)

**Question.** Where did the water go after the destruction of the Kakhovka Dam on 6 June 2023, how many people lived on the flooded land, and how did the two banks of the Dnipro compare?

**Study area.** Lower Dnipro from Nova Kakhovka to the Dnipro-Buh Estuary (31.9–33.8°E, 46.2–47.3°N). Storage in EPSG:4326, areas and distances in EPSG:32636 (UTM 36N).

## Data

| Theme | Source | Licence | Note |
|---|---|---|---|
| Flood extents, 6–21 June 2023 | UNOSAT FL20230606UKR via HDX | CC BY-SA | Sentinel-1/2/3, ICEYE, MODIS; pre-flood water (Sentinel-2, 3–5 June) already removed |
| Damage in selected towns | UNOSAT FL20230606UKR | CC BY-SA | affected-structure points for 7 analysed areas |
| Boundaries | OCHA COD-AB Ukraine v05 | CC BY-IGO | hromada (ADM3) with P-codes |
| Population | Kontur Population, 400 m H3, releases 30 Jun 2022 and 1 Nov 2023 | CC BY | modelled residents (HDX gives no single reference year) |
| Humanitarian figures | ACAPS Briefing note, 9 June 2023 | see report | figures quoted with the sources ACAPS cites |

## Steps (scripts 01–14, run in order)

1. Download from HDX and Zenodo; all 13 UNOSAT datasets link to one archive (checked by SHA-256), so it is downloaded once.
2. Inventory every layer; UNOSAT layers are classed as flood, reference water or observed water from the layer name, image date and decoded attribute codes (the `Water_Class` code is not consistent across layers).
3. Flooded area per image, measured in UTM 36N and compared with UNOSAT's stated figures. The four dates quoted as headline figures (6, 6–9, 13 and 21 June) agree within 6%. The 7 June MODIS layer does not (367 km² measured, 288 km² stated for a smaller area) and is not used.
4. Bank: land outside the buffered pre-flood water mask is split into right and left bank; each hromada takes the side holding most of its land (4 hromadas cut off by a canal or the map edge were set by geography and are flagged).
5. People: Kontur population in each hexagon × share of the hexagon inside the 6–9 June maximum flood, summed by hromada. Range = the two Kontur releases. A sensitivity that counts every hexagon touching the flood gives much higher values and is not reported as the estimate.
6. Every figure in the outputs is listed with its source in `outputs/tables/numbers_check.csv`.

## Limits

- Population is modelled. The listed Kontur inputs include no displacement data, so displacement since February 2022 is not captured. Results are a range, not a count of people present on 6 June.
- Sensors differ in resolution and coverage; dates are separate snapshots. On 13 June 31% of the flood zone was not visible (cloud or image edge), so that figure is a lower bound.
- The left-bank share (55%) depends on assigning river islands to hromadas; the Kherson regional administration reported nearly 70% on 8 June with an unstated method.
- UNOSAT analysed selected towns only; structure counts are not a full damage census.
- Not used: OCHA Flash Updates (not retrieved yet), health and education facilities (only a 2026 OpenStreetMap snapshot was available).

## Safety and neutrality

Wording follows UN usage ("destruction of the Kakhovka Dam") and does not assign responsibility. No current front lines, military sites, evacuation routes or gathering points are mapped; map data stop in June 2023. No photographs or personal data of affected people are used.

Contains modified Copernicus Sentinel data [2023]. Created November 2026.
