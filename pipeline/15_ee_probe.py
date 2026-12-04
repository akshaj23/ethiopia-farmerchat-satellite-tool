"""Step 15: first Google Earth Engine query for the 68 study woredas.

Computes, per study woreda:
  rain_may_sep_2026_mm : total CHIRPS daily rainfall, 1 May - 30 Sep 2026
  ndvi_jul_aug_2026    : mean Sentinel-2 NDVI (10 m bands, sampled at 100 m), cloud-masked, 1 Jul - 31 Aug 2026
and writes data/ee_probe_study_woredas.csv.

Setup (once):  earthengine authenticate      (opens a browser; sign in with the Google account that owns the project)
Project id:    read from .env as EE_PROJECT   (never hard-code it here: this file is published)
Run:           python3 pipeline/15_ee_probe.py            real query
               python3 pipeline/15_ee_probe.py --dry-run  build the geometries only, no network, no sign-in
"""
import csv, json, os, sys
ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"


def load_env(path=f"{ROOT}/.env"):
    if not os.path.exists(path): return
    for line in open(path):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1); os.environ.setdefault(k.strip(), v.strip())


def study_features():
    arms = json.load(open(f"{ROOT}/data/arms.json"))
    geo = json.load(open(f"{ROOT}/data/zones_admin3.geojson"))
    out = [f for f in geo["features"] if f["properties"]["adm3_pcode"] in arms]
    missing = set(arms) - {f["properties"]["adm3_pcode"] for f in out}
    assert not missing, f"no geometry for {sorted(missing)}"
    return out, arms


def main():
    load_env()
    feats, arms = study_features()
    print(f"{len(feats)} study woredas with geometry")
    if "--dry-run" in sys.argv: return
    project = os.environ.get("EE_PROJECT")
    if not project: sys.exit("EE_PROJECT missing: add it to .env")
    import ee
    try:
        ee.Initialize(project=project)
    except Exception as e:
        sys.exit(f"Could not start Earth Engine ({type(e).__name__}). Run `earthengine authenticate` first, "
                 f"and check the project is registered for noncommercial use.")
    fc = ee.FeatureCollection([ee.Feature(ee.Geometry(f["geometry"]), {"pcode": f["properties"]["adm3_pcode"]}) for f in feats])

    rain = (ee.ImageCollection("UCSB-CHG/CHIRPS/DAILY").filterDate("2026-05-01", "2026-10-01")
            .select("precipitation").sum().rename("rain_may_sep_2026_mm"))

    def ndvi(img):
        scl = img.select("SCL")
        ok = scl.neq(3).And(scl.neq(8)).And(scl.neq(9)).And(scl.neq(10)).And(scl.neq(11))  # shadow, cloud, cirrus, snow
        return img.updateMask(ok).normalizedDifference(["B8", "B4"]).rename("ndvi_jul_aug_2026")
    s2 = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterDate("2026-07-01", "2026-09-01")
          .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 60)).filterBounds(fc.geometry()).map(ndvi).mean())

    r1 = rain.reduceRegions(fc, ee.Reducer.mean(), scale=5566).getInfo()["features"]
    r2 = s2.reduceRegions(fc, ee.Reducer.mean(), scale=100, tileScale=4).getInfo()["features"]
    rows = {}
    for f in r1: rows.setdefault(f["properties"]["pcode"], {})["rain_may_sep_2026_mm"] = f["properties"].get("mean")
    for f in r2: rows.setdefault(f["properties"]["pcode"], {})["ndvi_jul_aug_2026"] = f["properties"].get("mean")
    path = f"{ROOT}/data/ee_probe_study_woredas.csv"
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["adm3_pcode", "arm", "rain_may_sep_2026_mm", "ndvi_jul_aug_2026"])
        for c, v in sorted(rows.items()):
            rr, nn = v.get("rain_may_sep_2026_mm"), v.get("ndvi_jul_aug_2026")
            w.writerow([c, arms[c]["arm"], "" if rr is None else round(rr, 1), "" if nn is None else round(nn, 3)])
    ok = sum(1 for v in rows.values() if v.get("rain_may_sep_2026_mm") is not None and v.get("ndvi_jul_aug_2026") is not None)
    print(f"wrote {path}: {len(rows)} woredas, {ok} with both values")


if __name__ == "__main__":
    main()
