"""
Per-asset valuation pipeline: takes one row of internal_asset.csv and the
already-loaded/cleaned market table, runs it through validation -> POI
enrichment -> type mapping -> filtering -> geographic search -> shortlist ->
market grid, and returns a structured outcome.
"""
import pandas as pd

from config import (
    SEARCH_MODE, TOLERANSI_LUAS, MAPPING_MODE, DETECT_PRIORITY,
    RENT_TO_SALE_RATIO, FACTOR_DEFINITIONS, FACTOR_ORDER,
    OUTPUT_TRANSACTION_TYPE, MONTHLY_RENT, FACTOR_WEIGHTS, SHORTLIST_TOP_K,
    MIN_COMPARABLES, HEALTH_FILTER_TYPE,
    IQR_MULTIPLIER, IQR_ZERO_FALLBACK_LOWER, IQR_ZERO_FALLBACK_UPPER,
    # Fallback config
    ENABLE_DEVIATION_FALLBACK,
    FALLBACK_DEVIATION_THRESHOLD,
    RADIUS_SEARCH_STEPS_KM,
    # Optional soft cap
    MAX_ADJ_PER_FACTOR
)
from utils import print_error_block
from geomapping import (
    get_environmental_risk_point,
    get_min_poi_distance,
    get_poi_distances_batch,
)
from comparable_prefilter import shortlist_comparables
from valuation import run_market_grid, get_available_factors
from search import search_admin_with_size_fallback, search_radius_with_size_fallback
from type_mapping import get_market_types_with_priority


def _skip_outcome(do_data, id_aset, stage, reason):
    """Build the standard outcome dict for an asset that gets skipped."""
    skip_record = do_data.copy()
    skip_record.update({
        'status': 'SKIPPED', 'skip_reason': reason, 'confidence': 'Low',
        'nilai_final_per_m2': 0, 'total_nilai_pasar': 0
    })
    return {
        'id_aset': id_aset,
        'status': 'SKIPPED',
        'summary_record': skip_record,
        'detail_dfs': [],
        'convergence_rows': [],
        'failure_stage': stage,
    }


