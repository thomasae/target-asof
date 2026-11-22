"""A small SQLite store holding two histories of target-disease evidence.

reconstructed  yearly scores rebuilt by Open Targets from dated evidence
               (one current release, looking backwards)
archived       scores exactly as published in each past release

SQLite keeps the project dependency-free. If the tables outgrow it, the same
schema moves to DuckDB without changing the callers.
"""

from __future__ import annotations

import datetime as dt
import sqlite3
from pathlib import Path

import pandas as pd

from . import releases
from .timeseries import safe_year

DDL = """
CREATE TABLE IF NOT EXISTS reconstructed (
    source_release TEXT NOT NULL,
    target_id TEXT NOT NULL,
    disease_id TEXT NOT NULL,
    datatype TEXT NOT NULL,
    year INTEGER NOT NULL,
    score REAL,
    novelty REAL,
    yearly_evidence_count INTEGER
);
CREATE INDEX IF NOT EXISTS ix_reconstructed_pair
    ON reconstructed (target_id, disease_id, datatype, year);

CREATE TABLE IF NOT EXISTS archived (
    release TEXT NOT NULL,
    available_date TEXT NOT NULL,
    target_id TEXT NOT NULL,
    disease_id TEXT NOT NULL,
    datatype TEXT NOT NULL,
    score REAL,
    evidence_count INTEGER
);
CREATE INDEX IF NOT EXISTS ix_archived_pair
    ON archived (target_id, disease_id, available_date);
CREATE INDEX IF NOT EXISTS ix_archived_release ON archived (release);

CREATE TABLE IF NOT EXISTS trial_links (
    source_release TEXT NOT NULL,
    report_id TEXT,
    nct_id TEXT NOT NULL,
    trial_start_date TEXT,
    clinical_stage TEXT,
    overall_status TEXT,
    stop_reasons TEXT,
    drug_id TEXT NOT NULL,
    target_id TEXT NOT NULL,
    disease_id TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_trial_links_nct ON trial_links (nct_id);

CREATE TABLE IF NOT EXISTS ingest_log (
    table_name TEXT NOT NULL,
    release TEXT NOT NULL,
    rows INTEGER NOT NULL,
    ingested_at TEXT NOT NULL
);
"""


