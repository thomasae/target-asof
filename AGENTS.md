# Notes for coding agents (and for picking this up after a break)

Read in this order: `README.md`, `docs/PLAN.md`, `docs/DATA_NOTES.md`,
the top entry of `docs/LOG.md`.

Rules for this repository
- Run `pytest` before and after any change. Add a test with each behaviour change.
- Never commit downloaded data or the SQLite store (`data/`, `*.sqlite`).
- When a real file contradicts `docs/DATA_NOTES.md`, fix the notes in the same
  change and move the row from "Assumed" to "Confirmed".
- Leakage rule: any feature used for a forecast must come from the store's
  as-of queries, never from current Open Targets scores.
- Add a dated entry to `docs/LOG.md` at the end of each session.
- Keep claims modest. State what was run and on what data.
- This is a personal project. Do not add anything from an employer's code,
  data or documents.

Environment
- Python 3.10+. `pip install -e ".[dev,mcp]"`.
- `pyarrow` is required for real data and was not available when the first
  version was written, so the parquet path is the least tested part.
