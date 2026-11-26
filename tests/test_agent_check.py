"""scripts/agent_check.py: Summer 2026 in the live format, with answers and results left out."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import agent_check  # noqa: E402

from target_asof import ctopen  # noqa: E402

BENCHMARK = {
    ("NCT00000001", "{'measure': 'Pain score', 'timeFrame': 'Week 4', 'outcome_type': 'primaryOutcomes'}"): {
        "meta_label": "single_arm", "arms": [{"label": "Drug"}, {"label": "Placebo"}],
        "question_list_of_lists": [["Drug better than placebo.", "Drug not better than placebo."]],
        "answer_list_of_lists": ["Drug better than placebo."]},
    ("NCT00000002", "{'measure': 'HbA1c', 'timeFrame': 'Week 26', 'outcome_type': 'primaryOutcomes'}"): {
        "meta_label": "single_arm", "arms": [{"label": "A"}, {"label": "B"}],
        "question_list_of_lists": [["B worse than A.", "A worse than B.", "No difference."]],
        "answer_list_of_lists": ["No difference."]},
}


def test_live_items_keep_order_and_leave_out_answers():
    items = agent_check.live_items(BENCHMARK)
    assert list(items) == ["s26-0", "s26-1"]
    q = ctopen.questions(BENCHMARK)
    assert [items[k]["nctid"] for k in items] == list(q["nct_id"])
    assert "answer" not in json.dumps(items).lower()
    assert items["s26-0"]["question_options"][0].startswith("a) ")
    assert items["s26-0"]["outcome_measure"]["outcomeType"] == "primaryOutcomes"
    assert [items[k]["question_type"] for k in items] == [
        {v: k for k, v in ctopen.LIVE_CATEGORY.items()}[c] for c in q["category"]]
    live = ctopen.live_questions(items)                     # readable by the live-round code
    assert list(live["category"]) == list(q["category"])


def test_registered_plans_keep_only_the_protocol(tmp_path):
    path = tmp_path / "records.jsonl"
    record = {"protocolSection": {"identificationModule": {"nctId": "NCT00000001"}},
              "resultsSection": {"outcomeMeasuresModule": {}}, "derivedSection": {}}
    path.write_text(json.dumps({"nct_id": "NCT00000001", "record": record}) + "\n"
                    + json.dumps({"nct_id": "NCT00000009", "record": record}) + "\n")
    plans = agent_check.registered_plans(str(path), {"NCT00000001"})
    assert list(plans) == ["NCT00000001"]
    assert list(plans["NCT00000001"]) == ["protocolSection"]
