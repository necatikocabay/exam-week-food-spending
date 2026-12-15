# data/cpi_tr.csv: source note

- **What:** Turkish consumer price index (TÜİK), monthly, 2024-11 to 2026-11.
- **Retrieved:** 2026-12-15, with `python src/build_cpi.py`.
- **Source:** TÜİK CPI monthly % changes, republished on the Central Bank (TCMB) public
  statistics page "Tüketici Fiyatları":
  https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/Istatistikler/Enflasyon+Verileri/Tuketici+Fiyatlari
- **Why not TÜİK index levels directly:** TÜİK's data portal and SDMX service require a
  personal API key.
- **How `cpi_general` is built:** chain-linked from the official monthly % changes, with
  **base month 2026-11 = 100**. Deflating only uses index ratios, so the base year
  does not matter. Check: the chained 12-month changes match the published annual
  rates within 0.02 percentage points.
- **`cpi_restaurants_hotels`:** empty. The sub-index is not on the TCMB page. To add it, download
  the official monthly "Lokanta ve konaklama hizmetleri / Restaurants and accommodation
  services" index from TÜİK, save it as `data/cpi_restaurants_hotels_manual.csv` (columns
  `month` as YYYY-MM and `index`, any base year), then re-run `python src/build_cpi.py && python src/clean.py`.
  `amount_real_rest_try` is then added automatically.
- **Update:** the data end on 26 Nov 2026, and November 2026 CPI is included, so no month
  is carried forward. Re-running `build_cpi.py` after a new release only moves the base month.
