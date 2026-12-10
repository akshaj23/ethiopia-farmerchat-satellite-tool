# Data files

Everything here is aggregated (per zone, woreda, month or year). Raw satellite rasters, raw FarmerChat records and credentials are not published.
Each file is made by the script named in the last column (`pipeline/`); re-running the scripts rebuilds it.

| Files | What it is | Source | Script |
|---|---|---|---|
| `chirps_v3_daily_<year>_adm3.csv` | Daily rainfall (mm), 15 Apr to 30 Sep, mean of 0.05 degree pixels per woreda | CHIRPS v3.0 daily "sat", Climate Hazards Center, UC Santa Barbara (data.chc.ucsb.edu) | 25 |
| `chirps_v3_daily_2026.csv`, `onset_estimates_2026.csv` | 2026 daily rain and our onset date for the registry woredas, compared with the registry | CHIRPS v3 | 16 |
| `chirps_ee_daily_2026.csv` | Same, CHIRPS v2 | Google Earth Engine `UCSB-CHG/CHIRPS/DAILY` | 16 |
| `rain_imerg_2026.csv`, `rain_gsmap*_2026.csv`, `rain_era5land_2026.csv`, `onset_sources_2026.csv` | Daily rain from independent sources and onset from each | NASA IMERG V07, JAXA GSMaP v8, ERA5-Land (Earth Engine) | 22 |
| `onset.json` | Registry onset dates for 2026 (CHIRPS onset and climatology) | Project onset registry (`onset.csv.xlsx`) | 14 |
| `arms.json` | Experiment arm (Control, Treatment 1, Treatment 2) per study woreda | Project onset registry | 13 |
| `rain_monthly.csv`, `rain3_monthly.csv`, `rain_hs_monthly.csv` | Monthly rainfall per zone / woreda | CHIRPS v3 | 03, 08, 10 |
| `ndvi*_16day.csv`, `phenology*_zone_year.csv` | 16-day greenness (cropland-weighted) and season markers | MODIS MOD13A1 / MYD13A1 via Microsoft Planetary Computer; ESA WorldCover 2021 | 04, 07, 11, 05, 12 |
| `soilmoisture_monthly_*.csv`, `soilm_tool.json` | Monthly soil moisture, top 7 cm (modelled) | ERA5-Land via Earth Engine (Copernicus Climate Change Service) | 23 |
| `ee_soil_woredas.csv`, `ee_probe_study_woredas.csv` | Soil properties per woreda; first Earth Engine probe | iSDAsoil Africa; Sentinel-2 | 17, 15 |
| `usage_monthly.csv`, `zone_summary.csv`, `zone_crosswalk.csv`, `query_crops_*.csv` | FarmerChat question counts per zone and month; crops asked about | DigiGreen/farmerchat-queries-large, Hugging Face (CC BY 4.0). Counts only, no question text | 01, 02, 20 |
| `zone_pop.csv`, `zone3_pop.csv` | Population per zone / woreda | WorldPop 2020 | 02, 10 |
| `crop_mix.json`, `crop_tool.json`, `hs_units_ET.geojson`, `yield_*.csv/json` | Crops grown, yields, yield model checks | HarvestStat Africa v1.2 (Lee et al. 2025, doi:10.1038/s41597-025-05001-z) | 09, 19, 21 |
| `regression_results.csv`, `test_results.csv`, `tier_summary.csv` | Usage versus season-shift tests | Our analysis | 05 |
| `zones_admin2.geojson`, `zones_admin3*.geojson/gpkg` | Zone and woreda boundaries | OCHA COD admin boundaries (see `../boundaries/`) | 10 |
| `tool_data*.json`, `compare.json` | Packaged inputs baked into the tool | Built from the above | 12, 18 |

The onset-by-year table (`onset_years_adm3.csv`) is added once the 1998 to 2020 baseline is complete.
