"""Step 18: package the new onset estimates and Earth Engine soil data for the web tool -> data/compare.json.

Adds to (never replaces) the registry onset in data/onset.json, so the tool can show the sources side by side.
Inputs : data/onset_estimates_2026.csv (16_onset_chirps.py)  and  data/ee_soil_woredas.csv (17_ee_soil.py)
Output : per woreda  v3 / ee = onset day of year from our rule on CHIRPS v3 daily / Earth Engine CHIRPS v2 daily,
         clay, sand, ph, soc, n = iSDAsoil 0-20 cm,  sm / smb = ERA5-Land layer-1 soil moisture May..Sep 2026 / 2018-25 same month.
"""
import json
import numpy as np, pandas as pd
ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"; D = f"{ROOT}/data"


def clean(v, nd):
    return None if pd.isna(v) else round(float(v), nd)


est = pd.read_csv(f"{D}/onset_estimates_2026.csv").set_index("adm3_pcode")
soil = pd.read_csv(f"{D}/ee_soil_woredas.csv", index_col=0)
doy = lambda s: s.map(lambda v: None if pd.isna(v) else int(pd.Timestamp(v).dayofyear))
est["v3d"], est["eed"] = doy(est["v3_onset"]), doy(est["ee_onset"])
months = ["05", "06", "07", "08", "09"]
w = {}
for p in sorted(set(est.index) | set(soil.index)):
    r = {}
    if p in est.index: r.update(v3=est.at[p, "v3d"], ee=est.at[p, "eed"])
    if p in soil.index:
        s = soil.loc[p]
        r.update(clay=clean(s["clay_pct_0_20"], 1), sand=clean(s["sand_pct_0_20"], 1), ph=clean(s["ph_0_20"], 2),
                 soc=clean(s["soc_g_kg_0_20"], 1), n=clean(s["n_g_kg_0_20"], 2),
                 sm=[clean(s[f"sm1_2026_{m}"], 3) for m in months], smb=[clean(s[f"sm1_base_{m}"], 3) for m in months])
    w[p] = {k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in r.items()}
meta = {"rule": "from 15 May, the first day that starts at least 20 mm of rain over 3 days, with no 7-day dry spell (days under 1 mm) in the next 21 days",
        "v3": "CHIRPS v3.0 daily (sat), read from data.chc.ucsb.edu", "ee": "CHIRPS v2 daily, Google Earth Engine (UCSB-CHG/CHIRPS/DAILY)"}
json.dump({"meta": meta, "w": w}, open(f"{D}/compare.json", "w"), separators=(",", ":"))
print(len(w), "woredas;", sum(1 for v in w.values() if v.get("v3") is not None), "with our v3 onset;",
      sum(1 for v in w.values() if v.get("clay") is not None), "with soil")
