"""The language-model step for a live round: one call per trial, all of its questions at once.

The model is shown the trial as registered, the trial's questions, and up to
five similar past trials with their published results (the idea behind the
retrieval prompts in CT Open's own repository), and
gives for each question its chance that option a) is right, plus the facts
it relied on. It is not shown our fitted model's score, so the two views are
independent; `combine` then moves the fitted score part of the way toward
the language model's, with a cap.

Why a cap: nothing here can be checked on a past round. A current model was
trained after those rounds read out, so its answers there are memory, not
forecasts. The fitted model stays in charge and the language model can
only nudge it.

This module builds prompts and reads replies. It calls no model itself:
`scripts/run_agent.py` passes in the function that does (`llm.anthropic`).
"""

from __future__ import annotations

import json
import math
import re

# A fixed checklist the model fills in for every trial. The items are facts about the drug and the
# design, not forecasts, so each can later be tested as a feature of the fitted model on trials that
# read out after the language model was trained (the first such data: this round's own results).
CHECKLIST = ["knows_drug", "approved_any", "prior_efficacy_same_condition", "mechanism_validated",
             "new_form_of_known_drug", "objective_primary", "comparator"]
COMPARATORS = ("placebo", "active", "dose", "none", "unknown")
MAX_QUESTIONS = 25      # per call; a trial with more questions is split
KIND = {"Endpoint": "endpoint", "Superiority": "superiority", "ComparativeEffect": "three-way"}


def trial_summary(record: dict) -> dict:
    """The registered plan of a trial, compact. For a live round the status and dates are fair to show."""
    p = record.get("protocolSection", {}) or {}
    ident, status = p.get("identificationModule", {}) or {}, p.get("statusModule", {}) or {}
    design = p.get("designModule", {}) or {}
    info = design.get("designInfo", {}) or {}
    arms = p.get("armsInterventionsModule", {}) or {}
    outcomes = p.get("outcomesModule", {}) or {}
    sponsor = (p.get("sponsorCollaboratorsModule", {}) or {}).get("leadSponsor", {}) or {}
    clip = lambda text, n: (str(text or "")[:n] + ("..." if len(str(text or "")) > n else ""))
    return {
        "nct_id": ident.get("nctId"),
        "title": ident.get("officialTitle") or ident.get("briefTitle"),
        "sponsor": f"{sponsor.get('name')} ({sponsor.get('class')})",
        "phase": design.get("phases"),
        "design": {k: info.get(k) for k in ("allocation", "interventionModel", "primaryPurpose")}
                  | {"masking": (info.get("maskingInfo") or {}).get("masking"),
                     "planned_or_actual_enrollment": (design.get("enrollmentInfo") or {}).get("count")},
        "status": status.get("overallStatus"),
        "start": (status.get("startDateStruct") or {}).get("date"),
        "primary_completion": (status.get("primaryCompletionDateStruct") or {}).get("date"),
        "conditions": (p.get("conditionsModule", {}) or {}).get("conditions"),
        "summary": clip((p.get("descriptionModule", {}) or {}).get("briefSummary"), 1200),
        "arms": [{"label": a.get("label"), "type": a.get("type"), "description": clip(a.get("description"), 300)}
                 for a in arms.get("armGroups") or []][:12],
        "primary_outcomes": [clip(o.get("measure"), 200) for o in outcomes.get("primaryOutcomes") or []][:6],
    }


# How much more often a trial of each kind is among the scored trials of a round than its share of the
# Winter 2027 question file would give. Key: (phase group, industry-sponsored). From the 669 trials
# scored in Winter 2025, Summer 2025 and Summer 2026 against the 3,419 trials of the Winter 2027 file
# (2026-11-26, see RESULTS.md). The question files of past rounds are not available, so this assumes
# they looked like this one.
READOUT_WEIGHT = {("3", True): 2.23, ("2", True): 1.21, ("3", False): 0.87, ("2", False): 0.57,
                  ("1", False): 0.51, ("1", True): 0.23}
READOUT_OLD_MONTHS = 24     # no scored trial in any of the three rounds completed earlier than this before the deadline


def readout_weight(record: dict, deadline: str) -> float:
    """A rough rank of how likely a trial is to be scored in a round with this deadline (YYYY-MM-DD). Not a chance."""
    p = record.get("protocolSection", {}) or {}
    phases = (p.get("designModule", {}) or {}).get("phases") or []
    group = "3" if "PHASE3" in phases else "2" if "PHASE2" in phases else "1"
    sponsor = (p.get("sponsorCollaboratorsModule", {}) or {}).get("leadSponsor", {}) or {}
    weight = READOUT_WEIGHT[(group, sponsor.get("class") == "INDUSTRY")]
    done = ((p.get("statusModule", {}) or {}).get("primaryCompletionDateStruct") or {}).get("date")
    if done:
        year, month = int(done[:4]), int(done[5:7])
        if (int(deadline[:4]) - year) * 12 + int(deadline[5:7]) - month > READOUT_OLD_MONTHS:
            weight *= 0.05
    return weight


