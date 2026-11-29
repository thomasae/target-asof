# Work log

Newest first. One entry per session: what was done, what was learned, what is next.

## 2026-11-29 (with Claude)

Done
- Thomas's full Winter run finished (4,170 calls). Built and validated the
  entry; registry status fetched again (same 19 stopped trials);
  `registry_now.py` now copes with a trial id the registry renamed.
- `run_agent.py --build --keep-share`: same count of a) as the text entry
  per question type and kind of trial. Built for Winter and for the Summer
  check. 110 tests pass.

Learned
- On Winter the language model gives lower chances the more questions a
  trial has; the fitted model does not. The Summer check had few questions
  per trial, so it did not test this. The plain build cuts superiority a)
  from 37% to 22%.

- Past rounds show no general drop in a) for trials with many outcomes,
  so `--build --keep-share-by-size` also keeps the a) count within bands
  of questions per trial. Recommended entry:
  `entries/winter-2027-agent-kind/entry-keep-share-size.json`.

Next
- Thomas chooses the entry to upload before 1 December. Nothing uploaded.

## 2026-11-28 (with Claude)

Done
- Scored Thomas's Summer 2026 run of the prompt with rates by kind of
  trial (`--check-round --kind-rates`, 115 calls). See `RESULTS.md`.

Learned
- The new prompt removes most of the wrong a)-to-b) changes in industry
  phase 3 trials (11 answers differ there, 10 right with the new prompt)
  and changes almost nothing elsewhere. Not clear of zero against the
  first prompt; clear of zero against the text entry.

Next
- Thomas runs the full Winter round with the new prompt:
  `run_agent.py --select likely --limit 0 --kind-rates` (4,170 calls).
  Then build with `--kind-rates --build --text-only ComparativeEffect
  --registry-now data/derived/registry_now_winter27.json`, validate, record
  the hash. Nothing uploaded.

## 2026-11-27 (with Claude)

Done
- Thomas ran the language-model step on the 600 trials most likely to be
  scored (731 new calls). `run_agent.py --build --text-only` added;
  `entries/winter-2027-agent/entry.json` rebuilt and checked. Not uploaded.
- Split the Summer 2026 check by sponsor and phase (`RESULTS.md`).

- `run_agent.py --kind-rates`: the prompt also states the answer rates of
  past trials of the same kind (sponsor and phase), since superiority
  rates run from 38% to 81% across the four kinds. Replies go to their
  own folder (`<out>-kind`). The prompt without the option is unchanged.
  108 tests pass. Not run with a model yet; to be tried on Summer 2026
  first.

- `scripts/registry_now.py`: today's registry status of the Winter trials.
  19 were stopped since the question file. `run_agent.py --build
  --registry-now` never answers a) for those (41 answers). See `RESULTS.md`.

Learned
- The check's gain came from trials that are not industry phase 3. The
  Winter run covered industry phase 3 first, where the check shows no gain.

Next
- Thomas decides: extend the run to the other trials, and which entry to
  upload before 1 December.

## 2026-11-26 (with Claude)

Done
- Language-model pilot run by Thomas on the Mac: 100 Winter 2027 trials,
  `claude-sonnet-5-5`, no search, 120 calls (long trials split in chunks),
  1,469 questions. 636,982 input and 81,541 output tokens, about twice the
  input estimate in `PLAN.md` (the similar-trials block was added after it).
- 5 of 120 replies had small JSON slips in the free-text `view` field (a
  comma before the closing brace, or a missing closing quote). The answers
  were intact. `trialagent.parse_reply` now repairs these two slips only;
  the probabilities are still checked strictly. `run_agent.py --build`
  parses saved replies again if they were unusable at run time. All 120
  replies are now usable. 104 tests pass on the Mac (scikit-learn now
  installed in `.venv` with `uv pip`, so none are skipped).
- No reply said it knows the trial's result.
- Checklist across the 100 trials: drug known 79, approved for some use 49,
  earlier efficacy in the same condition 36 (unknown 36), mechanism
  validated 44, new form of a known drug 11, objective primary outcome 37;
  comparator placebo 57, active 30, dose 8, none 5.
- Built `entries/winter-2027-agent/` with `--build` (weight 0.5, max shift
  1.0, text entry's thresholds). It changes 241 of the 1,469 answers for
  the pilot trials (Endpoint 158, Superiority 56, three-way 27); the other
  answers are the text entry's. Not uploaded.

Learned
- The change to 16% of the pilot trials' answers cannot be validated
  before the round reads out. Which entry to submit is a judgment call.

Later the same day
- Read ct-open.net's instructions: an entry is the answers file only (JSON,
  up to 5 MB, latest upload counts). No code or method is asked for.
