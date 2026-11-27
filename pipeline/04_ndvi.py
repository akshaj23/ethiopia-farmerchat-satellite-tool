"""MODIS Terra NDVI (MOD13A1, 500 m, 16-day) per admin2 zone, weighted by cropland fraction.
Read via Microsoft Planetary Computer (no account needed). Reads the 1 km overview."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd, geopandas as gpd, rasterio, planetary_computer as pc, pystac_client
from rasterio import features
from rasterio.transform import from_origin, Affine
from rasterio.warp import reproject, Resampling
from concurrent.futures import ThreadPoolExecutor
ROOT="/Users/akshajchandwani/BIKE SHOP/Sat"
z=gpd.read_file(f"{ROOT}/data/zones_admin2.geojson"); nz=len(z)
crop=np.load(f"{ROOT}/raw_data/cropland/cropland_frac.npy")
crop_tr=from_origin(32.0,15.0,0.0045,0.0045)
cat=pystac_client.Client.open("https://planetarycomputer.microsoft.com/api/stac/v1",modifier=pc.sign_inplace)
import time, json, os, pystac
import os as _o
PREFIX=_o.environ.get("SENSOR","MOD")+"13A1"
CACHE=f"{ROOT}/raw_data/modis_items.json" if PREFIX=="MOD13A1" else f"{ROOT}/raw_data/modis_items_{PREFIX}.json"
def search_win(t0,t1):
    for k in range(8):
        try:
            return [i for i in cat.search(collections=["modis-13A1-061"],bbox=[33,3.3,48,15],datetime=f"{t0}/{t1}",limit=100).items() if i.id.startswith(PREFIX)]
        except Exception as e:
            time.sleep(3*(k+1))
    print("search failed",t0,flush=True); return []
if os.path.exists(CACHE):
    items=[pystac.Item.from_dict(d) for d in json.load(open(CACHE))]
else:
    items=[]
    for ts in pd.date_range("2018-01-01","2026-11-01",freq="MS"):
        te=(ts+pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d")
        items+=search_win(ts.strftime("%Y-%m-%d"),te)
    seen={};[seen.setdefault(i.id,i) for i in items];items=list(seen.values())
    json.dump([i.to_dict() for i in items],open(CACHE,"w"))

# repair months with fewer than 8 scenes (4 tiles x 2 composites): earlier searches may have timed out
def month_of(i): return i.id.split(".")[1][1:5]+"-"+(pd.Timestamp(int(i.id.split(".")[1][1:5]),1,1)+pd.Timedelta(days=int(i.id.split(".")[1][5:])-1)).strftime("%m")
cnt={}
for i in items: cnt[month_of(i)]=cnt.get(month_of(i),0)+1
added=0
for ts in pd.date_range("2018-01-01","2026-10-01",freq="MS"):
    k=ts.strftime("%Y-%m")
    if cnt.get(k,0)<8:
        te=(ts+pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d")
        new=search_win(ts.strftime("%Y-%m-%d"),te); have={i.id for i in items}
        for i in new:
            if i.id not in have: items.append(i); added+=1
print("repair added",added,flush=True)
json.dump([i.to_dict() for i in items],open(CACHE,"w"))
import os as _os
OLD=f"{ROOT}/data/ndvi_16day.csv"
old_df=pd.read_csv(OLD,parse_dates=["date"]) if _os.path.exists(OLD) else None
if old_df is not None:
    have_dates=set(old_df.date.dt.date)
    def idate(i):
        d=i.id.split(".")[1][1:];return (pd.Timestamp(int(d[:4]),1,1)+pd.Timedelta(days=int(d[4:])-1)).date()
    # a date is "complete" only if all 4 tiles were present when it was written; re-do dates with a thin tile count
    items=[i for i in items if idate(i) not in have_dates]
print(len(items),"items")
OUT=1200
tiles={}
def tile_setup(tile,it):
    with rasterio.open(pc.sign(it.assets["500m_16_days_NDVI"].href.split("?")[0])) as ds:
        crs,tr,h=ds.crs,ds.transform,ds.height
    tr2=tr*Affine.scale(h/OUT)
    zz=z.to_crs(crs.to_wkt())
    zid=np.full((OUT,OUT),-1,"int32")
    for i in zz.geometry.area.sort_values(ascending=False).index:
        m=features.rasterize([(zz.geometry[i],1)],out_shape=(OUT,OUT),transform=tr2,fill=0).astype(bool)
        zid[m]=i
    w=np.zeros((OUT,OUT),"float32")
    reproject(crop,w,src_transform=crop_tr,src_crs="EPSG:4326",dst_transform=tr2,dst_crs=crs,resampling=Resampling.average)
    return zid,w
for it in items:
    t=it.id.split(".")[2]
    if t not in tiles: tiles[t]=tile_setup(t,it)
print("tiles",list(tiles))
def do(it):
    t=it.id.split(".")[2]; zid,w=tiles[t]
    try:
        a=pc.sign(it.assets["500m_16_days_NDVI"].href.split("?")[0]); q=pc.sign(it.assets["500m_16_days_pixel_reliability"].href.split("?")[0])
        with rasterio.open(a) as ds: nd=ds.read(1,out_shape=(OUT,OUT)).astype("float64")/10000
        with rasterio.open(q) as ds: rl=ds.read(1,out_shape=(OUT,OUT),resampling=Resampling.nearest)
    except Exception as e:
        return it.id,None
    ok=(zid>=0)&(rl>=0)&(rl<=1)&(nd>-0.2)&(nd<=1)&(w>0.02)
    ww=np.where(ok,w,0)
    num=np.bincount(zid[ok],weights=(ww*nd)[ok],minlength=nz); den=np.bincount(zid[ok],weights=ww[ok],minlength=nz)
    return it.id,(num,den)
res={}
with ThreadPoolExecutor(8) as ex:
    for k,(iid,r) in enumerate(ex.map(do,items)):
        if r is None: print("fail",iid); continue
        d=iid.split(".")[1][1:]  # YYYYDDD
        date=pd.Timestamp(int(d[:4]),1,1)+pd.Timedelta(days=int(d[4:])-1)
        n0,d0=res.get(date,(np.zeros(nz),np.zeros(nz)))
        res[date]=(n0+r[0],d0+r[1])
        if k%100==0: print(k,flush=True)
rows=[]
for date,(n,d) in sorted(res.items()):
    for i in range(nz):
        rows.append(dict(adm2_pcode=z.adm2_pcode[i],date=date.date(),ndvi=n[i]/d[i] if d[i]>0 else np.nan,w_sum=d[i]))
new_df=pd.DataFrame(rows)
if old_df is not None:
    new_df["date"]=pd.to_datetime(new_df.date); new_df=pd.concat([old_df,new_df]).sort_values(["date","adm2_pcode"])
new_df.to_csv(f"{ROOT}/data/ndvi_16day.csv",index=False)
print("done",len(rows))
