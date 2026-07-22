"""
Configuration and constants for the valuation pipeline.
Centralised factor definitions for easy modification.
"""

import os

# =====================================================================
# CACHE SETTINGS
# =====================================================================
CACHE_DIR = ".cache"               # Directory to store cached geospatial data
FORCE_REBUILD_CACHE = False        # Set to True to force rebuilding the cache

# =====================================================================
# PATHS
# =====================================================================
# NOTE: paths are relative to the project root (i.e. wherever main.py is
# run from), NOT relative to this file inside src/.
DATA_DIR = os.path.join("data", "mapid")   # Directory containing POI CSV files
INTERNAL_CSV = os.path.join("data", "internal_asset.csv")
MARKET_CSV = os.path.join(DATA_DIR, "cleaned_Properti.csv")

POI_FILES = {
    'banjir': os.path.join(DATA_DIR, 'cleaned_Bahaya_Banjir.csv'),
    'longsor': os.path.join(DATA_DIR, 'cleaned_Bahaya_Longsor.csv'),
    'stasiun': os.path.join(DATA_DIR, 'cleaned_Stasiun.csv'),
    'toll': os.path.join(DATA_DIR, 'cleaned_Pintu_Toll.csv'),
    'mall': os.path.join(DATA_DIR, 'cleaned_Pusat_Perbelanjaan.csv'),
#    'pasar_mod': os.path.join(DATA_DIR, 'cleaned_Pasar_Modern.csv'),
    'pasar': os.path.join(DATA_DIR, 'cleaned_Pasar.csv'),
    'kesehatan': os.path.join(DATA_DIR, 'cleaned_Kesehatan_Pengobatan.csv'),
    'tempat_hiburan': os.path.join(DATA_DIR, 'cleaned_Tempat_Hiburan.csv'),
    # Future / optional
    'bandara': os.path.join(DATA_DIR, 'cleaned_Bandara.csv'),
    'pelabuhan': os.path.join(DATA_DIR, 'cleaned_Pelabuhan.csv'),
    'halte': os.path.join(DATA_DIR, 'cleaned_Halte.csv'),
}

# =====================================================================
# SEARCH & TOLERANCE
# =====================================================================
SEARCH_MODE = 'radius'           # 'radius' or 'admin'
BATAS_TOLERANSI_HARGA = 0.20    # 20% – final range tolerance
TOLERANSI_LUAS = 0.50           # ±50% for size filter
SHORTLIST_TOP_K = 15            # max comparables kept by the similarity prefilter

# MIN_COMPARABLES: shared across the whole pipeline — search.py (stop
# searching once reached), comparable_prefilter.py (default min_k),
# valuation.py (floor for outlier removal), and asset_processor.py
# (skip-asset checks after geo search / after outlier removal).
# There used to be ~7 separate hardcoded "3"s for this; they now all
# read from here so changing the minimum only requires editing this
# one line.
MIN_COMPARABLES = 3

# RADIUS_SEARCH_STEPS_KM: search rings tried in order when
# SEARCH_MODE = 'radius' (search.py). Only used in radius mode.
RADIUS_SEARCH_STEPS_KM = [0.5, 1, 2, 3, 5]

# =====================================================================
# FACTOR WEIGHTS (for the valuation grid)
# =====================================================================
# Set to 1.0 for equal weighting (default).
# Adjust weights if stakeholders later decide certain factors should
# carry more or less importance. Weights > 1.0 increase the factor's
# impact on total adjustment; weights < 1.0 decrease it.
# The shortlist prefilter uses these same weights for similarity scoring.
FACTOR_WEIGHTS = {
    'primary_area': 0.3,
    'frontage': 0.25,
    'row': 0.20,
    'akses_komuter': 0.1,
    'pusat_keramaian': 0.1,
    'env_risk': 0.1,
    'kesehatan': 0.05,
    'luas_bangunan': 0.15,
}

# =====================================================================
# MAPPING SETTINGS
# =====================================================================
MAPPING_MODE = 'fallback'          # strict | functional | income_class | physical | broad | fallback
DETECT_PRIORITY = 1              # 1 = Asset1 first, 2 = Asset2 first
FALLBACK_ORDER = [
    'strict',
    'functional',
    'income_class',
]

