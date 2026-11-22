"""Command line: urls, ingest-timeseries, ingest-release, ingest-trials, query, audit, trial, trial-features, ctopen-summary, ctopen-baseline."""

from __future__ import annotations

import datetime as dt

import click

from . import audit as audit_mod
from . import ctopen, ingest, releases, trials
from .store import Store

DB_OPTION = click.option(
    "--db", default="target_asof.sqlite", show_default=True, help="Path to the SQLite store."
)
DATATYPE_OPTION = click.option(
    "--datatype",
    "datatypes",
    multiple=True,
    help="Keep only this datatype, e.g. genetic_association. Repeat for several. Default: all.",
)


@click.group()
def main() -> None:
    """What did the public evidence say about a drug target on a given date?"""


@main.command()
@click.argument("release")
@click.option("--dataset", default="association_by_datatype_direct", show_default=True)
@click.option("--dest", default="data", show_default=True)
def urls(release: str, dataset: str, dest: str) -> None:
    """Print where a release's dataset lives and the command to download it."""
    click.echo(f"Browse:   {releases.dataset_url(release, dataset)}")
    click.echo(f"Download: {releases.rsync_command(release, dataset, dest)}")


@main.command("ingest-timeseries")
@click.argument("path", type=click.Path(exists=True))
@click.option("--release", required=True, help="Release the folder came from, e.g. 26.09.")
@DATATYPE_OPTION
@DB_OPTION
def ingest_timeseries_cmd(path: str, release: str, datatypes: tuple[str, ...], db: str) -> None:
    """Load the reconstructed yearly history (needs a 26.03+ release)."""
    store = Store(db)
    rows = ingest.ingest_timeseries(store, path, release, datatypes)
    click.echo(f"Loaded {rows:,} reconstructed rows from release {release} into {db}")


@main.command("ingest-release")
@click.argument("path", type=click.Path(exists=True))
@click.option("--release", required=True, help="Release the folder came from, e.g. 23.12.")
@DATATYPE_OPTION
@DB_OPTION
def ingest_release_cmd(path: str, release: str, datatypes: tuple[str, ...], db: str) -> None:
    """Load one archived release exactly as it was published."""
    store = Store(db)
    rows = ingest.ingest_release(store, path, release, datatypes)
    click.echo(
        f"Loaded {rows:,} archived rows from release {release} "
        f"(public from {releases.available_date(release)}) into {db}"
    )


@main.command()
@click.option("--target", required=True, help="Ensembl gene id, e.g. ENSG00000169174.")
@click.option("--disease", required=True, help="Disease id, e.g. EFO_0004911.")
@click.option("--date", "as_of", required=True, type=click.DateTime(["%Y-%m-%d"]))
@DB_OPTION
def query(target: str, disease: str, as_of: dt.datetime, db: str) -> None:
    """Show both histories for one target-disease pair as of a date."""
    store = Store(db)
    day = as_of.date()
    click.echo(f"Evidence for {target} / {disease} as of {day}\n")
    click.echo("Reconstructed (Open Targets timeseries, last full year before the date):")
    click.echo(_show(store.reconstructed_as_of(target, disease, day)))
    click.echo("\nArchived (latest release public on the date):")
    click.echo(_show(store.archived_as_of(target, disease, day)))


@main.command()
@click.option("--release", required=True, help="An archived release already ingested.")
@DB_OPTION
def audit(release: str, db: str) -> None:
    """Compare an archived release with the reconstructed history for the same moment."""
    store = Store(db)
    click.echo(audit_mod.compare(store, release).to_string(index=False))


@main.command("ingest-trials")
@click.option("--reports", required=True, type=click.Path(exists=True),
              help="Downloaded clinical_report folder.")
@click.option("--moa", required=True, type=click.Path(exists=True),
              help="Downloaded drug_mechanism_of_action folder.")
@click.option("--release", required=True, help="Release both folders came from, e.g. 26.09.")
@DB_OPTION
def ingest_trials_cmd(reports: str, moa: str, release: str, db: str) -> None:
    """Link trials to target-disease pairs through their drugs."""
    store = Store(db)
    rows = ingest.ingest_trials(store, reports, moa, release)
    n_trials = store.con.execute("SELECT COUNT(DISTINCT nct_id) FROM trial_links").fetchone()[0]
    click.echo(f"Stored {rows:,} trial-target-disease links covering {n_trials:,} trials in {db}")


