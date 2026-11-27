"""Step 1: match FarmerChat zone names to admin2 polygons.

Fuzzy matching fails on names like "Central", "Eastern", "Southern" (Tigray) or
"Oromia" (an Amhara zone), so the crosswalk is written by hand and checked
against the shapefile. Anything uncertain is flagged in the `note` column.
"""
import warnings; warnings.filterwarnings("ignore")
import json, sys
import pandas as pd, geopandas as gpd

ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"
SHP = f"{ROOT}/Drop Box/eth_admin2.shp"
FC = sys.argv[1]            # ethiopia.parquet
OUT = f"{ROOT}/data"

# FarmerChat level3 (lower case) -> (admin2 name, admin1 name or None, note)
M = {
 "addis ababa": ("Region 14", None, ""),
 "jimma": ("Jimma", "Oromia", ""),
 "sidama region": ("Sidama", None, ""),
 "west hararge": ("West Hararge", None, ""),
 "wolayita": ("Wolayita", None, ""),
 "south wollo": ("South Wello", None, ""),
 "gaamo": ("Gamo", None, ""),
 "north gondar": ("North Gondar", None, ""),
 "east hararghe": ("East Hararge", None, ""),
 "bahir dar": ("West Gojam", None, "AMBIGUOUS: Bahir Dar is a city; assigned to West Gojam zone"),
 "bale": ("Bale", None, "Bale only; East Bale is a separate polygon"),
 "gurage": ("Guraghe", None, ""),
 "southern zone": ("Southern", "Tigray", ""),
 "south gondar": ("South Gondar", None, ""),
 "hadiya": ("Hadiya", None, ""),
 "east shewa": ("East Shewa", None, ""),
 "north wollo": ("North Wello", None, ""),
 "west arsi": ("West Arsi", None, ""),
 "borena": ("Borena", None, ""),
 "illubabor": ("Ilu Aba Bora", None, ""),
 "keffa": ("Kefa", None, ""),
 "fafan": ("Fafan", None, ""),
 "bench sheko": ("Bench Sheko", None, ""),
 "east gojjam": ("East Gojam", None, ""),
 "siltʼe": ("Siltie", None, ""),
 "liben": ("Liban", None, ""),
 "kembata tembaro": ("Kembata Tembaro", None, ""),
 "agew awi": ("Awi", None, ""),
 "anyuak": ("Agnewak", None, ""),
 "arsi": ("Arsi", None, ""),
 "guji": ("Guji", None, "Guji only; West Guji is separate"),
 "oromia zone": ("Oromia", "Amhara", "Amhara's Oromia Zone"),
 "west gojjam": ("West Gojam", None, ""),
 "wag hemra": ("Wag Hamra", None, ""),
 "south omo": ("South Omo", None, ""),
 "halaba": ("Halaba", None, ""),
 "zone 3 (gabi rasu)": ("Gabi /Zone 3", None, ""),
 "zone 1": ("Awsi /Zone 1", None, ""),
 "zone 1 (awsi rasu)": ("Awsi /Zone 1", None, ""),
 "zone 2": ("Kilbati /Zone2", None, ""),
 "zone 2 (kilbet rasu)": ("Kilbati /Zone2", None, ""),
 "zone 4 (fantí rasu)": ("Fanti /Zone 4", None, ""),
 "zone 5 (hari rasu)": ("Hari /Zone 5", None, ""),
 "harer": ("Harari", None, ""),
 "dire dawa": ("Dire Dawa", None, "Urban + rural polygons dissolved"),
 "shabelle": ("Shabelle", None, ""),
 "dawro": ("Dawuro", None, ""),
 "dirashe": ("Derashe", None, ""),
 "gedeo": ("Gedeo", None, ""),
 "south west shewa": ("South West Shewa", None, ""),
 "sheka": ("Sheka", None, ""),
 "north western zone": ("North Western", "Tigray", ""),
 "jarar": ("Jarar", None, ""),
 "konso": ("Konso", None, ""),
 "burayu s. z.": ("Finfine Special", None, "AMBIGUOUS: Burayu special zone (near Addis) -> Finfine Special"),
 "central": ("Central", "Tigray", ""),
 "nuer": ("Nuwer", None, ""),
 "eastern zone": ("Eastern", "Tigray", ""),
 "eastern tigray": ("Eastern", "Tigray", ""),
 "dollo": ("Doolo", None, ""),
 "west shewa": ("West Shewa", None, ""),
 "metekel": ("Metekel", None, ""),
 "burji special woreda": ("Burji", None, ""),
 "godere": ("Majang", None, "AMBIGUOUS: Godere woreda sits in Majang zone"),
 "afder": ("Afder", None, ""),
 "sitti": ("Siti", None, ""),
 "korahe": ("Korahe", None, ""),
 "western zone": ("Western", "Tigray", ""),
 "asosa": ("Assosa", None, ""),
 "nogob": ("Nogob", None, ""),
 "konta": ("Konta Special", None, ""),
 "basketo": ("Basketo", None, ""),
 "itang": ("Itang Special woreda", None, ""),
 "guraghe": ("Guraghe", None, ""),
 "horo gudru wellega": ("Horo Gudru Wellega", None, ""),
 "north shewa": (None, None, "resolved by region"),
 "north shewa (oromia region)": ("North Shewa (OR)", None, ""),
}

