"""Genetic support split by evidence source, and widened to parent and child disease terms.

Both need tables the first ingest did not load. `scripts/ingest_extras.py`
loads them (it needs pyarrow, so it runs in the project's own environment):

    reconstructed_source   the yearly timeseries of `association_by_datasource_direct`
                           (release 26.03 onward), one row per target, disease,
                           data source and year. Same idea as `reconstructed`,
                           which holds the by-datatype table.
    disease_parents        one row per (disease, direct parent) from the `disease`
                           dataset.

Features, per trial, all as of the trial's start (last full year before it,
`timeseries.safe_year`), all from the reconstructed record:

    g_gwas, g_burden, g_curated     support from GWAS credible sets, from rare-variant
                                    burden tests, from curated Mendelian sources
    g_support_parent                no support on the trial's own disease term, but on a
    g_support_child                 direct parent term / a direct child term

Column names in the real files have not been seen first-hand (docs/DATA_NOTES.md).
The loaders fail loudly on anything unexpected.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import timeseries
from .io import iter_tables
from .schema import SchemaError
from .store import Store

SOURCE_GROUPS = {
    "g_gwas": ["gwas_credible_sets", "ot_genetics_portal"],
    "g_burden": ["gene_burden"],
    "g_curated": ["eva", "genomics_england", "gene2phenotype", "uniprot_literature", "uniprot_variants",
                  "orphanet", "clingen"],
}
GENETIC_SOURCES = sorted(s for group in SOURCE_GROUPS.values() for s in group)
BY_SOURCE = list(SOURCE_GROUPS)
RELATED = ["g_support_parent", "g_support_child"]

DDL = """
CREATE TABLE IF NOT EXISTS reconstructed_source (
    source_release TEXT NOT NULL, target_id TEXT NOT NULL, disease_id TEXT NOT NULL,
    datasource TEXT NOT NULL, year INTEGER NOT NULL, score REAL
);
CREATE INDEX IF NOT EXISTS ix_reconstructed_source_pair ON reconstructed_source (target_id, disease_id, datasource, year);
CREATE TABLE IF NOT EXISTS disease_parents (
    source_release TEXT NOT NULL, disease_id TEXT NOT NULL, parent_id TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_disease_parents_child ON disease_parents (disease_id);
CREATE INDEX IF NOT EXISTS ix_disease_parents_parent ON disease_parents (parent_id);
"""


def has_table(store: Store, name: str) -> bool:
    row = store.con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone()
    return row is not None and store.con.execute(f"SELECT 1 FROM {name} LIMIT 1").fetchone() is not None


# ---- loading (needs pyarrow for real files) -----------------------------------

def ingest_by_source(store: Store, path: str | Path, release: str, sources: list[str] = GENETIC_SOURCES) -> dict:
    """Load the yearly history per data source. Returns rows loaded per source, and the sources skipped."""
    store.con.executescript(DDL)
    store.con.execute("DELETE FROM reconstructed_source WHERE source_release = ?", (release,))
    loaded: dict[str, int] = {}
    skipped: dict[str, int] = {}
    for table in iter_tables(path):
        if "aggregationType" in table.columns:
            kinds = set(table["aggregationType"].dropna().unique())
            if kinds - {"datasourceId"}:
                raise SchemaError(f"Expected a by-datasource table, found aggregationType values {sorted(kinds)}")
        counts = table["aggregationValue"].value_counts() if "aggregationValue" in table.columns else {}
        for name, n in dict(counts).items():
            if name not in sources:
                skipped[name] = skipped.get(name, 0) + int(n)
        long = timeseries.explode(table[table["aggregationValue"].isin(sources)])
        if long.empty:
            continue
        rows = long.rename(columns={"datatype": "datasource"})[["target_id", "disease_id", "datasource", "year", "score"]]
        rows.insert(0, "source_release", release)
        rows.to_sql("reconstructed_source", store.con, if_exists="append", index=False)
        for name, n in rows["datasource"].value_counts().items():
            loaded[name] = loaded.get(name, 0) + int(n)
    store.con.commit()
    return {"loaded": loaded, "skipped_sources": skipped}


def ingest_disease_parents(store: Store, path: str | Path, release: str) -> int:
    """Load each disease's direct parents from the `disease` dataset."""
    store.con.executescript(DDL)
    store.con.execute("DELETE FROM disease_parents WHERE source_release = ?", (release,))
    total = 0
    for table in iter_tables(path):
        if not {"id", "parents"} <= set(table.columns):
            raise SchemaError("The disease table needs columns 'id' and 'parents'. Columns found: "
                              + ", ".join(sorted(map(str, table.columns))))
        pairs = pd.DataFrame({"disease_id": table["id"],
                              "parent_id": [[] if p is None or isinstance(p, float) else list(p) for p in table["parents"]]})
        pairs = pairs.explode("parent_id").dropna().drop_duplicates()
        pairs.insert(0, "source_release", release)
        pairs.to_sql("disease_parents", store.con, if_exists="append", index=False)
        total += len(pairs)
    store.con.commit()
    return total


# ---- features ------------------------------------------------------------------

def _wanted(store: Store, nct_ids) -> pd.DataFrame:
    """The trials' (target, disease) pairs with the last year that is safely before the trial's start."""
    ids = sorted(set(nct_ids))
    con = store.con
    con.execute("CREATE TEMP TABLE IF NOT EXISTS wanted_pairs (nct_id TEXT, target_id TEXT, disease_id TEXT, year INTEGER)")
    con.execute("DELETE FROM wanted_pairs")
    rows = []
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        rows += con.execute(
            "SELECT DISTINCT nct_id, target_id, disease_id, trial_start_date FROM trial_links "
            f"WHERE trial_start_date IS NOT NULL AND nct_id IN ({','.join('?' * len(chunk))})", chunk).fetchall()
    pairs = pd.DataFrame(rows, columns=["nct_id", "target_id", "disease_id", "start"])
    dates = pd.to_datetime(pairs["start"].astype(str).str.slice(0, 10), errors="coerce")
    pairs["year"] = [None if pd.isna(d) else timeseries.safe_year(d.date()) for d in dates]
    pairs = pairs.dropna(subset=["year"])
    con.executemany("INSERT INTO wanted_pairs VALUES (?, ?, ?, ?)",
                    [(a, b, c, int(y)) for a, b, c, y in zip(pairs["nct_id"], pairs["target_id"], pairs["disease_id"], pairs["year"])])
    return pd.DataFrame({"nct_id": ids})


def source_support(store: Store, nct_ids) -> pd.DataFrame:
    """Per trial, 1.0 or 0.0 for each group in SOURCE_GROUPS: support from that kind of source at trial start."""
    out = _wanted(store, nct_ids)
    hits = pd.DataFrame(store.con.execute(
        "SELECT DISTINCT w.nct_id, r.datasource FROM wanted_pairs w JOIN reconstructed_source r "
        "ON r.target_id = w.target_id AND r.disease_id = w.disease_id AND r.year <= w.year AND r.score > 0"
    ).fetchall(), columns=["nct_id", "datasource"])
    for column, sources in SOURCE_GROUPS.items():
        out[column] = out["nct_id"].isin(set(hits.loc[hits["datasource"].isin(sources), "nct_id"])).astype(float)
    return out


def related_support(store: Store, nct_ids, datatype: str = "genetic_association") -> pd.DataFrame:
    """Per trial: support on a direct parent or child of its disease term, when its own term has none."""
    out = _wanted(store, nct_ids)
    con = store.con
    evidence = ("JOIN reconstructed r ON r.target_id = w.target_id AND r.disease_id = {term} "
                "AND r.datatype = ? AND r.year <= w.year AND r.score > 0")
    own = {r[0] for r in con.execute(
        "SELECT DISTINCT w.nct_id FROM wanted_pairs w " + evidence.format(term="w.disease_id"), (datatype,))}
    parent = {r[0] for r in con.execute(
        "SELECT DISTINCT w.nct_id FROM wanted_pairs w JOIN disease_parents p ON p.disease_id = w.disease_id "
        + evidence.format(term="p.parent_id"), (datatype,))}
    child = {r[0] for r in con.execute(
        "SELECT DISTINCT w.nct_id FROM wanted_pairs w JOIN disease_parents p ON p.parent_id = w.disease_id "
        + evidence.format(term="p.disease_id"), (datatype,))}
    out["g_support_parent"] = out["nct_id"].isin(parent - own).astype(float)
    out["g_support_child"] = out["nct_id"].isin(child - own).astype(float)
    return out
