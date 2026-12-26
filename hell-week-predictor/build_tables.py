"""Build the derived tables the rest of the project runs on.

Reads the OULAD csv files in data/raw/ and writes small tables to data/derived/.
Run download_data.py first: this step needs the full 10.7M-row activity log.

Outputs (all small enough to ship with the project):
  module_presentations.csv   term length, study hours scaled to it, background
                             hours, registrations, one row per module-presentation
  assessments_derived.csv    one row per deadline: type, week, grade weight, the
                             activity its window drew, and the hours that implies
  type_shapes.csv            how each type's work is spread over the five weeks
                             before the deadline
  cohort_pressure.csv        pressure (demand / capacity) per week per term
  activity_by_day.csv        VLE clicks per module-presentation per day
  activity_summary.csv       how much heavier a week with a deadline is
  metrics.json               the headline numbers from the report
  type_shapes_comparison.csv figure 5.1 with the corrected labels next to the
                             ones the report shipped (default mode only)

Usage:  python build_tables.py                    corrected labels (default)
        python build_tables.py --shipped-labels   the labels the report used

The two modes differ in one place: which assessment's type labels a day when
several assessments are due on the same date. See owners_by_date().
"""

import json
import math
import os
import sys

import numpy as np
import pandas as pd

RAW = os.path.join("data", "raw")
DERIVED = os.path.join("data", "derived")

# --- modelling constants (see ASSUMPTIONS.md) ------------------------------
HOURS_PER_WEEK = 17.0      # midpoint of the OU's published 16-18 h/week for 60 credits
INDUCTION_DAYS = 14        # the first fortnight is induction, not assessment work
WINDOW_DAYS = {"TMA": 14, "CMA": 14, "Exam": 35}   # exam activity starts earlier
SHAPE_WEEKS = 5            # the spread is measured over the five weeks before a deadline
SHAPE_WINDOW = 35
CHUNK_ROWS = 2_000_000     # studentVle.csv is 10.7M rows; read it in pieces

# Which assessment owns a day when several are due on the same date. "longest"
# is the corrected rule and the default; "first" is what the shipped code did,
# and the numbers in the report were built with it (see --shipped-labels).
SHARED_DATE_OWNER = "longest"


def read_raw(name, **kw):
    path = os.path.join(RAW, name)
    if not os.path.exists(path):
        sys.exit("missing %s\nRun download_data.py first (it needs about 500 MB of disk)." % path)
    return pd.read_csv(path, **kw)


# ---------------------------------------------------------------------------
# raw tables
# ---------------------------------------------------------------------------
def load_courses():
    courses = read_raw("courses.csv").rename(columns={"module_presentation_length": "length_days"})
    courses["weeks"] = [int(round(d / 7.0)) for d in courses["length_days"]]
    courses["module_hours"] = HOURS_PER_WEEK * courses["length_days"] / 7.0
    return courses


def load_assessments(courses):
    """Assessments with a usable due date.

    Eleven exams carry '?' instead of a date. They are placed at the end of the
    presentation, which is where the Open University holds them.
    """
    ass = read_raw("assessments.csv")
    length = courses.set_index(["code_module", "code_presentation"])["length_days"]
    ass["exam_date_imputed"] = ass["date"].astype(str).str.strip() == "?"
    ass["due_date"] = [
        int(length[(m, p)]) if imp else int(float(d))
        for m, p, d, imp in zip(ass["code_module"], ass["code_presentation"], ass["date"], ass["exam_date_imputed"])
    ]
    ass["week"] = [int(math.ceil(d / 7.0)) for d in ass["due_date"]]
    return ass.sort_values(["code_module", "code_presentation", "due_date", "id_assessment"]).reset_index(drop=True)


def clicks_by_day():
    """VLE clicks per module-presentation per day: 10.7M rows -> about 6k."""
    path = os.path.join(DERIVED, "activity_by_day.csv")
    if os.path.exists(path):
        return pd.read_csv(path)
    acc = {}
    cols = ["code_module", "code_presentation", "date", "sum_click"]
    for chunk in read_raw("studentVle.csv", usecols=cols, chunksize=CHUNK_ROWS):
        g = chunk.groupby(cols[:3], as_index=False)["sum_click"].sum()
        for mod, pres, date, clicks in g.itertuples(index=False):
            key = (mod, pres, int(date))
            acc[key] = acc.get(key, 0) + int(clicks)
    day = pd.DataFrame([(k[0], k[1], k[2], v) for k, v in acc.items()],
                       columns=["code_module", "code_presentation", "date", "clicks"])
    os.makedirs(DERIVED, exist_ok=True)
    day.to_csv(path, index=False)
    return day


