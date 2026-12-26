# Hell Week Predictor

A deadline load model built on the Open University Learning Analytics Dataset (OULAD).
It estimates how many hours each real assessment demands, spreads that work across the
weeks before its due date, and turns the result into weekly pressure on a student's
study capacity, so you can see which weeks break and where a deadline could move to.

**The question it answers:** if a professor sets this deadline in this week, how heavy
is that week for the students, and which nearby week is lighter?

## Data

OULAD, from the Open University, public and free: **https://archive.ics.uci.edu/dataset/349/open+university+learning+analytics+dataset**
(CC BY 4.0, Kuzilek, Hlosta and Zdrahal, 2017). 32,593 student registrations across
22 module-presentations in four terms (2013B, 2013J, 2014B, 2014J), 206 assessments with
real due dates, and 10,655,280 rows of dated VLE activity.

The data is **not** in this repository. `download_data.py` fetches it (about 47 MB
zipped, 450 MB unpacked) and unpacks it into `data/raw/`, which is gitignored:

```
python download_data.py
```

The small derived tables in `data/derived/` **are** committed, so `fit_hours.py` and
`pressure.py` run without the download. `build_tables.py` and `validate.py` read
`data/raw/`, so they need it.

## Run it

```
pip install -r requirements.txt
python download_data.py      # needed by build_tables.py and validate.py
python build_tables.py       # data/raw -> data/derived (about 20 s, needs ~2 GB RAM)
python fit_hours.py          # hours per assessment type, and the price table
python pressure.py           # weekly pressure per term, and the week search
python validate.py           # pressure against the marks students actually got
```

Python 3.10, numpy and pandas only. `syllabus_extractor.py` is the optional date
parser for course outlines; it needs a folder of plain-text outlines in
`data/syllabi/` plus `data/syllabi_labels.csv`, neither of which is included (the
documents belong to their universities), so it is not part of the run above.

## What the numbers say

Measured on the run above, on the full dataset:

- **Hours by type.** log(hours) on type, module and log(1 + grade weight), fitted on the
  159 assessments whose window drew measurable activity: R-squared 0.482, residual
  standard deviation 0.670 on the log scale. Doubling a grade weight multiplies the
  predicted hours by 1.36. At 20% weight: TMA 38 h, CMA 27 h, exam 23 h.
- **Deadline weeks are busier.** 34% more VLE clicks (80.8 against 60.3) and 16% more
  active days in weeks with a deadline than in weeks without one.
- **Work piles up at the end.** 52% of the activity before a deadline falls in the final
  14 days, 32% in the final seven.
- **Weekly pressure** (100% = the week exactly fills 17 hours of study):

  | term | weeks | students | registrations | mean | worst week |
  |---|---|---|---|---|---|
  | 2013B | 34 | 4,679 | 4,684 | 95% | week 7 at 143% |
  | 2013J | 38 | 8,830 | 8,845 | 96% | week 7 at 137% |
  | 2014B | 34 | 7,333 | 7,804 | 95% | week 3 at 136% |
  | 2014J | 38 | 10,670 | 11,260 | 95% | week 3 at 141% |

- **Moving a deadline works.** A 28% TMA added to module EEE in 2014J, due in week 21,
  takes that week from 136% to 233% of capacity. The cheapest week for the same
  deadline is week 29, at 151%: 82 percentage points lighter.

## The week-label fix, and `--shipped-labels`

When several assessments are due on the same date they share one work window, but the
five-week shape table can label that window only once. The original code labelled it
with whichever assessment came first by id, which let a computer-marked assignment
label the run-up to an exam due the same day. 21 of 146 due dates carry more than one
assessment, and 7 of those moved from CMA to Exam.

`build_tables.py` now labels a shared date with the assessment that has the **longest
work window** (the exam, at 35 days). That is the default, and it is what the committed
`data/derived/` tables contain. The report these numbers come from was built with the
old rule, so:

```
python build_tables.py --shipped-labels
```

reproduces the old labels exactly, and writes `data/derived/type_shapes_comparison.csv`
showing corrected next to shipped. The only figure affected is the five-week shape
table; the hours model, the pressure tables and the validation are unchanged.

## What this does not claim

- Pressure is a **model**, not a stopwatch. Hours come from each module's published
  study time, split by where the activity actually sits. It is a scaling, not a
  measurement of study time.
- 17 hours a week is the midpoint of the OU's published 16 to 18 hours for 60 credits,
  and a student carrying two modules is assumed to have twice the capacity. That is
  generous.
- The validation is **observational and weak**: marks in weeks at or above 130% of
  capacity came out 0.53 points below the student's own average, against 2.04 points
  in weeks under 100%, with a correlation of 0.089. Heavy weeks may simply hold harder
  assessments. This is evidence the measure tracks something real, not that it explains
  marks.
- One university, four terms, seven anonymised modules (AAA to GGG), mostly part-time
  students taking one module. A full-time programme would show collisions more sharply.
- The syllabus parser was scored on nine hand-labelled public course outlines
  (precision 0.88, recall 0.85). That corpus is not in this repository, so the figure
  cannot be reproduced here.

`ASSUMPTIONS.md` lists every assumption behind the code, including the implementation
choices the report does not spell out.

## Files

```
build_tables.py          raw data -> data/derived (hours, shapes, pressure, metrics)
fit_hours.py             the hours regression and its price table
pressure.py              weekly pressure per term, the week search, the worked case
validate.py              pressure against real marks
syllabus_extractor.py    optional: dates out of course outlines, with its scoring
download_data.py         fetches OULAD into data/raw
data/derived/            the small tables the analysis steps read
ASSUMPTIONS.md           every assumption the code makes
```
