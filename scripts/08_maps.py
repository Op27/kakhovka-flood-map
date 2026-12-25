"""The four static maps of the story (A4 landscape, PDF + PNG 300 dpi). Maps show 2023 data only.

Input : content/common.json, content/maps.json, templates/maps.html.j2, tables and base.gpkg (see report_lib)
Output: outputs/maps/{map1_location,map2_flood_by_date,map3_people_by_hromada,map4_banks}.{pdf,png}

Usage:
    python scripts/08_maps.py
"""
import pathlib
import sys
import tempfile

from pypdf import PdfReader, PdfWriter

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import report_lib as R  # noqa: E402

OUT = R.ROOT / "outputs" / "maps"
NAMES = ["map1_location", "map2_flood_by_date", "map3_people_by_hromada", "map4_banks"]

if __name__ == "__main__":
    n = R.numbers()
    star = {"iceye_0607", "s2_0613"}
    dates = [{**d, "label": d["label"] + ("*" if d["id"] in star else "")} for d in n["raw"]["dates"]]
    panels = dates[:3] + [{"id": R.MAXIMUM, "label": "6–9 June, maximum", "sensor": "All images", "total": n["raw"]["max"]["total"]}] + dates[3:]
    with tempfile.TemporaryDirectory() as tmp:
        pdf = pathlib.Path(tmp) / "maps.pdf"
        R.to_pdf(R.render("maps.html.j2", "maps", m=R.Maps(), n=n, panels=panels, towns_wide=R.TOWNS_WIDE), pdf)
        pages = PdfReader(pdf).pages
        assert len(pages) == len(NAMES), f"{len(pages)} pages - a map page overflows"
        for name, page in zip(NAMES, pages):
            w = PdfWriter()
            w.add_page(page)
            w.write(OUT / f"{name}.pdf")
            R.to_png(OUT / f"{name}.pdf", str(OUT / f"{name}.png"), 300)
            print(name)
