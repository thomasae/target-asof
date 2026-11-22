# Results

Only numbers produced by running code on real data go here, with the date and
the exact command or script.

## 2026-11-16 CT Open, answer-frequency baseline

Data: CT Open repository at commit of 2026-09-05 (training set in three parts,
Winter 2025, Summer 2025). Counts match their README: 7,292 training trials
with 15,444 questions; 314 trials with 605 questions; 240 trials with 857
questions. No trial overlaps between sets.

Baseline: for each question type, predict how often each answer was correct in
the training set. It knows nothing about the individual trial. This is the
floor any real method has to beat.

| Benchmark | Weighted accuracy | Macro-F1 | Cross-entropy |
|---|---|---|---|
| Winter 2025 | 0.4444 | 0.3420 | 0.6889 |
| Summer 2025 | 0.4444 | 0.3446 | 0.6670 |

(Averages over the three question types, as CT Open reports them.)

Our scorer was checked against CT Open's own `evaluate_multiple_runs` on both
benchmarks: identical to within floating-point rounding.

Command: `target-asof ctopen-baseline --train <part1> --train <part2> --train <part3> --test <benchmark>`

### Something to keep in mind

The answer balance differs between training and test. For "does the treatment
arm beat the comparator" questions:

| Set | Positive | Negative | Share positive |
|---|---|---|---|
| Training | 3,641 | 4,194 | 46% |
| Winter 2025 | 299 | 171 | 64% |
| Summer 2025 | 400 | 262 | 60% |

So the test trials succeed more often than the training trials. A likely
reason is how test trials are selected (results had to become public within a
window, and positive results are announced faster), but that is a guess. Any
model trained on the training set inherits the wrong base rate, which is why
the baseline's weighted accuracy sits at chance. Calibration to the test
period matters as much as trial-specific signal.

## Not yet run

- Anything involving Open Targets data: the audit, trial linking, genetic
  support at trial start, the genetics baseline.
