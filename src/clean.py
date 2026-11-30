"""Categorise card purchases and build analysis tables.

Reads (local only, gitignored - produced by src/extract_private.py):
    data/private/card_purchases.csv    date, time, merchant, amount (no IBAN/name/balance)
    data/private/merchant_rules.csv    category rules that name individual local businesses
Reads (committed):
    data/midterms.csv                  midterm dates collected from SUCourse e-mails
    data/calendar_events.csv           finals/holidays (src/build_calendar.py)
    data/cpi_tr.csv                    monthly CPI deflator (src/build_cpi.py)

Writes (committed, no personal identifiers, balances, IBAN or counterpart names):
    data/processed/food_transactions.csv   one row per food purchase
                                           (hour only, amount rounded to 10 TL,
                                           plus CPI-deflated real amounts)
    data/processed/daily.csv               one row per day, counts/spend + exam features
    data/processed/weekly.csv              one row per ISO week

Usage:  python src/clean.py
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PURCHASES = ROOT / "data" / "private" / "card_purchases.csv"
OUT = ROOT / "data" / "processed"
CPI = ROOT / "data" / "cpi_tr.csv"

# Period spent abroad on Erasmus (Italy): excluded from the analysis.
ABROAD = (pd.Timestamp("2026-03-01"), pd.Timestamp("2026-08-03"))

# Semesters actually taken at Sabancı: first day of classes -> last day of finals.
SEMESTERS = {
    "Fall 2024": ("2024-09-23", "2025-01-12"),
    "Spring 2025": ("2025-02-05", "2025-06-04"),
    "Fall 2025": ("2025-09-29", "2026-01-14"),
    "Fall 2026": ("2026-09-28", "2027-01-13"),
}

# --------------------------------------------------------------------------
# Merchant -> category rules (first match wins). Patterns run on upper-case
# merchant text. Order matters: grocery delivery before food delivery.
#
# Public rules below cover delivery platforms, national/international chains
# and generic keywords. Rules naming individual local businesses live in the
# gitignored file data/private/merchant_rules.csv (columns: order, category,
# subcategory, platform, pattern). Both sets are merged by `order`; a private
# rule shares the order (and category) of the public rule it extends, so the
# first-match-wins result is the same as a single combined regex.
# --------------------------------------------------------------------------
MERCHANT_RULES = ROOT / "data" / "private" / "merchant_rules.csv"

PUBLIC_RULES = [
    # (order, category, subcategory, platform, pattern)
    # online delivery - groceries
    (10, "delivery", "grocery", "Getir", r"GETIR"),
    (20, "delivery", "grocery", "Yemeksepeti", r"YEMEK SEPETI MARKET|Y\.MARKET|YEMEK SEPETI VALE"),
    # online delivery - meals
    (30, "delivery", "meal", "Yemeksepeti", r"YEMEK ?SEPET|YEMEKPAY"),
    (40, "delivery", "meal", "Uber Eats", r"UBER EATS"),
    (50, "delivery", "meal", "Trendyol Yemek", r"TRENDYOL YEMEK"),
    (60, "delivery", "meal", "Deliveroo", r"DELIVEROO"),
    (70, "delivery", "meal", "Just Eat", r"JUSTEAT"),
    (80, "delivery", "meal", "Glovo", r"GLOVO"),
    # campus (Sabancı University, Tuzla)
    (90, "campus", "campus", None, r"SABANCI"),
    (100, "campus", "vending", None, r"MATIK|OTOMAT"),
    # supermarkets
    (110, "market", "market", None,
     r"MIGROS|BIM |FILE |MARKET|CARREFOUR|MACROCENTER|SOK[ -]|A101|SARKUTERI|PEYNIRCI|"
     r"MEYVE SEBZE|ALBERT HEIJN|"
     r"ESSELUNGA|SUPERMERCATI|COOP |LIDL|CONAD|PAM |CARREFOUR"),
    # eating / drinking out (keyword based, best effort)
    (120, "dine_out", "dine_out", None,
     r"RESTORAN|RESTAURANT|RISTORANTE|CHINESE|CHINA|SUSHI|BURGER|PIZZ|TANTUNI|DONER|"
     r"KOFTE|KEBAP|DURUM|BOREK|MIDYE|MANTI|PITA|MEYHANE|CAFE|CAFFE|KAHVE|"
     r"COFFEE|SBX|SBUX|STARBUCKS|SIMIT|TATLI|SEKERLEME|GIDA|GURME|FOOD|LOUNGE|BIG CHEFS|"
     r"HMSHOST|HAFIZMUSTAFA|BAR |GELATO|BAKERY|DELICATESSEN|"
     r"BRASSERIE|BUFE|KURUYEMIS|LOKANTA|ET MANGAL|BALIK|MC ?DONALD|"
     r"TAVUK DUNYASI|GLORIA JEANS|KAHVALTI|FIRIN|PASTANE|UNLU MAMUL|OCAKBASI|KUMRU|KAFE|"
     r"CIKOLATA|CROISSANT|HAFIZ MUSTAFA"),
]


def load_rules():
    """Public rules + local merchant rules, sorted by order (stable: public first)."""
    if not MERCHANT_RULES.exists():
        raise SystemExit(f"{MERCHANT_RULES} not found. It holds the local merchant-name "
                         "category rules (order, category, subcategory, platform, pattern) "
                         "and is kept out of the repo on purpose.")
    priv = pd.read_csv(MERCHANT_RULES, dtype=str, keep_default_na=False)
    rules = list(PUBLIC_RULES)
    for r in priv.itertuples(index=False):
        rules.append((int(r.order), r.category, r.subcategory, r.platform or None, r.pattern))
    rules.sort(key=lambda r: r[0])
    return [(c, s, p, re.compile(rx)) for _, c, s, p, rx in rules]


TR_ASCII = str.maketrans("İIıŞşĞğÜüÖöÇç", "IIISSGGUUOOCC")


def normalize(text: str) -> str:
    """Upper-case ASCII form so 'MİGROS', 'Migros' and 'MIGROS' all match."""
    return text.translate(TR_ASCII).upper()


def categorize(merchant: str, compiled):
    u = normalize(merchant)
    for cat, sub, platform, rx in compiled:
        if rx.search(u):
            return cat, sub, platform
    return None, None, None


def load_purchases() -> pd.DataFrame:
    if not PURCHASES.exists():
        raise SystemExit(f"{PURCHASES} not found. Run src/extract_private.py on the raw "
                         "statement first (locally, outside the repo workflow).")
    df = pd.read_csv(PURCHASES)
    df["timestamp"] = pd.to_datetime(df["date"] + " " + df["time"], errors="coerce")
    df["date"] = pd.to_datetime(df["date"])
    return df


def build_transactions(purchases: pd.DataFrame):
    purchases = purchases.copy()
    compiled = load_rules()
    purchases[["category", "subcategory", "platform"]] = purchases["merchant"].apply(
        lambda m: pd.Series(categorize(m, compiled)))
    food = purchases.dropna(subset=["category"])
    food = food[food["amount_try"] < 0]                # drop refunds / 0-TL card checks
    # Anonymisation of the public table: exact HH:MM is dropped (only the hour
    # is kept) and amounts are rounded half-up to the nearest 10 TL.
    food = food.sort_values("timestamp", kind="stable")
    food = food.assign(
        hour=food["timestamp"].dt.hour.astype(int),
        amount_try=round_to_10(-food["amount_try"]),
        abroad=food["date"].between(*ABROAD),
    )
    cols = ["date", "hour", "category", "subcategory", "platform", "amount_try", "abroad"]
    return food[cols].reset_index(drop=True), purchases


def add_real_amounts(food: pd.DataFrame) -> pd.DataFrame:
    """Deflate nominal TL amounts to prices of the base month (latest CPI month).

    amount_real_try = amount_try * CPI(base) / CPI(month of purchase), whole TL.
    Computed from the 10-TL-rounded amount so the exact amount cannot be recovered.
    Months after the latest published CPI reuse the last index
    (cpi_carried_forward = True). Rows abroad (Italy, EUR spending) are not
    deflated with Turkish CPI: real amounts stay empty.
    If data/cpi_tr.csv has the restaurants & hotels sub-index, amount_real_rest_try
    is added the same way.
    """
    cpi = pd.read_csv(CPI)
    cpi["month"] = pd.PeriodIndex(cpi["month"], freq="M")
    cpi = cpi.set_index("month").sort_index()
    base = cpi.index.max()
    month = food["date"].dt.to_period("M")
    carried = month > base
    month = month.where(~carried, base)
    series = {"amount_real_try": "cpi_general"}
    if cpi["cpi_restaurants_hotels"].notna().all():
        series["amount_real_rest_try"] = "cpi_restaurants_hotels"
    for col, idx in series.items():
        level = cpi[idx]
        factor = level.loc[base] / month.map(level)
        real = np.floor(food["amount_try"] * factor + 0.5)
        food[col] = real.where(~food["abroad"]).astype("Int64")
    food["cpi_carried_forward"] = carried
    print(f"CPI base month: {base} (real amounts in {base} TL); deflators: {list(series.values())}")
    return food


def round_to_10(x: pd.Series) -> pd.Series:
    """Round half-up to the nearest 10 TL (487.50 -> 490, 485 -> 490)."""
    return (np.floor(x / 10 + 0.5) * 10).astype(int)


def exam_features(days: pd.DatetimeIndex) -> pd.DataFrame:
    mid = pd.read_csv(ROOT / "data" / "midterms.csv", parse_dates=["date"])
    cal = pd.read_csv(ROOT / "data" / "calendar_events.csv", parse_dates=["start", "end"])

    f = pd.DataFrame(index=days)
    f.index.name = "date"
    per_day = mid.groupby("date").size()
    f["midterms_today"] = per_day.reindex(days, fill_value=0).values

    def in_ranges(kind):
        mask = np.zeros(len(days), dtype=bool)
        for _, r in cal[cal["type"] == kind].iterrows():
            mask |= (days >= r["start"]) & (days <= r["end"])
        return mask

    f["is_holiday"] = in_ranges("holiday")

    # finals only count for semesters actually taken
    finals = cal[cal["type"] == "finals"]
    taken = [(pd.Timestamp(a), pd.Timestamp(b)) for a, b in SEMESTERS.values()]
    finals = finals[finals["end"].apply(lambda e: any(a <= e <= b for a, b in taken))]
    fin_mask = np.zeros(len(days), dtype=bool)
    for _, r in finals.iterrows():
        fin_mask |= (days >= r["start"]) & (days <= r["end"])
    f["is_finals"] = fin_mask

    f["semester"] = None
    for name, (a, b) in SEMESTERS.items():
        f.loc[(days >= a) & (days <= b), "semester"] = name
    f["in_semester"] = f["semester"].notna()

    # exam load: midterms in the next 7 days (including today); finals days count as 1
    exam_days = pd.Series(f["midterms_today"] + f["is_finals"].astype(int), index=days)
    rev = exam_days[::-1].rolling(7, min_periods=1).sum()[::-1]
    f["exams_next_7d"] = rev.astype(int).values

    # days until the next exam (midterm or finals day), capped at 30
    # use every known exam date, including ones after the statement ends
    finals_days = [d for _, r in finals.iterrows()
                   for d in pd.date_range(r["start"], r["end"])]
    exam_dates = pd.DatetimeIndex(sorted(set(mid["date"]) | set(finals_days)))
    nxt = np.searchsorted(exam_dates.values, days.values)
    dist = np.full(len(days), np.nan)
    ok = nxt < len(exam_dates)
    dist[ok] = (exam_dates.values[nxt[ok]] - days.values[ok]) / np.timedelta64(1, "D")
    f["days_to_next_exam"] = np.minimum(dist, 30)
    return f


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    purchases_all = load_purchases()
    food, purchases = build_transactions(purchases_all)
    food = add_real_amounts(food)
    food.to_csv(OUT / "food_transactions.csv", index=False)

    days = pd.date_range(purchases_all["date"].min(), purchases_all["date"].max(), freq="D")
    daily = exam_features(days)
    for cat in ["delivery", "campus", "market", "dine_out"]:
        sub = food[food["category"] == cat].groupby("date")["amount_try"]
        daily[f"n_{cat}"] = sub.size().reindex(days, fill_value=0).values
        daily[f"spend_{cat}"] = sub.sum().reindex(days, fill_value=0).astype(int).values
    meal = food[(food["category"] == "delivery") & (food["subcategory"] == "meal")]
    daily["n_delivery_meal"] = meal.groupby("date").size().reindex(days, fill_value=0).values
    night = meal[(meal["hour"] >= 22) | (meal["hour"] < 5)]
    daily["n_delivery_night"] = night.groupby("date").size().reindex(days, fill_value=0).values
    daily["weekday"] = days.day_name()
    daily["abroad"] = (days >= ABROAD[0]) & (days <= ABROAD[1])
    # real (CPI-deflated) spend, empty for days abroad
    for cat in ["delivery", "campus", "market", "dine_out"]:
        sub = food[food["category"] == cat].groupby("date")["amount_real_try"].sum()
        daily[f"spend_real_{cat}"] = (sub.reindex(days, fill_value=0).astype("Int64")
                                      .where(~daily["abroad"]).values)
    daily = daily.reset_index()  # spend_* = sums of the rounded (10 TL) amounts
    daily.to_csv(OUT / "daily.csv", index=False)

    # weekly table (Mon-Sun), Italy weeks dropped
    d = daily[~daily["abroad"]].copy()
    d["week"] = d["date"].dt.to_period("W-SUN").dt.start_time
    agg = {c: "sum" for c in d.columns if c.startswith(("n_", "spend_", "midterms_"))}
    agg.update(is_finals="max", is_holiday="max", in_semester="max", date="count")
    weekly = d.groupby("week").agg(agg).rename(columns={"date": "n_days",
                                                        "midterms_today": "midterms"})
    weekly["exam_week"] = (weekly["midterms"] > 0) | weekly["is_finals"]
    weekly = weekly[weekly["n_days"] == 7].reset_index()  # drop partial first/last weeks
    real_cols = [c for c in weekly.columns if c.startswith("spend_real_")]
    weekly = weekly[[c for c in weekly.columns if c not in real_cols] + real_cols]
    weekly.to_csv(OUT / "weekly.csv", index=False)

    # ---------------- report ----------------
    in_scope = food[~food["abroad"]]
    print(f"card purchases: {len(purchases)}")
    print(f"food purchases: {len(food)} (abroad excluded -> {len(in_scope)})")
    print(in_scope.groupby(["category", "subcategory"]).size().to_string())
    print(f"days: {len(daily)}, weeks kept: {len(weekly)} "
          f"(exam weeks {int(weekly['exam_week'].sum())})")
    unmatched = purchases[purchases["category"].isna()]["merchant"].value_counts()
    print(f"uncategorised merchants: {len(unmatched)} (top 15 below)")
    print(unmatched.head(15).to_string())


if __name__ == "__main__":
    main()
