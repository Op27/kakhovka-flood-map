"""Shared engine for every designed output (maps, A3 snapshot, LinkedIn PDF, dashboard).

  numbers()    every figure used in the products, formatted once from outputs/tables and data/processed
  Maps         draws the maps as inline SVG (vector) from data/processed/base.gpkg
  render()     fills a Jinja2 template from templates/ with content/<name>.json + numbers + maps
  to_pdf()     prints the HTML to PDF with the locally installed Edge or Chrome (headless, no network)
  to_png()     renders PDF pages to PNG

Text lives in content/*.json and may use {{ n.<key> }}, so no figure is typed by hand.
Colours, type sizes and spacing live in templates/tokens.css only.
"""
from __future__ import annotations

import json
import math
import pathlib
import pickle
import subprocess
import tempfile

import geopandas as gpd
import jinja2
import pandas as pd
import pyogrio
from markupsafe import Markup
from pypdf import PdfReader, PdfWriter
from shapely import make_valid
from shapely.geometry import MultiPolygon, Polygon, box

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = ROOT / "data" / "processed" / "base.gpkg"
TAB = ROOT / "outputs" / "tables"
PROC = ROOT / "data" / "processed"
TEMPLATES = ROOT / "templates"
CONTENT = ROOT / "content"
COD = f"/vsizip/{(ROOT / 'data/raw/cod_ab_ukr/ukr_admin_boundaries.gdb.zip').as_posix()}/ukr_admin_boundaries.gdb"
UTM, WGS = "EPSG:32636", "EPSG:4326"
ZONE = (32.13, 46.42, 33.60, 47.19)      # flood zone
WIDE = (31.75, 46.20, 35.45, 47.95)      # dam, reservoir and river mouth
BROWSERS = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            "/usr/bin/google-chrome", "/usr/bin/chromium"]
# image dates shown in the products: (product id, label, sensor)
DATES = [("s3_0606", "6 June", "Sentinel-3"), ("iceye_0607", "7 June", "ICEYE radar"),
         ("s3_0609", "9 June", "Sentinel-3"), ("s2_0613", "13 June", "Sentinel-2"),
         ("s1_0621", "21 June", "Sentinel-1 radar")]
MAXIMUM = "cumulative_0606_0609"
# label offsets in px from the dot: (dx, dy, anchor)
TOWNS = {"Kherson": (-4, -8, "end"), "Oleshky": (8, 14, "start"), "Hola Prystan": (0, 19, "middle"),
         "Nova Kakhovka": (2, 19, "middle"), "Beryslav": (-8, -5, "end"), "Snihurivka": (-9, 4, "end")}
TOWNS_WIDE = {"Kherson": (-8, -6, "end"), "Oleshky": (9, 14, "start"), "Mykolaiv": (9, 4, "start"),
              "Nova Kakhovka": (4, 20, "start"), "Nikopol": (0, -10, "middle"), "Enerhodar": (4, 18, "start"),
              "Zaporizhzhia": (10, 4, "start")}


# ---------------------------------------------------------------- numbers
def r(v: float, step: float = 1) -> str:
    """Round half up (616.5 -> 617), the way the dashboard's JavaScript rounds; Python's round() would give 616."""
    return f"{math.floor(float(v) / step + 0.5) * step:,.0f}"


def k(v: float) -> str:
    """Nearest thousand: 67800 -> 68,000."""
    return r(v, 1000)


def h(v: float) -> str:
    """Nearest hundred: 25676 -> 25,700."""
    return r(v, 100)


