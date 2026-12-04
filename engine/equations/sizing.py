"""How much to buy.

Eq 61 Bayesian fractional Kelly:  f* = (mu - r_f) / (sigma^2 + Var(mu_hat))
       (Kelly 1956 / Merton 1969; adding the posterior variance of the mean shrinks bets
        when the expected return is uncertain), scaled by a risk-profile fraction.
Eq 62 Expected-shortfall risk budget:  w <= B / ES_99(1y)
       (the position may lose at most B of the portfolio in a 1-in-100 bad year),
       plus a concentration cap and a liquidity cap (<= 2% of average daily traded value).

site/app.js re-implements exactly this logic so the calculator reacts to user input.
"""
from __future__ import annotations

import math

PROFILES = {
    "conservative": {"kelly_fraction": 0.25, "max_weight": 0.05, "es_budget": 0.02},
    "balanced": {"kelly_fraction": 0.50, "max_weight": 0.10, "es_budget": 0.04},
    "aggressive": {"kelly_fraction": 0.75, "max_weight": 0.15, "es_budget": 0.06},
}
LIQUIDITY_SHARE_OF_ADV = 0.02


def kelly_fraction(mu_excess: float, sigma2: float, param_var: float = 0.0) -> float:
    """Eq 61 (full Kelly, before the profile fraction)."""
    den = sigma2 + max(param_var, 0.0)
    if not (math.isfinite(mu_excess) and math.isfinite(den)) or den <= 0:
        return 0.0
    return mu_excess / den


def position_size(mu_excess: float, sigma2: float, param_var: float, es99: float, price: float,
                  lot_size: int, portfolio_value: float, adv_value: float | None, profile: str = "balanced",
                  confidence: float = 1.0, allowed: bool = True) -> dict:
    p = PROFILES[profile]
    full = kelly_fraction(mu_excess, sigma2, param_var)
    candidates = {"kelly": full * p["kelly_fraction"] * max(0.0, min(confidence, 1.0)),
                  "concentration_cap": p["max_weight"]}
    if es99 and es99 > 0:
        candidates["expected_shortfall_cap"] = p["es_budget"] / es99
    if adv_value and adv_value > 0 and portfolio_value > 0:
        candidates["liquidity_cap"] = LIQUIDITY_SHARE_OF_ADV * adv_value / portfolio_value
    binding = min(candidates, key=candidates.get)
    w = max(0.0, candidates[binding]) if allowed else 0.0
    if not allowed:
        binding = "rating_not_buy"
    elif full <= 0:
        binding = "expected_return_below_cash"
    lot_value = price * max(int(lot_size or 1), 1)
    lots = math.floor(w * portfolio_value / lot_value) if lot_value > 0 else 0
    shares = lots * max(int(lot_size or 1), 1)
    invested = shares * price
    return {"full_kelly": full, "weight_target": w, "binding_constraint": binding, "limits": candidates,
            "shares": shares, "lots": lots, "amount": invested,
            "weight_actual": invested / portfolio_value if portfolio_value > 0 else 0.0}
