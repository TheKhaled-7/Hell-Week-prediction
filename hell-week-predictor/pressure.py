"""Weekly pressure across a term, and the search for a cheaper week.

Reads the derived tables only (no raw data needed) and prints:

  1. every term: its length, how many students, mean pressure and worst week
  2. the worked example from the report: a 28% tutor-marked assignment added to
     module EEE in 2014J at week 21, and what happens if it moves
  3. the four weeks that would cost the students least

Pressure is a week's study demand divided by the 17 hours a week a student is
expected to give, so 100% means the week exactly fills that time.

Usage:  python pressure.py
"""

import json
import os

import numpy as np
import pandas as pd

DERIVED = os.path.join("data", "derived")
HOURS_PER_WEEK = 17.0
SHAPE_WEEKS = 5


def load():
    modules = pd.read_csv(os.path.join(DERIVED, "module_presentations.csv"))
    assess = pd.read_csv(os.path.join(DERIVED, "assessments_derived.csv"))
    shapes = pd.read_csv(os.path.join(DERIVED, "type_shapes.csv"))
    cohorts = pd.read_csv(os.path.join(DERIVED, "cohort_pressure.csv"))
    with open(os.path.join(DERIVED, "hours_model.json")) as fh:
        model = json.load(fh)
    with open(os.path.join(DERIVED, "metrics.json")) as fh:
        metrics = json.load(fh)
    phi = {r["type"]: [r["week_1"], r["week_2"], r["week_3"], r["week_4"], r["week_5"]]
           for _, r in shapes.iterrows()}
    return modules, assess, cohorts, phi, model, metrics


def module_demand(modules, assess, phi, module, presentation):
    """Hours of study demanded in each week of one module-presentation."""
    row = modules[(modules["module"] == module) & (modules["presentation"] == presentation)].iloc[0]
    weeks = int(row["weeks"])
    demand = np.full(weeks, float(row["background_hours"]) / weeks)
    sub = assess[(assess["module"] == module) & (assess["presentation"] == presentation)]
    for (atype, week), hours in sub.groupby(["type", "week"])["hours"].sum().items():
        for k, share in enumerate(phi[atype]):
            w = int(week) - k
            if 1 <= w <= weeks:
                demand[w - 1] += float(hours) * share
    return demand


def hours_for(model, atype, weight, module):
    """Predicted hours a deadline of this type, weight and module demands."""
    c = model["coef"]
    return float(np.exp(c["const"] + c["type_" + atype] + c["module_" + module]
                        + c["log_weight"] * np.log1p(weight)))


def evaluate(demand, shape, hours, due_week, affected_only=False):
    """Peak pressure if a deadline of this many hours were due in this week.

    affected_only limits the peak to the five weeks the deadline's own work
    lands in, which is the comparison a professor wants when choosing a week:
    "how bad is the week I am creating", not "is some other week worse".
    """
    weeks = len(demand)
    added = np.zeros(weeks)
    for k in range(SHAPE_WEEKS):
        w = due_week - k
        if 1 <= w <= weeks:
            added[w - 1] += hours * shape[k]
    total = demand + added
    if affected_only:
        lo, hi = max(0, due_week - SHAPE_WEEKS), min(weeks, due_week)
        span = total[lo:hi]
        peak = lo + int(np.argmax(span))
    else:
        peak = int(np.argmax(total))
    return dict(peak_week=peak + 1, peak_pressure=float(total[peak] / HOURS_PER_WEEK),
                peak_hours=float(total[peak]), base_hours=float(demand[peak]),
                added_hours=float(added[peak]))


def search_weeks(demand, shape, hours, exclude):
    """Every week ranked by the peak pressure the same deadline would create there."""
    weeks = len(demand)
    rows = []
    for w in range(1, weeks + 1):
        if w == exclude:
            continue
        r = evaluate(demand, shape, hours, w, affected_only=True)
        rows.append((w, r["peak_pressure"]))
    return sorted(rows, key=lambda x: x[1])


def main():
    modules, assess, cohorts, phi, model, metrics = load()

    print("pressure by term (100% = the week exactly fills 17 hours of study)")
    print("  %-7s %6s %10s %13s %6s   %s"
          % ("term", "weeks", "students", "registrations", "mean", "worst week"))
    for pres, sub in cohorts.groupby("presentation"):
        counts = metrics["cohort_" + pres]
        worst = sub.loc[sub["pressure"].idxmax()]
        print("  %-7s %6d %10s %13s %5.0f%%   week %d at %.0f%%"
              % (pres, int(sub["week"].max()),
                 format(counts["distinct_students"], ","),
                 format(counts["registrations"], ","),
                 100 * sub["pressure"].mean(), int(worst["week"]), 100 * worst["pressure"]))
    print("  (students are distinct people in that term; registrations count a person once")
    print("   per module, so they exceed students where someone took two modules)")

    module, presentation, atype, weight, due_week = "EEE", "2014J", "TMA", 28.0, 21
    demand = module_demand(modules, assess, phi, module, presentation)
    hours = hours_for(model, atype, weight, module)
    shape = phi[atype]
    here = evaluate(demand, shape, hours, due_week)

    print("\nthe worked case: a %d%% %s added to %s in %s, due in week %d"
          % (weight, atype, module, presentation, due_week))
    print("  the module's own load in week %d is %.1f hours, or %.0f%% of capacity"
          % (here["peak_week"], here["base_hours"], 100 * here["base_hours"] / HOURS_PER_WEEK))
    print("  the deadline itself demands %.1f hours per student" % hours)
    print("  it adds %.1f hours to that week, taking it to %.1f hours, or %.0f%% of capacity"
          % (here["added_hours"], here["peak_hours"], 100 * here["peak_pressure"]))

    ranked = search_weeks(demand, shape, hours, exclude=due_week)
    print("\n  the cheapest weeks for the same deadline:")
    for i, (w, p) in enumerate(ranked[:4], start=1):
        print("    %d. week %2d  %.0f%%   (%.0f points lighter than week %d)"
              % (i, w, 100 * p, 100 * (here["peak_pressure"] - p), due_week))

    best_week, best_pressure = ranked[0]
    print("\n  moving it to week %d gives a peak of %.0f%%, a saving of %.0f percentage points."
          % (best_week, 100 * best_pressure, 100 * (here["peak_pressure"] - best_pressure)))


if __name__ == "__main__":
    main()
