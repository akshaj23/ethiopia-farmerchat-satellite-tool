"""Step 17: soil data per woreda from Google Earth Engine.

STATIC soil properties, iSDAsoil Africa (30 m, ISDASOIL/Africa/v1/*), depths 0-20 cm and 20-50 cm, averaged per woreda at 250 m:
  clay_pct, sand_pct   : stored directly in percent (checked: the log formula in the catalogue sample code gives sand > 100 %)
  ph                   : stored as pH x 10  -> /10
  soc_g_kg             : organic carbon, stored as 10*ln(1+x)  -> exp(x/10) - 1   (as stated in the catalogue description)
  n_g_kg               : total nitrogen, stored as 100*ln(1+x) -> exp(x/100) - 1  (as stated in the catalogue description)
  (the iSDA map is a model, labelled 2001-2017; accuracy is lower in dense forest)

DYNAMIC soil moisture, ERA5-Land daily (ECMWF/ERA5_LAND/DAILY_AGGR, about 11 km pixels, volume fraction m3/m3):
  sm1 = layer 1 (0-7 cm), sm2 = layer 2 (7-28 cm). Monthly mean for May-Sep 2026 and the same month averaged over 2018-2025
  (columns sm1_2026_05 ... , sm1_base_05 ...). Many woredas are smaller than one 11 km pixel, so neighbours can share a value.

Attribution: ERA5-Land needs "Generated using Copernicus Climate Change Service information" if published; iSDAsoil is CC-BY-4.0.
Run:  python3 pipeline/17_ee_soil.py        (needs the Earth Engine login from .env, see EARTH_ENGINE_NOTES.md)
Writes data/ee_soil_woredas.csv (not published).
"""
import json, os, sys
import numpy as np, pandas as pd
ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"; D = f"{ROOT}/data"
MONTHS = [5, 6, 7, 8, 9]


def load_env(path=f"{ROOT}/.env"):
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1); os.environ.setdefault(k.strip(), v.strip())


def main():
    load_env()
    import geopandas as gpd, ee
    onset = json.load(open(f"{D}/onset.json"))["w"]; arms = json.load(open(f"{D}/arms.json"))
    codes = sorted(set(onset) | set(arms))
    g = gpd.read_file(f"{D}/zones_admin3.geojson"); g = g[g.adm3_pcode.isin(codes)].reset_index(drop=True)
    assert len(g) == len(codes)
    project = os.environ.get("EE_PROJECT")
    if not project: sys.exit("EE_PROJECT missing in .env")
    try: ee.Initialize(project=project)
    except Exception as e: sys.exit(f"Could not start Earth Engine ({type(e).__name__}); see EARTH_ENGINE_NOTES.md")

    # ---- static: converted bands, one image
    def isda(name, depth, fn):
        return fn(ee.Image(f"ISDASOIL/Africa/v1/{name}").select(f"mean_{depth}"))
    stat = []
    for depth in ("0_20", "20_50"):
        stat += [isda("clay_content", depth, lambda x: x).rename(f"clay_pct_{depth}"),
                 isda("sand_content", depth, lambda x: x).rename(f"sand_pct_{depth}"),
                 isda("ph", depth, lambda x: x.divide(10)).rename(f"ph_{depth}"),
                 isda("carbon_organic", depth, lambda x: x.divide(10).exp().subtract(1)).rename(f"soc_g_kg_{depth}"),
                 isda("nitrogen_total", depth, lambda x: x.divide(100).exp().subtract(1)).rename(f"n_g_kg_{depth}")]
    static_img = ee.Image.cat(stat)

    # ---- dynamic: monthly soil moisture, 2026 and 2018-2025 baseline
    era = ee.ImageCollection("ECMWF/ERA5_LAND/DAILY_AGGR").select(["volumetric_soil_water_layer_1", "volumetric_soil_water_layer_2"])
    dyn = []
    for m in MONTHS:
        cur = era.filterDate(f"2026-{m:02d}-01", f"2026-{m + 1:02d}-01").mean().rename([f"sm1_2026_{m:02d}", f"sm2_2026_{m:02d}"])
        base = (era.filter(ee.Filter.calendarRange(2018, 2025, "year")).filter(ee.Filter.calendarRange(m, m, "month"))
                .mean().rename([f"sm1_base_{m:02d}", f"sm2_base_{m:02d}"]))
        dyn += [cur, base]
    dyn_img = ee.Image.cat(dyn)

    feats = [ee.Feature(ee.Geometry(geom.__geo_interface__), {"pcode": p}) for p, geom in zip(g.adm3_pcode, g.geometry)]
    rows = {}
    for i in range(0, len(feats), 40):
        fc = ee.FeatureCollection(feats[i:i + 40])
        for img, scale in ((static_img, 250), (dyn_img, 11132)):
            for f in img.reduceRegions(fc, ee.Reducer.mean(), scale=scale, tileScale=4).getInfo()["features"]:
                rows.setdefault(f["properties"]["pcode"], {}).update({k: v for k, v in f["properties"].items() if k != "pcode"})
        print(f"  {min(i + 40, len(feats))}/{len(feats)} woredas", flush=True)
    df = pd.DataFrame(rows).T.reindex(g.adm3_pcode)
    df.index.name = "adm3_pcode"
    df.insert(0, "arm", [arms.get(p, {}).get("arm", "") for p in df.index])
    df = df.round(4); df.to_csv(f"{D}/ee_soil_woredas.csv")

    num = df.drop(columns="arm").astype(float)
    print(f"\nwrote {D}/ee_soil_woredas.csv: {len(df)} woredas, {num.shape[1]} columns, "
          f"{int(num.isna().any(axis=1).sum())} woredas with at least one missing value")
    bad = ((num.clay_pct_0_20 + num.sand_pct_0_20) > 100).sum()
    print(f"check: woredas where clay + sand > 100 %: {bad} (should be 0)")
    print(num[["clay_pct_0_20", "sand_pct_0_20", "ph_0_20", "soc_g_kg_0_20", "n_g_kg_0_20"]].describe().loc[["min", "50%", "max"]].round(1).to_string())
    for m in (6, 7, 8):
        print(f"soil moisture layer 1, month {m:02d}: 2026 mean {num[f'sm1_2026_{m:02d}'].mean():.3f} vs 2018-25 mean {num[f'sm1_base_{m:02d}'].mean():.3f} m3/m3")


if __name__ == "__main__":
    main()
