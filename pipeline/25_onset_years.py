"""Step 25: rainy-season onset for EVERY woreda and EVERY year 1998-2026, from daily CHIRPS v3.

Same data and rule as step 16 (which only did the 343 registry woredas for 2026):
  - daily CHIRPS v3.0 (sat) for 15 Apr - 30 Sep of each year, read straight from data.chc.ucsb.edu (Ethiopia window only),
  - woreda value = mean of the 0.05 degree pixels it touches (same method as 10_admin3_zones.py), pixel under an interior point for tiny woredas,
  - onset = from 15 May, the first day that starts >= 20 mm over 3 days with no 7-day dry spell (days under 1 mm) in the next 21 days.
Onset is stored as a day number counted in a non-leap year (a 12 June onset is the same number in 2020 and 2021), so years can be compared.
"Normal" = the median onset over a baseline period, set with --baseline START-END (default 1998-2020, 23 years; CHIRPS v3 daily "sat" starts in 1998,
and the older "rnl" flavour is a different product, so it is not mixed in). A woreda needs an onset in at least 65% of the baseline years (15 of 23, or 4 of 6)
to get a normal. The normal is stored rounded down to a whole day. Years shown in the tool: 2018 to 2026.
The tool is currently built with --baseline 2018-2023 (6 years) because the 1998-2017 download from data.chc.ucsb.edu could not be completed (server unreachable, 10 Dec 2026).
A 6-year normal is weak: it includes two late years (2021, 2022). Rerun without --baseline once the server is reachable to get the 23-year normal.

Only the 2026 estimate has been checked against the registry (it matches within 3 days for about 80% of the registry woredas); the rule is
applied unchanged to the other years. Each year is cached in data/chirps_v3_daily_<year>_adm3.csv; a day that cannot be downloaded stops the run.

    python3 pipeline/25_onset_years.py [--refresh] [--baseline 2018-2023]
Writes data/onset_years_adm3.csv and data/onset_years_tool.json.
"""
import datetime as dt, importlib.util, json, os, socket, sys, time
import numpy as np, pandas as pd, geopandas as gpd, rasterio
from concurrent.futures import ThreadPoolExecutor
from rasterio import features
from rasterio.windows import from_bounds, transform as wtransform
ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"; D = f"{ROOT}/data"
sp = importlib.util.spec_from_file_location("m", f"{ROOT}/pipeline/16_onset_chirps.py"); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
_b = next((a.split("=")[1] if "=" in a else sys.argv[sys.argv.index(a) + 1] for a in sys.argv if a.startswith("--baseline")), "1998-2020")
B0, B1 = (int(v) for v in _b.split("-")); BASE = list(range(B0, B1 + 1)); MINY = -(-65 * len(BASE) // 100)   # ceil(65% of the baseline years)
YEARS = list(range(min(B0, 2018), 2027)); SHOW = list(range(2018, 2027)); NDAYS = 169                                   # 15 Apr .. 30 Sep
url = lambda d: f"https://data.chc.ucsb.edu/products/CHIRPS/v3.0/daily/final/sat/{d.year}/chirps-v3.0.sat.{d:%Y.%m.%d}.tif"
days_of = lambda y: [dt.date(y, 4, 15) + dt.timedelta(i) for i in range(NDAYS)]
S_IDX = m.date_idx(5, 15)                                                       # index of 15 May in the 169-day window


def setup(g):
    with rasterio.open(url(dt.date(2026, 5, 15))) as ds:
        win = from_bounds(33, 3.3, 48, 15, ds.transform).round_offsets().round_lengths(); tr = wtransform(win, ds.transform)
    shape = (int(win.height), int(win.width))
    order = np.argsort(-g.to_crs(32637).area.values)
    zid = features.rasterize([(g.geometry[i], int(i)) for i in order], out_shape=shape, transform=tr, all_touched=True, fill=-1, dtype="int32")
    rp = g.geometry.representative_point(); rc = np.array([rasterio.transform.rowcol(tr, p.x, p.y) for p in rp])
    return win, zid, rc


LAST_ERROR = {}


def read_day(d, win):
    for wait in (0, 5, 10, 20, 40, 60):                     # the archive throttles bursts (HTTP 429): back off patiently
        time.sleep(wait)
        try:
            # GDAL remembers a failed request for the same URL, so plain retries replay the failure: do not cache, and let GDAL retry 429/5xx itself
            with rasterio.Env(CPL_VSIL_CURL_NON_CACHED="/vsicurl/https://data.chc.ucsb.edu", GDAL_HTTP_MAX_RETRY="4", GDAL_HTTP_RETRY_DELAY="3", GDAL_HTTP_TIMEOUT="90"):
                with rasterio.open(url(d)) as ds: a = ds.read(1, window=win).astype("float64")
            a[a < 0] = np.nan; return a
        except Exception as e:
            LAST_ERROR[d] = f"{type(e).__name__}: {str(e)[:150]}"
    return None


def fetch_year(y, g, win, zid, rc, workers=3):
    days = days_of(y); rows = []
    with ThreadPoolExecutor(workers) as ex:
        for k, a in enumerate(ex.map(lambda d: read_day(d, win), days)):
            if a is None: raise RuntimeError(f"could not download {days[k]} after several tries ({LAST_ERROR.get(days[k])})")
            ok = (zid >= 0) & ~np.isnan(a)
            s = np.bincount(zid[ok], weights=a[ok], minlength=len(g)); c = np.bincount(zid[ok], minlength=len(g))
            rows.append(np.where(c > 0, s / np.maximum(c, 1), a[rc[:, 0], rc[:, 1]]))
    return pd.DataFrame(np.array(rows).T, index=g.adm3_pcode, columns=[d.isoformat() for d in days])


def main():
    refresh = "--refresh" in sys.argv
    g = gpd.read_file(f"{D}/zones_admin3.geojson")[["adm3_pcode", "geometry"]].reset_index(drop=True)
    win = zid = rc = None; tabs = {}
    def cached(y): return os.path.exists(f"{D}/chirps_v3_daily_{y}_adm3.csv") and not refresh
    for y in YEARS:
        if cached(y): tabs[y] = pd.read_csv(f"{D}/chirps_v3_daily_{y}_adm3.csv", index_col=0)
    # the archive is sometimes unreachable: wait for it (probe every 5 min, up to ~3 h), fetch what is missing, retry years that failed
    for attempt in range(40):
        todo = [y for y in YEARS if y not in tabs]
        if not todo: break
        try:
            socket.create_connection(("data.chc.ucsb.edu", 443), timeout=15).close()
        except OSError:
            print(f"archive not reachable (probe {attempt + 1}); {len(todo)} years still to fetch; waiting 5 min", flush=True); time.sleep(300); continue
        if win is None: win, zid, rc = setup(g)
        for y in todo:
            t0 = time.time()
            try: tabs[y] = fetch_year(y, g, win, zid, rc)
            except RuntimeError as e: print(f"{y}: left out for now: {e}", flush=True); break
            tabs[y].to_csv(f"{D}/chirps_v3_daily_{y}_adm3.csv")
            print(f"{y}: downloaded {NDAYS} days for {len(g)} woredas in {time.time() - t0:.0f}s; season mean {tabs[y].sum(axis=1).mean():.0f} mm; missing cells {int(tabs[y].isna().sum().sum())}", flush=True)
    done = [y for y in YEARS if y in tabs]; print(f"years available: {len(done)} of {len(YEARS)}; baseline years available: {len([y for y in BASE if y in tabs])} of {len(BASE)}", flush=True)
    res = pd.DataFrame({y: pd.Series({p: m.onset_doy(tabs[y].loc[p].values, S_IDX, 20, 3, (7, 21)) for p in g.adm3_pcode}) for y in done})
    base = res[[y for y in BASE if y in res.columns]]
    NAME = f"normal_{B0}_{B1}"; res[NAME] = np.where(base.notna().sum(axis=1) >= MINY, base.median(axis=1), np.nan)
    res.index.name = "adm3_pcode"; res.to_csv(f"{D}/onset_years_adm3.csv")
    out = {"years": SHOW, "normal": f"{B0}-{B1}", "min_years": MINY, "w": {p: dict(y=[None if pd.isna(res.at[p, y]) else int(res.at[p, y]) for y in SHOW],
                                          n=None if pd.isna(res.at[p, NAME]) else int(res.at[p, NAME])) for p in res.index}}
    json.dump(out, open(f"{D}/onset_years_tool.json", "w"), separators=(",", ":"))
    fd = lambda v: (pd.Timestamp("2026-01-01") + pd.Timedelta(days=int(v) - 1)).strftime("%d %b")
    print("\nper year: woredas with an onset found | median onset date across woredas")
    for y in done: print(f"  {y}: {res[y].notna().sum():4d} of {len(res)} | {fd(res[y].median())}")
    print(f"normal ({B0}-{B1} median, needs {MINY} of {len(BASE)} years) available for {int(res[NAME].notna().sum())} woredas")


if __name__ == "__main__":
    main()
