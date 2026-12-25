"""Download the datasets listed in data/manifest.csv.

access=hdx      -> resolved through the HDX CKAN API (package_show); resources filtered by `formats`
access=hdx_meta -> package_show metadata only (title, licence, notes); no files. Used for the UNOSAT
                   FL20230606UKR datasets, which all link to one shared archive (key unosat_fl20230606ukr)
access=zenodo   -> single file from the `url` column
access=web / manual -> skipped here (listed for reference; handled by hand or by a later script)

Input : data/manifest.csv
Output: data/raw/<key>/<files>, data/raw/_hdx_meta/<key>.json (cached package_show), data/raw/download_log.csv

Usage:
    python scripts/01_download_hdx.py --dry-run          # list what would be downloaded
    python scripts/01_download_hdx.py                    # download everything into data/raw/<key>/
    python scripts/01_download_hdx.py --only cod_ab_ukr kontur_population_ukr
    python scripts/01_download_hdx.py --refresh          # re-fetch HDX metadata instead of using the cache

Files already on disk and cached metadata are reused, so a rerun makes few or no requests.
The run stops at the first HTTP 403 or 429 (no retries).
If HDX returns an error for an id, look the dataset up with
    https://data.humdata.org/api/3/action/package_search?q=FL20230606UKR&rows=50
and correct data/manifest.csv.
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys
import time
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "manifest.csv"
RAW = ROOT / "data" / "raw"
LOG = RAW / "download_log.csv"
META_CACHE = RAW / "_hdx_meta"
HDX_API = "https://data.humdata.org/api/3/action"
USER_AGENT = "kakhovka-flood-map/0.1 (personal non-commercial portfolio project)"
PAUSE_S = 1.5  # pause after every network request


class Blocked(RuntimeError):
    """HTTP 403/429: stop the whole run instead of retrying."""


def check(resp) -> None:
    if resp.status_code in (403, 429):
        raise Blocked(f"HTTP {resp.status_code} from {resp.url}")
    resp.raise_for_status()
LOG_FIELDS = [
    "key", "dataset_title", "resource_name", "format", "size_bytes", "url",
    "license", "last_modified", "downloaded_at", "status",
]


def read_manifest(only: set[str] | None) -> list[dict]:
    with open(MANIFEST, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if only:
        missing = only - {r["key"] for r in rows}
        if missing:
            sys.exit(f"Unknown manifest keys: {', '.join(sorted(missing))}")
        rows = [r for r in rows if r["key"] in only]
    return rows


def wanted(resource: dict, formats: str) -> bool:
    """Keep a resource when its format (or file name) matches one of the pipe-separated formats."""
    allowed = {f.strip().lower() for f in formats.split("|") if f.strip()}
    if not allowed:
        return True
    fmt = (resource.get("format") or "").strip().lower()
    name = (resource.get("name") or "").lower()
    return fmt in allowed or any(
        f"_{a}." in name or f".{a}." in name or name.endswith(f".{a}") for a in allowed
    )


def safe_name(name: str) -> str:
    cleaned = "".join(c if c.isalnum() or c in "-_.()" else "_" for c in name).strip("_")
    return cleaned or "file"


def download(session, url: str, dest: pathlib.Path) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    with session.get(url, stream=True, timeout=300) as r:
        check(r)
        with open(part, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 20):
                f.write(chunk)
    part.replace(dest)
    time.sleep(PAUSE_S)
    return dest.stat().st_size


def package_show(session, row: dict, refresh: bool) -> dict:
    cache = META_CACHE / f"{row['key']}.json"
    if cache.exists() and not refresh:
        payload = json.loads(cache.read_text(encoding="utf-8"))
    else:
        resp = session.get(f"{HDX_API}/package_show", params={"id": row["hdx_id"]}, timeout=60)
        if resp.status_code in (403, 429):
            check(resp)
        payload = resp.json()
        time.sleep(PAUSE_S)
        if payload.get("success"):
            META_CACHE.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    if not payload.get("success"):
        raise RuntimeError(f"HDX error: {payload.get('error')}")
    return payload["result"]


def fetch_hdx_meta(session, row: dict, log_rows: list[dict], refresh: bool) -> None:
    pkg = package_show(session, row, refresh)
    print(f"  {row['key']}: metadata only ({len(pkg.get('resources', []))} resources listed)")
    log_rows.append({
        "key": row["key"], "dataset_title": pkg.get("title", ""), "resource_name": "",
        "format": "", "size_bytes": "", "url": f"https://data.humdata.org/dataset/{pkg.get('name', '')}",
        "license": pkg.get("license_title", ""), "last_modified": pkg.get("metadata_modified", ""),
        "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "metadata only",
    })


def fetch_hdx(session, row: dict, log_rows: list[dict], refresh: bool) -> None:
    pkg = package_show(session, row, refresh)
    picked = [res for res in pkg.get("resources", []) if wanted(res, row["formats"])]
    if not picked:
        raise RuntimeError(f"no resource matched formats={row['formats']!r}")
    for res in picked:
        url = res.get("download_url") or res.get("url")
        # the URL basename is the real file name (resource names can lack an extension, e.g. HOT exports)
        dest = RAW / row["key"] / safe_name(url.split("?")[0].rsplit("/", 1)[-1] or res.get("name", ""))
        status = "already present" if dest.exists() else "downloaded"
        size = dest.stat().st_size if dest.exists() else download(session, url, dest)
        print(f"  {row['key']}: {dest.name} ({size / 1e6:.1f} MB, {status})")
        log_rows.append({
            "key": row["key"],
            "dataset_title": pkg.get("title", ""),
            "resource_name": dest.name,
            "format": res.get("format", ""),
            "size_bytes": size,
            "url": url,
            "license": pkg.get("license_title", ""),
            "last_modified": res.get("last_modified") or pkg.get("metadata_modified", ""),
            "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "status": status,
        })


def fetch_file(session, row: dict, log_rows: list[dict]) -> None:
    url = row["url"]
    dest = RAW / row["key"] / safe_name(url.split("/files/")[-1].split("?")[0])
    status = "already present" if dest.exists() else "downloaded"
    size = dest.stat().st_size if dest.exists() else download(session, url, dest)
    print(f"  {row['key']}: {dest.name} ({size / 1e6:.1f} MB, {status})")
    log_rows.append({
        "key": row["key"], "dataset_title": row["title"], "resource_name": dest.name,
        "format": dest.suffix.lstrip("."), "size_bytes": size, "url": url,
        "license": row["license"], "last_modified": "",
        "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": status,
    })


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="list the plan without downloading")
    parser.add_argument("--only", nargs="*", help="manifest keys to process")
    parser.add_argument("--refresh", action="store_true", help="re-fetch HDX metadata (ignore the cache)")
    args = parser.parse_args()

    rows = read_manifest(set(args.only) if args.only else None)
    if args.dry_run:
        for row in rows:
            target = row["hdx_id"] or row["url"]
            fmt = row["formats"] or "all"
            print(f"[{row['access']:>8}] {row['key']:<32} {target}  formats={fmt}")
        return

    import requests  # imported late so --dry-run works before dependencies are installed

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    log_rows: list[dict] = []
    for row in rows:
        try:
            if row["access"] == "hdx":
                fetch_hdx(session, row, log_rows, args.refresh)
            elif row["access"] == "hdx_meta":
                fetch_hdx_meta(session, row, log_rows, args.refresh)
            elif row["access"] == "zenodo":
                fetch_file(session, row, log_rows)
            else:
                print(f"- {row['key']}: {row['access']} (not downloaded here; see notes in manifest)")
        except Blocked as exc:  # never retry or work around a block
            print(f"!! {row['key']}: {exc} - stopping. Check the cause before running again.")
            log_rows.append({"key": row["key"], "dataset_title": row["title"], "status": f"stopped: {exc}"})
            break
        except Exception as exc:  # keep going; failures are listed in the log
            print(f"! {row['key']}: {exc}")
            log_rows.append({"key": row["key"], "dataset_title": row["title"], "status": f"error: {exc}"})

    RAW.mkdir(parents=True, exist_ok=True)
    with open(LOG, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=LOG_FIELDS)
        writer.writeheader()
        for entry in log_rows:
            writer.writerow({k: entry.get(k, "") for k in LOG_FIELDS})
    errors = sum(1 for e in log_rows if str(e.get("status", "")).startswith("error"))
    print(f"\nLog written to {LOG.relative_to(ROOT)} ({len(log_rows)} rows, {errors} errors)")


if __name__ == "__main__":
    main()
