"""Today's registry status of a live round's trials, from ClinicalTrials.gov. Needs the internet.

    python scripts/registry_now.py        # writes data/derived/registry_now_winter27.json and prints what changed

The question file's registry records are months old. Trials stopped since then (terminated, suspended,
withdrawn) almost never show a win: in the three past live-style rounds a) was right for 1 of 26
superiority and 0 of 8 endpoint questions of such trials (docs/RESULTS.md, 2026-11-27).
`run_agent.py --build --registry-now <file>` answers those trials' questions "not a)".
"""

from __future__ import annotations

import argparse
import collections
import json
import time
import urllib.parse
import urllib.request

STOPPED = ("TERMINATED", "SUSPENDED", "WITHDRAWN")
FIELDS = "NCTId,OverallStatus,WhyStopped,PrimaryCompletionDate,CompletionDate,LastUpdatePostDate,ResultsFirstPostDate"


def _get(url: str) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "python-urllib"}), timeout=60) as reply:
        return json.load(reply)


def unmatched(ids: list[str], now: dict) -> tuple[list[str], list[str]]:
    """Asked-for ids with no record, and returned ids nobody asked for (the registry answers an obsolete id with its new one)."""
    return sorted(set(ids) - set(now)), sorted(set(now) - set(ids))


def fetch(ids: list[str]) -> dict:
    """Today's record of each trial, keyed by the id asked for."""
    now = {}
    for i in range(0, len(ids), 100):
        url = "https://clinicaltrials.gov/api/v2/studies?" + urllib.parse.urlencode(
            {"filter.ids": ",".join(ids[i:i + 100]), "fields": FIELDS, "pageSize": 1000})
        for study in _get(url)["studies"]:
            now[study["protocolSection"]["identificationModule"]["nctId"].upper()] = study
        time.sleep(0.3)
    missing, extra = unmatched(ids, now)
    for n in extra:
        del now[n]
    for n in missing:  # one at a time, so the record can be filed under the id the round uses
        try:
            now[n] = _get(f"https://clinicaltrials.gov/api/v2/studies/{n}?" + urllib.parse.urlencode({"fields": FIELDS}))
            print(f"  {n}: registry now files it as {now[n]['protocolSection']['identificationModule']['nctId']}")
        except Exception as error:
            print(f"  {n}: no record today ({error})")
    return now


def stopped(now: dict) -> set[str]:
    return {n for n, s in now.items() if s["protocolSection"]["statusModule"].get("overallStatus") in STOPPED}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--auxiliary", default="../CT_Open/live/winter_2027_auxiliary.json")
    parser.add_argument("--out", default="data/derived/registry_now_winter27.json")
    args = parser.parse_args()
    with open(args.auxiliary, encoding="utf-8") as handle:
        aux = {str(k).upper(): v for k, v in json.load(handle).items()}
    now = fetch(sorted(aux))
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(now, handle)
    moves = collections.Counter((aux[n]["protocolSection"]["statusModule"].get("overallStatus"),
                                 s["protocolSection"]["statusModule"].get("overallStatus")) for n, s in now.items() if n in aux)
    print(f"{len(now)} of {len(aux)} trials fetched -> {args.out}")
    for (before, after), count in sorted(moves.items(), key=lambda x: -x[1]):
        if before != after:
            print(f"  {before} -> {after}: {count}")
    print(f"stopped now: {len(stopped(now))}; with posted results now: {sum(bool(s.get('hasResults') or s['protocolSection']['statusModule'].get('resultsFirstPostDateStruct')) for s in now.values())}")


if __name__ == "__main__":
    main()
