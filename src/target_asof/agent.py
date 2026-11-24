"""Forecaster agent scaffold: a fitted prior, a dossier, a language model that may adjust.

The division of labour (docs/PLAN.md, M5):

- The fitted model (`model.py`) supplies the prior. It knows base rates,
  which language models guess badly.
- The agent sees a dossier for one question: the trial as registered, the
  prior, and genetic evidence as it stood at trial start. It may look up more
  with its own tools at run time. It answers with confidences and the
  evidence it used.
- `combine` keeps the agent honest: several runs are averaged, a reply that
  names no evidence is ignored, and the move away from the prior is capped.

This module calls no language model itself. `forecast` takes any function
from prompt text to reply text, so the model and its tools are chosen by the
caller and tests need no network.

Leakage rule: a dossier is built from a whitelist of CT Open fields. Answers
and reported results never enter it.
"""

from __future__ import annotations

import ast
import json
import math
from typing import Callable


def _parsed(value):
    """CT Open stores some fields as Python literals in strings."""
    if isinstance(value, str):
        try:
            return ast.literal_eval(value)
        except (ValueError, SyntaxError):
            return value
    return value


def dossier(nct_id: str, endpoint: str, question_idx: int, item: dict,
            prior: list[float], trial_evidence: dict | None = None) -> dict:
    """Everything the agent is given for one question. `item` is CT Open's record.

    Only the title, the arms and the answer options are read from `item`.
    Answers, reported results and result indices are never copied.
    """
    options = _parsed(item["question_list_of_lists"])[question_idx]
    if len(options) != len(prior):
        raise ValueError(f"{nct_id}: {len(prior)} prior values for {len(options)} options")
    arms = [{k: a.get(k) for k in ("label", "type", "description", "interventionNames")}
            for a in (_parsed(item.get("arms")) or []) if isinstance(a, dict)]
    return {
        "nct_id": nct_id,
        "brief_title": item.get("brief_title"),
        "endpoint": _parsed(endpoint),
        "arms": arms,
        "options": list(options),
        "prior": [round(float(p), 4) for p in prior],
        "genetic_evidence_at_trial_start": trial_evidence,
    }


PROMPT = """You are forecasting one question about a clinical trial that has not reported yet.

Trial {nct_id}: {brief_title}
Outcome measure: {endpoint}
Study arms: {arms}

Options (answer with one confidence per option, in this order):
{options}

Prior from a fitted model (base rates plus genetic support): {prior}
This prior is calibrated on past rounds. Keep it unless you find specific evidence.

Genetic evidence for the drug's targets and the trial's disease, as known when the trial started:
{evidence}

Rules
- Use your tools to look for: earlier-phase results for this drug in this disease, results
  of the same mechanism in this disease, and whether the endpoint and comparator make
  success easy or hard.
- Do not search for this trial's own results. They are not public.
- Use nothing published after the trial's start date as evidence about the target.
- If you find nothing specific, return the prior unchanged with an empty evidence list.

Reply with one JSON object and nothing else:
{{"confidences": [...], "evidence": ["source or fact, one per item"], "reason": "two sentences"}}
"""


def prompt(d: dict) -> str:
    options = "\n".join(f"{i}. {o}" for i, o in enumerate(d["options"]))
    evidence = d["genetic_evidence_at_trial_start"]
    return PROMPT.format(
        nct_id=d["nct_id"], brief_title=d["brief_title"], endpoint=json.dumps(d["endpoint"]),
        arms=json.dumps(d["arms"]), options=options, prior=d["prior"],
        evidence=json.dumps(evidence) if evidence else "none on record (not proof of absence)",
    )


def parse_reply(text: str, n_options: int) -> dict | None:
    """The agent's JSON reply, or None if it cannot be used."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        reply = json.loads(text[start:end + 1])
        conf = [float(c) for c in reply["confidences"]]
    except (ValueError, KeyError, TypeError):
        return None
    if len(conf) != n_options or any(c < 0 or math.isnan(c) for c in conf) or sum(conf) <= 0:
        return None
    total = sum(conf)
    evidence = reply.get("evidence") or []
    return {"confidences": [c / total for c in conf],
            "evidence": [str(e) for e in evidence] if isinstance(evidence, list) else [str(evidence)],
            "reason": str(reply.get("reason", ""))}


def combine(prior: list[float], replies: list[dict | None], max_shift: float = 1.0,
            require_evidence: bool = True) -> list[float]:
    """Final confidences from the prior and several agent replies.

    - Unusable replies, and replies naming no evidence (if `require_evidence`),
      count as "keep the prior".
    - Runs are averaged in log space, which damps a single overconfident run.
    - Each option's log-probability may move at most `max_shift` from the
      prior (1.0 is a factor of about 2.7) before renormalising.
    """
    floor = 1e-6
    log_prior = [math.log(max(p, floor)) for p in prior]
    runs = []
    for r in replies:
        if r is None or (require_evidence and not r["evidence"]):
            runs.append(log_prior)
        else:
            runs.append([math.log(max(c, floor)) for c in r["confidences"]])
    if not runs:
        return list(prior)
    mean = [sum(col) / len(runs) for col in zip(*runs)]
    capped = [lp + max(-max_shift, min(max_shift, m - lp)) for m, lp in zip(mean, log_prior)]
    top = max(capped)
    weights = [math.exp(c - top) for c in capped]
    return [w / sum(weights) for w in weights]


def forecast(d: dict, ask: Callable[[str], str], runs: int = 5, max_shift: float = 1.0) -> dict:
    """Ask the agent `runs` times and combine with the prior. Returns confidences and a reason."""
    text = prompt(d)
    replies = [parse_reply(ask(text), len(d["options"])) for _ in range(runs)]
    used = [r for r in replies if r is not None and r["evidence"]]
    return {
        "confidences": combine(d["prior"], replies, max_shift),
        "runs": runs,
        "runs_with_evidence": len(used),
        "reason": used[0]["reason"] if used else "No specific evidence found. Prior kept.",
        "evidence": sorted({e for r in used for e in r["evidence"]}),
    }
