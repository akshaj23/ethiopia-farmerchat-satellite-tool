"""Step 21: package crop data for the web tool -> data/crop_tool.json.

  grown : HarvestStat zone crop mix (19_crop_mix.py): units{fnid: {n name, y years, t top crop, s shares of Meher area}}, w2 / w3 lookups
  asked : share of crop-mentioning FarmerChat queries that name each crop, per region and nationwide (20_query_crops.py, counts only)
Regions are as the tool names them. Regions with fewer than MIN crop-mentioning queries are left out. About 44% of Ethiopian
queries in the public file have no region, so the regional figures use only the located queries; the national figures use all.
"""
import importlib.util, json
import pandas as pd
ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"; D = f"{ROOT}/data"; MIN = 20
sp = importlib.util.spec_from_file_location("qc", f"{ROOT}/pipeline/20_query_crops.py"); qc = importlib.util.module_from_spec(sp); sp.loader.exec_module(qc)
CROPS = qc.CROPS
TOOL_REGION = {"Benishangul Gumuz": "Benishangul-Gumuz"}

mix = json.load(open(f"{D}/crop_mix.json"))
units = {f: dict(n=u["name"], y=u["n_years"], t=u["top"][0], s=dict(u["shares"])) for f, u in mix["units"].items()}

z = pd.read_csv(f"{D}/query_crops_region.csv")
z = z[z.region.notna()]
asked = {}
for i, r in z.iterrows():
    if r.crop_queries < MIN: continue
    asked[TOOL_REGION.get(r.region, r.region)] = dict(q=int(r.queries), c=int(r.crop_queries),
        m={c: round(float(r[c] / r.crop_queries), 4) for c in CROPS if r[c] > 0})
allq = pd.read_csv(f"{D}/query_crops_region.csv")
tot_q, tot_c = int(allq.queries.sum()), int(allq.crop_queries.sum())
nat_m = {c: round(float(allq[c].sum() / tot_c), 4) for c in CROPS if allq[c].sum() > 0}
ha = {f: u["total_ha"] for f, u in mix["units"].items()}
nat_area = {c: round(sum(ha[f] * sum(mix["units"][f]["shares"].get(p, 0) for p in prods) for f in ha) / sum(ha.values()), 4)
            for c, (_, prods) in CROPS.items() if prods}
out = dict(years=mix["years"], units=units, w2=mix["w2"], w3=mix["w3"], asked=asked,
           national=dict(q=tot_q, c=tot_c, m=nat_m, area=nat_area, located=int(z.queries.sum())))
json.dump(out, open(f"{D}/crop_tool.json", "w"), separators=(",", ":"))
print(f"{len(units)} units; w3 {len(mix['w3'])}, w2 {len(mix['w2'])}; regions with query shares: {sorted(asked)}")
print(f"queries {tot_q:,} ({out['national']['located']:,} with a region); crop-mentioning {tot_c:,}")
