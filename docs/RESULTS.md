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

## Not yet run

- The audit against archived Open Targets releases.
- Any adjustment for confounders.
