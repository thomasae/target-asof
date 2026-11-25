# target-asof

What did the public evidence say about a drug target on a given date?

Forecasts of drug or trial success are only believable if the forecaster saw
nothing from the future. This project builds a small, queryable record of
target-disease evidence over time from the Open Targets Platform, checks how
trustworthy that record is, and exposes it to AI agents.

Status: early. The CT Open side has been run on real data (see
`docs/RESULTS.md`). The Open Targets side is tested on synthetic tables only
and has not yet been run on real data. See `docs/PLAN.md` for what comes next.

## Two histories

| | Reconstructed | Archived |
|---|---|---|
| Source | The yearly timeseries Open Targets embeds in its association tables (release 26.03 onward) | Past Open Targets releases, as they were published |
| How it is made | Today's evidence, placed in time by the date on each piece of evidence | A snapshot of what the platform showed at the time |
| Cost | One download | One download per release, with schema changes between them |
| Risk | Hindsight: today's methods and mappings applied to the past | None, but coarse (a few releases a year) |

The first question this project answers is how far those two disagree. If the
reconstructed history credits the past with knowledge the platform did not
have, forecasts tested on it look better than they are.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,mcp]"
pytest                                   # tests on synthetic data

# 1. Reconstructed history, from a recent release (26.03 or later)
target-asof urls 26.09                   # prints the download command
#    run the printed rsync command, then:
target-asof ingest-timeseries data/26.09/association_by_datatype_direct \
    --release 26.09 --datatype genetic_association

# 2. One archived release, as published
target-asof urls 23.12
target-asof ingest-release data/23.12/association_by_datatype_direct \
    --release 23.12 --datatype genetic_association

# 3. Ask
target-asof query --target ENSG00000169174 --disease <disease id> --date 2015-06-30
target-asof audit --release 23.12

# 4. Trials: link each trial to its drug targets and diseases
target-asof urls 26.09 --dataset clinical_report
target-asof urls 26.09 --dataset drug_mechanism_of_action
target-asof ingest-trials --reports data/26.09/clinical_report \
    --moa data/26.09/drug_mechanism_of_action --release 26.09
target-asof trial NCT01234567            # evidence that existed when it started
target-asof trial-features --out features.csv

# 5. CT Open: clone their repository next to this one, then
CT=../CT_Open/datasets
target-asof ctopen-summary $CT/Winter_2025.pickle
target-asof ctopen-baseline --train $CT/Train_2025_part1.pickle \
    --train $CT/Train_2025_part2.pickle --train $CT/Train_2025_part3.pickle \
    --test $CT/Winter_2025.pickle --genetics --out winter_predictions.pickle
```

For agents:

```bash
TARGET_ASOF_DB=target_asof.sqlite python -m target_asof.mcp_server
```

This serves two tools: `target_evidence_as_of(target_id, disease_id, date)` and
`trial_target_evidence(nct_id)`, which looks up a trial's targets and returns
the genetic evidence as it stood when the trial started.

## Layout

```
src/target_asof/
  releases.py    release names, dates, download paths
  schema.py      maps each release's columns to one shape
  timeseries.py  unpacks the embedded yearly history
  io.py          reads parquet or JSON lines, one file at a time
  store.py       SQLite store and the as-of queries
  ingest.py      loads downloaded folders into the store
  audit.py       reconstructed versus archived
  trials.py      links trials to target-disease pairs, evidence at trial start
  ctopen.py      reads CT Open benchmarks, writes predictions, scores, baselines
  registry.py    ClinicalTrials.gov records for CT Open trials
  regfeat.py     features from the registry record and the question
  entry.py       the model behind a live CT Open entry
  history.py     a drug's earlier trials, reporting delay
  extras.py      genetic support by data source and through related disease terms
  forest.py      random forest scorer (needs scikit-learn)
  textfeat.py    text features for the entry model (needs scikit-learn)
  llm.py         minimal client for the Anthropic Messages API
  trialagent.py  language-model step for a live round: prompt, reply, combination
  cli.py         command line
  mcp_server.py  the agent-facing tool
tests/           synthetic tables shaped like the real schemas
docs/
  PLAN.md        roadmap, decisions, next steps
  PRIOR_ART.md   what already exists and how this differs
  DATA_NOTES.md  what is verified about the data and what is assumed
  RESULTS.md     numbers from real data, with how they were produced
  LOG.md         dated record of work sessions
site/            personal website draft (separate from the package)
```

## Data and credit

All data comes from the [Open Targets Platform](https://platform.opentargets.org/).
No data is stored in this repository. This is an independent personal project,
built on personal time and equipment, and is not affiliated with any employer.
