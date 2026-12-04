"""Step 5-6: phenology per zone-year, deviation from 2018-2024 baseline, rainfall adjustment,
and tests of usage vs deviation. Writes data/*.csv and data/tool_data.json for the web tool."""
import warnings; warnings.filterwarnings("ignore")
import json, numpy as np, pandas as pd
from scipy import stats

class _R:  # minimal OLS with optional HC3 errors (statsmodels is broken in this environment)
    def __init__(s,y,X,hc3=False):
        X=np.asarray(X,float);y=np.asarray(y,float);n,k=X.shape
        XtXi=np.linalg.inv(X.T@X);b=XtXi@X.T@y;e=y-X@b
        if hc3:
            h=np.einsum("ij,jk,ik->i",X,XtXi,X);w=(e/(1-h))**2
            V=XtXi@(X.T*w)@X@XtXi
        else:
            V=XtXi*(e@e/(n-k))
        s.params=b;s.bse=np.sqrt(np.diag(V));s.df=n-k;s.cols=getattr(X,"cols",None)
        s.pvalues=2*stats.t.sf(np.abs(b/s.bse),n-k)
    def predict(s,X): return np.asarray(X,float)@s.params
class sm:
    @staticmethod
    def add_constant(df,has_constant=None):
        d=df.copy();d.insert(0,"const",1.0);return d
    @staticmethod
    def OLS(y,X): return _OLS(y,X)
class _OLS:
    def __init__(s,y,X): s.y,s.X=y,X
    def fit(s,cov_type=None):
        r=_R(s.y,s.X.values,hc3=(cov_type=="HC3"))
        r.params=pd.Series(r.params,index=s.X.columns);r.bse=pd.Series(r.bse,index=s.X.columns);r.pvalues=pd.Series(r.pvalues,index=s.X.columns)
        return r

ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"; D = f"{ROOT}/data"
nd = pd.read_csv(f"{D}/ndvi_16day.csv", parse_dates=["date"])
rain = pd.read_csv(f"{D}/rain_monthly.csv")
use = pd.read_csv(f"{D}/usage_monthly.csv")
pop = pd.read_csv(f"{D}/zone_pop.csv")
xw = pd.read_csv(f"{D}/zone_crosswalk.csv")
BASE = range(2018, 2025)           # baseline years
YEARS = list(range(2018, 2027))

# ---------- monthly NDVI + anomalies ----------
nd["month"] = nd.date.dt.strftime("%Y-%m")
ndm = nd.groupby(["adm2_pcode", "month"]).ndvi.mean().reset_index()
ndm["y"] = ndm.month.str[:4].astype(int); ndm["m"] = ndm.month.str[5:].astype(int)
b = ndm[ndm.y.isin(BASE)].groupby(["adm2_pcode", "m"]).ndvi.mean().rename("ndvi_base")
ndm = ndm.merge(b, on=["adm2_pcode", "m"], how="left")
ndm["ndvi_anom"] = ndm.ndvi - ndm.ndvi_base

rain["y"] = rain.month.str[:4].astype(int); rain["m"] = rain.month.str[5:].astype(int)
b = rain[rain.y.isin(BASE)].groupby(["adm2_pcode", "m"]).rain_mm.mean().rename("rain_base")
rain = rain.merge(b, on=["adm2_pcode", "m"], how="left")
rain["rain_anom_pct"] = np.where(rain.rain_base > 5, 100 * (rain.rain_mm / rain.rain_base - 1), np.nan)

# ---------- Meher-season phenology per zone-year ----------
def phenology(s, y):
    """s: Series indexed by date (16-day NDVI) for one zone. Season window Mar 1 - Dec 31 of year y."""
    s = s[(s.index >= f"{y}-03-01") & (s.index <= f"{y}-10-15")].dropna()   # same window every year; 2026 data ends mid-October
    if len(s) < 14: return None
    sm_ = s.rolling(3, center=True, min_periods=2).mean()
    day = (sm_.index - pd.Timestamp(f"{y}-01-01")).days.values
    dd = np.arange(day.min(), day.max() + 1)
    v = np.interp(dd, day, sm_.values)
    pk_mask = (dd >= (pd.Timestamp(f"{y}-06-01") - pd.Timestamp(f"{y}-01-01")).days) & \
              (dd <= (pd.Timestamp(f"{y}-10-15") - pd.Timestamp(f"{y}-01-01")).days)
    if pk_mask.sum() < 30: return None
    ip = np.where(pk_mask)[0][np.argmax(v[pk_mask])]
    tr_i = np.argmin(v[:ip + 1]); trough, peak = v[tr_i], v[ip]
    amp = peak - trough
    if amp < 0.10: return None
    thr = trough + 0.5 * amp
    up = np.where(v[tr_i:ip + 1] >= thr)[0]
    if len(up) == 0: return None
    g = tr_i + up[0]
    after = np.where(v[ip:] <= thr)[0]
    end = ip + after[0] if len(after) else len(v) - 1      # season still running at the cut-off: length counted to 15 Oct
    seg = (dd >= 152) & (dd <= 288)
    return dict(greenup_doy=dd[g] + 1, peak_ndvi=peak, peak_doy=dd[ip] + 1, amplitude=amp,
                season_len=dd[int(end)] - dd[g], mean_jun_oct=v[seg].mean() if seg.any() else np.nan)