- Looked at which trials were scored in three past rounds (`RESULTS.md`).
  New `trialagent.readout_weight` and `run_agent.py --select likely`: all
  trials, the kinds scored most often first, so `--limit` is a budget.
  107 tests pass on the Mac. Not run with a model.
- The Summer 2026 check (`scripts/agent_check.py`) is prepared, not run.
- `text_entry.py --without-genetics` and the twin entry
  `entries/winter-2027-text-no-genetics/` (970 answers differ from the
  text entry). Planned comparison written into `PLAN.md`, hashes in
  `RESULTS.md`. Not for upload.

- Evening: committed and pushed (branch `agent-likely-readout`). Thomas ran
  the Summer 2026 check, 115 calls. The language-model step is not worse
  than the text entry there: better on superiority, slightly worse on
  endpoint answers, not clear of zero overall. See `RESULTS.md`.

Next
- Thomas decides which entry to upload before 1 December: the text entry
  (validated on past rounds) or the agent entry (untested, capped).
- After Winter 2027 reads out: item 3c in `PLAN.md`.

## 2026-11-24 (with Claude)

Done
- Thomas downloaded `disease` and `association_by_datasource_direct`
  (26.09) and ran `scripts/ingest_extras.py`. Column names confirmed, see
  `DATA_NOTES.md`.
- Ran sections 5c and 5d of `scripts/feature_additions.py`: genetic support
  by evidence source, and through parent and child disease terms. No gain
  from either. Not adopted.
- `forest.py` and `scripts/forest_check.py`: random forest and its average
  with the logistic regression, run in Claude's workspace (scikit-learn is
  not in the shell on the Mac). The average now means the mean of the two
  chances, not of ranks.
- Thomas chose the average. Summer 2026 scored once for it: same ranking
  as the logistic regression (AUC 0.846 and 0.776 against 0.853 and 0.763),
  much worse macro-F1 (50.7 against 66.4 mean). Entry not rebuilt; it stays
  the logistic regression one. Not uploaded.
- Later the same day. Thomas sent the Winter 2025 leaderboard and the
  site's scoring text: three-way questions are scored in two classes.
  `ctopen.score_choices` and `entry_checks.py` changed to match; yesterday's
  three-way numbers were three-class and not comparable.
- `textfeat.py`, `scripts/export_tables.py`, `scripts/text_check.py`,
  `scripts/text_entry.py`: four text features (outcome measure, title,
  conditions, summary). Clear gain on held-out training and on Winter 2025.
- Answer rule changed to "above the share of a) in the fitting data". The
  rule from yesterday was the worst of three on Winter 2025.
- Summer 2026 scored once for the new model: endpoint 86.3, superiority
  69.2, three-way 44.0 macro-F1 (balanced accuracy 88.1, 69.4, 80.8).
- Built `entries/winter-2027-text/entry.json` next to the first entry. Not
  uploaded.
- 95 tests pass in Claude's workspace (10 of them need scikit-learn).
- Evening: three-way cut set to 0.5 and the text entry rebuilt. Agent
  pilot by hand on 12 Winter 2027 trials: no trial's own result found with
  one search each; indirect signals (follow-on trials, earlier-phase
  results) for 4. See `RESULTS.md`.
- Language-model step built, not yet run with a model: `llm.py` (Anthropic
  Messages API, standard library only), `trialagent.py` (one call per
  trial for all its questions, no web search, reply parsing, capped
  combination with the fitted score), `scripts/run_agent.py` (dry run,
  resumable run, `--build` for an entry). Tested with a fake model; 101
  tests pass in Claude's workspace. Thomas chose: Anthropic API, a pilot
  of 100 trials first, no search first.
- Night: read CT Open's retrieval prompts (`evaluations/` in their
  repository): trial record, drug mechanism, similar earlier trials.
  `scripts/similar_trials.py` builds the similar-trials block for our
  prompt. As a plain feature it does not help (see `RESULTS.md`).
- The prompt now also asks for a fixed checklist of seven facts per trial
  (`trialagent.CHECKLIST`), saved with every reply, so each item can be
  tested as a feature once Winter 2027 results exist. 103 tests pass in
  Claude's workspace. The pilot has not been run: it needs Thomas's API key.

Learned
- Text was the missing piece, not the model class: it carries disease area
  and kind of endpoint.