# =====================================================================
# TRANSACTION CONVERSION & OUTPUT TYPE
# =====================================================================
# Define what the final valuation should represent:
# 'jual'  → Indikasi Nilai Jual (Sale Price)
# 'sewa'  → Indikasi Nilai Sewa (Lease/Rent Price) - converted from jual using 1/30
OUTPUT_TRANSACTION_TYPE = 'sewa'   # Change to 'sewa' for rental indication

# Ratio for converting between Sale and Rent (Annual Gross Yield = 1/30 ≈ 3.33%)
RENT_TO_SALE_RATIO = 30          # Annual rent = Sale Price / 30

# If you need monthly rent, set MONTHLY_RENT = True
MONTHLY_RENT = True             # Set to True to output monthly rent instead of annual

# Default fallback if TIPE_3 is missing in market data
DEFAULT_MARKET_TRANS = 'jual'

# =====================================================================
# RISK MAP (for environmental hazard scoring)
# =====================================================================
RISK_MAP = {
    'aman': 0, 'bukan dalam bahaya': 0,
    'sangat rendah': 1, 'rendah': 2, 'cukup rendah': 3,
    'sedang': 4, 'cukup tinggi': 5, 'tinggi': 6, 'sangat tinggi': 7
}

# =====================================================================
# ADMIN ALIASES (for geographic search)
# =====================================================================
ADMIN_ALIASES = {
    'DESA': ['desa', 'kelurahan', 'desa_kelurahan', 'village', 'subdistrict_html'],
    'KECAMATAN': ['kecamatan', 'district', 'subdistrict', 'district_html'],
    'KABKOT': ['kabkot', 'kabupaten', 'kota', 'city', 'city_html']
}

# =====================================================================
# TERM GLOSSARY (for developers unfamiliar with the Indonesian domain
# terms used throughout this codebase — variable/column names are kept
# in Indonesian to match the source data and the appraisers' vocabulary;
# this is just a reading aid, not a naming convention to follow)
# =====================================================================
# jenis / jenis_properti  : property type
# peruntukan              : land-use designation (used for asset1 mapping)
# kelompok_aset           : asset group (used for asset2 mapping)
# status_penggunaan       : usage status (owner-occupied, rented, etc.)
# luas_tanah / luas_bangunan : land area / building area (m2)
# frontage                : street-frontage width (m)
# row                     : right-of-way — road width in front of asset (m)
# akses_komuter           : distance to nearest commuter access, e.g. train/toll (km)
# pusat_keramaian         : distance to nearest "crowd center", e.g. mall/market (km)
# kesehatan               : distance to nearest health facility (km)
# harga_m2                : price per square meter
# banjir / longsor        : flood / landslide (hazard zone types)
# NJOP                    : Nilai Jual Objek Pajak — government-assessed
#                           tax value used as a sanity floor for the estimate
# =====================================================================
# FACTOR DEFINITIONS (Centralised – add/remove factors here)
# =====================================================================
# Each factor defines:
#   - do_field: column name in internal_asset.csv
#   - market_field: column name in cleaned_Properti.csv (or None if computed)
#   - rule: 'asc' (smaller is better) or 'desc' (larger is better)
#   - fallback_value: value to use if data is missing (e.g., 999.0 for distances)
#   - skip_if_do_zero: if True, skip factor when DO value is 0 (e.g., pure land has no building area)
FACTOR_DEFINITIONS = {
    'primary_area': {
        'do_field': 'primary_area',
        'market_field': 'primary_area',
        'rule': 'desc',
        'fallback_value': None,
        'skip_if_do_zero': False
    },
    'frontage': {
        'do_field': 'frontage',
        'market_field': None,        # Computed from DB, not directly a column
        'rule': 'desc',
        'fallback_value': 0,
        'skip_if_do_zero': False
    },
    'row': {
        'do_field': 'row',
        'market_field': 'LEBAR JALAN (M)',
        'rule': 'desc',
        'fallback_value': 0,
        'skip_if_do_zero': False
    },
    'akses_komuter': {
        'do_field': 'akses_komuter',
        'market_field': 'akses_komuter',
        'rule': 'asc',
        'fallback_value': 999.0,
        'skip_if_do_zero': False
    },
    'pusat_keramaian': {
        'do_field': 'pusat_keramaian',
        'market_field': 'pusat_keramaian',
        'rule': 'asc',
        'fallback_value': 999.0,
        'skip_if_do_zero': False
    },
    'env_risk': {
        'do_field': 'env_risk',
        'market_field': 'env_risk',
        'rule': 'asc',
        'fallback_value': 0,
        'skip_if_do_zero': False
    },
    'kesehatan': {
        'do_field': 'kesehatan',
        'market_field': 'kesehatan',
        'rule': 'asc',
        'fallback_value': 999.0,
        'skip_if_do_zero': False
    },
    'luas_bangunan': {
        'do_field': 'luas_bangunan',
        'market_field': 'LUAS BANGUNAN (M2)',
        'rule': 'desc',
        'fallback_value': 0,
        'skip_if_do_zero': True         # Skip for pure land
    }
}

