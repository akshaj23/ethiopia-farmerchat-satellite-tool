"""Step 20: pair the crops farmers ask about (FarmerChat query text) with the crops actually grown (HarvestStat, step 19).

    python3 pipeline/20_query_crops.py /path/to/farmerchat.parquet      (.csv also works)

Two modes, chosen from the columns in the file:
  ZONE mode   (needs user_geo_level3, as the file 02_usage.py reads): queries are matched to admin-2 zones with
              data/zone_crosswalk.csv, then to the HarvestStat unit that holds the zone (data/crop_mix.json).
  REGION mode (no user_geo_level3, e.g. the public Hugging Face file DigiGreen/farmerchat-queries-large): only Ethiopian rows
              are used and queries are compared with the crop mix of the same REGION (HarvestStat units pooled by region).
Needs columns: query, user_geo_level2, query_year_month (+ user_country in region mode).

For each crop:
  - queries that mention it (simple whole-word keyword match on the English text: teff/tef, maize/corn, ...), per zone and per month
  - across zones with enough crop-mentioning queries: rank correlation between the crop's share of mentions and its share of area
Writes data/query_crops_zone.csv, data/query_crops_month.csv and prints the summary.  Counts only: no query text is written out.
Keyword matching misses other languages and misspellings, and a mention is not the same as the farmer growing the crop.
"""
import json, re, sys
import numpy as np, pandas as pd
from scipy import stats
ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"; D = f"{ROOT}/data"
MIN_MENTIONS = 20      # zones with fewer crop-mentioning queries are left out of the correlation

# crop -> (regex on lower-cased query, HarvestStat product names that count as the same crop)
CROPS = {
    "Teff": (r"\bteff\b|\btef\b", ["Teff"]),
    "Maize": (r"\bmaize\b|\bcorn\b", ["Maize"]),
    "Wheat": (r"\bwheat\b", ["Wheat"]),
    "Barley": (r"\bbarley\b", ["Barley"]),
    "Sorghum": (r"\bsorghum\b", ["Sorghum"]),
    "Millet": (r"\bmillet\b", ["Millet"]),
    "Coffee": (r"\bcoffee\b", ["Coffee"]),
    "Faba/field beans and peas": (r"\bfava\b|\bfaba\b|\bbroad bean|\bfield pea|\bpeas?\b|\bbeans?\b|\bharicot\b", ["Fava Bean", "Field Peas", "Beans (White)"]),
    "Chickpea and lentil": (r"\bchick ?peas?\b|\blentils?\b", ["Chick Peas", "Lentils"]),
    "Potato": (r"\bpotato", ["Potato"]),
    "Sesame": (r"\bsesame\b", ["Sesame Seed"]),
    "Sugarcane": (r"\bsugar ?cane\b", ["Sugarcane"]),
    "Banana": (r"\bbanana", ["Banana"]),
    "Enset": (r"\benset\b|\bfalse banana\b", []),
    "Onion, tomato, vegetables": (r"\bonions?\b|\btomato|\bcabbage\b|\bpepper\b|\bvegetable", []),
}


def load(path):
    d = pd.read_parquet(path) if path.endswith(".parquet") else pd.read_csv(path)
    need = {"query", "user_geo_level2", "user_geo_level3", "query_year_month"}
    miss = need - set(d.columns)
    if miss: sys.exit(f"missing columns: {sorted(miss)}")
    x = pd.read_csv(f"{D}/zone_crosswalk.csv")
    d["level3"] = d.user_geo_level3.fillna("").str.strip()
    d = d.merge(x[["level2", "level3", "adm2_pcode"]].rename(columns={"level2": "user_geo_level2"}), on=["user_geo_level2", "level3"], how="left")
    return d[d.adm2_pcode.notna()].copy()


def tag(d):
    q = d["query"].fillna("").str.lower()
    for c, (rx, _) in CROPS.items(): d[c] = q.str.contains(rx, regex=True)
    d["any_crop"] = d[list(CROPS)].any(axis=1)
    return d