rows = []
for p, g in nd.groupby("adm2_pcode"):
    s = g.set_index("date").ndvi.sort_index()
    for y in YEARS:
        r = phenology(s, y)
        if r: rows.append(dict(adm2_pcode=p, year=y, **r))
ph = pd.DataFrame(rows)

# seasonal rain
def rsum(df, y, ms):
    return df[(df.y == y) & df.m.isin(ms)].groupby("adm2_pcode").rain_mm.sum()
rr = []
for y in YEARS:
    rr.append(pd.DataFrame({"jjas": rsum(rain, y, [6, 7, 8, 9]), "mam": rsum(rain, y, [3, 4, 5])}).assign(year=y).reset_index())
rs = pd.concat(rr)
for c in ["jjas", "mam"]:
    base = rs[rs.year.isin(BASE)].groupby("adm2_pcode")[c].mean().rename(c + "_base")
    rs = rs.merge(base, on="adm2_pcode"); rs[c + "_anom"] = 100 * (rs[c] / rs[c + "_base"] - 1)
ph = ph.merge(rs[["adm2_pcode", "year", "jjas_anom", "mam_anom"]], on=["adm2_pcode", "year"], how="left")

# deviation from each zone's own 2018-2024 baseline
METRICS = ["greenup_doy", "peak_ndvi", "season_len", "mean_jun_oct"]
for m in METRICS:
    base = ph[ph.year.isin(BASE)].groupby("adm2_pcode")[m].mean().rename(m + "_base")
    nb = ph[ph.year.isin(BASE)].groupby("adm2_pcode")[m].count()
    ph = ph.merge(base, on="adm2_pcode", how="left")
    ph = ph.merge(nb.rename("nb_" + m), on="adm2_pcode", how="left")
    ph[m + "_dev"] = ph[m] - ph[m + "_base"]
    ph.loc[ph["nb_" + m] < 4, m + "_dev"] = np.nan        # need >=4 baseline years

# rainfall adjustment: fit dev ~ rain anomalies on baseline+2025 zone-years (before/outside the usage window),
# then use residuals for 2025 (placebo) and 2026
for m in METRICS:
    fit = ph[(ph.year <= 2025)].dropna(subset=[m + "_dev", "jjas_anom", "mam_anom"])
    X = sm.add_constant(fit[["jjas_anom", "mam_anom"]]); res = sm.OLS(fit[m + "_dev"], X).fit()
    ok = ph[["jjas_anom", "mam_anom"]].notna().all(axis=1)
    pred = pd.Series(np.nan, index=ph.index)
    pred[ok] = res.predict(sm.add_constant(ph.loc[ok, ["jjas_anom", "mam_anom"]], has_constant="add"))
    ph[m + "_adj"] = ph[m + "_dev"] - pred
    ph[m + "_adj"] = ph[m + "_adj"] - ph.groupby("year")[m + "_adj"].transform("median")   # remove nationwide shift (sensor drift, country-wide weather)
ph.to_csv(f"{D}/phenology_zone_year.csv", index=False)

