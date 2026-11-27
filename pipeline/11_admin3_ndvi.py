"""MODIS Terra + Aqua NDVI (MOD13A1 / MYD13A1, 500 m, 16-day) per admin-3 woreda, weighted by cropland fraction.

Same method as 04_ndvi.py (1 km overview, cropland-weighted, reliability-masked), run on the woreda polygons.
Uses the scene lists already cached by 04_ndvi.py. Writes data/ndvi3_16day.csv.
Very small woredas (smaller than a 1 km pixel) have no pixel centre inside them, so they are given the pixel
under an interior point; their values are therefore those of the surrounding 1 km cell.
"""
import warnings; warnings.filterwarnings("ignore")
import json, pystac, numpy as np, pandas as pd, geopandas as gpd, rasterio, planetary_computer as pc
from rasterio import features
from rasterio.transform import from_origin, Affine
from rasterio.warp import reproject, Resampling
from concurrent.futures import ThreadPoolExecutor
ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"
z = gpd.read_file(f"{ROOT}/data/zones_admin3_full.gpkg"); nz = len(z)
crop = np.load(f"{ROOT}/raw_data/cropland/cropland_frac.npy")
crop_tr = from_origin(32.0, 15.0, 0.0045, 0.0045)
items = []
for fn in ["modis_items.json", "modis_items_MYD13A1.json"]:
    items += [pystac.Item.from_dict(d) for d in json.load(open(f"{ROOT}/raw_data/{fn}"))]
items = list({i.id: i for i in items}.values())
OUT = 1200
rp = z.geometry.representative_point()
order = z.geometry.area.sort_values(ascending=False).index
tiles = {}
def tile_setup(it):
    with rasterio.open(pc.sign(it.assets["500m_16_days_NDVI"].href.split("?")[0])) as ds:
        crs, tr, h = ds.crs, ds.transform, ds.height
    tr2 = tr * Affine.scale(h / OUT)
    zz = z.to_crs(crs.to_wkt())
    zid = features.rasterize([(zz.geometry[i], int(i)) for i in order], out_shape=(OUT, OUT), transform=tr2, fill=-1, dtype="int32")
    missing = np.setdiff1d(np.arange(nz), np.unique(zid))
    rpz = rp.to_crs(crs.to_wkt())
    for i in missing:
        r, c = rasterio.transform.rowcol(tr2, rpz[i].x, rpz[i].y)
        if 0 <= r < OUT and 0 <= c < OUT: zid[r, c] = i
    w = np.zeros((OUT, OUT), "float32")
    reproject(crop, w, src_transform=crop_tr, src_crs="EPSG:4326", dst_transform=tr2, dst_crs=crs, resampling=Resampling.average)
    return zid, w
for it in items:
    t = it.id.split(".")[2]
    if t not in tiles: tiles[t] = tile_setup(it)
print("items", len(items), "tiles", list(tiles), flush=True)

def do(it):
    t = it.id.split(".")[2]; zid, w = tiles[t]
    for attempt in range(3):
        try:
            a = pc.sign(it.assets["500m_16_days_NDVI"].href.split("?")[0]); q = pc.sign(it.assets["500m_16_days_pixel_reliability"].href.split("?")[0])
            with rasterio.open(a) as ds: nd = ds.read(1, out_shape=(OUT, OUT)).astype("float64") / 10000
            with rasterio.open(q) as ds: rl = ds.read(1, out_shape=(OUT, OUT), resampling=Resampling.nearest)
            break
        except Exception:
            nd = None
    if nd is None: return it.id, None
    ok = (zid >= 0) & (rl >= 0) & (rl <= 1) & (nd > -0.2) & (nd <= 1) & (w > 0.02)
    ww = np.where(ok, w, 0)
    return it.id, (np.bincount(zid[ok], weights=(ww * nd)[ok], minlength=nz), np.bincount(zid[ok], weights=ww[ok], minlength=nz))
res = {}
with ThreadPoolExecutor(8) as ex:
    for k, (iid, r) in enumerate(ex.map(do, items)):
        if r is None: print("fail", iid, flush=True); continue
        d = iid.split(".")[1][1:]
        date = pd.Timestamp(int(d[:4]), 1, 1) + pd.Timedelta(days=int(d[4:]) - 1)
        n0, d0 = res.get(date, (np.zeros(nz), np.zeros(nz)))
        res[date] = (n0 + r[0], d0 + r[1])
        if k % 100 == 0: print(k, flush=True)
rows = []
for date, (n, d) in sorted(res.items()):
    rows.append(pd.DataFrame(dict(adm3_pcode=z.adm3_pcode, date=date.date(), ndvi=np.where(d > 0, n / np.maximum(d, 1e-9), np.nan), w_sum=d)))
out = pd.concat(rows); out.to_csv(f"{ROOT}/data/ndvi3_16day.csv", index=False)
print("done", len(out), "dates", len(res), "| woredas never observed:", int(out.groupby("adm3_pcode").ndvi.count().eq(0).sum()))
