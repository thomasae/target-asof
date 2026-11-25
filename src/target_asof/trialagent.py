"""The language-model step for a live round: one call per trial, all of its questions at once.

The model is shown the trial as registered and the trial's questions, and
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

{questions}

How to think
- What is known about this drug or intervention and this mechanism in this condition: earlier-phase
  results, approved uses, results of close relatives.
- How hard the question is: primary or secondary outcome, sample size, placebo or active comparator,
  safety and pharmacokinetic measures (which rarely show a significant difference).
- Questions on the same trial are related. A trial that works tends to win on several measures.
- If you know nothing specific about the drug, stay near the orientation rates and say so.
- Do not claim to know this trial's results. If you believe you have seen them, say so in "knows_result".

Reply with one JSON object and nothing else:
{{"answers": [{{"q": 1, "p_a": 0.0}}, ...], "evidence": ["specific fact you relied on, one per item"],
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


def prompt(summary: dict, questions: list[dict], rates: dict[str, float]) -> str:
    if not 1 <= len(questions) <= MAX_QUESTIONS:
        raise ValueError(f"Between 1 and {MAX_QUESTIONS} questions per call, got {len(questions)}")
    return PROMPT.format(trial=json.dumps(summary, indent=1, ensure_ascii=False), questions=question_lines(questions),
                         rate_endpoint=rates["Endpoint"], rate_superiority=rates["Superiority"],
                         rate_three_way=rates["ComparativeEffect"])


def parse_reply(text: str, n_questions: int) -> dict | None:
    """The reply as {p_a: [one per question], evidence, knows_result, view}, or None if it cannot be used."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        reply = json.loads(text[start:end + 1])
        got = {int(a["q"]): float(a["p_a"]) for a in reply["answers"]}
    except (ValueError, KeyError, TypeError):
        return None
    if set(got) != set(range(1, n_questions + 1)) or any(not 0 <= p <= 1 or math.isnan(p) for p in got.values()):
        return None
    evidence = reply.get("evidence") or []
    return {"p_a": [got[i] for i in range(1, n_questions + 1)],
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
