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

## 2026-11-22 Base rates from the previous round

Same answer-frequency baseline on Summer 2025, but with the frequencies taken
from Winter 2025 (the round before) instead of the training set.

| Frequencies from | Weighted accuracy | Macro-F1 | Cross-entropy |
|---|---|---|---|
| Training set | 0.4444 | 0.3446 | 0.6670 |
| Winter 2025 | 0.4444 | 0.3756 | 0.5264 |

Still no trial-specific information, yet cross-entropy drops by a fifth.
Weighted accuracy cannot move for a predictor that gives every question the
same answer. Conclusion: take base rates from the most recent completed
round, not from the training set.

Command: `target-asof ctopen-baseline --train Winter_2025.pickle --test Summer_2025.pickle`

## 2026-11-22 Why training and test differ in success rate

Who built what: CT Open's authors built the training and test sets. Neither
we nor Open Targets did. We only read them.

From the CT Open paper (first part read, appendices not seen):
- Training trials are trials "with officially reported results", so registry
  postings. Test answers come from any document published in the window:
  journal articles, press releases, financial statements and so on.
- Only 8.8% of training trials started in 2020 or later, against about 89%
  of test trials.

From the data, "treatment beats comparator" questions, share positive by the
trial id's prefix (ids are issued in order of registration, so the prefix is a
rough age):

| Id prefix | Training | Winter 2025 | Summer 2025 |
|---|---|---|---|
| NCT03 | 44% (1,143) | 48% (31) | 36% (39) |
| NCT04 | 42% (465) | 53% (118) | 27% (142) |
| NCT05 and later | 55% (192) | 69% (310) | 74% (461) |

(Number of questions in brackets. Training is 44 to 51% for older prefixes.)

Reading: inside the test sets, recently registered trials, which are the ones
that reported quickly, are positive about 70% of the time, and older trials
that only now report are positive far less often. Training shows no such
pattern. This supports the idea that fast reporting goes with success, and it
means the age of a trial is a usable feature without any extra download.

Cautions: questions from the same trial are not independent (Summer NCT04 is
142 questions from 31 trials), no significance test was done, and the id
prefix reflects registration, not completion.

Script: `scripts/first_findings.py`.

## 2026-11-22 Genetic support at trial start

First run on real Open Targets data (release 26.09), on Thomas's Mac. Store
contents: 11,277,982 yearly genetic evidence rows covering 1,152,812
target-disease pairs; 904,364 trial links covering 114,010 trials.

Support means: at least one of the trial's drug targets had genetic
association evidence for one of the trial's diseases, on the reconstructed
record, in the last full year before the trial started.

Coverage ("not linked": no Open Targets record, or no drug with a known target):

| Set | Trials | With support | Linked, no support | Not linked |
|---|---|---|---|---|
| Training | 7,292 | 499 (7%) | 4,563 (63%) | 2,230 (31%) |
| Winter 2025 | 314 | 29 (9%) | 147 (47%) | 138 (44%) |
| Summer 2025 | 240 | 24 (10%) | 105 (44%) | 111 (46%) |

Success per trial (at least half of its "treatment beats comparator"
questions positive):

| Set | With support | Linked, no support | Odds ratio (95% CI) |
|---|---|---|---|
| Training | 148 of 221 (67%) | 1,008 of 1,978 (51%) | 1.95 (1.45 to 2.62) |
| Winter 2025 | 23 of 27 (85%) | 80 of 131 (61%) | 3.67 (1.20 to 11.22) |
| Summer 2025 | 11 of 16 (69%) | 53 of 90 (59%) | 1.54 (0.49 to 4.79) |

Baselines on Winter 2025 (`target-asof ctopen-baseline ... --genetics`):

| Baseline | Weighted accuracy | Macro-F1 | Cross-entropy |
|---|---|---|---|
| Answer frequencies only | 0.4444 | 0.3420 | 0.6889 |
| Split by support group | 0.4959 | 0.3848 | 0.6922 |

Reading: same direction in all three sets, solid only in training. Go, with
a limit: genetics covers under a tenth of trials, so it can be one feature of
a forecaster, not the whole of it. Part of the baseline's gain comes from the
"not linked" group behaving differently, not from genetics.

Not shown by this: causation (no adjustment for phase, disease area, or
drugs already approved), robustness to exact disease matching, or agreement
between the reconstructed history and archived releases.

Reproduce: `python scripts/first_findings.py --ctopen ../CT_Open/datasets`

A readable write-up of all findings so far is in the Claude document
"CT Open and genetic evidence: first findings".

## 2026-11-22 Hindsight: evidence at trial start versus today

Same store (Open Targets 26.09). "Today" means the latest year on the 26.09
record; "at start" means the last full year before the trial started.

| Set | Linked trials | Support at start | Support today |
|---|---|---|---|
| Training | 5,062 | 499 | 1,697 |
| Winter 2025 | 176 | 29 | 43 |
| Summer 2025 | 129 | 24 | 38 |

Trial success (at least half of "treatment beats comparator" questions
positive), supported versus linked without support:

| Set | Odds ratio, support at start | Odds ratio, support today |
|---|---|---|
| Training | 1.95 (1.45 to 2.62) | 1.33 (1.12 to 1.59) |
| Winter 2025 | 3.67 (1.20 to 11.22) | 2.53 (1.07 to 5.98) |
| Summer 2025 | 1.54 (0.49 to 4.79) | 1.25 (0.51 to 3.06) |

In training, the 519 trials whose support appeared only after they started
succeeded 53% of the time, against 50% for trials never supported.

Reading: we expected hindsight to inflate the result. On this data it does
the opposite. Using today's evidence triples the number of "supported"
trials and weakens the association, because evidence that arrived after the
start barely separates success from failure. Evidence known at the start is
the more informative feature, as well as the only legitimate one.

Caution: "at start" is itself read from Open Targets' reconstructed yearly
timeseries. If that timeseries back-fills evidence into earlier years, some
hindsight is already inside the at-start numbers. The audit against archived
releases (M3) is what would show this.

## 2026-11-22 Combined model: support, trial age, base rate

Model (`src/target_asof/model.py`): one multinomial logistic regression per
question type, L2 penalty 1.0. Features: support at start (yes / no / not
linked) and trial id range (NCT03 or earlier / NCT04 / NCT05+). Optionally
shifted to another set's answer frequencies (standard prior-shift
correction). Winter 2025 has no earlier round in CT Open's data, so "previous
round" variants exist only for Summer 2025.

Overall scores (average over the three question types, as CT Open reports),
and cross-entropy for the "treatment beats comparator" type alone:

| Test | Variant | Weighted accuracy | Macro-F1 | Cross-entropy | CE, superiority |
|---|---|---|---|---|---|
| Winter | Answer frequencies, training | 0.4444 | 0.3420 | 0.6889 | 0.7149 |
| Winter | Model on training, support | 0.4959 | 0.3848 | 0.6921 | 0.6927 |
| Winter | Model on training, support + age | 0.4700 | 0.3821 | 0.7100 | 0.6593 |
| Winter | Same, today's evidence (leaks) | 0.4854 | 0.3915 | 0.7139 | 0.6671 |
| Summer | Answer frequencies, training | 0.4444 | 0.3446 | 0.6670 | 0.7104 |
| Summer | Model on training, support + age | 0.4553 | 0.4220 | 0.6663 | 0.6388 |
| Summer | Answer frequencies, Winter | 0.4444 | 0.3756 | 0.5264 | 0.6734 |
| Summer | Model on training, support + age, shifted to Winter | 0.4444 | 0.3756 | 0.5103 | 0.6351 |
| Summer | Model fitted on Winter, support + age | 0.4843 | 0.4547 | 0.4965 | 0.6179 |

Bootstrap over trials (2,000 resamples), Summer 2025, change in overall
cross-entropy against "answer frequencies, Winter":

| Variant | Change (95% interval) |
|---|---|
| Model on training, shifted to Winter | -0.016 (-0.037 to +0.007) |
| Model fitted on Winter | -0.029 (-0.077 to +0.019) |

Reading:
- Base rate first. Taking frequencies from the previous round is still the
  biggest single gain. Without it, the trial features improve the
  superiority questions but the other two question types get worse, because
  their base rates also moved between training and test.
- On top of the right base rate, support and trial age lower cross-entropy
  further on Summer 2025, in every variant. Neither gain is clear of zero
  with about 240 trials, so this is a consistent direction, not a result.
- Fitting on the previous round worked best. In training, recent trials are
  not more successful; in the test rounds they are. That pattern only exists
  in the test-style selection, so it has to be learned from test-style data.
- Today's evidence (leaking) adds nothing over evidence at start.
- Weighted accuracy stays at 0.4444 whenever every question gets the same
  top answer, which the prior shift tends to produce. Scoring well on that
  metric needs a decision rule other than "pick the most likely answer".

Caveats: one live-style comparison (Winter to Summer) only. Whether the
previous round's answers are public before the next deadline has not been
checked. No adjustment for phase, disease area or approved drugs yet.

Reproduce: `python scripts/combined_model.py --ctopen ../CT_Open/datasets`
(support per trial is cached in `data/derived/support_26.09.csv`).

## 2026-11-22 Validation split inside the training set

Thomas's suggestion: hold out part of the training set for modelling
choices, so the live rounds are used only for the final check. Split by
time, not at random: the most recently registered fifth of training trials
(1,458 trials, ids from NCT03279081) is held out, the other 5,834 are used
for fitting. Whole trials stay on one side.

| Set | Share positive (superiority) | Trials with support at start |
|---|---|---|
| Early training (fit) | 47% | 5% |
| Held-out training | 44% | 13% |
| Winter 2025 | 64% | 9% |
| Summer 2025 | 60% | 10% |

Trial-level odds ratio for support: 1.99 (1.37 to 2.89) early, 1.90 (1.15
to 3.14) held out. The genetics signal holds up on later trials.

