"""ClinicalTrials.gov records for CT Open trials, in the shape of CT Open's auxiliary file.

CT Open's live rounds come with an auxiliary file: the registry record per
trial ({nct id: {protocolSection, derivedSection, hasResults}}). The older
training and benchmark files do not, so this module fetches the same record
for their trials from the ClinicalTrials.gov API (version 2).

Leakage warning. For a trial that has finished, today's record describes how
it ended. Do not use as features: `statusModule` (overall status, why stopped,
actual completion dates), `enrollmentInfo` when its type is ACTUAL (stopped
trials enrol few patients), `hasResults`, and anything under `resultsSection`
(not requested here). Outcome and arm descriptions can also have been edited
after the fact. Fields fixed at registration (phase, design, sponsor class,
conditions, eligibility) are the safe ones.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Iterable

API = "https://clinicaltrials.gov/api/v2/studies"
FIELDS = "protocolSection,derivedSection,hasResults"


def _get(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "target-asof (personal research project)"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def _nct(study: dict) -> str | None:
    try:
        return study["protocolSection"]["identificationModule"]["nctId"].upper()
    except (KeyError, TypeError, AttributeError):
        return None


def fetch_batch(ids: list[str], get: Callable[[str], dict] = _get) -> dict[str, dict]:
    """Several trials in one request. Returns only records whose id was asked for."""
    query = urllib.parse.urlencode({"filter.ids": ",".join(ids), "fields": FIELDS,
                                    "pageSize": len(ids), "format": "json"})
    wanted = set(ids)
    found = {}
    for study in get(f"{API}?{query}").get("studies", []):
        nct = _nct(study)
        if nct in wanted:
            found[nct] = study
    return found


def fetch_one(nct_id: str, get: Callable[[str], dict] = _get) -> dict | None:
    query = urllib.parse.urlencode({"fields": FIELDS, "format": "json"})
    try:
        study = get(f"{API}/{nct_id}?{query}")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise
    return study if _nct(study) == nct_id else None


def saved_ids(path: str | Path) -> set[str]:
    """Trial ids already in the output file (one JSON object per line)."""
    path = Path(path)
    if not path.exists():
        return set()
    done = set()
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                done.add(json.loads(line)["nct_id"])
    return done


def fetch_all(nct_ids: Iterable[str], out: str | Path, batch: int = 100, pause: float = 1.0,
              get: Callable[[str], dict] = _get, log: Callable[[str], None] = print) -> dict:
    """Fetch every trial not yet in `out` and append it. Safe to stop and rerun.

    Each line of `out` is {"nct_id": ..., "record": {...} or null}. A null
    record means the registry has no such trial. Batches are tried first; any
    trial a batch does not return is asked for on its own.
    """
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    ids = sorted({i.upper() for i in nct_ids})
    todo = [i for i in ids if i not in saved_ids(out)]
    log(f"{len(ids)} trials wanted, {len(ids) - len(todo)} already saved, {len(todo)} to fetch")
    missing = 0
    with open(out, "a", encoding="utf-8") as handle:
        for start in range(0, len(todo), batch):
            chunk = todo[start:start + batch]
            try:
                found = fetch_batch(chunk, get)
            except (urllib.error.URLError, TimeoutError, ValueError) as error:
                log(f"  batch failed ({error}); asking one trial at a time")
                found = {}
            for nct_id in chunk:
                record = found.get(nct_id)
                if record is None:
                    for attempt in range(3):
                        try:
                            record = fetch_one(nct_id, get)
                            break
                        except (urllib.error.URLError, TimeoutError) as error:
                            log(f"  {nct_id}: {error}; retry {attempt + 1}")
                            time.sleep(5 * (attempt + 1))
                    else:
                        raise SystemExit(f"Stopped at {nct_id} after three failed tries. Rerun to continue.")
                    time.sleep(pause / 4)
                missing += record is None
                handle.write(json.dumps({"nct_id": nct_id, "record": record}) + "\n")
            handle.flush()
            log(f"  {min(start + batch, len(todo))} / {len(todo)}")
            time.sleep(pause)
    return {"wanted": len(ids), "fetched": len(todo), "not_in_registry": missing}


def load(path: str | Path) -> dict[str, dict]:
    """The saved records as {nct id: record}, like CT Open's auxiliary file. Missing trials are left out."""
    records = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                row = json.loads(line)
                if row["record"] is not None:
                    records[row["nct_id"]] = row["record"]
    return records
