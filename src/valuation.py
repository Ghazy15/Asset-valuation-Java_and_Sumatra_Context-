"""
Pure valuation logic: ranking, adjustment, outlier removal, and weighting.
VERSION: TIER-BASED + MEDIAN CONVERGENCE + SMART OUTLIER LOOKAHEAD + DETAILED AUDIT LOG + CONVERGENCE HISTORY
"""
import pandas as pd
import numpy as np
from itertools import combinations
from config import (
    BATAS_TOLERANSI_HARGA, FACTOR_DEFINITIONS, FACTOR_ORDER,
    MIN_COMPARABLES, N_TIERS, USE_QUADRATIC_TIER_WEIGHT, TOP_N_CANDIDATES,
    STAGNATION_THRESHOLD, IMPROVEMENT_MIN, EXTREME_DEVIATION_CUTOFF,
    MAX_NEGATIVE_ADJUSTMENT, CONFIDENCE_MEDIUM_MULTIPLIER, MAX_ADJ_PER_FACTOR
)
from utils import get_comparable_id

# NOTE: N_TIERS, USE_QUADRATIC_TIER_WEIGHT, TOP_N_CANDIDATES,
# STAGNATION_THRESHOLD, IMPROVEMENT_MIN, EXTREME_DEVIATION_CUTOFF,
# MAX_NEGATIVE_ADJUSTMENT, CONFIDENCE_MEDIUM_MULTIPLIER, and
# MIN_COMPARABLES all now live in config.py ("ALGORITHM TUNING
# PARAMETERS" section) — change the values there, not here.

def calculate_all_pairwise_deviations(prices):
    """
    Compute all pairwise deviations plus summary stats.
    Returns: (list_of_deviations, mean_deviation, median_deviation, max_deviation)
    """
    if not prices or len(prices) < 2:
        return [], 0.0, 0.0, 0.0

    deviations = []
    for p1, p2 in combinations(prices, 2):
        min_p = min(p1, p2)
        if min_p > 0:
            dev = abs(p1 - p2) / min_p
            deviations.append(dev)

    if not deviations:
        return [], 0.0, 0.0, 0.0

    mean_dev = float(np.mean(deviations))
    median_dev = float(np.median(deviations))
    max_dev = float(np.max(deviations))

    return deviations, mean_dev, median_dev, max_dev

def calculate_base_adj_from_prices(prices):
    """Calculate the base adjustment per factor using MEDIAN pairwise deviation."""
    _, _, median_dev, _ = calculate_all_pairwise_deviations(prices)
    return median_dev

def get_available_factors(do_data, db_candidates, market_column_mapping=None):
    available = {}
    market_column_mapping = market_column_mapping or {}
    for factor_key in FACTOR_ORDER:
        if factor_key not in FACTOR_DEFINITIONS:
            continue
        definition = FACTOR_DEFINITIONS[factor_key]
        do_field = definition['do_field']
        market_field = market_column_mapping.get(
            factor_key, definition.get('market_field', factor_key)
        )
        if do_field not in do_data or pd.isna(do_data[do_field]):
            continue
        if not market_field or market_field not in db_candidates.columns:
            continue
        if db_candidates[market_field].isna().all():
            continue
        if definition.get('skip_if_do_zero', False) and do_data[do_field] == 0:
            continue
        available[factor_key] = definition['rule']
    return available

def _compute_tiers(do_value, db_values, ascending, n_tiers=N_TIERS):
    all_vals = pd.Series([do_value] + list(db_values))
    pct = all_vals.rank(pct=True, method='average')
    if ascending:
        pct = 1 - pct
    edges = np.linspace(0, 1, n_tiers + 1)
    tiers = np.digitize(pct.values, edges[1:-1], right=True) + 1
    return int(tiers[0]), tiers[1:]

