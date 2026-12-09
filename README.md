# Ethiopia: FarmerChat use and satellite signals

Interactive map comparing FarmerChat usage with satellite crop greenness (MODIS NDVI) and rainfall (CHIRPS),
at admin-2 (zones) or admin-3 (woredas) level.

Open `index.html`, or visit the GitHub Pages link for this repository.

- Live tool: https://akshaj23.github.io/ethiopia-farmerchat-satellite-tool/
- One-page handout (what the tool is, data sources, Google Earth Engine, FarmerChat EDA findings): [PDF](handout/handout.pdf) · [Word](handout/handout.docx)

- **Zone level** switch: Admin 2 (91 zones) / Admin 3 (1,082 woredas). FarmerChat usage is only available per
  admin-2 zone, so woredas show their parent zone's usage; satellite and rainfall are computed per woreda.
- `pipeline/` holds the scripts that build the tool (`tool_template.html` + `06_build_tool.py`). Raw data, rasters and
  FarmerChat records are not included in this repository.