class Store:
    def __init__(self, path: str | Path = "target_asof.sqlite"):
        self.path = str(path)
        self.con = sqlite3.connect(self.path)
        self.con.executescript(DDL)

    def close(self) -> None:
        self.con.close()

    # ---- writing -------------------------------------------------------

    def clear_reconstructed(self, source_release: str) -> None:
        self.con.execute("DELETE FROM reconstructed WHERE source_release = ?", (source_release,))
        self.con.commit()

    def clear_archived(self, release: str) -> None:
        self.con.execute("DELETE FROM archived WHERE release = ?", (release,))
        self.con.commit()

    def add_reconstructed(self, long: pd.DataFrame, source_release: str) -> int:
        """Append rows from timeseries.explode(). Call clear_reconstructed() first to re-ingest."""
        releases.parse_release(source_release)
        frame = long.assign(source_release=source_release)
        frame.to_sql("reconstructed", self.con, if_exists="append", index=False)
        self._log("reconstructed", source_release, len(frame))
        return len(frame)

    def add_archived(self, canonical: pd.DataFrame, release: str) -> int:
        """Append rows from schema.normalize(). Call clear_archived() first to re-ingest."""
        frame = canonical.assign(
            release=release, available_date=releases.available_date(release).isoformat()
        )
        frame.to_sql("archived", self.con, if_exists="append", index=False)
        self._log("archived", release, len(frame))
        return len(frame)

    def replace_trial_links(self, links: pd.DataFrame, source_release: str) -> int:
        """Store the output of trials.link(), replacing earlier rows from the same release."""
        releases.parse_release(source_release)
        self.con.execute("DELETE FROM trial_links WHERE source_release = ?", (source_release,))
        frame = links.assign(source_release=source_release)
        frame.to_sql("trial_links", self.con, if_exists="append", index=False)
        self._log("trial_links", source_release, len(frame))
        return len(frame)

    def _log(self, table: str, release: str, rows: int) -> None:
        self.con.execute(
            "INSERT INTO ingest_log VALUES (?, ?, ?, ?)",
            (table, release, rows, dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")),
        )
        self.con.commit()

    # ---- reading -------------------------------------------------------

    def archived_releases(self) -> list[str]:
        rows = self.con.execute(
            "SELECT DISTINCT release FROM archived ORDER BY available_date"
        ).fetchall()
        return [r[0] for r in rows]

    def reconstructed_as_of(self, target_id: str, disease_id: str, as_of: dt.date) -> pd.DataFrame:
        """Per datatype, the latest reconstructed entry that is safely before `as_of`."""
        year = safe_year(as_of)
        sql = """
            SELECT r.datatype, r.year, r.score, r.novelty, r.yearly_evidence_count, r.source_release
            FROM reconstructed r
            JOIN (
                SELECT datatype, MAX(year) AS y FROM reconstructed
                WHERE target_id = ? AND disease_id = ? AND year <= ?
                GROUP BY datatype
            ) m ON r.datatype = m.datatype AND r.year = m.y
            WHERE r.target_id = ? AND r.disease_id = ?
            ORDER BY r.datatype
        """
        return pd.read_sql_query(
            sql, self.con, params=(target_id, disease_id, year, target_id, disease_id)
        )

    def reconstructed_latest(self, target_id: str, disease_id: str) -> pd.DataFrame:
        """Per datatype, the most recent reconstructed entry: the view from today."""
        return self.reconstructed_as_of(target_id, disease_id, dt.date(9999, 12, 31))

    def trial_links(self, nct_id: str | None = None) -> pd.DataFrame:
        """Trial-target-disease rows, for one trial or for all."""
        sql = (
            "SELECT report_id, nct_id, trial_start_date, clinical_stage, overall_status, "
            "stop_reasons, drug_id, target_id, disease_id FROM trial_links"
        )
        if nct_id is None:
            return pd.read_sql_query(sql, self.con)
        return pd.read_sql_query(sql + " WHERE nct_id = ?", self.con, params=(nct_id,))

    def archived_as_of(self, target_id: str, disease_id: str, as_of: dt.date) -> pd.DataFrame:
        """Scores from the latest archived release that was public on `as_of`."""
        row = self.con.execute(
            "SELECT release FROM archived WHERE available_date <= ? "
            "ORDER BY available_date DESC LIMIT 1",
            (as_of.isoformat(),),
        ).fetchone()
        if row is None:
            return pd.DataFrame(columns=["datatype", "score", "evidence_count", "release"])
        sql = """
            SELECT datatype, score, evidence_count, release FROM archived
            WHERE release = ? AND target_id = ? AND disease_id = ?
            ORDER BY datatype
        """
        return pd.read_sql_query(sql, self.con, params=(row[0], target_id, disease_id))

    def reconstructed_snapshot(self, year: int) -> pd.DataFrame:
        """Every pair's latest reconstructed score up to and including `year`."""
        sql = """
            SELECT r.target_id, r.disease_id, r.datatype, r.score
            FROM reconstructed r
            JOIN (
                SELECT target_id, disease_id, datatype, MAX(year) AS y FROM reconstructed
                WHERE year <= ? GROUP BY target_id, disease_id, datatype
            ) m ON r.target_id = m.target_id AND r.disease_id = m.disease_id
               AND r.datatype = m.datatype AND r.year = m.y
        """
        return pd.read_sql_query(sql, self.con, params=(year,))

    def archived_snapshot(self, release: str) -> pd.DataFrame:
        return pd.read_sql_query(
            "SELECT target_id, disease_id, datatype, score FROM archived WHERE release = ?",
            self.con,
            params=(release,),
        )