def _smart_outlier_selection(df, current_median_dev, log_callback=None):
    median_val = df['indikasi_nilai'].median()
    df_with_dist = df.copy()
    df_with_dist['_dist_med'] = abs(df_with_dist['indikasi_nilai'] - median_val)
    
    n_candidates = min(TOP_N_CANDIDATES, len(df_with_dist))
    candidates = df_with_dist.nlargest(n_candidates, '_dist_med')
    
    best_idx = None
    best_resulting_dev = float('inf')
    
    if log_callback:
        log_callback(f"\n   Evaluating top {n_candidates} candidates for removal...")
    
    for cand_idx in candidates.index:
        temp_df = df.drop(cand_idx)
        temp_prices = temp_df['indikasi_nilai'].tolist()
        _, _, temp_median_dev, _ = calculate_all_pairwise_deviations(temp_prices)
        
        improvement = current_median_dev - temp_median_dev
        cand_id = get_comparable_id(df.loc[cand_idx], cand_idx)
        
        if log_callback:
            log_callback(f"    -> {cand_id}: simulated median dev = {temp_median_dev*100:.2f}% (improvement: {improvement*100:.2f}%)")
        
        if temp_median_dev < best_resulting_dev:
            best_resulting_dev = temp_median_dev
            best_idx = cand_idx
    
    if best_resulting_dev < current_median_dev:
        method = 'smart'
        best_id = get_comparable_id(df.loc[best_idx], best_idx)
        improvement = current_median_dev - best_resulting_dev
        if log_callback:
            log_callback(f"  [OK] Selected {best_id} (smart: improves median dev by {improvement*100:.2f}%)")
    else:
        method = 'naive'
        best_idx = candidates.index[0]
        best_id = get_comparable_id(df.loc[best_idx], best_idx)
        if log_callback:
            log_callback(f"  [!] No candidate improves deviation. Falling back to naive.")
            log_callback(f"  -> Removing {best_id} (farthest from median)")
    
    return best_idx, best_resulting_dev, method

