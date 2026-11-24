import json
import math

import pytest

from target_asof import agent

ITEM = {  # Made-up record in CT Open's shape.
    "brief_title": "Drug X in condition Y",
    "arms": "[{'label': 'Drug X', 'type': 'EXPERIMENTAL', 'description': 'd', 'interventionNames': ['Drug: X']}]",
    "meta_label": "single_arm",
    "question_list_of_lists": "[['X beats placebo', 'X does not beat placebo']]",
    "answer_list_of_lists": "['SECRET ANSWER']",
    "reported_results": "{'https://example.org': 'SECRET RESULT'}",
}


def make(prior=(0.6, 0.4)):
    return agent.dossier("NCT00000001", "{'measure': 'm'}", 0, ITEM, list(prior))


def reply(conf, evidence=("phase 2 result",)):
    return json.dumps({"confidences": conf, "evidence": list(evidence), "reason": "r"})


def test_dossier_and_prompt_never_contain_answers_or_results():
    d = make()
    text = json.dumps(d) + agent.prompt(d)
    assert "SECRET" not in text and "X beats placebo" in text
    assert d["endpoint"] == {"measure": "m"} and d["arms"][0]["label"] == "Drug X"


def test_dossier_refuses_a_prior_of_the_wrong_length():
    with pytest.raises(ValueError):
        agent.dossier("NCT00000001", "{}", 0, ITEM, [0.2, 0.3, 0.5])


def test_parse_reply_normalises_and_rejects_bad_replies():
    assert agent.parse_reply("text " + reply([3, 1]) + " more", 2)["confidences"] == [0.75, 0.25]
    assert agent.parse_reply("no json here", 2) is None
    assert agent.parse_reply(reply([1, 1, 1]), 2) is None
    assert agent.parse_reply(reply([-1, 2]), 2) is None


def test_replies_without_evidence_leave_the_prior_unchanged():
    out = agent.forecast(make(), lambda _: reply([0.99, 0.01], evidence=()), runs=3)
    assert out["confidences"] == pytest.approx([0.6, 0.4])
    assert out["runs_with_evidence"] == 0


def test_unusable_replies_leave_the_prior_unchanged():
    assert agent.forecast(make(), lambda _: "sorry", runs=2)["confidences"] == pytest.approx([0.6, 0.4])


def test_move_away_from_prior_is_capped():
    out = agent.combine([0.2, 0.8], [agent.parse_reply(reply([0.999, 0.001]), 2)], max_shift=1.0)
    # Largest possible move: +1 and -1 in log space, so prior odds of 1:4 times e^2.
    odds = 0.25 * math.exp(2)
    assert out[0] == pytest.approx(odds / (1 + odds), abs=1e-9)
    free = agent.combine([0.5, 0.5], [agent.parse_reply(reply([0.7, 0.3]), 2)], max_shift=5.0)
    assert free == pytest.approx([0.7, 0.3])


def test_runs_are_averaged_and_one_outlier_is_damped():
    replies = [agent.parse_reply(reply(c), 2) for c in ([0.6, 0.4], [0.6, 0.4], [0.9, 0.1])]
    out = agent.combine([0.6, 0.4], replies, max_shift=5.0)
    assert 0.6 < out[0] < 0.75