@main.command()
@click.argument("nct_id")
@click.option("--datatype", default="genetic_association", show_default=True)
@DB_OPTION
def trial(nct_id: str, datatype: str, db: str) -> None:
    """Show a trial's targets and the evidence that existed when it started."""
    store = Store(db)
    links = store.trial_links(nct_id)
    if links.empty:
        raise click.ClickException(f"{nct_id} is not in the store (or none of its drugs has a known target).")
    table = trials.features(store, links, datatype)
    cols = ["nct_id", "trial_start_date", "drug_id", "target_id", "disease_id",
            "asof_score", "asof_year", "current_score", "known_at_start", "hindsight_only"]
    click.echo(table[cols].to_string(index=False))


@main.command("trial-features")
@click.option("--out", required=True, type=click.Path(), help="CSV file to write.")
@click.option("--datatype", default="genetic_association", show_default=True)
@DB_OPTION
def trial_features(out: str, datatype: str, db: str) -> None:
    """Write evidence-at-start features for every linked trial, plus a leakage summary."""
    store = Store(db)
    table = trials.features(store, store.trial_links(), datatype)
    table.to_csv(out, index=False)
    dated = table[table["known_at_start"].notna()]
    click.echo(f"Wrote {len(table):,} rows to {out}")
    click.echo(f"Rows with a start date: {len(dated):,}")
    if len(dated):
        click.echo(f"  {datatype} evidence known at trial start: {int(dated['known_at_start'].sum()):,}")
        click.echo(f"  evidence only in hindsight: {int(dated['hindsight_only'].sum()):,}")


@main.command("ctopen-summary")
@click.argument("files", nargs=-1, required=True, type=click.Path(exists=True))
def ctopen_summary(files: tuple[str, ...]) -> None:
    """Count trials, questions and answers in CT Open benchmark files (parts are merged)."""
    table = ctopen.questions(ctopen.load(*files))
    click.echo(f"Trials: {table['nct_id'].nunique():,}   Questions: {len(table):,}\n")
    counts = table.groupby(["category", "answer_idx"]).size().unstack(fill_value=0)
    click.echo("Correct answer position by question type (position 0 is the positive outcome):")
    click.echo(counts.to_string())


@main.command("ctopen-baseline")
@click.option("--train", "train_files", multiple=True, required=True, type=click.Path(exists=True),
              help="CT Open training file. Repeat for each part.")
@click.option("--test", "test_file", required=True, type=click.Path(exists=True))
@click.option("--genetics", is_flag=True,
              help="Also score the baseline that splits by genetic support at trial start (needs --db).")
@click.option("--out", type=click.Path(), help="Write the last baseline's predictions here.")
@DB_OPTION
def ctopen_baseline(train_files, test_file, genetics, out, db) -> None:
    """Score simple baselines on a CT Open benchmark."""
    train, test = ctopen.load(*train_files), ctopen.load(test_file)
    predictions = ctopen.prior_baseline(train, test)
    _print_scores("Answer frequencies only", ctopen.score(predictions, test))
    if genetics:
        store = Store(db)
        support = ctopen.genetic_support(store, ctopen.questions(test)["nct_id"])
        click.echo("Test trials by genetic support at start: "
                   + ", ".join(f"{k} {v}" for k, v in support["support"].value_counts().items()))
        predictions = ctopen.genetics_baseline(train, test, store)
        _print_scores("Split by genetic support at trial start", ctopen.score(predictions, test))
    if out:
        ctopen.write_predictions(predictions, out)
        click.echo(f"Wrote {len(predictions):,} predictions to {out}")


def _print_scores(title: str, scores: dict) -> None:
    click.echo(f"\n{title}")
    for name, values in scores.items():
        n = f"  n={values['n']}" if "n" in values else ""
        click.echo(
            f"  {name:<18} weighted acc {values['Weighted_Accuracy']:.4f}   "
            f"macro-F1 {values['Macro-F1']:.4f}   cross-entropy {values['Cross_Entropy']:.4f}{n}"
        )


def _show(frame) -> str:
    return frame.to_string(index=False) if len(frame) else "  (nothing on record)"


if __name__ == "__main__":
    main()
