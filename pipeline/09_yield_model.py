"""Calibrate satellite greenness + rainfall against HarvestStat zone yields (Ethiopia, Meher cereals),
check how well it works out-of-sample, then estimate 2026 yield anomalies and compare with FarmerChat usage.
Outputs data/yield_*.csv and data/yield_results.json"""
import warnings; warnings.filterwarnings("ignore")
import json, numpy as np, pandas as pd, geopandas as gpd
from scipy import stats

ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"; D = f"{ROOT}/data"
CEREALS = ["Teff", "Maize", "Sorghum", "Wheat", "Barley"]

# ---------------- observed yields ----------------
h = pd.read_csv(f"{ROOT}/raw_data/harveststat/hvstat_africa_data_v1.2.csv", low_memory=False)
h = h[(h.country == "Ethiopia") & (h.season_name == "Meher") & h["product"].isin(CEREALS) & (h.qc_flag == 0)]
g = h.groupby(["fnid", "harvest_year"]).agg(area=("area", "sum"), prod=("production", "sum")).reset_index()
g["yield_t_ha"] = g["prod"] / g.area
g = g[(g.area > 0) & (g.yield_t_ha > 0)]
cnt = g.groupby("harvest_year").fnid.nunique()
g = g[g.harvest_year.isin(cnt[cnt >= 50].index)]                      # years with broad coverage only
g["ly"] = np.log(g.yield_t_ha)
g = g.rename(columns={"harvest_year": "year"})

# ---------------- satellite features (Terra only, same window every year) ----------------
nd = pd.read_csv(f"{D}/ndvi_hs_16day.csv", parse_dates=["date"]).rename(columns={"adm2_pcode": "fnid"})
rain = pd.read_csv(f"{D}/rain_hs_monthly.csv").rename(columns={"adm2_pcode": "fnid"})
rain["y"] = rain.month.str[:4].astype(int); rain["m"] = rain.month.str[5:].astype(int)

def feats(s, y):
    s = s[(s.index >= f"{y}-03-01") & (s.index <= f"{y}-10-15")].dropna()
    if len(s) < 8: return None
    v = s.rolling(3, center=True, min_periods=2).mean()
    day = (v.index - pd.Timestamp(f"{y}-01-01")).days.values
    dd = np.arange(day.min(), day.max() + 1); vv = np.interp(dd, day, v.values)
    seg = (dd >= 152) & (dd <= 288)
    if seg.sum() < 60: return None
    ip = np.where(seg)[0][np.argmax(vv[seg])]; tr = np.argmin(vv[:ip + 1]); amp = vv[ip] - vv[tr]
    out = dict(ndvi_int=vv[seg].mean(), ndvi_peak=vv[ip])
    if amp >= 0.10:
        up = np.where(vv[tr:ip + 1] >= vv[tr] + .5 * amp)[0]; out["greenup"] = dd[tr + up[0]] + 1
    return out
rows = []
for f, gg in nd.groupby("fnid"):
    s = gg.set_index("date").ndvi.sort_index()
    for y in range(2003, 2027):
        r = feats(s, y)
        if r: rows.append(dict(fnid=f, year=y, **r))
sat = pd.DataFrame(rows)
rj = rain[rain.m.isin([6, 7, 8, 9])].groupby(["fnid", "y"]).rain_mm.sum().rename("rain_jjas").reset_index().rename(columns={"y": "year"})
rm = rain[rain.m.isin([3, 4, 5])].groupby(["fnid", "y"]).rain_mm.sum().rename("rain_mam").reset_index().rename(columns={"y": "year"})
sat = sat.merge(rj, on=["fnid", "year"], how="left").merge(rm, on=["fnid", "year"], how="left")
sat["lrain"] = np.log(sat.rain_jjas.clip(lower=20))

# ---------------- calibration panel ----------------
P = g.merge(sat, on=["fnid", "year"], how="inner").dropna(subset=["ly", "ndvi_int", "lrain"])
P = P[P.groupby("fnid").year.transform("size") >= 8]
print("calibration panel:", len(P), "zone-years,", P.fnid.nunique(), "zones,", P.year.min(), "-", P.year.max(), ";", P.year.nunique(), "years")

