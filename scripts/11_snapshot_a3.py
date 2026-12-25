"""A3 landscape situation snapshot.

Input : content/common.json, content/snapshot.json, templates/snapshot.html.j2, tables and base.gpkg (see report_lib)
Output: outputs/maps/snapshot_a3.pdf, outputs/maps/snapshot_a3_preview.png

Usage:
    python scripts/11_snapshot_a3.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import report_lib as R  # noqa: E402

OUT = R.ROOT / "outputs" / "maps"

if __name__ == "__main__":
    pdf = OUT / "snapshot_a3.pdf"
    R.to_pdf(R.render("snapshot.html.j2", "snapshot", m=R.Maps()), pdf)
    pages = R.to_png(pdf, str(OUT / "snapshot_a3_preview.png"), 110)
    assert pages == 1, f"snapshot runs to {pages} pages - shorten the text"
    print("snapshot written")