PROMPT = """You are forecasting the results of a clinical trial that has not reported yet.

The trial, as registered:
{trial}

Questions about this trial. Each has an option a). Give, for each question, your probability that a) will
turn out to be the right answer when the results are published.
- endpoint questions: a) = at least one listed arm met this endpoint.
- superiority questions: a) = the treatment arm is statistically significantly better than the comparator.
- three-way questions: a) = the comparator is statistically significantly worse than the treatment arm
  (the other answers are "treatment worse" and "no significant difference").

For orientation, in recent rounds a) was right for about {rate_endpoint:.0%} of endpoint questions,
{rate_superiority:.0%} of superiority questions and {rate_three_way:.0%} of three-way questions.
{kind_rates}
{questions}

Similar past trials and their published results. They were found by matching words in the title,
conditions and interventions, so some differ in drug, dose, population or endpoint. Weigh each by how
close it really is to this trial; ignore the ones that are not close.
{similar}

How to think
- What is known about this drug or intervention and this mechanism in this condition: earlier-phase
  results, approved uses, results of close relatives.
- How hard the question is: primary or secondary outcome, sample size, placebo or active comparator,
  safety and pharmacokinetic measures (which rarely show a significant difference).
- Questions on the same trial are related. A trial that works tends to win on several measures.
- If you know nothing specific about the drug, stay near the orientation rates and say so.
- Do not claim to know this trial's results. If you believe you have seen them, say so in "knows_result".

Before the probabilities, fill in this checklist about the trial. Use only "yes", "no" or "unknown",
except where other values are listed. Answer from what was known before the trial reported.
- knows_drug: you recognise the main experimental drug or intervention and know what it is.
- approved_any: it was already approved for some use before this trial.
- prior_efficacy_same_condition: an earlier trial of it showed efficacy in this condition.
- mechanism_validated: another drug with the same mechanism is approved or succeeded in phase 3 for this condition.
- new_form_of_known_drug: this is a generic, biosimilar, new formulation, new dose form or bioequivalence study of a drug known to work.
- objective_primary: the primary outcome is a laboratory, pharmacokinetic or imaging measure, not a clinical event or a symptom score.
- comparator: one of "placebo", "active", "dose", "none".

Reply with one JSON object and nothing else:
{{"checklist": {{"knows_drug": "...", "approved_any": "...", "prior_efficacy_same_condition": "...",
   "mechanism_validated": "...", "new_form_of_known_drug": "...", "objective_primary": "...", "comparator": "..."}},
  "answers": [{{"q": 1, "p_a": 0.0}}, ...], "evidence": ["specific fact you relied on, one per item"],
  "knows_result": false, "view": "two sentences on why"}}
"""


def question_lines(questions: list[dict]) -> str:
    """`questions`: dicts with category, measure, options (the answer texts); optionally time_frame and arms."""
    lines = []
    for i, q in enumerate(questions, 1):
        extra = (f" Time frame: {q['time_frame']}." if q.get("time_frame") else "") \
            + (f" Arms listed: {', '.join(map(str, q['arms']))}." if q.get("arms") else "")
        lines.append(f"Q{i} ({KIND[q['category']]}). Outcome measure: {q.get('measure') or 'not given'}.{extra}\n"
                     + "\n".join(f"    {o}" for o in q["options"]))
    return "\n".join(lines)


def similar_lines(similar: list[dict] | None) -> str:
    """The similar-trials block. `similar` is one trial's list from scripts/similar_trials.py."""
    if not similar:
        return "None found."
    lines = []
    for i, t in enumerate(similar, 1):
        kind = ", ".join(t.get("phase") or ["phase not given"]) + (", industry" if t.get("industry_sponsor") else ", not industry")
        lines.append(f"{i}. {t['nct_id']} ({kind}; text similarity {t['similarity']}). {t['title']}\n"
                     f"   Interventions: {t['interventions']}\n"
                     + "\n".join(f"   - {'primary: ' if r.get('primary') else ''}{r['measure']} -> {r['result']}"
                                 for r in t.get("results", [])))
    return "\n".join(lines)


KIND_RATES = """These rates differ a lot by kind of trial. This trial is: {kind}. For trials of that kind, a) was
right for about {Endpoint:.0%} of endpoint questions, {Superiority:.0%} of superiority questions and
{ComparativeEffect:.0%} of three-way questions. Start from the rates for this kind of trial.
"""


