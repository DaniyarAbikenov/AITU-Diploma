"""What is probably inside a category, without receipts (research/subcategories/spec.md, steps 1-4).

Pure functions: no database, no network. An operation is a *fact* when the person marked it or its place is known;
every other one is split by probability: p(i) ∝ π_i · L_i(amount), where π comes from the person's answers (or the
typical shares of the catalogue) and L is a lognormal density around "one visit costs about that much". π is refined
by EM with a Dirichlet prior of `prior_strength` operations, and the range is a Monte Carlo over the labelling."""
import math
from dataclasses import dataclass

import numpy as np

OTHER = "other"
EM_ROUNDS = 30


@dataclass(frozen=True)
class Sub:
    id: str
    median_minor: int | None  # "one visit costs about": the person's own number or the catalogue's
    typical_share: float
    level: int | None = None  # the answer: -1 "это не так", 0 rarely, 1 buys, 2 most of all; None = not asked


@dataclass(frozen=True)
class Op:
    amount_minor: int  # spending, positive, in tenge
    fact: str | None = None  # the subcategory when it is known, else None


@dataclass(frozen=True)
class Params:
    weight_star: float = 3.0
    weight_chosen: float = 2.0
    weight_other: float = 0.5
    weight_unchosen: float = 0.3
    prior_strength: float = 10.0
    ticket_sigma: float = 0.5
    mc_draws: int = 200
    fact_threshold: float = 0.7  # "по данным" from this part of a line's amount


@dataclass(frozen=True)
class Line:
    sub_id: str
    share: float  # expected, 0..1; the lines add up to 1
    low: float  # P10 of the draws
    high: float  # P90
    amount_minor: int
    fact_minor: int  # how much of the amount comes from known operations
    fact_ops: int
    first: float  # in how many draws it is the largest of the named lines, 0..1
    source: str  # "data" | "answers" | "typical"


def prior(subs: list[Sub], p: Params) -> np.ndarray:
    """π before the amounts are looked at; the last element is "other"."""
    answered = any(s.level is not None and s.level > 0 for s in subs)
    weights = []
    for s in subs:
        if s.level == -1:
            weights.append(0.0)
        elif not answered:
            weights.append(s.typical_share)
        else:
            weights.append({2: p.weight_star, 1: p.weight_chosen}.get(s.level or 0, p.weight_unchosen))
    if answered:
        weights.append(p.weight_other)
    else:  # "other" gets the part of the typical shares that is not named
        weights.append(max(0.05, 1.0 - sum(weights)))
    out = np.array(weights, dtype=float)
    return out / out.sum()


def likelihoods(subs: list[Sub], amounts: np.ndarray, p: Params) -> np.ndarray:
    """ops × (subs + other). A line without a typical ticket is wide around the middle of the known ones."""
    known = [math.log(s.median_minor) for s in subs if s.median_minor]
    if not known:
        return np.ones((len(amounts), len(subs) + 1))
    middle, wide = sum(known) / len(known), p.ticket_sigma * 3
    mu = np.array([math.log(s.median_minor) if s.median_minor else middle for s in subs] + [middle])
    sigma = np.array([p.ticket_sigma if s.median_minor else wide for s in subs] + [wide])
    x = np.log(np.maximum(amounts, 1.0))[:, None]
    return np.exp(-((x - mu) ** 2) / (2 * sigma**2)) / sigma + 1e-12


def _posterior(pi: np.ndarray, L: np.ndarray) -> np.ndarray:
    q = pi[None, :] * L
    return q / q.sum(axis=1, keepdims=True)


def estimate(subs: list[Sub], ops: list[Op], p: Params, seed: int) -> list[Line]:
    """One line per subcategory and one for "other" (last), in the order of `subs`."""
    ids = [s.id for s in subs] + [OTHER]
    n = len(ids)
    index = {s: i for i, s in enumerate(ids)}
    fact = np.zeros(n)
    fact_ops = np.zeros(n, dtype=int)
    rest = []
    for op in ops:
        if op.fact in index:
            fact[index[op.fact]] += op.amount_minor
            fact_ops[index[op.fact]] += 1
        else:
            rest.append(float(op.amount_minor))
    amounts = np.array(rest)
    total = fact.sum() + amounts.sum()
    if total <= 0:
        return []
    expected = fact.copy()
    draws = np.tile(fact, (p.mc_draws, 1))
    if len(amounts):
        start = prior(subs, p)
        L = likelihoods(subs, amounts, p)
        pi = start
        for _ in range(EM_ROUNDS):
            pi = (p.prior_strength * start + _posterior(pi, L).sum(axis=0)) / (p.prior_strength + len(amounts))
        q = _posterior(pi, L)
        expected = fact + (q * amounts[:, None]).sum(axis=0)
        rng = np.random.default_rng(seed)
        # the shares themselves are not known either: every draw takes its own π around the fitted one (only as sure
        # as the prior and the unlabelled operations allow), then labels the operations with it
        alpha = np.where(start > 0, pi * (p.prior_strength + len(amounts)), 0.0)
        u = rng.random((p.mc_draws, len(amounts)))
        for d in range(p.mc_draws):
            drawn = rng.gamma(np.maximum(alpha, 1e-9))
            cumulative = _posterior(drawn, L).cumsum(axis=1)
            picked = np.minimum((u[d, :, None] > cumulative).sum(axis=1), n - 1)
            draws[d] += np.bincount(picked, weights=amounts, minlength=n)
    shares = draws / total
    low, high = np.percentile(shares, 10, axis=0), np.percentile(shares, 90, axis=0)
    named = shares[:, : n - 1]
    leaders = np.bincount(named.argmax(axis=1), minlength=n - 1) / p.mc_draws if n > 1 else np.zeros(0)
    answered = any(s.level is not None and s.level > 0 for s in subs)
    out = []
    for i, sub_id in enumerate(ids):
        share = float(expected[i] / total)
        known = expected[i] > 0 and fact[i] / expected[i] >= p.fact_threshold
        source = "data" if known else "answers" if answered else "typical"
        out.append(Line(sub_id, share, float(min(low[i], share)), float(max(high[i], share)), int(round(expected[i])),
                        int(fact[i]), int(fact_ops[i]), float(leaders[i]) if i < n - 1 else 0.0, source))
    return out


def top(lines: list[Line], *, rank_stable: float, fact_threshold: float, basket: bool, answers: int) -> Line | None:
    """The line that may be called "the most, probably": first in enough draws or known from data. A basket category
    (one payment is a mix of goods) needs two answers unless the data itself says it. A typical guess never is."""
    named = [x for x in lines if x.sub_id != OTHER and x.amount_minor > 0]
    if not named:
        return None
    best = max(named, key=lambda x: x.share)
    known = best.fact_minor / best.amount_minor if best.amount_minor else 0.0
    if known >= fact_threshold:
        return best
    if best.source == "typical" or (basket and answers < 2):
        return None
    return best if best.first >= rank_stable else None
