"""
Comparable search: locating candidate market rows for a given subject asset
via admin-boundary matching (with size fallback) or radius search (with size
fallback). Extracted from the old main.py.
"""
import pandas as pd
from config import ADMIN_ALIASES, MIN_COMPARABLES, RADIUS_SEARCH_STEPS_KM
from utils import haversine_distance

# NOTE: RADIUS_SEARCH_STEPS_KM and MIN_COMPARABLES now live in
# config.py — change the values there, not here.


def _find_admin_column(df, level):
    possible_names = ADMIN_ALIASES.get(level, []) + [level.lower(), level.upper()]
    for col in df.columns:
        if col.lower() in [p.lower() for p in possible_names]:
            return col
    return None


def precompute_admin_clean_columns(df):
    """
    Normalize admin boundary columns (DESA/KECAMATAN/KABKOT) once, up front.
    Avoids redoing str.lower().str.strip() on the whole market table for
    every single internal asset inside the main loop.
    Returns {level: clean_column_name} for whichever levels were found.
    """
    clean_cols = {}
    for level in ['DESA', 'KECAMATAN', 'KABKOT']:
        col = _find_admin_column(df, level)
        if col:
            clean_col = f'_{level}_clean'
            df[clean_col] = df[col].astype(str).str.lower().str.strip()
            clean_cols[level] = clean_col
    return clean_cols


def search_admin_with_size_fallback(do_data, db_filtered, tolerance_luas, admin_clean_cols, forced_level=None):
    primary_area = do_data['primary_area']
    min_l = primary_area * (1 - tolerance_luas)
    max_l = primary_area * (1 + tolerance_luas)

    # If a specific level is forced, check only that one
    if forced_level is not None:
        clean_col = admin_clean_cols.get(forced_level)
        if not clean_col or clean_col not in db_filtered.columns:
            return pd.DataFrame(), None

        asset_val = None
        if forced_level in do_data and pd.notna(do_data[forced_level]):
            asset_val = str(do_data[forced_level]).lower().strip()
        else:
            for alias in ADMIN_ALIASES.get(forced_level, []):
                if alias in do_data and pd.notna(do_data[alias]):
                    asset_val = str(do_data[alias]).lower().strip()
                    break
        if not asset_val:
            return pd.DataFrame(), None

        temp = db_filtered[db_filtered[clean_col] == asset_val].copy()
        if temp.empty:
            return pd.DataFrame(), None

        temp = temp[(temp['primary_area'] >= min_l) & (temp['primary_area'] <= max_l)].copy()
        if len(temp) >= MIN_COMPARABLES:
            return temp, forced_level
        return pd.DataFrame(), None

    # Otherwise, run the normal hierarchical search (original logic)
    for level in ['DESA', 'KECAMATAN', 'KABKOT']:
        clean_col = admin_clean_cols.get(level)
        if not clean_col or clean_col not in db_filtered.columns:
            continue

        asset_val = None
        if level in do_data and pd.notna(do_data[level]):
            asset_val = str(do_data[level]).lower().strip()
        else:
            for alias in ADMIN_ALIASES.get(level, []):
                if alias in do_data and pd.notna(do_data[alias]):
                    asset_val = str(do_data[alias]).lower().strip()
                    break
        if not asset_val:
            continue

        temp = db_filtered[db_filtered[clean_col] == asset_val].copy()
        if temp.empty:
            continue

        temp = temp[(temp['primary_area'] >= min_l) & (temp['primary_area'] <= max_l)].copy()
        if len(temp) >= MIN_COMPARABLES:
            return temp, level

    return pd.DataFrame(), None


def search_radius_with_size_fallback(do_data, db_filtered, tolerance_luas, forced_radius=None):
    primary_area = do_data['primary_area']
    min_l = primary_area * (1 - tolerance_luas)
    max_l = primary_area * (1 + tolerance_luas)

    # If a specific radius is forced, check only that one
    if forced_radius is not None:
        dists = haversine_distance(
            do_data['LATITUDE'], do_data['LONGITUDE'],
            db_filtered['LATITUDE'].values, db_filtered['LONGITUDE'].values
        )
        temp = db_filtered[dists <= forced_radius].copy()
        if not temp.empty:
            temp['jarak_ke_aset'] = dists[dists <= forced_radius]
            temp = temp[(temp['primary_area'] >= min_l) & (temp['primary_area'] <= max_l)].copy()
            if len(temp) >= MIN_COMPARABLES:
                return temp, forced_radius
        return pd.DataFrame(), None

    # Otherwise, run the normal stepwise expansion
    for r in RADIUS_SEARCH_STEPS_KM:
        dists = haversine_distance(
            do_data['LATITUDE'], do_data['LONGITUDE'],
            db_filtered['LATITUDE'].values, db_filtered['LONGITUDE'].values
        )
        temp = db_filtered[dists <= r].copy()
        if temp.empty:
            continue
        temp['jarak_ke_aset'] = dists[dists <= r]
        temp = temp[(temp['primary_area'] >= min_l) & (temp['primary_area'] <= max_l)].copy()
        if len(temp) >= MIN_COMPARABLES:
            return temp, r
    return pd.DataFrame(), None