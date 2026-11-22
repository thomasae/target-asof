"""Tiny synthetic tables shaped like the real Open Targets schemas.

All ids are made up. PCSK9-like pair T1/D1 gains genetic evidence in 2012 and
gets stronger in 2018. Pair T2/D1 only appears in 2021, so a 2019 release
cannot have known about it.
"""

import pandas as pd
import pytest


def ts(*entries):
    return [
        {"year": y, "associationScore": s, "novelty": n, "yearlyEvidenceCount": c}
        for y, s, n, c in entries
    ]


@pytest.fixture
def unified():
    """Shape of association_by_datatype_direct from release 26.03 onward."""
    return pd.DataFrame(
        [
            {
                "targetId": "T1", "diseaseId": "D1", "aggregationType": "datatypeId",
                "aggregationValue": "genetic_association", "associationScore": 0.8,
                "evidenceCount": 5, "currentNovelty": 0.1,
                "timeseries": ts((2012, 0.3, 0.9, 1), (2018, 0.6, 0.2, 2), (2023, 0.8, 0.1, 2)),
            },
            {
                "targetId": "T1", "diseaseId": "D1", "aggregationType": "datatypeId",
                "aggregationValue": "literature", "associationScore": 0.5,
                "evidenceCount": 40, "currentNovelty": 0.0,
                "timeseries": ts((2010, 0.1, 0.5, 3), (2019, 0.5, 0.0, 37)),
            },
            {
                "targetId": "T2", "diseaseId": "D1", "aggregationType": "datatypeId",
                "aggregationValue": "genetic_association", "associationScore": 0.4,
                "evidenceCount": 1, "currentNovelty": 0.7,
                "timeseries": ts((2021, 0.4, 0.7, 1)),
            },
            {
                "targetId": "T3", "diseaseId": "D2", "aggregationType": "datatypeId",
                "aggregationValue": "genetic_association", "associationScore": 0.2,
                "evidenceCount": 1, "currentNovelty": 0.0,
                "timeseries": None,
            },
        ]
    )


@pytest.fixture
def legacy_1912():
    """Shape of associationByDatatypeDirect in older releases, as published late 2019."""
    return pd.DataFrame(
        [
            {"targetId": "T1", "diseaseId": "D1", "datatypeId": "genetic_association",
             "score": 0.55, "evidenceCount": 3},
            {"targetId": "T1", "diseaseId": "D1", "datatypeId": "literature",
             "score": 0.45, "evidenceCount": 30},
            # Listed in 2019 but absent from today's reconstruction: later withdrawn.
            {"targetId": "T9", "diseaseId": "D1", "datatypeId": "genetic_association",
             "score": 0.30, "evidenceCount": 1},
        ]
    )
