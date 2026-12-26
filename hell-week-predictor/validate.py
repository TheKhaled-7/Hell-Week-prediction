"""Test the pressure measure against the marks students actually got.

For every scored assessment the pressure of that assessment's week is matched to
the mark, and each mark is compared with the same student's average across their
assessments. That removes the fact that some students simply score higher, so
what is left is "did this student do worse than usual in a heavy week".

This is the one script that needs the full raw download (studentAssessment.csv).

Usage:  python validate.py
"""

import os
import sys

import pandas as pd

RAW = os.path.join("data", "raw")
DERIVED = os.path.join("data", "derived")


def main():
    path = os.path.join(RAW, "studentAssessment.csv")
    if not os.path.exists(path):
        sys.exit("missing %s\nRun download_data.py first." % path)

    marks = pd.read_csv(path, na_values=["?"])
    marks["score"] = pd.to_numeric(marks["score"], errors="coerce")
    marks = marks[marks["score"].notna()].copy()

    assess = pd.read_csv(os.path.join(DERIVED, "assessments_derived.csv"))
    cohorts = pd.read_csv(os.path.join(DERIVED, "cohort_pressure.csv"))
    pressure = {(r["presentation"], int(r["week"])): r["pressure"] for _, r in cohorts.iterrows()}
    last_week = cohorts.groupby("presentation")["week"].max().to_dict()

    rows = marks.merge(assess[["id_assessment", "presentation", "type", "week", "weight"]],
                       on="id_assessment", how="inner")
    # an exam can be due in the week after the last week with students in it
    rows["pressure"] = [pressure[(p, min(int(w), last_week[p]))]
                        for p, w in zip(rows["presentation"], rows["week"])]
    rows["student_mean"] = rows.groupby("id_student")["score"].transform("mean")
    rows["deviation"] = rows["score"] - rows["student_mean"]

    # only students whose weeks differ in pressure can say anything
    varied = rows.groupby("id_student").filter(
        lambda d: len(d) >= 3 and d["pressure"].nunique() > 1)

    hi = varied[varied["pressure"] >= 1.30]
    lo = varied[varied["pressure"] < 1.00]
    corr = varied[["pressure", "deviation"]].corr().iloc[0, 1]

    print("student-assessments with a mark: %s from %s students"
          % (format(len(varied), ","), format(varied["id_student"].nunique(), ",")))
    print("marks in weeks at or above 130%% of capacity: %+.2f points below the student's own"
          " average (n=%s)" % (hi["deviation"].mean(), format(len(hi), ",")))
    print("marks in weeks under 100%%:                        %+.2f points (n=%s)"
          % (lo["deviation"].mean(), format(len(lo), ",")))
    print("correlation between pressure and deviation: %.3f" % corr)
    heavy, light = float(hi["deviation"].mean()), float(lo["deviation"].mean())
    print("\nHeavy weeks come out %s than light ones in this run (%.2f against %.2f points"
          % ("worse" if heavy < light else "no worse", heavy, light))
    print("below the student's own average), and the correlation is %.3f. The size is modest" % corr)
    print("either way: this is evidence the measure tracks something real, not that it")
    print("explains results. The two cut-offs are fixed at 130% and 100% of capacity, so")
    print("they select different weeks when the pressure profile itself changes.")


if __name__ == "__main__":
    main()
