"""The language-model step: prompt, reply parsing, combination, and the API client with a fake transport."""

import json
import urllib.error

import pytest

from target_asof import llm, trialagent

RECORD = {"protocolSection": {
    "identificationModule": {"nctId": "NCT00000001", "officialTitle": "Drug X against placebo in condition Y"},
    "statusModule": {"overallStatus": "COMPLETED", "whyStopped": "SECRET REASON"},
    "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Acme", "class": "INDUSTRY"}},
    "designModule": {"phases": ["PHASE3"], "designInfo": {"allocation": "RANDOMIZED", "maskingInfo": {"masking": "DOUBLE"}}},
    "armsInterventionsModule": {"armGroups": [{"label": "X", "type": "EXPERIMENTAL", "description": "d" * 500}]},
    "outcomesModule": {"primaryOutcomes": [{"measure": "Change in score"}]}},
    "resultsSection": {"anything": "SECRET RESULT"}, "hasResults": True}
QUESTIONS = [{"category": "Superiority", "measure": "Change in score", "options": ["a) X better", "b) X not better"]},
             {"category": "ComparativeEffect", "measure": "Adverse events", "options": ["a) ...", "b) ...", "c) ..."]}]
RATES = {"Endpoint": 0.77, "Superiority": 0.6, "ComparativeEffect": 0.06}


def test_prompt_shows_the_plan_and_the_questions_but_no_results():
    text = trialagent.prompt(trialagent.trial_summary(RECORD), QUESTIONS, RATES)
    assert "Drug X against placebo" in text and "Q2 (three-way)" in text and "60%" in text
    assert "SECRET" not in text
    assert "d" * 301 not in text          # long arm descriptions are cut


def test_prompt_refuses_too_many_questions():
    with pytest.raises(ValueError):
        trialagent.prompt({}, QUESTIONS * 20, RATES)


def test_parse_reply_needs_one_probability_per_question():
    good = json.dumps({"answers": [{"q": 2, "p_a": 0.1}, {"q": 1, "p_a": 0.7}], "evidence": ["phase 2 met"], "view": "v"})
    parsed = trialagent.parse_reply("Here you go:\n" + good, 2)
    assert parsed["p_a"] == [0.7, 0.1] and parsed["evidence"] == ["phase 2 met"] and parsed["knows_result"] is False
    assert trialagent.parse_reply(good, 3) is None                                   # a question missing
    assert trialagent.parse_reply('{"answers": [{"q": 1, "p_a": 1.4}]}', 1) is None  # not a probability
    assert trialagent.parse_reply("no json here", 1) is None


def test_combine_moves_part_of_the_way_and_is_capped():
    assert trialagent.combine(0.5, []) == 0.5
    assert trialagent.combine(0.5, [0.5]) == pytest.approx(0.5)
    half = trialagent.combine(0.5, [0.8], weight=0.5, max_shift=10)
    assert 0.5 < half < 0.8
    assert trialagent.combine(0.5, [0.8], weight=1.0, max_shift=10) == pytest.approx(0.8)
    capped = trialagent.combine(0.5, [0.9999], weight=1.0, max_shift=1.0)
    assert capped == pytest.approx(0.7311, abs=1e-3)                                 # one unit of log-odds from 0.5
    assert trialagent.combine(0.5, [0.9, 0.1]) == pytest.approx(0.5)                 # runs that disagree cancel


