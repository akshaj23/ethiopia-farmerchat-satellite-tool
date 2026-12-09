"""Step 7: bake data + zone polygons into one self-contained HTML file."""
import json
ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"
data = json.load(open(f"{ROOT}/data/tool_data.json"))
geo = json.load(open(f"{ROOT}/data/zones_admin2.geojson"))
geo3 = json.load(open(f"{ROOT}/data/zones_admin3.geojson"))
data3 = json.load(open(f"{ROOT}/data/tool_data3.json"))
arms = json.load(open(f"{ROOT}/data/arms.json"))  # from 13_arms.py
onset = json.load(open(f"{ROOT}/data/onset.json"))  # from 14_onset.py
compare = json.load(open(f"{ROOT}/data/compare.json"))  # from 18_compare_data.py
crop = json.load(open(f"{ROOT}/data/crop_tool.json"))  # from 21_crop_tool_data.py
soilm = json.load(open(f"{ROOT}/data/soilm_tool.json"))  # from 23_ee_soil_moisture.py
onsety = json.load(open(f"{ROOT}/data/onset_years_tool.json"))  # from 25_onset_years.py
assert data3["months"] == data["months"]
def rnd(c):
    return [round(c[0], 3), round(c[1], 3)] if isinstance(c[0], (int, float)) else [rnd(x) for x in c]
for f in geo["features"]:
    f["geometry"]["coordinates"] = rnd(f["geometry"]["coordinates"])
    f["properties"] = {"adm2_pcode": f["properties"]["adm2_pcode"]}
def rnd4(c):
    # woredas can be under 1 km across: keep 4 decimals (~11 m) and drop repeated vertices created by rounding
    if isinstance(c[0], (int, float)): return [round(c[0], 4), round(c[1], 4)]
    out = [rnd4(x) for x in c]
    if isinstance(out[0][0], (int, float)):
        out = [p for i, p in enumerate(out) if i == 0 or p != out[i - 1]]
    return out
for f in geo3["features"]:
    f["geometry"]["coordinates"] = rnd4(f["geometry"]["coordinates"])
    f["properties"] = {"adm3_pcode": f["properties"]["adm3_pcode"]}
html = open(f"{ROOT}/pipeline/tool_template.html").read()
html = html.replace("/*DATA*/null", json.dumps(data, separators=(",", ":")))
html = html.replace("/*ONSETY*/null", json.dumps(onsety, separators=(",", ":")))
html = html.replace("/*SOILM*/null", json.dumps(soilm, separators=(",", ":")))
html = html.replace("/*CROP*/null", json.dumps(crop, separators=(",", ":")))
html = html.replace("/*COMPARE*/null", json.dumps(compare, separators=(",", ":")))
html = html.replace("/*ONSET*/null", json.dumps(onset, separators=(",", ":")))
html = html.replace("/*ARMS*/null", json.dumps(arms, separators=(",", ":")))
html = html.replace("/*GEO*/null", json.dumps(geo, separators=(",", ":")))
html = html.replace("/*DATA3*/null", json.dumps(data3, separators=(",", ":")))
html = html.replace("/*GEO3*/null", json.dumps(geo3, separators=(",", ":")))
open(f"{ROOT}/farmer_satellite_tool.html", "w").write(html)
print("written", len(html) // 1024, "KB")
