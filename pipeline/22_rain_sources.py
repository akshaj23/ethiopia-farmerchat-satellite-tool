"""Step 22: rainy-season onset from several INDEPENDENT rainfall sources, kept separate (nothing is averaged across sources).

Each source gives its own daily rainfall per woreda for 15 Apr - 30 Sep 2026; the same onset rule (16_onset_chirps.py: from 15 May, the
first day that starts >= 20 mm over 3 days, no 7-day dry spell in the next 21 days) is applied to each, and the results sit side by side
with the registry onset:

  chirps_v3  CHIRPS v3 daily, downloaded directly (step 16)               gauge + satellite blend, 5 km
  chirps_v2  CHIRPS v2 daily, Earth Engine (step 16)                      older version of the same family, 5 km
  imerg      NASA GPM IMERG V07, half-hourly summed to days               satellite microwave + infrared, calibrated to gauges, 10 km
  gsmap      JAXA GSMaP v8, gauge-calibrated rate (hourly summed to days)   separate satellite algorithm (shares the GPM microwave data), 11 km
  gsmap_raw  the same GSMaP product without the gauge calibration         reads about 40% low near Holeta; shown separately, not blended
  era5land   ECMWF ERA5-Land daily total precipitation                    weather-model reanalysis, no direct rain observations, 11 km

Within one source the woreda value is the area-weighted mean of the source's pixels (Earth Engine reduceRegions). Days are UTC days, as in CHIRPS.
The same threshold is used for every source although products differ in resolution and bias (IMERG reads wetter than CHIRPS, raw GSMaP drier):
read the columns as 'what this source says', not as errors against the registry.
NOAA CPC was tried and dropped: it has almost no Ethiopian gauges, so it gives isolated spikes (58 mm one day, zero the days around it) and no value for 41 woredas.
Writes data/rain_<source>_2026.csv (daily tables) and data/onset_sources_2026.csv.   python3 pipeline/22_rain_sources.py [--refresh]
"""
import importlib.util, json, os, sys, time
import numpy as np, pandas as pd
ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"; D = f"{ROOT}/data"
sp = importlib.util.spec_from_file_location("m", f"{ROOT}/pipeline/16_onset_chirps.py"); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)

# name -> (Earth Engine collection, band, factor to mm per day, native scale in metres, daily-sum or single-image)
SOURCES = {
    "imerg": ("NASA/GPM_L3/IMERG_V07", "precipitation", 0.5, 11132),      # mm/hr every 30 min -> mm/day
    "gsmap": ("JAXA/GPM_L3/GSMaP/v8/operational", "hourlyPrecipRateGC", 1.0, 11132),     # gauge-calibrated rate, mm/hr every hour -> mm/day
    "gsmap_raw": ("JAXA/GPM_L3/GSMaP/v8/operational", "hourlyPrecipRate", 1.0, 11132),    # satellite-only rate (reads about 40% low over the Ethiopian highlands)
    "era5land": ("ECMWF/ERA5_LAND/DAILY_AGGR", "total_precipitation_sum", 1000.0, 11132),   # metres -> mm
}


def load_env(path=f"{ROOT}/.env"):
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1); os.environ.setdefault(k.strip(), v.strip())


