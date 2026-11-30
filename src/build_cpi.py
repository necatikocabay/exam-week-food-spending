"""Build a monthly Turkish CPI deflator table -> data/cpi_tr.csv

Source: TÜİK consumer price index, monthly % changes as republished on the
Central Bank of the Republic of Türkiye (TCMB) public statistics page
(no API key needed):
    https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/Istatistikler/Enflasyon+Verileri/Tuketici+Fiyatlari

TÜİK's own index levels are only available from its data portal / SDMX service,
which require a personal API key. Deflating only needs index *ratios*, so the
general CPI is rebuilt here by chain-linking the official monthly % changes and
is expressed with the base month (latest published month) = 100.
The two-decimal rounding of the published rates gives a cumulative error well
below 0.1 % over two years. The script checks the chained series against the
published annual % changes.

Restaurants & hotels sub-index: not on the TCMB page. If an official monthly
series is downloaded by hand from TÜİK, save it as
    data/cpi_restaurants_hotels_manual.csv   (columns: month [YYYY-MM], index)
in any base year; it is rescaled to base month = 100 and merged.

Output columns: month, cpi_general, cpi_restaurants_hotels, cpi_general_mom_pct,
                source, retrieved

Usage:  python src/build_cpi.py
"""
import datetime as dt
import html
import re
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "cpi_tr.csv"
REST_MANUAL = ROOT / "data" / "cpi_restaurants_hotels_manual.csv"
URL = ("https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/"
       "Istatistikler/Enflasyon+Verileri/Tuketici+Fiyatlari")
SOURCE = "TUIK CPI monthly % change via tcmb.gov.tr (Tuketici Fiyatlari), chain-linked"

FIRST_MONTH = "2024-11"   # first month of the card statement


def fetch_rates() -> pd.DataFrame:
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (data-download)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        page = r.read().decode("utf-8", errors="replace")
    rows = re.findall(
        r"<td[^>]*>\s*(\d{2})-(\d{4})\s*</td>\s*<td[^>]*>\s*(-?[\d.]+)\s*</td>\s*"
        r"<td[^>]*>\s*(-?[\d.]+)\s*</td>", html.unescape(page))
    if not rows:
        raise SystemExit("CPI table not found on the TCMB page; the layout may have changed.")
    df = pd.DataFrame(rows, columns=["mm", "yyyy", "yoy_pct", "mom_pct"])
    df["month"] = pd.PeriodIndex(df["yyyy"] + "-" + df["mm"], freq="M")
    df[["yoy_pct", "mom_pct"]] = df[["yoy_pct", "mom_pct"]].astype(float)
    return df.sort_values("month").set_index("month")[["yoy_pct", "mom_pct"]]


def chain(rates: pd.Series, base: pd.Period) -> pd.Series:
    """Index levels with `base` = 100 from monthly % changes."""
    level = (1 + rates / 100).cumprod()
    return 100 * level / level.loc[base]


def main():
    rates = fetch_rates()
    base = rates.index.max()
    idx = chain(rates["mom_pct"], base)

    # consistency check: chained 12-month change vs published annual change
    yoy = (idx / idx.shift(12) - 1) * 100
    gap = (yoy - rates["yoy_pct"]).loc[pd.Period(FIRST_MONTH, "M"):].abs().max()
    print(f"max |chained yoy - published yoy| since {FIRST_MONTH}: {gap:.3f} pp")
    if gap > 0.15:
        raise SystemExit("Chained index disagrees with published annual rates; check the page.")

    out = pd.DataFrame({"cpi_general": idx.round(4),
                        "cpi_general_mom_pct": rates["mom_pct"]})
    out = out.loc[pd.Period(FIRST_MONTH, "M"):]

    out["cpi_restaurants_hotels"] = pd.NA
    if REST_MANUAL.exists():
        rest = pd.read_csv(REST_MANUAL, dtype={"month": str})
        rest = rest.set_index(pd.PeriodIndex(rest["month"], freq="M"))["index"].astype(float)
        if base in rest.index:
            out["cpi_restaurants_hotels"] = (100 * rest / rest.loc[base]).round(4).reindex(out.index)
            print(f"restaurants & hotels sub-index merged from {REST_MANUAL.name}")
        else:
            print(f"{REST_MANUAL.name} has no value for base month {base}; ignored")

    out["source"] = SOURCE
    out["retrieved"] = dt.date.today().isoformat()
    out.index = out.index.astype(str)
    out.index.name = "month"
    out = out.reset_index()[["month", "cpi_general", "cpi_restaurants_hotels",
                             "cpi_general_mom_pct", "source", "retrieved"]]
    out.to_csv(OUT, index=False)
    print(f"{OUT.relative_to(ROOT)}: {out['month'].iloc[0]} .. {out['month'].iloc[-1]} "
          f"({len(out)} months), base month {base} = 100")


if __name__ == "__main__":
    main()