# ---------- usage per zone ----------
pop["pop_k"] = pop.pop2020 / 1000
u = use.groupby("adm2_pcode")[["queries", "weather", "planting", "wp", "pest", "fert"]].sum().reset_index()
um = use[use.month.isin(["2026-03", "2026-04", "2026-05"])].groupby("adm2_pcode")[["queries", "planting", "wp"]].sum().add_suffix("_mam").reset_index()
z = pop.merge(u, on="adm2_pcode", how="left").merge(um, on="adm2_pcode", how="left").fillna({c: 0 for c in u.columns[1:]} | {"queries_mam": 0, "planting_mam": 0, "wp_mam": 0})
z["q_per_1000"] = z.queries / z.pop_k
z["wp_share"] = np.where(z.queries > 0, z.wp / z.queries, np.nan)
z["plant_mam_per_1000"] = z.planting_mam / z.pop_k
z["urban"] = z.adm2_name.isin(["Region 14", "Dire Dawa", "Finfine Special"])
z["analysed"] = (z.queries >= 30) & ~z.urban
# regions named in public Digital Green project documents (Oromia, former SNNP = South/Central Ethiopia, Sidama)
z["documented"] = z.adm1_name.isin(["Oromia", "SNNP", "Sidama"])
a_ = z[z.analysed].q_per_1000
t1, t2 = a_.quantile([1/3, 2/3])
z["tier"] = np.where(z.analysed, np.where(z.q_per_1000 >= t2, "high", np.where(z.q_per_1000 >= t1, "mid", "low")), np.where(z.queries > 0, "minimal", "none"))
# zone baseline covariates
cov = ph[ph.year.isin(BASE)].groupby("adm2_pcode").agg(base_peak=("peak_ndvi", "mean"), base_greenup=("greenup_doy", "mean")).reset_index()
z = z.merge(cov, on="adm2_pcode", how="left")
z["log_pop_density"] = np.log(z.pop2020 / z.area_sqkm.clip(lower=1))
z.to_csv(f"{D}/zone_summary.csv", index=False)

# ---------- tests ----------
out = []
for y in YEARS[1:]:                                    # 2019..2026; only 2026 can be a response window
    for m in METRICS:
        d = ph[ph.year == y][["adm2_pcode", m + "_adj", m + "_dev"]].merge(z[z.analysed][["adm2_pcode", "q_per_1000", "wp_share", "plant_mam_per_1000", "base_peak", "log_pop_density"]], on="adm2_pcode").dropna()
        if len(d) < 15: continue
        for u_ in ["q_per_1000", "wp_share", "plant_mam_per_1000"]:
            r, p = stats.spearmanr(d[u_], d[m + "_adj"])
            out.append(dict(year=y, metric=m, usage=u_, n=len(d), spearman=r, p=p))
        # within-region: subtract region means so zones are only compared with neighbours in the same region
        dd = d.merge(z[["adm2_pcode", "adm1_name"]], on="adm2_pcode")
        dd = dd[dd.groupby("adm1_name").adm2_pcode.transform("size") >= 3]
        if len(dd) >= 15:
            for u_ in ["q_per_1000", "wp_share"]:
                xx = dd[u_] - dd.groupby("adm1_name")[u_].transform("mean"); yy = dd[m + "_adj"] - dd.groupby("adm1_name")[m + "_adj"].transform("mean")
                r, p = stats.spearmanr(xx, yy)
                out.append(dict(year=y, metric=m, usage=u_ + "_within_region", n=len(dd), spearman=r, p=p))
t = pd.DataFrame(out); t.to_csv(f"{D}/test_results.csv", index=False)

# regression with controls for 2026 (and 2025 placebo)
reg = []
for y in [2026]:
    for m in METRICS:
        d = ph[ph.year == y][["adm2_pcode", m + "_adj"]].merge(z[z.analysed], on="adm2_pcode").dropna(subset=[m + "_adj", "q_per_1000", "base_peak", "log_pop_density"])
        if len(d) < 15: continue
        d["lq"] = np.log1p(d.q_per_1000)
        X = sm.add_constant(d[["lq", "base_peak", "log_pop_density"]]); r = sm.OLS(d[m + "_adj"], X).fit(cov_type="HC3")
        reg.append(dict(year=y, metric=m, n=len(d), coef_log_usage=r.params["lq"], se=r.bse["lq"], p=r.pvalues["lq"]))
rg = pd.DataFrame(reg); rg.to_csv(f"{D}/regression_results.csv", index=False)
print("zones analysed:", int(z.analysed.sum()))
print(t[t.year >= 2026].to_string(float_format=lambda v: f"{v:.3f}"))
print(rg.to_string(float_format=lambda v: f"{v:.4f}"))
# how unusual is 2026 relative to the placebo years?
pl = t[(t.year < 2025) & (t.usage == "q_per_1000")].groupby("metric").spearman.agg(["mean", "std", "min", "max"])
print("\nyardstick (2019-2024) Spearman usage vs adjusted deviation:\n", pl)