Cross-entropy, model fitted on early training, scored on held-out training:

| Features | CE overall | CE superiority | AUC superiority |
|---|---|---|---|
| Answer frequencies | 0.7116 | 0.6881 | 0.500 |
| Support | 0.7036 | 0.6904 | 0.508 |
| Support + age | 0.7036 | 0.6904 | 0.508 |

The penalty (0.1 to 100) makes almost no difference.

What this showed:
- Support helps overall on held-out trials, mainly on the endpoint and
  three-way questions. On superiority questions it does not help at
  question level, although trials do succeed more often with support. The
  reason: a few supported trials contribute many failed questions (held
  out, 54% of supported questions positive, but 62% averaged per trial).
  The model weights questions, not trials. Next thing to try: weight each
  trial equally when fitting.
- Trial age cannot be tested this way. Every held-out trial is newer than
  every fitted trial, so the fit never sees the NCT04 and NCT05 ranges.
- The held-out part has training's base rate (44%), not the live rounds'
  (60 to 64%). So this split checks trial-specific signal, not calibration.
  Calibration still has to come from a live round.

Use from now on: choose features and settings on the held-out training
part (and Winter 2025 where age or base rate matters), and report Summer
2025 once per finished model.

Reproduce: `python scripts/validation_split.py --ctopen ../CT_Open/datasets`

## 2026-11-22 Trial weighting and a decision rule

Script: `python scripts/trial_weighting.py --ctopen ../CT_Open/datasets`.
Summer 2025 was not scored (the script only does so with `--final`).

Questions per trial, training: median 1, mean 2.1, maximum 28. The top 10% of
trials hold 33% of the questions.

Weighting. Fit on early training, scored on held-out training:

| Features | Fit counts each | CE per question | CE per trial | CE per question, superiority | AUC superiority |
|---|---|---|---|---|---|
| Answer frequencies | question | 0.7116 | 0.7109 | 0.6881 | 0.500 |
| Answer frequencies | trial | 0.7098 | 0.7093 | 0.6868 | 0.500 |
| Support | question | 0.7036 | 0.7031 | 0.6904 | 0.508 |
| Support | trial | 0.7026 | 0.7023 | 0.6859 | 0.508 |

Same, fit on all training, scored on Winter 2025 (CE per question): answer
frequencies 0.6889 (question) and 0.6951 (trial); support 0.6921 and 0.7044.

Decision rule, support model. "Balanced" picks the answer most raised above
its base rate instead of the most likely one:

| Evaluate | Fit counts each | Rule | Macro-F1 | Balanced accuracy | CE per question |
|---|---|---|---|---|---|
| Held-out training | question | most likely | 0.3951 | 0.4688 | 0.7036 |
| Held-out training | question | balanced | 0.4626 | 0.4658 | 0.8173 |
| Held-out training | trial | most likely | 0.3951 | 0.4688 | 0.7026 |
| Held-out training | trial | balanced | 0.4081 | 0.4460 | 0.8164 |
| Winter | question | most likely | 0.3848 | 0.4959 | 0.6921 |
| Winter | question | balanced | 0.3515 | 0.5384 | 0.8414 |
| Winter | trial | most likely | 0.3848 | 0.4959 | 0.7044 |
| Winter | trial | balanced | 0.3601 | 0.5014 | 0.8379 |

Reading:
- Counting trials equally lowers held-out cross-entropy by about 0.001 and
  raises it on Winter by about 0.01. No reliable gain. Keep the default
  (count questions).
- The balanced rule moves macro-F1 up on held-out training and down on
  Winter, and always costs cross-entropy. Not adopted.
- AUC on superiority questions stays at 0.508. The model has one three-level
  feature, so it can only produce three different forecasts per question
  type. Reweighting cannot fix that. It needs more information per trial:
  phase, disease area, prior approval, or what an agent finds at run time.

## 2026-11-23 Trial features: phase and comparator

New per-trial features (`src/target_asof/features.py`): phase, from the
store's trial links (Open Targets `clinical_report`), and whether the trial
has a placebo or an active comparator arm, from CT Open's own record. Trial
status and stop reasons are in the store but are not used: they describe
how the trial ended.

Coverage: phase is known for 69% of training trials and 56% of Winter 2025
trials. It is unknown exactly when a trial has no drug-to-target link,
because the store only keeps linked trials. CT Open has no phase 4 trials.

Share positive on superiority questions, training: phase 1 27%, phase 2 33%,
phase 3 57%, unknown 46%. Placebo arm 51% against 38% without.

Fit on early training, scored on held-out training
(`python scripts/feature_check.py`):

| Features | CE overall | CE superiority | AUC superiority | AUC endpoint |
|---|---|---|---|---|
| Answer frequencies | 0.7116 | 0.6881 | 0.500 | 0.500 |
| Support | 0.7036 | 0.6904 | 0.508 | 0.574 |
| Phase | 0.6953 | 0.6688 | 0.616 | 0.606 |
| Comparator | 0.7094 | 0.6802 | 0.553 | 0.506 |
| Support + phase | 0.6856 | 0.6702 | 0.613 | 0.622 |
| Support + phase + comparator | 0.6833 | 0.6619 | 0.633 | 0.624 |

Fit on all training, scored on Winter 2025 (base rate differs, so read the
AUC columns):

| Features | CE overall | AUC superiority | AUC endpoint |
|---|---|---|---|
| Answer frequencies | 0.6889 | 0.500 | 0.500 |
| Support | 0.6921 | 0.597 | 0.600 |
| Phase | 0.7018 | 0.539 | 0.483 |
| Comparator | 0.7080 | 0.407 | 0.431 |
| Support + phase | 0.6951 | 0.576 | 0.501 |
| Support + phase + comparator | 0.7142 | 0.501 | 0.445 |

Final check, Summer 2025, model on training shifted to Winter's answer
frequencies (`scripts/make_entry.py`, one run per variant):

| Features | Macro-F1 | CE overall | CE superiority |
|---|---|---|---|
| Answer frequencies, Winter (from the earlier table) | 0.3756 | 0.5264 | 0.6734 |
| Support + age (reproduces the earlier table exactly) | 0.3756 | 0.5103 | 0.6351 |
| Support + phase | 0.4257 | 0.5338 | 0.6811 |

Reading:
- Inside the training set, phase is the strongest feature so far. On
  held-out training trials it lifts superiority AUC from 0.51 to 0.61.
- It does not carry over to the live-style rounds. On Winter it adds
  nothing to support, the comparator feature ranks worse than chance, and
  on Summer support + phase has a worse cross-entropy than plain answer
  frequencies.
- This is the same pattern as trial age: relationships learned on the
  training set do not hold among trials that report in a given window.
  More features fitted on the training set will not fix that. Either the
  training set has to be selected like a live round (`PLAN.md`, reporting
  bias, point 5), or the model has to be fitted on past live rounds, which
  are small (about 240 trials each).
- Default for entries stays support + age. Phase and comparator remain
  available as options.

Caveat: Winter and Summer have about 240 trials each and have now been
looked at many times.

## 2026-11-23 Hard choices: where we stand against CT Open's own baselines

ct-open.net takes entries as one letter per question and ranks by macro-F1
and balanced accuracy, so cross-entropy no longer counts. Model fitted on
all training; choice by `model.choose`. Macro-F1 x 100 per question type.
Summer 2026 (115 trials, 343 questions, downloaded 2026-11-23) had never
been looked at before this table.

| Set | Variant | Endpoint | Superiority | Comparative effect |
|---|---|---|---|---|
| Winter 2025 | Majority answer | 45.2 | 26.7 | 30.7 |
| Winter 2025 | Support, balanced rule | 41.6 | 43.8 | 22.6 |
| Winter 2025 | Support + phase, balanced rule | 33.7 | 51.9 | 13.6 |
| Summer 2026 | Majority answer | 42.9 | 32.7 | 49.4 |
| Summer 2026 | Support, balanced rule | 39.2 | 36.5 | 17.3 |
| Summer 2026 | Support + phase, balanced rule | 35.4 | 56.5 | 11.3 |

CT Open's leaderboard, Winter 2025, same metric (read from ct-open.net
2026-11-23): Random Forest 66.6 / 55.4 / 80.7, L2 logistic regression
62.4 / 54.5 / 65.0, HINT 57.3 / 51.9 / 46.1, o3-mini + RAG 76.9 / 69.2 / 56.8.

Reading:
- We are well below their traditional baselines on endpoint and
  three-way questions, and near their weakest (HINT) on superiority with
  support + phase.
- The balanced rule hurts the three-way questions badly. They need their
  own rule.
- Their baselines use the full registry record: text embeddings of the
  endpoint, comparator arm, conditions and eligibility, plus sponsor class,
  locations, enrolment and design. We use none of that yet. Their feature
  importance puts endpoint text, comparator arm and conditions first.
- A draft Winter 2027 entry was built to test the pipeline
  (`entries/winter-2027-draft`, 50,363 questions, 3,419 trials). Not for
  upload: with the age feature nearly every superiority question gets "a".

## 2026-11-23 Registry features

Registry records for all 7,961 trials in the training set, Winter 2025,
Summer 2025 and Summer 2026 were downloaded from ClinicalTrials.gov
(`scripts/fetch_registry.py`). Features (`src/target_asof/regfeat.py`):
24 structured ones (phase, sponsor class, masking, design, arms,
intervention type, eligibility, countries, outcome counts), 4 from the
question (primary outcome, safety wording, drug-level wording, placebo
comparison), and 3 genetics terms (support, support in phase 3, not linked).
Status, stop reason, dates, enrolment and the results flag are not read.

`python scripts/registry_check.py --final`, L2 penalty 10, answer = most
likely option. Macro-F1 x 100.

