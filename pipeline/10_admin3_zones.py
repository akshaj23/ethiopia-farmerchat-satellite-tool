"""Admin-3 (woreda) zoning: boundaries, parent-zone link, WorldPop population, monthly CHIRPS rainfall.

Source: Drop Box/eth_admin3.shp (1,082 woredas, OCHA COD v03; same pcode scheme as eth_admin2.shp).
Writes data/zones_admin3.geojson, data/zone3_pop.csv, data/rain3_monthly.csv.

FarmerChat usage is only known at admin-2, so each woreda carries its parent admin-2 pcode
(`adm2_pcode`, the same code used in zones_admin2.geojson) and the tool shows usage at that level.
"""
import warnings; warnings.filterwarnings("ignore")
import os, numpy as np, pandas as pd, geopandas as gpd, rasterio, shapely
from rasterio import features
ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"; D = f"{ROOT}/data"

g = gpd.read_file(f"{ROOT}/Drop Box/eth_admin3.shp")
if g.crs is None:                       # the admin3 shapefile ships without a .prj; coordinates are lon/lat WGS84
    g = g.set_crs(4326)
g["adm1_name"] = g["adm1_name"].replace({"Benishangul Gumz": "Benishangul-Gumuz"})
# admin-2 zones in the tool merge Dire Dawa urban (ET1501) and rural (ET1502) into one polygon with this code
g["adm2_tool"] = g["adm2_pcode"].replace({"ET1501": "ET0301+ET0302", "ET1502": "ET0301+ET0302"})
a2 = gpd.read_file(f"{D}/zones_admin2.geojson")
assert set(g.adm2_tool) == set(a2.adm2_pcode), "woreda parent codes do not match the admin-2 zones"
assert g.adm3_pcode.is_unique and g.geometry.is_valid.all()
g = g[["adm3_pcode", "adm3_name", "adm2_tool", "adm2_name", "adm1_name", "area_sqkm", "geometry"]]
g = g.rename(columns={"adm2_tool": "adm2_pcode"}).reset_index(drop=True)
g.to_file(f"{D}/zones_admin3_full.gpkg", driver="GPKG")     # unsimplified copy for the raster steps

# ---- population (WorldPop 2020, 1 km) ----
# Many woredas are only a few km across, so the 1 km grid is split 4x4 before assigning cells,
# otherwise small woredas would get zero or whole-pixel populations.
SS = 4
with rasterio.open(f"{ROOT}/raw_data/worldpop/eth_ppp_2020_1km.tif") as ds:
    a = ds.read(1).astype("float64"); a[a < 0] = 0; tr = ds.transform
a = np.kron(a, np.ones((SS, SS))) / SS ** 2
tr = tr * tr.scale(1 / SS)
order = g.geometry.area.sort_values(ascending=False).index          # big first, small drawn last
zid = features.rasterize([(g.geometry[i], int(i)) for i in order], out_shape=a.shape, transform=tr, fill=-1, dtype="int32")
ok = zid >= 0
pop = np.bincount(zid[ok], weights=a[ok], minlength=len(g))
g["pop2020"] = pop
print("woreda population total (M):", round(pop.sum() / 1e6, 2), "| WorldPop raster total (M):", round(a.sum() / 1e6, 2))
print("woredas with zero population:", int((pop == 0).sum()))
g.drop(columns="geometry").to_csv(f"{D}/zone3_pop.csv", index=False)

# ---- simplified geometry for the web tool (shared edges are simplified together so woredas keep tiling) ----
gs = g.copy()
gs["geometry"] = shapely.coverage_simplify(g.geometry.values, tolerance=0.004)
gs["geometry"] = gs.geometry.make_valid()
gs[["adm3_pcode", "adm3_name", "adm2_pcode", "adm1_name", "geometry"]].to_file(f"{D}/zones_admin3.geojson", driver="GeoJSON")
print("simplified:", os.path.getsize(f"{D}/zones_admin3.geojson") // 1024, "KB")

# ---- rainfall (CHIRPS v3 monthly, 0.05 deg) ----
RAW = f"{ROOT}/raw_data/chirps"
months = [f"{y}.{m:02d}" for y in range(2018, 2027) for m in range(1, 13) if (y, m) <= (2026, 10)]
files = [f"{RAW}/chirps-v3.0.{ym}.tif" for ym in months]
with rasterio.open(files[0]) as ds:
    tr, shape, nod = ds.transform, (ds.height, ds.width), ds.nodata
zid = features.rasterize([(g.geometry[i], int(i)) for i in order], out_shape=shape, transform=tr, all_touched=True, fill=-1, dtype="int32")
# tiny woredas can lose their only 5 km pixel to a smaller neighbour drawn later: fall back to the pixel under an interior point
rp = g.geometry.representative_point()
rc = np.array([rasterio.transform.rowcol(tr, p.x, p.y) for p in rp])
rows = []
for ym, f in zip(months, files):
    with rasterio.open(f) as ds: a = ds.read(1).astype("float64")
    a[(a < 0) | (a == nod)] = np.nan
    ok = (zid >= 0) & ~np.isnan(a)
    s = np.bincount(zid[ok], weights=a[ok], minlength=len(g)); c = np.bincount(zid[ok], minlength=len(g))
    v = np.where(c > 0, s / np.maximum(c, 1), a[rc[:, 0], rc[:, 1]])
    rows.append(pd.DataFrame(dict(adm3_pcode=g.adm3_pcode, month=ym.replace(".", "-"), rain_mm=v)))
r = pd.concat(rows); r.to_csv(f"{D}/rain3_monthly.csv", index=False)
print("rain rows", len(r), "| woredas with no rain value:", int(r[r.month == "2026-10"].rain_mm.isna().sum()))