# ---------------------------------------------------------------------------
# attribute every day to the deadline it is working towards
# ---------------------------------------------------------------------------
def owners_by_date(sub, owner):
    """One row per due date: the assessment whose type labels that date's days.

    Several assessments can be due on the same date. They share one work window
    (split by grade weight, see build_assessments) and a day can carry only one
    label in the shape table, so one of them has to be chosen:

      "longest"  the assessment with the longest work window wins the date, so an
                 exam owns the 35 days before it instead of a computer-marked
                 assignment that happens to be due the same day. Exam preparation
                 starts earlier than coursework preparation, so the long window is
                 the right label. This is the corrected rule and the default.
      "first"    the first row for that date, which is the lowest id_assessment.
                 This is what the shipped code did, and the numbers in the report
                 were built with it; --shipped-labels reproduces them.

    A date that carries one assessment is labelled the same way under both rules.
    """
    keys = ["code_module", "code_presentation", "due_date"]
    if owner == "longest":
        windows = [WINDOW_DAYS[t] for t in sub["assessment_type"]]
        order = sub.assign(_window=windows).sort_values(
            keys + ["_window", "id_assessment"],
            ascending=[True, True, True, False, True])
    elif owner == "first":
        order = sub
    else:
        sys.exit("unknown shared-date rule %r: use 'longest' or 'first'" % owner)
    return order.drop_duplicates(keys, keep="first")


def shared_date_summary(ass, owner):
    """One line: how many due dates are shared, and which labels move."""
    n_dates = ass.groupby(["code_module", "code_presentation", "due_date"]).ngroups
    n_shared = int((ass.groupby(["code_module", "code_presentation", "due_date"])
                       .size() > 1).sum())
    keys = ["code_module", "code_presentation", "due_date"]
    first = owners_by_date(ass, "first").set_index(keys)["assessment_type"]
    chosen = owners_by_date(ass, owner).set_index(keys)["assessment_type"]
    moves = {}
    for a, b in zip(first[first != chosen], chosen[first != chosen]):
        moves["%s -> %s" % (a, b)] = moves.get("%s -> %s" % (a, b), 0) + 1
    text = "%d of %d due dates carry more than one assessment" % (n_shared, n_dates)
    if moves:
        text += "; " + ", ".join("%d %s" % (v, k) for k, v in sorted(moves.items()))
    return text


def attribute_days(day, ass, owner=SHARED_DATE_OWNER):
    """Give each active day the next deadline in its module-presentation.

    A day therefore belongs to exactly one deadline: the next one due. Days
    after the last deadline belong to none. This is what stops two overlapping
    windows from counting the same activity twice. `owner` decides which type
    labels the day when that next deadline shares its date with another
    assessment; see owners_by_date().
    """
    rows = []
    day = day[day["date"] >= 0]          # the term starts at day 0; earlier clicks are setup
    for (mod, pres), dd in day.groupby(["code_module", "code_presentation"]):
        sub = ass[(ass["code_module"] == mod) & (ass["code_presentation"] == pres)]
        owners = owners_by_date(sub, owner)
        ends = owners["due_date"].values
        types = owners["assessment_type"].values
        for date, clicks in zip(dd["date"].values, dd["clicks"].values):
            k = int(np.searchsorted(ends, date, side="left"))
            if k >= len(ends):
                continue
            rows.append((mod, pres, int(date), int(clicks), int(date) - int(ends[k]), types[k],
                         "%s|%s|%d" % (mod, pres, ends[k])))
    return pd.DataFrame(rows, columns=["module", "presentation", "date", "clicks", "days_before",
                                       "type", "due_key"])