| Set | Features | AUC endpoint | AUC superiority | F1 endpoint | F1 superiority | F1 three-way |
|---|---|---|---|---|---|---|
| Held-out training | Genetics only | 0.574 | 0.512 | 34.8 | 47.7 | 31.4 |
| Held-out training | Registry structured | 0.712 | 0.706 | 65.7 | 66.0 | 40.6 |
| Held-out training | + question | 0.727 | 0.716 | 64.3 | 65.8 | 39.4 |
| Held-out training | + question + genetics | 0.736 | 0.718 | 65.0 | 64.3 | 40.4 |
| Winter 2025 | Registry structured | 0.699 | 0.642 | 63.3 | 58.0 | 41.8 |
| Winter 2025 | + question | 0.659 | 0.642 | 50.0 | 60.6 | 37.0 |
| Winter 2025 | + question + genetics | 0.674 | 0.650 | 51.2 | 58.3 | 38.8 |
| Summer 2026 | Majority answer | 0.500 | 0.500 | 42.9 | 32.7 | 49.4 |
| Summer 2026 | + question | 0.807 | 0.763 | 77.2 | 69.8 | 30.0 |
| Summer 2026 | + question + genetics | 0.805 | 0.768 | 78.1 | 68.0 | 27.3 |

For comparison, CT Open's leaderboard on Winter 2025: Random Forest
66.6 / 55.4 / 80.7, L2 logistic regression 62.4 / 54.5 / 65.0.

Reading:
- Registry features close the gap on two-option questions. On Winter 2025
  the structured set is at the level of their logistic regression and
  random forest (63.3 and 58.0). Summer 2026, first look for this model, is
  higher still, but it has only 115 trials.
- Largest coefficients (all training): industry sponsor, phase 3, number of
  arms, open label (negative), safety wording (negative).
- Genetics on top of registry features: cross-entropy on held-out training
  falls from 0.651 to 0.643 and endpoint AUC rises from 0.727 to 0.736. On
  Winter 2025 and Summer 2026 the AUC changes are within 0.02 either way.
  A small gain at best. The coefficient for support in phase 3 trials stays
  large (0.89 on superiority) after adjusting for everything else.
- Hashed text (disease area, drug class, measure wording) did not help at
  this penalty. A heavier penalty (30 to 100) did better on held-out
  training and is worth a second look.
- Three-way questions are still poor (27 to 42 against 65 to 81 for their
  baselines, and below the majority answer on Summer 2026, where 97.5% of
  answers are "no difference"). They need a rule of their own.

Caveats: the industry effect is partly selection, since positive industry
results are announced fast and a trial only enters a round when its result
is public. Records were downloaded today, so fields such as sites and
outcome lists may have been edited after a trial finished; Winter 2027
records are from before read-out. Winter 2027 is 52% non-industry and has
many phase 1 and 2 trials, unlike training (77% industry).

## 2026-11-23 (evening) Entry model for Winter 2027: decision rule and checks

Script: `python scripts/entry_checks.py` (add `--final` for Summer 2026).
Model: `src/target_asof/entry.py`. Per question, the modelled chance that
option a) is right, from one L2 logistic regression per question type
(penalty 10) on the 31 registry, question and genetics features. Macro-F1
x 100 throughout. Held-out training: 532 endpoint, 1,502 superiority and
1,161 three-way questions. Winter 2025: 80, 470 and 55.

### Decision rule

Share of questions whose right answer is a):

| Question type | Early training | Held-out training | Winter 2025 | Summer 2025 |
|---|---|---|---|---|
| Endpoint | 54% | 53% | 83% | 75% |
| Superiority | 47% | 44% | 64% | 60% |
| Three-way ("treatment won") | 39% | 44% | 11% | 4% |

Fit on early training, scored on held-out training:

| Rule | Endpoint | Superiority | Three-way | Mean |
|---|---|---|---|---|
| Majority answer | 34.8 | 35.8 | 23.7 | 31.4 |
| a) when the score is above 0.5 | 65.0 | 64.3 | 40.7 | 56.7 |
| a) when the score is above the share of a) in the fit data | 67.0 | 64.6 | 41.7 | 57.8 |
| a) for the top share of questions, share from early training | 67.7 | 65.3 | 41.6 | 58.2 |
| a) above a threshold set on early training (adopted rule) | 67.4 | 64.0 | 42.9 | 58.1 |

Fit on all training, scored on Winter 2025:

| Rule | Endpoint | Superiority | Three-way | Mean |
|---|---|---|---|---|
| Majority answer | 45.2 | 38.9 | 30.7 | 38.3 |
| a) when the score is above 0.5 | 51.2 | 58.3 | 44.1 | 51.2 |
| a) when the score is above the share of a) in the fit data | 53.4 | 61.0 | 40.8 | 51.7 |
| a) for the top share of questions, share from training | 52.5 | 60.7 | 35.4 | 49.5 |
| a) for the top share of questions, share from Summer 2025 | 55.2 | 56.9 | 48.0 | 53.4 |
| a) above a threshold set on Summer 2025 (adopted rule) | 56.1 | 57.8 | 40.5 | 51.5 |

Adopted rule: a question gets a) when its score is above a threshold. The
threshold is set on recent completed rounds, so that the share of their
questions above it equals the share whose right answer was a). Otherwise
b) for two-option questions and c) "no difference" for three-way questions.
b) "treatment significantly worse" is never answered.

Reading:
- Three-way questions now beat always answering "no difference" on both
  sets (42.9 against 23.7, and 40.5 against 30.7). This is the answer to
  item 1 of the list.
- On Winter 2025 the three-way number rests on 55 questions with 6
  "treatment won" answers. It moves between 31 and 48 with small changes
  (see below). Only the held-out training result is solid.
- For two-option questions all rules are within about 3 points of each
  other. No rule is reliably best.
- The threshold rule was preferred over a fixed share of the round's
  questions because a live question file lists every trial that might read
  out (Winter 2027: 3,419 trials), and the ones that do are not a random
  part of it. This reason is an argument, not a measurement: every past
  round we have contains only trials that read out.
- Shares taken from the training set are wrong for live rounds (three-way:
  35.4). Thresholds have to come from live rounds.

Three-way score fitted on three-way and superiority questions together,
against three-way questions alone: AUC 0.671 against 0.659 on held-out
training (difference +0.012, 95% interval -0.002 to +0.027, bootstrap over
340 trials), 0.726 against 0.702 on Winter 2025 (+0.023, -0.008 to +0.073).
Adopted as a small gain in the same direction on both sets; not clear of zero.

Penalty 1 to 100: AUC changes by at most 0.004 on held-out training and
0.017 on Winter 2025, without a consistent direction. Kept at 10.

### Without the industry-sponsor feature

| Scored on | Features | AUC endpoint | AUC superiority | AUC three-way | F1 mean |
|---|---|---|---|---|---|
| Held-out training | All | 0.736 | 0.718 | 0.671 | 58.1 |
| Held-out training | Without industry | 0.704 | 0.698 | 0.665 | 56.4 |
| Winter 2025 | All | 0.674 | 0.650 | 0.726 | 51.5 |
| Winter 2025 | Without industry | 0.677 | 0.574 | 0.723 | 46.6 |

Change in mean AUC without the feature: -0.019 (-0.031 to -0.009) on
held-out training, -0.029 (-0.097 to +0.044) on Winter 2025.

Reading: the feature is kept. It helps clearly inside training, and on
Winter 2025 the loss without it is concentrated in superiority questions.
It still helps in a live-style round, where every trial has reported, so it
is not only a reporting effect. The cost: it decides most answers in the
Winter 2027 entry (table below).

### Adding live-style rounds to the training data

Scored on Winter 2025, thresholds from Summer 2025:

| Fitted on | AUC endpoint | AUC superiority | AUC three-way | F1 endpoint | F1 superiority | F1 three-way |
|---|---|---|---|---|---|---|
| Training | 0.674 | 0.650 | 0.726 | 56.1 | 57.8 | 40.5 |
| Training + Summer 2025 | 0.691 | 0.660 | 0.706 | 53.1 | 58.9 | 30.7 |
| Training + Summer 2025 counted 5 times | 0.728 | 0.669 | 0.634 | 57.7 | 59.8 | 30.7 |
| Summer 2025 alone (857 questions) | 0.722 | 0.674 | 0.406 | 60.8 | 64.7 | 33.9 |

Change in mean AUC against training alone: +0.004 (-0.032 to +0.029) for
training + Summer 2025. On held-out training, adding Winter 2025 and Summer
2025 to early training changes mean AUC by -0.003 (-0.012 to +0.006).

Reading:
- Adding the rounds neither helps nor hurts measurably. They are added for
  the final fit, counted once, because they are the only data selected the
  way a live round is, and because Summer 2025 alone ranks two-option
  questions on Winter 2025 as well as the whole training set does.
- Three-way macro-F1 falls from 40.5 to 30.7 when Summer 2025 is added.
  That is the threshold moving past a few questions: Summer 2025 has 2
  "treatment won" answers among 49 three-way questions, and they alone set
  the threshold. The final entry sets it on three rounds (8 such answers
  among 144 questions), which is still thin.
- The check is one-directional: Winter 2025 cannot be both added and
  scored, so "adding Winter 2025" was only tested on held-out training.

### Summer 2026, scored once for this model

Fit on training + Winter 2025 + Summer 2025, thresholds from Winter 2025 +
Summer 2025. 115 trials: 56 endpoint, 247 superiority, 40 three-way questions.

| | Endpoint | Superiority | Three-way | Mean |
|---|---|---|---|---|
| Majority answer | 42.9 | 34.0 | 49.4 | 42.1 |
| Entry model, macro-F1 | 82.9 | 66.8 | 49.4 | 66.4 |
| Entry model, AUC | 0.853 | 0.763 | none | |

Mean balanced accuracy 66.3. Summer 2026 has no "treatment won" answer
among its three-way questions (39 "no difference", 1 "treatment worse"),
so the three-way rule is not tested here: the model answered "no
difference" 40 times, which is the majority answer.