def area_share(mix, hs_id, crop):
    u = mix["units"].get(hs_id)
    return None if u is None else sum(u["shares"].get(p, 0) for p in CROPS[crop][1]) if CROPS[crop][1] else None


REGION_NAME = {"Benishangul-Gumuz": "Benishangul Gumuz", "Southern Nations, Nationalities and Peoples": "SNNPR", "Sidama Region": "Sidama", "Oromia Region": "Oromia"}


def region_area_share(mix):
    """crop share of area per region, from HarvestStat units pooled by admin_1 (weighted by each unit's area)."""
    import geopandas as gpd
    adm1 = gpd.read_file(f"{D}/hs_units_ET.geojson").set_index("adm2_pcode").admin_1.to_dict()
    tot, by = {}, {}
    for f, u in mix["units"].items():
        r = adm1.get(f)
        if r is None: continue
        for crop, (_, prods) in CROPS.items():
            by.setdefault(r, {}).setdefault(crop, 0.0)
            by[r][crop] += u["total_ha"] * sum(u["shares"].get(p, 0) for p in prods)
        tot[r] = tot.get(r, 0) + u["total_ha"]
    return {r: {c: v / tot[r] for c, v in cs.items()} for r, cs in by.items()}


def main_region(path):
    import pyarrow.parquet as pq
    cols = ["query", "user_country", "user_geo_level2", "query_year_month"]
    d = pd.read_parquet(path, columns=cols, filters=[("user_country", "==", "Ethiopia")]) if path.endswith(".parquet") else pd.read_csv(path, usecols=cols).query("user_country == 'Ethiopia'")
    d["region"] = d.user_geo_level2.fillna("").map(lambda r: REGION_NAME.get(r, r))
    d = tag(d); mix = json.load(open(f"{D}/crop_mix.json")); area = region_area_share(mix)
    print(f"{len(d):,} Ethiopian queries ({d.query_year_month.min()} to {d.query_year_month.max()}); {int(d.any_crop.sum()):,} ({d.any_crop.mean() * 100:.1f}%) mention at least one crop")
    z = d.groupby("region").agg(queries=("query", "size"), crop_queries=("any_crop", "sum"), **{c: (c, "sum") for c in CROPS}).reset_index()
    z["has_area_data"] = z.region.isin(area); z.to_csv(f"{D}/query_crops_region.csv", index=False)
    m = d.groupby("query_year_month").agg(queries=("query", "size"), **{c: (c, "sum") for c in CROPS}).reset_index().rename(columns={"query_year_month": "month"})
    m.to_csv(f"{D}/query_crops_month.csv", index=False)
    ment = z[list(CROPS)].sum()
    print("\nnationwide: share of crop-mentioning queries vs share of Meher area (a query can name several crops)")
    nat = {c: sum(area[r].get(c, 0) * mix_tot for r, mix_tot in _region_ha(mix).items() if r in area) for c in CROPS}
    ha = sum(_region_ha(mix).values())
    for c in CROPS:
        if ment[c] == 0: continue
        a = f"{nat[c] / ha * 100:5.1f}%" if CROPS[c][1] else "   n/a"
        print(f"  {c:28s} {ment[c] / ment.sum() * 100:5.1f}% of mentions | {a} of area | {int(ment[c]):,} queries")
    ok = z[(z.crop_queries >= MIN_MENTIONS) & z.has_area_data]
    print(f"\nregions with at least {MIN_MENTIONS} crop-mentioning queries and HarvestStat data: {len(ok)} of {len(z)} ({', '.join(z[~z.has_area_data].region)} have none)")
    for r in ok.sort_values("crop_queries", ascending=False).itertuples():
        asked = sorted(((z.loc[r.Index, c], c) for c in CROPS), reverse=True)[:3]
        grown = sorted(((area[r.region].get(c, 0), c) for c in CROPS if CROPS[c][1]), reverse=True)[:3]
        print(f"  {r.region:18s} {int(r.crop_queries):5d} crop queries | asked most: {', '.join(c for _, c in asked)} | grown most: {', '.join(c for _, c in grown)}")
    if len(ok) >= 6:
        print("\nrank correlation across regions, crop's share of mentions vs share of area (few regions: rough guide only)")
        for c in CROPS:
            if not CROPS[c][1]: continue
            ms = (ok[c] / ok.crop_queries).values; ar = np.array([area[r].get(c, 0) for r in ok.region], dtype=float)
            if np.std(ms) == 0 or np.std(ar) == 0: continue
            r_, p_ = stats.spearmanr(ms, ar); print(f"  {c:28s} rho {r_:+.2f}  p {p_:.3f}  (n={len(ok)} regions)")
    timing(m)


