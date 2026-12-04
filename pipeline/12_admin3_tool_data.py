"""Satellite series and Meher-season markers per admin-3 woreda, written as data/tool_data3.json for the web tool.

Same definitions as 05_analysis.py (2018-24 baseline, same phenology rule, same rainfall adjustment fitted on
2019-2025 zone-years). FarmerChat usage is not recomputed: it only exists at admin-2, so the tool reads it from
each woreda's parent zone.
"""
import warnings; warnings.filterwarnings("ignore")
import json, numpy as np, pandas as pd
ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"; D = f"{ROOT}/data"
BASE = range(2018, 2025); YEARS = list(range(2018, 2027)); METRICS = ["greenup_doy", "peak_ndvi", "season_len"]
P = "adm3_pcode"
zs = pd.read_csv(f"{D}/zone3_pop.csv")
nd = pd.read_csv(f"{D}/ndvi3_16day.csv", parse_dates=["date"])
rain = pd.read_csv(f"{D}/rain3_monthly.csv")

# ---- monthly NDVI + anomalies ----
nd["month"] = nd.date.dt.strftime("%Y-%m")
ndm = nd.groupby([P, "month"]).ndvi.mean().reset_index()
ndm["y"] = ndm.month.str[:4].astype(int); ndm["m"] = ndm.month.str[5:].astype(int)
ndm = ndm.merge(ndm[ndm.y.isin(BASE)].groupby([P, "m"]).ndvi.mean().rename("ndvi_base"), on=[P, "m"], how="left")
ndm["ndvi_anom"] = ndm.ndvi - ndm.ndvi_base
rain["y"] = rain.month.str[:4].astype(int); rain["m"] = rain.month.str[5:].astype(int)
rain = rain.merge(rain[rain.y.isin(BASE)].groupby([P, "m"]).rain_mm.mean().rename("rain_base"), on=[P, "m"], how="left")
rain["rain_anom_pct"] = np.where(rain.rain_base > 5, 100 * (rain.rain_mm / rain.rain_base - 1), np.nan)

def phenology(s, y):
    s = s[(s.index >= f"{y}-03-01") & (s.index <= f"{y}-10-15")].dropna()
    if len(s) < 14: return None
    sm_ = s.rolling(3, center=True, min_periods=2).mean()
    day = (sm_.index - pd.Timestamp(f"{y}-01-01")).days.values
    dd = np.arange(day.min(), day.max() + 1); v = np.interp(dd, day, sm_.values)
    pk = (dd >= (pd.Timestamp(f"{y}-06-01") - pd.Timestamp(f"{y}-01-01")).days) & (dd <= (pd.Timestamp(f"{y}-10-15") - pd.Timestamp(f"{y}-01-01")).days)
    if pk.sum() < 30: return None
    ip = np.where(pk)[0][np.argmax(v[pk])]; ti = np.argmin(v[:ip + 1]); trough, peak = v[ti], v[ip]; amp = peak - trough
    if amp < 0.10: return None
    thr = trough + 0.5 * amp
    up = np.where(v[ti:ip + 1] >= thr)[0]
    if len(up) == 0: return None
    g = ti + up[0]; after = np.where(v[ip:] <= thr)[0]; end = ip + after[0] if len(after) else len(v) - 1
    return dict(greenup_doy=dd[g] + 1, peak_ndvi=peak, season_len=dd[int(end)] - dd[g])
rows = []
for p, g in nd.groupby(P):
    s = g.set_index("date").ndvi.sort_index()
    for y in YEARS:
        r = phenology(s, y)
        if r: rows.append(dict(**{P: p}, year=y, **r))
ph = pd.DataFrame(rows)
rr = []
for y in YEARS:
    f = lambda ms: rain[(rain.y == y) & rain.m.isin(ms)].groupby(P).rain_mm.sum()
    rr.append(pd.DataFrame({"jjas": f([6, 7, 8, 9]), "mam": f([3, 4, 5])}).assign(year=y).reset_index())
rs = pd.concat(rr)
for c in ["jjas", "mam"]:
    rs = rs.merge(rs[rs.year.isin(BASE)].groupby(P)[c].mean().rename(c + "_base"), on=P); rs[c + "_anom"] = 100 * (rs[c] / rs[c + "_base"] - 1)
ph = ph.merge(rs[[P, "year", "jjas_anom", "mam_anom"]], on=[P, "year"], how="left")
for m in METRICS:
    ph = ph.merge(ph[ph.year.isin(BASE)].groupby(P)[m].mean().rename(m + "_base"), on=P, how="left")
    ph = ph.merge(ph[ph.year.isin(BASE)].groupby(P)[m].count().rename("nb_" + m), on=P, how="left")
    ph[m + "_dev"] = ph[m] - ph[m + "_base"]; ph.loc[ph["nb_" + m] < 4, m + "_dev"] = np.nan
for m in METRICS:
    fit = ph[ph.year <= 2025].dropna(subset=[m + "_dev", "jjas_anom", "mam_anom"])
    X = np.c_[np.ones(len(fit)), fit.jjas_anom, fit.mam_anom]; b = np.linalg.lstsq(X, fit[m + "_dev"].values, rcond=None)[0]
    ok = ph[["jjas_anom", "mam_anom"]].notna().all(axis=1)
    pred = pd.Series(np.nan, index=ph.index); pred[ok] = np.c_[np.ones(ok.sum()), ph.loc[ok, "jjas_anom"], ph.loc[ok, "mam_anom"]] @ b
    ph[m + "_adj"] = ph[m + "_dev"] - pred
    ph[m + "_adj"] -= ph.groupby("year")[m + "_adj"].transform("median")
ph.to_csv(f"{D}/phenology3_zone_year.csv", index=False)

# ---- tool data ----
months = [f"{y}-{m:02d}" for y in (2024, 2025, 2026) for m in range(1, 13) if (y, m) <= (2026, 10)]
nd_i = ndm.set_index([P, "month"]); rn_i = rain.set_index([P, "month"])
def val(df, key, col):
    try:
        v = df.loc[key, col]; return None if pd.isna(v) else round(float(v), 3)
    except KeyError: return None
phk = ph.set_index([P, "year"])
cols = ["greenup_doy", "peak_ndvi", "season_len", "greenup_doy_dev", "peak_ndvi_dev", "season_len_dev", "greenup_doy_adj", "peak_ndvi_adj", "season_len_adj"]
zones = []
for _, r in zs.iterrows():
    p = r[P]
    pheno = {}
    for y in (2024, 2025, 2026):
        if (p, y) in phk.index:
            row = phk.loc[(p, y)]; pheno[str(y)] = {k: (None if pd.isna(row[k]) else round(float(row[k]), 2)) for k in cols}
    zones.append(dict(pcode=p, name=r.adm3_name, parent=r.adm2_pcode, parent_name=r.adm2_name, region=r.adm1_name, pop=int(r.pop2020), area=round(r.area_sqkm, 1),
                      ndvi=[val(nd_i, (p, m), "ndvi") for m in months], ndvi_anom=[val(nd_i, (p, m), "ndvi_anom") for m in months],
                      rain=[val(rn_i, (p, m), "rain_mm") for m in months], rain_anom=[val(rn_i, (p, m), "rain_anom_pct") for m in months], pheno=pheno))
json.dump(dict(months=months, zones=zones), open(f"{D}/tool_data3.json", "w"), separators=(",", ":"))
print("tool_data3.json:", len(zones), "woredas; with 2026 season markers:", sum("2026" in z["pheno"] for z in zones),
      "| with any NDVI:", sum(any(v is not None for v in z["ndvi"]) for z in zones))