g = gpd.read_file(SHP)
g["adm1_name"] = g["adm1_name"].replace({"Benishangul Gumz": "Benishangul-Gumuz"})
# dissolve Dire Dawa urban + rural
dd = g[g.adm2_name.isin(["Dire Dawa urban", "Dire Dawa rural"])]
merged = dd.dissolve(by="adm1_name", as_index=False).iloc[0:1].copy()
merged["adm2_name"] = "Dire Dawa"; merged["adm2_pcode"] = "ET0301+ET0302"
g = pd.concat([g[~g.index.isin(dd.index)], merged], ignore_index=True)
g = g[["adm2_name", "adm2_pcode", "adm1_name", "area_sqkm", "geometry"]]

d = pd.read_parquet(FC)
rows = []
for (l2, l3), n in d.groupby(["user_geo_level2", "user_geo_level3"]).size().items():
    key = (l3 or "").strip().lower()
    note = ""
    name = adm1 = None
    if key == "":
        if "sidama" in l2.lower():
            key = "sidama region"
        else:
            rows.append(dict(level2=l2, level3=l3, n=n, adm2_name=None, adm2_pcode=None,
                             note="UNMATCHED: blank zone")); continue
    if key == "north shewa" and "oromia" not in l2.lower():
        name, adm1, note = "North Shewa (AM)", None, ""
    elif key == "north shewa":
        name, adm1, note = "North Shewa (OR)", None, ""
    elif key in M:
        name, adm1, note = M[key]
    else:
        rows.append(dict(level2=l2, level3=l3, n=n, adm2_name=None, adm2_pcode=None,
                         note="UNMATCHED: not in crosswalk")); continue
    sel = g[g.adm2_name == name]
    if adm1: sel = sel[sel.adm1_name == adm1]
    if len(sel) != 1:
        rows.append(dict(level2=l2, level3=l3, n=n, adm2_name=name, adm2_pcode=None,
                         note=f"UNMATCHED: {len(sel)} polygons named {name}")); continue
    rows.append(dict(level2=l2, level3=l3, n=n, adm2_name=name,
                     adm2_pcode=sel.adm2_pcode.iloc[0], note=note))
x = pd.DataFrame(rows)
import os; os.makedirs(OUT, exist_ok=True)
x.to_csv(f"{OUT}/zone_crosswalk.csv", index=False)
print(x[x.note != ""].to_string())
print("\nqueries matched:", int(x[x.adm2_pcode.notna()].n.sum()), "of", int(x.n.sum()))
print("admin2 polygons with >=1 query:", x.adm2_pcode.nunique(), "of", len(g))

# attach to polygons; write zones geojson (simplified for the web tool)
g["geometry"] = g.geometry.simplify(0.01, preserve_topology=True)
g.to_file(f"{OUT}/zones_admin2.geojson", driver="GeoJSON")
print("zones:", len(g))
