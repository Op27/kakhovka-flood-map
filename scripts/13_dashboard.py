"""Interactive dashboard as one self-contained HTML file (no server, no external requests).

Input : content/common.json, content/dashboard.json, templates/dashboard.html.j2, tables and base.gpkg (see report_lib)
Output: outputs/dashboard/index.html, docs/index.html (the copy GitHub Pages serves)

The page carries a Content-Security-Policy that blocks every network request, form and foreign script;
only the one inline script, identified by its SHA-256, may run.

Usage:
    python scripts/13_dashboard.py
"""
import base64
import hashlib
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import report_lib as R  # noqa: E402

OUT = R.ROOT / "outputs" / "dashboard" / "index.html"
PAGES = R.ROOT / "docs"
CSP = ("default-src 'none'; script-src 'sha256-{}'; style-src 'unsafe-inline'; img-src data:; "
       "base-uri 'none'; form-action 'none'")

if __name__ == "__main__":
    n = R.numbers()
    raw = n["raw"]
    dates = [{**d, "short": d["label"].replace("June", "Jun")} for d in raw["dates"]]
    dates.insert(3, {"id": R.MAXIMUM, "label": "6–9 June (maximum)", "short": "Max 6–9", "sensor": "All images", **raw["max"]})
    data = {"dates": dates, "banks": raw["banks"], "hromadas": raw["hromadas"], "max_id": R.MAXIMUM}
    html = R.render("dashboard.html.j2", "dashboard", m=R.Maps(), n=n, dates=dates, ids=[d["id"] for d in dates],
                    codes=[h["code"] for h in raw["hromadas"]], data=data, csp="CSP-PLACEHOLDER")
    scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
    assert len(scripts) == 1, "the policy covers exactly one inline script"
    digest = base64.b64encode(hashlib.sha256(scripts[0].encode("utf-8")).digest()).decode()
    html = html.replace("CSP-PLACEHOLDER", CSP.format(digest))
    # links the reader can click are fine; anything the page would load by itself is not
    loads = re.findall(r'(?:src\s*=\s*["\']?|url\(["\']?|@import\s+["\']?|<link[^>]+href\s*=\s*["\']?)https?://[^"\')\s]+', html)
    assert not loads, f"the page loads external files: {loads}"
    for path in (OUT, PAGES / "index.html"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html, encoding="utf-8", newline="\n")
    (PAGES / ".nojekyll").touch()
    print(f"dashboard written, {len(html) / 1e6:.1f} MB")