# Factor ordering – this is the sequence used in the valuation grid
FACTOR_ORDER = [
    'primary_area',
    'frontage',
    'row',
    'akses_komuter',
    'pusat_keramaian',
    'env_risk',
    'kesehatan',
    'luas_bangunan'
]

# =====================================================================
# POI GROUPS (for computing distances)
# =====================================================================
POI_GROUPS = {
    'akses_komuter': ['stasiun', 'toll'],
    'pusat_keramaian': ['mall', 'pasar', 'tempat_hiburan'],
}

# Health facility filter
HEALTH_FILTER_TYPE = 'RUMAH SAKIT'

# =====================================================================
# ALGORITHM TUNING PARAMETERS
# =====================================================================
# These were previously hardcoded inside the logic files themselves.
# They're grouped below by the file they were moved out of, so if you
# need to understand *how* a parameter is used, go read that file —
# but you should only ever need to *change the value* here.

# --- valuation.py ---
N_TIERS = 5                        # number of ranking tiers (1=best .. N_TIERS=worst) each factor is bucketed into
USE_QUADRATIC_TIER_WEIGHT = False  # if True, adjustment scales with (tier difference)^2 instead of linearly
TOP_N_CANDIDATES = 3               # how many "worst outlier" candidates to test-remove per iteration before picking one
STAGNATION_THRESHOLD = 5           # stop the outlier-removal loop after this many non-improving iterations in a row
IMPROVEMENT_MIN = 0.001            # smallest median-deviation improvement (0.1%) that still counts as "progress"
EXTREME_DEVIATION_CUTOFF = 5.0     # abort immediately if raw price deviation exceeds 500% on iteration 1 (data too inconsistent to use)
MAX_NEGATIVE_ADJUSTMENT = -0.99    # a comparable's total adjustment can't push its indicated value below 1% of its raw price
CONFIDENCE_MEDIUM_MULTIPLIER = 2   # "Medium" confidence = final deviation within (BATAS_TOLERANSI_HARGA x this); above that = "Low"

# Set to None to disable the cap entirely.
MAX_ADJ_PER_FACTOR = 0.25          # Soft cap: maximum adjustment per factor per tier step (e.g., 0.25 = 25%).

# --- comparable_prefilter.py ---
HOMOGENEITY_CV_THRESHOLD = 0.80        # if price coefficient of variation exceeds 80%, the shortlist is considered too mixed
HOMOGENEITY_EXPANSION_MULTIPLIER = 2   # how much wider (x SHORTLIST_TOP_K) to search when looking for a more homogeneous cluster

# --- asset_processor.py ---
IQR_MULTIPLIER = 3.0             # width of the IQR outlier fence used to remove extreme comparable prices before search
IQR_ZERO_FALLBACK_LOWER = 0.5    # fallback lower-bound multiplier on Q1 when IQR == 0 (all prices identical)
IQR_ZERO_FALLBACK_UPPER = 1.5    # fallback upper-bound multiplier on Q1 when IQR == 0 (all prices identical)

# --- search.py ---
# Fallback logic: if valuation deviation exceeds threshold, try a wider radius
# to find more homogeneous comparables before accepting the result.
ENABLE_DEVIATION_FALLBACK = True
FALLBACK_DEVIATION_THRESHOLD = 0.40   # 40% median deviation triggers fallback