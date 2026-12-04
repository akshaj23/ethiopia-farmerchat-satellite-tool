"""Step 23: monthly soil moisture for EVERY woreda and EVERY admin-2 zone, every month 2018-01 .. 2026-10, from Google Earth Engine.

Source: ERA5-Land monthly (ECMWF/ERA5_LAND/MONTHLY_AGGR), band volumetric_soil_water_layer_1 = water in the top 0-7 cm of soil, as a volume
fraction (m3 of water per m3 of soil). It is a weather-model reanalysis (about 11 km pixels), not a measurement, so neighbouring woredas
smaller than a pixel share a value. Value per area = area-weighted mean of the pixels it covers (Earth Engine reduceRegions). Woredas under SMALL_KM2 (50 km2, a fraction of one
pixel; mostly towns) would otherwise get an arbitrary neighbouring pixel, so they take the value of the pixel under their centre point instead,
the same rule 10_admin3_zones.py uses for CHIRPS.

"Normal" for a calendar month = the average of that month over 2018-2023, so the years we look at (2024-2026) are not part of their own normal.
Writes data/soilmoisture_monthly_adm3.csv, data/soilmoisture_monthly_adm2.csv (all months) and data/soilm_tool.json (tool months + 12 normals).
    python3 pipeline/23_ee_soil_moisture.py [--refresh]
"""
import json, os, sys, time
import numpy as np, pandas as pd
ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"; D = f"{ROOT}/data"
MONTHS = [f"{y}-{m:02d}" for y in range(2018, 2027) for m in range(1, 13) if (y, m) <= (2026, 10)]
BASE = [m for m in MONTHS if m < "2024-01"]                   # 2018-2023
SMALL_KM2 = 50


def load_env(path=f"{ROOT}/.env"):
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1); os.environ.setdefault(k.strip(), v.strip())


def fetch(ee, g, code, points=False):
    coll = ee.ImageCollection("ECMWF/ERA5_LAND/MONTHLY_AGGR").select("volumetric_soil_water_layer_1")
    geoms = [pt for pt in g.geometry.representative_point()] if points else list(g.geometry)
    feats = [ee.Feature(ee.Geometry(geom.__geo_interface__), {"pcode": p}) for p, geom in zip(g[code], geoms)]
    out = {}
    for m0 in range(0, len(MONTHS), 36):                      # 3-year chunks of months, 100 areas per request
        chunk = MONTHS[m0:m0 + 36]
        imgs = [coll.filterDate(f"{m}-01", ee.Date(f"{m}-01").advance(1, "month")).first().rename("s").set("system:index", m.replace("-", "")) for m in chunk]
        stack = ee.ImageCollection.fromImages(imgs).toBands().rename([f"m{m.replace('-', '')}" for m in chunk])
        for i in range(0, len(feats), 100):
            for attempt in range(3):
                try:
                    res = stack.reduceRegions(ee.FeatureCollection(feats[i:i + 100]), ee.Reducer.mean(), scale=11132, tileScale=4).getInfo()["features"]; break
                except Exception as e:
                    if attempt == 2: sys.exit(f"request failed ({type(e).__name__}: {str(e)[:80]})")
                    time.sleep(5)
            for f in res:
                pr = f["properties"]
                for k, v in pr.items():
                    if k != "pcode": out.setdefault(pr["pcode"], {})[f"{k[1:5]}-{k[5:7]}"] = v
        print(f"  {code}: months {chunk[0]}..{chunk[-1]} done", flush=True)
    return pd.DataFrame(out).T.reindex(list(g[code]))[MONTHS].astype(float)


def main():
    import geopandas as gpd
    load_env(); refresh = "--refresh" in sys.argv
    tabs = {}
    for level, f, code in (("adm3", "zones_admin3.geojson", "adm3_pcode"), ("adm2", "zones_admin2.geojson", "adm2_pcode")):
        path = f"{D}/soilmoisture_monthly_{level}.csv"
        if os.path.exists(path) and not refresh: tabs[level] = pd.read_csv(path, index_col=0); continue
        import ee; ee.Initialize(project=os.environ["EE_PROJECT"])
        print(f"fetching {level} ..."); g = gpd.read_file(f"{D}/{f}")[[code, "geometry"]]
        tabs[level] = fetch(ee, g, code); tabs[level].to_csv(path)
    # tiny woredas: value of the pixel under the centre point
    small = [z["pcode"] for z in json.load(open(f"{D}/tool_data3.json"))["zones"] if z["area"] < SMALL_KM2]
    ppath = f"{D}/soilmoisture_monthly_adm3_centre.csv"
    if os.path.exists(ppath) and not refresh: pts = pd.read_csv(ppath, index_col=0)
    else:
        import ee; ee.Initialize(project=os.environ["EE_PROJECT"])
        g3 = gpd.read_file(f"{D}/zones_admin3.geojson")[["adm3_pcode", "geometry"]]; g3 = g3[g3.adm3_pcode.isin(small)].reset_index(drop=True)
        print(f"fetching centre-pixel values for {len(g3)} woredas under {SMALL_KM2} km2 ..."); pts = fetch(ee, g3, "adm3_pcode", points=True); pts.to_csv(ppath)
    tabs["adm3"].loc[pts.index, :] = pts.values
    print(f"{len(pts)} woredas under {SMALL_KM2} km2 use the centre-pixel value")
    tool_months = json.load(open(f"{D}/tool_data.json"))["months"]
    out = {"months": tool_months, "unit": "m3/m3, 0-7 cm", "normal": "2018-2023 average of the same calendar month"}
    for level, t in tabs.items():
        t = t.copy(); base = t[BASE]
        norm = {m: base[[c for c in BASE if c.endswith(f"-{m:02d}")]].mean(axis=1) for m in range(1, 13)}
        out[level] = {p: dict(v=[None if pd.isna(t.at[p, m]) else round(float(t.at[p, m]), 3) for m in tool_months],
                              b=[None if pd.isna(norm[m][p]) else round(float(norm[m][p]), 3) for m in range(1, 13)]) for p in t.index}
        print(f"{level}: {len(t)} areas x {len(MONTHS)} months; areas with any missing value: {int(t.isna().any(axis=1).sum())}; "
              f"all-month mean {np.nanmean(t.values):.3f} m3/m3, range {np.nanmin(t.values):.3f}..{np.nanmax(t.values):.3f}")
    json.dump(out, open(f"{D}/soilm_tool.json", "w"), separators=(",", ":"))


if __name__ == "__main__":
    main()
