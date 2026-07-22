"""
Utility functions: data sanitizers, haversine, admin helpers, memory management.
"""
import re
import numpy as np
import pandas as pd
from config import ADMIN_ALIASES

def downcast_dtypes(df):
    """Aggressively downcast numeric columns to save RAM (float64 -> float32, etc)."""
    for col in df.columns:
        # Safely check if the column is strictly numeric using Pandas API
        if pd.api.types.is_integer_dtype(df[col]):
            c_min = df[col].min()
            c_max = df[col].max()
            if c_min > np.iinfo(np.int8).min and c_max < np.iinfo(np.int8).max:
                df[col] = df[col].astype(np.int8)
            elif c_min > np.iinfo(np.int16).min and c_max < np.iinfo(np.int16).max:
                df[col] = df[col].astype(np.int16)
            elif c_min > np.iinfo(np.int32).min and c_max < np.iinfo(np.int32).max:
                df[col] = df[col].astype(np.int32)
                
        elif pd.api.types.is_float_dtype(df[col]):
            c_min = df[col].min()
            c_max = df[col].max()
            if c_min > np.finfo(np.float32).min and c_max < np.finfo(np.float32).max:
                df[col] = df[col].astype(np.float32)
                
    return df

def clean_jumlah_lantai(val):
    if pd.isna(val): return np.nan
    match = re.search(r'\d+', str(val).strip())
    return int(match.group()) if match else np.nan

def clean_luas_to_numeric(val):
    if pd.isna(val): return np.nan
    val_str = str(val).replace(' ', '').strip()
    if '-' in val_str:
        try:
            parts = val_str.split('-')
            start_num = float(re.search(r'\d+.?\d*', parts[0]).group())
            end_num = float(re.search(r'\d+.?\d*', parts[1]).group())
            return (start_num + end_num) / 2
        except Exception: return np.nan
    try:
        match = re.search(r'\d+.?\d*', val_str)
        return float(match.group()) if match else np.nan
    except Exception: return np.nan

def haversine_distance(lat1, lon1, lat2, lon2):
    """Vectorised haversine distance (supports scalar or array inputs)."""
    R = 6371.0
    lat1_rad = np.radians(lat1)
    lon1_rad = np.radians(lon1)
    lat2_rad = np.radians(lat2)
    lon2_rad = np.radians(lon2)
    dlat = lat2_rad - lat1_rad
    dlon = lon2_rad - lon1_rad
    a = np.sin(dlat / 2)**2 + np.cos(lat1_rad) * np.cos(lat2_rad) * np.sin(dlon / 2)**2
    c = 2 * np.arcsin(np.sqrt(a))
    return R * c

def extract_admin_region_from_data_daerah(value):
    if pd.isna(value): return None
    s = str(value).lower().strip()
    if 'banjir' in s:
        parts = s.split('banjir')
        if len(parts) > 1: return parts[1].replace('atau', '').strip()
    elif 'longsor' in s:
        parts = s.split('longsor')
        if len(parts) > 1: return parts[1].replace('atau', '').strip()
    if 'kabupaten' in s or 'kota' in s:
        words = s.split()
        for i, w in enumerate(words):
            if w in ['kabupaten', 'kota']: return ' '.join(words[i:])
    return None

def normalize_region_name(name):
    if not name: return None
    s = str(name).lower().strip()
    if s.startswith('kabupaten '): s = s.replace('kabupaten ', '', 1)
    elif s.startswith('kota '): s = s.replace('kota ', '', 1)
    return s.strip()

def get_admin_boundary_key(admin_data, prioritize_kabkot=False):
    levels = ['KABKOT', 'KECAMATAN'] if prioritize_kabkot else ['KECAMATAN', 'KABKOT']
    for level in levels:
        if level in admin_data and pd.notna(admin_data[level]):
            return f"{level}_{str(admin_data[level]).lower()}"
        if level in ADMIN_ALIASES:
            for alias in ADMIN_ALIASES[level]:
                if alias in admin_data and pd.notna(admin_data[alias]):
                    return f"{level}_{str(admin_data[alias]).lower()}"
    return "unknown"

def get_comparable_id(row, idx):
    if 'nama' in row and pd.notna(row['nama']): return str(row['nama'])
    return f"DB-{idx+1}"

def print_error_block(id_aset, jenis_prop, jenis_trans, reason, stage):
    print("\n" + "="*65)
    print(f"❌ PENILAIAN ASET GAGAL: {id_aset} | {jenis_prop.upper()} | {jenis_trans.upper()}")
    print("="*65)
    print(f"Alasan: {reason}")
    print(f"Tahap Kegagalan: {stage}")
    print("="*65)