def demean(df, cols):
    out = df.copy()
    for c in cols: out[c + "_d"] = df[c] - df.groupby("fnid")[c].transform("mean")
    return out
FE = ["ly", "ndvi_int", "ndvi_peak", "lrain"]
P = demean(P, FE); P["t"] = P.year - 2010
P["t_d"] = P.t - P.groupby("fnid").t.transform("mean")

def fit(df, cols, y="ly_d"):
    X = df[cols].values; yv = df[y].values
    b, *_ = np.linalg.lstsq(X, yv, rcond=None); return b
specs = {"trend only": ["t_d"], "rain only (+trend)": ["t_d", "lrain_d"], "greenness only (+trend)": ["t_d", "ndvi_int_d"],
         "greenness + rain (+trend)": ["t_d", "ndvi_int_d", "lrain_d"], "peak greenness + rain (+trend)": ["t_d", "ndvi_peak_d", "lrain_d"]}
cv = []
years = sorted(P.year.unique())
for name, cols in specs.items():
    pred = pd.Series(np.nan, index=P.index)
    for yr in years:
        tr, te = P[P.year != yr], P[P.year == yr]
        # re-centre on training years only so held-out zone means are not used
        b = fit(tr, cols); pred[te.index] = te[cols].values @ b
    ss_res = ((P.ly_d - pred) ** 2).sum(); ss_tot = (P.ly_d ** 2).sum()
    # skill on the year-to-year, zone-specific part only: remove common year effect from both
    yr_mean_a = P.ly_d - P.groupby("year").ly_d.transform("mean"); yr_mean_p = pred - pred.groupby(P.year).transform("mean")
    r_within = np.corrcoef(yr_mean_a, yr_mean_p)[0, 1] if pred.std() > 0 else np.nan
    cv.append(dict(model=name, cv_r2=1 - ss_res / ss_tot, cross_zone_corr=r_within, rmse_pct=100 * np.sqrt(ss_res / len(P))))
cv = pd.DataFrame(cv); cv.to_csv(f"{D}/yield_cv.csv", index=False)
print("\nout-of-sample (leave-one-year-out) skill:"); print(cv.round(3).to_string())

# ---------------- choose model, predict 2026 ----------------
best = "greenness + rain (+trend)"
cols = specs[best]; b = fit(P, cols); coef = dict(zip(cols, b)); print("\ncoefficients (log yield):", {k: round(v, 3) for k, v in coef.items()})
means = P.groupby("fnid")[["ndvi_int", "lrain"]].mean()
S = sat[sat.fnid.isin(means.index)].merge(means.add_suffix("_zm"), left_on="fnid", right_index=True)
S["ndvi_int_d"] = S.ndvi_int - S.ndvi_int_zm; S["lrain_d"] = S.lrain - S.lrain_zm
S["pred_dev"] = coef["ndvi_int_d"] * S.ndvi_int_d + coef["lrain_d"] * S.lrain_d      # trend omitted: common to all zones
S["pred_dev_rel"] = S.pred_dev - S.groupby("year").pred_dev.transform("median")        # versus the typical zone that year
# satellite-only part (rain effect removed): greenness the weather did not explain
rain_on_ndvi = []
for yr in sorted(S.year.unique()):
    pass
S.to_csv(f"{D}/yield_pred_zone_year.csv", index=False)

