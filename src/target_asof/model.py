"""A small forecaster for CT Open questions: genetic support, trial age, base rate.

One multinomial logistic regression per question category, fitted with
Newton's method in numpy (no scikit-learn needed). Features per question:

    support_yes    a drug target had genetic evidence for the disease at start
    support_none   the trial could not be linked to any target
    era_NCT04      trial id in the NCT04 range (registered roughly 2019 to 2021)
    era_NCT05+     trial id NCT05 or later (roughly 2021 onward)
    phase_1, phase_3, phase_4, phase_unknown    trial phase (reference: phase 2)
    placebo_control, active_control             comparator arms in the trial

The reference group is a linked phase 2 trial without support, registered
before NCT04, with neither a placebo nor an active comparator arm. Phase and
comparator columns come from `features.build`.

Base rates differ between CT Open's training set and its test rounds (see
docs/RESULTS.md), so predictions can be shifted to another set's answer
frequencies with `shift_priors`, the standard correction for a change in
class balance when the per-class feature distributions stay the same.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

FEATURES = ["support_yes", "support_none", "era_NCT04", "era_NCT05+"]
SUPPORT = ["support_yes", "support_none"]
PHASE = ["phase_1", "phase_3", "phase_unknown"]  # CT Open has no phase 4 trials so far
COMPARATOR = ["placebo_control", "active_control"]


def era(nct_id: str) -> str:
    """Rough trial age from the id. Ids are issued in order of registration."""
    number = int(str(nct_id)[3:])
    if number >= 5_000_000:
        return "NCT05+"
    if number >= 4_000_000:
        return "NCT04"
    return "NCT03 or earlier"


def design(frame: pd.DataFrame, support_column: str = "support",
           features: list[str] = FEATURES) -> np.ndarray:
    """Feature matrix with an intercept in column 0, then `features` in order.

    Phase and comparator features need the columns `features.build` adds.
    """
    def column(name):
        if name not in frame.columns:
            raise ValueError(f"A requested feature needs column {name!r}. "
                             "Build the table with target_asof.features.build.")
        return frame[name]

    def support():
        return column(support_column).fillna("none linked")

    def eras():
        return frame["nct_id"].map(era)

    def phase(group):
        return lambda: (column("phase").astype(str) == group).to_numpy(float)

    builders = {
        "support_yes": lambda: (support() == "yes").to_numpy(float),
        "support_none": lambda: (support() == "none linked").to_numpy(float),
        "era_NCT04": lambda: (eras() == "NCT04").to_numpy(float),
        "era_NCT05+": lambda: (eras() == "NCT05+").to_numpy(float),
        "phase_1": phase("1"), "phase_3": phase("3"), "phase_4": phase("4"),
        "phase_unknown": phase("unknown"),
        "placebo_control": lambda: column("placebo_control").fillna(False).to_numpy(float),
        "active_control": lambda: column("active_control").fillna(False).to_numpy(float),
    }
    # Any other name is taken as a numeric column of the frame (see regfeat.py).
    unknown = set(features) - set(builders) - set(frame.columns)
    if unknown:
        raise ValueError(f"Unknown features: {sorted(unknown)}")
    if not features:
        return np.ones((len(frame), 1))
    named = [f for f in features if f in builders]
    plain = [f for f in features if f not in builders]
    parts = {f: builders[f]() for f in named}
    if plain:
        block = frame[plain].to_numpy(float)
        parts.update({f: block[:, i] for i, f in enumerate(plain)})
    return np.column_stack([np.ones(len(frame))] + [parts[f] for f in features])


def _softmax(scores: np.ndarray) -> np.ndarray:
    scores = scores - scores.max(axis=1, keepdims=True)
    e = np.exp(scores)
    return e / e.sum(axis=1, keepdims=True)


def fit_softmax(X: np.ndarray, y: np.ndarray, n_classes: int, l2: float = 1.0,
                iterations: int = 100, tol: float = 1e-10,
                sample_weight: np.ndarray | None = None) -> np.ndarray:
    """Weights of shape (features, classes). Class 0 is the reference (weights zero).

    L2 penalty `l2` on every weight except the intercept. Newton's method on
    the penalised log-likelihood; the problem is convex, so this converges.
    `sample_weight` gives each row's weight in the likelihood (default 1).
    """
    n, p = X.shape
    sw = np.ones(n) if sample_weight is None else np.asarray(sample_weight, float)
    if sw.shape != (n,) or (sw < 0).any():
        raise ValueError("sample_weight needs one non-negative value per row")
    k = n_classes - 1
    Y = np.eye(n_classes)[y][:, 1:]
    penalty = np.full(p, l2)
    penalty[0] = 0.0
    penalty = np.tile(penalty, k)
    beta = np.zeros(p * k)
    for _ in range(iterations):
        W = np.column_stack([np.zeros(p), beta.reshape(k, p).T])
        P = _softmax(X @ W)[:, 1:]
        grad = (X.T @ ((Y - P) * sw[:, None])).T.reshape(-1) - penalty * beta
        H = np.zeros((p * k, p * k))
        for a in range(k):
            for b in range(k):
                w = sw * P[:, a] * ((a == b) - P[:, b])
                H[a * p:(a + 1) * p, b * p:(b + 1) * p] = (X * w[:, None]).T @ X
        H += np.diag(penalty) + 1e-9 * np.eye(p * k)
        step = np.linalg.solve(H, grad)
        beta += step
        if np.max(np.abs(step)) < tol:
            break
    return np.column_stack([np.zeros(p), beta.reshape(k, p).T])


def predict_softmax(X: np.ndarray, W: np.ndarray) -> np.ndarray:
    return _softmax(X @ W)


def answer_frequencies(q: pd.DataFrame) -> dict[str, np.ndarray]:
    """Per category, the smoothed share of each answer position (add-one)."""
    out = {}
    for cat, group in q.groupby("category"):
        n = int(group["n_options"].iloc[0])
        counts = np.array([(group["answer_idx"] == i).sum() + 1 for i in range(n)], float)
        out[cat] = counts / counts.sum()
    return out


def shift_priors(probs: np.ndarray, old: np.ndarray, new: np.ndarray) -> np.ndarray:
    """Re-weight predicted probabilities from class balance `old` to `new`."""
    adjusted = probs * (np.asarray(new) / np.asarray(old))
    return adjusted / adjusted.sum(axis=1, keepdims=True)


def trial_weights(q: pd.DataFrame) -> pd.Series:
    """A weight per question so that every trial counts the same within a question type.

    A trial with ten questions of one type gives each of them weight 1/10.
    Weights are then scaled to average 1 within the type, so the L2 penalty
    means the same as in the unweighted fit.
    """
    per_trial = q.groupby(["category", "nct_id"])["nct_id"].transform("size")
    w = 1.0 / per_trial
    return w / w.groupby(q["category"]).transform("mean")


def fit(q: pd.DataFrame, support_column: str = "support", l2: float = 1.0,
        features: list[str] = FEATURES, weighting: str = "question") -> dict:
    """One model per category. `q` is a questions table merged with a support column.

    `weighting`: "question" counts every question once; "trial" counts every
    trial once (see `trial_weights`).
    """
    if weighting not in ("question", "trial"):
        raise ValueError(f"weighting must be 'question' or 'trial', got {weighting!r}")
    w_all = trial_weights(q) if weighting == "trial" else None
    weights = {}
    for cat, group in q.groupby("category"):
        n = int(group["n_options"].iloc[0])
        X = design(group, support_column, features)
        sw = None if w_all is None else w_all.loc[group.index].to_numpy()
        weights[cat] = fit_softmax(X, group["answer_idx"].to_numpy(int), n, l2=l2, sample_weight=sw)
    return {"features": list(features), "support_column": support_column,
            "weighting": weighting, "weights": weights}


def predict(model: dict, q: pd.DataFrame,
            shift_from: dict | None = None, shift_to: dict | None = None) -> pd.Series:
    """A list of confidences per question, in the order of `q`'s rows.

    With `shift_from` and `shift_to` (answer frequencies per category, as from
    `answer_frequencies`), probabilities are moved to the new class balance.
    """
    out = pd.Series([None] * len(q), index=q.index, dtype=object)
    for cat, group in q.groupby("category"):
        X = design(group, model["support_column"], model["features"])
        probs = predict_softmax(X, model["weights"][cat])
        if shift_from is not None and shift_to is not None:
            probs = shift_priors(probs, shift_from[cat], shift_to[cat])
        out.loc[group.index] = [list(row) for row in probs]
    return out


def balanced_confidences(probs: np.ndarray, base_rate: np.ndarray) -> np.ndarray:
    """Confidences whose top answer is the one most raised above its base rate.

    CT Open takes the highest confidence as the answer and ranks by macro-F1
    and balanced accuracy, which reward getting every answer class right, not
    the common one. Picking the most likely answer then collapses to the
    majority answer. Dividing by the base rate (a prior shift to equal class
    shares) picks the answer the features speak for instead. The price is a
    worse cross-entropy, so this is for the decision, not for the probability.
    """
    k = np.asarray(probs).shape[1]
    return shift_priors(probs, base_rate, np.full(k, 1.0 / k))


def choose(confidences, base_rate, rule: str = "balanced", min_base_rate: float = 0.05) -> int:
    """One answer position from a row of confidences.

    "most likely" takes the highest confidence. "balanced" takes the answer
    most raised above its base rate, which is what macro-F1 and balanced
    accuracy reward. Either way, an answer whose base rate is below
    `min_base_rate` is never chosen: the model has no signal for answers that
    rare ("treatment significantly worse" is about 2.5% of training answers).
    """
    p, rate = np.asarray(confidences, float), np.asarray(base_rate, float)
    if rule == "most likely":
        score = p.copy()
    elif rule == "balanced":
        score = p / rate
    else:
        raise ValueError(f"rule must be 'balanced' or 'most likely', got {rule!r}")
    score[rate < min_base_rate] = -np.inf
    return int(np.argmax(score))


def time_split(q: pd.DataFrame, holdout: float = 0.2) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split by trial id order: the most recently registered trials are held out.

    Whole trials go to one side, so questions from one trial never straddle
    the split. `holdout` is the share of trials held out.
    """
    ids = sorted(q["nct_id"].unique(), key=lambda n: int(str(n)[3:]))
    cut = int(round(len(ids) * (1 - holdout)))
    late = set(ids[cut:])
    mask = q["nct_id"].isin(late)
    return q[~mask], q[mask]


def auc(scores, labels) -> float:
    """Area under the ROC curve: chance a random positive outranks a random negative."""
    s = pd.Series(np.asarray(scores, float))
    y = np.asarray(labels, bool)
    ranks = s.rank().to_numpy()
    n_pos, n_neg = y.sum(), (~y).sum()
    if n_pos == 0 or n_neg == 0:
        return float("nan")
    return float((ranks[y].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))
