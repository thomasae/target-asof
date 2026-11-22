"""MCP server so an agent can ask what was known about a target on a date.

Run:  TARGET_ASOF_DB=target_asof.sqlite python -m target_asof.mcp_server

It takes Ensembl gene ids and EFO/MONDO disease ids. Resolving names to ids is
left to an Open Targets MCP server (see docs/PRIOR_ART.md), which already does
that well.
"""

from __future__ import annotations

import datetime as dt
import os

from . import trials
from .store import Store


def evidence_as_of(target_id: str, disease_id: str, date: str, db: str | None = None) -> dict:
    """Plain function behind the MCP tool, so it can be tested without MCP."""
    day = dt.date.fromisoformat(date)
    store = Store(db or os.environ.get("TARGET_ASOF_DB", "target_asof.sqlite"))
    try:
        return {
            "target_id": target_id,
            "disease_id": disease_id,
            "as_of": day.isoformat(),
            "reconstructed": store.reconstructed_as_of(target_id, disease_id, day).to_dict("records"),
            "archived": store.archived_as_of(target_id, disease_id, day).to_dict("records"),
            "archived_releases_in_store": store.archived_releases(),
            "note": (
                "reconstructed = Open Targets yearly timeseries built from dated evidence, "
                "limited to the last full year before as_of. archived = scores from the latest "
                "release that was public on as_of. An empty list means nothing on record, "
                "which is not proof of absence."
            ),
        }
    finally:
        store.close()


def trial_evidence(nct_id: str, db: str | None = None) -> dict:
    """Plain function behind the trial tool."""
    store = Store(db or os.environ.get("TARGET_ASOF_DB", "target_asof.sqlite"))
    try:
        links = store.trial_links(nct_id)
        if links.empty:
            return {"nct_id": nct_id, "found": False,
                    "note": "Trial not in the store, or none of its drugs has a known target."}
        table = trials.features(store, links)
        keep = ["drug_id", "target_id", "disease_id", "asof_score", "asof_year", "known_at_start"]
        records = table[keep].astype(object).where(table[keep].notna(), None).to_dict("records")
        return {
            "nct_id": nct_id,
            "found": True,
            "trial_start_date": links["trial_start_date"].iloc[0],
            "genetic_evidence_at_trial_start": records,
            "note": (
                "Scores are genetic association evidence as it stood in the last full year "
                "before the trial started. Evidence that appeared later is deliberately hidden. "
                "Disease matching is exact, so evidence on a broader or narrower disease term "
                "is not included."
            ),
        }
    finally:
        store.close()


def build_server():
    try:  # mcp 2.x renamed FastMCP to MCPServer
        from mcp.server.mcpserver import MCPServer as _Server
    except ImportError:  # mcp 1.x
        from mcp.server.fastmcp import FastMCP as _Server

    server = _Server("target-asof")

    @server.tool()
    def target_evidence_as_of(target_id: str, disease_id: str, date: str) -> dict:
        """Evidence linking a target to a disease as it stood on a past date (YYYY-MM-DD).

        Use this instead of current Open Targets scores whenever the question is
        about what could have been known before an event, such as a trial readout.
        target_id is an Ensembl gene id, disease_id an EFO or MONDO id.
        """
        return evidence_as_of(target_id, disease_id, date)

    @server.tool()
    def trial_target_evidence(nct_id: str) -> dict:
        """Genetic evidence for a trial's drug targets as it stood when the trial started.

        Give a ClinicalTrials.gov id such as NCT01234567. Use this when forecasting
        a trial's outcome, so that nothing learned after the trial began leaks in.
        """
        return trial_evidence(nct_id)

    return server


if __name__ == "__main__":
    build_server().run()
