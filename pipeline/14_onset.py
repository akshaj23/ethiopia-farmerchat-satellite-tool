"""Step 14: 2026 rainy-season onset per woreda, from onset.csv.xlsx (sheet latest_raw), written to data/onset.json.

onset_date is the CHIRPS-based onset (it matches chirps_onset in the registry sheet). It is compared with the CHIRPS
climatology (chirps_clim_onset_median / p10_early / p90_late), not the ENACTS one, so both sides use the same dataset.
Dates are stored as day of year in 2026 (non-leap), d = onset, m = climatological median, p10 / p90 = usual range.
"""
import json, datetime as dt, collections, openpyxl
ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"
wb = openpyxl.load_workbook(f"{ROOT}/onset.csv.xlsx", read_only=True, data_only=True)
rows = list(wb["latest_raw"].iter_rows(values_only=True))
sync = rows[0][1]; head = list(rows[1]); ix = {c: i for i, c in enumerate(head)}
doy = lambda d: d.timetuple().tm_yday
def clim(v):  # '25 Jun' -> day of year
    return doy(dt.datetime.strptime(f"{v} 2026", "%d %b %Y")) if v else None
out = {}
for r in rows[2:]:
    if not r[0] or not r[ix["onset_date"]]: continue
    out[r[0]] = {"d": doy(dt.datetime.strptime(r[ix["onset_date"]], "%Y-%m-%d")),
                 "m": clim(r[ix["chirps_clim_onset_median"]]), "p10": clim(r[ix["chirps_clim_onset_p10_early"]]),
                 "p90": clim(r[ix["chirps_clim_onset_p90_late"]])}
tool = {z["pcode"] for z in json.load(open(f"{ROOT}/data/tool_data3.json"))["zones"]}
assert set(out) <= tool, sorted(set(out) - tool)
json.dump({"sync": sync, "w": out}, open(f"{ROOT}/data/onset.json", "w"), separators=(",", ":"))
print(len(out), "woredas with onset;", sum(v["m"] is not None for v in out.values()), "with climatology; sync", sync)