def trial_kind(record: dict) -> str:
    """One of four kinds, by sponsor and phase: the split along which answer rates differ most between rounds' trials."""
    p = record.get("protocolSection", {}) or {}
    sponsor = (p.get("sponsorCollaboratorsModule", {}) or {}).get("leadSponsor", {}) or {}
    phases = (p.get("designModule", {}) or {}).get("phases") or []
    return ("industry-sponsored" if sponsor.get("class") == "INDUSTRY" else "not industry-sponsored") \
        + (", phase 3" if "PHASE3" in phases else ", earlier than phase 3")


def prompt(summary: dict, questions: list[dict], rates: dict[str, float], similar: list[dict] | None = None,
           kind: str | None = None, kind_rates: dict[str, float] | None = None) -> str:
    """With `kind` and `kind_rates` (the answer rates of past trials of this trial's kind) the prompt states them too."""
    if not 1 <= len(questions) <= MAX_QUESTIONS:
        raise ValueError(f"Between 1 and {MAX_QUESTIONS} questions per call, got {len(questions)}")
    return PROMPT.format(trial=json.dumps(summary, indent=1, ensure_ascii=False), questions=question_lines(questions),
                         similar=similar_lines(similar),
                         kind_rates=KIND_RATES.format(kind=kind, **kind_rates) if kind and kind_rates else "",
                         rate_endpoint=rates["Endpoint"], rate_superiority=rates["Superiority"],
                         rate_three_way=rates["ComparativeEffect"])


def _loads_lenient(text: str):
    """json.loads, then two repairs for slips seen in real replies (pilot, 2026-11-26), both in the
    free-text tail: a comma before the closing brace, and the last string left without its closing quote.
    The probabilities are still checked strictly afterwards."""
    try:
        return json.loads(text)
    except ValueError as error:
        first = error
    fixed = re.sub(r",\s*([}\]])", r"\1", text)
    for candidate in (fixed, fixed[:-1].rstrip() + '"}'):
        try:
            return json.loads(candidate)
        except ValueError:
            pass
    raise first


def parse_reply(text: str, n_questions: int) -> dict | None:
    """The reply as {checklist, p_a: [one per question], evidence, knows_result, view}, or None if unusable.

    A missing or odd checklist value becomes "unknown"; only the probabilities can make a reply unusable.
    """
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        reply = _loads_lenient(text[start:end + 1])
        got = {int(a["q"]): float(a["p_a"]) for a in reply["answers"]}
    except (ValueError, KeyError, TypeError):
        return None
    if set(got) != set(range(1, n_questions + 1)) or any(not 0 <= p <= 1 or math.isnan(p) for p in got.values()):
        return None
    evidence = reply.get("evidence") or []
    raw = reply.get("checklist") if isinstance(reply.get("checklist"), dict) else {}
    checklist = {}
    for item in CHECKLIST:
        value = str(raw.get(item, "unknown")).strip().lower()
        allowed = COMPARATORS if item == "comparator" else ("yes", "no", "unknown")
        checklist[item] = value if value in allowed else "unknown"
    return {"checklist": checklist, "p_a": [got[i] for i in range(1, n_questions + 1)],
            "evidence": [str(e) for e in evidence] if isinstance(evidence, list) else [str(evidence)],
            "knows_result": bool(reply.get("knows_result", False)), "view": str(reply.get("view", ""))}


def _logit(p: float) -> float:
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def combine(model_score: float, llm_scores: list[float], weight: float = 0.5, max_shift: float = 1.0) -> float:
    """The fitted model's score moved toward the language model's.

    Runs are averaged on the log-odds scale. The result is `weight` of the way
    from the fitted score to that average, and never more than `max_shift` in
    log-odds from the fitted score (1.0 turns 0.50 into at most 0.73).
    With no usable run the fitted score is returned unchanged.
    """
    if not llm_scores:
        return model_score
    base = _logit(model_score)
    move = weight * (sum(_logit(p) for p in llm_scores) / len(llm_scores) - base)
    move = max(-max_shift, min(max_shift, move))
    return 1 / (1 + math.exp(-(base + move)))


def keep_share(groups: list, base_is_a: list[bool], scores: list[float]) -> list[bool]:
    """Answer a) for as many questions in each group as the base entry does, taking the highest scores.

    The language model then changes which questions get a), not how many. Ties keep their input order.
    """
    chosen = [False] * len(scores)
    by_group: dict = {}
    for i, g in enumerate(groups):
        by_group.setdefault(g, []).append(i)
    for members in by_group.values():
        k = sum(base_is_a[i] for i in members)
        for i in sorted(members, key=lambda i: -scores[i])[:k]:
            chosen[i] = True
    return chosen
