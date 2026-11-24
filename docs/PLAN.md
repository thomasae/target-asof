# Plan

Last updated: 2026-11-23

## Goal

1. A trustworthy record of what was known about a target and a disease on any
   past date (this repository).
2. An agent that uses only that record to forecast clinical trial outcomes.
3. A public score for that agent on CT Open, a live benchmark that accepts
   outside submissions.

## Why this shape

Research on 2026-11-16 (details and links in `PRIOR_ART.md`) found:

- Predicting trial success from genetic evidence is well covered.
- LLM forecasting with knowledge cutoffs is covered.
- An MCP server for current Open Targets data exists.
- Open Targets now ships a yearly timeseries inside its association tables
  (release 26.03 onward). This closed most of the gap we first thought was
  open: time-stamped evidence.

What we did not find:

- A check of that timeseries against the releases as actually published.
- An agent-facing tool that answers "as of this date".
- A CT Open entry that uses dated genetic evidence. CT Open's own baselines do
  not use Open Targets.

So the first deliverable is small and checkable (the audit), and the rest
builds on it.

## Milestones

- [x] **M0 Scaffold.** Package, store, as-of queries, audit, CLI, MCP tool,
      15 tests on synthetic tables. Done 2026-11-16.
- [x] **M1 First real data.** Done 2026-11-22: downloads, column names confirmed, ingest run. Download the newest release's
      `association_by_datatype_direct`, ingest genetics only, and confirm the
      assumptions listed in `DATA_NOTES.md`. Sanity-check a few textbook pairs
      (for example PCSK9 and hypercholesterolaemia) against the platform site.
- [ ] **M2 Archived releases.** Ingest two or three older releases spread over
      time (suggested: 21.11, 23.12, 24.09). Fix `schema.py` if their columns
      differ from what is assumed.
- [ ] **M3 Audit write-up.** Run `target-asof audit` for each archived release.
      Report, per datatype, how much of the reconstructed past was not in the
      release at the time. Publish as the first post on the site.
- [ ] **M4 Trials.**
  - [x] Link trials to target-disease pairs through Open Targets
        `clinical_report` and `drug_mechanism_of_action`. Evidence at trial
        start per link, with a flag for evidence that only exists in hindsight.
        Agent tool `trial_target_evidence`. Built 2026-11-16 on synthetic
        tables; column names still to be confirmed on real files.
  - [ ] Run on real data. First numbers: share of trials with genetic support
        at start, and share where support appeared only later.
  - [x] CT Open adapter (`ctopen.py`): safe loader, questions table,
        prediction writer, scorer checked against their script, and two
        baselines. Run on their real data 2026-11-16, see `RESULTS.md`.
  - [x] **Go/no-go number.** Done 2026-11-22: 7 to 10% of trials have
        genetic support at start, and they succeed more often (training odds
        ratio 1.95). Go, but genetics is one feature among several.
  - [x] Does the genetics baseline beat the answer-frequency baseline? Yes on
        weighted accuracy and macro-F1, not on cross-entropy. See `RESULTS.md`.
  - [x] Phase and comparator as features. Done 2026-11-23: strong inside
        training, no gain on Winter or Summer. See `RESULTS.md`.
  - [ ] Disease area and already-approved drugs as features (lower priority
        until training is selected like a live round).
  - [x] One command that builds an entry for any round
        (`scripts/make_entry.py`). Done 2026-11-23.
  - [ ] Match training selection to the live rounds (reporting bias,
        point 5). Now the main modelling step.
  - [ ] Widen disease matching to parent and child terms.
  - [x] One model combining support, trial age and the previous round's base
        rate, scored on both test sets. Done 2026-11-22 (`model.py`), see
        `RESULTS.md`. Consistent small gain on Summer, not significant.
  - [x] Repeat with today's evidence instead of evidence at start. Done
        2026-11-22: hindsight dilutes rather than inflates (odds ratio 1.95
        at start, 1.33 today, training).
  - [x] Validation split inside training, by time (Thomas, 2026-11-22).
        Use it for modelling choices; keep Summer 2025 for final checks.
  - [x] Weight trials equally when fitting. Tried 2026-11-22: no reliable
        gain, see `RESULTS.md`.
  - [ ] Check when each round's answers become public, so the "previous
        round" base rate is known to be available before the next deadline.
  - [x] (Tried 2026-11-22, no reliable gain, see `RESULTS.md`.)
        A decision rule for weighted accuracy (argmax collapses to one answer
        once base rates are shifted).
- [ ] **M5 Forecaster agent.** An agent with two tool sets: this project's
      as-of tool and an existing Open Targets MCP server for id lookup. All
      evidence masked to the trial's start date. Evaluate on CT Open's past
      benchmarks.
- [ ] **M6 Live entry.** Submit to the next CT Open quarterly round.

## First weekend (M1), step by step

1. `pip install -e ".[dev,mcp]"` and `pytest`.
2. `target-asof urls <newest release>` and check the folder size in a browser
   before downloading. Repeat with `--dataset clinical_report` and
   `--dataset drug_mechanism_of_action`.
