# Exam Week Food Spending

**Do exam periods change how I eat?** A personal data science project testing whether my food spending shifts during exam periods: more delivery orders, a move away from campus and grocery spending toward delivery, later-night orders, and different basket sizes.

> DSA210 Introduction to Data Science, term project, Sabancı University, Fall 2026-27.
> **Status:** data pipeline complete, analysis in progress. Results will be added here as they are produced.

---

## Motivation

During midterm and final weeks I have the feeling that I cook less, eat on campus less and order food more often, sometimes late at night. This project checks whether that feeling holds up in two years of my own card transactions, using exam dates matched day by day against what I actually spent. The question is personal, but the setup (one person's transaction log against a known calendar of stressful events) is a common observational design with its own statistical pitfalls.

## Data

| Source | What it gives | Coverage |
|---|---|---|
| My own bank card transactions | Date, hour, amount and merchant-based category of each food purchase | 26 Nov 2024 - 26 Nov 2026 |
| Midterm dates | 30 exam dates compiled one by one from official course announcements (one date inferred from a location e-mail, none guessed) | Fall 2024 - Fall 2026 |
| Sabancı University academic calendar | Semester start/end, final exam weeks, official holidays | 2024-25, 2025-26, 2026-27 |

**Excluded period.** I spent 1 Mar - 3 Aug 2026 on an Erasmus exchange in Italy. A different country, currency, set of delivery apps and exam system make that period a confounder, so it is flagged (`abroad = True`) and left out of the main analysis.

**Food transactions used in the main analysis (Italy excluded):**

| Category | Description | Transactions |
|---|---|---:|
| `delivery/meal` | Meal delivery apps (mostly Yemeksepeti, also Trendyol Yemek, Uber Eats, ...) | 324 |
| `delivery/grocery` | Grocery delivery (Getir, Yemeksepeti Market) | 72 |
| `campus` | Campus cafés, restaurants and vending machines | 296 |
| `dine_out` | Restaurants and cafés off campus (keyword-based) | 351 |
| `market` | Supermarkets (Migros, BİM, Carrefour, ...) | 81 |

Aggregated to **79 full weeks**: 22 exam weeks, 26 in-semester weeks without exams, 31 holiday/break weeks.

### Privacy

- The raw bank statement is **never** stored in this repository. Only a local-only extraction script reads it, on my own machine.
- The public transaction table (`data/processed/food_transactions.csv`) contains only
  `date, hour, category, subcategory, platform, amount_try, abroad`, plus the derived
  `amount_real_try` and `cpi_carried_forward` (inflation adjustment).
- No merchant names, account or card numbers, IBAN, balances, receipt numbers or names of people.
- Times are rounded to the hour and amounts to the nearest 10 TL.
- Intermediate files with merchant names, and the venue-specific category rules, are git-ignored and stay local.

## Hypotheses

Defined before running any tests. α = 0.05 for each test.

| # | Alternative hypothesis | Variables | Planned test |
|---|---|---|---|
| H1 | Meal delivery orders increase in exam-heavy weeks | `weekly.n_delivery_meal` ~ `exam_week`, `midterms` | Mann-Whitney U, permutation test |
| H2 | Orders increase as an exam gets closer | `daily.n_delivery_meal` ~ `days_to_next_exam`, `exams_next_7d` | Spearman correlation, Poisson / Negative Binomial regression |
| H3 | Spending shifts from campus/market to delivery during exam periods | category × exam week | Chi-square test of independence |
| H4 | Late-night (22:00-05:00) orders increase during exam periods | `n_delivery_night` | Chi-square / Fisher's exact (only 27 night orders, low power, exploratory) |
| H5 | Basket size changes during exam periods | `amount_real_try` (inflation-adjusted) | Mann-Whitney U |

**Main model:** number of delivery orders ~ exam intensity + holiday + semester (+ day of week), fitted as Poisson and compared with Negative Binomial (daily counts show mild overdispersion).

### Methodological notes

- **Exam intensity, not just a 0/1 flag.** Midterms are dense (in Fall 2025 almost every November week had one), so a binary "exam week" label is blurry. Main variables are `exams_next_7d` (exams in the coming 7 days, including today) and `days_to_next_exam`.
- **Final exams have no personal dates.** Only the official finals period and the number of courses taken each term are known (`data/final_counts.csv`). Each finals-period day therefore carries an *expected* load of n_finals / period length (e.g. 6 finals over 11 days = 0.55 per day). `exams_next_7d` = midterms in the next 7 days + this expected finals load (a float; the finals part is also stored as `finals_load_next_7d`, the weekly table has `finals_load`). Inside a finals period the real next exam day is unknown, so `days_to_next_exam` is 0 there; models should control for `is_finals`.
- **The right comparison group.** Exam weeks vs. holiday weeks would mostly measure "on campus vs. at home". The main comparison is **in-semester exam weeks vs. in-semester non-exam weeks**. Holidays enter as a separate group or control. With only 26 non-exam semester weeks, power is limited.
- **Weeks are not independent** (lag-1 autocorrelation ≈ 0.34). Permutation tests shuffle labels **within semesters** (block permutation), and regressions use HAC (Newey-West) or semester-clustered standard errors.
- **Multiple testing.** Holm correction across H1-H5. Anything outside these five is labelled exploratory.
- **Effect sizes.** Each result is reported as test + statistic + p-value, an estimate in original units with a 95% confidence interval (e.g. "+x orders per week"), and an effect size.
- **Inflation.** Food prices rose sharply over the two years. Domestic TL amounts are converted to constant November 2026 prices with the general TÜİK monthly CPI (`amount_real_try`, see `data/cpi_tr_NOTE.md`) before any amount comparison. Spending abroad is not deflated. Count-based results are unaffected and form the main findings.
- **Association, not causation.** This is observational data from a single person. Stress, time pressure and simply being on campus cannot be told apart.

## Repository structure

```
src/extract_private.py                local-only: bank statement → card purchases (not runnable without the statement)
src/build_calendar.py                  academic calendar pages → data/calendar_events.csv
src/build_cpi.py                       monthly CPI changes (TCMB page) → data/cpi_tr.csv
src/clean.py                           card purchases + exam dates + CPI → data/processed/*
data/midterms.csv                      midterm dates with source notes
data/calendar_events.csv               semesters, final weeks, holidays
data/final_counts.csv                  number of finals per term (personal final dates unknown)
data/cpi_tr.csv                        monthly CPI index (base 2026-11 = 100)
data/cpi_tr_NOTE.md                    CPI source and method
data/processed/food_transactions.csv   one row per food purchase (anonymised)
data/processed/daily.csv               daily counts, spending and exam variables
data/processed/weekly.csv              full weeks only, Italy excluded
requirements.txt
```

## How to run

```bash
pip install -r requirements.txt
python src/build_calendar.py   # needs the saved calendar pages (local, git-ignored)
python src/build_cpi.py        # downloads monthly CPI changes, writes data/cpi_tr.csv
python src/clean.py            # needs the local-only card purchase and merchant rule files
```

`clean.py` depends on two local-only files (card purchases and merchant rules) that are not in the repository, so anyone cloning the repo cannot rebuild the processed tables from scratch. **Start from `data/processed/`**: all analysis notebooks will read only those tables, so every result can be reproduced from them.

## Roadmap

- [x] Topic, data sources and hypotheses defined
- [x] Midterm dates and academic calendar compiled
- [x] Cleaning pipeline and anonymised processed tables
- [x] Inflation adjustment (TÜİK CPI)
- [x] Exploratory data analysis: weekly trend with exam periods, hour-of-day pattern, category shares, orders vs. days to next exam
- [ ] Hypothesis tests H1-H5 with Holm correction (H1-H3 done)
- [ ] Poisson / Negative Binomial regression with controls
- [ ] Machine learning: weekly order forecasting
- [ ] Time series and causal inference discussion
- [ ] Final presentation (this README and/or GitHub Pages)

## Limitations

- Cash and other cards are not visible, so spending is undercounted.
- `dine_out` and some `campus` labels come from merchant-name keywords and are not perfect.
- Most Fall 2024 midterms fall before the data starts (only 3 of 8 are covered).
- Late-night orders are rare (27), so the late-night hypothesis (H4) has low power and is treated as exploratory.
- Amounts are deflated with the general CPI, not a restaurant-specific index, and are rounded to 10 TL before deflation.
- Exam dates are known, but whether I was on campus on a given day is not.
- Single-person observational data: findings describe my own habits and do not support causal claims.
