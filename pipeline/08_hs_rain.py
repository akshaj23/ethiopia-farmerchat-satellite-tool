"""Monthly CHIRPS v3 rainfall per admin2 zone, 2018-01 .. latest."""
import warnings; warnings.filterwarnings("ignore")
import os, urllib.request, numpy as np, pandas as pd, geopandas as gpd, rasterio
from rasterio import features
from concurrent.futures import ThreadPoolExecutor
ROOT="/Users/akshajchandwani/BIKE SHOP/Sat"; RAW=f"{ROOT}/raw_data/chirps"
months=[f"{y}.{m:02d}" for y in range(2003,2027) for m in range(1,13) if (y,m)<=(2026,10)]
def get(ym):
    fn=f"{RAW}/chirps-v3.0.{ym}.tif"
    if not os.path.exists(fn):
        urllib.request.urlretrieve(f"https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/africa/tifs/chirps-v3.0.{ym}.tif", fn)
    return fn
with ThreadPoolExecutor(6) as ex: files=list(ex.map(get,months))
z=gpd.read_file(f"{ROOT}/data/hs_units_ET.geojson")
with rasterio.open(files[0]) as ds:
    tr,shape,nod=ds.transform,(ds.height,ds.width),ds.nodata
zid=np.full(shape,-1,"int32")
# draw small zones last so they are not overwritten; all_touched so tiny zones get pixels
for i in z.geometry.area.sort_values(ascending=False).index:
    m=features.rasterize([(z.geometry[i],1)],out_shape=shape,transform=tr,all_touched=True,fill=0).astype(bool)
    zid[m]=i
rows=[]
for ym,f in zip(months,files):
    with rasterio.open(f) as ds: a=ds.read(1).astype("float64")
    a[(a<0)|(a==nod)]=np.nan
    ok=(zid>=0)&~np.isnan(a)
    s=np.bincount(zid[ok],weights=a[ok],minlength=len(z)); c=np.bincount(zid[ok],minlength=len(z))
    for i in range(len(z)):
        rows.append(dict(adm2_pcode=z.adm2_pcode[i],month=ym.replace(".","-"),rain_mm=s[i]/c[i] if c[i] else np.nan))
pd.DataFrame(rows).to_csv(f"{ROOT}/data/rain_hs_monthly.csv",index=False)
print("rain rows",len(rows))