# tier means: 2026 vs the same tiers in earlier years (usage did not exist then, so any gap is just how these zones normally vary)
tier_rows = []
for m in METRICS:
    d = ph.merge(z[z.analysed][["adm2_pcode", "tier", "documented"]], on="adm2_pcode")
    for tier in ["low", "mid", "high"]:
        yr = d[(d.tier == tier)].groupby("year")[m + "_adj"].mean()
        e = yr[(yr.index >= 2019) & (yr.index <= 2024)]
        tier_rows.append(dict(metric=m, tier=tier, n=int(d[(d.tier == tier) & (d.year == 2026)][m + "_adj"].count()),
                              y2026=yr.get(2026, np.nan), prior_mean=e.mean(), prior_min=e.min(), prior_max=e.max()))
tiers = pd.DataFrame(tier_rows); tiers.to_csv(f"{D}/tier_summary.csv", index=False)
print("\ntier means (rainfall-adjusted deviation)\n", tiers.round(3).to_string())
doc_rows = []
for dflag in [True, False]:
    for m in METRICS:
        d = ph[ph.year == 2026][["adm2_pcode", m + "_adj"]].merge(z[z.analysed & (z.documented == dflag)], on="adm2_pcode").dropna(subset=[m + "_adj"])
        if len(d) >= 8:
            r, p = stats.spearmanr(d.q_per_1000, d[m + "_adj"]); doc_rows.append(dict(documented=dflag, metric=m, n=len(d), spearman=r, p=p))
docs = pd.DataFrame(doc_rows); print("\ndocumented vs other regions\n", docs.round(3).to_string())

# ---------- tool data ----------
months = [f"{y}-{m:02d}" for y in (2024, 2025, 2026) for m in range(1, 13) if (y, m) <= (2026, 10)]
zones = []
nd_i = ndm.set_index(["adm2_pcode", "month"]); rn_i = rain.set_index(["adm2_pcode", "month"]); us_i = use.set_index(["adm2_pcode", "month"])
def val(df, key, col):
    try:
        v = df.loc[key, col]
        return None if pd.isna(v) else round(float(v), 3)
    except KeyError:
        return None
for _, r in z.iterrows():
    p = r.adm2_pcode
    zones.append(dict(
        pcode=p, name=r.adm2_name, region=r.adm1_name, pop=int(r.pop2020), area=round(r.area_sqkm),
        queries_total=int(r.queries), q_per_1000=round(r.q_per_1000, 4), wp_share=None if pd.isna(r.wp_share) else round(r.wp_share, 3),
        analysed=bool(r.analysed), urban=bool(r.urban), tier=r.tier, documented=bool(r.documented),
        ndvi=[val(nd_i, (p, m), "ndvi") for m in months], ndvi_anom=[val(nd_i, (p, m), "ndvi_anom") for m in months],
        rain=[val(rn_i, (p, m), "rain_mm") for m in months], rain_anom=[val(rn_i, (p, m), "rain_anom_pct") for m in months],
        q=[int(us_i.loc[(p, m), "queries"]) if (p, m) in us_i.index else 0 for m in months],
        wp=[int(us_i.loc[(p, m), "wp"]) if (p, m) in us_i.index else 0 for m in months],
        mx_weather=[int(us_i.loc[(p, m), "weather"]) if (p, m) in us_i.index else 0 for m in months],
        mx_planting=[int(us_i.loc[(p, m), "planting"]) if (p, m) in us_i.index else 0 for m in months],
        mx_pest=[int(us_i.loc[(p, m), "pest"]) if (p, m) in us_i.index else 0 for m in months],
        mx_fert=[int(us_i.loc[(p, m), "fert"]) if (p, m) in us_i.index else 0 for m in months],
        pheno={str(int(y)): {k: (None if pd.isna(row[k]) else round(float(row[k]), 2)) for k in ["greenup_doy", "peak_ndvi", "season_len", "greenup_doy_dev", "peak_ndvi_dev", "season_len_dev", "greenup_doy_adj", "peak_ndvi_adj", "season_len_adj"]}
               for y, row in ph[ph.adm2_pcode == p].set_index("year", drop=False).iterrows() if y >= 2024}))
json.dump(dict(months=months, zones=zones,
               tests=t[t.year >= 2024].round(4).to_dict("records"), tiers=tiers.round(4).to_dict("records"), docs=docs.round(4).to_dict("records"), reg=rg.round(4).to_dict("records"),
               placebo=pl.round(4).reset_index().to_dict("records")), open(f"{D}/tool_data.json", "w"))
print("tool_data.json written;", len(zones), "zones x", len(months), "months")
