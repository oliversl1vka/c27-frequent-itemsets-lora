"""SAP-A null simulation of type-I error at n=1000 with the actual draw structure (D011-63)."""
from __future__ import annotations

import math
import random

try:
    from .primary_analysis import HOLM_ALPHA, SIGNFLIP_B, confirmatory_h1_h2
except ImportError:
    from primary_analysis import HOLM_ALPHA, SIGNFLIP_B, confirmatory_h1_h2


def _case_mean(rng, p, n_draws):
    return sum(1.0 if rng.random() < p else 0.0 for _ in range(n_draws)) / n_draws


def _draw_p(rng):
    """Heterogeneous p_i: 10% near floor, 10% near ceiling, 80% Beta(3, 2) (mean 0.6)."""
    u = rng.random()
    if u < 0.10:
        return 0.05
    if u < 0.20:
        return 0.95
    return rng.betavariate(3.0, 2.0)


def _rate_ci(k, n, z=1.96):
    """Wilson score interval. Guard n==0 before any division. k==0 => lo=0; k==n => hi=1."""
    if n == 0:
        return [None, None]
    if k <= 0:
        # Wilson at 0 still has a positive upper bound; lower bound is exactly 0.
        den = 1.0 + z * z / n
        half = z * math.sqrt((z * z / (4.0 * n)) / n) / den
        centre = (z * z / (2.0 * n)) / den
        return [0.0, min(1.0, centre + half)]
    if k >= n:
        den = 1.0 + z * z / n
        centre = (1.0 + z * z / (2.0 * n)) / den
        half = z * math.sqrt((z * z / (4.0 * n)) / n) / den
        return [max(0.0, centre - half), 1.0]
    p = k / n
    den = 1.0 + z * z / n
    centre = (p + z * z / (2.0 * n)) / den
    half = z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n) / den
    return [max(0.0, centre - half), min(1.0, centre + half)]



def simulate_type_I(n=1000, n_draws=3, n_sim=200, B=10000, seed=0, p=None, weights=None):
    """Sharp null: both arms' draws are i.i.d. Bernoulli(p_i) (independent contrasts for H1 and H2).

    Draw structure defaults to TEST/H2: 3 draws per arm, case = mean of draws.
    p_i is heterogeneous unless `p` (a constant) is given. Confirmatory inner B is 100000;
    this simulation may use a smaller B for compute (documented in the returned record).
    Reports Wilson 95% CIs on rejection rates (alternative to n_sim >= 2000).
    """
    if n_sim <= 0:
        raise ValueError("n_sim must be positive")
    rng = random.Random(seed)
    ids = [str(i) for i in range(n)]
    n_rej_h1 = n_rej_h2 = n_rej_fam = 0
    n_raw05_h1 = n_raw05_h2 = n_raw025_h1 = n_raw025_h2 = 0
    ps_h1 = []
    ps_h2 = []
    for _ in range(n_sim):
        h1_high, h1_low, h2_t, h2_base = [], [], [], []
        for _i in range(n):
            pi = p if p is not None else _draw_p(rng)
            pj = p if p is not None else _draw_p(rng)
            h1_high.append(_case_mean(rng, pi, n_draws))
            h1_low.append(_case_mean(rng, pi, n_draws))
            h2_t.append(_case_mean(rng, pj, n_draws))
            h2_base.append(_case_mean(rng, pj, n_draws))
        out = confirmatory_h1_h2(h1_high, h1_low, h2_t, h2_base, weights=weights, B=B, n_boot=200, with_ci=False,
                                 h1_high_ids=ids, h1_low_ids=ids, h2_t_ids=ids, h2_base_ids=ids,
                                 weights_ids=ids if weights is not None else None)
        ps_h1.append(out["H1"]["p"])
        ps_h2.append(out["H2"]["p"])
        if out["holm"]["reject"]["H1"]:
            n_rej_h1 += 1
        if out["holm"]["reject"]["H2"]:
            n_rej_h2 += 1
        if out["holm"]["reject"]["H1"] or out["holm"]["reject"]["H2"]:
            n_rej_fam += 1
        if out["H1"]["p"] <= 0.05:
            n_raw05_h1 += 1
        if out["H2"]["p"] <= 0.05:
            n_raw05_h2 += 1
        if out["H1"]["p"] <= 0.025:
            n_raw025_h1 += 1
        if out["H2"]["p"] <= 0.025:
            n_raw025_h2 += 1
    return {
        "kind": "C27_SAPA_NULL_SIM_D011-63",
        "n": n,
        "n_draws": n_draws,
        "n_sim": n_sim,
        "B_inner": B,
        "B_confirmatory_spec": SIGNFLIP_B,
        "note": "Inner B may be < 100000 for compute; confirmatory analysis uses B=100000. p_i heterogeneous unless p is set.",
        "p_mode": "constant" if p is not None else "mixture_floor_ceiling_beta32",
        "p_draw": p,
        "weighted": weights is not None,
        "alpha": HOLM_ALPHA,
        "seed": seed,
        "rejection_rate_H1_holm": n_rej_h1 / n_sim,
        "rejection_rate_H2_holm": n_rej_h2 / n_sim,
        "family_wise_rejection_rate": n_rej_fam / n_sim,
        "raw_rate_H1_p_le_0.05": n_raw05_h1 / n_sim,
        "raw_rate_H2_p_le_0.05": n_raw05_h2 / n_sim,
        "raw_rate_H1_p_le_0.025": n_raw025_h1 / n_sim,
        "raw_rate_H2_p_le_0.025": n_raw025_h2 / n_sim,
        "rejection_rate_H1_ci95": _rate_ci(n_rej_h1, n_sim),
        "rejection_rate_H2_ci95": _rate_ci(n_rej_h2, n_sim),
        "family_wise_rejection_ci95": _rate_ci(n_rej_fam, n_sim),
        "mean_p_H1": sum(ps_h1) / n_sim,
        "mean_p_H2": sum(ps_h2) / n_sim,
    }
