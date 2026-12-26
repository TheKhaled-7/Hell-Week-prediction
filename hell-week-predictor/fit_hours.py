"""Fit the hours model and price a deadline that does not exist yet.

Reads data/derived/assessments_derived.csv (no raw data needed) and fits

    log(hours) = const + type + module + b * log(1 + grade weight)

on the 159 assessments whose window drew measurable activity. It then prints
the price table the report quotes: the predicted hours of a TMA, a CMA and an
exam at 5%, 20% and 50% of the grade.

Note on the design: it carries a dummy for every type and every module plus an
intercept, which is one column too many, so the coefficients are not separately
identified. Least squares returns the minimum-norm solution, which is what the
companion tool reports. Fitted values, R-squared and every prediction below are
the same under any equivalent solution; only the split between the intercept and
the dummies moves.

Usage:  python fit_hours.py
"""

import json
import os

import numpy as np
import pandas as pd

DERIVED = os.path.join("data", "derived")
MIN_HOURS = 0.2      # below this the window drew no measurable activity
TYPES = ["TMA", "CMA", "Exam"]


def design(df):
    """Intercept, one dummy per type, one per module, and log(1 + weight)."""
    cols = [np.ones(len(df))]
    names = ["const"]
    for t in TYPES:
        cols.append((df["type"] == t).astype(float).values)
        names.append("type_" + t)
    for m in sorted(df["module"].unique()):
        cols.append((df["module"] == m).astype(float).values)
        names.append("module_" + m)
    cols.append(np.log1p(df["weight"].values))
    names.append("log_weight")
    return np.column_stack(cols), names


def fit():
    df = pd.read_csv(os.path.join(DERIVED, "assessments_derived.csv"))
    d = df[df["hours"] > MIN_HOURS].copy()
    X, names = design(d)
    y = np.log(d["hours"].values)
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    pred = X @ beta

    r2 = float(1 - ((y - pred) ** 2).sum() / ((y - y.mean()) ** 2).sum())
    resid_sd = float((y - pred).std())          # population sd, as the report quotes it
    coef = dict(zip(names, [float(b) for b in beta]))

    price = {}
    for t in TYPES:
        price[t] = {}
        for w in (5, 20, 50):
            # module effect left at zero: the baseline the report's table uses
            logh = coef["const"] + coef["type_" + t] + coef["log_weight"] * np.log1p(w)
            price[t][w] = float(np.exp(logh))
    return dict(coef=coef, r2=r2, resid_sd=resid_sd, n=int(len(d)), price=price)


def main():
    model = fit()
    print("fit on %d assessments with measurable activity (of 206)" % model["n"])
    print("R-squared %.3f on the log scale, residual standard deviation %.3f"
          % (model["r2"], model["resid_sd"]))
    print("\ncoefficients (log hours):")
    for k, v in model["coef"].items():
        print("  %-12s %+.4f" % (k, v))
    print("\ngrade weight enters with %.2f on log(1 + weight), so doubling the weight"
          % model["coef"]["log_weight"])
    print("multiplies the predicted hours by %.2f." % (2 ** model["coef"]["log_weight"]))

    print("\npredicted hours at zero module effect (the report's table):")
    print("  %-6s %8s %8s %8s   %s" % ("type", "at 5%", "at 20%", "at 50%", "rounded"))
    for t in TYPES:
        p = model["price"][t]
        print("  %-6s %8.1f %8.1f %8.1f   %d, %d, %d h"
              % (t, p[5], p[20], p[50], round(p[5]), round(p[20]), round(p[50])))

    with open(os.path.join(DERIVED, "hours_model.json"), "w") as fh:
        json.dump(model, fh, indent=1)
    print("\nwrote", os.path.join(DERIVED, "hours_model.json"))


if __name__ == "__main__":
    main()