3. Run the printed rsync command.
4. Open one part file in Python and print `df.dtypes` and one `timeseries`
   value. Compare with `DATA_NOTES.md` and correct the notes.
5. `target-asof ingest-timeseries ... --datatype genetic_association`.
6. `target-asof query` for three pairs you know well. Compare with the
   platform website.
7. `target-asof ingest-trials ...`, then `target-asof trial <NCT id>` for a
   trial you know, then `target-asof trial-features --out features.csv`.
8. Record what happened in `LOG.md`.

## CT Open, what is known so far

- Four rounds a year. Predictions must be in before the window opens:
  30 November (Winter), last day of February (Spring), 31 May (Summer),
  31 August (Fall). Late entries roll into the next round.
- Realistic first target: Spring Open, deadline end of February 2027. Winter's
  deadline is two weeks after this plan was written.
- Questions are per trial, outcome measure and study arms, keyed by NCT id.
  Three kinds: superiority (yes/no), comparative effect (better, worse, no
  difference), endpoint met (yes/no).
- Scored by macro-F1 and balanced accuracy.
- Trials are randomised controlled drug trials on ClinicalTrials.gov.
- Code: https://github.com/ClinicalTrial-OpenChallenge/CT_Open
- The repository (read 2026-11-16, last commit 2026-09-05) holds the training
  set, Winter 2025 and Summer 2025 benchmarks, the scoring script and the
  prediction format. Data licence CC BY 4.0, code Apache 2.0.
- Prediction format: a dict keyed by (nct id, endpoint string, question index)
  with values like `DECISION: (0.3, 0.7)` plus optional reasoning.
- Not in the repository: a question set for any live round, a website
  address, or how to submit. Ask the authors (UC San Diego, contacts on the
  paper) before planning around a live deadline.
- Today's language models were trained after the 2025 benchmarks read out, so
  LLM scores on them are contaminated. Classical models are not affected.

## Reporting bias: successful trials surface faster

CT Open only contains trials whose results became public in a window.
Positive results are announced sooner and more often, so each test window is
richer in successes (60 to 64%) than the training set (46%).

How we handle it:

1. **Predict the game as it is played.** Take base rates from the latest
   completed round. Tested 2026-11-22, see `RESULTS.md`.
2. **Use reporting behaviour as a feature** (to test): sponsor type, phase,
   and how long ago the trial finished. A trial that finished long ago and
   only reports now is plausibly more often negative.
3. **For the science question, use labels that do not depend on
   publication.** Open Targets has stop reasons and the stage each
   drug-disease pair reached, for all trials. Check that the genetics effect
   has the same direction on those labels as on CT Open's.
4. **Report odds ratios for genetic support.** If selection depends on the
   outcome alone, the odds ratio is unaffected even though base rates are
   not. It breaks only if genetically supported trials are reported at a
   different rate for the same outcome, which point 3 helps detect.
5. **Match the selection in training (Thomas's idea, 2026-11-22).** Keep only
   training trials whose results appeared within some months of completion,
   so training is selected the way test windows are. Needs each trial's
   completion date and first-results date. CT Open's training file has no
   dates (its test files do carry a publication date per source), so these
   must come from the ClinicalTrials.gov registry (AACT: primary completion
   date, results first posted). First check: does the positive share among
   fast-reporting training trials rise from 46% toward the 60 to 64% seen in
   test? That also tests the explanation itself.
6. **Later, if needed:** weight by the estimated chance of reporting, using
   all completed trials in `clinical_report` as the denominator.

## Open decisions

| Decision | Options | Status |
|---|---|---|
| Employer approval | Written confirmation that a personal project on public drug-target data is fine | Not yet asked. Do this before publishing. |
| Where the code lives | Local copy in `~/src/target-asof`; GitHub repo under `thomasae`, private at first | Local copy saved 2026-11-16. GitHub repo not created yet (account not connected to Claude). |
| Licence | MIT or Apache-2.0 for code | Undecided |
| Repository name | `target-asof` is a working name | Undecided |
| Store engine | SQLite now, DuckDB if tables get large | Decide after M1 sizes are known |
| LLM budget for M5 | CT Open's authors report agent runs above $1,000 in tokens for one model | Decide before M5 |

## Risks

- The audit may show the two histories agree closely. That is still a useful,
  publishable result, and M4 to M6 do not depend on it.
- Scoring methods changed between releases, so score values are not
  comparable across time. The audit compares presence and rank only.
- Trial linking leans on Open Targets' own extraction, which uses an LLM to
  read drugs and diseases out of trial records. Errors there carry through.
- Disease matching is exact. Genetic evidence often sits on a broader or
  narrower disease term than the trial's, so exact matching undercounts
  support. Fix later with indirect associations or ontology ancestors.
- A trial with several drugs and several diseases yields every combination,
  including pairs the trial was not really testing.
- CT Open asks about specific outcome measures and arms. Target-level genetic
  evidence says nothing about dose, design or comparator, so expect a modest
  gain at best.
