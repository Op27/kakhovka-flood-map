"""Six-page LinkedIn document, 1080 x 1350 px per page.

Input : content/common.json, content/linkedin.json, templates/linkedin.html.j2, tables and base.gpkg (see report_lib)
Output: outputs/linkedin/kakhovka_linkedin.pdf, outputs/linkedin/page_<n>.png

Usage:
    python scripts/12_linkedin_pdf.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import report_lib as R  # noqa: E402

OUT = R.ROOT / "outputs" / "linkedin"

if __name__ == "__main__":
    n = R.numbers()
    four = [{**d, "label": d["label"] + ("*" if d["id"] == "s2_0613" else "")}
            for d in n["raw"]["dates"] if d["id"] != "iceye_0607"]
    few = {t: R.TOWNS[t] for t in ("Kherson", "Oleshky", "Nova Kakhovka")}
    pdf = OUT / "kakhovka_linkedin.pdf"
    R.to_pdf(R.render("linkedin.html.j2", "linkedin", m=R.Maps(), n=n, four=four, few=few,
                      levels=R.level_chart(n["raw"]["levels"], 968, 760, 2.0)), pdf)
    pages = R.to_png(pdf, str(OUT / "page_{i}.png"), 96)
    assert pages == 6, f"{pages} pages instead of 6 - shorten the text"
    print("6 pages written")