def timing(m, min_q=500):
    """Mentions per 1,000 queries by month (raw counts would just follow how many queries each month had)."""
    t = m[m.queries >= min_q].set_index("month")
    rate = t[list(CROPS)].div(t.queries, axis=0) * 1000
    print(f"\nmonth with the highest rate of mentions per 1,000 queries (months with at least {min_q} queries: {t.index.min()} to {t.index.max()}, {len(t)} months):")
    for c in CROPS:
        if t[c].sum() >= 100: print(f"  {c:28s} peak {rate[c].idxmax()}  {rate[c].max():5.1f} per 1,000  (lowest {rate[c].min():.1f})")
    rate.round(2).to_csv(f"{D}/query_crops_month_rate.csv")


def _region_ha(mix):
    import geopandas as gpd
    adm1 = gpd.read_file(f"{D}/hs_units_ET.geojson").set_index("adm2_pcode").admin_1.to_dict(); out = {}
    for f, u in mix["units"].items():
        if f in adm1: out[adm1[f]] = out.get(adm1[f], 0) + u["total_ha"]
    return out


def main(path):
    d = tag(load(path)); mix = json.load(open(f"{D}/crop_mix.json"))
    print(f"{len(d)} queries matched to a zone; {int(d.any_crop.sum())} ({d.any_crop.mean() * 100:.1f}%) mention at least one crop")
    z = d.groupby("adm2_pcode").agg(queries=("query", "size"), crop_queries=("any_crop", "sum"), **{c: (c, "sum") for c in CROPS}).reset_index()
    z["hs_unit"] = z.adm2_pcode.map(mix["w2"])
    z.to_csv(f"{D}/query_crops_zone.csv", index=False)
    m = d.groupby("query_year_month").agg(queries=("query", "size"), **{c: (c, "sum") for c in CROPS}).reset_index().rename(columns={"query_year_month": "month"})
    m.to_csv(f"{D}/query_crops_month.csv", index=False)
    tot = z[list(CROPS)].sum().sort_values(ascending=False)
    print("queries mentioning each crop:", {k: int(v) for k, v in tot.items() if v > 0})
    ok = z[(z.crop_queries >= MIN_MENTIONS) & z.hs_unit.notna()]
    print(f"\nzones with at least {MIN_MENTIONS} crop-mentioning queries and a HarvestStat match: {len(ok)} of {len(z)}")
    if len(ok) >= 8:
        print("do farmers ask most about the crops grown most in their zone? (rank correlation across zones, mention share vs area share)")
        for c in CROPS:
            if not CROPS[c][1]: continue
            ms = (ok[c] / ok.crop_queries).values; ar = np.array([area_share(mix, h, c) for h in ok.hs_unit], dtype=float)
            if np.nanstd(ms) == 0 or np.nanstd(ar) == 0: continue
            r, p = stats.spearmanr(ms, ar); print(f"  {c:28s} rho {r:+.2f}  p {p:.3f}  (n={len(ok)})")
    else:
        print("too few zones for a correlation; counts are saved in data/query_crops_zone.csv")
    timing(m)


if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit(__doc__)
    import pyarrow.parquet as pq
    cols = pq.ParquetFile(sys.argv[1]).schema_arrow.names if sys.argv[1].endswith(".parquet") else pd.read_csv(sys.argv[1], nrows=0).columns.tolist()
    (main if "user_geo_level3" in cols else main_region)(sys.argv[1])