Earlier looks at Summer 2026 (2026-11-23, two tables above) used other
models. This is the first score for this one.

### The entry file

`entries/winter-2027/entry.json`, built with the command in
`scripts/make_entry.py`'s header. Not uploaded. Fit on training + Winter
2025 + Summer 2025 + Summer 2026 (17,249 questions, 7,961 trials);
thresholds from the three live-style rounds (share of a): endpoint 77%,
superiority 60%, three-way 5.6%).

| Question type | Questions | a) | b) | c) |
|---|---|---|---|---|
| Endpoint | 21,974 | 14,096 (64%) | 7,878 | |
| Superiority | 20,507 | 9,566 (47%) | 10,941 | |
| Three-way | 7,882 | 1,198 (15%) | 0 | 6,684 |

Share answered a), by sponsor and phase:

| Question type | Not industry, not phase 3 | Not industry, phase 3 | Industry, not phase 3 | Industry, phase 3 |
|---|---|---|---|---|
| Endpoint | 17% | 28% | 93% | 100% |
| Superiority | 4% | 42% | 63% | 98% |
| Three-way | 0% | 1% | 11% | 41% |

Checked: the entry holds exactly the 50,363 question ids of the question
file, one letter each, and every letter is an option of its question type.

Caveats:
- Sponsor class and phase decide most answers. If the industry effect is
  weaker among Winter 2027 read-outs than in past rounds, the entry is
  wrong in a systematic way.
- Winter 2027's question file differs from every past round: 44% industry
  (past rounds 56 to 63%, training 79%), 22% phase 1 (3 to 9%), fewer
  sites. The trials that read out may look more like past rounds, but that
  is not known.
- Registry records for past rounds were downloaded after those trials
  finished; Winter 2027's are from before read-out. Fields such as site
  lists and outcome lists can differ for that reason alone.
- Winter 2025 and held-out training have been looked at many times.

## 2026-11-23 (evening) Two additions tried after the entry: drug history, training selection

Script: `python scripts/feature_additions.py`. Each addition is compared with
the entry model on held-out training and on Winter 2025 (thresholds from
Summer 2025). Summer 2026 was not read. Neither addition was adopted, so the
entry file is unchanged.

### Has the drug succeeded before

`src/target_asof/history.py`, from the store's trial links (Open Targets
26.09). Three flags per trial, using only the phase and start date of other
trials of the same drug: a phase 4 trial started earlier (the drug was on
the market), the same for the trial's own disease, and a phase 3 trial
started earlier. Trials without a drug-to-target link get zeros (31% of
training trials, 44% of Winter 2025).

Share of trials with the flag: marketed 45% (training) and 46% (Winter
2025); marketed for the same disease 30% and 31%; phase 3 before 60% and 55%.

Share of a) answers on training superiority questions, linked trials: drug
marketed 44.8% against 50.2% without; marketed for the same disease 49.5%
against 44.8%; phase 3 before 46.8% against 46.9%.

| Scored on | Features | AUC endpoint | AUC superiority | AUC three-way | F1 mean |
|---|---|---|---|---|---|
| Held-out training | Entry model | 0.736 | 0.718 | 0.671 | 58.1 |
| Held-out training | + drug marketed (2 flags) | 0.737 | 0.715 | 0.669 | 57.9 |
| Held-out training | + phase 3 before | 0.735 | 0.715 | 0.668 | 57.9 |
| Winter 2025 | Entry model | 0.674 | 0.650 | 0.726 | 51.5 |
| Winter 2025 | + drug marketed (2 flags) | 0.667 | 0.652 | 0.682 | 51.9 |
| Winter 2025 | + phase 3 before | 0.673 | 0.651 | 0.682 | 51.8 |

Change in mean AUC with the two "marketed" flags: -0.001 (-0.005 to +0.003)
on held-out training, -0.014 (-0.049 to +0.000) on Winter 2025.

Reading: no gain. A drug already on the market does not make a trial's
questions more likely to be answered a) here, if anything slightly less for
a new disease. Not adopted. Limits: the flags exist only for trials Open
Targets could link to a target, and "succeeded" is read from phase alone,
not from approvals by indication.

### Training selected like a live round

Idea (PLAN, reporting bias, point 5): keep only training trials whose
results came soon after completion, since a live round only contains trials
that reported in its window. Delay = months from primary completion to the
first submission of results to ClinicalTrials.gov, from the registry
records. Both dates exist for 7,285 of 7,292 training trials; quartiles
12.0, 16.7 and 34.3 months.

| Training trials | Trials | Questions | a) endpoint | a) superiority | a) three-way |
|---|---|---|---|---|---|
| All | 7,292 | 15,444 | 54.1% | 46.5% | 40.1% |
| Results within 12 months | 2,192 | 4,602 | 50.6% | 44.7% | 39.7% |
| Results within 18 months | 3,816 | 7,877 | 52.1% | 44.2% | 39.2% |
| Results within 24 months | 4,620 | 9,452 | 53.5% | 46.0% | 40.1% |
| Results after 24 months | 2,637 | 5,924 | 55.0% | 47.2% | 40.2% |
| (Winter 2025, for comparison) | 314 | 605 | 82.5% | 63.6% | 10.9% |

Fitted on the selected trials, scored on Winter 2025:

| Fitted on | AUC endpoint | AUC superiority | AUC three-way | Change in mean AUC |
|---|---|---|---|---|
| All training | 0.674 | 0.650 | 0.726 | |
| Results within 12 months | 0.656 | 0.636 | 0.730 | -0.009 (-0.042 to +0.025) |
| Results within 18 months | 0.702 | 0.642 | 0.736 | +0.010 (-0.016 to +0.041) |
| Results within 24 months | 0.685 | 0.645 | 0.753 | +0.010 (-0.010 to +0.038) |

Reading:
- The first check in the plan fails. Training trials that posted results
  quickly are not more often positive than the rest (44.7% against 46.5% on
  superiority questions). So speed of posting to the registry does not
  explain why live rounds are 60 to 64% positive.
- Fitting on the fast-reporting trials does not rank Winter 2025 questions
  better. Not adopted.
- This does not rule out reporting bias. Live rounds take answers from
  journal articles and press releases, which can run ahead of registry
  postings and favour positive results more. The registry delay is the
  wrong clock for that. A closer test needs publication dates, which CT
  Open's test files carry per source and its training file does not.
- Held-out training cannot test this idea, since it is selected like the
  rest of training. So this rests on Winter 2025 alone.

### Not run yet

Direction of effect needs the Open Targets `evidence` dataset and is not
coded. (Genetic support by evidence source and through parent and child
terms were run on 2026-11-24, below.)

## 2026-11-23 (late) and 2026-11-24 Random forest against the entry's logistic regression

Script: `python scripts/forest_check.py` (needs scikit-learn; run in
Claude's workspace with scikit-learn 1.9.1 on the table written by
`--export`). Model: `src/target_asof/forest.py`. Same 31 features, same
answer rule. One forest per question type, 500 trees, the three-way forest
fitted together with superiority questions. "Average" is the mean of the
two models' chances. The script's logistic regression rows reproduce the
entry model's numbers above exactly.

Leaf size, chosen on held-out training (mean AUC over the three question
types): 1: 0.677, 5: 0.706, 10: 0.712, 20: 0.713, 50: 0.710, 100: 0.707.
Used: 20. Five random seeds give 0.712 to 0.715.

| Fit, scored on | Model | AUC endpoint | AUC superiority | AUC three-way | F1 endpoint | F1 superiority | F1 three-way |
|---|---|---|---|---|---|---|---|
| Early training, held-out training | Logistic regression | 0.736 | 0.718 | 0.671 | 67.4 | 64.0 | 42.9 |
| | Random forest | 0.726 | 0.731 | 0.681 | 64.7 | 66.7 | 43.2 |
| | Average of the two | 0.739 | 0.729 | 0.677 | 66.8 | 66.4 | 42.7 |
| Training, Winter 2025 | Logistic regression | 0.674 | 0.650 | 0.726 | 56.1 | 57.8 | 40.5 |
| | Random forest | 0.782 | 0.666 | 0.675 | 71.3 | 59.3 | 48.0 |
| | Average of the two | 0.729 | 0.659 | 0.709 | 59.9 | 58.9 | 48.0 |
| Training + Summer 2025, Winter 2025 | Logistic regression | 0.691 | 0.660 | 0.706 | 53.1 | 58.9 | 30.7 |
| | Random forest | 0.795 | 0.715 | 0.692 | 62.4 | 66.0 | 48.0 |
| | Average of the two | 0.742 | 0.683 | 0.682 | 63.4 | 60.8 | 40.5 |

Change in mean AUC against logistic regression (bootstrap over trials):

| Fit, scored on | Random forest | Average of the two |
|---|---|---|
| Early training, held-out training | +0.005 (-0.008 to +0.018) | +0.007 (+0.001 to +0.013) |
| Training, Winter 2025 | +0.025 (-0.047 to +0.085) | +0.016 (-0.014 to +0.046) |
| Training + Summer 2025, Winter 2025 | +0.048 (-0.040 to +0.125) | +0.018 (-0.039 to +0.055) |

Thresholds for the forest come from out-of-bag scores whenever the
reference round is part of the fit (a forest's scores for rows it was grown
on are too confident).

An earlier version of this table (2026-11-23) averaged ranks instead of
chances. Ranks depend on which other questions are in the table, which is
wrong for a live question file, so it was replaced. The numbers moved by
less than 0.015 AUC.

### Summer 2026, scored once for the average

Thomas chose the average on 2026-11-24. Fit on training + Winter 2025 +
Summer 2025, thresholds from those two rounds, same as for the logistic
regression entry. `python scripts/forest_check.py --leaf 20 --final average`.