def fetch(ee, g, name):
    coll_id, band, factor, scale = SOURCES[name]
    coll = ee.ImageCollection(coll_id).select(band)
    feats = [ee.Feature(ee.Geometry(geom.__geo_interface__), {"pcode": p}) for p, geom in zip(g.adm3_pcode, g.geometry)]
    out = {}
    days = m.DAYS
    for d0 in range(0, len(days), 28):                       # 4-week chunks keep every request small
        chunk = days[d0:d0 + 28]
        imgs = []
        for d in chunk:
            s = ee.Date(d.isoformat())
            imgs.append(coll.filterDate(s, s.advance(1, "day")).sum().multiply(factor).rename("p").set("system:index", d.isoformat().replace("-", "")))
        stack = ee.ImageCollection.fromImages(imgs).toBands().rename([f"d{d:%Y%m%d}" for d in chunk])   # explicit names: also right for a one-day chunk
        for i in range(0, len(feats), 70):
            for attempt in range(3):
                try:
                    res = stack.reduceRegions(ee.FeatureCollection(feats[i:i + 70]), ee.Reducer.mean(), scale=scale, tileScale=4).getInfo()["features"]; break
                except Exception as e:
                    if attempt == 2: sys.exit(f"{name}: request failed ({type(e).__name__}: {str(e)[:80]})")
                    time.sleep(5)
            for f in res:
                pr = f["properties"]
                for k, v in pr.items():
                    if k == "pcode": continue
                    day = chunk[0].isoformat() if k == "mean" else f"{k[1:5]}-{k[5:7]}-{k[7:9]}"   # a one-band stack comes back as 'mean'
                    out.setdefault(pr["pcode"], {})[day] = v
        print(f"  {name}: days {chunk[0]} .. {chunk[-1]} done", flush=True)
    df = pd.DataFrame(out).T.reindex(g.adm3_pcode)
    return df[[d.isoformat() for d in days]].astype(float)


def main():
    refresh = "--refresh" in sys.argv
    load_env(); g, onset = m.targets()
    import ee
    ee.Initialize(project=os.environ["EE_PROJECT"])
    tabs = {"chirps_v3": pd.read_csv(f"{D}/chirps_v3_daily_2026.csv", index_col=0), "chirps_v2": pd.read_csv(f"{D}/chirps_ee_daily_2026.csv", index_col=0)}
    for name in SOURCES:
        f = f"{D}/rain_{name}_2026.csv"
        if os.path.exists(f) and not refresh: tabs[name] = pd.read_csv(f, index_col=0)
        else:
            print(f"fetching {name} ..."); tabs[name] = fetch(ee, g, name); tabs[name].to_csv(f)
    S = m.date_idx(5, 15)
    ref = pd.Series({p: onset[p]["d"] for p in g.adm3_pcode if p in onset}, dtype=float)
    est = {n: pd.Series({p: m.onset_doy(t.loc[p].values, S, 20, 3, (7, 21)) for p in ref.index}) for n, t in tabs.items()}
    out = pd.DataFrame({"registry": ref});
    for n, e in est.items(): out[n] = e
    out.to_csv(f"{D}/onset_sources_2026.csv")
    base = pd.read_csv(f"{D}/onset_estimates_2026.csv", parse_dates=["registry_onset", "v3_onset"]).set_index("adm3_pcode")
    dis = [p for p in ref.index if pd.isna(base.v3_onset[p]) or abs((base.v3_onset[p] - base.registry_onset[p]).days) > 14]
    print(f"\nseason rainfall 15 Apr-30 Sep, mean over woredas (mm) and rank correlation with CHIRPS v3:")
    tot = {n: t.loc[ref.index].sum(axis=1) for n, t in tabs.items()}
    for n in tabs: print(f"  {n:10s} {tot[n].mean():6.0f} mm   rho {tot[n].corr(tot['chirps_v3'], method='spearman'):.2f}   woredas with no value: {int(tabs[n].loc[ref.index].isna().all(axis=1).sum())}")
    print(f"\nagreement with the registry onset, each source on its own (same rule):  within 3 days of the registry, all {len(ref)} woredas | the {len(dis)} disputed ones")
    for n, e in est.items():
        d = (e - ref).abs(); print(f"  {n:10s} {(d <= 3).sum() / len(ref) * 100:5.1f}% | {int((d[dis] <= 3).sum()):2d} of {len(dis)}   (exact {(d == 0).sum() / len(ref) * 100:4.1f}%, found an onset in {e.notna().sum() / len(ref) * 100:.0f}%)")


if __name__ == "__main__":
    main()
