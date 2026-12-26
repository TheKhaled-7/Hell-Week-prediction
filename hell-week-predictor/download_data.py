"""Download the Open University Learning Analytics Dataset and unpack it.

Puts the csv files in data/raw/. Nothing else in the project downloads anything.

The archive is about 47 MB and unpacks to about 450 MB, mostly studentVle.csv,
which holds 10,665,280 rows of dated student activity. Allow 500 MB of free disk
and a couple of GB of memory for the next step.

Source: https://archive.ics.uci.edu/dataset/349/open+university+learning+analytics+dataset
Licence: CC-BY 4.0 (Kuzilek, Hlosta and Zdrahal, 2017).

Usage:  python download_data.py
"""

import os
import sys
import urllib.request
import zipfile

URL = ("https://archive.ics.uci.edu/static/public/349/"
       "open+university+learning+analytics+dataset.zip")
RAW = os.path.join("data", "raw")
ARCHIVE = os.path.join("data", "oulad.zip")
EXPECTED = ["assessments.csv", "courses.csv", "studentAssessment.csv", "studentInfo.csv",
            "studentRegistration.csv", "studentVle.csv", "vle.csv"]


def already_there():
    return all(os.path.exists(os.path.join(RAW, name)) for name in EXPECTED)


def download():
    os.makedirs(os.path.dirname(ARCHIVE), exist_ok=True)
    print("downloading about 47 MB from archive.ics.uci.edu ...")
    with urllib.request.urlopen(URL) as response, open(ARCHIVE, "wb") as out:
        total = int(response.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = response.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
            done += len(chunk)
            if total:
                sys.stdout.write("\r  %d%% of %.0f MB" % (100 * done / total, total / 1e6))
                sys.stdout.flush()
    print("\n  saved %s (%.0f MB)" % (ARCHIVE, os.path.getsize(ARCHIVE) / 1e6))


def unpack():
    os.makedirs(RAW, exist_ok=True)
    print("unpacking into %s (about 450 MB) ..." % RAW)
    with zipfile.ZipFile(ARCHIVE) as zf:
        for member in zf.namelist():
            if member.endswith("/"):
                continue
            target = os.path.join(RAW, os.path.basename(member))
            with zf.open(member) as src, open(target, "wb") as dst:
                dst.write(src.read())
    os.remove(ARCHIVE)


def main():
    if already_there():
        print("%s already has the dataset, nothing to do." % RAW)
        return
    download()
    unpack()
    missing = [n for n in EXPECTED if not os.path.exists(os.path.join(RAW, n))]
    if missing:
        sys.exit("unpack finished but these files are missing: %s" % ", ".join(missing))
    print("\nready. %s holds:" % RAW)
    for name in EXPECTED:
        path = os.path.join(RAW, name)
        with open(path, "rb") as fh:
            rows = sum(1 for _ in fh) - 1
        print("  %-26s %10s rows  %6.0f MB" % (name, format(rows, ","), os.path.getsize(path) / 1e6))
    print("\nnext: python build_tables.py")


if __name__ == "__main__":
    main()