def process_single_asset(idx, do_row, market_raw, admin_clean_cols):
    """
    Runs the full valuation pipeline for a single internal asset row.
    """
    do_data = do_row.to_dict()
    id_aset = do_data.get('id', f'UNKNOWN_{idx}')
    jenis_prop_do = str(do_data.get('jenis_properti', 'unknown')).lower()

    print(f"\n{'='*65}")
    print(f" ASET: {id_aset} | {jenis_prop_do.upper()}")
    print('='*65)

    # --- VALIDATION: Missing Coordinates ---
    if pd.isna(do_data.get('LATITUDE')) or pd.isna(do_data.get('LONGITUDE')):
        print_error_block(id_aset, jenis_prop_do, '', "Koordinat tidak ditemukan", "Validasi Data Awal")
        return _skip_outcome(do_data, id_aset, 'Validasi Data Awal', 'Missing coords')

    # --- VALIDATION: Zero Area ---
    lt = pd.to_numeric(do_data.get('luas_tanah', 0), errors='coerce')
    lb = pd.to_numeric(do_data.get('luas_bangunan', 0), errors='coerce')
    do_data['primary_area'] = lt if (pd.notna(lt) and lt > 0) else (lb if pd.notna(lb) else 0)
    if do_data['primary_area'] <= 0:
        print_error_block(id_aset, jenis_prop_do, '', "Luas tanah/bangunan 0", "Validasi Data Awal")
        return _skip_outcome(do_data, id_aset, 'Validasi Data Awal', 'Zero area')

    # --- COMPUTE POI DISTANCES FOR SUBJECT ---
    do_data['akses_komuter'] = get_min_poi_distance(do_data['LATITUDE'], do_data['LONGITUDE'], 'akses_komuter')
    do_data['pusat_keramaian'] = get_min_poi_distance(do_data['LATITUDE'], do_data['LONGITUDE'], 'pusat_keramaian')
    do_data['kesehatan'] = get_min_poi_distance(do_data['LATITUDE'], do_data['LONGITUDE'], 'kesehatan', filter_type=HEALTH_FILTER_TYPE)
    do_data['env_risk'], _ = get_environmental_risk_point(do_data['LATITUDE'], do_data['LONGITUDE'])

    print("\n[SUBJECT PROFILE]")
    print(f"   -> Primary Area: {do_data['primary_area']:.2f} m2")
    print(f"   -> Akses Komuter: {do_data['akses_komuter']:.2f} km")
    print(f"   -> Pusat Keramaian: {do_data['pusat_keramaian']:.2f} km")
    print(f"   -> Kesehatan: {do_data['kesehatan']:.2f} km")
    print(f"   -> Env Risk Score: {do_data['env_risk']}")

    # --- STEP 1: MAPPING ---
    print("\n[STEP 1] Mapping property type...")
    market_types, strategy_used, schema_cat = get_market_types_with_priority(
        jenis_prop_do, MAPPING_MODE, DETECT_PRIORITY, do_data
    )
    print(f"   -> Types: {market_types} | Strategy: {strategy_used}")
    if not market_types:
        print_error_block(id_aset, jenis_prop_do, '', "Tidak ada mapping", "Filter Tipe Properti")
        return _skip_outcome(do_data, id_aset, 'Filter Tipe Properti', 'No mapping')

    # --- STEP 2: TYPE FILTER ---
    print("[STEP 2] Filtering by property type...")
    db_filtered = market_raw[market_raw['TIPE_2_clean'].isin([t.lower() for t in market_types])]
    count_type_filter = len(db_filtered)
    print(f"   -> After type filter: {count_type_filter}")
    if db_filtered.empty:
        print_error_block(id_aset, jenis_prop_do, '', "Tidak ada tipe cocok", "Filter Tipe Properti")
        return _skip_outcome(do_data, id_aset, 'Filter Tipe Properti', 'No matching types')

    db_filtered = db_filtered.copy()
    db_filtered['land_area_m2'] = db_filtered['LUAS TANAH (M2)'].fillna(db_filtered['LUAS BANGUNAN (M2)'])
    db_filtered = db_filtered[db_filtered['land_area_m2'] > 0]
    count_area_filter = len(db_filtered)

    db_filtered['harga_m2'] = db_filtered['HARGA (Rp)'] / db_filtered['land_area_m2']
    db_filtered['primary_area'] = db_filtered['land_area_m2']

    # --- TRANSACTION CONVERSION ---
    output_label = "Jual (Indikasi)"
    if OUTPUT_TRANSACTION_TYPE == 'sewa':
        jual_mask = db_filtered['TIPE_3'].str.upper() == 'JUAL'
        db_filtered.loc[jual_mask, 'harga_m2'] *= (1 / RENT_TO_SALE_RATIO)
        output_label = "Sewa Tahunan (Indikasi)"
        if MONTHLY_RENT:
            db_filtered['harga_m2'] = db_filtered['harga_m2'] / 12
            output_label = "Sewa Bulanan (Indikasi)"
        print(f"   -> Converted {jual_mask.sum()} DBs from JUAL to SEWA")
    elif OUTPUT_TRANSACTION_TYPE == 'jual':
        sewa_mask = db_filtered['TIPE_3'].str.upper() == 'SEWA'
        db_filtered.loc[sewa_mask, 'harga_m2'] *= RENT_TO_SALE_RATIO
        output_label = "Jual (Indikasi)"
        print(f"   -> Converted {sewa_mask.sum()} DBs from SEWA to JUAL")
    db_filtered['jenis_transaksi'] = output_label

    # --- PRICE FILTER (IQR) ---
    print("\n[PRICE FILTER] Removing extreme price outliers using IQR...")
    before_price_filter = len(db_filtered)
    if not db_filtered.empty:
        q1 = db_filtered['harga_m2'].quantile(0.25)
        q3 = db_filtered['harga_m2'].quantile(0.75)
        iqr = q3 - q1
        lower_bound = max(0, q1 - (IQR_MULTIPLIER * iqr))
        upper_bound = q3 + (IQR_MULTIPLIER * iqr)
        if iqr == 0:
            lower_bound = q1 * IQR_ZERO_FALLBACK_LOWER
            upper_bound = q1 * IQR_ZERO_FALLBACK_UPPER
        print(f"   -> Price distribution: Q1={q1:,.0f}, Q3={q3:,.0f}, IQR={iqr:,.0f}")
        print(f"   -> Dynamic bounds: Rp {lower_bound:,.0f} - Rp {upper_bound:,.0f}")
        db_filtered = db_filtered[(db_filtered['harga_m2'] >= lower_bound) & (db_filtered['harga_m2'] <= upper_bound)]
    after_price_filter = len(db_filtered)
    count_price_filter = after_price_filter
    print(f"   -> Before price filter: {before_price_filter} DBs")
    print(f"   -> After price filter: {after_price_filter} DBs (removed {before_price_filter - after_price_filter})")
    if db_filtered.empty:
        print_error_block(id_aset, jenis_prop_do, '', "Tidak ada DB setelah filter harga", "Filter Harga (IQR)")
        return _skip_outcome(do_data, id_aset, 'Filter Harga (IQR)', 'No DBs after price filter')

    # --- STEP 3 & 4: GEOGRAPHIC SEARCH ---
    print(f"\n[STEP 3 & 4] Geographic search ({SEARCH_MODE.upper()}) with size fallback...")
    if SEARCH_MODE.lower() == 'radius':
        db_candidates, used_radius = search_radius_with_size_fallback(do_data, db_filtered, TOLERANSI_LUAS)
        search_level_flag = f"Radius {used_radius} KM" if used_radius else None
        print(f"   -> After radius + size: {len(db_candidates)}")
    else:
        db_candidates, used_level = search_admin_with_size_fallback(do_data, db_filtered, TOLERANSI_LUAS, admin_clean_cols)
        search_level_flag = used_level
        print(f"   -> After admin + size: {len(db_candidates)}")
        print(f"   -> Admin Level Used  : {used_level}")

    count_geo_size = len(db_candidates)

    if len(db_candidates) < MIN_COMPARABLES:
        print_error_block(
            id_aset, jenis_prop_do, '',
            f"Kurang dari {MIN_COMPARABLES} pembanding setelah geografis + luas (found {len(db_candidates)})",
            "Pencarian Geografis / Filter Luas"
        )
        return _skip_outcome(
            do_data, id_aset, 'Pencarian Geografis / Filter Luas',
            f'Geo+Size insufficient ({len(db_candidates)})'
        )

    # --- STEP 5: POI DISTANCES FOR CANDIDATES ---
    print("\n[STEP 5] Computing POI distances for candidates...")
    lats = db_candidates['LATITUDE'].values
    lons = db_candidates['LONGITUDE'].values
    db_candidates['akses_komuter'] = get_poi_distances_batch(lats, lons, 'akses_komuter')
    db_candidates['pusat_keramaian'] = get_poi_distances_batch(lats, lons, 'pusat_keramaian')
    db_candidates['kesehatan'] = get_poi_distances_batch(lats, lons, 'kesehatan', filter_type=HEALTH_FILTER_TYPE)
    env_risks = []
    for lat, lon in zip(lats, lons):
        score, _ = get_environmental_risk_point(lat, lon)
        env_risks.append(score)
    db_candidates['env_risk'] = env_risks

    # --- STEP 6: FACTOR AVAILABILITY & SHORTLIST ---
    print("\n[STEP 6] Factor availability...")
    market_col_map = {}
    for fk in FACTOR_ORDER:
        if fk in FACTOR_DEFINITIONS:
            definition = FACTOR_DEFINITIONS[fk]
            market_col_map[fk] = definition.get('market_field', fk)
    available_factors = get_available_factors(do_data, db_candidates, market_col_map)
    print(f"   -> Available factors: {len(available_factors)} - {list(available_factors.keys())}")
    if not available_factors:
        print_error_block(id_aset, jenis_prop_do, '', "Tidak ada faktor", "Ranking Matrix")
        return _skip_outcome(do_data, id_aset, 'Ranking Matrix', 'No factors')

    market_col_map_available = {}
    for fk in available_factors.keys():
        definition = FACTOR_DEFINITIONS[fk]
        market_col_map_available[fk] = definition.get('market_field', fk)

    def log_callback(msg):
        print(f"   {msg}")

    n_before_shortlist = len(db_candidates)
    db_candidates, n_dropped_shortlist = shortlist_comparables(
        do_data, db_candidates, market_col_map_available, factor_weights=FACTOR_WEIGHTS,
        top_k=SHORTLIST_TOP_K, log_callback=log_callback
    )
    count_shortlist = len(db_candidates)
    print(f"   -> Shortlist: {n_before_shortlist} -> {len(db_candidates)} (dropped {n_dropped_shortlist} least-similar)")

    # --- STEP 7: VALUATION GRID (FIRST PASS) ---
    print("\n[STEP 7] Running valuation grid...")
    df_result, final_value, confidence, median_dev, max_dev, iaa_cod, iterations, stop_reason, conv_history = run_market_grid(
        do_data, db_candidates, available_factors, market_col_map_available,
        factor_weights=FACTOR_WEIGHTS, log_callback=log_callback
    )
    count_final_used = len(df_result)

    # =====================================================================
    # FALLBACK LOGIC (Quality-based expansion)
    # If median deviation is too high, try a wider search (radius or admin)
    # and keep whichever gives the lower deviation.
    # =====================================================================
    if ENABLE_DEVIATION_FALLBACK:
        first_median_dev = median_dev

        if SEARCH_MODE.lower() == 'radius':
            # --- RADIUS FALLBACK ---
            first_used_radius = used_radius
            max_radius = RADIUS_SEARCH_STEPS_KM[-1]
            if first_median_dev > FALLBACK_DEVIATION_THRESHOLD and used_radius < max_radius:
                next_radius = None
                for r in RADIUS_SEARCH_STEPS_KM:
                    if r > used_radius:
                        next_radius = r
                        break
                if next_radius is not None:
                    print(f"\n[FALLBACK] Median deviation {first_median_dev*100:.1f}% > {FALLBACK_DEVIATION_THRESHOLD*100:.0f}% threshold.")
                    print(f"   Attempting wider search at {next_radius} km...")

                    db_fallback, used_radius_fallback = search_radius_with_size_fallback(
                        do_data, db_filtered, TOLERANSI_LUAS, forced_radius=next_radius
                    )

                    if len(db_fallback) >= MIN_COMPARABLES:
                        # Re-run POI, shortlist, grid
                        lats_fb = db_fallback['LATITUDE'].values
                        lons_fb = db_fallback['LONGITUDE'].values
                        db_fallback['akses_komuter'] = get_poi_distances_batch(lats_fb, lons_fb, 'akses_komuter')
                        db_fallback['pusat_keramaian'] = get_poi_distances_batch(lats_fb, lons_fb, 'pusat_keramaian')
                        db_fallback['kesehatan'] = get_poi_distances_batch(lats_fb, lons_fb, 'kesehatan', filter_type=HEALTH_FILTER_TYPE)
                        env_risks_fb = []
                        for lat, lon in zip(lats_fb, lons_fb):
                            score, _ = get_environmental_risk_point(lat, lon)
                            env_risks_fb.append(score)
                        db_fallback['env_risk'] = env_risks_fb

                        db_fallback, _ = shortlist_comparables(
                            do_data, db_fallback, market_col_map_available,
                            factor_weights=FACTOR_WEIGHTS, top_k=SHORTLIST_TOP_K, log_callback=log_callback
                        )

                        df_fallback, final_value_fallback, confidence_fallback, median_dev_fallback, _, _, _, _, conv_history_fallback = run_market_grid(
                            do_data, db_fallback, available_factors, market_col_map_available,
                            factor_weights=FACTOR_WEIGHTS, log_callback=log_callback
                        )

                        if median_dev_fallback < first_median_dev:
                            print(f"   [FALLBACK SUCCESS] Deviation improved from {first_median_dev*100:.1f}% to {median_dev_fallback*100:.1f}%")
                            # Accept fallback
                            df_result = df_fallback
                            final_value = final_value_fallback
                            confidence = confidence_fallback
                            median_dev = median_dev_fallback
                            count_final_used = len(df_result)
                            conv_history = conv_history_fallback
                            used_radius = used_radius_fallback
                            search_level_flag = f"Radius {used_radius} KM" if used_radius else None
                            stop_reason = f"Fallback (expanded to {used_radius_fallback} km)"
                        else:
                            print(f"   [FALLBACK REJECTED] New deviation {median_dev_fallback*100:.1f}% worse. Keeping original.")
                            stop_reason = f"Original kept (fallback rejected)"
                    else:
                        print(f"   [FALLBACK SKIPPED] Not enough comparables at {next_radius} km.")

        elif SEARCH_MODE.lower() == 'admin':
            # --- ADMIN FALLBACK ---
            admin_hierarchy = ['DESA', 'KECAMATAN', 'KABKOT']
            current_level = search_level_flag
            current_idx = admin_hierarchy.index(current_level) if current_level in admin_hierarchy else -1

            if current_idx >= 0 and current_idx < len(admin_hierarchy) - 1:
                next_level = admin_hierarchy[current_idx + 1]
                if first_median_dev > FALLBACK_DEVIATION_THRESHOLD:
                    print(f"\n[FALLBACK] Median deviation {first_median_dev*100:.1f}% > {FALLBACK_DEVIATION_THRESHOLD*100:.0f}% threshold.")
                    print(f"   Attempting wider administrative search at {next_level} level...")

                    db_fallback, used_level_fallback = search_admin_with_size_fallback(
                        do_data, db_filtered, TOLERANSI_LUAS, admin_clean_cols, forced_level=next_level
                    )

                    if len(db_fallback) >= MIN_COMPARABLES:
                        # Re-run POI, shortlist, grid (same as above)
                        lats_fb = db_fallback['LATITUDE'].values
                        lons_fb = db_fallback['LONGITUDE'].values
                        db_fallback['akses_komuter'] = get_poi_distances_batch(lats_fb, lons_fb, 'akses_komuter')
                        db_fallback['pusat_keramaian'] = get_poi_distances_batch(lats_fb, lons_fb, 'pusat_keramaian')
                        db_fallback['kesehatan'] = get_poi_distances_batch(lats_fb, lons_fb, 'kesehatan', filter_type=HEALTH_FILTER_TYPE)
                        env_risks_fb = []
                        for lat, lon in zip(lats_fb, lons_fb):
                            score, _ = get_environmental_risk_point(lat, lon)
                            env_risks_fb.append(score)
                        db_fallback['env_risk'] = env_risks_fb

                        db_fallback, _ = shortlist_comparables(
                            do_data, db_fallback, market_col_map_available,
                            factor_weights=FACTOR_WEIGHTS, top_k=SHORTLIST_TOP_K, log_callback=log_callback
                        )

                        df_fallback, final_value_fallback, confidence_fallback, median_dev_fallback, _, _, _, _, conv_history_fallback = run_market_grid(
                            do_data, db_fallback, available_factors, market_col_map_available,
                            factor_weights=FACTOR_WEIGHTS, log_callback=log_callback
                        )

                        if median_dev_fallback < first_median_dev:
                            print(f"   [FALLBACK SUCCESS] Deviation improved from {first_median_dev*100:.1f}% to {median_dev_fallback*100:.1f}%")
                            # Accept fallback
                            df_result = df_fallback
                            final_value = final_value_fallback
                            confidence = confidence_fallback
                            median_dev = median_dev_fallback
                            count_final_used = len(df_result)
                            conv_history = conv_history_fallback
                            search_level_flag = used_level_fallback
                            stop_reason = f"Fallback (expanded to {used_level_fallback} level)"
                        else:
                            print(f"   [FALLBACK REJECTED] New deviation {median_dev_fallback*100:.1f}% worse. Keeping original.")
                            stop_reason = f"Original kept (fallback rejected)"
                    else:
                        print(f"   [FALLBACK SKIPPED] Not enough comparables at {next_level} level.")
            else:
                if first_median_dev > FALLBACK_DEVIATION_THRESHOLD:
                    print(f"\n[FALLBACK] Deviation {first_median_dev*100:.1f}% > threshold, but already at broadest admin level ({current_level}). No expansion possible.")
    # =====================================================================
    # END FALLBACK LOGIC
    # =====================================================================

    # --- NJOP CHECK ---
    below_njop_flag = False
    njop_value = do_data.get('njop_tanah')
    if pd.notna(njop_value) and njop_value > 0:
        if final_value < njop_value:
            below_njop_flag = True
            print(f"   WARNING: Indikasi nilai per m2 (Rp {final_value:,.0f}) is BELOW NJOP (Rp {njop_value:,.0f}).")

    if len(df_result) < MIN_COMPARABLES:
        print_error_block(
            id_aset, jenis_prop_do, '',
            f"Tersisa {len(df_result)} pembanding setelah outlier (minimum {MIN_COMPARABLES})", "Outlier Removal"
        )
        return _skip_outcome(
            do_data, id_aset, 'Outlier Removal', f'Outlier removal ({len(df_result)})'
        )

    min_adj = df_result['indikasi_nilai'].min()
    max_adj = df_result['indikasi_nilai'].max()
    range_dev = ((max_adj - min_adj) / min_adj * 100) if min_adj > 0 else 0.0
    total_value = final_value * do_data['primary_area']
    min_total_nilai = min_adj * do_data['primary_area']
    max_total_nilai = max_adj * do_data['primary_area']

    if OUTPUT_TRANSACTION_TYPE == 'sewa':
        trans_label = "Sewa Bulanan" if MONTHLY_RENT else "Sewa Tahunan"
    else:
        trans_label = "Jual"

    print("\n" + "-"*65)
    print(f" HASIL: {id_aset}")
    print(f"   DB Count Used   : {len(df_result)}")
    print(f"   Rentang per m2  : Rp {min_adj:,.0f} - Rp {max_adj:,.0f}")
    print(f"   Rentang Total   : Rp {min_total_nilai:,.0f} - Rp {max_total_nilai:,.0f}")
    print(f"   Nilai Final/m2 : Rp {final_value:,.0f}")
    print(f"   Total Nilai    : Rp {total_value:,.0f}")
    print(f"   Confidence     : {confidence}")
    print(f"   Stop Reason    : {stop_reason}")
    print(f"   Search Level   : {search_level_flag if search_level_flag else 'N/A'}")
    print(f"   Iterations     : {iterations}")
    print(f"   Output Type    : {trans_label}")
    print(f"   Deviasi Median : {median_dev*100:.2f}%")
    print(f"   Deviasi Max    : {max_dev*100:.2f}%")
    print(f"   IAAO COD       : {iaa_cod*100:.2f}%")
    print("-"*65)

    # --- Assemble detail dataframes ---
    detail_dfs = []
    shortlist_df = db_candidates.copy()
    shortlist_df['id_aset'] = id_aset
    shortlist_df['stage'] = f'Shortlisted (Top {SHORTLIST_TOP_K})'
    detail_dfs.append(shortlist_df)

    final_df = df_result.copy()
    final_df['id_aset'] = id_aset
    final_df['stage'] = 'Final Used'
    detail_dfs.append(final_df)

    convergence_rows = [
        {
            'id_aset': id_aset,
            'iteration': step['iteration'],
            'median_dev': step['median_dev'],
            'mean_dev': step['mean_dev'],
        }
        for step in conv_history
    ]

    success_record = do_data.copy()
    success_record.update({
        'transaction_type': trans_label,
        'rentang_nilai_min': min_adj,
        'rentang_nilai_max': max_adj,
        'rentang_total_min': min_total_nilai,
        'rentang_total_max': max_total_nilai,
        'nilai_final_per_m2': final_value,
        'total_nilai_pasar': total_value,
        'deviasi_median_akhir': median_dev * 100,
        'deviasi_max_akhir': max_dev * 100,
        'iaao_cod': iaa_cod * 100,
        'deviasi_range_akhir': range_dev,
        'confidence': confidence,
        'below_njop_flag': below_njop_flag,
        'stop_reason': stop_reason,
        'search_level_used': search_level_flag,
        'db_initial_market': len(market_raw),
        'db_after_mapping': count_type_filter,
        'db_after_area_filter': count_area_filter,
        'db_after_iqr_price': count_price_filter,
        'db_after_geo_size': count_geo_size,
        'db_after_shortlist': count_shortlist,
        'db_final_used': count_final_used,
        'iterasi_outlier': iterations,
        'faktor_used': ', '.join(available_factors.keys()),
        'mapping_strategy': strategy_used,
        'schema_category': schema_cat,
        'status': 'SUCCESS'
    })

    return {
        'id_aset': id_aset,
        'status': 'SUCCESS',
        'summary_record': success_record,
        'detail_dfs': detail_dfs,
        'convergence_rows': convergence_rows,
        'failure_stage': None,
    }