def build_type_shapes(days):
    """Share of the pre-deadline activity landing in each of the five weeks.

    Week 1 is the seven days before the deadline, week 5 the four weeks before
    that. The deadline day itself is counted in the denominator but not shown,
    so each row sums to slightly under 100% (the activity that lands on the day).
    """
    sub = days[(days["days_before"] >= -SHAPE_WINDOW + 1) & (days["days_before"] <= 0)]
    sub = sub.assign(bucket=[((-d) - 1) // 7 + 1 for d in sub["days_before"]])
    out = []
    for atype, grp in sub.groupby("type"):
        total = grp["clicks"].sum()
        row = {"type": atype}
        for k in range(1, SHAPE_WEEKS + 1):
            row["week_%d" % k] = round(float(grp.loc[grp["bucket"] == k, "clicks"].sum() / total), 4)
        out.append(row)
    return pd.DataFrame(out).sort_values("type").reset_index(drop=True)


def build_concentration(days):
    """How much of the pre-deadline activity falls in the final 14 and final 7 days."""
    sub = days[(days["days_before"] >= -SHAPE_WINDOW + 1) & (days["days_before"] <= 0)]
    total = float(sub["clicks"].sum())
    return [
        dict(metric="share_of_pre_deadline_work_in_final_14_days",
             value=round(float(sub[sub["days_before"] >= -13]["clicks"].sum()) / total, 4)),
        dict(metric="share_of_pre_deadline_work_in_final_7_days",
             value=round(float(sub[sub["days_before"] >= -6]["clicks"].sum()) / total, 4)),
    ]


# ---------------------------------------------------------------------------
# hours per deadline
# ---------------------------------------------------------------------------
def build_assessments(ass, courses, days, activity):
    """Turn each deadline's window activity into hours of study.

    The window is the 14 days before coursework and 35 before an exam, measured
    back from the deadline but never reaching past the previous deadline, and
    the induction fortnight is left out. Where several assessments share a due
    date they share one window, split by grade weight, because the log cannot
    say which of them a click belongs to.

    hours = module study hours * this deadline's window clicks / all module clicks
    """
    total = activity[activity["date"] >= 0].groupby(["code_module", "code_presentation"])["clicks"].sum()
    module_hours = courses.set_index(["code_module", "code_presentation"])["module_hours"]
    work = days[(days["days_before"] <= 0) & (days["date"] >= INDUCTION_DAYS)]

    rows = []
    for r in ass.itertuples(index=False):
        key = "%s|%s|%d" % (r.code_module, r.code_presentation, r.due_date)
        window = WINDOW_DAYS[r.assessment_type]
        clicks = int(work[(work["due_key"] == key) & (work["days_before"] >= -window + 1)]["clicks"].sum())
        rows.append(dict(id_assessment=int(r.id_assessment), module=r.code_module,
                         presentation=r.code_presentation, type=r.assessment_type,
                         week=int(r.week), due_date=int(r.due_date), weight=float(r.weight),
                         window_days=window, window_clicks=clicks,
                         exam_date_imputed=bool(r.exam_date_imputed)))
    df = pd.DataFrame(rows)

    wsum = df.groupby(["module", "presentation", "due_date"])["weight"].transform("sum")
    n_on_date = df.groupby(["module", "presentation", "due_date"])["type"].transform("count")
    share = np.where(wsum > 0, df["weight"] / wsum.replace(0, np.nan), 1.0 / n_on_date)
    share = np.where(wsum > 0, df["weight"] / wsum.where(wsum > 0, 1), share)
    mh = [module_hours[(m, p)] for m, p in zip(df["module"], df["presentation"])]
    tot = [total[(m, p)] for m, p in zip(df["module"], df["presentation"])]
    df["hours"] = np.round(np.array(mh) * df["window_clicks"] * share / np.array(tot), 2)
    df["share_of_date"] = np.round(share, 4)
    return df.sort_values(["module", "presentation", "due_date", "type"]).reset_index(drop=True)


def build_modules(assess, courses, registrations, students):
    rows = []
    for r in courses.itertuples(index=False):
        sub = assess[(assess["module"] == r.code_module) & (assess["presentation"] == r.code_presentation)]
        people = students[(students["code_module"] == r.code_module)
                          & (students["code_presentation"] == r.code_presentation)]
        rows.append(dict(module=r.code_module, presentation=r.code_presentation,
                         length_days=int(r.length_days), weeks=int(r.weeks),
                         module_hours=round(r.module_hours, 1),
                         assessment_hours=round(float(sub["hours"].sum()), 1),
                         background_hours=round(max(r.module_hours - float(sub["hours"].sum()), 0.0), 1),
                         students=int(len(registrations[(registrations["code_module"] == r.code_module)
                                                         & (registrations["code_presentation"] == r.code_presentation)])),
                         distinct_students=int(people["id_student"].nunique())))
    return pd.DataFrame(rows)


def build_demand(modules, assess, shapes):
    """Weekly demand per module-presentation, in hours.

    Background study is spread evenly across the term. Each deadline adds its
    hours to the five weeks before it, in the shape measured for its type.
    """
    phi = {r["type"]: [r["week_1"], r["week_2"], r["week_3"], r["week_4"], r["week_5"]]
           for _, r in shapes.iterrows()}
    demand = {}
    for r in modules.itertuples(index=False):
        weeks = int(r.weeks)
        arr = np.full(weeks, float(r.background_hours) / weeks)
        sub = assess[(assess["module"] == r.module) & (assess["presentation"] == r.presentation)]
        # two assessments of one type in one week are a single deadline for the student
        sub = sub.groupby(["type", "week"], as_index=False)["hours"].sum()
        for a in sub.itertuples(index=False):
            for k, share in enumerate(phi[a.type]):
                w = int(a.week) - k
                if 1 <= w <= weeks:
                    arr[w - 1] += float(a.hours) * share
        demand[(r.module, r.presentation)] = arr
    return demand


def build_cohort_pressure(modules, demand):
    """Student-weighted pressure per week for each cohort.

    A module that has finished contributes nothing to later weeks but keeps its
    weight in the denominator, so a short module does not inflate a long term.
    """
    rows = []
    for pres in sorted(modules["presentation"].unique()):
        sub = modules[modules["presentation"] == pres]
        weeks = int(sub["weeks"].max())
        total_students = float(sub["students"].sum())
        for week in range(1, weeks + 1):
            num = 0.0
            for r in sub.itertuples(index=False):
                arr = demand[(r.module, r.presentation)]
                if week <= len(arr):
                    num += r.students * arr[week - 1]
            rows.append(dict(presentation=pres, week=week,
                             demand_hours=round(num / total_students, 3),
                             pressure=round(num / total_students / HOURS_PER_WEEK, 4)))
    return pd.DataFrame(rows)


def build_student_weeks(assess):
    """Mean clicks and active days per active student-week, with and without a deadline."""
    cols = ["code_module", "code_presentation", "id_student", "date", "sum_click"]
    parts = []
    for chunk in read_raw("studentVle.csv", usecols=cols, chunksize=CHUNK_ROWS):
        g = chunk.groupby(cols, as_index=False)["sum_click"].sum()
        parts.append(g[g["date"] >= 0])
    day = pd.concat(parts, ignore_index=True)
    del parts
    day = day.groupby(cols, as_index=False)["sum_click"].sum()
    day["week"] = [(int(d) // 7) for d in day["date"]]
    sw = (day.groupby(["code_module", "code_presentation", "id_student", "week"], as_index=False)
             .agg(clicks=("sum_click", "sum"), active_days=("date", "nunique")))
    weeks = assess.assign(dl=1)[["module", "presentation", "week", "dl"]].drop_duplicates()
    weeks["week"] = weeks["week"] - 1          # 0-based, to match date // 7
    sw = sw.merge(weeks, left_on=["code_module", "code_presentation", "week"],
                  right_on=["module", "presentation", "week"], how="left")
    sw["dl"] = sw["dl"].fillna(0).astype(int)
    return sw


def parse_args(argv):
    """--shipped-labels reproduces the numbers the report was built with."""
    owner = SHARED_DATE_OWNER
    for arg in argv:
        if arg == "--shipped-labels":
            owner = "first"
        elif arg in ("-h", "--help"):
            print(__doc__)
            sys.exit(0)
        else:
            sys.exit("unknown argument %r\nUsage: python build_tables.py [--shipped-labels]" % arg)
    return owner


def main():
    owner = parse_args(sys.argv[1:])
    if owner == "first":
        print("--shipped-labels: a shared due date is labelled the way the shipped code")
        print("labelled it, so the numbers below are the report's, not the corrected ones.\n")
    os.makedirs(DERIVED, exist_ok=True)
    print("reading raw data from", RAW)
    courses = load_courses()
    ass = load_assessments(courses)
    registrations = read_raw("studentRegistration.csv")
    students = read_raw("studentInfo.csv")

    print("aggregating the VLE log by day ...")
    day = clicks_by_day()
    print("attributing days to the deadline they work towards ...")
    print("  shared due dates: %s" % shared_date_summary(ass, owner))
    days = attribute_days(day, ass, owner)

    shapes = build_type_shapes(days)
    concentration = build_concentration(days)
    comparison = None
    if owner == "longest":
        shipped = build_type_shapes(attribute_days(day, ass, "first"))
        comparison = shapes.merge(shipped, on="type", suffixes=("_corrected", "_shipped"))
    assess = build_assessments(ass, courses, days, day)
    modules = build_modules(assess, courses, registrations, students)
    demand = build_demand(modules, assess, shapes)
    cohort = build_cohort_pressure(modules, demand)

    print("building student-week activity (slowest step) ...")
    sw = build_student_weeks(assess)
    dl, nodl = sw[sw["dl"] == 1], sw[sw["dl"] == 0]
    summary = pd.DataFrame([
        dict(metric="mean_clicks_deadline_week", value=round(float(dl["clicks"].mean()), 1)),
        dict(metric="mean_clicks_other_week", value=round(float(nodl["clicks"].mean()), 1)),
        dict(metric="pct_more_clicks_in_deadline_weeks",
             value=round(100 * (dl["clicks"].mean() / nodl["clicks"].mean() - 1), 1)),
        dict(metric="mean_active_days_deadline_week", value=round(float(dl["active_days"].mean()), 2)),
        dict(metric="mean_active_days_other_week", value=round(float(nodl["active_days"].mean()), 2)),
        dict(metric="pct_more_active_days_in_deadline_weeks",
             value=round(100 * (dl["active_days"].mean() / nodl["active_days"].mean() - 1), 1)),
    ])

    for name, df in [("module_presentations", modules), ("assessments_derived", assess),
                     ("type_shapes", shapes), ("cohort_pressure", cohort),
                     ("concentration", pd.DataFrame(concentration)),
                     ("activity_summary", summary)]:
        df.to_csv(os.path.join(DERIVED, name + ".csv"), index=False)

    if comparison is not None:
        comparison.to_csv(os.path.join(DERIVED, "type_shapes_comparison.csv"), index=False)

    metrics = {
        "n_students": int(students["id_student"].nunique()),
        "n_registrations": int(len(registrations)),
        "n_modules": int(students["code_module"].nunique()),
        "n_presentations": int(len(courses)),
        "n_assessments": int(len(ass)),
        "n_vle_rows": int(sum(1 for _ in open(os.path.join(RAW, "studentVle.csv"))) - 1),
        "n_vle_clicks": int(day["clicks"].sum()),
        "n_deadlines_with_hours": int((assess["hours"] > 0).sum()),
        "type_shapes": {r["type"]: [r["week_1"], r["week_2"], r["week_3"], r["week_4"], r["week_5"]]
                        for _, r in shapes.iterrows()},
        "concentration": {r["metric"]: r["value"] for r in concentration},
        "student_weeks": dict(zip(summary["metric"], summary["value"])),
        "shared_date_owner": owner,
    }
    if comparison is not None:
        metrics["type_shapes_shipped_labels"] = {
            r["type"]: [r["week_1_shipped"], r["week_2_shipped"], r["week_3_shipped"],
                        r["week_4_shipped"], r["week_5_shipped"]]
            for _, r in comparison.iterrows()}
    for pres, sub in cohort.groupby("presentation"):
        worst = sub.loc[sub["pressure"].idxmax()]
        metrics["cohort_" + pres] = {
            "weeks": int(sub["week"].max()),
            "registrations": int(modules[modules["presentation"] == pres]["students"].sum()),
            "distinct_students": int(students[students["code_presentation"] == pres]["id_student"].nunique()),
            "mean_pressure": round(float(sub["pressure"].mean()), 4),
            "worst_week": int(worst["week"]),
            "worst_pressure": round(float(worst["pressure"]), 4),
        }
    with open(os.path.join(DERIVED, "metrics.json"), "w") as fh:
        json.dump(metrics, fh, indent=1)

    print("\n%d module-presentations, %d assessments, %s VLE rows"
          % (len(modules), len(ass), format(metrics["n_vle_rows"], ",")))
    print(shapes.to_string(index=False))
    if comparison is not None:
        print("\nfigure 5.1, corrected labels next to the shipped ones:")
        print(comparison.to_string(index=False))
    print(pd.DataFrame(concentration).to_string(index=False))
    print(summary.to_string(index=False))
    print(cohort.groupby("presentation").agg(mean_pressure=("pressure", "mean"),
                                             worst=("pressure", "max")).round(3).to_string())
    for k, v in metrics.items():
        if k.startswith("cohort_"):
            print(k, v)
    print("\nwrote", DERIVED)


if __name__ == "__main__":
    main()
