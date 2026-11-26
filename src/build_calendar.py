"""Parse Sabancı University academic calendar pages (saved HTML) into a tidy CSV.

Keeps only the undergraduate (LİSANS) column and the events that matter for
this project: start/end of classes, final exam periods and holidays.

Usage:  python src/build_calendar.py
Output: data/calendar_events.csv
"""
import html
import re
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "calendar"
OUT = ROOT / "data" / "calendar_events.csv"

TR_MONTHS = {"Oca": 1, "Şub": 2, "Mar": 3, "Nis": 4, "May": 5, "Haz": 6,
             "Tem": 7, "Ağu": 8, "Eyl": 9, "Eki": 10, "Kas": 11, "Ara": 12}
MON = "|".join(TR_MONTHS)


def parse_range(text):
    """Turn '24 May - 04 Haz 2025', '02-12 Oca 2025', '30 Ağu 2024' or
    '23 Eyl 2024 11 Oca 2025' into (start, end) dates."""
    t = " ".join(text.split())
    m = re.fullmatch(rf"(\d{{1,2}}) ({MON}) (\d{{4}}) (\d{{1,2}}) ({MON}) (\d{{4}})", t)
    if m:
        d1, m1, y1, d2, m2, y2 = m.groups()
        return date(int(y1), TR_MONTHS[m1], int(d1)), date(int(y2), TR_MONTHS[m2], int(d2))
    m = re.fullmatch(rf"(\d{{1,2}}) ({MON}) - (\d{{1,2}}) ({MON}) (\d{{4}})", t)
    if m:
        d1, m1, d2, m2, y = m.groups()
        y = int(y)
        y1 = y - 1 if TR_MONTHS[m1] > TR_MONTHS[m2] else y
        return date(y1, TR_MONTHS[m1], int(d1)), date(y, TR_MONTHS[m2], int(d2))
    m = re.fullmatch(rf"(\d{{1,2}})-(\d{{1,2}}) ({MON}) (\d{{4}})", t)
    if m:
        d1, d2, mo, y = m.groups()
        return date(int(y), TR_MONTHS[mo], int(d1)), date(int(y), TR_MONTHS[mo], int(d2))
    m = re.fullmatch(rf"(\d{{1,2}}) ({MON}) (\d{{4}})", t)
    if m:
        d, mo, y = m.groups()
        x = date(int(y), TR_MONTHS[mo], int(d))
        return x, x
    return None


def classify(name):
    low = name.lower()  # str.upper() mangles Turkish i/İ, so match on lower case
    if "telaf" in low:
        return None  # make-up lectures / make-up exams, not holidays or finals
    if "dönem sonu sinavlari" in low.replace("ı", "i"):
        return "finals"
    if "dersleri̇n başlamasi" in low or name.startswith("DERSLERİN BAŞLAMASI"):
        return "classes_start"
    if name.startswith("DERSLERİN SONA ERMESİ"):
        return "classes_end"
    if "bayram" in low or "tatil" in low:
        return "holiday"
    return None


rows = []
for f in sorted(RAW.glob("*.html")):
    text = f.read_text(encoding="utf-8")
    year = re.search(r"<b>(\d{4} - \d{4})</b>", text).group(1)
    for name, rest in re.findall(
            r"<tr>\s*<td class='acadGenel'>(.*?)<!--.*?</td>(.*?)</tr>", text, re.S):
        name = " ".join(html.unescape(name).split())
        kind = classify(name)
        if not kind:
            continue
        cells = re.findall(r"<td[^>]*>(.*?)</td>", rest, re.S)
        lisans = html.unescape(re.sub(r"<[^>]+>", " ", cells[1])).strip()  # column 2 = LİSANS
        rng = parse_range(lisans)
        if not rng:
            continue
        rows.append({"academic_year": year, "type": kind, "event": name,
                     "start": rng[0], "end": rng[1]})

cal = pd.DataFrame(rows).drop_duplicates(["type", "start", "end"]).sort_values("start")
cal.to_csv(OUT, index=False)
print(f"{len(cal)} events -> {OUT.relative_to(ROOT)}")
print(cal[["type", "start", "end", "event"]].to_string(index=False, max_colwidth=45))
