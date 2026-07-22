"""
Pure valuation logic: ranking, adjustment, outlier removal, and weighting.
All functions are side-effect free (no file I/O, no global state).

VERSION: RAW-RANK (exact Excel logic from logika_penilaian.xlsx)
- Uses pd.Series.rank() directly (distinct ranks for each comparable)
- Best suited for small candidate pools (<= 8 comparables)
- When N > 10, rank distance can become large and cause over-adjustment
"""

import pandas as pd
import numpy as np
from itertools import combinations
from config import BATAS_TOLERANSI_HARGA, FACTOR_DEFINITIONS, FACTOR_ORDER
from utils import get_comparable_id


def calculate_all_pairwise_deviations(prices):
    """
    Compute all pairwise deviations plus summary stats.
    Returns: (list_of_deviations, mean_deviation, max_deviation)
    """
    if not prices or len(prices) < 2:
        return [], 0.0, 0.0
    deviations = []
    for p1, p2 in combinations(prices, 2):
        min_p = min(p1, p2)
        if min_p > 0:
            dev = abs(p1 - p2) / min_p
            deviations.append(dev)
    if not deviations:
        return [], 0.0, 0.0
    mean_dev = float(np.mean(deviations))
    max_dev = float(np.max(deviations))
    return deviations, mean_dev, max_dev


def calculate_base_adj_from_prices(prices):
    """
    Calculate the base adjustment per factor using MEAN pairwise deviation,
    matching the "deviasi antar DB" statistic used throughout logika_penilaian.xlsx.
    """
    _, mean_dev, _ = calculate_all_pairwise_deviations(prices)
    return mean_dev


def get_available_factors(do_data, db_candidates, market_column_mapping=None):
    """
    Determine which factors are available for comparison.
    Checks that the field exists and has non-null values in both DO and DB.
    """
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

        # Internal availability
        if do_field not in do_data or pd.isna(do_data[do_field]):
            continue

        # Market availability
        if not market_field or market_field not in db_candidates.columns:
            continue
        if db_candidates[market_field].isna().all():
            continue

        # Skip if DO value is 0 and factor should be skipped (e.g., pure land, luas_bangunan = 0)
        if definition.get('skip_if_do_zero', False) and do_data[do_field] == 0:
            continue

        # All checks passed
        available[factor_key] = definition['rule']

    return available