| Model | AUC endpoint | AUC superiority | F1 endpoint | F1 superiority | F1 three-way | F1 mean | Balanced accuracy mean |
|---|---|---|---|---|---|---|---|
| Logistic regression (the entry, scored 2026-11-23) | 0.853 | 0.763 | 82.9 | 66.8 | 49.4 | 66.4 | 66.3 |
| Average of the two | 0.846 | 0.776 | 47.0 | 72.4 | 32.5 | 50.7 | 57.1 |

Reading:
- The two models rank Summer 2026 questions equally well (AUC within
  0.013 either way). The average is far worse on macro-F1 for endpoint and
  three-way questions.
- Looked at without the answers: the average answers a) on 93% of the 56
  endpoint questions, the logistic regression on 77% (the reference rounds
  have 77% a)). The 56 questions come from 22 trials, several questions of
  one trial share a score, and a group of them sits just above the
  average's threshold (0.49) and just below the logistic regression's.
  On three-way questions the average answers "treatment won" once in 40,
  wrongly, which alone takes macro-F1 from 49.4 to 32.5.
- So this is a threshold landing on one side of a few trials, not a worse
  model. It cuts both ways: the logistic regression's 82.9 on endpoint
  questions is as fragile as the average's 47.0.
- What it does settle: there is no evidence that the forest or the average
  improves an entry. The gain on held-out training is +0.007 AUC, the gain
  on Winter 2025 is not clear of zero, and the one untouched round came
  out worse on the metric that is ranked. The entry stays the logistic
  regression one. No forest entry was built.
- What it shows about the entry itself: on a round of about 100 trials,
  macro-F1 can move by tens of points with the threshold. The entry's
  thresholds were not tuned on Summer 2026 and are not being tuned now.

## 2026-11-24 Genetic support by evidence source, and through parent and child terms

After Thomas ran `scripts/ingest_extras.py --release 26.09` (64,021 disease
parent links; 12.5 million yearly rows for nine genetic data sources).
`python scripts/feature_additions.py`, sections 5c and 5d. Logistic
regression entry model, held-out training and Winter 2025.

Share of trials with support at start, by kind of source:

| | Training | Winter 2025 | Summer 2025 |
|---|---|---|---|
| GWAS credible sets | 3.3% | 6.7% | 8.3% |
| Rare-variant burden | 0% | 0% | 0% |
| Curated sources (ClinVar, Genomics England, Orphanet and others) | 5.1% | 3.8% | 2.9% |
| Any (the entry's feature) | 6.8% | 9.2% | 10.0% |
| Only on a direct parent term | 0.6% | 1.9% | 2.1% |
| Only on a direct child term | 1.2% | 1.3% | 2.1% |

Share of a) answers, training superiority questions on linked trials: GWAS
support 66.6% (290 questions) against 45.8% without; curated support 58.1%
(427) against 45.9%; support only on a parent term 30% (40 questions);
only on a child term 38.7% (93) against 46.9%.

| Scored on | Features | AUC endpoint | AUC superiority | AUC three-way | Change in mean AUC |
|---|---|---|---|---|---|
| Held-out training | Entry model | 0.736 | 0.718 | 0.671 | |
| Held-out training | + support by source | 0.735 | 0.713 | 0.673 | -0.001 (-0.004 to +0.001) |
| Held-out training | By source instead of overall | 0.735 | 0.709 | 0.673 | -0.003 (-0.007 to +0.001) |
| Held-out training | + parent or child term | 0.733 | 0.717 | 0.672 | -0.001 (-0.003 to +0.001) |
| Winter 2025 | Entry model | 0.674 | 0.650 | 0.726 | |
| Winter 2025 | + support by source | 0.675 | 0.648 | 0.726 | -0.000 (-0.007 to +0.007) |
| Winter 2025 | By source instead of overall | 0.674 | 0.652 | 0.719 | -0.000 (-0.014 to +0.002) |
| Winter 2025 | + parent or child term | 0.675 | 0.648 | 0.730 | +0.000 (-0.001 to +0.007) |

Reading:
- Neither addition changes the model. Not adopted.
- GWAS-supported trials do succeed more often than trials with curated
  support (66.6% against 58.1%), but with 3 to 8% of trials the split adds
  nothing a single support flag does not already carry.
- Widening to parent and child terms finds few extra trials, and those
  succeed less often than average, not more. Exact matching was not the
  thing holding genetics back.
- No trial has rare-variant burden support at its start. Not checked why;
  burden evidence is recent and may simply postdate these trials' starts.

## 2026-11-24 Leaderboard scoring, text features, a new rule, and a second entry file

### How ct-open.net scores three-way questions

Thomas copied the site's scoring text and the Winter 2025 leaderboard.
Balanced accuracy is "accuracy on the positive class and on the negative
class" for every question type. So three-way questions are scored in two
classes: a significant difference in either direction against "no
difference". Check: always answering "no difference" on the repository's
Winter 2025 file gives macro-F1 46.08 and balanced accuracy 50.00 under
that reading, exactly the leaderboard's HINT row (46.08, 50.00). With three
classes it would be 30.7. This also confirms the leaderboard uses the
repository's Winter 2025 file.

`ctopen.score_choices` and `scripts/entry_checks.py` now score this way.
**All three-way macro-F1 values in the sections above (2026-11-23) were
computed with three classes and are not comparable with the leaderboard.**
Endpoint and superiority values are unaffected.

### Text features

Scripts: `scripts/export_tables.py` (where the store is), then
`scripts/text_check.py` (needs scikit-learn; run in Claude's workspace).
Code: `src/target_asof/textfeat.py`. Per text field, a TF-IDF bag of words
and word pairs and a logistic regression to "a) is right"; its log-odds
become one feature of the entry model, made out of fold by trial for the
fitted rows.

Change in mean AUC when one field is added to the entry model:

| Field | Held-out training | Winter 2025 |
|---|---|---|
| Outcome measure (name, description, time frame) | +0.027 (+0.010 to +0.043) | +0.027 (-0.041 to +0.081) |
| Title | +0.022 (+0.004 to +0.042) | +0.006 (-0.037 to +0.060) |
| Conditions | +0.021 (+0.003 to +0.038) | +0.034 (-0.014 to +0.087) |
| Brief summary | +0.019 (+0.001 to +0.038) | +0.048 (-0.003 to +0.102) |
| Arm descriptions | +0.010 (-0.004 to +0.023) | +0.013 (-0.022 to +0.057) |
| Answer options | +0.001 (-0.010 to +0.011) | -0.011 (-0.058 to +0.035) |
| Intervention names | -0.011 (-0.024 to +0.002) | +0.005 (-0.039 to +0.058) |
| All seven | +0.033 (+0.013 to +0.053) | +0.040 (-0.015 to +0.104) |
| The four clear of zero on held-out training | +0.034 (+0.014 to +0.054) | +0.055 (+0.003 to +0.113) |

The four were picked on held-out training alone (first four rows), then
checked on Winter 2025.

| Scored on | Model | AUC endpoint | AUC superiority | AUC three-way |
|---|---|---|---|---|
| Held-out training | Entry model (31 features) | 0.736 | 0.718 | 0.671 |
| Held-out training | + four text features | 0.739 | 0.767 | 0.724 |
| Winter 2025 | Entry model | 0.674 | 0.650 | 0.726 |
| Winter 2025 | + four text features | 0.777 | 0.700 | 0.740 |

Reading:
- First addition since the registry features that is clear of zero on
  both sets. Adopted.
- What the text models learn is disease area and kind of endpoint. Words
  pulling toward a): psoriasis, LDL, HbA1c, hypercholesterolemia, migraine,
  "percent change", "week 24". Pulling away: cancer, survival, overall
  survival, Alzheimer, fibrosis, "phase II".
- Checked for wording that gives away a result ("did not meet", "was
  terminated", "results showed" and the like) in titles and summaries: 17
  of 7,292 training trials, 1 of 314 in Winter 2025, 16 of 3,419 in Winter
  2027. None of those words is among the heavily weighted ones.
- With the text features the industry-sponsor weight is no longer the
  largest (0.46 to 0.52; the outcome-measure text feature is 0.74 to 0.83).
- A random forest on the same columns: held-out AUC 0.730 / 0.749 / 0.740,
  Winter 2025 0.753 / 0.686 / 0.719. Not better than the logistic
  regression with text. Not pursued.

### Answer rule, rescored the leaderboard's way

Macro-F1 (and balanced accuracy) x 100, leaderboard scoring.

| Scored on | Model | Rule | F1 endpoint | F1 superiority | F1 three-way | BA endpoint | BA superiority | BA three-way |
|---|---|---|---|---|---|---|---|---|
| Held-out | Entry | above 0.5 | 65.0 | 64.3 | 61.0 | 65.5 | 64.3 | 61.3 |
| Held-out | Entry | above share of a) in fit data | 67.0 | 64.6 | 62.5 | 67.0 | 64.9 | 63.3 |
| Held-out | Entry | threshold from reference data | 67.4 | 64.0 | 64.3 | 67.4 | 64.0 | 64.3 |
| Held-out | Entry + text | above 0.5 | 67.0 | 69.7 | 65.3 | 67.3 | 69.6 | 65.2 |
| Held-out | Entry + text | above share of a) in fit data | 68.5 | 69.3 | 64.6 | 68.5 | 69.7 | 65.3 |
| Held-out | Entry + text | threshold from reference data | 68.5 | 69.8 | 65.9 | 68.4 | 69.8 | 65.8 |
| Winter 2025 | Entry | above 0.5 | 51.2 | 58.3 | 63.4 | 56.1 | 62.8 | 63.4 |
| Winter 2025 | Entry | above share of a) in fit data | 53.4 | 61.0 | 68.0 | 63.7 | 64.6 | 76.9 |
| Winter 2025 | Entry | threshold from Summer 2025 | 56.1 | 57.8 | 57.6 | 57.3 | 58.0 | 56.2 |
| Winter 2025 | Entry + text | above 0.5 | 67.7 | 61.0 | 78.1 | 76.4 | 66.5 | 78.1 |
| Winter 2025 | Entry + text | above share of a) in fit data | 67.5 | 61.7 | 65.9 | 78.5 | 66.4 | 71.7 |
| Winter 2025 | Entry + text | threshold from Summer 2025 | 54.1 | 63.6 | 46.1 | 53.9 | 64.3 | 50.0 |

