"""Cropland fraction (0-1) on a ~500 m lat/lon grid over Ethiopia, from ESA WorldCover 2021 (class 40)."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, rasterio, planetary_computer as pc, pystac_client
from rasterio.transform import from_origin
from concurrent.futures import ThreadPoolExecutor
ROOT="/Users/akshajchandwani/BIKE SHOP/Sat"
W,S,E,N = 32.0, 3.0, 48.0, 15.0
RES = 0.0045
nx, ny = int(round((E-W)/RES)), int(round((N-S)/RES))
out = np.zeros((ny, nx), dtype="float32")
cat = pystac_client.Client.open("https://planetarycomputer.microsoft.com/api/stac/v1", modifier=pc.sign_inplace)
items = list(cat.search(collections=["esa-worldcover"], bbox=[W,S,E,N], query={"esa_worldcover:product_version":{"eq":"2.0.0"}}).items())
print(len(items), "tiles")
K = 3   # read 3x finer than the output grid, then block-average
def do(it):
    b = it.bbox; x0,y0,x1,y1 = round(b[0]),round(b[1]),round(b[2]),round(b[3])
    n = int(round((x1-x0)/RES))*K
    with rasterio.open(pc.sign(it.assets["map"].href)) as ds:
        a = ds.read(1, out_shape=(n, n))
    m = (a == 40).astype("float32").reshape(n//K, K, n//K, K).mean(axis=(1,3))
    c0 = int(round((x0-W)/RES)); r0 = int(round((N-y1)/RES))
    return r0, c0, m
with ThreadPoolExecutor(6) as ex:
    for r0,c0,m in ex.map(do, items):
        h,w = m.shape
        r1,c1 = min(ny,r0+h), min(nx,c0+w)
        if r0<0 or c0<0: continue
        out[r0:r1, c0:c1] = m[:r1-r0, :c1-c0]
np.save(f"{ROOT}/raw_data/cropland/cropland_frac.npy", out)
print("saved", out.shape, "mean cropland frac", out.mean())