def run_market_grid(do_data, db_candidates, available_factors, market_column_mapping, factor_weights=None, log_callback=None):
    """
    Execute the full market grid adjustment with iterative outlier removal.
    Returns: (df, final_value, confidence, median_dev, max_dev, iaa_cod, iteration, stopped_reason, convergence_history)
    """
    # --- Early returns for invalid states (ALL return 9 values) ---
    if db_candidates.empty or len(db_candidates) < MIN_COMPARABLES:
        return db_candidates, 0.0, 'Low', 1.0, 1.0, 1.0, 0, 'Insufficient data', []
    if not available_factors:
        return db_candidates, 0.0, 'Low', 1.0, 1.0, 1.0, 0, 'No factors', []

    df = db_candidates.copy()
    
    # 🚨 NEW: Track convergence history for the Excel report
    convergence_history = [] 
    
    iteration = 0
    last_dev = None
    stagnation_counter = 0

    best_median_dev = float('inf')
    best_mean_dev = 1.0
    best_max_dev = 1.0
    best_df_state = None

    median_dev = 1.0
    max_dev = 1.0

    # --- INITIAL STATE LOG ---
    initial_prices = df['harga_m2'].tolist()
    _, init_mean, init_median, init_max = calculate_all_pairwise_deviations(initial_prices)
    if log_callback:
        log_callback(f"\n  Initial raw median deviation: {init_median*100:.2f}%")
        log_callback(f"  Initial candidate count: {len(df)}")
        log_callback(f"  {'-'*60}")

    while len(df) >= MIN_COMPARABLES:
        iteration += 1
        base_prices = df['harga_m2'].tolist()
        base_dev = calculate_base_adj_from_prices(base_prices)
        base_adj = base_dev / len(available_factors) if available_factors else 0.0

        # Add this directly after:
        if MAX_ADJ_PER_FACTOR is not None and base_adj > MAX_ADJ_PER_FACTOR:
            base_adj = MAX_ADJ_PER_FACTOR

        if iteration == 1 and base_dev > EXTREME_DEVIATION_CUTOFF:
            if log_callback:
                log_callback(f"  [X] Initial deviation {base_dev*100:.0f}% exceeds 500% - data too heterogeneous")
            stopped_reason = "Extreme deviation (>500%)"
            df['total_adj_pct'] = 0
            df['total_adj_abs'] = 0
            df['indikasi_nilai'] = df['harga_m2']
            df['bobot'] = 1 / len(df)
            final_value = df['harga_m2'].mean()
            return df, final_value, 'Low', base_dev, base_dev, 1.0, iteration, stopped_reason, convergence_history

        adj_cols_to_drop = [c for c in df.columns if c.endswith('_adj_pct')]
        if adj_cols_to_drop:
            df = df.drop(columns=adj_cols_to_drop)

        # --- DETAILED FACTOR LOGGING ---
        if log_callback:
            log_callback(f"\nIterasi {iteration}:")
            log_callback(f"  Base adjustment per factor: {base_adj*100:.4f}%")
            log_callback(f"  Data banding count: {len(df)}")

        factor_weights = factor_weights or {}
        for factor_key, rule in available_factors.items():
            definition = FACTOR_DEFINITIONS[factor_key]
            market_field = market_column_mapping.get(factor_key, definition.get('market_field', factor_key))
            if not market_field or market_field not in df.columns:
                continue

            do_value = do_data.get(definition['do_field'])
            do_tier, db_tiers = _compute_tiers(
                do_value, df[market_field].tolist(),
                ascending=(rule == 'asc'), n_tiers=N_TIERS
            )

            tier_diff = db_tiers - do_tier
            weight = factor_weights.get(factor_key, 1.0)

            if USE_QUADRATIC_TIER_WEIGHT:
                adj = np.sign(tier_diff) * (tier_diff ** 2) * base_adj * weight
            else:
                adj = tier_diff * base_adj * weight

            df[f'{factor_key}_adj_pct'] = adj

            if log_callback:
                log_callback(f"\n  Faktor: {factor_key} (rule: {rule})")
                log_callback(f"    DO value: {do_value}, DO tier: {do_tier}")
                for i, idx in enumerate(df.index):
                    comp_id = get_comparable_id(df.loc[idx], idx)
                    val = df.loc[idx, market_field]
                    log_callback(f"    {comp_id}: value={val}, tier={db_tiers[i]}, adj={adj[i]*100:.4f}%")

        adj_cols = [f"{k}_adj_pct" for k in available_factors.keys() if f"{k}_adj_pct" in df.columns]
        if not adj_cols:
            break

        # Clip to prevent negative indicated values
        df['total_adj_pct'] = df[adj_cols].sum(axis=1).clip(lower=MAX_NEGATIVE_ADJUSTMENT)
        df['total_adj_abs'] = df[adj_cols].abs().sum(axis=1).clip(lower=0)
        df['indikasi_nilai'] = df['harga_m2'] * (1 + df['total_adj_pct'])

        indikasi_prices = df['indikasi_nilai'].tolist()
        _, mean_dev, median_dev, max_dev = calculate_all_pairwise_deviations(indikasi_prices)

        # 🚨 NEW: Record this iteration's stats for the Excel convergence curve
        convergence_history.append({
            'iteration': iteration,
            'median_dev': median_dev,
            'mean_dev': mean_dev
        })

        if log_callback:
            log_callback(f"\n  Max deviation after adjustment: {max_dev*100:.2f}%")
            log_callback(f"  Median deviation after adjustment: {median_dev*100:.2f}%")

        if median_dev < best_median_dev:
            best_median_dev = median_dev
            best_mean_dev = mean_dev
            best_max_dev = max_dev
            best_df_state = df.copy()

        if median_dev <= BATAS_TOLERANSI_HARGA:
            if log_callback:
                log_callback(f"\n  [OK] KONVERGEN setelah {iteration} iterasi")
                log_callback(f"  Final median deviation: {median_dev*100:.2f}%")
            break

        if last_dev is not None:
            improvement = last_dev - median_dev
            if improvement < IMPROVEMENT_MIN:
                stagnation_counter += 1
                if log_callback:
                    log_callback(f"  -> Stagnasi {stagnation_counter}/{STAGNATION_THRESHOLD} (perbaikan: {improvement*100:.3f}%)")
            else:
                stagnation_counter = 0

        last_dev = median_dev

        if stagnation_counter >= STAGNATION_THRESHOLD:
            if log_callback:
                log_callback(f"  [!] Stagnasi terdeteksi. Menghentikan loop (deviasi: {median_dev*100:.2f}%)")
            break

        if len(df) == MIN_COMPARABLES:
            if log_callback:
                log_callback(f"  -> Reached minimum {MIN_COMPARABLES} DBs. Stopping outlier removal.")
            break

        outlier_idx, _, method = _smart_outlier_selection(df, median_dev, log_callback)
        
        if method == 'smart':
            stagnation_counter = 0
        else:
            if last_dev is not None:
                improvement = last_dev - median_dev
                if improvement < IMPROVEMENT_MIN:
                    stagnation_counter += 1
                else:
                    stagnation_counter = 0

        df = df.drop(outlier_idx).reset_index(drop=True)

    # Post-loop rollback
    if best_df_state is not None and median_dev > best_median_dev:
        if log_callback:
            log_callback(f"\n  [!] Final deviation ({median_dev*100:.2f}%) worse than best iteration ({best_median_dev*100:.2f}%). Reverting to best state.")
        df = best_df_state
        median_dev = best_median_dev
        mean_dev = best_mean_dev
        max_dev = best_max_dev

    if len(df) < MIN_COMPARABLES:
        stopped_reason = f"Outlier removal dropped below {MIN_COMPARABLES} (remaining: {len(df)})"
    elif stagnation_counter >= STAGNATION_THRESHOLD:
        stopped_reason = "Stagnation detected"
    elif median_dev <= BATAS_TOLERANSI_HARGA:
        stopped_reason = "Converged (within tolerance)"
    else:
        stopped_reason = "Best state selected (no further improvement)"

    if len(df) >= MIN_COMPARABLES:
        final_prices = df['indikasi_nilai'].tolist()
        _, mean_dev_final, median_dev_final, max_dev_final = calculate_all_pairwise_deviations(final_prices)
        median_price = np.median(final_prices)
        iaa_cod = float(np.mean(np.abs(np.array(final_prices) - median_price)) / median_price) if median_price > 0 else 1.0

        if median_dev_final <= BATAS_TOLERANSI_HARGA:
            confidence = 'High'
        elif median_dev_final <= BATAS_TOLERANSI_HARGA * CONFIDENCE_MEDIUM_MULTIPLIER:
            confidence = 'Medium'
        else:
            confidence = 'Low'

        df['inverse'] = np.where(df['total_adj_abs'] == 0, 1.0, 1 / df['total_adj_abs'])
        df['bobot'] = df['inverse'] / df['inverse'].sum()
        final_value = (df['indikasi_nilai'] * df['bobot']).sum()
        
        # Log final weights
        if log_callback:
            log_callback("\n  FINAL WEIGHTING (Inverse Adjustment):")
            for idx, row in df.iterrows():
                comp_id = get_comparable_id(row, idx)
                log_callback(f"    {comp_id}: Indikasi Nilai = Rp {row['indikasi_nilai']:,.0f} | Bobot = {row['bobot']*100:.2f}%")
    else:
        df = pd.DataFrame()
        final_value = 0.0
        median_dev_final = 1.0
        max_dev_final = 1.0
        iaa_cod = 1.0
        confidence = 'Low'

    # 🚨 FINAL RETURN: Exactly 9 values
    return df, final_value, confidence, median_dev_final, max_dev_final, iaa_cod, iteration, stopped_reason, convergence_history