For comparison, the Winter 2025 leaderboard (macro-F1 / balanced accuracy):

| Model | Endpoint | Superiority | Comparative effect |
|---|---|---|---|
| Random Forest | 66.60 / 71.54 | 55.39 / 63.76 | 80.70 / 79.12 |
| Feed-Forward NN | 67.74 / 72.29 | 54.23 / 57.91 | 58.87 / 74.60 |
| KNN + Random Forest | 65.49 / 70.78 | 54.87 / 63.55 | 75.45 / 72.87 |
| L2 Logistic Regression | 62.38 / 70.56 | 54.46 / 58.58 | 65.01 / 67.55 |
| Gemini-3.1-Pro Preview | 78.42 / 87.59 | 68.05 / 71.52 | 52.02 / 51.99 |
| O3-mini + RAG | 76.88 / 73.48 | 69.21 / 69.18 | 56.81 / 57.14 |

Reading:
- The rule adopted on 2026-11-23 (a threshold copied from another live
  round) is the worst of the three on Winter 2025 for both models. It was
  chosen partly on three-class three-way scores, which were the wrong
  scoring. It is replaced.
- New rule: a) when the score is above the share of a) in the fitting
  data. Reason: balanced accuracy does not depend on the mix of answers in
  a round, and its best cut is at the fit data's base rate. Held-out
  training cannot separate the rules (all within 2 points).
- With text and either training-scale rule, Winter 2025 is at the level of
  the leaderboard's traditional baselines: endpoint 67.5 to 67.7 (theirs
  62.4 to 67.7), superiority 61.0 to 61.7 (theirs 54.2 to 55.4), three-way
  65.9 to 78.1 (theirs 58.9 to 80.7). Balanced accuracy likewise: 76 to 79,
  66 to 67, 72 to 78.
- Against the language models: below on endpoint (78.4 best) and
  superiority (68 to 69), above on comparative effect (50 to 57).
- Change in mean macro-F1 from adding text, new rule: +2.8 (+0.6 to +5.1)
  on held-out training, +4.2 (-1.3 to +9.8) on Winter 2025.
- Not strictly "as of the time": registry text and fields for Winter 2025
  trials were downloaded in November 2026, after they read out. The
  leaderboard baselines very likely had the same advantage. And Winter
  2025 has been used to choose among options many times, so our number on
  it is optimistic by an unknown amount.
- Three-way macro-F1 swings between 66 and 78 with the rule, on 55
  questions with 8 differences. For macro-F1 a stricter cut is better when
  differences are rare; for balanced accuracy the base-rate cut is. The
  two metrics pull apart here and both are ranked.

### Summer 2026, scored once for the new model

`python scripts/text_entry.py --check`. Entry features + four text
features, new rule, fitted on training + Winter 2025 + Summer 2025.
Leaderboard scoring. Third model scored on Summer 2026.

| Model | AUC endpoint | AUC superiority | F1 endpoint | F1 superiority | F1 three-way | BA endpoint | BA superiority | BA three-way |
|---|---|---|---|---|---|---|---|---|
| Entry (2026-11-23), threshold from live rounds | 0.853 | 0.763 | 82.9 | 66.8 | 49.4 | | | 50.0 |
| Entry + text, new rule | 0.908 | 0.765 | 86.3 | 69.2 | 44.0 | 88.1 | 69.4 | 80.8 |

Reading:
- Endpoint and superiority improve on the untouched round as well (AUC
  0.853 to 0.908 on endpoint; superiority unchanged in AUC, +2.4 F1).
- Three-way: Summer 2026 has one significant difference among 40
  questions. The new model answers "difference" 16 times, including that
  one, so balanced accuracy is 80.8 and macro-F1 44.0. The old entry
  answered "no difference" 40 times (49.4 and 50.0). With one positive
  this says nothing either way, but it shows the price of the new rule
  when differences are rare: many false "difference" answers.
- Not adjusted after seeing this. If the three-way cut is to be stricter,
  that is a judgment call for Thomas, not something these data can decide.

### Second entry file

`entries/winter-2027-text/entry.json`, built with
`python scripts/text_entry.py --name winter-2027-text` in Claude's
workspace and copied to the Mac. Not uploaded. `entries/winter-2027/` (the
2026-11-23 entry) is left as it was, for comparison. Fit on training +
Winter 2025 + Summer 2025 + Summer 2026 (17,249 questions, 7,961 trials),
35 features. Thresholds: endpoint 0.562, superiority 0.485, three-way 0.391
(three-way changed to 0.5 the same evening, see the next section; the
three-way row below is from before that change).

| Question type | Questions | a) | b) | c) | Answers changed from the first entry |
|---|---|---|---|---|---|
| Endpoint | 21,974 | 11,412 (52%) | 10,562 | | 15% |
| Superiority | 20,507 | 7,559 (37%) | 12,948 | | 17% |
| Three-way | 7,882 | 2,739 (35%) | 0 | 5,143 | 20% |

Share answered a), by sponsor and phase (first entry in brackets):

| Question type | Not industry, not phase 3 | Not industry, phase 3 | Industry, not phase 3 | Industry, phase 3 |
|---|---|---|---|---|
| Endpoint | 14% (17%) | 12% (28%) | 78% (93%) | 84% (100%) |
| Superiority | 6% (4%) | 23% (42%) | 50% (63%) | 84% (98%) |
| Three-way | 4% (0%) | 14% (1%) | 35% (11%) | 72% (41%) |

Checked: the same 50,363 question ids as the question file, one letter
each, every letter an option of its question type.

## 2026-11-24 (evening) Three-way cut, and an agent pilot

### Three-way cut set to 0.5

Thomas left the choice to Claude. For three-way questions the text entry
now answers a) only when the score is above 0.5, instead of above the fit
data's share of a) (0.39). Reason: significant differences are 3 to 15% of
three-way answers in the live rounds seen so far, and the base-rate cut
answered "difference" on 35% of Winter 2027's three-way questions. On the
two checking sets, with the text model, 0.5 was at least as good on both
metrics: held-out training macro-F1 65.3 against 64.6 (balanced accuracy
65.2 against 65.3), Winter 2025 78.1 against 65.9 (78.1 against 71.7).
Endpoint and superiority answers are unchanged. Summer 2026 was not scored
again: it has one significant difference among 40 three-way questions and
could not tell the two cuts apart.

`entries/winter-2027-text/entry.json` rebuilt: three-way a) 1,828 of 7,882
(23%; before 2,739). By sponsor and phase: not industry 1 to 4%, industry
not phase 3 21%, industry phase 3 56%. Same checks passed. Not uploaded.

### Agent pilot: is anything public about these trials yet?

Claude searched the web by hand (one search per trial, trial id plus drug
and sponsor) for 10 Winter 2027 trials drawn at random from the 948 marked
completed with a primary completion date up to June 2026, and for 2 drawn
at random from the 183 completed industry phase 3 trials. The plan was 20;
it was cut short because the pattern was the same every time.

| What the search found | Trials (of 12) |
|---|---|
| A result for this trial (paper, abstract, press release, posted results) | 0 |
| Only the registry record and copies of it | 9 |
| Indirect: a later-phase or repeat trial of the same drug has since been registered | 3 (HRS-5346, SHR-4597, CPL-01) |
| Indirect: an earlier-phase result for the same drug | 2 (CPL-01, SAL003) |

Reading:
- With one search per trial, no trial's own result was found. The random
  sample is mostly small phase 1 and academic trials; these rarely get a
  press release.
- What does turn up is the drug's history around the trial: a phase 2
  registered after a phase 1, a second phase 3 registered after the first,
  an earlier press release. That is the kind of information an agent
  would add.
- This was a shallow look: one query, English, no company or
  Chinese-language pages opened. A deeper search would find more. It does
  not show that results are never public, only that they are not easy to
  find for a typical trial in this file.
- Not run with a language model in a loop, and nothing from the pilot went
  into the entry.

## 2026-11-24 (night) Similar past trials

`scripts/similar_trials.py` (needs scikit-learn; run in Claude's workspace).
For each trial, the past trials whose title, conditions and interventions
are closest by TF-IDF cosine. Idea taken from the retrieval prompts in CT
Open's repository (`evaluations/`), which list similar earlier trials.

As a plain feature of the fitted model (`--check`): the similarity-weighted
share of a) answers among a trial's five most similar past trials.

| Scored on | Feature alone, AUC endpoint / superiority / three-way | Entry + text | + similar-trials share | Change in mean AUC |
|---|---|---|---|---|
| Held-out training | 0.635 / 0.573 / 0.545 | 0.739 / 0.767 / 0.724 | 0.743 / 0.759 / 0.719 | -0.003 (-0.009 to +0.002) |
| Winter 2025 | 0.489 / 0.626 / 0.711 | 0.777 / 0.700 / 0.740 | 0.722 / 0.705 / 0.733 | -0.017 (-0.054 to +0.012) |

Reading: no gain. How similar trials came out adds nothing to the text
features as a number. Not adopted for the fitted model.

For the language-model step the similar trials are put in the prompt
(`data/derived/similar_trials_winter27.json`, similarity of at least 0.25):
89% of the 3,419 Winter 2027 trials have at least one, 3.6 on average;
median top similarity 0.39; 23% have a match of 0.5 or more. Whether a
language model gets more out of them than the fitted model does is untested.

## 2026-11-26 Which trials get scored