def test_client_reads_text_and_usage_and_retries_overload(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    calls, naps = [], []

    def post(url, headers, body, timeout):
        calls.append((headers, body))
        if len(calls) == 1:
            raise urllib.error.HTTPError(url, 529, "overloaded", {}, None)
        return {"content": [{"type": "text", "text": "hello"}], "usage": {"input_tokens": 12, "output_tokens": 3},
                "stop_reason": "end_turn"}

    ask = llm.anthropic("some-model", post=post, sleep=naps.append)
    text, usage = ask("prompt")
    assert text == "hello" and usage == {"input_tokens": 12, "output_tokens": 3, "stop_reason": "end_turn"}
    assert len(calls) == 2 and len(naps) == 1
    assert calls[0][0]["x-api-key"] == "test-key" and calls[0][1]["messages"][0]["content"] == "prompt"


def test_client_gives_up_on_a_bad_request_and_needs_a_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    def post(url, headers, body, timeout):
        raise urllib.error.HTTPError(url, 400, "bad request", {}, None)

    with pytest.raises(RuntimeError, match="400"):
        llm.anthropic("m", post=post, sleep=lambda s: None)("prompt")
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    with pytest.raises(SystemExit):
        llm.anthropic("m")


def test_similar_trials_block():
    similar = [{"nct_id": "NCT00000009", "similarity": 0.41, "title": "Drug X2 in condition Y", "phase": ["phase 3"],
                "industry_sponsor": True, "interventions": "DRUG X2", "results": [
                    {"measure": "Change in score", "primary": True, "result": "treatment significantly better"}]}]
    text = trialagent.prompt(trialagent.trial_summary(RECORD), QUESTIONS, RATES, similar)
    assert "NCT00000009 (phase 3, industry; text similarity 0.41)" in text
    assert "primary: Change in score -> treatment significantly better" in text
    assert "None found." in trialagent.prompt(trialagent.trial_summary(RECORD), QUESTIONS, RATES)


def test_checklist_is_read_and_cleaned():
    text = trialagent.prompt(trialagent.trial_summary(RECORD), QUESTIONS, RATES)
    assert all(item in text for item in trialagent.CHECKLIST)
    reply = json.dumps({"checklist": {"knows_drug": "Yes", "approved_any": "maybe", "comparator": "placebo"},
                        "answers": [{"q": 1, "p_a": 0.5}]})
    parsed = trialagent.parse_reply(reply, 1)
    assert parsed["checklist"]["knows_drug"] == "yes" and parsed["checklist"]["approved_any"] == "unknown"
    assert parsed["checklist"]["comparator"] == "placebo" and parsed["checklist"]["mechanism_validated"] == "unknown"
    assert set(trialagent.parse_reply('{"answers": [{"q": 1, "p_a": 0.5}]}', 1)["checklist"].values()) == {"unknown"}


def test_parse_reply_repairs_slips_in_the_free_text_tail():
    head = '{"answers": [{"q": 1, "p_a": 0.3}], "knows_result": false, "view": "small trial'
    assert trialagent.parse_reply(head + '.", }', 1)["p_a"] == [0.3]        # comma before the brace
    assert trialagent.parse_reply(head + '.}', 1)["view"] == "small trial."   # closing quote missing
    assert trialagent.parse_reply('{"answers": [{"q": 1, "p_a": 1.3}], }', 1) is None  # still strict on p_a


def test_readout_weight_ranks_industry_phase_3_first_and_long_finished_trials_last():
    def record(phase, sponsor, done):
        return {"protocolSection": {"designModule": {"phases": [phase]},
                                    "sponsorCollaboratorsModule": {"leadSponsor": {"class": sponsor}},
                                    "statusModule": {"primaryCompletionDateStruct": {"date": done}}}}
    w = lambda *a: trialagent.readout_weight(record(*a), "2026-12-01")
    assert w("PHASE3", "INDUSTRY", "2026-06") > w("PHASE2", "INDUSTRY", "2026-06") > w("PHASE3", "OTHER", "2026-06")
    assert w("PHASE3", "OTHER", "2026-06") > w("PHASE1", "INDUSTRY", "2026-06")
    assert w("PHASE3", "INDUSTRY", "2024-12-15") == w("PHASE3", "INDUSTRY", "2027-03")      # 24 months: still in
    assert w("PHASE3", "INDUSTRY", "2024-11") < w("PHASE1", "INDUSTRY", "2026-06")          # 25 months: last
    assert trialagent.readout_weight({}, "2026-12-01") > 0                                  # an empty record does not fail


def test_prompt_states_the_rates_of_the_trials_kind_only_when_given():
    summary = trialagent.trial_summary(RECORD)
    assert trialagent.trial_kind(RECORD) == "industry-sponsored, phase 3"
    assert trialagent.trial_kind({}) == "not industry-sponsored, earlier than phase 3"
    plain = trialagent.prompt(summary, QUESTIONS, RATES)
    assert "kind of trial" not in plain
    text = trialagent.prompt(summary, QUESTIONS, RATES, None, trialagent.trial_kind(RECORD),
                             {"Endpoint": 0.82, "Superiority": 0.81, "ComparativeEffect": 0.14})
    assert "This trial is: industry-sponsored, phase 3" in text and "81% of superiority" in text
    assert text.replace(text[text.index("These rates differ"):text.index("Q1 (")], "") == plain.replace("\n\nQ1 (", "\nQ1 (", 1)


def test_registry_now_spots_ids_the_registry_renamed():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("registry_now", Path(__file__).parents[1] / "scripts" / "registry_now.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.unmatched(["NCT1", "NCT2"], {"NCT1": {}, "NCT9": {}}) == (["NCT2"], ["NCT9"])


def test_keep_share_keeps_the_count_of_a_per_group():
    groups = ["x", "x", "x", "y", "y"]
    base = [True, False, False, False, True]
    assert trialagent.keep_share(groups, base, [0.2, 0.9, 0.5, 0.8, 0.1]) == [False, True, False, True, False]
    assert trialagent.keep_share(groups, [False] * 5, [0.9] * 5) == [False] * 5
