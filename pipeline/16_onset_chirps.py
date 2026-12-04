"""Step 16: rainy-season onset per woreda from DAILY rainfall, two CHIRPS sources side by side.

  v3  : CHIRPS v3.0 daily (flavour set by --flavor, default 'sat'), read straight from data.chc.ucsb.edu (Ethiopia window only),
        averaged per woreda the same way as 10_admin3_zones.py (woredas rasterised onto the 0.05 degree grid, all_touched).
  ee  : CHIRPS v2 daily from Google Earth Engine (CHIRPS v3 is not in the Earth Engine catalogue). Needs the login from .env.

Both are cut to 15 Apr - 30 Sep 2026 and saved as wide tables (woreda x day) in data/. The registry's onset rule is not written
down in onset.csv.xlsx, so the script tries a grid of common rules and reports how well each one reproduces the registry's
CHIRPS onset dates (data/onset.json, from 14_onset.py). It then writes the dates from the best rule for both sources.

    python3 pipeline/16_onset_chirps.py                # fetch (cached) + analyse
    python3 pipeline/16_onset_chirps.py --refresh      # ignore the cached tables and fetch again
    python3 pipeline/16_onset_chirps.py --no-ee        # v3 only (no Earth Engine login needed)
    python3 pipeline/16_onset_chirps.py --flavor rnl   # use the other v3 daily product
Writes data/chirps_v3_daily_2026.csv, data/chirps_ee_daily_2026.csv, data/onset_estimates_2026.csv.
"""
import argparse, datetime as dt, itertools, json, os, sys
import numpy as np, pandas as pd

ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"; D = f"{ROOT}/data"
D0, D1 = dt.date(2026, 4, 15), dt.date(2026, 9, 30)
DAYS = [D0 + dt.timedelta(i) for i in range((D1 - D0).days + 1)]
DOY = np.array([d.timetuple().tm_yday for d in DAYS])


def load_env(path=f"{ROOT}/.env"):
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1); os.environ.setdefault(k.strip(), v.strip())


def targets():
    onset = json.load(open(f"{D}/onset.json"))["w"]
    arms = json.load(open(f"{D}/arms.json"))
    codes = sorted(set(onset) | set(arms))
    import geopandas as gpd
    g = gpd.read_file(f"{D}/zones_admin3.geojson")
    g = g[g.adm3_pcode.isin(codes)].reset_index(drop=True)
    assert len(g) == len(codes), "some target woredas have no geometry"
    return g, onset


# ------------------------------------------------------------------ v3 (direct download)
def fetch_v3(g, flavor):
    import rasterio
    from rasterio import features
    from rasterio.windows import from_bounds, transform as wtransform
    url = lambda d: f"https://data.chc.ucsb.edu/products/CHIRPS/v3.0/daily/final/{flavor}/{d.year}/chirps-v3.0.{flavor}.{d:%Y.%m.%d}.tif"
    with rasterio.open(url(D0)) as ds:
        win = from_bounds(33, 3.3, 48, 15, ds.transform).round_offsets().round_lengths()
        tr, shape = wtransform(win, ds.transform), (int(win.height), int(win.width))
    order = np.argsort(-g.to_crs(32637).area.values)            # big first, so tiny woredas are drawn last and keep their pixel
    zid = features.rasterize([(g.geometry[i], int(i)) for i in order], out_shape=shape, transform=tr, all_touched=True, fill=-1, dtype="int32")
    rp = g.geometry.representative_point()
    rc = np.array([rasterio.transform.rowcol(tr, p.x, p.y) for p in rp])   # fallback pixel for woredas that lost every pixel
    rows = []
    for k, d in enumerate(DAYS):
        for attempt in range(3):
            try:
                with rasterio.open(url(d)) as ds: a = ds.read(1, window=win).astype("float64")
                break
            except Exception as e:
                if attempt == 2: sys.exit(f"download failed for {d}: {type(e).__name__}")
        a[a < 0] = np.nan
        ok = (zid >= 0) & ~np.isnan(a)
        s = np.bincount(zid[ok], weights=a[ok], minlength=len(g)); c = np.bincount(zid[ok], minlength=len(g))
        rows.append(np.where(c > 0, s / np.maximum(c, 1), a[rc[:, 0], rc[:, 1]]))
        if k % 30 == 0: print(f"  v3 {d} ({k + 1}/{len(DAYS)})", flush=True)
    return pd.DataFrame(np.array(rows).T, index=g.adm3_pcode, columns=[d.isoformat() for d in DAYS])