def numbers() -> dict:
    fa = pd.read_csv(TAB / "flood_area_by_date.csv").set_index("product")
    ex = pd.read_csv(TAB / "exposure_summary.csv").set_index("bank")
    eh = pd.read_csv(TAB / "exposure_by_hromada.csv").sort_values("estimate_mid", ascending=False)
    st = pd.read_csv(TAB / "affected_structures_by_area.csv")
    hf = pd.read_csv(PROC / "humanitarian_figures.csv")
    lv = hf[hf["figure"].str.startswith("Kakhovka Reservoir water level")]
    levels = [(f.split(", ")[1].split(" (")[0], float(v)) for f, v in zip(lv["figure"], lv["value"])]
    cum, sb = fa.loc[MAXIMUM], st.groupby("bank")["structures"].sum()
    rng = lambda b: f"{k(ex.loc[b, 'estimate_low'])}–{k(ex.loc[b, 'estimate_high'])}"  # noqa: E731
    top3 = eh.head(3)
    return {
        "flood_max": r(cum['flooded_km2_ours'], 10),
        "flood_right": r(cum['right_bank_km2']), "flood_left": r(cum['left_bank_km2']),
        "left_share": f"{cum['left_bank_share_pct']:.0f}",
        "flood_0606": r(fa.loc['s3_0606', 'flooded_km2_ours'], 10),
        "flood_0613": r(fa.loc['s2_0613', 'flooded_km2_ours'], 10),
        "flood_0621": r(fa.loc['s1_0621', 'flooded_km2_ours'], 10),
        "unseen_0613": f"{100 - fa.loc['s2_0613', 'cumulative_zone_observed_pct'].astype(float):.0f}",
        "seen_0607": f"{float(fa.loc['iceye_0607', 'cumulative_zone_observed_pct']):.0f}",
        "people": rng("total"), "people_right": rng("right"), "people_left": rng("left"),
        "top3_share": f"{100 * top3['estimate_mid'].sum() / ex.loc['total', 'estimate_mid']:.0f}",
        "hromadas": f"{len(eh)}",
        "water_people": f"{float(hf.loc[hf['figure'].str.startswith('people who could be affected by water supply disruption'), 'value'].iloc[0]) / 1e6:.0f} million",
        "structures": h(sb.sum()), "structures_right": h(sb["right"]), "structures_left": h(sb["left"]),
        "areas": f"{len(st)}",
        "level_first": f"{levels[0][1]:.1f}", "level_last": f"{levels[-1][1]:.1f}",
        "level_drop": f"{levels[0][1] - levels[-1][1]:.1f}",
        "reservoir_km2": f"{float(hf.loc[hf['figure'] == 'Kakhovka Reservoir area (baseline)', 'value'].iloc[0]):,.0f}",
        # raw values for charts
        "raw": {
            "dates": [{"id": p, "label": lab, "sensor": s, "total": float(fa.loc[p, "flooded_km2_ours"]),
                       "right": float(fa.loc[p, "right_bank_km2"]), "left": float(fa.loc[p, "left_bank_km2"])}
                      for p, lab, s in DATES],
            "max": {"total": float(cum["flooded_km2_ours"]), "right": float(cum["right_bank_km2"]), "left": float(cum["left_bank_km2"])},
            "banks": {b: {"km2": float(cum[f"{b}_bank_km2"]), "low": float(ex.loc[b, "estimate_low"]),
                          "high": float(ex.loc[b, "estimate_high"]), "structures": int(sb[b])} for b in ("right", "left")},
            "hromadas": [{"code": r.adm3_pcode, "name": r.adm3_name, "bank": r.bank, "km2": float(r.flooded_km2),
                          "share": float(r.flooded_share_pct), "low": int(r.estimate_low), "high": int(r.estimate_high)}
                         for r in eh.itertuples()],
            "structures": [{"area": r.area, "bank": r.bank, "n": int(r.structures)}
                           for r in st.sort_values("structures", ascending=False).itertuples()],
            "levels": levels,
        },
    }