def run_market_grid(do_data, db_candidates, available_factors, market_column_mapping, log_callback=None):
    """
    Execute the full market grid adjustment with iterative outlier removal.
    Uses RAW-RANK adjustment (exact Excel logic).
    """
    # --- Early returns for invalid states ---
    if db_candidates.empty or len(db_candidates) < 3:
        return db_candidates, 0.0, 'Low', 1.0, 0, 'Insufficient data'

    if not available_factors:
        return db_candidates, 0.0, 'Low', 1.0, 0, 'No factors'

    # Work on a copy
    df = db_candidates.copy()

    # --- Loop setup ---
    iteration = 0
    last_dev = None
    stagnation_counter = 0
    STAGNATION_THRESHOLD = 5
    IMPROVEMENT_MIN = 0.001

    mean_dev = 1.0

    while len(df) >= 3:
        iteration += 1

        # --- 1. Base adjustment from raw price deviations (mean-based) ---
        base_prices = df['harga_m2'].tolist()
        base_dev = calculate_base_adj_from_prices(base_prices)
        base_adj = base_dev / len(available_factors) if available_factors else 0.0

        # --- 1b. Early termination for extreme deviation ---
        if iteration == 1 and base_dev > 5.0:
            if log_callback:
                log_callback(f"  ✗ Initial deviation {base_dev*100:.0f}% exceeds 500% – data too heterogeneous")
            stopped_reason = "Extreme deviation (>500%)"
            confidence = 'Low'
            df['total_adj_pct'] = 0
            df['total_adj_abs'] = 0
            df['indikasi_nilai'] = df['harga_m2']
            df['bobot'] = 1 / len(df)
            final_value = df['harga_m2'].mean()
            return df, final_value, confidence, base_dev, iteration, stopped_reason

        # Remove existing adjustment columns
        adj_cols_to_drop = [c for c in df.columns if c.endswith('_adj_pct')]
        if adj_cols_to_drop:
            df = df.drop(columns=adj_cols_to_drop)

        # --- 2. Compute RAW RANK-based adjustment (exact Excel logic) ---
        for factor_key, rule in available_factors.items():
            definition = FACTOR_DEFINITIONS[factor_key]
            market_field = market_column_mapping.get(factor_key, definition.get('market_field', factor_key))

            if not market_field or market_field not in df.columns:
                continue

            do_value = do_data.get(definition['do_field'])
            all_vals = [do_value] + df[market_field].tolist()
            ranked = pd.Series(all_vals).rank(ascending=(rule == 'asc'), method='min')
            do_rank = ranked.iloc[0]
            adj = (ranked.iloc[1:].values - do_rank) * base_adj
            df[f'{factor_key}_adj_pct'] = adj

        # --- 3. Calculate total adjustment and indicated value ---
        adj_cols = [f"{k}_adj_pct" for k in available_factors.keys() if f"{k}_adj_pct" in df.columns]
        if not adj_cols:
            break

        df['total_adj_pct'] = df[adj_cols].sum(axis=1)
        df['total_adj_abs'] = df[adj_cols].abs().sum(axis=1)
        df['indikasi_nilai'] = df['harga_m2'] * (1 + df['total_adj_pct'])

        # --- 4. Check convergence (mean deviation of adjusted prices) ---
        indikasi_prices = df['indikasi_nilai'].tolist()
        _, mean_dev, max_dev = calculate_all_pairwise_deviations(indikasi_prices)

        if log_callback:
            log_callback(
                f"  Iterasi {iteration}: deviasi rata-rata = {mean_dev*100:.2f}% "
                f"(maks pasangan = {max_dev*100:.2f}%, target: {BATAS_TOLERANSI_HARGA*100:.0f}%)"
            )

        # --- 5. SUCCESS: Converged ---
        if mean_dev <= BATAS_TOLERANSI_HARGA:
            if log_callback:
                log_callback(f"  ✓ Konvergen pada iterasi {iteration}")
            break

        # --- 6. STAGNATION CHECK ---
        if last_dev is not None:
            improvement = last_dev - mean_dev
            if improvement < IMPROVEMENT_MIN:
                stagnation_counter += 1
                if log_callback:
                    log_callback(f"  → Stagnasi {stagnation_counter}/{STAGNATION_THRESHOLD} (perbaikan: {improvement*100:.3f}%)")
            else:
                stagnation_counter = 0
        last_dev = mean_dev

        if stagnation_counter >= STAGNATION_THRESHOLD:
            if log_callback:
                log_callback(f"  ⚠ Stagnasi terdeteksi. Menghentikan loop (deviasi: {mean_dev*100:.2f}%)")
            break

        # --- 7. REMOVE OUTLIER ---
        median_val = df['indikasi_nilai'].median()
        df['dist_med'] = abs(df['indikasi_nilai'] - median_val)
        outlier_idx = df['dist_med'].idxmax()
        if log_callback:
            outlier_id = get_comparable_id(df.loc[outlier_idx], outlier_idx)
            log_callback(f"  → Membuang outlier: {outlier_id}")
        df = df.drop(outlier_idx).drop(columns=['dist_med']).reset_index(drop=True)

    # --- 8. Post-loop determination ---
    if len(df) < 3:
        stopped_reason = "Insufficient comparables"
    elif stagnation_counter >= STAGNATION_THRESHOLD:
        stopped_reason = "Stagnation detected"
    elif mean_dev <= BATAS_TOLERANSI_HARGA:
        stopped_reason = "Converged (within tolerance)"
    else:
        stopped_reason = "Other stop condition"

    # --- 9. Final calculations ---
    if len(df) >= 3:
        final_prices = df['indikasi_nilai'].tolist()
        _, mean_dev_final, max_dev_final = calculate_all_pairwise_deviations(final_prices)
        confidence = 'High' if mean_dev_final <= BATAS_TOLERANSI_HARGA else 'Low'

        df['inverse'] = np.where(df['total_adj_abs'] == 0, 1.0, 1 / df['total_adj_abs'])
        df['bobot'] = df['inverse'] / df['inverse'].sum()
        final_value = (df['indikasi_nilai'] * df['bobot']).sum()
    else:
        df = pd.DataFrame()
        final_value = 0.0
        mean_dev_final = 1.0
        confidence = 'Low'

    return df, final_value, confidence, mean_dev_final, iteration, stopped_reason