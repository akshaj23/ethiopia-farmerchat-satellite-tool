"""Step 19: which crops are grown where, from HarvestStat Africa v1.2 (official subnational crop statistics) -> data/crop_mix.json.

Per HarvestStat unit (77 zone-level units in Ethiopia): share of harvested area by crop, Meher season, good-quality records
(qc_flag 0), harvest years 2016-2021 pooled (2021 is the latest year with good Meher data). Belg is a small season and is left out.
Satellite crop maps (WorldCereal) cannot separate teff, sorghum, barley or wheat; this table can.

Units are zones, so woredas (admin 3) and the tool's admin-2 zones INHERIT the crop mix of the HarvestStat unit that contains
their centre point, the same way woredas inherit FarmerChat usage from their parent zone. Units that are far from any centre
point get no value.
Writes data/crop_mix.json:  units {fnid: {name, n_years, total_ha, shares{crop: share}, top[...]}},  w3 {adm3_pcode: fnid},  w2 {adm2_pcode: fnid}
"""
import json
import geopandas as gpd, numpy as np, pandas as pd
ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"; D = f"{ROOT}/data"
Y0, Y1 = 2016, 2021

h = pd.read_csv(f"{ROOT}/raw_data/harveststat/hvstat_africa_data_v1.2.csv", low_memory=False)
h = h[(h.country == "Ethiopia") & (h.season_name == "Meher") & (h.qc_flag == 0) & h.harvest_year.between(Y0, Y1) & (h.area > 0)]
a = h.groupby(["fnid", "product"]).area.sum().reset_index()
yrs = h.groupby("fnid").harvest_year.nunique()
units = {}
names = gpd.read_file(f"{D}/hs_units_ET.geojson").set_index("adm2_pcode")
for f, gg in a.groupby("fnid"):
    tot = gg.area.sum(); gg = gg.assign(share=gg.area / tot).sort_values("share", ascending=False)
    keep = gg[gg.share >= 0.01]
    sh = {r["product"]: round(float(r.share), 4) for _, r in keep.iterrows()}
    sh["Other crops"] = round(float(1 - sum(sh.values())), 4)
    nm = f"{names.at[f, 'admin_2']}, {names.at[f, 'admin_1']}" if f in names.index else f
    units[f] = dict(name=nm, n_years=int(yrs[f]), total_ha=int(tot / yrs[f]), shares=sh, top=[k for k in sh if k != "Other crops"][:3])

# ---- map woredas and zones onto HarvestStat units by their centre point
hs = gpd.read_file(f"{D}/hs_units_ET.geojson")[["adm2_pcode", "geometry"]].rename(columns={"adm2_pcode": "fnid"})
hs = hs[hs.fnid.isin(units)].to_crs(32637)


def assign(path, code, max_km=30):
    g = gpd.read_file(path).to_crs(32637)[[code, "geometry"]]
    pts = g.copy(); pts["geometry"] = g.geometry.representative_point()
    j = gpd.sjoin(pts, hs, how="left", predicate="within").drop_duplicates(code)
    miss = j.fnid.isna()
    if miss.any():
        n = gpd.sjoin_nearest(pts[pts[code].isin(j[miss][code])], hs, how="left", max_distance=max_km * 1000, distance_col="dist").drop_duplicates(code)
        j = j.set_index(code); j.loc[n[code].values, "fnid"] = n.fnid.values; j = j.reset_index()
    return {r[code]: r.fnid for _, r in j.iterrows() if isinstance(r.fnid, str)}, len(g), int(miss.sum())


w3, n3, f3 = assign(f"{D}/zones_admin3.geojson", "adm3_pcode")
w2, n2, f2 = assign(f"{D}/zones_admin2.geojson", "adm2_pcode")
json.dump(dict(years=[Y0, Y1], units=units, w3=w3, w2=w2), open(f"{D}/crop_mix.json", "w"), separators=(",", ":"))

print(f"{len(units)} HarvestStat units with Meher crop data, {Y0}-{Y1}; median years per unit {int(yrs.median())}")
print(f"woredas matched {len(w3)}/{n3} ({f3} needed the nearest-unit fallback); admin-2 zones matched {len(w2)}/{n2} ({f2} fallback)")
top = pd.Series([u["top"][0] for u in units.values()]).value_counts()
print("dominant crop (by area) across HarvestStat units:", top.to_dict())
tot = pd.Series({c: sum(u["total_ha"] * u["shares"].get(c, 0) for u in units.values()) for c in {c for u in units.values() for c in u["shares"]}})
print("share of all Meher area:", (tot / tot.sum() * 100).round(1).sort_values(ascending=False).head(8).to_dict())