# ------------------------------------------------------------------ Earth Engine (CHIRPS v2 daily)
def fetch_ee(g):
    load_env()
    import ee
    project = os.environ.get("EE_PROJECT")
    if not project: sys.exit("EE_PROJECT missing in .env")
    try: ee.Initialize(project=project)
    except Exception as e: sys.exit(f"Could not start Earth Engine ({type(e).__name__}); see EARTH_ENGINE_NOTES.md")
    img = (ee.ImageCollection("UCSB-CHG/CHIRPS/DAILY").filterDate(D0.isoformat(), (D1 + dt.timedelta(1)).isoformat())
           .select("precipitation").toBands())
    out = {}
    feats = [ee.Feature(ee.Geometry(geom.__geo_interface__), {"pcode": p}) for p, geom in zip(g.adm3_pcode, g.geometry)]
    for i in range(0, len(feats), 60):
        res = img.reduceRegions(ee.FeatureCollection(feats[i:i + 60]), ee.Reducer.mean(), scale=5566).getInfo()["features"]
        for f in res:
            p = f["properties"]; out[p["pcode"]] = {f"{k[:4]}-{k[4:6]}-{k[6:8]}": v for k, v in p.items() if k != "pcode"}
        print(f"  ee {min(i + 60, len(feats))}/{len(feats)} woredas", flush=True)
    df = pd.DataFrame(out).T.reindex(g.adm3_pcode)
    return df[[d.isoformat() for d in DAYS]].astype(float)


# ------------------------------------------------------------------ onset rules
def longest_dry_run(x, dry_mm=1.0):
    best = cur = 0
    for v in x:
        cur = cur + 1 if v < dry_mm else 0; best = max(best, cur)
    return best


def onset_doy(x, start_i, accum, ndays, dry=None):
    """First day i >= start_i whose ndays-day rainfall total reaches accum mm and (optionally) is not followed by a dry spell.
    dry = (D, L): no run of >= D consecutive days under 1 mm within the L days after the accumulation window."""
    n = len(x)
    for i in range(start_i, n - ndays + 1):
        s = x[i:i + ndays]
        if np.isnan(s).any() or s.sum() < accum: continue
        if dry is not None:
            Dd, L = dry
            if longest_dry_run(np.nan_to_num(x[i + ndays:i + ndays + L], nan=0.0)) >= Dd: continue
        return int(DOY[i])
    return np.nan


def run_grid(tabs, ref):
    starts = {"15 Apr": date_idx(4, 15), "1 May": date_idx(5, 1), "15 May": date_idx(5, 15)}
    accums, nds, drys = [15, 20, 25, 30], [1, 2, 3, 5], [None, (7, 21), (10, 30)]
    res = []
    for (sn, si), a, nd, dr in itertools.product(starts.items(), accums, nds, drys):
        row = dict(start=sn, mm=a, days=nd, dry="none" if dr is None else f"{dr[0]}d in {dr[1]}d")
        for name, t in tabs.items():
            est = np.array([onset_doy(t.loc[p].values, si, a, nd, dr) for p in ref.index])
            err = est - ref.values
            ok = ~np.isnan(err)
            row[f"{name}_mae"] = np.abs(err[ok]).mean() if ok.sum() else np.nan
            row[f"{name}_within3"] = (np.abs(err[ok]) <= 3).sum() / len(ref)
            row[f"{name}_found"] = ok.sum() / len(ref)
        res.append(row)
    r = pd.DataFrame(res)
    r["score"] = r[[c for c in r.columns if c.endswith("_mae")]].mean(axis=1)
    return r.sort_values("score").reset_index(drop=True), starts


def date_idx(m, d): return (dt.date(2026, m, d) - D0).days