Registry records (downloaded November 2026) of the 669 trials scored in
Winter 2025, Summer 2025 and Summer 2026, against the 3,419 trials of the
Winter 2027 question file. One-off analysis, not kept as a script.

Months from primary completion to the round's deadline, scored trials:

| Round | Trials | Completion after the deadline | 0 to 12 months before | 12 to 24 before | Over 24 before |
|---|---|---|---|---|---|
| Winter 2025 | 314 | 171 | 143 | 0 | 0 |
| Summer 2025 | 240 | 107 | 112 | 21 | 0 |
| Summer 2026 (live) | 115 | 35 | 60 | 20 | 0 |
| Winter 2027 file, all trials | 3,419 | 727 | 1,566 | 972 | 154 |

Share among scored trials (three rounds) against share in the Winter 2027 file:

| Phase, sponsor | Scored | Winter 2027 file | Ratio |
|---|---|---|---|
| Phase 3, industry | 41% | 18% | 2.23 |
| Phase 2, industry | 18% | 15% | 1.21 |
| Phase 3, other | 21% | 24% | 0.87 |
| Phase 2, other | 15% | 26% | 0.57 |
| Phase 1, other | 3% | 6% | 0.51 |
| Phase 1, industry | 2% | 11% | 0.23 |

Reading:
- A third to a half of scored trials had a primary completion date after
  the deadline. Registry status is a poor guide to what reads out; the
  question file is already limited to trials completing from two years
  before to six months after the deadline.
- No scored trial completed more than 24 months before its deadline.
- Industry phase 3 trials are scored more than twice as often as their
  share of the file, phase 1 trials far less.
- Caution: the question files of past rounds are not available, so the
  ratios assume those files looked like Winter 2027's. The dates are the
  registry's current ones and may have been revised after the round.

Used as `trialagent.readout_weight` for `run_agent.py --select likely`: the
592 industry phase 3 trials carry about 41% of the expected scored trials,
the first 1,000 about 55%, the first 1,500 about 69%.

## 2026-11-26 Twin entry without the genetics features

`python scripts/text_entry.py --name winter-2027-text-no-genetics --without-genetics`,
on the Mac. The text entry's model with `g_support`, `g_support_phase3` and
`g_not_linked` left out (32 features); same fitting data, same thresholds.
For comparison after the round reads out (see `PLAN.md`). Not for upload.

Answers that differ from `entries/winter-2027-text/entry.json`: 970 of
50,363 (endpoint 552, superiority 346, three-way 72), in 324 trials.

| Trials' genetic support | Questions | Trials | Answers that differ |
|---|---|---|---|
| Support at start | 4,143 | 259 | 355 |
| Linked, no support | 15,516 | 1,189 | 128 |
| Not linked | 30,704 | 1,971 | 487 |

SHA-256 of the entry files as they stand today:

| File | SHA-256 |
|---|---|
| `entries/winter-2027-text/entry.json` | `f2b6954c9c4352ab7f03441317a2ff77aa4e4cb719171bf578b5477eb26dda9a` |
| `entries/winter-2027-text-no-genetics/entry.json` | `2b18f2dcd292ebe32f54ec30d6a932b2de8e4f4fa8b5cc7e1fb0dd35d81ff5b3` |
| `entries/winter-2027-agent/entry.json` (100 pilot trials) | `4d1b2836845487a4f40325d046e9186d693e85d050f103dbe1574dbd6ce78ca8` |

Reading:
- The genetics features decide under 2% of answers. If about 3% of trials
  are scored, as in Summer 2026, roughly ten of the 324 trials will be
  among them. The comparison will very likely be inconclusive in one round.
- The text entry was built in Claude's workspace on 2026-11-24. Rebuilt on
  the Mac today it differs in 7 answers (all three-way), so the two
  environments are not bit-identical. The twin differs from the rebuilt
  one in 969 answers; the difference between environments does not matter
  for the comparison.

## 2026-11-26 Language-model step on Summer 2026 (the one-sided check)

`scripts/agent_check.py` (steps in its header). Run by Thomas on the Mac:
`claude-sonnet-5-5`, no search, 115 trials, 115 calls, 343 questions,
425,224 input and 60,266 output tokens, no unusable reply, no reply saying
it knows the result. Text model fitted without Summer 2026; prompt base
rates from Winter 2025 and Summer 2025 only; combination as in the entry
(weight 0.5, largest move 1.0 in log-odds).

Macro-F1 / balanced accuracy x 100, leaderboard scoring:

| Question type | Questions | Text entry | Agent entry |
|---|---|---|---|
| Endpoint | 56 | 86.3 / 88.1 | 81.3 / 86.9 |
| Superiority | 247 | 69.2 / 69.4 | 75.7 / 75.9 |
| Three-way | 40 | 39.4 / 33.3 | 48.1 / 47.4 |

Ranking (AUC for "a) is right"):

| Question type | Text model | Language model alone | Combined |
|---|---|---|---|
| Endpoint | 0.908 | 0.917 | 0.937 |
| Superiority | 0.765 | 0.881 | 0.855 |

Answers changed: 58 (superiority 40, three-way 11, endpoint 7). Right
before 17, right after 41. By trial: 34 trials with a changed answer, 28
better, 6 worse (one of them by 9 questions, NCT06151197).

Reading:
- The check is passed: the language-model step does not score below the
  text entry. That is all this check can show.
- Superiority improves clearly in ranking and in answers. Endpoint ranks
  better but answers a) less often (62% against 71%; truth 75%) and loses
  5 points of macro-F1 on 56 questions: the threshold no longer fits the
  combined score there.
- Three-way: one difference among 40. The gain is the agent answering
  "difference" twice where the text entry did 13 times. Not evidence.
- Endpoint and superiority together (mean of macro-F1 and balanced
  accuracy): 0.783 to 0.799, change +0.017, trial-level bootstrap -0.050
  to +0.122. Not clear of zero.
- A superiority AUC of 0.88 from the language model alone is above
  anything on the Winter 2025 leaderboard. Summer 2026 results came out
  from June 2026. If the model's training data reaches that far, part of
  this is memory. The model's cutoff date has not been checked.

## 2026-11-27 Agent entry for Winter 2027, and the Summer check by kind of trial

### The run

`run_agent.py --select likely --limit 600`, by Thomas on the Mac, then
`--build --text-only ComparativeEffect` (new option: three-way questions
keep the text entry's answer). With the pilot: 851 calls, 683 trials,
4,771,659 input and 592,869 output tokens. 8 calls (7 trials, 113
questions) unusable after parsing again; those keep the text answer. No
reply says it knows the result.

`entries/winter-2027-agent/entry.json`: 50,363 answers, same ids as the
question file, one valid letter each. SHA-256
`e01b3358cb195b8a86d747ee921109ce9931eef8e310ab1985ce56c91827287b`.
Not uploaded. 1,940 answers differ from the text entry, in 590 trials
that carry about 36% of the expected scored trials.

| Question type | Covered questions | a) in text entry | a) in agent entry | a) to b) | b) to a) |
|---|---|---|---|---|---|
| Endpoint | 3,561 | 81% | 66% | 594 | 64 |
| Superiority | 4,928 | 80% | 56% | 1,227 | 55 |

On primary outcomes alone the move is smaller: endpoint 87% to 82%,
superiority 86% to 72%.

### Summer 2026 check, split by sponsor and phase

Same data as the 2026-11-26 section; endpoint and superiority questions.
Mean of macro-F1 and balanced accuracy x 100, trial-level bootstrap.
The split was made after seeing the overall result.

| Kind of trial | Trials | Questions | Text | Agent | Change | AUC text | AUC language model | Share a): truth | Mean language-model chance |
|---|---|---|---|---|---|---|---|---|---|
| Industry, phase 3 | 42 | 94 | 66.3 | 67.0 | +0.8 (-14.8 to +18.1) | 0.75 | 0.85 | 0.84 | 0.67 |
| Industry, earlier | 20 | 97 | 72.2 | 75.9 | +3.7 (-5.6 to +17.1) | 0.77 | 0.82 | 0.46 | 0.42 |
| Other, phase 3 | 21 | 39 | 48.7 | 66.6 | +17.9 (+6.7 to +28.2) | 0.57 | 0.84 | 0.51 | 0.47 |
| Other, earlier | 25 | 73 | 53.7 | 75.2 | +21.5 (+9.0 to +34.2) | 0.71 | 0.94 | 0.34 | 0.30 |
| All but industry phase 3 | 66 | 209 | 64.8 | 75.2 | +10.4 (+3.4 to +20.1) | 0.71 | 0.87 | 0.43 | 0.39 |

Reading:
- The language model ranks better for every kind of trial.
- For industry phase 3 trials that does not turn into better answers: the
  model is too cautious there (mean chance 0.67, truth 0.84), plain
  accuracy falls (superiority 0.86 to 0.79) and the ranked metrics do not
  move. These are the trials the Winter run covers.
- The gain in the check came from the other kinds of trial, which the
  Winter run has hardly covered (about 90 pilot trials).
- So the entry as built is expected to score about like the text entry.
  The check's gain would need the run extended to the other trials.
- A split made after the fact, on one round, with possible memory of
  results in the model. Weak evidence, but it is all there is.

## 2026-11-27 Today's registry status of the Winter 2027 trials

`python scripts/registry_now.py` (ClinicalTrials.gov, fetched 2026-11-27).
Of the 3,419 trials, 773 records were updated since the question file was
made. 169 trials moved to completed, 85 to "unknown", 19 were stopped
(16 terminated, 2 suspended, 1 withdrawn), 37 have posted results.

How stopped trials answered in past data (registry status as of November
2026, so after their results):

| Set | Question type | Stopped: a) right | Others: a) right |
|---|---|---|---|
| Live-style rounds | Superiority | 1 of 26 (14 trials) | 61% |
| Live-style rounds | Endpoint | 0 of 8 (3 trials) | 79% |
| Training | Superiority | 3 of 14 (6 trials) | 47% |
| Training | Endpoint | 3 of 3 | 54% |

