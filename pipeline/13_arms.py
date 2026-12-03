"""Step 13: experiment arm per woreda, from onset.csv.xlsx, written to data/arms.json for the web tool.

The registry sheet has a `status` column such as 'Treatment 2 - wt baseline da invited'. The filter uses only the
arm (Control / Treatment 1 / Treatment 2); the rest of the label is kept as `detail`.
"""
import json, re, collections, openpyxl
ROOT = "/Users/akshajchandwani/BIKE SHOP/Sat"
ws = openpyxl.load_workbook(f"{ROOT}/onset.csv.xlsx", read_only=True, data_only=True).worksheets[0]
rows = [r for r in list(ws.iter_rows(values_only=True))[1:] if r[0]]
out = {}
for r in rows:
    m = re.match(r"(Control|Treatment [12])\b", str(r[2] or ""))
    assert m, f"unrecognised status for {r[0]} {r[1]}: {r[2]!r}"
    out[r[0]] = {"arm": m.group(1), "detail": r[2], "note": r[11]}  # note = suggested action / status from the sheet
tool = {z["pcode"] for z in json.load(open(f"{ROOT}/data/tool_data3.json"))["zones"]}
assert set(out) <= tool, sorted(set(out) - tool)
json.dump(out, open(f"{ROOT}/data/arms.json", "w"), separators=(",", ":"))
print(len(out), "woredas", dict(collections.Counter(v["arm"] for v in out.values())))
