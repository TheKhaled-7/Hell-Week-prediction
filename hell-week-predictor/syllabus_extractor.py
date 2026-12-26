"""Find assignment deadlines in a course syllabus, and measure how well it does.

The extractor is deliberately simple: find every date in the text (month and
day, day and month, or numeric month/day), keep the ones that sit on a line that
names an assessment or uses a due word, and return the date with the line it came
from so a person can check it.

Run it on the bundled corpus of nine hand-labelled public course outlines and it
prints the per-document table and the micro precision, recall and F1 that the
report quotes.

Usage:  python syllabus_extractor.py
"""

import csv
import os
import re

CORPUS = os.path.join("data", "syllabi")
LABELS = os.path.join("data", "syllabi_labels.csv")
SOURCES = os.path.join("data", "syllabi_sources.csv")

MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}

# a line counts if it carries a due word ...
DUE_WORD = re.compile(r"\b(due|deadline|submi\w*|hand\s*in)\b", re.I)
# ... or names an assessment and numbers it ("Assignment 3", "PS 2", "Exam 1")
ASSESSMENT = (r"(assignment|problem\s*set|ps|hw|homework|quiz|examination|exam|midterm|test"
              r"|project|paper|essay|lab|proposal|draft|presentation|reflection|worksheet)")
NUMBERED = re.compile(r"\b" + ASSESSMENT + r"\b\s*#?\s*\d", re.I)

NUMERIC_DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b")
MONTH_DAY = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2})\b", re.I)
DAY_MONTH = re.compile(r"\b(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\b", re.I)


def month_number(token):
    t = token.lower().rstrip(".")
    for k in (t[:3], t):
        if k in MONTHS:
            return MONTHS[k]
    return None


def date_mentions(text):
    """Every plausible date in the text, as (month, day, start, end)."""
    found = []
    for m in NUMERIC_DATE.finditer(text):
        a, b = int(m.group(1)), int(m.group(2))
        if 1 <= a <= 12 and 1 <= b <= 31:
            found.append((a, b, m.start(), m.end()))
    for m in MONTH_DAY.finditer(text):
        mo, d = month_number(m.group(1)), int(m.group(2))
        if mo and 1 <= d <= 31:
            found.append((mo, d, m.start(), m.end()))
    for m in DAY_MONTH.finditer(text):
        mo, d = month_number(m.group(2)), int(m.group(1))
        if mo and 1 <= d <= 31:
            found.append((mo, d, m.start(), m.end()))
    return sorted(found, key=lambda x: x[2])


def line_at(text, start, end):
    lo = text.rfind("\n", 0, start) + 1
    hi = text.find("\n", end)
    return " ".join(text[lo:hi if hi > 0 else len(text)].split())


def extract(text):
    """Deadlines as {(month, day): line}, one entry per date."""
    out = {}
    for mo, d, s, e in date_mentions(text):
        line = line_at(text, s, e)
        if not (DUE_WORD.search(line) or NUMBERED.search(line)):
            continue
        out.setdefault((mo, d), line[:160])
    return out


def load_labels():
    truth = {}
    names = {}
    with open(LABELS, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            truth.setdefault(row["doc_id"], set()).add((int(row["month"]), int(row["day"])))
            names[row["doc_id"]] = row["document"]
    return truth, names


def main():
    truth, names = load_labels()
    order = sorted(truth, key=lambda d: (-len(truth[d]), d))

    print("%-34s %7s %6s %7s %7s %7s" % ("document", "labels", "found", "right", "extra", "missed"))
    tp = fp = fn = 0
    for doc in order:
        path = os.path.join(CORPUS, doc + ".txt")
        with open(path, encoding="utf-8", errors="ignore") as fh:
            got = extract(fh.read())
        T, G = set(truth[doc]), set(got)
        right = len(T & G)
        tp += right
        fp += len(G - T)
        fn += len(T - G)
        print("%-34s %7d %6d %7d %7d %7d" % (names[doc], len(T), len(G), right, len(G - T), len(T - G)))

    precision = tp / (tp + fp)
    recall = tp / (tp + fn)
    f1 = 2 * precision * recall / (precision + recall)
    print("\n%d real deadlines in %d documents" % (tp + fn, len(order)))
    print("returned %d dates, %d of them right, and found %d of the %d"
          % (tp + fp, tp, tp, tp + fn))
    print("precision %.3f   recall %.3f   F1 %.3f" % (precision, recall, f1))
    print("\nIt is exact on some documents and weak on others. The failures are structural:")
    print("column tables split a label from its date, lines that wrap mid-list lose the cue")
    print("word, and grading ratios such as 18-20/20 look like dates. Treat the output as a")
    print("first pass a person checks, not an unattended parser.")


if __name__ == "__main__":
    main()