- I chose yesterday's rule on the wrong scoring and on the idea that the
  share of a) answers should match the live round. For balanced accuracy
  that idea is wrong.
- On a round of about 100 trials, macro-F1 swings by tens of points with
  where a threshold falls among a few trials. The entry's score will be
  noisy for the same reason.
- None of five additions after the first entry (drug history, training
  selection, genetics by source, wider disease matching, random forest)
  improved it. The limit is not the model class or the genetics detail.

Not done, and why
- Direction of effect: not coded. Needs the `evidence` dataset.
- The audit against archived releases: downloads not made.
- The language-model step: not started.

Next
- See "Next steps" in `PLAN.md`.

## 2026-11-23, evening (with Claude)

Done
- `entry.py`: the entry model. One score per question (chance that option
  a) is right), thresholds taken from recent rounds, never answers
  "treatment worse". The three-way score is fitted together with
  superiority questions. 12 tests.
- `scripts/entry_checks.py`: decision rules, the model without the
  industry feature, and live-style rounds added to training, each on
  held-out training and Winter 2025. Results in `RESULTS.md`.
- `scripts/make_entry.py` now builds the registry model by default and
  reads a live round's auxiliary file. The earlier model is `--model simple`.
- Built `entries/winter-2027/entry.json` (50,363 questions, 3,419 trials).
  Checked against the question file: same ids, one valid letter each. Not
  uploaded.
- Summer 2026 scored once for this model: macro-F1 82.9 endpoint, 66.8
  superiority, 49.4 three-way (equal to the majority answer there).
- After the entry, two additions tried with `scripts/feature_additions.py`
  and `history.py`: drug history, and training selected by reporting delay.
  Neither helped; the entry is unchanged.
- `extras.py`, `scripts/ingest_extras.py`, `scripts/download_extras.sh`:
  genetic support by evidence source and through parent and child disease
  terms. Tested on synthetic tables only; they need two downloads.
- 85 tests pass in Claude's workspace (Python 3.13, pandas 3.0). The shell
  on the Mac has no pytest. Please rerun `pytest` in the uv environment.

- Late: `scripts/forest_check.py`, a random forest against the entry's
  logistic regression. Run in Claude's workspace (scikit-learn there, not
  in the shell on the Mac). Ahead everywhere, clearly nowhere. See
  `RESULTS.md`. The entry is unchanged until Thomas decides.

Learned
- Answer frequencies differ so much between training and live rounds that
  a threshold has to come from live rounds. For three-way questions that
  threshold rests on 8 "treatment won" answers in three rounds.
- The industry-sponsor feature is needed (clear loss without it on held-out
  training) and decides most answers in the Winter 2027 entry.
- Adding the three live-style rounds to training changes little either way.
- Training trials that posted results quickly are not more often positive.
  The reporting-bias explanation is not supported by registry dates.

Not done, and why
- Genetics by evidence source and parent and child disease matching: not
  run on real data. The downloads and the parquet ingest have to run on
  the Mac outside Claude's shell.
- Direction of effect: not coded. Needs the `evidence` dataset; its columns
  have to be looked at first.
- The audit against archived releases: downloads not made. Commands are in
  `PLAN.md`, "Next steps".
- The language-model step: not started.

Next
- See "Next steps" in `PLAN.md`.

## 2026-11-23 (with Claude)

Done
- Saved `agent.py`, its tests and yesterday's doc updates to the repository.
- New `features.py`: phase and comparator features, one `build` call that
  attaches every feature to a round's questions, with a CSV cache per Open
  Targets release (`data/derived/trial_features_26.09.csv`).
- `ctopen.questions` accepts a round without answers.
- `model.design` knows phase and comparator features.
- New `scripts/feature_check.py` (feature choice on held-out training) and
  `scripts/make_entry.py` (one command for any round: features, fit,
  base-rate shift, prediction file, readable CSV, manifest; scores the
  round if it has answers). It reproduces the earlier Summer 2025 numbers
  for support + age exactly.
- 54 tests pass in Claude's workspace. Please rerun `pytest` in the uv
  environment.
- ct-open.net is live: Winter 2027 is open until 1 December 2026, entries are
  JSON with one letter per question. Thomas downloaded the Winter 2027
  questions and auxiliary file and the Summer 2026 benchmark to
  `../CT_Open/live`.
- `ctopen.load_live`, `live_questions`, `write_choices`, `score_choices`;
  `features.build_live`; `model.choose`. `make_entry.py` now reads a live
  JSON question file and writes `entry.json`. 59 tests pass in Claude's
  workspace.
