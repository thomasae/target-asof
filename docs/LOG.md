# Work log

Newest first. One entry per session: what was done, what was learned, what is next.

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
