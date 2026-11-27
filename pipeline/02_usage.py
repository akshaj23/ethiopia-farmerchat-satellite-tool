"""Usage per zone-month, topic shares, population (WorldPop 2020)."""
import warnings; warnings.filterwarnings("ignore")
import sys, os, urllib.request, numpy as np, pandas as pd, geopandas as gpd, rasterio
from rasterio import features
ROOT="/Users/akshajchandwani/BIKE SHOP/Sat"; FC=sys.argv[1]
d=pd.read_parquet(FC); x=pd.read_csv(f"{ROOT}/data/zone_crosswalk.csv")
d["level3"]=d.user_geo_level3.fillna("").str.strip()
d=d.merge(x[["level2","level3","adm2_pcode"]].rename(columns={"level2":"user_geo_level2","level3":"level3"}),on=["user_geo_level2","level3"],how="left")
d=d[d.adm2_pcode.notna()].copy()
q=d["query"].str.lower()
d["t_weather"]=q.str.contains(r"weather|rain|forecast|drought|climate|frost|flood|season")
d["t_planting"]=q.str.contains(r"plant|sow|seed|germinat|when to")
d["t_pest"]=q.str.contains(r"pest|disease|insect|fungus|blight|rust|armyworm|locust|weed")
d["t_fert"]=q.str.contains(r"fertili|urea|dap|manure|compost|soil")
d["t_wp"]=d.t_weather|d.t_planting
g=d.groupby(["adm2_pcode","query_year_month"]).agg(queries=("query","size"),weather=("t_weather","sum"),planting=("t_planting","sum"),
     wp=("t_wp","sum"),pest=("t_pest","sum"),fert=("t_fert","sum")).reset_index().rename(columns={"query_year_month":"month"})
g.to_csv(f"{ROOT}/data/usage_monthly.csv",index=False)
# population
fn=f"{ROOT}/raw_data/worldpop/eth_ppp_2020_1km.tif"
if not os.path.exists(fn):
    urllib.request.urlretrieve("https://data.worldpop.org/GIS/Population/Global_2000_2020_1km/2020/ETH/eth_ppp_2020_1km_Aggregated.tif",fn)
z=gpd.read_file(f"{ROOT}/data/zones_admin2.geojson")
with rasterio.open(fn) as ds:
    a=ds.read(1).astype("float64"); a[a<0]=0; tr=ds.transform; sh=a.shape
zid=np.full(sh,-1,"int32")
for i in z.geometry.area.sort_values(ascending=False).index:
    zid[features.rasterize([(z.geometry[i],1)],out_shape=sh,transform=tr,fill=0).astype(bool)]=i
pop=np.bincount(zid[zid>=0],weights=a[zid>=0],minlength=len(z))
z["pop2020"]=pop
z[["adm2_pcode","adm2_name","adm1_name","area_sqkm","pop2020"]].to_csv(f"{ROOT}/data/zone_pop.csv",index=False)
print(z[["adm2_name","pop2020"]].sort_values("pop2020",ascending=False).head(8).to_string()); print("total pop (M):",pop.sum()/1e6)
print(g.groupby("month").queries.sum())