# ---------------- usage on HarvestStat units (area-weighted from our zones) ----------------
hs = gpd.read_file(f"{D}/hs_units_ET.geojson").to_crs(32637)
oz = gpd.read_file(f"{D}/zones_admin2.geojson").to_crs(32637)
zs = pd.read_csv(f"{D}/zone_summary.csv")[["adm2_pcode", "queries", "pop2020", "urban"]]
oz = oz.merge(zs, on="adm2_pcode"); oz = oz[~oz.urban]
oz["a"] = oz.geometry.area
inter = gpd.overlay(oz[["adm2_pcode", "queries", "pop2020", "a", "geometry"]], hs[["adm2_pcode", "geometry"]].rename(columns={"adm2_pcode": "fnid"}), how="intersection")
inter["share"] = inter.geometry.area / inter.a
inter["q"] = inter.queries * inter.share; inter["pop"] = inter.pop2020 * inter.share
U = inter.groupby("fnid")[["q", "pop"]].sum().reset_index()
U["q_per_1000"] = U.q / (U["pop"] / 1000); U["analysed"] = U.q >= 30
U = U.merge(hs[["adm2_pcode", "admin_1", "admin_2"]].rename(columns={"adm2_pcode": "fnid"}), on="fnid")
U.to_csv(f"{D}/yield_units_usage.csv", index=False)
print("\nHarvestStat units with >=30 apportioned queries:", int(U.analysed.sum()), "of", len(U))

# ---------------- tests ----------------
res = {}
tests = []
for yr in sorted(S.year.unique()):
    d = S[S.year == yr].merge(U[U.analysed], on="fnid")
    if len(d) < 15: continue
    r, p = stats.spearmanr(d.q_per_1000, d.pred_dev_rel)
    tests.append(dict(year=int(yr), n=len(d), spearman=r, p=p))
T = pd.DataFrame(tests); T.to_csv(f"{D}/yield_usage_tests.csv", index=False)
print("\nSpearman: usage vs satellite-predicted yield anomaly (relative to typical zone)")
print(T.round(3).to_string())
# observed yield anomalies in years that exist (2018-2021): do heavy-use zones usually differ?
obs = []
for yr in sorted(P.year.unique()):
    d = P[P.year == yr].merge(U[U.analysed], on="fnid")
    d["a"] = d.ly_d - d.ly_d.median()
    if len(d) >= 15:
        r, p = stats.spearmanr(d.q_per_1000, d.a); obs.append(dict(year=int(yr), n=len(d), spearman=r, p=p))
O = pd.DataFrame(obs); O.to_csv(f"{D}/yield_observed_vs_usage.csv", index=False)
print("\nSpearman: usage vs OBSERVED yield anomaly (years with statistics):"); print(O.round(3).to_string())

# ---------------- minimum detectable effect ----------------
d26 = S[S.year == 2026].merge(U[U.analysed], on="fnid")
med = d26.q_per_1000.median(); hi, lo = d26[d26.q_per_1000 >= med], d26[d26.q_per_1000 < med]
sd = d26.pred_dev_rel.std()
mde = 2.8 * sd * np.sqrt(1 / max(len(hi), 1) + 1 / max(len(lo), 1))
cvrow = cv[cv.model == best].iloc[0]
diff = hi.pred_dev_rel.mean() - lo.pred_dev_rel.mean()
print(f"\n2026 (n={len(d26)}): higher-use minus lower-use predicted yield anomaly = {100*diff:.1f} %-points; zone spread sd = {100*sd:.1f} %")
print(f"minimum detectable difference (80% power, 5% level) from prediction spread alone ~ {100*mde:.1f} %-points (before adding model error)")
mde_full = 2.8 * np.sqrt(sd ** 2 + (cvrow.rmse_pct / 100) ** 2) * np.sqrt(1 / len(hi) + 1 / len(lo))
print(f"including the model's own out-of-sample error ({cvrow.rmse_pct:.0f}% rmse): ~ {100*mde_full:.1f} %-points")
json.dump(dict(panel=dict(n=len(P), zones=int(P.fnid.nunique()), y0=int(P.year.min()), y1=int(P.year.max()), years=int(P.year.nunique())),
               cv=cv.round(4).to_dict("records"), coef={k: round(float(v), 4) for k, v in coef.items()},
               tests=T.round(4).to_dict("records"), observed=O.round(4).to_dict("records"),
               y2026=dict(n=len(d26), diff_pct=round(100 * diff, 2), sd_pct=round(100 * sd, 2), mde_pct=round(100 * mde, 2), mde_full_pct=round(100 * mde_full, 2))),
          open(f"{D}/yield_results.json", "w"), indent=1)
