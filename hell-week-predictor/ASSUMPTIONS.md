# Assumptions and notes

Every assumption the code makes, in the order it makes them. The first group matches
the limitations section of the report; the second is the implementation detail behind
those limitations, written down so nothing is hidden in the code.

## The six the report states

1. **Turning clicks into hours is a scaling, not a stopwatch.** A module's total study
   hours are anchored on the Open University's published figure; the split between
   reading and assessment work is inferred from where the activity sits, not observed.
2. **Weekly capacity is the midpoint of a published range.** The OU publishes 16 to 18
   hours a week for 60 credits; the code uses 17. A student carrying two modules is
   assumed to have twice the capacity, which is generous.
3. **Module codes are anonymised in the dataset.** The tool speaks in AAA to GGG.
   Nothing here is specific to a named course.
4. **Most OULAD students take a single module**, so a collision between two courses
   shows up in the cohort-wide worst week rather than inside one student's own
   timetable. A full-time programme would show it more sharply.
5. **The five-week spread and the type-specific shapes are averages** over 22
   module-presentations. An individual module may differ.
6. **The validation is observational.** Weeks that are heavy may also be weeks with
   harder assessments, which would produce the same drop in marks for another reason.

## The implementation choices behind them

7. **Module study hours** = 17 hours a week times the module's real length in weeks,
   where the length comes from `courses.csv` in days and is rounded to whole weeks.
   For a 268-day presentation that is 650.9 hours.
8. **A deadline's work window** is the 14 days before it for coursework and 35 for an
   exam. The window never reaches past the previous deadline in the same module, so a
   long quiet gap is not charged to the next piece of work.
9. **The first fortnight of a term is induction**, not assessment work, and is excluded
   from the window. It stays in the denominator, so it dilutes hours rather than
   inflating them.
10. **Hours = module study hours x this deadline's window activity / the module's total
    activity.** Summed over a module, the assessments' hours plus the background equal
    the module's study hours.
11. **Assessments that share a due date share one window, split by grade weight**,
    because the log cannot say which of two pieces of work a click belongs to. Where
    every weight on a date is zero, the split is equal.
12. **Two assessments of the same type in the same week are one deadline** for the
    student: hours and weights add up and the parts are counted (this is how a module
    with seven weekly computer-marked assignments is handled).
13. **Exams with no date** in `assessments.csv` (eleven of them) are placed at the end
    of their presentation, which is where the Open University holds them.
14. **Each active day belongs to exactly one deadline**, the next one due. Days after a
    module's last deadline belong to none, and activity before day 0 (setting up an
    account, browsing before term) is excluded. This is what stops two overlapping
    windows counting the same activity twice.
15. **Background study** is the module's study hours minus its assessment hours, spread
    evenly over the term's weeks.
16. **Pressure = that week's demand / 17 hours.** A cohort's pressure for a week is the
    student-weighted mean over the modules in that term, using registration counts. A
    module that has already finished contributes nothing to later weeks but keeps its
    weight in the denominator.
17. **The regression** is `log(hours)` on type, module and `log(1 + grade weight)`,
    fitted on the 159 assessments whose window drew more than 0.2 hours. The design
    carries a dummy for every type and every module plus an intercept, which is one
    column too many, so the coefficients are not separately identified and least
    squares returns the minimum-norm solution. Fitted values, R-squared, the residual
    spread and every prediction are the same under any equivalent solution; the price
    table in `fit_hours.py` is the fitted curve with the module effect at zero, which
    is the version the report quotes.
18. **The extractor is line-scoped.** A date counts only if the line it sits on carries
    a due word ("due", "deadline", "submit", "hand in") or names a numbered assessment
    ("Assignment 3", "PS 2", "Exam 1"). It reads three date forms: month and day, day
    and month, and numeric month/day. Ordinal suffixes ("Oct 21st") are a known miss,
    and so are dates in column tables and lines that wrap mid-list. It is a first pass
    a person checks, which is how the report describes it.
19. **The corpus is nine scored documents out of twelve collected.** Three could not be
    scored and are listed with their reasons in `data/syllabi_sources.csv`. The labels
    are the deadline dates themselves, hand-read from each document, so precision and
    recall are over dates rather than over descriptions.

## Where the code and the report meet

The report's term table gives distinct students, with registrations alongside. The two
counts differ because a student who takes two modules is one student and two
registrations, and every script prints both so the two can be reconciled.

The report says the new deadline in the worked case "adds 16.5 hours". That is
39.54 minus 23.04, and it takes the week to 39.5 hours and 233% of capacity.

## Two sources examined and not used

StudentLife and the American Time Use Survey were checked as possible anchors for study
hours. StudentLife's original host no longer resolves and the surviving copy carries
neither the deadline labels nor enough stress responses to use; the Bureau of Labor
Statistics blocks automated access to the time-use microdata. Neither is used, and no
number in the report depends on them.