Reading:
- A stopped trial almost never shows a win in the live-style rounds.
  About 2% of scored trials there were stopped ones.
- Rule adopted for the build (`run_agent.py --build --registry-now`): a
  stopped trial's questions never get a). For Winter 2027 this changes 41
  answers in 19 trials. Small, but it costs nothing.
- Caution: in past data some trials were stopped because of the result.
  A trial stopped before the deadline is the same situation today.
- The 37 trials with posted results should be left out of scoring by CT
  Open. Nothing done with them.

`entries/winter-2027-agent/entry.json` rebuilt with the rule: SHA-256
`c35571424b309b0e125144c250ca0f5cc4f2a162989e4511c25d5bdc0d45d25d`
(replaces the hash of this morning's build above). Not uploaded.

## 2026-11-28 Summer 2026 check of the prompt with rates by kind of trial

`run_agent.py --check-round --kind-rates`, run by Thomas on the Mac on
27 November, then `--build` and `agent_check.py score --agent
entries/check-summer-2026-agent-kind/predictions.csv`. 115 calls, 436,281
input and 60,274 output tokens. One call (1 trial, 4 questions) unusable;
those keep the text answer. Rates in the prompt come from Winter 2025 and
Summer 2025 only. Same caveats as the first check: one round, the model
may remember some results.

Macro-F1 / balanced accuracy x 100, all 343 questions:

| Question type | n | Text | Agent, first prompt | Agent, rates by kind |
|---|---|---|---|---|
| Endpoint | 56 | 86.3 / 88.1 | 81.3 / 86.9 | 81.3 / 86.9 |
| Superiority | 247 | 69.2 / 69.4 | 75.7 / 75.9 | 79.4 / 79.4 |
| ComparativeEffect | 40 | 39.4 / 33.3 | 48.1 / 47.4 | 48.1 / 47.4 |

Answers changed from the text entry: 47 (first prompt 58); right before 7,
right after 40 (first prompt 17 and 41).

By kind of trial, endpoint and superiority questions pooled, mean of
macro-F1 and balanced accuracy x 100, trial-level bootstrap (2,000 draws):

| Kind of trial | Trials | Questions | Text | First prompt | Rates by kind | Against text | Against first prompt | Mean language-model chance, first / new | Share a): truth |
|---|---|---|---|---|---|---|---|---|---|
| Industry, phase 3 | 42 | 94 | 66.3 | 67.0 | 73.0 | +6.7 (-2.3 to +18.6) | +6.0 (-5.8 to +17.6) | 0.67 / 0.70 | 0.84 |
| Industry, earlier | 20 | 97 | 72.2 | 75.9 | 75.9 | +3.7 (-4.3 to +16.1) | 0.0 (-2.5 to +3.3) | 0.42 / 0.43 | 0.46 |
| Other, phase 3 | 21 | 39 | 48.7 | 66.6 | 66.7 | +18.0 (+6.7 to +28.8) | +0.1 (-7.0 to +7.2) | 0.47 / 0.43 | 0.51 |
| Other, earlier | 25 | 73 | 53.7 | 75.2 | 75.2 | +21.5 (+9.3 to +34.0) | 0.0 (no answer differs) | 0.30 / 0.30 | 0.34 |
| All | 108 | 303 | 73.0 | 77.5 | 80.3 | +7.3 (+2.9 to +12.9) | +2.8 (-1.0 to +8.4) | 0.47 / 0.48 | 0.56 |

Reading:
- The two prompts give different answers on 15 of the 303 questions, 11
  of them in industry phase 3 trials. There the new prompt is right on 10
  of the 11, the first prompt on 1. Plain accuracy in industry phase 3:
  text 0.86, first prompt 0.79, new prompt 0.88.
- The stated chance for industry phase 3 moved only from 0.67 to 0.70
  (truth 0.84). The model is still cautious; the move was enough to stop
  most of the wrong changes from a) to b).
- Nothing got worse for the other kinds of trial.
- The gain of the new prompt over the first is not clear of zero (11
  answers in a handful of trials). Against the text entry the new prompt
  is clear of zero overall, the first prompt was not.
- Decision: the full Winter run uses `--kind-rates`. It costs the 851
  calls already made with the first prompt, which are not reused.

## 2026-11-29 Full Winter 2027 run with rates by kind, and two ways to build the entry

### The run

`run_agent.py --select likely --limit 0 --kind-rates`, by Thomas on the Mac
on 28 November: 4,170 calls, all 3,419 trials, 22,239,404 input and
2,710,503 output tokens, about 5.4 hours. 23 calls unusable; with those,
218 endpoint and superiority questions keep the text answer. No reply says
it knows the result. Registry status fetched again on 29 November: the
same 19 stopped trials. (One trial id of the round, NCT07006675, is now
filed by the registry as NCT05000281; `registry_now.py` keeps it under the
round's id.)

### What the model does on Winter that it did not do on Summer

Mean chance of a) for superiority questions, by number of questions the
trial has in the round:

| Kind of trial | Round | 1-3 | 4-6 | 7-12 | 13-25 | 26+ |
|---|---|---|---|---|---|---|
| Industry, phase 3: language model | Winter | 0.61 | 0.51 | 0.46 | 0.39 | 0.31 |
| Industry, phase 3: fitted model | Winter | 0.73 | 0.63 | 0.66 | 0.66 | 0.69 |
| Industry, phase 3: language model | Summer check | 0.71 | 0.87 | 0.61 | | |
| Industry, phase 3: fitted model | Summer check | 0.65 | 0.91 | 0.76 | | |

The other kinds of trial show the same slope. The Winter file has about 15
questions per trial, the scored Summer set 3. So the Summer check tested
the step almost only on trials with few questions, and says little about
the large cut in a) answers the model makes on trials with many.

### Two builds from the same replies

Both: three-way questions left to the text entry, stopped trials never a).

- As before (`entry.json`): the combined score against the text entry's
  thresholds.
- `--build --keep-share` (`entry-keep-share.json`, new): per question type
  and kind of trial, a) as often as the text entry; the combined score only
  decides which questions get it.

Share of a) in the Winter entry:

| Question type | Kind of trial | Text | As before | Keep share |
|---|---|---|---|---|
| Superiority | all | 37% | 22% | 37% |
| Superiority | industry, phase 3 | 84% | 62% | 84% |
| Superiority | industry, earlier | 50% | 22% | 50% |
| Superiority | other, phase 3 | 23% | 10% | 23% |
| Superiority | other, earlier | 6% | 3% | 6% |
| Endpoint | all | 52% | 49% | 52% |

(Keep-share figures are before the stopped-trial rule, which removes 41.)
Past scored rounds: a) was right for about half of superiority questions
(51% in Summer 2026), 81% for industry phase 3.

Summer 2026, macro-F1 / balanced accuracy x 100:

| Question type | Text | As before | Keep share |
|---|---|---|---|
| Endpoint | 86.3 / 88.1 | 81.3 / 86.9 | 86.3 / 88.1 |
| Superiority | 69.2 / 69.4 | 79.4 / 79.4 | 74.1 / 74.2 |

Both are valid Winter entries (50,363 answers, ids as in the question
file, letters fit each question's options, 0.8 MB):

| File | Answers differing from text entry | SHA-256 |
|---|---|---|
| `entries/winter-2027-agent-kind/entry.json` | 6,466 | `f186835e94cfa943814cd622f38b736ae24bf2c5af7db8c7bef937a9a127223c` |
| `entries/winter-2027-agent-kind/entry-keep-share.json` | 4,777 | `b822f7582cd5f4e1437f07d86fafec1ade6821db909cff36b1f2018c1a1a725f` |

Reading:
- On Summer the two builds are about level: the first is better on
  superiority, the second on endpoint. Summer cannot separate them on the
  point where they differ on Winter.
- The first build answers a) for 22% of superiority questions, where past
  rounds had about 50% right. That rests on the model's level for trials
  with many questions, which nothing here has tested.
- The second build takes the level from the fitted model (tested on three
  past rounds) and only the ordering from the language model.
- Neither was uploaded.

### Do trials with many questions win less? Past rounds say no

The file's question count per trial is not known for past rounds (only
scored questions are), so the trial's number of registered outcomes stands
in for it (Winter: correlation 0.86 on the log scale). Share of a) among
superiority questions, by registered outcomes of the trial:

| Set | up to 6 | 7-12 | 13-25 | 26+ |
|---|---|---|---|---|
| Three live-style rounds, all kinds (1,379 questions) | 0.66 | 0.54 | 0.57 | 0.73 |
| Same, industry phase 3 (556) | 0.70 | 0.85 | 0.75 | 0.90 |
| Training set, all kinds (7,835) | 0.48 | 0.45 | 0.48 | 0.46 |
| Training set, industry phase 3 (3,785) | 0.66 | 0.61 | 0.61 | 0.56 |

No drop of the size the language model assumes (0.61 to 0.31 for industry
phase 3). Trials not run by industry do show a drop in the live-style
rounds (0.65 to about 0.3), on few trials.

So a third build, `--build --keep-share-by-size`: the count of a) is kept
per question type, kind of trial and band of questions per trial (up to 3,
6, 12, 25, more). The language model then orders questions only among
trials of similar size.

- Summer 2026: endpoint 86.3 / 88.1 (as text), superiority 73.3 / 73.4
  (text 69.2 / 69.4); 29 answers changed, right before 4, right after 25.
- Winter: `entries/winter-2027-agent-kind/entry-keep-share-size.json`,
  valid, 4,624 answers differ from the text entry and 1,069 from the
  keep-share build. SHA-256
  `f165663b778dbcb654ea4545c1ae8fc1a2a143536f91a30345a2ed2de4edf499`.
  Not uploaded.

## Not yet run

- The audit against archived Open Targets releases.
- Any adjustment for confounders.
