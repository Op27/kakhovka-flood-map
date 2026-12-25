# Flood on the Front Line: the Kakhovka Dam breach, June 2023

What can open data show about a flood that crossed a front line? This project maps the flooding after the destruction of the Kakhovka Dam in Ukraine on 6 June 2023, estimates how many residents lived on the flooded land, and compares the two banks of the Dnipro River.

**[Open the dashboard](https://op27.github.io/kakhovka-flood-map/)**

![Situation snapshot](outputs/maps/snapshot_a3_preview.png)

## Key results

| | Value | Source |
|---|---|---|
| Land flooded, 6–9 June (maximum) | ~620 km² | UNOSAT |
| Still flooded, 21 June | ~20 km² | UNOSAT |
| Residents on flooded land | 68,000–96,000 (estimate) | Kontur Population, area-weighted |
| Share of flooded land on the left bank | 55% | this analysis |
| Affected structures in the 7 areas UNOSAT analysed | left bank ~25,700, right bank ~6,300 | UNOSAT |

Figures are listed with their sources in [`numbers_check.csv`](outputs/tables/numbers_check.csv). Method and limits: [`methods_note.md`](outputs/methods_note.md).

Residents are modelled, not counted. The figures do not show how many people were present on 6 June 2023.

## What is here

- `docs/index.html`: the dashboard, one self-contained file that makes no network requests
- `outputs/maps/`: four maps and an A3 snapshot (PDF and PNG)
- `outputs/tables/`: flooded area by date, residents by hromada, bank list, numbers check
- `outputs/storymap/layers/`: simplified GeoJSON layers
- `scripts/`: the processing steps, numbered in order
- `templates/` and `content/`: design and text, kept apart from the numbers so the set can be reused
- `data/manifest.csv`: every source, with licence and link (raw data is not included)

## Reproduce

```
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python scripts/01_download_hdx.py --dry-run
python scripts/01_download_hdx.py
```

Then run scripts `02` and `04` to `14` in order (`03` is optional). The download is about 410 MB. Script `04` takes about 10 minutes and 6 GB of memory; the others take seconds to a minute. The PDFs are printed with an installed Edge or Chrome.

To change the wording, edit `content/*.json`. To change colours, type or spacing, edit `templates/tokens.css`. Numbers come from `outputs/tables/` and are never typed by hand.

## Responsible use

- Public data only.
- Wording follows UN usage ("destruction of the Kakhovka Dam") and does not assign responsibility.
- No front-line positions, military sites, evacuation routes or personal data. Flood maps cover June 2023 only.
- The boundaries and names shown do not imply official endorsement or acceptance.

This is a personal project. It is not a United Nations publication. It was built with an AI coding assistant (Claude Code).

## Licences

Code: [MIT](LICENSE). Data and maps: see [LICENSE-DATA.md](LICENSE-DATA.md).