- Compared hard-choice scores with CT Open's leaderboard: well below their
  traditional baselines. See `RESULTS.md`.
- Thomas: do not upload any entry without telling him first.
- `registry.py` and `scripts/fetch_registry.py`: Thomas downloaded 7,961
  registry records. `regfeat.py` and `scripts/registry_check.py`: registry,
  question and genetics features. Two-option questions now score at the
  level of CT Open's traditional baselines. See `RESULTS.md`.
- Still to do for an entry: use these features in `make_entry.py` with the
  Winter 2027 auxiliary file, and a rule for three-way questions.

Learned
- Phase helps a lot inside the training set and not at all on Winter or
  Summer. See `RESULTS.md`. The limit is how the training set was selected,
  not the number of features.

Not done, and why
- Phase for trials without a drug-to-target link (31% of training, 44% of
  Winter). Needs the `clinical_report` parquet read directly, and the shell
  Claude uses on the Mac has no pyarrow.
- Therapeutic area. Needs the Open Targets `disease` dataset (not
  downloaded).

Next (decided with Thomas, end of 2026-11-23)
- Thomas: run `pytest` in the uv environment, commit and push. Create the
  ct-open.net account. Get employer approval before any upload.
- Entry for Winter 2027 (deadline 1 December 2026). Do not upload without
  telling Thomas first.
  1. A rule for three-way questions (currently worse than always answering
     "no difference").
  2. Use the registry features in `make_entry.py`, reading the Winter 2027
     auxiliary file (`../CT_Open/live/winter_2027_auxiliary.json`).
  3. Checks on held-out training and Winter 2025 only: the model without
     the industry feature; adding Winter 2025, Summer 2025 and Summer 2026
     to the training data for the final fit.
  4. Build `entries/winter-2027/entry.json` for Thomas to review. Then stop
     tuning the model.
- After the entry: genetics split by evidence source and by direction of
  effect; disease matching through parent and child terms; "has this drug
  succeeded before" from the store's trial links; training selected like a
  live round, using completion and results dates now in the registry
  records. Then the M2/M3 audit and the language-model step.

## 2026-11-22, late (with Claude)

Done
- `model.py`: `sample_weight` in `fit_softmax`, `trial_weights`,
  `fit(weighting="trial")`, `balanced_confidences`. 5 new tests.
- `scripts/trial_weighting.py`: weighting and decision-rule comparison.
  Results in `RESULTS.md`.
- New `agent.py` and `tests/test_agent.py` (7 tests): dossier built from a
  whitelist of CT Open fields, prompt, reply parser, and `combine` (runs
  averaged in log space, no-evidence replies ignored, move from the prior
  capped). It calls no language model yet.
- Read the CT Open paper's baselines and Metaculus bot write-ups: no method
  wins across question types, their agent cost over $1,000 and was mixed,
  winning forecasting bots aggregate several runs and recalibrate.
- 46 tests pass in Claude's workspace (the shell on the Mac has no pytest).
  Please rerun `pytest` in the uv environment.

Learned
- Trial weighting and the balanced decision rule do not help reliably.
- The model is limited by its features, not by how it is fitted.

Not done, and why
- The agent has not been run with a language model.
- Prior-art notes not yet added to `PRIOR_ART.md`.

Next
- Add phase and disease area from `clinical_report` as model features.
- Connect a language model with search to `agent.forecast`, try 20 Winter
  questions, read the replies by hand. Scores on 2025 rounds are contaminated
  for current models, so this checks behaviour, not accuracy.
- Email the CT Open authors about the Winter Open (deadline 30 November).

## 2026-11-22, evening (with Claude)

Done
- `genetic_support` now also returns `support_today` (today's evidence, for
  the hindsight comparison only; never a forecasting feature).
- New `model.py`: per-question-type multinomial logistic regression in
  numpy, with prior shift to another round's answer frequencies.
- New `scripts/combined_model.py`: hindsight tables, model variants on both
  test sets, trial-level bootstrap, coefficients. Results in `RESULTS.md`.
- Thomas's idea: a validation split inside training (latest fifth of
  trials held out). `model.time_split`, `model.auc`,
  `scripts/validation_split.py`. Genetics holds up on later trials at trial
  level; at question level it is diluted by trials with many questions.
- 34 tests pass (8 new). Run in Claude's workspace because the shell on the
  Mac has no pytest; please rerun `pytest` in the uv environment.