def fmt(doy):
    return "" if pd.isna(doy) else (dt.date(2026, 1, 1) + dt.timedelta(int(doy) - 1)).isoformat()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--refresh", action="store_true"); ap.add_argument("--no-ee", action="store_true")
    ap.add_argument("--flavor", default="sat", choices=["sat", "rnl"]); a = ap.parse_args()
    g, onset = targets()
    print(f"{len(g)} woredas, {DAYS[0]} .. {DAYS[-1]} ({len(DAYS)} days)")
    tabs = {}
    f3, fe = f"{D}/chirps_v3_daily_2026.csv", f"{D}/chirps_ee_daily_2026.csv"
    if os.path.exists(f3) and not a.refresh: tabs["v3"] = pd.read_csv(f3, index_col=0)
    else:
        print(f"fetching CHIRPS v3 daily ({a.flavor}) ..."); tabs["v3"] = fetch_v3(g, a.flavor); tabs["v3"].to_csv(f3)
    if not a.no_ee:
        if os.path.exists(fe) and not a.refresh: tabs["ee"] = pd.read_csv(fe, index_col=0)
        else:
            print("fetching CHIRPS v2 daily from Earth Engine ..."); tabs["ee"] = fetch_ee(g); tabs["ee"].to_csv(fe)
    for k, t in tabs.items():
        print(f"{k}: {t.shape}, missing cells {int(t.isna().sum().sum())}, mean total {t.sum(axis=1).mean():.0f} mm (15 Apr-30 Sep)")
    # sanity: daily v3 totals against the monthly v3 already used in the tool
    m = pd.read_csv(f"{D}/rain3_monthly.csv"); m = m[m.month.isin(["2026-05", "2026-06", "2026-07", "2026-08", "2026-09"])]
    loc = m.groupby("adm3_pcode").rain_mm.sum().reindex(tabs["v3"].index)
    mine = tabs["v3"].loc[:, "2026-05-01":"2026-09-30"].sum(axis=1)
    print(f"v3 daily sum vs local monthly v3 (May-Sep): correlation {np.corrcoef(mine[loc.notna()], loc[loc.notna()])[0, 1]:.3f}, "
          f"mean ratio {np.nanmean(mine / loc):.3f}  (1.0 = same product)")
    ref = pd.Series({p: onset[p]["d"] for p in tabs["v3"].index if p in onset}, dtype=float)
    res, starts = run_grid(tabs, ref)
    pd.set_option("display.width", 200)
    print(f"\nHow well each rule reproduces the registry's CHIRPS onset ({len(ref)} woredas). mae = mean abs error in days, "
          f"within3 = share of woredas within 3 days, found = share where the rule found an onset.")
    cols = ["start", "mm", "days", "dry"] + [f"{k}_{s}" for k in tabs for s in ("mae", "within3", "found")]
    print(res[cols].head(8).round(2).to_string(index=False))
    b = res.iloc[0]; si = starts[b.start]; dry = None if b.dry == "none" else tuple(int(x) for x in b.dry.replace("d in ", " ").replace("d", "").split())
    print(f"\nBest rule: start {b.start}, >= {b.mm} mm over {b.days} day(s), dry-spell check: {b.dry}")
    out = pd.DataFrame({"adm3_pcode": ref.index, "registry_onset": [fmt(v) for v in ref.values]})
    for k, t in tabs.items():
        out[f"{k}_onset"] = [fmt(onset_doy(t.loc[p].values, si, b.mm, int(b.days), dry)) for p in ref.index]
    if "ee" in tabs:
        dv = pd.to_datetime(out.v3_onset) - pd.to_datetime(out.ee_onset)
        d = dv.dt.days.dropna()
        print(f"v3 vs Earth Engine onset (same rule): {len(d)} woredas, median diff {d.median():.0f} d, "
              f"within 3 days {(d.abs() <= 3).mean() * 100:.0f}%, within 7 days {(d.abs() <= 7).mean() * 100:.0f}%")
    out.to_csv(f"{D}/onset_estimates_2026.csv", index=False)
    print(f"wrote {D}/onset_estimates_2026.csv")


if __name__ == "__main__":
    main()
