"""
Similarity-based shortlisting for market comparables.

It scores every candidate by normalized similarity to the subject (DO)
across the same factors already defined in FACTOR_DEFINITIONS, and
returns only the top-K most similar candidates for the grid to work with.

This does not replace the tier-bucketing fix in valuation.py -- it's a
first line of defense (fewer, more homogeneous candidates) and the tier
bucketing is a second line of defense (bounded adjustment magnitude
regardless of N). Use both.
"""

import pandas as pd
import numpy as np
from config import (
    FACTOR_DEFINITIONS, FACTOR_ORDER, MIN_COMPARABLES,
    HOMOGENEITY_CV_THRESHOLD, HOMOGENEITY_EXPANSION_MULTIPLIER
)

# NOTE: HOMOGENEITY_CV_THRESHOLD, HOMOGENEITY_EXPANSION_MULTIPLIER, and
# MIN_COMPARABLES now live in config.py ("ALGORITHM TUNING PARAMETERS"
# section) — change the values there, not here.

def _normalized_distance(do_value, db_series, fallback_value=None):
    """Calculate normalized distance to the subject, handling NaNs gracefully."""
    vals = db_series.copy()
    missing = vals.isna()
    if fallback_value is not None:
        vals = vals.fillna(fallback_value)
    if do_value is None or pd.isna(do_value):
        return pd.Series(0.0, index=db_series.index)
    
    diffs = (vals - do_value).abs()
    scale = diffs.median()
    if not np.isfinite(scale) or scale == 0:
        scale = max(abs(do_value), 1.0)
    dist = diffs / scale
    
    if fallback_value is None and missing.any():
        worst = dist[~missing].max() if (~missing).any() else 1.0
        dist = dist.where(~missing, other=(worst + 1.0))
    return dist

def score_candidates(do_data, db_candidates, market_column_mapping,
                     factor_weights=None, factor_order=None):
    """
    Compute a composite similarity score per candidate (lower = more similar).
    """
    factor_order = factor_order or FACTOR_ORDER
    factor_weights = factor_weights or {}
    df = db_candidates.copy()
    total_weight = 0.0
    weighted_dist = pd.Series(0.0, index=df.index)
    
    for factor_key in factor_order:
        if factor_key not in FACTOR_DEFINITIONS:
            continue
        definition = FACTOR_DEFINITIONS[factor_key]
        do_field = definition['do_field']
        market_field = market_column_mapping.get(
            factor_key, definition.get('market_field', factor_key)
        )
        if do_field not in do_data or pd.isna(do_data[do_field]):
            continue
        if not market_field or market_field not in df.columns:
            continue
        if df[market_field].isna().all():
            continue
        if definition.get('skip_if_do_zero', False) and do_data[do_field] == 0:
            continue
            
        weight = factor_weights.get(factor_key, 1.0)
        if weight <= 0:
            continue
            
        dist = _normalized_distance(
            do_data[do_field], df[market_field],
            fallback_value=definition.get('fallback_value')
        )
        weighted_dist = weighted_dist.add(dist * weight, fill_value=0.0)
        total_weight += weight
        
    if total_weight == 0:
        # No usable factors at all -- can't score, return unscored/untouched.
        df['similarity_score'] = 0.0
        return df.sort_index()
        
    df['similarity_score'] = weighted_dist / total_weight
    return df.sort_values('similarity_score', ascending=True).reset_index(drop=True)

def shortlist_comparables(do_data, db_candidates, market_column_mapping,
                          top_k=12, min_k=MIN_COMPARABLES, factor_weights=None,
                          factor_order=None, log_callback=None):
    """
    Score and shortlist the most similar comparables for the MDG grid.
    Includes CV Minimization to enforce submarket homogeneity.
    """
    n_input = len(db_candidates)
    if n_input <= min_k:
        if log_callback:
            log_callback(f"  Only {n_input} candidates available -- skipping shortlist filter.")
        return db_candidates.copy(), 0
        
    scored = score_candidates(
        do_data, db_candidates, market_column_mapping,
        factor_weights=factor_weights, factor_order=factor_order
    )
    
    # 1. Initial Shortlist based on Similarity Score
    keep_n = max(min_k, min(top_k, n_input))
    initial_shortlist = scored.iloc[:keep_n].copy()
    
    # 2. HOMOGENEITY ENFORCEMENT (CV Minimization / Sliding Window)
    prices = initial_shortlist['harga_m2'].values
    mean_p = np.mean(prices)
    std_p = np.std(prices)
    cv = std_p / mean_p if mean_p > 0 else 0
    
    best_cv = cv
    best_subset_df = initial_shortlist
    
    # If CV exceeds the configured threshold, the pool is too heterogeneous
    if cv > HOMOGENEITY_CV_THRESHOLD and len(initial_shortlist) > min_k:
        if log_callback:
            log_callback(f"  Initial pool CV is {cv*100:.0f}% (heterogeneous). Searching for tighter cluster...")
        
        # Expand search pool slightly
        expanded_n = min(top_k * HOMOGENEITY_EXPANSION_MULTIPLIER, n_input)
        expanded_shortlist = scored.iloc[:expanded_n].copy()
        
        # 1D Variance Minimization (Sliding Window)
        for i in range(len(expanded_shortlist) - keep_n + 1):
            subset_df = expanded_shortlist.iloc[i:i+keep_n]
            subset_prices = subset_df['harga_m2'].values
            subset_mean = np.mean(subset_prices)
            subset_std = np.std(subset_prices)
            subset_cv = subset_std / subset_mean if subset_mean > 0 else 0
            
            if subset_cv < best_cv:
                best_cv = subset_cv
                best_subset_df = subset_df

    # Log the Homogeneity Check
    if log_callback:
        log_callback(f"  Homogeneity Check: Initial CV = {cv*100:.2f}% → Final CV = {best_cv*100:.2f}%")
        
    final_shortlist = best_subset_df
    
    shortlisted = final_shortlist.drop(columns=['similarity_score'])
    dropped = n_input - len(shortlisted)
    
    if log_callback:
        log_callback(
            f"  Shortlisted {len(shortlisted)}/{n_input} comparables "
            f"by similarity (dropped {dropped} least-similar)."
        )
        
    return shortlisted.reset_index(drop=True), dropped