Learned
- Hindsight weakens the genetics signal instead of inflating it.
- The previous round's base rate matters most. Support and trial age add a
  small, consistent, not yet significant gain on top. Best variant: fit on
  the previous round.

Next
- Weight trials equally when fitting, check on the held-out split.
- Adjust for phase, disease area, approved drugs (needs fields from
  `clinical_report`).
- Find out when CT Open round answers are released.
- M2/M3: the archived-release audit, which also tests the at-start numbers.
- Email the CT Open authors. Commit and push.

## 2026-11-22 (with Claude)

Done
- Thomas set up Python with uv (the old Intel Anaconda and git on this Mac do
  not run on Apple silicon), downloaded the three 26.09 datasets, and pushed
  the first commit to github.com/thomasae/target-asof.
- Confirmed the real column names from the files. One bug found and fixed:
  trial ids are lowercase in `clinical_report`.
- Tested base rates from the previous CT Open round. See `RESULTS.md`.
- Wrote down how to handle reporting bias, in `PLAN.md`.

Later the same day
- Thomas ran the ingest and the genetics baseline. Claude ran the deeper
  analysis on the store: coverage, success by support, odds ratios. All in
  `RESULTS.md`, reproducible with `scripts/first_findings.py`.
- Compared training and test sets by source, era and trial age.
- Thomas's idea, recorded in `PLAN.md`: select training trials the way test
  windows do, by time from completion to results.

Next
- Pick up from the unchecked M4 items in `PLAN.md`. Suggested first: the
  hindsight comparison and the combined model.
- Email the CT Open authors.
- Commit and push.

## 2026-11-16, third session (with Claude)

Done
- Cloned CT Open's public repository and read its README and scoring script.
- Built `ctopen.py`: a loader that refuses any pickle containing code, a
  questions table, prediction formatting, a scorer, an answer-frequency
  baseline and a genetics baseline. Commands `ctopen-summary` and
  `ctopen-baseline`.
- First real numbers, in `RESULTS.md`: the answer-frequency baseline on Winter
  2025 and Summer 2025. Scorer matches CT Open's own function exactly.
- Noticed the answer balance shifts between training (46% positive) and the
  test sets (60 to 64%).
- 26 tests pass.

Not done, and why
- The genetics baseline has only run on synthetic data. It needs the Open
  Targets download.
- No live-round entry path found. Needs an email to the CT Open authors.

Next
- On the Mac: Open Targets downloads, then `ctopen-baseline --genetics` for
  the go/no-go number.
- Email the CT Open authors about live rounds.

## 2026-11-16, second session (with Claude)

Done
- Saved the project to `~/src/target-asof` on the Mac.
- Read up on CT Open (rounds, deadlines, question types, metrics) and on Open
  Targets' `clinical_report` dataset. Notes in `PLAN.md` and `DATA_NOTES.md`.
- Built trial linking (`trials.py`): trial to drug to target, trial to disease,
  evidence at trial start, and a flag for evidence that only exists in
  hindsight. New commands `ingest-trials`, `trial`, `trial-features`. New
  agent tool `trial_target_evidence`.
- 20 tests pass on synthetic tables.

Not done, and why
- Still no real data. Neither Claude's workspace nor its sandbox on the Mac
  can reach the Open Targets servers.
- CT Open's website, question files and submission format not found yet. Its
  GitHub repository could not be opened from Claude's side.
- GitHub repository not created: the account is not connected to Claude.

Next
- Run the "First weekend" steps in `PLAN.md` in a normal terminal.
- Read the CT Open repository README and fill the gaps in `PLAN.md`.

## 2026-11-16 (with Claude)

Done
- Checked existing work on trial forecasting, target evidence, agent tooling.
  Results in `PRIOR_ART.md`.
- Found that Open Targets now embeds a yearly timeseries in its association
  tables. Changed the plan from "rebuild history from archived releases" to
  "use the timeseries, and audit it against archived releases".
- Built M0: package, SQLite store, as-of queries, audit, CLI, MCP tool.
- 15 tests pass on synthetic tables (Python 3.13, pandas 3.0).

Not done, and why
- No real data touched. The build environment could not reach the Open
  Targets servers and had no parquet reader installed.
- Parquet reading (`io.py`) is therefore untested. JSON lines reading is tested.
- The MCP server was checked to start and list its tool under mcp 2.3. Not
  yet called from a real agent.

Next
- M1 in `PLAN.md`: first real download, verify `DATA_NOTES.md` assumptions.
- Decide where the repository lives and ask for employer approval.
