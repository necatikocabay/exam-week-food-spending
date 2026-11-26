"""One-off step, run only where the raw bank statement exists (NOT part of the repo workflow).

Reads the raw bank statement export (.xls) and keeps ONLY card purchases with
date, time, merchant and amount. Drops name, IBAN, account/card numbers,
balances, receipt numbers, transfers and fees.

Usage:  python src/extract_private.py path/to/statement.xls
Output: data/private/card_purchases.csv   (gitignored - local only)
"""
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "private" / "card_purchases.csv"


def merchant_of(desc: str) -> str:
    d = desc.strip()
    m = re.match(r"SATIŞ-\d+\*\d+-(.*)", d)            # card purchase line: masked card no dropped
    if m:
        return m.group(1).strip()
    m = re.match(r"\d+-\s+[\d.]+\w+\s*-(.*)-SATIŞ", d)   # alternative purchase line format (online / FX)
    if m:
        return m.group(1).strip()
    return None


def main(src: Path):
    raw = pd.read_excel(src, engine="xlrd", header=None)
    header_row = raw.index[raw[0].astype(str).str.strip() == "Tarih"][0]
    df = raw.iloc[header_row + 1:, :6].copy()
    df.columns = ["date", "description", "bank_tag", "amount", "balance", "receipt_no"]
    df = df.dropna(subset=["date", "description"])
    df = df[df["description"].str.contains("SATIŞ", na=False)]

    ts = pd.to_datetime(df["receipt_no"].astype(str).str[:19],
                        format="%Y-%m-%d-%H.%M.%S", errors="coerce")
    out = pd.DataFrame({
        "date": pd.to_datetime(df["date"], format="%d/%m/%Y").dt.date,
        "time": ts.dt.strftime("%H:%M:%S"),
        "merchant": df["description"].map(merchant_of),
        "amount_try": pd.to_numeric(df["amount"]),
    }).dropna(subset=["merchant"])
    out = out.sort_values(["date", "time"]).reset_index(drop=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False)
    print(f"{len(out)} card purchases -> {OUT.relative_to(ROOT)} "
          f"({out['date'].min()} .. {out['date'].max()})")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "raw" / "statement.xls")