# ---------------------------------------------------------------- maps
class Maps:
    """Inline-SVG maps. CSS classes (tokens.css) give every fill and line its colour."""

    CACHE = ROOT / "data" / "interim" / "maps_cache_v2.pkl"  # rebuilt when base.gpkg changes; raise the version if _load changes

    def __init__(self):
        if self.CACHE.exists() and self.CACHE.stat().st_mtime > BASE.stat().st_mtime:
            self.__dict__.update(pickle.loads(self.CACHE.read_bytes()))
            return
        self._load()
        for product in [MAXIMUM, *[d[0] for d in DATES]]:
            for bank in ("right", "left"):
                self.flood_bank(product, bank)
        self.CACHE.parent.mkdir(parents=True, exist_ok=True)
        self.CACHE.write_bytes(pickle.dumps(self.__dict__))

    def _load(self):
        L = lambda n: pyogrio.read_dataframe(BASE, layer=n).to_crs(UTM)  # noqa: E731
        self.flood = L("flood_by_date").set_index("product").geometry
        self.banks = L("banks").set_index("bank").geometry
        self.adm3 = L("adm3").set_index("adm3_pcode")
        self.water = L("reference_water").geometry.union_all()
        self.dam = L("dam").geometry.iloc[0]
        self.adm1 = pyogrio.read_dataframe(COD, layer="ukr_admin1", bbox=(30.0, 45.0, 37.0, 49.0)).to_crs(UTM)
        self.adm0 = pyogrio.read_dataframe(COD, layer="ukr_admin0").to_crs(UTM).geometry.iloc[0]
        caps = pyogrio.read_dataframe(COD, layer="ukr_admincapitals", bbox=WIDE).to_crs(UTM)
        self.towns = caps.drop_duplicates("name").set_index("name").geometry
        self._cut: dict = {}
        # drawing scale is 100 m per px or coarser: thin the geometry once to 25 m instead of on every map
        area = box(*gpd.GeoSeries([box(30.8, 45.6, 36.4, 48.6)], crs=WGS).to_crs(UTM).total_bounds)
        thin = lambda g: g.simplify(25, preserve_topology=True).buffer(0)  # noqa: E731
        self.water = thin(self.water.intersection(area))
        self.flood = self.flood.map(thin)
        self.adm1 = self.adm1.assign(geometry=self.adm1.geometry.map(lambda g: thin(g.intersection(area))))

    def flood_bank(self, product: str, bank: str):
        key = (product, bank)
        if key not in self._cut:
            self._cut[key] = self.flood[product].intersection(self.banks[bank])
        return self._cut[key]

    @staticmethod
    def _path(geom, view, tol: float, min_m2: float, tf) -> str:
        geom = make_valid(geom.simplify(tol, preserve_topology=True)).intersection(view)
        parts = [geom] if isinstance(geom, Polygon) else [g for g in getattr(geom, "geoms", []) if isinstance(g, (Polygon, MultiPolygon))]
        out = []
        for p in parts:
            for poly in (p.geoms if isinstance(p, MultiPolygon) else [p]):
                if poly.area < min_m2:
                    continue
                for ring in [poly.exterior, *[i for i in poly.interiors if Polygon(i).area >= min_m2]]:
                    pts = [tf(x, y) for x, y in ring.coords]
                    out.append("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in pts[:-1]) + "Z")
        return "".join(out)

    @staticmethod
    def _lines(geom, view, tol: float, tf) -> str:
        """Outline of a polygon, clipped to the view without drawing the view's own edge."""
        g = geom.simplify(tol, preserve_topology=True).boundary.intersection(view)
        parts = [g] if g.geom_type == "LineString" else list(getattr(g, "geoms", []))
        return "".join("M" + "L".join("{:.1f},{:.1f}".format(*tf(x, y)) for x, y in p.coords) for p in parts if p.geom_type == "LineString")

    def draw(self, w: int, h_: int, bbox=ZONE, product=MAXIMUM, towns=TOWNS, bank_labels=True, furniture=True,
             hromadas=False, circles=None, dam=True, oblasts=False, inset=False, unit=1.0, hits=None, km=20) -> Markup:
        """w x h_ px viewBox; `unit` scales text and symbols; `product=None` draws no flood; a list of products draws switchable groups;
        `circles` = hromada rows; `hits` = hromada codes that react to the pointer."""
        x0, y0, x1, y1 = gpd.GeoSeries([box(*bbox)], crs=WGS).to_crs(UTM).total_bounds
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        s = max((x1 - x0) / w, (y1 - y0) / h_)  # metres per px; the box is widened to fill w x h_
        x0, y1 = cx - s * w / 2, cy + s * h_ / 2
        tf = lambda x, y: ((x - x0) / s, (y1 - y) / s)  # noqa: E731
        view = box(x0, y1 - s * h_, x0 + s * w, y1)
        tol, tiny = s * 0.45, (s * 1.6) ** 2
        P = lambda g, cls, t=1.0, attrs="": f'<path class="{cls}" fill-rule="evenodd" {attrs} d="{self._path(g, view, tol * t, tiny, tf)}"/>'  # noqa: E731
        T = lambda x, y, txt, cls, anchor="start", size=11: (  # noqa: E731
            f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" text-anchor="{anchor}" font-size="{size * unit:.1f}">{txt}</text>')
        o = [f'<svg class="map" viewBox="0 0 {w} {h_}" xmlns="http://www.w3.org/2000/svg" role="img">',
             f'<rect class="m-sea" width="{w}" height="{h_}"/>']
        for g in self.adm1.geometry:
            if g.intersects(view):
                o.append(P(g, "m-land"))
        if hromadas:
            for code, r in self.adm3.iterrows():
                if r.geometry.intersects(view):
                    o.append(f'<path class="m-adm3" d="{self._lines(r.geometry, view, tol, tf)}"/>')
        o.append(P(self.water, "m-water"))
        if isinstance(product, (list, tuple)):  # dashboard: every date in its own group, switched on by script
            for pid in product:
                o.append(f'<g class="layer" data-product="{pid}">' + "".join(P(self.flood_bank(pid, b), f"m-flood {b}", 0.8) for b in ("right", "left")) + "</g>")
        elif product:
            for b in ("right", "left"):
                o.append(P(self.flood_bank(product, b), f"m-flood {b}" + (" pale" if circles else ""), 0.8))
        for g in self.adm1.geometry:
            if g.intersects(view):
                o.append(f'<path class="m-adm1" d="{self._lines(g, view, tol, tf)}"/>')
        for code in hits or []:  # invisible hover targets
            r = self.adm3.loc[code]
            o.append(P(r.geometry, "m-hit", attrs=f'data-code="{code}"'))
        if circles:
            kk = (30 * unit) ** 2 / max(c["low"] + c["high"] for c in circles)
            for c in circles:
                q = self.adm3.loc[c["code"], "geometry"].intersection(self.flood[MAXIMUM]).representative_point()
                x, y = tf(q.x, q.y)
                r = max(((c["low"] + c["high"]) * kk) ** 0.5, 2 * unit)
                o.append(f'<circle class="m-circle {c["bank"]}" data-code="{c["code"]}" cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}"/>')
        if oblasts:
            for name, lon, lat in [("MYKOLAIVSKA", 32.35, 47.45), ("KHERSONSKA", 34.1, 46.72), ("ZAPORIZKA", 35.1, 47.05), ("DNIPROPETROVSKA", 33.95, 47.8)]:
                x, y = tf(*self._pt(lon, lat))
                o.append(T(x, y, name, "t-adm", "middle", 9))
            for name, lon, lat, rot in [("Kakhovka Reservoir", 34.35, 47.36, 0), ("Dnipro", 32.98, 46.70, 0), ("Dnipro-Buh Estuary", 32.02, 46.46, 0), ("Black Sea", 32.05, 46.27, 0)]:
                x, y = tf(*self._pt(lon, lat))
                o.append(T(x, y, name, "t-water", "middle", 11))
        for name, (dx, dy, anc) in (towns or {}).items():
            x, y = tf(self.towns[name].x, self.towns[name].y)
            o.append(f'<circle class="m-town" cx="{x:.1f}" cy="{y:.1f}" r="{2.8 * unit:.1f}"/>')
            o.append(T(x + dx * unit, y + dy * unit, name, "t-town", anc))
        if dam:
            x, y = tf(self.dam.x, self.dam.y)
            a = 5.5 * unit
            o.append(f'<rect class="m-dam" x="{x - a / 2:.1f}" y="{y - a:.1f}" width="{a:.1f}" height="{2 * a:.1f}"/>')
            o.append(T(x + 6 * unit, y - 14 * unit, "Kakhovka Dam", "t-dam", "start" if x < w * 0.8 else "end", 12))
        if bank_labels:
            wide = bbox[2] - bbox[0] > 2.5
            for b, lon, lat in ([("right", 32.95, 47.2), ("left", 33.55, 46.42)] if wide else [("right", 32.42, 46.93), ("left", 33.18, 46.53)]):
                x, y = tf(*self._pt(lon, lat))
                o.append(T(x, y, f"{b.upper()} BANK", f"t-bank {b}", "middle", 13))
                o.append(T(x, y + 14 * unit, "Government control" if b == "right" else "Russian military control", "t-note", "middle", 10))
        if furniture:
            L_ = km * 1000 / s
            bx, by = w - L_ - 12 * unit, h_ - 12 * unit
            o.append(f'<path class="m-scale" d="M{bx:.1f},{by - 4 * unit:.1f}V{by:.1f}H{bx + L_:.1f}V{by - 4 * unit:.1f}"/>')
            o.append(T(bx + L_ / 2, by - 5 * unit, f"{km} km", "t-note", "middle", 9.5))
            nx, ny = w - 16 * unit, 12 * unit
            o.append(f'<path class="m-dam" d="M{nx:.1f},{ny:.1f}l{4.5 * unit:.1f},{13 * unit:.1f}l{-4.5 * unit:.1f},{-3 * unit:.1f}l{-4.5 * unit:.1f},{3 * unit:.1f}Z"/>')
            o.append(T(nx, ny + 24 * unit, "N", "t-note", "middle", 9.5))
        if inset:
            iw, ih = 118 * unit, 80 * unit
            a, b_, c, d = self.adm0.bounds
            si = max((c - a) / (iw - 12 * unit), (d - b_) / (ih - 12 * unit))
            ox, oy = 8 * unit + (iw - (c - a) / si) / 2, 8 * unit + (ih - (d - b_) / si) / 2
            ti = lambda x, y: (ox + (x - a) / si, oy + (d - y) / si)  # noqa: E731
            o.append(f'<rect class="m-inset" x="{8 * unit}" y="{8 * unit}" width="{iw}" height="{ih}"/>')
            o.append(f'<path class="m-ukr" d="{self._path(self.adm0, box(*self.adm0.bounds), si * 0.7, (si * 2) ** 2, ti)}"/>')
            (rx0, ry0), (rx1, ry1) = ti(view.bounds[0], view.bounds[3]), ti(view.bounds[2], view.bounds[1])
            o.append(f'<rect class="m-frame" x="{rx0:.1f}" y="{ry0:.1f}" width="{rx1 - rx0:.1f}" height="{ry1 - ry0:.1f}"/>')
        o.append("</svg>")
        return Markup("".join(o))

    @staticmethod
    def _pt(lon, lat):
        p = gpd.GeoSeries.from_xy([lon], [lat], crs=WGS).to_crs(UTM).iloc[0]
        return p.x, p.y


def level_chart(levels, w=960, h_=430, unit=1.0) -> Markup:
    """Reservoir level, 6-8 June 2023: one line, first and last value labelled."""
    t = [pd.to_datetime(f"2023 {a.replace(' UTC', '')}", format="%Y %d %B %H:%M") for a, _ in levels]
    v = [x for _, x in levels]
    t0, t1 = pd.Timestamp("2023-06-06"), pd.Timestamp("2023-06-08 12:00")
    ml, mr, mt, mb = 46 * unit, 14 * unit, 12 * unit, 30 * unit
    X = lambda a: ml + (a - t0) / (t1 - t0) * (w - ml - mr)  # noqa: E731
    Y = lambda b: mt + (17 - b) / 5 * (h_ - mt - mb)  # noqa: E731
    o = [f'<svg class="chart" viewBox="0 0 {w} {h_}" xmlns="http://www.w3.org/2000/svg" role="img">']
    for g in range(12, 18):
        o.append(f'<path class="{"axis" if g == 12 else "grid"}" d="M{ml:.0f},{Y(g):.1f}H{w - mr:.0f}"/>')
        o.append(f'<text class="t-axis" x="{ml - 8 * unit:.0f}" y="{Y(g) + 4 * unit:.1f}" text-anchor="end" font-size="{12 * unit}">{g}</text>')
    for d in (6, 7, 8):
        x = X(pd.Timestamp(f"2023-06-0{d}"))
        o.append(f'<path class="axis" d="M{x:.1f},{Y(12):.1f}v{5 * unit}"/><text class="t-axis" x="{x:.1f}" y="{Y(12) + 20 * unit:.1f}" font-size="{12 * unit}" text-anchor="start">{d} June</text>')
    pts = [(X(a), Y(b)) for a, b in zip(t, v)]
    o.append('<path class="line" d="M' + "L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + f'" stroke-width="{3 * unit}"/>')
    o += [f'<circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="{5 * unit}"/>' for x, y in pts]
    (xa, ya), (xb, yb) = pts[0], pts[-1]
    o.append(f'<text class="t-val" x="{xa + 10 * unit:.1f}" y="{ya - 6 * unit:.1f}" font-size="{18 * unit}">{v[0]:.1f} m</text>')
    o.append(f'<text class="t-val" x="{xb + 8 * unit:.1f}" y="{yb + 24 * unit:.1f}" text-anchor="end" font-size="{18 * unit}">{v[-1]:.1f} m</text></svg>')
    return Markup("".join(o))


# ---------------------------------------------------------------- templates
def render(template: str, content: str, **ctx) -> str:
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(TEMPLATES), autoescape=True, trim_blocks=True,
                             lstrip_blocks=True, undefined=jinja2.StrictUndefined)
    n = ctx.setdefault("n", numbers())

    def fill(o):
        if isinstance(o, str):
            return env.from_string(o).render(n=n)
        if isinstance(o, list):
            return [fill(x) for x in o]
        return {a: fill(b) for a, b in o.items()} if isinstance(o, dict) else o

    c = {**json.loads((CONTENT / "common.json").read_text(encoding="utf-8")),
         **json.loads((CONTENT / f"{content}.json").read_text(encoding="utf-8"))}
    env.filters.update(r0=r, r100=h)
    env.globals["css"] = lambda name: Markup((TEMPLATES / name).read_text(encoding="utf-8"))
    return env.get_template(template).render(c=fill(c), **ctx)


def to_pdf(html: str, pdf: pathlib.Path) -> None:
    exe = next((b for b in BROWSERS if pathlib.Path(b).exists()), None)
    if exe is None:
        raise SystemExit("Edge or Chrome is needed to print the PDF (open the HTML and print to PDF by hand instead).")
    pdf.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        src, out = pathlib.Path(tmp) / "page.html", pathlib.Path(tmp) / "page.pdf"
        src.write_text(html, encoding="utf-8")
        subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer",
                        f"--user-data-dir={tmp}/profile", f"--print-to-pdf={out}", src.as_uri()],
                       check=True, capture_output=True, timeout=180)
        # keep the title only: the browser also writes its version and the operating system into the file
        reader, writer = PdfReader(out), PdfWriter()
        writer.append(reader)
        writer.metadata = {"/Title": (reader.metadata or {}).get("/Title", "")}
        writer.write(pdf)


def to_png(pdf: pathlib.Path, pattern: str, dpi: int) -> int:
    """Render pages to `pattern` ('{i}' = page number); returns the page count."""
    import pypdfium2

    doc = pypdfium2.PdfDocument(pdf)
    for i in range(len(doc)):
        doc[i].render(scale=dpi / 72).to_pil().save(pattern.format(i=i + 1), dpi=(dpi, dpi))
    count = len(doc)
    doc.close()
    return count
